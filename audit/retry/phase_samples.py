"""Observe per-PC blocked opportunities and vary only the initial phase on two samples."""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
REV = "2e66acc75fe64261ed25cd164c0432658b31a84f"
PHASES = (0, 1, 31, 63)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new .json.gz containing raw outputs and commands")
    parser.add_argument("--jobs", default=1, type=int)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory)
        archive = subprocess.check_output(["git", "archive", REV, "cbp2025"], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tree:
            tree.extractall(source, filter="data")
        header = source / "cbp2025/lib/bfetch.h"
        raw = header.read_text()
        edits = [
            ("#include <unordered_set>", "#include <unordered_set>\n#include <map>\n#include <cstdlib>"),
            ("        probe_phase = 0;\n        shadow", """
        probe_phase = std::strtoull(std::getenv("BFETCH_AUDIT_PHASE"), nullptr, 10);
        shadow"""),
            ("    uint64_t probe_phase = 0;", """
    // Measurement only, histogram of pre-update residues by representative load PC.
    std::map<uint64_t, std::array<uint64_t,64>> audit_hist;
    uint64_t probe_phase = 0;"""),
            ("            if (probe_period == 0 || ++probe_phase", """
            if (probe_period == 64) ++audit_hist[load_pc][probe_phase];
            if (probe_period == 0 || ++probe_phase"""),
            ('        printf("Retry eligible', '''
        for (const auto &row : audit_hist) {
            printf("AUDIT_PC %lu", row.first);
            for (auto count : row.second) printf(" %lu", count);
            printf("\\n");
        }
        printf("Retry eligible'''),
        ]
        for old, new in edits:
            assert raw.count(old) == 1, old
            raw = raw.replace(old, new)
        header.write_text(raw)
        build = ["make", "-C", "cbp2025", f"-j{args.jobs}", "cbp"]
        subprocess.run(build, cwd=source, check=True)
        sample = ROOT / "results/retry_sample/native-revised.jsonl.gz"
        with gzip.open(sample, "rt") as file:
            historical = [json.loads(line) for line in file][1:]
        data = dict(source=REV, compiler=subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
                    platform=platform.platform(), diagnostic_header_sha256=digest(header.read_bytes()),
                    binary_sha256=digest((source / "cbp2025/cbp").read_bytes()), build=build,
                    comparison_archive_sha256=digest(sample.read_bytes()), runs=[])
        for cohort in ("int", "fp"):
            trace = f"cbp2025/sample_traces/{cohort}/sample_{cohort}_trace.gz"
            matched = next(r for r in historical if r["case"] == [cohort, "oracle", 64, 0])
            for phase in PHASES:
                argv = ["cbp2025/cbp", "-b", "-N", "-B", "oracle", "-K",
                        "brtc=4096,mht=2048,width=4,probe=64", trace]
                settings = dict(BFETCH_AUDIT_PHASE=str(phase))
                result = subprocess.run(argv, cwd=source, env=os.environ | settings, capture_output=True, text=True, check=True)
                common = "".join(line for line in result.stdout.splitlines(True) if not line.startswith("AUDIT_PC "))
                if phase == 0:
                    assert common == matched["stdout"], "phase-zero control differs from uninstrumented archived output"
                pc_hist = {}
                for line in result.stdout.splitlines():
                    if line.startswith("AUDIT_PC "):
                        pc, *counts = map(int, line.split()[1:])
                        assert pc not in pc_hist and len(counts) == 64
                        pc_hist[pc] = counts
                blocked = sum(map(sum, pc_hist.values()))
                eligible = sum(counts[-1] for counts in pc_hist.values())
                assert f"Retry blocked candidates :{blocked}\n" in common
                assert f"Retry eligible :{eligible}\n" in common
                assert eligible == (blocked + phase) // 64
                cycles = int(re.findall(r"^\s*\d+\s+(\d+)\s+\d+\.\d+\s+\d+", common, re.M)[-1])
                unserved = [sum(c) for c in pc_hist.values() if not c[-1]]
                covered = sum(c[-1] > 0 for c in pc_hist.values())
                rotated = [sum(c[b] > 0 for c in pc_hist.values()) for b in range(64)]
                print(cohort, phase, "cycles", cycles, "blocked", blocked, "eligible", eligible,
                      "PCs", len(pc_hist), "granted", covered, "max_unserved", max(unserved, default=0),
                      "unserved_ge_64", sum(x >= 64 for x in unserved), "fixed_stream_granted_range", min(rotated), max(rotated),
                      flush=True)
                data["runs"].append(dict(cohort=cohort, initial_phase=phase, argv=argv,
                                         env=settings, trace_sha256=digest((source / trace).read_bytes()),
                                         stdout=result.stdout, stderr=result.stderr, exit_code=result.returncode))
        with args.output.open("xb") as out:
            out.write(gzip.compress(json.dumps(data, separators=(",", ":")).encode(), mtime=0))


if __name__ == "__main__":
    main()
