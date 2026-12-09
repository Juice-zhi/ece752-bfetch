"""Generate target-load, store-allocation and fully SQ-forwarded use witnesses."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
# Use the shared CBP trace encoder. The memory reference sequences here differ.
instruction = runpy.run_path(str(HERE.parent / "simulation" / "make-trace.py"))["instruction"]


def generate(kind):
    first = 0x1000000
    trace = bytearray(instruction(0xffc, 0, outputs=[(1, first)]))
    for iteration in range(180):
        base = first + 4096 * iteration
        for slot in range(56):
            pc = 0x1000 + 4 * slot
            if kind == "store" and slot == 19:
                record = instruction(pc, 2, struct.pack("<QBBB", base, 8, 0, 0), (1, 7))
            elif kind == "sq" and slot in (51, 52):
                # Store the next line, then another line mapping to the same L1 set.
                # The victim is gone from L1, while the store can still forward.
                address = base + 4096 + (512 if slot == 52 else 0)
                record = instruction(pc, 2, struct.pack("<QBBB", address, 8, 0, 0), (1, 7))
            elif slot == 20:
                record = instruction(pc, 1, struct.pack("<QBB", base, 8, 0), (1,), [(2, 0)])
            elif slot == 32:
                record = instruction(pc, 0, sources=[1], outputs=[(1, base + 4096)])
            elif slot == 55:
                record = instruction(pc, 4, struct.pack("<BQ", 1, 0x1000))
            else:
                record = instruction(pc, 0)
            trace.extend(record)
    return gzip.compress(trace, mtime=0)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("observer", type=Path)
    p.add_argument("clean", type=Path)
    p.add_argument("evidence", type=Path, help="new gzip JSONL file")
    args = p.parse_args()
    observer, clean = args.observer.resolve(), args.clean.resolve()
    record = [{"checkpoint":"2e66acc75fe64261ed25cd164c0432658b31a84f", "seed":"deterministic generated loop",
               "observer_sha256":sha(observer.read_bytes()), "clean_sha256":sha(clean.read_bytes()),
               "patch_sha256":sha((HERE / "observe.patch").read_bytes()),
               "compiler":subprocess.check_output(["g++", "--version"], text=True).splitlines()[0]}]
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        for kind in ("load","store","sq"):
            trace = generate(kind)
            path = directory / f"{kind}.gz"
            path.write_bytes(trace)
            for period, threshold, window in ((64,3,16), (1,22,16), (1,22,128)):
                argv = ["-b","-N","-B","tournament","-L","1","-F","1,1,1,1,0","-w",str(window),
                        "-D","9,1,64,1,12,2,64,3,14,4,64,8,150",
                        "-K",f"probe={period},filterinit=0,filterthr={threshold}",path.name]
                obs = subprocess.run([observer, *argv], cwd=directory, capture_output=True, text=True, check=True)
                control = subprocess.run([clean, *argv], cwd=directory, capture_output=True, text=True, check=True)
                assert obs.stdout == control.stdout and not control.stderr
                assert "instructions = 10081\n" in obs.stdout
                outcomes = Counter()
                for line in obs.stderr.splitlines():
                    fields = line.split()
                    if fields[:2] == ["A", "U"] and fields[3] == "P":
                        outcomes["store" if fields[2] == "W" else "load"] += 1
                    if fields[:2] == ["A","L"] and fields[3] == "1":
                        outcomes["fully_forwarded" if fields[2] == "1" else "needs_cache_bytes"] += 1
                count = outcomes["store" if kind == "store" else "load"]
                assert count > 0 and f"Retry useful :{count}\n" in obs.stdout
                assert not outcomes["load" if kind == "store" else "store"]
                if kind != "store":
                    assert outcomes["fully_forwarded" if kind == "sq" else "needs_cache_bytes"] == count
                if period == 64:
                    assert count == 1 and "Retry blocked to allowed :1\n" in obs.stdout
                    assert "Retry recovered PCs later allowed :1\n" in obs.stdout
                elif window == 16:
                    assert count == 178
                print(kind, period, threshold, window, dict(outcomes))
                record.append({"kind":kind,"trace_sha256":sha(trace),"argv":argv,"exit_codes":[0,0],
                               "outcomes":outcomes,"identical_clean_stdout":True,"stdout":obs.stdout,
                               "events":obs.stderr})
        # End exactly at the useful write allocation, then add the next instruction.
        # A store accesses L1 after the per-step feedback drain.
        full = gzip.decompress(generate("store"))
        address = 0x1000000 + 65 * 4096
        store = instruction(0x1000 + 19 * 4, 2, struct.pack("<QBBB", address, 8, 0, 0), (1, 7))
        following = instruction(0x1000 + 20 * 4, 1, struct.pack("<QBB", address, 8, 0), (1,), [(2, 0)])
        end = full.index(store) + len(store)
        assert full[end:end + len(following)] == following
        for extra in (False, True):
            name = "store-eof-plus-load" if extra else "store-eof"
            path = directory / (name + ".gz")
            trace = gzip.compress(full[:end + (len(following) if extra else 0)], mtime=0)
            path.write_bytes(trace)
            argv = ["-b","-N","-B","tournament","-L","1","-F","1,1,1,1,0","-w","16",
                    "-D","9,1,64,1,12,2,64,3,14,4,64,8,150",
                    "-K","probe=64,filterinit=0,filterthr=3",path.name]
            obs = subprocess.run([observer, *argv], cwd=directory, capture_output=True, text=True, check=True)
            ctl = subprocess.run([clean, *argv], cwd=directory, capture_output=True, text=True, check=True)
            assert not ctl.stderr and obs.stdout == ctl.stdout
            assert obs.stderr.count("A U W P ") == 1
            assert f"Retry useful :{int(extra)}\n" in obs.stdout
            assert f"Retry blocked to allowed :{int(extra)}\n" in obs.stdout
            print(name, "one cache resolution, delivered", int(extra))
            record.append({"kind":name, "trace_sha256":sha(trace), "argv":argv, "exit_codes":[0,0],
                           "cache_positive":1, "delivered_positive":int(extra),
                           "identical_clean_stdout":True, "stdout":obs.stdout,"events":obs.stderr})
    with args.evidence.open("xb") as stream:
        stream.write(gzip.compress(("\n".join(json.dumps(row) for row in record)+"\n").encode(),mtime=0))


if __name__ == "__main__":
    main()
