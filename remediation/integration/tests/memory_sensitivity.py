"""Run the fixed local 3A memory-policy contrasts against one integrated executable."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
POLICIES = ("ideal_disjoint", "conservative")
GEOMETRY = "brtc=4096,mht=2048,width=4"
FAMILIES = {"none": ["-N"], "oracle-perfect": ["-b", "-N", "-B", "oracle"],
            "tage-stride-W20": ["-P", "-B", "core", "-W", "20"]}


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def build_identity(source, revision, binary=None, receipt=None):
    listing = subprocess.check_output(["git", "ls-tree", "-r", "-z", revision, "cbp2025"], cwd=ROOT)
    for entry in listing.rstrip(b"\0").split(b"\0"):
        meta, name = entry.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        path = source / Path(name.decode()).relative_to("cbp2025")
        if mode not in ("100644", "100755") or kind != "blob":
            raise ValueError(f"Unsupported source at {path}")
        data = path.read_bytes()
        actual = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        if actual != oid:
            raise ValueError(f"Source differs from {revision}: {path}")
    if receipt is not None:
        build = json.loads(receipt.read_bytes())
        tree = subprocess.check_output(["git", "rev-parse", revision + "^{tree}"], cwd=ROOT, text=True).strip()
        if (build["source_revision"] != revision or build["source_tree"] != tree
                or not build["clean"] or build["linkage"] != "static-elf"
                or build["sha256"] != checksum(binary.read_bytes()) or build["bytes"] != binary.stat().st_size):
            raise ValueError("Static build receipt/source/ELF mismatch")
        return {"recipe": build["recipe"], "toolchain": build["toolchain"],
                "build_receipt_sha256": checksum(receipt.read_bytes())}
    keys = ("core", "library", "link")
    paths = (".compile-options", "lib/.compile-options", ".link-options")
    return {key: (source / path).read_text().strip() for key, path in zip(keys, paths)}


def configurations(controls_only=False):
    for kind in ("int", "fp"):
        for policy in POLICIES:
            for family, options in FAMILIES.items():
                if controls_only and family != "none":
                    continue
                if family == "tage-stride-W20" and kind != "fp":
                    continue
                for period in ((0,) if family == "none" else (0, 64)):
                    argv = ["--memory-disambiguation", policy, *options]
                    if family != "none":
                        argv += ["-K", f"{GEOMETRY},probe={period}"]
                    yield kind, policy, family, period, argv


def run(source, binary, output, commit, receipt=None, controls_only=False):
    revision = subprocess.check_output(["git", "rev-parse", commit + "^{commit}"], cwd=ROOT, text=True).strip()
    source_tree = subprocess.check_output(["git", "rev-parse", revision + ":cbp2025"], cwd=ROOT, text=True).strip()
    build_commands = build_identity(source, revision, binary, receipt)
    with tempfile.TemporaryDirectory() as d:
        inputs = {}
        for kind in ("int", "fp"):
            relative = Path("sample_traces") / kind / f"sample_{kind}_trace.gz"
            raw = (source / relative).read_bytes()
            (Path(d) / (kind + ".gz")).write_bytes(raw)
            inputs[kind] = dict(path=str(relative), compressed_sha256=checksum(raw),
                                decoded_sha256=checksum(gzip.decompress(raw)))

        def measure(cell):
            kind, policy, family, period, options = cell
            argv = [*options, kind + ".gz"]
            job = subprocess.run([binary, *argv], cwd=d, capture_output=True, text=True, check=True)
            if job.stderr or job.stdout.splitlines().count("EOF") != 1:
                raise RuntimeError((cell, job.stderr))
            def value(key):
                return int(re.search(r"^" + re.escape(key) + r"\s*[:=]\s*(\d+)", job.stdout, re.M)[1])
            if value("instructions") != {"int": 997301, "fp": 997741}[kind]:
                raise ValueError((cell, "unexpected retirement count"))
            if f"MEMORY_DISAMBIGUATION = {policy}\n" not in job.stdout:
                raise ValueError((cell, "policy mismatch"))
            bypasses = value("Loads issued with an unresolved older store")
            if (policy == "ideal_disjoint") != (bypasses > 0):
                raise ValueError((cell, "bypass count", bypasses))
            return dict(trace=kind, policy=policy, family=family, period=period, argv=argv,
                        cycles=value("cycles"), bypass_loads=bypasses, stdout=job.stdout, stderr=job.stderr)

        with ThreadPoolExecutor(max_workers=2) as pool:
            rows = list(pool.map(measure, configurations(controls_only)))
    record = dict(revision=revision, effective_build_commands=build_commands, source_tree=source_tree, binary_sha256=checksum(binary.read_bytes()),
                  compiler=subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
                  inputs=inputs, runs=rows)
    code = json.dumps(record, indent=1).encode()
    output.write_bytes(gzip.compress(code, mtime=0))
    for r in rows:
        print(r["trace"], r["policy"], r["family"], r["period"], r["cycles"], r["bypass_loads"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clean_cbp2025_source", type=Path)
    parser.add_argument("revision")
    parser.add_argument("output", type=Path)
    parser.add_argument("--build-receipt", type=Path, help="use the verified static campaign ELF placed at SOURCE/cbp")
    parser.add_argument("--controls-only", action="store_true", help="run the four prefetch-disabled cells")
    args = parser.parse_args()
    src = args.clean_cbp2025_source.resolve()
    run(src, src / "cbp", args.output, args.revision, args.build_receipt, args.controls_only)
