"""Replay a pinned simulator, logging architectural callbacks during actual multi-cycle walks."""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[3]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace(path, old, new):
    s = path.read_text()
    assert s.count(old) == 1, old
    path.write_text(s.replace(old, new))


def arch_lines(report):
    return [s for s in report.splitlines() if not s.startswith(("Shadow register values", "Shadow core predictor"))]


def run(revision, output, memory):
    revision = sp.check_output(["git", "rev-parse", revision + "^{commit}"], text=True, cwd=ROOT).strip()
    with tempfile.TemporaryDirectory(prefix="integrated-predictor-") as tmp:
        tmp = Path(tmp)
        # The instrument and input generator belong to the historical evidence set.
        with tarfile.open(fileobj=io.BytesIO(sp.check_output([
                "git", "archive", revision, "cbp2025", "audit/predictors/loop_trace.py",
                "remediation/predictors/tests/tage_digest.h", "remediation/predictors/tests/integration_probe.h"
        ], cwd=ROOT))) as ar:
            ar.extractall(tmp, filter="data")
        sim = tmp / "cbp2025"
        archive = {"revision": revision, "tree": sp.check_output(
            ["git", "rev-parse", revision + ":cbp2025"], text=True, cwd=ROOT).strip(),
            "toolchain": sp.check_output(["g++", "--version"], text=True), "builds": {}, "runs": []}
        sp.run(["make", "clean"], cwd=sim, check=True, stdout=sp.DEVNULL)
        build = ["make", "-j2", "cbp"]
        for name in ("native", "diagnostic"):
            if name == "diagnostic":
                a = sim / "cond_branch_predictor_interface.cc"
                for h in ("tage_digest.h", "integration_probe.h"):
                    shutil.copyfile(tmp / "remediation/predictors/tests" / h, sim / h)
                replace(a, "#include <cassert>", '''#include <cassert>
#include "tage_digest.h"
#include "integration_probe.h"
static uint64_t walk_steps, interleaved, previous_id, previous_cycle, previous_events;''')
                replace(a, "    bool supports_isolated_observation()", '''    void register_inputs(const ProjectedRegisterSource *, uint64_t id, uint64_t pc,
                         uint64_t depth, uint64_t cycle) override {
        ++walk_steps;
        interleaved += (depth && id == previous_id && cycle > previous_cycle && probe::events > previous_events);
        previous_id = id; previous_cycle = cycle; previous_events = probe::events;
    }
    bool supports_isolated_observation()''')
                for anchor, ev in [
                    ("    return my_prediction;", "probe::event('P',seq_no,piece,pc,my_prediction,pred_cycle,0);"),
                    ("        cond_predictor_impl.history_update(seq_no, piece, pc, resolve_dir, next_pc);",
                     "probe::event('H',seq_no,piece,pc,(br_type << 2) | (pred_dir << 1) | resolve_dir,next_pc,0);"),
                    ("            cond_predictor_impl.update(seq_no, piece, pc, _resolve_dir, pred_dir, _next_pc);",
                     "probe::event('U',seq_no,piece,pc,(pred_dir << 1) | _resolve_dir,_next_pc,execute_cycle);")
                ]:
                    if "return" in anchor:
                        replace(a, anchor, ev + "\n" + anchor)
                    else:
                        replace(a, anchor, anchor + "\n" + ev)
                replace(a, "    cbp2016_tage_sc_l.terminate();", '''    probe::checkpoint();
    std::fprintf(stderr, "WALK %" PRIu64 " %" PRIu64 "\\n", walk_steps, interleaved);
    cbp2016_tage_sc_l.terminate();''')
            r = sp.run(build, cwd=sim, check=True, text=True, stdout=sp.PIPE, stderr=sp.STDOUT)
            shutil.copy(sim / "cbp", tmp / name)
            archive["builds"][name] = {"sha256": sha(tmp / name), "stdout": r.stdout, "command": build}
        traces = {"phased": tmp / "phased.gz"}
        sp.run(["python3", tmp / "audit/predictors/loop_trace.py", traces["phased"], "phased"], check=True)
        for kind in ("int", "fp"):
            traces[kind] = sim / f"sample_traces/{kind}/sample_{kind}_trace.gz"
        for kind, trace in traces.items():
            control = None
            for mode in (0, 1, 2):
                args = ["-N", "-B", "oracle", "-L", "8", "-K", f"brtc=4096,mht=2048,width=1,probe=64,shadow={mode}", str(trace)]
                if memory:
                    args = ["--memory-disambiguation", memory, *args]
                results = {}
                for name in ("native", "diagnostic"):
                    proc = sp.run([tmp/name, *args], capture_output=True, text=True, check=True, env={**os.environ,"LC_ALL":"C"})
                    results[name] = proc
                assert results["native"].stdout == results["diagnostic"].stdout
                assert not results["native"].stderr
                diagnostics = results["diagnostic"].stderr.splitlines()
                assert diagnostics[-1].startswith("WALK ") and all(line.startswith("ARCH ") for line in diagnostics[:-1])
                steps, interleaved = map(int, diagnostics[-1].split()[1:])
                assert (steps == interleaved == 0) if mode == 0 else (steps > interleaved > 0)
                common = arch_lines(results["native"].stdout), diagnostics[:-1]
                if mode == 0:
                    control = common
                else:
                    assert common == control, (kind, mode)
                print(f"{kind} shadow={mode} steps={steps} separated_by_architectural_work={interleaved} "
                      f"last_arch={diagnostics[-2]}", flush=True)
                archive["runs"].append(dict(kind=kind, shadow=mode, args=args, trace_sha256=sha(trace),
                                           stdout=results["native"].stdout, diag=diagnostics))
        output.write_bytes(gzip.compress(json.dumps(archive, sort_keys=True).encode(), mtime=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("output", type=Path)
    parser.add_argument("--memory-policy", choices=("conservative", "ideal_disjoint"))
    a = parser.parse_args()
    run(a.revision, a.output, a.memory_policy)
