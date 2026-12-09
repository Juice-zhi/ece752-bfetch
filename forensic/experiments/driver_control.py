"""Run the imported batch logic against a deterministic exit-17 child and a healthy child.

Only substitutes its fixed /proj paths and in the diagnostic arm propagates the
failure at its origin. No original output is touched. Records invocations/stdout.
"""
import os
from pathlib import Path
import subprocess
import tempfile

REV = "9dd961f14ff42f6145f684d0d5489df379c98d49"
source = subprocess.check_output(["git", "show", REV + ":scripts/run_main.sh"], text=True)
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    failed = 'echo "FAILED $cfg $trace"'
    assert source.count(failed) == 1
    for control, change, child in (("import", False, 17), ("propagate", True, 17), ("success", True, 0)):
        path = base / control
        (path / "traces/web").mkdir(parents=True)
        (path / "traces/web/probe.gz").touch()
        (path / "bin").mkdir()
        binary = path / "bin/cbp_control"
        binary.write_text(f'#!/bin/sh\necho IPC=fixture\nexit {child}\n')
        binary.chmod(0o700)
        program = source.replace("/proj/", str(path) + "/")
        if change:
            program = program.replace(failed, 'return "$?"')
        (path / "driver.sh").write_text(program)
        cmd = ["bash", path/"driver.sh", "1", "control", "probe=64"]
        p = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, "CONFIGS": "bf_oracle"})
        print(f"{control}: child={child} driver={p.returncode} stdout={p.stdout.strip()!r}")
        assert p.returncode == (123 if change and child else 0)
        assert len(list(path.rglob("*.log"))) == (1 if not child else 0)
