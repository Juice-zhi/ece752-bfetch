"""Local failure-injection tests of archive comparison, matrix and batch restart gates."""
from contextlib import redirect_stdout
import gzip
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check_retry_traces as matrix
from parse_logs import parse
import retry_archive as history

def capture(fn, *args):
    output = io.StringIO()
    with redirect_stdout(output):
        fn(*args)
    return output.getvalue()

def mutate_log(path, old, new):
    s = path.read_text()
    assert s.count(old) == 1
    path.write_text(s.replace(old, new))

def check_archive(tmp):
    groups = {"nopf": "round1/nopf", "p0": "main_v5/bf_oracle", "p64": "main_v2/bf_oracle"}
    rows = history.collect()
    for row in rows[:16]:
        key = Path(row["trace"]).with_suffix(".log")
        for group, folder in groups.items():
            target = tmp/group/key
            target.parent.mkdir(exist_ok=True,parents=True)
            target.write_bytes((ROOT/"results"/folder/key).read_bytes())
    true = capture(history.compare_rerun,rows,tmp)
    assert "rerun p64: geometric mean gain +22.7497%" in true
    print("Stock rerun reader on 48 archived oracle-control paths: agrees with published selected means.")
    a = tmp/"p64/infra/infra_8_trace.log"
    b = tmp/"p64/infra/infra_5_trace.log"
    assert parse(a.read_text())["instructions"] == parse(b.read_text())["instructions"] == "40000016"
    first, second = a.read_bytes(),b.read_bytes()
    a.write_bytes(second)
    b.write_bytes(first)
    swapped = capture(history.compare_rerun,rows,tmp)
    assert "rerun p64: geometric mean gain +22.7497%" in swapped
    print("Swapped same-length p64 inputs infra_8/infra_5: rerun reader accepts both. Aggregate unchanged despite wrong rows.")
    a.write_bytes(first)
    b.write_bytes(second)
    mutate_log(a, "FETCH_WIDTH = 16", "FETCH_WIDTH = 1")
    mutate_log(a, "PIPELINE_FILL_LATENCY = 10", "PIPELINE_FILL_LATENCY = 50")
    mutate_log(a, "EOF\n", "")
    assert capture(history.compare_rerun,rows,tmp) == true
    print("Changed FETCH_WIDTH=1, PIPELINE_FILL_LATENCY=50, removed EOF in one p64 input: rerun comparison output unchanged.")
    n = tmp/"nopf/infra/infra_8_trace.log"
    mutate_log(n, "PERFECT_CACHE = 0", "PERFECT_CACHE = 1")
    assert capture(history.compare_rerun,rows,tmp) == true
    print("Changed no-prefetch denominator to PERFECT_CACHE=1: rerun comparison output unchanged.")
    a.write_bytes(first)
    mutate_log(a, "BFETCH_PROBE_PERIOD = 64", "BFETCH_PROBE_PERIOD = 0")
    try:
        capture(history.compare_rerun, rows,tmp)
    except ValueError:
        print("Wrong probe period in one p64 header: correctly rejected.")
    else:
        raise AssertionError("expected probe period error")

def check_matrix(tmp):
    evidence = ROOT/"results/retry_sample"
    ref = evidence/"native-reference.jsonl.gz"
    current = evidence/"native-revised.jsonl.gz"
    records = [json.loads(line) for line in gzip.open(current,"rt")]
    altered = tmp/"modified.jsonl.gz"
    # Preserve all archived stdout; inject an unsuccessful finish and inconsistent invocation.
    records[1]["exit_code"] = 17
    records[1]["argv"] = ["wrong_program", "wrong_trace"]
    with gzip.open(altered,"wt") as out:
        for row in records:
            print(json.dumps(row), file=out)
    print("Stock matrix on inconsistent exit_code=17 / argv: " +
          capture(matrix.compare,SimpleNamespace(reference=ref,revised=altered)).strip())
    # First legacy scalar and last retry scalar can come from different invocations.
    enabled = next(r for r in records[1:] if r["case"]==["int","oracle",64,0])
    disabled = next(r for r in records[1:] if r["case"]==["int","oracle",0,0])
    row = parse(enabled["stdout"]+disabled["stdout"])
    assert row["cycles"] == parse(enabled["stdout"])["cycles"]
    assert row["retry_issued"] == parse(disabled["stdout"])["retry_issued"] == "0"
    print(f"Concatenated p64+p0 stdout: parse reports first cycles={row['cycles']} and last retry issued=0.")

def check_batch(tmp):
    # Rebase only hard-coded /proj locations. Launch unmodified control flow with a failing stand-in.
    fixture = tmp/"proj"
    script = (ROOT/"scripts/run_main.sh").read_text().replace("/proj/",str(fixture)+"/")
    runner = tmp/"run_main.sh"
    runner.write_text(script)
    bindir = fixture/"bin"; bindir.mkdir(parents=True)
    trace = fixture/"traces/int/T.gz"; trace.parent.mkdir(parents=True)
    trace.touch()
    binary = bindir/"cbp_fixture"
    binary.write_text('#!/bin/sh\necho attempt >> attempts\nexit 17\n')
    binary.chmod(0o700)
    def launch(period):
        import os
        return subprocess.run(["bash",runner,"1","fixture",f"probe={period}"], cwd=tmp, text=True,
                              env={**os.environ, "CONFIGS":"bf_oracle"},capture_output=True)
    first = launch(0)
    assert first.returncode == 0 and "FAILED" in first.stdout and "0 logs" in first.stdout
    print("run_main.sh: child exit 17, driver exit 0, 0 logs, FAILED reported.")
    second = launch(0)
    assert second.returncode == 0 and "FAILED" not in second.stdout and "0 logs" in second.stdout
    assert (fixture/"traces/attempts").read_text().splitlines() == ["attempt"]
    print("Restart with leftover .tmp: exit 0, 0 logs, no child launch and no failure warning.")
    directory = fixture/"results/main_fixture/bf_oracle/int"
    (directory/"T.log.tmp").unlink()
    binary.write_text('#!/bin/sh\necho "$@"\necho IPC=example\n')
    assert launch(0).returncode == launch(64).returncode == 0
    assert "probe=0 " in (directory/"T.log").read_text() and "probe=64" not in (directory/"T.log").read_text()
    print("Same TAG rerun with changed -K probe=64: old p0 stdout with IPC prefix silently reused.")

def main():
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        check_archive(tmp)
        check_matrix(tmp)
        check_batch(tmp)

if __name__ == "__main__":
    main()
