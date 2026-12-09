"""Check raw frozen-v5 state streams and Memcheck records, including the failing controls."""
import argparse
import gzip
import json
from pathlib import Path
import re


def records(text, kind):
    return [dict(s.split("=", 1) for s in line.split()[1:])
            for line in text.splitlines() if line.startswith(kind + " ")]


def verify(data):
    streams = {}
    for name in ("zero", "byte17", "path", "stack", "shadow0", "shadow1", "shadow2"):
        gdb = data[f"gdb-{name}.log"]
        pred = records(gdb, "PRED")
        assert len(pred) == 1151 and len({r["key"] for r in pred}) == 1151
        assert gdb.count("audit_filled_allocations=1") == 1 and "exited normally" in gdb
        watch, = records(gdb, "WATCH")
        assert watch["post_pc"] == "0x5063d" and watch["object_delta"] == "16"
        streams[name] = pred, records(gdb, "TRAIN")
    zero, trains = streams["zero"]
    altered, alt_trains = streams["byte17"]
    assert trains[0]["key"] == alt_trains[0]["key"] == "3184"
    assert (trains[0]["first"], trains[0]["gt"]) == ("0", "0")
    assert (alt_trains[0]["first"], alt_trains[0]["gt"]) == ("256", "1")
    assert trains[0]["twice_neighbor"] == alt_trains[0]["twice_neighbor"] == "8"
    for name in ("byte17", "path", "stack"):
        pred, _ = streams[name]
        assert [(r["key"], r["pc"]) for r in zero] == [(r["key"], r["pc"]) for r in pred]
        diff = {f: [i for i in range(len(zero)) if pred[i][f] != zero[i][f]]
                for f in ("dir", "sum", "seed", "path", "stack0")}
        print(name, "different branch records", {f: len(v) for f, v in diff.items()})
        if name == "byte17":
            assert len(diff["dir"]) == 5 and diff["dir"][0] == 301
            assert zero[301]["pc"] == "0x449cc8" and altered[301]["pc"] == zero[301]["pc"]
            assert (zero[301]["sum"], altered[301]["sum"]) == ("384", "-52")
            assert not diff["path"] and not diff["stack0"]
        else:
            assert not diff["dir"] and diff["sum"][0] == 0 and not diff["seed"]
            assert pred[0]["sum"] == ("-328" if name == "path" else "-316")
    assert zero[0]["sum"] == "-332"
    assert streams["shadow0"] == streams["shadow1"] == streams["shadow2"]
    def simulator_report(log):
        return log[log.index("(BIM "):log.index("audit_filled_allocations=")].splitlines()
    baseline = simulator_report(data["gdb-shadow0.log"])
    for name in ("shadow1", "shadow2"):
        lines = simulator_report(data[f"gdb-{name}.log"])
        counts = [int(n) for n in re.findall(r"^Shadow core predictor .* : (\d+) checked", "\n".join(lines), re.M)]
        assert len(counts) == 8 and sum(counts) == 3276
        assert baseline == [line for line in lines if not line.startswith("Shadow ")]
    for mode in ("off", "core"):
        raw = data[f"vbits-{mode}-reference.log"]
        ordinary = data[f"mem-{mode}.log"]
        masked = data[f"vbits-{mode}.log"]
        report = data[f"mem-{mode}.out"]
        assert report == data[f"vbits-{mode}.out"] == data[f"vbits-{mode}-reference.out"]
        assert "instructions = 10000" in report
        initial = data[f"vbits-{mode}-gdb.log"]
        bits = initial.split("all allocation validity\n")[1].split("end bitmap")[0]
        bits = bytes.fromhex(bits)
        assert len(bits) == 25000 and bits.count(255) == 12188
        for start, length in ((16, 4), (9952, 8), (12264, 64)):
            assert bits[start:start+length] == b"\xff" * length
        assert bits[20:24] == bytes(4) and bits[12328:12336] == bytes(8)
        assert "ERROR SUMMARY:" in raw and "ERROR SUMMARY:" in masked
        assert "CBP2025_RUNLTS::setup()" in raw
        assert ("BFetch::run_lookahead" in raw) == (mode == "core")
        def setup_origins(log):
            contexts = re.split(r"^==\d+== *$", log, flags=re.M)
            marker = "Uninitialised value was created by a heap allocation"
            return sum("CBP2025_RUNLTS::setup()" in c.split(marker)[-1] for c in contexts if marker in c)
        assert setup_origins(ordinary) > 0 and setup_origins(raw) > 0
        assert setup_origins(masked) == 0
        print(mode, "untreated / three ranges tagged defined")
        for log in (raw, masked):
            print(re.search(r"ERROR SUMMARY: .*$", log, re.MULTILINE)[0])


def collect(diagnostic_dir, bitmap_dir):
    data = {p.name: p.read_text() for p in diagnostic_dir.iterdir()
            if p.is_file() and p.suffix in (".log", ".out", ".err")}
    for p in bitmap_dir.iterdir():
        if p.is_file() and p.suffix in (".log", ".out", ".err"):
            data["vbits-" + p.name] = p.read_text()
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--collect", type=Path, nargs=2, metavar=("DEBUG_DIR", "VBITS_DIR"))
    args = parser.parse_args()
    if args.collect:
        data = collect(*args.collect)
        args.archive.write_bytes(gzip.compress(json.dumps(data, sort_keys=True).encode(), mtime=0))
    else:
        data = json.loads(gzip.decompress(args.archive.read_bytes()))
    verify(data)
