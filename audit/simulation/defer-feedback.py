"""Make one diagnostic counterfactual in a scratch copy of the evidence source."""
import argparse
from pathlib import Path


def replace(path, old, new):
    data = path.read_text()
    assert data.count(old) == 1, (path, old)
    path.write_text(data.replace(old, new))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cbp2025", type=Path, help="unmodified disposable evidence source copy")
    lib = parser.parse_args().cbp2025 / "lib"

    # Carry the initiating cache-access timestamp. Even zero tag latency cannot give earlier feedback.
    replace(lib / "cache.h", "struct PrefetchFeedback {", "struct PrefetchFeedback {\n    uint64_t diagnostic_access_cycle;")
    for owner, useful in [("line", "true"), ("victim", "false")]:
        original = f"pf_feedback.push_back({{{owner}.pf_pc, {useful}, {owner}.pf_probe}});"
        replace(lib / "cache.cc", original, original.replace("push_back({", "push_back({cycle, "))

    replace(lib / "bfetch.h", "#include <deque>", "#include <deque>\n#include <map>")
    original = "    // Feedback from the L1D"
    replace(lib / "bfetch.h", original, """    struct DeferredFeedback { uint64_t pc; bool useful; bool probe; };
    // std::multimap preserves insertion order among keys that compare equal.
    std::multimap<uint64_t, DeferredFeedback> diagnostic_pending;
    void diagnostic_enqueue(uint64_t cycle, uint64_t pc, bool useful, bool probe) {
        diagnostic_pending.emplace(cycle, DeferredFeedback{pc, useful, probe});
    }
    void diagnostic_apply(uint64_t now) {
        auto it = diagnostic_pending.begin();
        while (it != diagnostic_pending.end() && it->first <= now) {
            const auto event = it->second;
            filter_feedback(event.pc, event.useful, event.probe);
            it = diagnostic_pending.erase(it);
        }
    }

""" + original)
    replace(lib / "bfetch.h", "        ++stat_candidates;", "        diagnostic_apply(cycle);\n        ++stat_candidates;")
    replace(lib / "uarchsim.cc", "bfetch.filter_feedback(f.pc, f.useful, f.probe);",
            "bfetch.diagnostic_enqueue(f.diagnostic_access_cycle, f.pc, f.useful, f.probe);")
    # Aggregate delivered events through EOF. This last update cannot influence any gate.
    replace(lib / "uarchsim.cc", "      bfetch.print_stats();", "      bfetch.diagnostic_apply(UINT64_MAX);\n      bfetch.print_stats();")


if __name__ == "__main__":
    main()
