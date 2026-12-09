"""Intervene on one modeled restriction in a scratch executable to explain whole-trace timing."""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
import tempfile
from trace_pairs import build, cases, check, conservation, counter, git, prepare_inputs, safe_extract

# Unknown older stores gate a load until their modeled AGEN. The diagnostic
# knows their as-yet-unavailable address and length, but still waits when
# byte ranges overlap. The modular distance test includes wraparound.
ORIGINAL = "bool blocked = inst.is_load && !unknown_stores.empty() && *unknown_stores.begin() < op->seq;"
ORACLE = """bool blocked = false;
      if (inst.is_load) {
         for (auto seq : unknown_stores) {
            if (seq >= op->seq) break;
            const auto &older = window.at(seq - window.front()->seq)->inst;
            if (inst.addr - older.addr < older.size || older.addr - inst.addr < inst.size) {
               blocked = true;
               break;
            }
         }
      }"""


def run(revision, output):
    revision = git("rev-parse", revision + "^{commit}").decode().strip()
    rows = []
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        source = safe_extract(revision, work)
        path = source / "lib/uarchsim.cc"
        text = path.read_text()
        assert text.count(ORIGINAL) == 1
        path.write_text(text.replace(ORIGINAL, ORACLE))
        binary, info = build(source)
        inputs = prepare_inputs(work, source)
        for trace, mode, period, flags in cases():
            if (trace, mode) not in (("int", "oracle-perfect"), ("fp", "tage-stride-W20-real"),
                                      ("int", "no-prefetch-real"), ("fp", "no-prefetch-real")):
                continue
            argv = [*flags, trace + ".gz"]
            result = subprocess.run([binary, *argv], cwd=work, capture_output=True, text=True)
            row = dict(case=[trace, mode, period], argv=argv, stdout=result.stdout, stderr=result.stderr,
                       exit_code=result.returncode)
            check(row)
            if mode != "no-prefetch-real":
                conservation(row["stdout"])
            rows.append(row)
            print(*row["case"], counter(row["stdout"], "cycles"), flush=True)
    output.write_bytes(gzip.compress(json.dumps(dict(revision=revision, original=ORIGINAL, intervention=ORACLE,
        inputs=inputs, build=info, rows=rows)).encode(), mtime=0))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("revision")
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    if not __debug__:
        cli.error("Python assertions are required")
    run(args.revision, args.output)
