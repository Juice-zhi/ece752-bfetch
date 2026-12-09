"""Verify complete-report identities and key controls from the published predictor records."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from parse_logs import parse


def read_json(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def main():
    diag = read_json(HERE / "diagnostics.json.gz")
    traces = read_json(HERE / "allocation-range.json.gz")
    loop = read_json(HERE / "loop-reports.json.gz")
    with gzip.open(ROOT / "results/retry_sample/frozen-runlts.jsonl.gz", "rt") as f:
        next(f)
        archive = {r["stdout"] for r in map(json.loads, f) if r["case"] == ["fp","core",0,0]}
    assert len(archive) == 2
    for byte in (0, 1):
        for mode in ("core", "off"):
            a, b = (diag[f"frozen-object-{mode}-{byte}-{i}"] for i in (1, 2))
            assert a == b
            assert "audit_filled_allocations=1" in a["stderr"]
            assert parse(a["stdout"])["instructions"] == "997741"
    assert archive == {diag[f"frozen-object-core-{b}-1"]["stdout"] for b in (0,1)}
    assert parse(diag["frozen-object-off-0-1"]["stdout"])["cond_misp"] == "1081"
    assert parse(diag["frozen-object-off-1-1"]["stdout"])["cond_misp"] == "1105"
    assert traces[1]["stdout"] == traces[-2]["stdout"]
    assert (traces[-2]["start"],traces[-2]["end"],traces[-2]["full"]) == (17,18,False)
    assert traces[-1]["stdout"] not in archive and traces[-1]["signature"] == [997741,156580,1107,26081,18445]
    rep = read_json(HERE / "frozen-repeat.json.gz")
    for key, contents in rep["reports"].items():
        assert hashlib.sha256(contents.encode()).hexdigest() == key
    runs = rep["runs"]
    assert all(r["stdout"] in rep["reports"] and r["stderr"] in rep["reports"] and r["returncode"] == 0 for r in runs)
    assert {rep["reports"][r["stdout"]] for r in runs if r["case"] == "core-0"} == archive
    for mode in ("off","core"):
        assert "3 errors from 3 contexts" in diag[f"native-{mode}"]["memcheck"]
        assert "0 errors from 0 contexts" in diag[f"cycwp-fixed-{mode}"]["memcheck"]
    assert all(diag[f"cycwp-fixed-perturb-{n}"]["stdout"] == diag["native-perturb-0"]["stdout"]
               for n in (0, 85, 170))
    for byte, expected in ((0, "158056"), (1, "158137")):
        original = diag[f"finite-full-{byte}"]["stdout"]
        assert original == diag[f"finite-full-{byte}-repeat"]["stdout"]
        assert parse(original)["cycles"] == expected
    intervention = read_json(HERE / "seed-ab.json.gz")
    assert len(intervention) == 12
    core_fp = {r["build"]: r for r in intervention if r["mode"] == "core" and r["trace"] == "fp"}
    assert parse(core_fp["stock"]["stdout"])["cond_misp"] == "1167"
    assert parse(core_fp["restored"]["stdout"])["cond_misp"] == "1172"
    assert core_fp["restored"]["stderr"].strip() == "private_seed_advances=182"
    normalized = lambda text: [s for s in text.splitlines() if not s.startswith("CycWP ")]
    assert len({tuple(normalized(diag[f"native-perturb-{b}"]["stdout"])) for b in (0,85,170)}) == 1
    for mode in ("prefix", "fp", "int-core", "int-default"):
        assert diag[f"asan-ubsan-{mode}"]["stderr"] == ""
    stock = [parse(loop[f"phased-oracle-{s}-stock"]["stdout"])["cond_misp"] for s in (0,1)]
    repaired = [parse(loop[f"phased-oracle-{s}-restored"]["stdout"])["cond_misp"] for s in (0,1)]
    assert stock == ["130","136"] and repaired == ["130","130"]
    print(f"PASS {len(runs)} fresh frozen launches, both historical whole-report identities,")
    print("controlled allocation fill, single-byte reduction, sanitizer and predictor-isolation controls.")


if __name__ == "__main__":
    main()
