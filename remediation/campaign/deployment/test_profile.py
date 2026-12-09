"""Linux process-tree RSS regression; uses no simulator or corpus data."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


def load_profiler():
    spec = importlib.util.spec_from_file_location("campaign_profile", Path(__file__).with_name("profile.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ProfileTest(unittest.TestCase):
    def test_includes_live_descendant(self):
        monitor = load_profiler()
        before = monitor.tree_rss_kib(os.getpid())
        # Keep the touched pages live until the sample, without depending on any
        # timing assumption about process startup or a busy shared workstation.
        code = """import sys
data = bytearray(32 * 1024 * 1024)
data[::4096] = b"x" * (len(data) // 4096)
print("ready", flush=True)
sys.stdin.readline()
"""
        with subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True) as proc:
            try:
                self.assertEqual(proc.stdout.readline(), "ready\n")
                self.assertGreaterEqual(monitor.tree_rss_kib(os.getpid()) - before, 24 * 1024)
            finally:
                proc.stdin.close()


if __name__ == "__main__":
    unittest.main()
