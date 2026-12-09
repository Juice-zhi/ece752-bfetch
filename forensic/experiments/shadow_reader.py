"""A missing-arm and unequal-denominator control on the historical summary script."""
import subprocess
import tempfile
from pathlib import Path

args = ["python3", "scripts/shadow_summary.py"]
csvs = ["results/round1/runs.csv", "results/main_v1/runs.csv"]
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for name in ("tage", "runlts"):
        (root / name).mkdir()
    def report(name):
        p = subprocess.run([*args, str(root), *csvs], text=True, capture_output=True, check=True)
        print(name, "exit", p.returncode, p.stdout.rstrip(), sep="\n")
        return p.stdout
    assert "0 traces" in report("missing")
    def fixture(arm, n, ok):
        (root/arm/"example.log").write_text(f"Shadow core predictor at depth 0-0 : {n} checked, {ok} correct\n")
    fixture("tage", 10, 5)
    fixture("runlts", 10, 5)
    assert "50.000%" in report("matched")
    fixture("runlts", 30, 10)
    assert "200.000%" in report("different branch counts")
