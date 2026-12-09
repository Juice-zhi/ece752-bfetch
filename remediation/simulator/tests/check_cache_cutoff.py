"""Assert actual public counters for each independently observed terminal category."""
from pathlib import Path
import os
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
lib = ROOT / "cbp2025/lib"
source = Path(__file__).with_name("cache_cutoff.cc")
categories = ["Retry L1 unresolved lookup", "Retry L1 unresolved pending", "Retry L1 unresolved resident",
              "Retry L1 undelivered feedback", "undelivered B-Fetch feedback"]
expected = {
    "submitted": (1, 0, 0, 0, 0), "allocated": (0, 1, 0, 0, 0), "filled": (0, 0, 1, 0, 0),
    "first-touch": (0, 0, 0, 1, 1), "mixed": (0, 0, 0, 2, 3), "delivered": (0, 0, 0, 0, 0),
}
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / "cutoff"
    subprocess.run([os.environ.get("CXX", "g++"), "-std=c++17", "-O2", "-I", lib, source,
                    lib / "cache.cc", lib / "parameters.cc", "-o", exe], check=True)
    out = subprocess.check_output([exe], text=True)
    assert [line[3:] for line in out.splitlines() if line.startswith("AT ")] == list(expected)
    for part in out.split("AT ")[1:]:
        phase, rows = part.split("\n", 1)
        counts = tuple(int(re.search(r"^\s*" + key + r"\s*[:=]\s*(\d+)$", rows, re.M)[1]) for key in categories)
        assert counts == expected[phase], (phase, counts)
        print(phase, counts)
print("PASS all terminal categories; normal-owner negative feedback buffered separately from probes")
