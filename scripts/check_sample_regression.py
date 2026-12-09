"""Check reference counters and repeatability on the bundled CBP2025 traces.

Build cbp2025/cbp first. Run with python3 scripts/check_sample_regression.py.
Use --runlts-bfetch to check the intermittently varying RUNLTS lookahead
counters separately against the original reference.
"""

import argparse
import subprocess
from pathlib import Path

from parse_logs import parse


ROOT = Path(__file__).resolve().parents[1]
TAGE = ROOT / "cbp2025/cbp"
RUNLTS = ROOT / "bin/cbp_runlts_v5"
BFETCH = ["-b", "-N", "-B", "core", "-K", "brtc=4096,mht=2048,width=4"]

# Reference results for 1700180 on Linux x86-64. The RUNLTS reference uses
# the frozen v5 binary because a different build can change its predictions.
CASES = (
    ("int-default", TAGE, "int", [],
     dict(instructions=997301, cycles=338411, cond_misp=264)),
    ("fp-bf-tage", TAGE, "fp", BFETCH,
     dict(instructions=997741, cycles=156792, cond_misp=1167,
          bf_lookaheads=26346, bf_issued=21829)),
    ("fp-runlts-nopf-v5", RUNLTS, "fp", ["-b", "-N"],
     dict(instructions=997741, cycles=156854, cond_misp=1081)),
)
RUNLTS_BFETCH = (
    "fp-bf-runlts-v5", RUNLTS, "fp", BFETCH,
    dict(instructions=997741, cycles=156580, cond_misp=1080,
         bf_lookaheads=26293, bf_issued=23457),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runlts-bfetch", action="store_true",
                        help="run the strict frozen RUNLTS B-Fetch diagnostic only")
    args = parser.parse_args()
    cases = (RUNLTS_BFETCH,) if args.runlts_bfetch else CASES
    for name, simulator, category, flags, reference in cases:
        trace = ROOT / "cbp2025/sample_traces" / category / f"sample_{category}_trace.gz"
        command = [simulator, *flags, trace]
        first = None
        for attempt in (1, 2):
            result = subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True)
            metrics = parse(result.stdout)
            for key, expected in reference.items():
                if metrics[key] != str(expected):
                    raise SystemExit(
                        f"{name} run {attempt}: {key}={metrics[key]!r}, expected {expected}"
                    )
            if first is not None:
                for key, value in metrics.items():
                    if value != first[key]:
                        raise SystemExit(
                            f"{name}: {key} changed between runs: {first[key]!r} -> {value!r}"
                        )
            first = metrics
        print(f"PASS {name}: both runs matched ({first['instructions']} instructions, "
              f"{first['cycles']} cycles)", flush=True)


if __name__ == "__main__":
    main()
