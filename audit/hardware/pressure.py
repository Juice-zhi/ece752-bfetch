"""Compare original/fixed schedulers on serial and concurrent LDST or ALU chains."""
import gzip
import hashlib
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def chain(kind, count, streams):
    # Independent dependencies through r1..rS. A cold pointer advances to
    # its next LLC line; a hot pointer references itself. Slow ALU preserves r.
    trace = bytearray()
    addresses = [0x100000 + s * 0x100000 for s in range(streams)]
    for s, addr in enumerate(addresses):
        trace.extend(struct.pack('<QBBBBQ', 0x1000 + 4*s, 0, 0, 1, s+1, addr))
    for i in range(count):
        s = i % streams
        reg = s + 1
        pc = 0x1000 + 4*(i+streams)
        if kind == 'ALU':
            op = struct.pack('<QB', pc, 7)
        else:
            op = struct.pack('<QBQBB', pc, 1, addresses[s], 8, 0)
            if kind == 'cold':
                addresses[s] += 128
        trace.extend(op + bytes((1, reg, 1, reg)) + struct.pack('<Q', addresses[s]))
    return gzip.compress(trace, mtime=0)


with tempfile.TemporaryDirectory() as tmp:
    for kind in ('cold', 'hot', 'ALU'):
        for count in (256, 1200):
            configs = [(8, 16, 1), (1, 1, 1)]
            if count == 1200:
                configs += [(8, 16, 8), (8, 16, 16)]
            for ldst, alu, streams in configs:
                gz = chain(kind, count, streams)
                trace = Path(tmp) / 'chain.gz'
                trace.write_bytes(gz)
                times = []
                for binary in sys.argv[1:]:
                    run = subprocess.run([binary, '-N', '-b', '-F', '16,16,0,0,0',
                                '-M', str(ldst), '-A', str(alu), str(trace)],
                                check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    assert f'instructions = {count+streams}\n' in run.stdout
                    times.append(int(re.search(r'^cycles\s+= (\d+)', run.stdout, re.M)[1]))
                print(kind, count, streams, ldst, alu, hashlib.sha256(gz).hexdigest(), *times)
