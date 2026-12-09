"""Sanitize the production paths and independently reintroduce the three original fault classes."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

TEST = Path(__file__).resolve().with_name("operand_address.cc")
LIB = TEST.parents[3] / "cbp2025" / "lib"
FLAGS = ["-std=c++17", "-g1", "-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
         "-fno-access-control", "-fno-omit-frame-pointer"]


def main():
    print(subprocess.check_output(["g++", "--version"], text=True).splitlines()[0], flush=True)
    faults = [
        ("correct", "", "", ""),
        ("A guard", "operand_readiness.h", "operand->log_reg != zero_register", "inst.A.log_reg != zero_register"),
        ("signed multiply", "bfetch.h", "static_cast<uint64_t>(loop_cnt) * r.loop_delta",
         "static_cast<int64_t>(loop_cnt) * static_cast<int64_t>(r.loop_delta)"),
        ("writeback age", "bfetch.h", "if (!slot || seq > slot->seq) slot", "slot"),
    ]
    for label, header, src, dst in faults:
        with tempfile.TemporaryDirectory() as scratch:
            build = Path(scratch)
            # Copy local headers only. Keep dependencies relative to this tree.
            tree = build / "cbp2025" / "lib"
            shutil.copytree(LIB, tree, ignore=shutil.ignore_patterns("*.cc", "*.o", "*.d", "*.a"))
            shutil.copyfile(LIB.parent / "cbp.h", tree.parent / "cbp.h")
            if header:
                path = tree / header
                original = path.read_text()
                assert original.count(src) == 1, (header, src)
                path.write_text(original.replace(src, dst))
            exe = build / "component"
            argv = ["g++", *FLAGS, "-I"+str(tree), "-I"+str(tree.parent), str(TEST), "-o", str(exe)]
            subprocess.run(argv, check=True)
            run = subprocess.run([exe], capture_output=True, text=True,
                                 env={**os.environ, "ASAN_OPTIONS":"detect_leaks=1:abort_on_error=1"})
            if header:
                expected = {"A guard":"actual == expected", "signed multiply":"signed integer overflow",
                            "writeback age":"value == 33 * 64"}[label]
                assert run.returncode and expected in run.stderr, (label, run.returncode, run.stderr)
            else:
                assert run.returncode == 0 and not run.stderr, (run.returncode, run.stderr)
            print(label, "ELF", hashlib.sha256(exe.read_bytes()).hexdigest(), "exit", run.returncode, flush=True)
            print(run.stdout + run.stderr, end="", flush=True)


if __name__ == "__main__":
    main()
