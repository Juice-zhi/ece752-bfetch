"""Exercise the advertised sample submit file in a local temporary staging directory only."""
import argparse
from contextlib import chdir
import gzip
import hashlib
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

import htcondor
import classad

ROOT = Path(__file__).resolve().parents[2]

def run_gate(stage):
    return subprocess.run([sys.executable, ROOT/"scripts/check_sample_submit.py"], cwd=stage,
                          text=True, capture_output=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("static_binary", type=Path)
    p.add_argument("raw", type=Path, help="new directory for compact full stdout/stderr")
    args = p.parse_args()
    exe = args.static_binary.resolve()
    raw = args.raw.resolve()
    raw.mkdir()
    assert os.environ.get("CONDOR_CONFIG") == "/dev/null"
    print(htcondor.version())
    print("binary_sha256", hashlib.sha256(exe.read_bytes()).hexdigest())
    print("original_doc_static_sha256 575e6cba81b334280238a5ad2439a62c3fe20dd70a1e7b92aa8d0a08242afd8d")
    trace = ROOT/"cbp2025/sample_traces/int/sample_int_trace.gz"
    print("trace_sha256", hashlib.sha256(trace.read_bytes()).hexdigest())
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "stage"
        execute = Path(tmp) / "execute"
        stage.mkdir(); execute.mkdir()
        shutil.copy2(exe, stage/"cbp-static")
        shutil.copy2(trace, stage/trace.name)
        shutil.copy2(ROOT/"scripts/sample.sub", stage/"sample.sub")
        gate = run_gate(stage)
        assert gate.returncode == 0, gate.stderr
        print("stock Submit.jobs validator: PASS")
        ad = classad.parseOne(gate.stdout)
        print("args", ad["Args"])
        print("resources", ad["RequestCpus"], ad["RequestMemory"], ad["RequestDisk"], "(CPU, MiB, KiB)")
        for key in ("Cmd", "TransferInput", "Out", "Err", "UserLog"):
            print(key, Path(ad[key]).name)
        # Stage by basename and run with empty job directory, exactly the stock args.
        shutil.copy2(stage/ad["TransferInput"], execute/ad["TransferInput"])
        shutil.copy2(ad["Cmd"], execute/"cbp-static")
        enabled_text = (stage/"sample.sub").read_text().replace("width=4 ", "width=4,probe=64 ")
        with chdir(stage):
            enabled_ad, = htcondor.Submit(enabled_text).jobs()
        manifest = ("Cmd", "TransferInput", "ShouldTransferFiles", "WhenToTransferOutput",
                    "RequestCpus", "RequestMemory", "RequestDisk")
        assert all(ad[key] == enabled_ad[key] for key in manifest)
        print("enabled Submit.jobs args", enabled_ad["Args"])
        for period in (0, 64):
            flags = shlex.split((enabled_ad if period else ad)["Args"])
            completed = subprocess.run(["./cbp-static", *flags], cwd=execute, capture_output=True, text=True, check=True)
            assert f"BFETCH_PROBE_PERIOD = {period}\n" in completed.stdout
            fields = ("instructions","cycles","Retry eligible","Retry issued","Retry blocked to allowed")
            values = [int(re.search(rf"^{field}\s*[=:]\s*(\d+)$", completed.stdout, re.M)[1]) for field in fields]
            assert values[0] == 997301 and (period == 0 and values[3] == 0 or period and values[3] > 0)
            print(f"period={period} " + ", ".join(f"{n}={v}" for n,v in zip(fields,values)))
            name = "sample-ad-default" if not period else "sample-ad-plus-probe64"
            for label, data in (("stdout", completed.stdout), ("stderr", completed.stderr)):
                (raw / f"{name}.{label}.gz").write_bytes(gzip.compress(data.encode(), mtime=0))
        # See which gates catch deliberate integrity problems without executing the substituted item.
        (stage/"sample.sub").write_text((stage/"sample.sub").read_text().replace("width=4 ", "width=4,probe=64 "))
        assert run_gate(stage).returncode != 0
        print("stock validator with explicit probe=64: REJECTED (hard-coded Args)")
        shutil.copy2(ROOT/"scripts/sample.sub", stage/"sample.sub")
        (stage/trace.name).write_bytes(b"")
        assert run_gate(stage).returncode == 0
        print("stock validator with empty input file: ACCEPTED (presence check)")
        shutil.copy2(trace, stage/trace.name)
        shutil.copy2("/bin/true", stage/"cbp-static")
        assert run_gate(stage).returncode == 0
        print("stock validator with wrong executable /bin/true: ACCEPTED (permission check)")
        (stage/trace.name).unlink()
        assert run_gate(stage).returncode != 0
        print("stock validator with missing input: REJECTED")

if __name__ == "__main__":
    main()
