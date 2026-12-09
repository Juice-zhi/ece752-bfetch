"""Prove the memory-policy traces distinguish forced serialization, unsafe issue and stale-byte selection."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
MUTATIONS = {
    "always-wait": ("if (memory_policy == MemoryDisambiguation::Conservative) return true;",
                    "return true;", "disjoint"),
    "ignore-overlap": ("store.addr - load->inst.addr < load->inst.size)\n         return true;",
                       "store.addr - load->inst.addr < load->inst.size)\n         return false;", "one-byte-overlap"),
    "oldest-byte": ("it = stores.rbegin(); it != stores.rend(); ++it",
                    "it = stores.begin(); it != stores.end(); ++it", "youngest-per-byte"),
}


def main():
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "cbp2025"
        shutil.copytree(ROOT / "cbp2025", src, ignore=shutil.ignore_patterns(
            "sample_traces", "*.o", "*.d", "*.a", "cbp", "cbp_runlts",
            ".compile-options", ".link-options"))
        target = src / "lib/uarchsim.cc"
        original = target.read_text()
        for name, (before, after, witness) in MUTATIONS.items():
            if original.count(before) != 1:
                raise ValueError(f"Cannot identify unique {name} mutation")
            target.write_text(original.replace(before, after))
            build = subprocess.run(["make", "-C", src, "-j2", "cbp"], capture_output=True, text=True)
            if build.returncode:
                raise RuntimeError(build.stdout + build.stderr)
            binary = src / "cbp"
            run = subprocess.run([sys.executable, Path(__file__).with_name("memory_policy.py"), binary],
                                 capture_output=True, text=True)
            if run.returncode == 0 or f"AssertionError: ('{witness}'" not in run.stderr:
                raise AssertionError((name, run.returncode, run.stdout, run.stderr))
            print(name, hashlib.sha256(binary.read_bytes()).hexdigest(), run.stderr.splitlines()[-1], flush=True)


if __name__ == "__main__":
    main()
