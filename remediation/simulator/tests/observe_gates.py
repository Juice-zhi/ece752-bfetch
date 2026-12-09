"""Install a passive observer in a *disposable copy* of corrected cbp2025."""
import argparse
from pathlib import Path


def replace_once(path, before, after):
    text = path.read_text()
    if text.count(before) != 1:
        raise ValueError(f"Cannot identify the single observation point in {path}")
    path.write_text(text.replace(before, after))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("disposable_cbp2025", type=Path)
    p.add_argument("--swap-arbitration", action="store_true", help="also inject B-Fetch priority over stride")
    args = p.parse_args()
    lib = args.disposable_cbp2025.resolve() / "lib"
    if lib == Path(__file__).resolve().parents[3] / "cbp2025/lib":
        raise ValueError("Use a separate disposable source copy")
    replace_once(lib / "bfetch.h", "        if (use_filter && !filter_allows(load_pc)) {",
                 """        const bool allow = !use_filter || filter_allows(load_pc);
        fprintf(stderr, "A C %lu %lu %d\\n", cycle, load_pc, allow);
        if (!allow) {""")
    point = "      bfetch.filter_feedback(f.pc, f.useful, f.probe, cycle);"
    replace_once(lib / "uarchsim.cc", point,
                 """      if (f.issue_cycle > f.cycle) std::abort();
      fprintf(stderr, "A F %lu %lu %lu %d %d\\n", f.cycle, cycle, f.pc, f.useful, f.probe);
""" + point)
    point = "      auto &lanes = memory ? ldst_lanes : alu_lanes;"
    replace_once(lib / "uarchsim.cc", point,
                 """      if (memory) observe("READY_DEMAND", op->seq);
""" + point)
    point = "      if (ldst_lanes && ldst_lanes->schedule(cycle, 0) == MAX_CYCLE) {"
    replace_once(lib / "uarchsim.cc", point,
                 """      observe(kind == CacheAccess::Stride ? "READY_STRIDE" : "READY_BFETCH", p.address);
""" + point)
    if args.swap_arbitration:
        lines = ["   if (PREFETCHER_ENABLE) issue_prefetches(prefetcher, CacheAccess::Stride);",
                 "   if (BFETCH_ENABLE) issue_prefetches(bfetch, CacheAccess::BFetch);"]
        replace_once(lib / "uarchsim.cc", "\n".join(lines), "\n".join(reversed(lines)))
