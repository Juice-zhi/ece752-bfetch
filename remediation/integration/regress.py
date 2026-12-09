"""Run shared, decoder and predictor regressions against a sealed candidate build."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
A = Path("remediation/simulator/tests")
TEST = Path("remediation/integration/tests")


def verify(work, output):
    build = json.loads((work / "build.json").read_text())
    image = work / "assets" / build["sha256"]
    if hashlib.sha256(image.read_bytes()).hexdigest() != build["sha256"]:
        raise ValueError("candidate digest mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "simulator"
        shutil.copyfile(image, exe)
        exe.chmod(0o500)
        py = sys.executable
        commands = [[py, A/(n+".py"), exe] for n in (
            "core_timeline", "store_timeline", "branch_direction", "ic_hierarchy",
            "touch_sources", "lane_throughput", "shared", "check_cache_figure")]
        commands += [[py, TEST/(n+".py"), exe] for n in (
            "memory_policy", "vector_slices", "forensic_stores", "predictor_policies")]
        commands += [[py, TEST/"native_decoder.py"],
                     [py, TEST/"native_manifest.py", work/"build.json", work/"assets"],
                     ["bash", A/"check_resolved_history.sh"],
                     [py, A/"check_bfetch_pipeline.py", "--mutations"],
                     [py, TEST/"predictor_mutants.py"]]
        rows = []
        for cmd in commands:
            r = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
            rows.append(dict(argv=list(map(str, cmd)), returncode=r.returncode,
                             stdout=r.stdout, stderr=r.stderr))
            print(Path(cmd[1]).name, r.returncode, flush=True)
        output.write_text(json.dumps(dict(source=build["source_revision"],
                          binary_sha256=build["sha256"], runs=rows),indent=2)+"\n")
        if any(r["returncode"] for r in rows):
            raise SystemExit("regression failure; see transcript")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    verify(a.work.resolve(), a.output)
