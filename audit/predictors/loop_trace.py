"""Produce a small synthetic repeating counted loop in the CBP encoding."""
import gzip
from pathlib import Path
import struct
import sys

body = bytearray()
head, branch = 0x10f00, 0x10f08
state = 1
mode = sys.argv[2] if len(sys.argv) == 3 else "loop"
assert mode in {"loop","mixed","phased"}
for outer in range(400):
    for i in range(12):
        # Two independent ALU instructions, a conditional backedge, then
        # a direct jump back to the loop head on exit from the inner loop.
        body += struct.pack("<QBBB", head, 0, 0, 0)
        body += struct.pack("<QBBB", head + 4, 0, 0, 0)
        taken = i < 11
        body += struct.pack("<QBB", branch, 3, taken)
        if taken:
            body += struct.pack("<Q", head)
        body += bytes((0, 0))
    if mode == "mixed" or (mode == "phased" and outer >= 180):
        state = (1664525 * state + 1013904223) & 0xffffffff
        jumps_directly = bool(state >> 31)
        body += struct.pack("<QBB", branch + 4, 3, jumps_directly)
        if jumps_directly:
            body += struct.pack("<Q", head)
        body += bytes((0, 0))
        if not jumps_directly:
            body += struct.pack("<QBBQBB", branch + 8, 4, 1, head, 0, 0)
    else:
        body += struct.pack("<QBBQBB", branch + 4, 4, 1, head, 0, 0)
Path(sys.argv[1]).write_bytes(gzip.compress(body,mtime=0))
