"""Exercise the read-only audit instrumentation and verify full stdout vs a clean executable."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
TRACE = "cbp2025/sample_traces/int/sample_int_trace.gz"
INPUTS = [
    # Mode, interval, stride enabled, L1 LRU insertion, bandwidth period.
    ("core", 0, False, False, 0),
    ("core", 64, False, False, 0),
    ("oracle", 64, False, False, 0),
    ("core", 64, True, False, 0),
    ("core", 64, False, True, 0),
    ("core", 64, False, False, 20),
]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def summarize(events):
    counts = Counter()
    examples = {}
    for line in events.decode().splitlines():
        fields = line.split()
        if fields[:1] != ["A"]:
            raise ValueError(f"Unexpected stderr {line!r}")
        kind, *args = fields[1:]
        if kind in {"H", "E"}:
            # Request hit/evicted a tag whose initial request has a strictly later timestamp.
            incoming, resident, when, installed = args
            assert int(when) < int(installed)
            key = f"{kind}.preinstall.{incoming}.{resident}"
        elif kind == "D":
            incoming, resident, earlier, pending = args
            counts[f"D.by_source.{incoming}.{resident}"] += 1
            if int(pending):
                counts[f"D.to_pending.{incoming}"] += 1
            if int(earlier):
                counts[f"D.to_future.{incoming}"] += 1
            continue
        elif kind == "U":
            incoming, resident, when, installed, ready, lookup_done = args
            counts[f"U.by_source.{incoming}.{resident}"] += 1
            if int(ready) > int(lookup_done):
                counts[f"U.late.{resident}"] += 1
            if int(when) >= int(installed):
                continue
            key = f"U.preinstall.{incoming}.{resident}"
        elif kind == "N":
            incoming, resident, when, installed, ready, free_way = args
            counts[f"N.by_source.{incoming}.{resident}"] += 1
            if int(when) < int(ready):
                counts[f"N.preready.{resident}"] += 1
            if int(free_way):
                counts[f"N.free_way.{resident}"] += 1
            if int(when) >= int(installed):
                continue
            key = f"N.preinstall.{incoming}.{resident}"
        elif kind == "L":
            fully_forwarded, probe = args
            if not int(fully_forwarded):
                continue
            key = f"U.fully_SQ_forwarded.probe_{probe}"
        elif kind == "F":
            when, fetch, pc, useful, probe, source = args
            key = "F.delivered"
            counts["F.access_after_delivery_fetch"] += int(int(when) > int(fetch))
            counts["F.probe_access_after_delivery_fetch"] += int(probe) * (int(when) > int(fetch))
        else:
            raise ValueError(kind)
        counts[key] += 1
        examples.setdefault(key, line)
    return dict(sorted(counts.items())), dict(sorted(examples.items()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("observer", type=Path)
    p.add_argument("clean", type=Path)
    p.add_argument("out", type=Path, help="New directory for compressed streams, logs, summary")
    args = p.parse_args()
    observer, clean = args.observer.resolve(), args.clean.resolve()
    args.out.mkdir(parents=True)
    result = {
        "checkpoint": "2e66acc75fe64261ed25cd164c0432658b31a84f",
        "compiler": subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
        "host": platform.platform(),
        "trace": TRACE, "trace_sha256": digest((ROOT / TRACE).read_bytes()),
        "observer_sha256": digest(observer.read_bytes()),
        "observer_patch_sha256": digest((Path(__file__).parent / "observe.patch").read_bytes()),
        "clean_sha256": digest(clean.read_bytes()),
        "seed": "no seed supplied",
        "cases": [],
    }
    for mode, period, stride, lru, bandwidth in INPUTS:
        name = f"{mode}-N{period}-stride{int(stride)}-lru{int(lru)}-W{bandwidth}"
        knobs = f"brtc=4096,mht=2048,width=4,probe={period},l1pflru={int(lru)}"
        argv = ["-b", "-P" if stride else "-N", "-B", mode, "-K", knobs]
        if bandwidth:
            argv += ["-W", str(bandwidth)]
        argv += [TRACE]
        observed = subprocess.run([observer, *argv], cwd=ROOT, capture_output=True, check=True)
        reference = subprocess.run([clean, *argv], cwd=ROOT, capture_output=True, check=True)
        if reference.stderr or observed.stdout != reference.stdout:
            raise RuntimeError(f"{name}: observer changed native output or clean emitted stderr")
        stdout = observed.stdout.decode()
        assert "instructions = 997301\n" in stdout
        metrics = {}
        for pattern, key in [(r"^cycles\s+= (\d+)", "cycles"),
                             (r"^Retry issued :(\d+)", "issued"),
                             (r"^Retry useful :(\d+)", "useful"),
                             (r"^Retry unused evictions :(\d+)", "unused"),
                             (r"^Retry L1 redundant :(\d+)", "redundant"),
                             (r"^Retry memory requests :(\d+)", "memory_requests")]:
            metrics[key] = int(re.search(pattern, stdout, re.M).group(1))
        counts, examples = summarize(observed.stderr)
        # Test event-source accounting against the simulator's independently printed counters.
        assert metrics["redundant"] == sum(v for k,v in counts.items() if k.startswith("D.by_source.P."))
        # End-of-input may buffer a feedback event. Compare cache outcomes against delivered feedback.
        for field, kind in [("useful", "U"), ("unused", "N")]:
            cache_outcomes = sum(v for k,v in counts.items() if k.startswith(kind + ".by_source.") and k.endswith(".P"))
            assert cache_outcomes >= metrics[field]
            counts[kind + ".pending_delivery.probe"] = cache_outcomes - metrics[field]
        with (args.out / (name + ".events.gz")).open("xb") as f:
            f.write(gzip.compress(observed.stderr, mtime=0))
        with (args.out / (name + ".stdout.gz")).open("xb") as f:
            f.write(gzip.compress(observed.stdout, mtime=0))
        result["cases"].append(dict(name=name, argv=argv, exit_codes=[0, 0], identical_stdout=True,
                                    stdout_sha256=digest(observed.stdout), events_sha256=digest(observed.stderr),
                                    metrics=metrics, counts=counts, examples=examples))
        print(name, metrics, flush=True)
    (args.out / "observations.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
