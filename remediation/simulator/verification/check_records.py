"""Cross-check committed native, diagnostic and intervention receipts without building."""
import csv
import gzip
import io
import json
from pathlib import Path
import subprocess
import sys

from trace_pairs import HERE, ROOT, START, counter, digest, git, read

# Receipts keep their original execution-time commit label.
FROZEN = "8079750fdc7740eae6ca6eeb91078636c0d7a178"
PUBLISHED = "773a3bfdc48dd0144030ec2d8f9f683312fbe8ac"


def archive(name):
    return json.loads(gzip.decompress((HERE / name).read_bytes()))


def run():
    old, reference = read(HERE / "checkpoint.jsonl.gz")
    new, corrected = read(HERE / "corrected.jsonl.gz")
    assert old["revision"] == START and new["revision"] == FROZEN
    for rec, published_revision in ((old, START), (new, PUBLISHED)):
        assert rec["source_tree"] == git("rev-parse", published_revision + ":cbp2025").decode().strip()
        for trace in ("int", "fp"):
            data = (ROOT / f"cbp2025/sample_traces/{trace}/sample_{trace}_trace.gz").read_bytes()
            assert rec["inputs"][trace]["gzip_sha256"] == digest(data)
            assert rec["inputs"][trace]["decoded_sha256"] == digest(gzip.decompress(data))
    audit = list(map(json.loads, gzip.open(ROOT / "audit/verification/revised.jsonl.gz", "rt")))
    assert old["build"]["binary_sha256"] == audit[0]["binary_sha256"]
    for trace in ("int", "fp"):
        for period in (0, 64):
            historic = next(row for row in audit[1:] if row["case"] == [trace, "oracle", period, 0])
            assert historic["stdout"] == reference[trace, "oracle-perfect", period]
    for label, report, revision in (("checkpoint", old, START), ("corrected", new, FROZEN)):
        for method in ("memcheck", "perturb"):
            data = archive(f"{label}-{method}.json.gz")
            assert data["revision"] == revision and data["tree"] == report["source_tree"]
            assert data["build"]["binary_sha256"] == report["build"]["binary_sha256"]
            for row in data["rows"]:
                assert counter(row["stdout"], "instructions") == 10000
                if method == "memcheck":
                    assert row["exit_code"] == (97 if label == "checkpoint" else 0)
                    assert ("ERROR SUMMARY: 0 errors" in row["memcheck"]) == (label == "corrected")
                else:
                    assert row["exit_code"] == 0 and row["stderr"] == ""
            if method == "perturb":
                for mode in ("off", "core"):
                    reports = [r for r in data["rows"] if r["label"] == mode]
                    assert {r["env"]["MALLOC_PERTURB_"] for r in reports} == {"0", "85", "170"}
                    assert len({r["stdout"] for r in reports}) == (3 if label == "checkpoint" else 1)
    for name in ("probe-handoff.json.gz", "store-sensitivity.json.gz", "corrected-sanitized.json.gz"):
        assert archive(name)["revision"] == FROZEN
    sanitized = archive("corrected-sanitized.json.gz")
    assert sanitized["tree"] == new["source_tree"] and sanitized["build"]["binary_sha256"] != new["build"]["binary_sha256"]
    for row in sanitized["rows"]:
        mode = "oracle-perfect" if row["label"] == "oracle" else "tage-stride-W20-real"
        assert row["stdout"] == corrected["int", mode, 64] and not row["stderr"] and row["exit_code"] == 0
    intervention = archive("store-sensitivity.json.gz")
    assert intervention["inputs"] == new["inputs"] and intervention["build"]["binary_sha256"] != new["build"]["binary_sha256"]
    for row in intervention["rows"]:
        assert not row["stderr"] and row["exit_code"] == 0
        assert tuple(row["case"]) in corrected and counter(row["stdout"], "cycles") > 0
    timeline = archive("compact-llc.json.gz")
    assert timeline["binary_sha256"] == new["build"]["binary_sha256"]
    assert timeline["trace_sha256"] == new["inputs"]["compact"]["gzip_sha256"]
    assert [r["period"] for r in timeline["rows"]] == [0, 64]
    for row, key in zip(timeline["rows"], ("p0_lookup", "p64_lookup")):
        assert row["stdout"] == corrected["compact", "loop", row["period"]]
        assert " ".join(timeline[key]) in row["events"].splitlines()
    assert timeline["p0_lookup"][1] == "ALLOC" and timeline["p64_lookup"][1] == "HIT"
    handoff = archive("probe-handoff.json.gz")["rows"]
    assert handoff["pristine"]["build"]["binary_sha256"] == new["build"]["binary_sha256"]
    got = subprocess.check_output([sys.executable, HERE / "trace_pairs.py", "compare",
                                   HERE / "checkpoint.jsonl.gz", HERE / "corrected.jsonl.gz"])
    assert got == (HERE / "pairs.csv").read_bytes()
    assert len(list(csv.DictReader(io.StringIO(got.decode())))) == 2 * len(corrected)
    print("PASS both source/ELF identities, four historical full reports, 84 fresh reports, "
          "complete cohort, repeats, conservation, heap controls, origins, sanitized equivalence, interventions and CSV.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Python assertions are required")
    run()
