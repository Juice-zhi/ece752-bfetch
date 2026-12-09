"""Check an exact release ELF against fingerprinted ideal-disjoint integrated observer runs."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess as sp
import tempfile

ROOT = Path(__file__).resolve().parents[3]


def check(exe, reference, target, build=None):
    with tempfile.TemporaryDirectory() as tmp:
        ref = json.loads(gzip.decompress(reference.read_bytes()))
        rows = []
        phased = Path(tmp) / "phased.gz"
        sp.run(["python3", ROOT/"audit/predictors/loop_trace.py", phased, "phased"], check=True)
        for row in ref["runs"]:
            kind = row["kind"]
            trace = phased if kind == "phased" else ROOT/f"cbp2025/sample_traces/{kind}/sample_{kind}_trace.gz"
            assert hashlib.sha256(trace.read_bytes()).hexdigest() == row["trace_sha256"]
            cmd = [str(exe.resolve()), *row["args"][:-1], str(trace)]
            r = sp.run(cmd, check=True, text=True, capture_output=True)
            assert not r.stderr and r.stdout == row["stdout"], (kind,row["shadow"])
            rows.append(dict(kind=kind, shadow=row["shadow"], command=cmd,
                             stdout_sha256=hashlib.sha256(r.stdout.encode()).hexdigest()))
        assert {(r["kind"],r["shadow"]) for r in rows} == {(t,s) for t in ("fp","int","phased") for s in (0,1,2)}
        result = dict(reference_revision=ref["revision"], executable=hashlib.sha256(exe.read_bytes()).hexdigest(),
                      reference_sha256=hashlib.sha256(reference.read_bytes()).hexdigest(), runs=rows)
        if build:
            receipt = json.loads(build.read_bytes())
            assert (receipt["bytes"], receipt["sha256"]) == (exe.stat().st_size, result["executable"])
            tree = sp.check_output(["git", "rev-parse", receipt["source_revision"]+"^{tree}"],
                                   cwd=ROOT, text=True).strip()
            assert tree == receipt["source_tree"]
            result.update(revision=receipt["source_revision"], source_tree=tree,
                          build_file_sha256=hashlib.sha256(build.read_bytes()).hexdigest())
        target.write_text(json.dumps(result, indent=2) + "\n")
    print(f"{len(rows)} exact ELF stdout checks passed")


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("binary", type=Path)
    a.add_argument("reference", type=Path)
    a.add_argument("output", type=Path)
    a.add_argument("--build", type=Path, help="receipt for the executing binary")
    args = a.parse_args()
    check(args.binary, args.reference, args.output, args.build)
