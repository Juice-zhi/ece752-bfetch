"""Measure one Linux B-Fetch sample job using the main experiment's core predictor flags."""
import argparse
import json
import resource
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from parse_logs import parse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulator", type=Path)
    parser.add_argument("trace", type=Path, help="compressed CBP2025 trace")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="bfetch-profile-") as directory:
        scratch = Path(directory)
        binary = scratch / "simulator"
        trace = scratch / "trace.gz"
        log = scratch / "simulation.log"
        shutil.copy2(args.simulator, binary)
        shutil.copyfile(args.trace, trace)
        flags = ["-b", "-N", "-B", "core", "-K", "brtc=4096,mht=2048,width=4"]
        with log.open("wb") as output:
            start = time.monotonic()
            result = subprocess.run(
                ["./simulator", *flags, "trace.gz"], cwd=scratch,
                stdout=output, stderr=subprocess.STDOUT,
            )
            elapsed = time.monotonic() - start
        # Each invocation starts exactly one child, the simulator.
        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        output_text = log.read_text(errors="replace")
        if result.returncode:
            raise SystemExit(f"simulator exited {result.returncode}\n{output_text[-2000:]}")
        metrics = parse(output_text)
        if not metrics["ipc"] or not metrics["instructions"] or not metrics["bf_lookaheads"]:
            raise SystemExit(f"simulator output is incomplete\n{output_text[-2000:]}")
        sizes = [item.stat().st_size for item in scratch.iterdir() if item.is_file()]
        print(json.dumps({
            "simulator": str(args.simulator), "trace": str(args.trace),
            "instructions": int(metrics["instructions"]), "ipc": float(metrics["ipc"]),
            "wall_s": round(elapsed, 3), "user_cpu_s": round(usage.ru_utime, 3),
            "system_cpu_s": round(usage.ru_stime, 3), "peak_rss_kib": usage.ru_maxrss,
            "staged_input_bytes": binary.stat().st_size + trace.stat().st_size,
            "output_log_bytes": log.stat().st_size, "final_scratch_file_bytes": sum(sizes),
        }))


if __name__ == "__main__":
    main()
