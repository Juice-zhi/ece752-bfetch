"""Run against a freshly built cbp, retaining native stdout, stderr, argv and input hashes."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile


def sha(data):
    return hashlib.sha256(data).hexdigest()


def chain(sources, load=False):
    kind = struct.pack("<BQBB", 1, 0x8000, 8, 0) if load else bytes([7])
    op = kind + bytes([len(sources), *sources, 1, 1]) + struct.pack("<Q", 1)
    return gzip.compress(b"".join(struct.pack("<Q", 0x1000 + i * 4) + op for i in range(32)),
                         mtime=0)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("--raw", type=Path)
    args = p.parse_args()
    binary = args.binary.resolve()
    print("binary SHA256", sha(binary.read_bytes()))
    rows = []
    with tempfile.TemporaryDirectory() as scratch:
        trace = Path(scratch) / "input.gz"

        def run(flags, accepted=True, perturb=None, count=32):
            env = os.environ.copy()
            if perturb is not None:
                env["MALLOC_PERTURB_"] = str(perturb)
            argv = [str(binary), *flags, str(trace)]
            res = subprocess.run(argv, capture_output=True, text=True, env=env, timeout=30)
            rows.append(dict(binary_sha256=sha_binary, argv=[binary.name, *flags, trace.name],
                             trace_sha256=sha(trace.read_bytes()) if trace.exists() else None,
                             malloc_perturb=perturb, exit=res.returncode, stdout=res.stdout, stderr=res.stderr))
            if accepted:
                assert res.returncode == 0 and f"instructions = {count}\n" in res.stdout, rows[-1]
            else:
                assert res.returncode > 0 and "instructions = " not in res.stdout, rows[-1]
            return res.stdout

        sha_binary = sha(binary.read_bytes())
        flags = ["-N", "-b", "-F", "16,16,0,0,0"]
        for load in (False, True):
            placement_cycles = []
            for sources in [(1, 65), (65, 1), (65, 65, 1), (65,)]:
                trace.write_bytes(chain(sources, load=load))
                report = run([*flags, "-d"] if load else flags)
                cycles = int(re.search(r"^cycles\s+= (\d+)", report, re.M)[1])
                placement_cycles.append(cycles)
                print("load" if load else "slow ALU", "sources", sources, "cycles", cycles)
            a, b, c, independent = placement_cycles
            assert a == b == c and a >= 32 * 4 and independent < a

        reports = [run(flags, perturb=n) for n in (0, 85, 170)]
        assert all(re.search(r"^CycWP\s+= 0$", row, re.M) for row in reports)
        assert len(set(reports)) == 1
        print("3 perfect-core allocator fills, identical reports, CycWP=0")

        bad = [["-K", knob] for knob in (
            "filterinit=-1", "filterinit=8", "filterinit=2x", "filterthr=garbage",
            "filterthr=2147483648", "width=0", "mht=0", "brtc=2147483648", "probe",
            "probe=18446744073709551616", "proeb=1", "filter=2", "l1pflru=-1",
            "llcpflru=", "shadow=3", "shadow=1", "probe=1,", "mht=1,,probe=1", "")]
        bad.extend([["-w", "0"], ["-E", "0"], ["-W", "-1"], ["-W", "2x"],
                    ["-M", "-2"], ["-A", "18446744073709551616"], ["-L", "65"],
                    ["-C", "NaN"], ["-C", "0.75x"], ["-C", "1.01"], ["-B", "none"],
                    ["-Z", "abc"], ["-F", "1,0,2,0,0"], ["-F", "1,1,0,0,0,0"],
                    ["-I", "64,1,64"], ["-I", "7,8,32"], ["-I", "6,0,64"],
                    ["-I", "6,1,3"], ["-I", "10,3,64"], ["-I", "10,1,128"],
                    ["-D", "8,2,64,0,8,2,32,0,9,2,128,0,0"],
                    ["-D", "7,2,32,0,8,2,64,0,9,2,128,0,0"]])
        for invalid in bad:
            run(invalid, False)
        print(f"{len(bad)} malformed, narrowing or inconsistent configurations rejected")

        good = ["-N", "-M", "0", "-A", "0", "-B", "oracle", "-W", "20",
                "-F", "0,0,0,0,0", "-I", "6,1,64",
                "-D", "6,1,64,0,6,1,64,0,7,1,128,0,0",
                "-L", "64", "-C", "0.3125", "-K",
                "filter=1,filterinit=0,filterthr=22,probe=18446744073709551615,width=4"]
        report = run(good)
        for expected in ("BFETCH_PROBE_PERIOD = 18446744073709551615", "BFETCH_FILTER_THRESHOLD = 22",
                         "BFETCH_CONF_THRESHOLD = 0.3125"):
            assert expected in report, expected
        print("unlimited lanes/fetch, zero lookup latencies, depth 64, exact threshold, uint64 probe")
        small_lines = ["-N", "-D", "9,1,32,1,12,2,32,3,14,4,64,8,40"]
        run([*small_lines, "-F", "1,1,0,0,1"], False)
        small = run([*small_lines, "-F", "1,1,0,0,0"])
        assert "L1$: 512 B" in small and "EPOCH_SIZE_INSTS = 1000000" in small
        print("inactive IC permits a 32-byte L2; active IC rejects the same geometry")
        # At an exact epoch multiple EOF belongs to the last real epoch. The
        # printed per-epoch totals must reconstruct both full and suffix rows.
        epoch_report = run([*flags, "-E", "8"])
        assert "EPOCH COUNT  = 4" in epoch_report
        rows_text = epoch_report.split("EPOCH       Instr")[1]
        data = [line.split() for line in rows_text.splitlines() if re.match(r"^\s*\d+ ", line)]
        assert [int(row[1]) for row in data] == [8]*4
        total_cycles = int(re.search(r"^cycles\s+= (\d+)", epoch_report, re.M)[1])
        assert sum(int(row[2]) for row in data) == total_cycles
        half = re.search(r"\(50 Perc instructions\)[^\n]*\n[^\n]+\n\s*(\d+)\s+(\d+)", epoch_report)
        assert int(half[1]) == 16 and int(half[2]) == sum(int(row[2]) for row in data[-2:])
        trace.write_bytes(gzip.compress(b""))
        empty = run([*flags, "-E", "1"], count=0)
        assert "EPOCH COUNT  = 0" in empty and not re.search(r"\b(?:nan|inf)\b", empty, re.I)
        print("empty and exact-multiple epochs, whole and last-half instruction/cycle sums")
        for corrupted in (gzip.compress(b'\0'), gzip.compress(struct.pack("<Q", 0x1000) + b'\x07'),
                          chain((1, 65))[:-5], None):
            if corrupted is None:
                trace.unlink()
            else:
                trace.write_bytes(corrupted)
            run(flags, False)
        print("missing trace and three truncated inputs rejected")
    if args.raw:
        args.raw.write_bytes(gzip.compress(json.dumps(rows).encode(), mtime=0))


if __name__ == "__main__":
    main()
