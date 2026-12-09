"""Test a built cbp2025 tree. Compile controlled faults outside that tree."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent

# Each variant targets a different integrated boundary. Require the indicated
# assertion specifically, so an unrelated crash cannot qualify the witness.
MUTATIONS = {
    "post_retirement_census": (
        "    Counters result;",
        "    const auto end_boundary = std::make_optional(sample_boundary());\n    Counters result;",
        'm.at("retry_unresolved") == 1 && m.at("retry_feedback_pending") == 1',
    ),
    "drop_pending_feedback": (
        'L1.buffered_probe_feedback()',
        'uint64_t{0}',
        'm.at("retry_unresolved") == 1 && m.at("retry_feedback_pending") == 1',
    ),
    "clear_warmup_queue_inventory": (
        'initial.at("retry_queue")',
        'uint64_t{0}',
        'm.at("retry_queue_at_start") == 1 && m.at("retry_queued") == 0',
    ),
    "count_prewindow_recoveries": (
        '        bfetch.begin_recovery_window();\n        start_boundary',
        '        start_boundary',
        'm.at("retry_recovered_pcs") == 0 && m.at("retry_recovered_later_allowed_pcs") == 0',
    ),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(src, compiler, opt, mutate):
    # Never write a core dump for deliberately rejected mutants.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    fixture = HERE / "measurement.cc"
    model = src / "lib/measurement.cc"
    record = {"simulator_sha256": sha(src / "cbp"), "producer_sha256": sha(model),
              "fixture_sha256": sha(fixture), "compiler": subprocess.check_output(
                  [compiler, "-dumpfullversion"], text=True).strip(),
              "optimization": opt, "mutations": {}}
    flags = [compiler, "-std=c++17", opt, "-DGZSTREAM_NAMESPACE=gz",
             "-I", str(src), "-I", str(src / "lib")]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        test = folder / "fixture.o"
        binary = folder / "test"
        subprocess.run([*flags, "-fno-access-control", "-c", str(fixture), "-o", str(test)], check=True)
        objects = [src / "cond_branch_predictor_interface.o", src / "my_cond_branch_predictor.o",
                   src / "lib/libcbp.a"]
        subprocess.run([compiler, test, *objects, "-lz", "-o", binary], check=True)
        passed = subprocess.run([binary], capture_output=True, text=True, check=True)
        record["control"] = passed.stdout.strip()
        print(record["control"])
        if mutate:
            for name, (needle, replacement, expected) in MUTATIONS.items():
                source = model.read_text()
                assert needle in source, f"{name} anchor absent"
                changed = folder / "mutant.cc"
                changed.write_text(source.replace(needle, replacement))
                subprocess.run([*flags, "-c", changed, "-o", folder / "mutant.o"], check=True)
                subprocess.run([compiler, test, folder / "mutant.o", *objects, "-lz", "-o", binary],
                               check=True)
                run = subprocess.run([binary], capture_output=True, text=True)
                if run.returncode == 0 or expected not in run.stderr:
                    raise RuntimeError(f"{name} returned {run.returncode}, stderr {run.stderr!r}")
                record["mutations"][name] = {"returncode": run.returncode, "failed_assertion": expected}
                print(name, "discriminated")
    return record


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path, help="clean built cbp2025 tree under test")
    p.add_argument("--compiler", default="g++")
    p.add_argument("--optimization", default="-O1")
    p.add_argument("--mutants", action="store_true")
    p.add_argument("--evidence", type=Path)
    args = p.parse_args()
    result = check(args.source.resolve(), args.compiler, args.optimization, args.mutants)
    if args.evidence:
        args.evidence.write_text(json.dumps(result, indent=2) + "\n")
