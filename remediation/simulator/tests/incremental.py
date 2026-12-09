"""Fault-inject marker strings into a disposable built tree; exercise ordinary make cbp."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile


def hashfile(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, help="clean-built cbp2025 directory (cbp and dependency files present)")
    opts = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        tree = Path(temp) / "cbp2025"
        shutil.copytree(opts.tree, tree)
        binary = tree / "cbp"
        for src, old in (("lib/cbp.cc", "Invalid %s '%s'."), ("lib/trace_reader.h", "Cannot open trace")):
            before = hashfile(binary)
            p = tree / src
            text = p.read_text()
            marker = "incremental " + old
            assert old in text and marker.encode() not in binary.read_bytes()
            p.write_text(text.replace(old, marker))
            command = ["make", "-j2", "cbp"]
            subprocess.run(command, cwd=tree, check=True)
            assert hashfile(binary) != before and marker.encode() in binary.read_bytes()
            print(f"{src}: {before} -> {hashfile(binary)}", flush=True)

        inode_mtime = binary.stat().st_mtime_ns
        subprocess.run(command, cwd=tree, check=True)
        assert binary.stat().st_mtime_ns == inode_mtime
        # The linker must respond even if every input object is current.
        subprocess.run([*command, "LDFLAGS=-Wl,--build-id=none"], cwd=tree, check=True)
        notes = subprocess.check_output(["readelf", "-n", binary], text=True)
        assert "Build ID:" not in notes and binary.stat().st_mtime_ns != inode_mtime
        print("LDFLAGS changed: ELF build ID removed without a source edit")

        # Verify BOTH top-level and library compile commands get invalidated.
        objects = [tree / "my_cond_branch_predictor.o", tree / "lib/parameters.o"]
        times = [obj.stat().st_mtime_ns for obj in objects]
        switched = [*command, "OPT=-O1"]
        subprocess.run(switched, cwd=tree, check=True)
        assert all(obj.stat().st_mtime_ns != old for obj, old in zip(objects, times))
        assert "Build ID:" in subprocess.check_output(["readelf", "-n", binary], text=True)
        inode_mtime = binary.stat().st_mtime_ns
        subprocess.run(switched, cwd=tree, check=True)
        assert binary.stat().st_mtime_ns == inode_mtime
        print("OPT changed: predictor and simulator objects rebuilt; repeated commands preserved ELF mtime")
        print("Unchanged inputs preserved executable mtime")


if __name__ == "__main__":
    main()
