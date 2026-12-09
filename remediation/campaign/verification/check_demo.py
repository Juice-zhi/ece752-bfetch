"""Independent read-only cross-check of the eight synthetic local/offline demo cells."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


CAMPAIGN = Path(__file__).resolve().parents[1]
SAMPLES = {
    "fp/sample_fp_trace.gz": (997741, 1235871, "2bb41fdbd05e67c4f2cc40edfab9a963d2d1c101b4492e7771bb5cc085d2ce2c"),
    "int/sample_int_trace.gz": (997301, 1398973, "b0f1389085ff737b813b58e03950e45060df29e58cf1433b07f9556800edd810"),
}
CONFIGS = {("bfetch", "oracle", 0), ("bfetch", "oracle", 64), ("none", "none", 0), ("stride", "none", 0)}
ARGV = ["./simulator", "--campaign-input", "run.json", "trace.gz"]


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate metadata or report key")
    return obj


def read(data):
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def id_without(obj, key):
    return digest(canonical({name: value for name, value in obj.items() if name != key}))


def config(obj):
    return obj["prefetch"], obj["predictor"], obj["retry_period"]


def streams(root, run, imported):
    rid = run["run_id"]
    base = root / "runs" / rid
    require(not (base / "conflict.json").exists(), f"{rid}: conflicting outcomes")
    ptr = read((base / "current.json").read_bytes())
    require(ptr["schema"] == "bfetch-current-v1" and ptr["run_id"] == rid, f"{rid}: pointer")
    aid = ptr["attempt_id"]
    require(isinstance(aid, str) and re.fullmatch("[0-9a-f]{32}", aid), f"{rid}: attempt ID")
    attempt = base / "attempts" / aid
    require((attempt / "run.json").read_bytes() == canonical(run), f"{rid}: saved manifest")
    raw_receipt = (attempt / "receipt.json").read_bytes()
    require(digest(raw_receipt) == ptr["receipt_sha256"], f"{rid}: receipt SHA-256")
    receipt = read(raw_receipt)
    require(receipt["schema"] == "bfetch-receipt-v1" and receipt["state"] == "valid"
            and type(receipt["exit_code"]) is int and receipt["exit_code"] == 0
            and receipt["run_id"] == rid and receipt["attempt_id"] == aid and receipt["argv"] == ARGV
            and receipt["build_sha256"] == run["build"]["sha256"]
            and receipt["trace_sha256"] == run["trace"]["sha256"], f"{rid}: invalid receipt")
    if imported:
        source = (attempt / "imported-receipt.json").read_bytes()
        origin = receipt["import"]["origin"]
        require(origin["mode"] == "offline-replay" and re.fullmatch("[0-9a-f]{64}", origin["terminal_evidence_sha256"])
                and digest(source) == receipt["import"]["receipt_sha256"], f"{rid}: replay origin")
        original = read(source)
        require(original["import"] is None and canonical({**original, "attempt_id": aid, "import": receipt["import"]})
                == canonical(receipt), f"{rid}: inconsistent import")
    else:
        require(receipt["import"] is None, f"{rid}: expected direct local execution")
    raw = tuple((attempt / stream).read_bytes() for stream in ("stdout", "stderr"))
    require(tuple(map(digest, raw)) == (receipt["stdout_sha256"], receipt["stderr_sha256"]), f"{rid}: raw byte hash")
    report = read(raw[0])
    trace = run["trace"]
    total = trace["instructions"]
    require(report["schema"] == "bfetch-report-v2" and report["purpose"] == "transport"
            and report["run_id"] == rid and report["argv"] == ARGV and report["trace"] == trace
            and report["binary_sha256"] == run["build"]["sha256"]
            and canonical(report["effective"]) == canonical(run["effective"])
            and report["termination"] == {"reason": "clean-eof", "decoded_records": total, "retired_instructions": total}
            and report["metrics"]["instructions"] == total, f"{rid}: raw identity, count or configuration")
    issued = report["metrics"]["retry_issued"]
    require(type(issued) is int and (issued > 0 if run["effective"]["retry_period"] == 64 else issued == 0),
            f"{rid}: synthetic retry issue control")
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plan", "local", "imported"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    plan = read(args.plan.read_bytes())
    m = plan["matrix"]
    require(plan["schema"] == "bfetch-plan-v2" and id_without(plan, "campaign_id") == plan["campaign_id"]
            and m["population"] == "samples" and m["purpose"] == "transport", "demo plan identity")
    traces = []
    for name, (count, size, sha) in SAMPLES.items():
        data = (CAMPAIGN.parents[1] / "cbp2025/sample_traces" / name).read_bytes()
        require(len(data) == size and digest(data) == sha, f"bundled sample mismatch: {name}")
        traces.append(dict(name=name, instructions=count, bytes=size, sha256=sha))
    require(m["traces"] == traces and len(m["configs"]) == 4 and {config(c) for c in m["configs"]} == CONFIGS
            and all(set(c) == {"prefetch", "predictor", "retry_period"} and type(c["retry_period"]) is int
                    for c in m["configs"]),
            "declared samples or demo arms differ")
    fixture = (CAMPAIGN / "fixtures/simulator.py").read_bytes()
    require(digest(fixture) == m["build"]["sha256"] and len(fixture) == m["build"]["bytes"], "fixture binary differs")
    runs = plan["runs"]
    ids = {run["run_id"] for run in runs}
    cells = {(run["trace"]["name"], config(run["effective"])) for run in runs}
    require(len(ids) == len(runs) == 8 and cells == {(t, c) for t in SAMPLES for c in CONFIGS}, "demo coverage")
    for root in (args.local, args.imported):
        require({r.name for r in root.iterdir()} == {"runs"} and {r.name for r in (root / "runs").iterdir()} == ids,
                f"unexpected or missing result entries in {root}")
    for run in runs:
        rid = run["run_id"]
        require(id_without(run, "run_id") == rid and run["purpose"] == "transport" and run["argv"] == ARGV
                and run["trace"] in traces and run["requested"] in m["configs"]
                and config(run["requested"]) == config(run["effective"]) and run["build"] == m["build"],
                f"{rid}: unexpected manifest")
        require(streams(args.local, run, False) == streams(args.imported, run, True), f"{rid}: replay byte mismatch")
    print(f"{plan['campaign_id']}  8/8 local and offline replay cells verified; stdout and stderr byte-identical")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError) as error:
        sys.exit(f"demo cross-check failed: {error}")
