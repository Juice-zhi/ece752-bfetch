#!/usr/bin/env python3
"""Apply the independent Task 3D witness to integrated and audit implementations."""
import hashlib
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
LIB = ROOT / "cbp2025/lib"
AUDIT = "0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb"
WITNESS = ROOT / "forensic/scheduler/witness.cc"
COMMON = "no_growth_wraps=4 checks=2048 pass"
CONTROLS = {
    "audit": ("extra_grants=8 total_grants=16", "second_grant=none",
              "after_advance_query=776", "sorted_at_776=none", "sorted_at_589=none"),
    "integrated": ("extra_grants=0 total_grants=8", "second_grant=776",
                   "after_advance_query=777", "sorted_at_776=776", "sorted_at_589=589"),
}


def main():
    with tempfile.TemporaryDirectory() as scratch:
        temp = Path(scratch)
        for arm, expected in CONTROLS.items():
            library = LIB
            if arm == "audit":
                library = temp / "old"
                library.mkdir()
                for name in ("resource_schedule.h", "resource_schedule.cc"):
                    source = subprocess.check_output(["git", "-C", ROOT, "show",
                                                      f"{AUDIT}:cbp2025/lib/{name}"])
                    (library / name).write_bytes(source)
            exe = temp / arm
            subprocess.run(["g++", "-std=c++17", "-O2", "-I", library, WITNESS,
                            library / "resource_schedule.cc", "-o", exe], check=True)
            output = subprocess.check_output([exe], text=True)
            if any(key not in output for key in (*expected, COMMON)):
                raise ValueError(f"{arm} witness failed:\n{output}")
            print(arm, "ELF", hashlib.sha256(exe.read_bytes()).hexdigest())
            print(output, end="")


if __name__ == "__main__":
    main()
