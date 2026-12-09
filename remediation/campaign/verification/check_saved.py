"""Verify the retained offline demonstration, including regeneration of all figure digests."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
CAMPAIGN = HERE.parent
sys.path.insert(0, str(CAMPAIGN))
import analysis
import manifest
import native_smoke
import runner


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify(saved, scratch):
    plan_path = saved / "plan.json"
    plan = manifest.load_plan(plan_path)
    require(plan_path.read_bytes() == (CAMPAIGN / "examples/transport-plan.json").read_bytes(),
            "retained plan differs from standalone example")
    require(all(r["build"]["clean"] and r["build"]["source_revision"] ==
                (saved / "framework.commit").read_text().strip() for r in plan["runs"]), "source provenance")
    subprocess.run([sys.executable, HERE / "check_demo.py", plan_path, saved / "local", saved / "imported"],
                   check=True)
    assets = scratch / "assets"
    manifest.stage(CAMPAIGN / "fixtures/simulator.py", assets)
    manifest.collect_traces(manifest.REPO / "cbp2025/sample_traces", "samples", assets)
    imported = {}
    status = runner.coverage(plan, saved / "imported", assets, evidence=imported)
    require(status["complete"] and status == json.loads((saved / "collect.json").read_text())["coverage"],
            "import summary differs")
    require(runner.coverage(plan, saved / "local", assets) == json.loads((saved / "local-status.json").read_text()),
            "local summary differs")
    for rid, (receipt, _) in imported.items():
        origin = receipt["import"]["origin"]
        group, cluster, proc = origin["return"].split("-")[1:]
        stage = saved / "stage"
        witness = stage / "logs" / f"{cluster}.{proc}.replay.json"
        packet = stage / "packets" / origin["packet"]
        doc = json.loads(packet.read_text())
        require(manifest.sha256_file(witness) == origin["terminal_evidence_sha256"] and
                json.loads(witness.read_text()) == {"source": "offline-replay", "returned": origin["return"],
                    "submission_id": origin["submission_id"], "packet": origin["packet"], "exit_code": 0}
                and manifest.sha256_file(packet) + ".json" == origin["packet"]
                and doc["group"] == group == origin["group"] and doc["campaign_id"] == plan["campaign_id"]
                and doc["submission_id"] == origin["submission_id"] and rid in {r["run_id"] for r in doc["runs"]},
                f"packet or termination witness differs for {rid}")
    os.environ["MPLCONFIGDIR"] = str(scratch / "mpl")
    os.environ["XDG_CACHE_HOME"] = str(scratch / "cache")
    derived = scratch / "derived"
    analysis.derive(plan_path, saved / "local", assets, derived, plan["campaign_id"])
    expected = saved / "derived"
    require({p.name for p in expected.iterdir()} == {"runs.csv", "pairs.csv", "summary.csv", "provenance.json"},
            "incomplete retained derivation")
    for record in expected.iterdir():
        require(record.read_bytes() == (derived / record.name).read_bytes(), f"derived {record.name} differs")
    native_smoke.verify_outputs(saved / "native", "local-")
    build = json.loads((saved / "native/smoke_manifest.json").read_text())
    require(build["source_revision"] == native_smoke.SOURCE and build["trace_sha256"] == native_smoke.TRACE_SHA
            and build["elf_sha256"] == "989da17cab3dad553c370a8849a28645ebde2b9b10a9a2248beadf8ec5663a1e"
            and manifest.sha256_file(saved / "native/build.log") == build["build_log"], "wrong native evidence")
    print("PASS receipts, offline terminal witnesses, all derived hashes, native sample streams")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("saved", type=Path, help="directory containing the extracted local-transport archive")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        verify(args.saved.resolve(), Path(tmp))
