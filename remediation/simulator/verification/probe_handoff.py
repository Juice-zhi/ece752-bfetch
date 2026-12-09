"""Kill dropped-provenance and wrong-owner mutants at the real driver/L1 handoff."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from trace_pairs import GENERATE, build, cases, conservation, counter, digest, git, safe_extract


def run_test(revision, output):
    revision = git("rev-parse", revision + "^{commit}").decode().strip()
    original = "L1.request(cycle, p.address, kind, p.pc, p.probe);"
    mutations = dict(pristine=original,
                     drop_origin="L1.request(cycle, p.address, kind, p.pc, false);",
                     replace_owner="L1.request(cycle, p.address, kind, p.pc ^ 0x400000, p.probe);")
    rows = {}
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        source = safe_extract(revision, work)
        trace = work / "loop.gz"
        subprocess.run([sys.executable, GENERATE, trace, "--phase", "always-stable"], check=True)
        path = source / "lib/uarchsim.cc"
        text = path.read_text()
        assert text.count(original) == 1
        for name, replacement in mutations.items():
            path.write_text(text.replace(original, replacement))
            binary, info = build(source)
            # The first useful probe on this single static load should reopen its gate.
            flags = next(flags for t, mode, p, flags in cases() if t == "stable" and p == 64)
            flags[-1] += ",filterinit=0"
            argv = [str(binary), *flags, str(trace)]
            result = subprocess.run(argv, capture_output=True, text=True)
            rows[name] = dict(replacement=replacement, build=info, argv=argv, stdout=result.stdout,
                              stderr=result.stderr, exit_code=result.returncode)
        info = dict(revision=revision, tree=git("rev-parse", revision + ":cbp2025").decode().strip(),
                    original=original, trace_sha256=digest(trace.read_bytes()), rows=rows)
    output.write_bytes(gzip.compress((json.dumps(info) + "\n").encode(), mtime=0))
    assert len({r["build"]["binary_sha256"] for r in rows.values()}) == 3
    for row in rows.values():
        assert row["exit_code"] == 0 and not row["stderr"]
        assert counter(row["stdout"], "instructions") == 10082

    pristine = rows["pristine"]["stdout"]
    dropped = rows["drop_origin"]["stdout"]
    wrong = rows["replace_owner"]["stdout"]
    conservation(pristine)
    conservation(wrong)
    assert counter(pristine, "Retry issued") == counter(pristine, "Retry useful") == 1
    assert counter(pristine, "Retry recovered PCs later allowed") == 1
    assert counter(dropped, "Retry issued") == counter(pristine, "Retry issued")
    assert counter(dropped, "Retry useful") == 0
    try:
        conservation(dropped)
    except AssertionError:
        pass
    else:
        raise AssertionError("lost provenance passed issued/outcome conservation")
    def architectural_lines(stdout):
        return [line for line in stdout.splitlines() if not line.startswith("Retry ")]
    assert architectural_lines(pristine) == architectural_lines(dropped)
    assert counter(wrong, "Retry recovered PCs later allowed") == 0
    assert counter(wrong, "Prefetches issued") < counter(pristine, "Prefetches issued")
    for name, row in rows.items():
        print(name, {key: counter(row["stdout"], key) for key in
              ("cycles", "Prefetches issued", "Retry issued", "Retry useful", "Retry recovered PCs later allowed")})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("revision")
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    if not __debug__:
        cli.error("Python assertions are required")
    run_test(args.revision, args.output)
