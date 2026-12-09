"""Extract immutable binary identities and tracked experiment coverage from Git."""
import csv
import hashlib
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path


def git(*args, raw=False):
    value = subprocess.check_output(["git", *args])
    return value if raw else value.decode().strip()


def main(out):
    base = "9dd961f14ff42f6145f684d0d5489df379c98d49"
    end = "0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb"
    with (out / "binaries.csv").open("w", newline="") as f, tempfile.TemporaryDirectory() as tmp:
        fields = ["path", "bytes", "initial_mode", "audit_mode", "git_blob", "sha256", "elf_build_id", "comment"]
        writer = csv.DictWriter(f, fields, lineterminator="\n")
        writer.writeheader()
        for path in sorted(git("ls-tree", "-r", "--name-only", end, "bin").splitlines()):
            entry = git("ls-tree", end, path).split()
            early = git("ls-tree", base, path).split()
            assert early[2] == entry[2]
            data = git("show", f"{end}:{path}", raw=True)
            elf = Path(tmp) / "input.elf"
            elf.write_bytes(data)
            ident = subprocess.check_output(["readelf", "-n", elf], text=True)
            comment = subprocess.check_output(["readelf", "-p", ".comment", elf], text=True)
            writer.writerow(dict(path=path, bytes=len(data), initial_mode=early[0], audit_mode=entry[0],
                                 git_blob=entry[2], sha256=hashlib.sha256(data).hexdigest(),
                                 elf_build_id=re.search(r"Build ID: (\w+)", ident)[1],
                                 comment=re.search(r"\]\s+(GCC:[^\n]+)", comment)[1]))
    tracked = git("ls-tree", "-r", "--name-only", end, "results").splitlines()
    # Use paths from git, including files outside any .gitignore exclusions.
    counts = Counter()
    for path in tracked:
        parts = Path(path).parts
        if path.endswith(".log") and len(parts) >= 3:
            cfg = parts[2] if len(parts) >= 4 else "(flat)"
            counts[(parts[1], cfg)] += 1
    with (out / "coverage.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["campaign", "config", "tracked_log_files"])
        for (campaign, cfg), count in sorted(counts.items()):
            writer.writerow([campaign, cfg, count])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
