"""Run the conditional-taken-to-fallthrough trace on an immutable and repaired cbp."""
import argparse
import gzip
import hashlib
from pathlib import Path
import re
import resource
import signal
import struct
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("original", type=Path)
parser.add_argument("candidate", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
args.output.mkdir(exist_ok=False, parents=True)
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
trace = args.output / "fallthrough.gz"
# Conditional taken to the next instruction, then an ordinary direct backedge.
# Neither macro-instruction has sources or destinations.
a = 0x1000
pair = struct.pack("<QBBQBB", a, 3, 1, a + 4, 0, 0) + struct.pack("<QBBQBB", a + 4, 4, 1, a, 0, 0)
trace.write_bytes(gzip.compress(pair * 500, mtime=0))
for name, binary in (("base", args.original), ("candidate", args.candidate)):
    print(name, "sha256", hashlib.sha256(binary.read_bytes()).hexdigest())
    for perfect in (False, True):
        flags = ["-b"] if perfect else []
        command = [str(binary.resolve()), *flags, "-N", "-B", "tournament", str(trace)]
        proc = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (args.output / f"{name}-perfect{int(perfect)}.txt").write_bytes(proc.stdout)
        report = proc.stdout.decode()
        if name == "base":
            assert proc.returncode == -signal.SIGABRT and "taken_branch" in report, report
        else:
            assert proc.returncode == 0 and "instructions = 1000" in report, report
            def count(label):
                return int(re.search(rf"^{label} :(\d+)$", report, re.MULTILINE).group(1))
            assert count("Tournament cond branches") + count("Tournament cond branches pending commit") == 500
        print(command, "exit", proc.returncode)
print("uncompressed trace sha256", hashlib.sha256(pair * 500).hexdigest())
