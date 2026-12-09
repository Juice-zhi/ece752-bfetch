"""Add a printf-only decision/feedback observer to a scratch copy of cbp2025."""
import argparse
from pathlib import Path


def replace(path, old, new):
    data = path.read_text()
    assert data.count(old) == 1, (path, old)
    path.write_text(data.replace(old, new))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cbp2025", type=Path, help="disposable copy of the evidence tree's cbp2025")
    lib = parser.parse_args().cbp2025 / "lib"
    replace(lib / "cache.h", "struct PrefetchFeedback {", "struct PrefetchFeedback {\n    uint64_t observer_access_cycle;")
    for owner, useful in [("line", "true"), ("victim", "false")]:
        original = f"pf_feedback.push_back({{{owner}.pf_pc, {useful}, {owner}.pf_probe}});"
        observed = original.replace("push_back({", "push_back({cycle, ")
        replace(lib / "cache.cc", original, observed)
    original = "         bfetch.filter_feedback(f.pc, f.useful, f.probe);"
    replace(lib / "uarchsim.cc", original, """      {
         fprintf(stderr, "F %lu %lu %d %d\\n", f.observer_access_cycle, f.pc, f.useful, f.probe);
""" + original + "\n      }")
    original = "        ++stat_candidates;"
    replace(lib / "bfetch.h", original, original + """
        fprintf(stderr, "C %lu %lu %d\\n", cycle, load_pc, filter_allows(load_pc));""")


if __name__ == "__main__":
    main()
