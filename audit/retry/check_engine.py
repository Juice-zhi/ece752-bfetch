"""Compile and verify identical micro-tests against both unmodified Git revisions."""
import hashlib
import io
from pathlib import Path
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "1700180f864a2bc9a36183a3c2252bf6605d7f79"
REVISED = "2e66acc75fe64261ed25cd164c0432658b31a84f"


def main():
    print(subprocess.check_output(["g++", "--version"], text=True).splitlines()[0])
    print("harness SHA256", hashlib.sha256((HERE / "engine.cc").read_bytes()).hexdigest())
    for revision in (BASE, REVISED):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            archive = subprocess.check_output(["git", "archive", revision, "cbp2025/lib"], cwd=ROOT)
            with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tree:
                tree.extractall(work, filter="data")
            flags = ["-std=c++17", "-O1", "-fsanitize=undefined", "-fno-sanitize-recover=all",
                     "-fno-access-control", "-Icbp2025/lib"]
            if revision == REVISED:
                flags.append("-DREVISED")
            argv = ["g++", *flags, str(HERE / "engine.cc"), "-o", "engine"]
            subprocess.run(argv, check=True, cwd=work)
            print(revision, *argv, "binary SHA256", hashlib.sha256((work / "engine").read_bytes()).hexdigest())
            normal = subprocess.run(["./engine"], cwd=work, capture_output=True, text=True, check=True)
            assert not normal.stderr
            print(normal.stdout, end="")
            edge = subprocess.run(["./engine", "overflow"], cwd=work, capture_output=True, text=True)
            assert edge.returncode and "signed integer overflow" in edge.stderr and "bfetch.h:" in edge.stderr
            print("extreme address stream, UBSan exit", edge.returncode, edge.stderr.strip())


if __name__ == "__main__":
    main()
