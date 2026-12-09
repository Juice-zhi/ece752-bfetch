"""Equivalent ready-register sets in different operand slots. Pass one or more simulator ELFs."""
import gzip
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as temp:
    for binary in sys.argv[1:]:
        for sources in ((1, 65), (65, 1), (65, 65, 1)):
            trace = Path(temp) / "chain.gz"
            payload = bytearray()
            for i in range(32):
                payload.extend(struct.pack("<QB", 0x1000 + 4*i, 7))  # 4-cycle slow ALU
                payload.extend(bytes([len(sources), *sources, 1, 1]))  # read R1; write R1
                payload.extend(struct.pack("<Q", 0))
            trace.write_bytes(gzip.compress(payload, mtime=0))
            run = subprocess.run([binary, "-N", "-F", "16,16,0,0,0", str(trace)],
                                 text=True, capture_output=True, check=True)
            assert "instructions = 32\n" in run.stdout
            print(Path(binary), sources, "cycles", re.search(r"^cycles\s+= (\d+)", run.stdout, re.M)[1])
