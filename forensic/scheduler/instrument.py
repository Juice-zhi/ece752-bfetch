"""Attach an absolute-cycle observer to a disposable upstream source export."""
from pathlib import Path
from shutil import copyfile
import sys

root = Path(sys.argv[1]) / "lib"
copyfile(Path(__file__).with_name("observer.h"), root / "observer.h")

def replace(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)

scheduler = root / "resource_schedule.cc"
s = scheduler.read_text()
s = replace(s, '#include "resource_schedule.h"', '#include "resource_schedule.h"\n#include "observer.h"')
for name, commit in [("start_cycle", "true"), ("try_cycle", "false")]:
    cond = f"if (sched[MOD_S({name},depth)] < width)"
    s = replace(s, cond, f"lane_observer::offer(this, width, base_cycle, depth, {name}, MOD_S({name},depth), sched[MOD_S({name},depth)], {commit});\n      " + cond)
s = replace(s, "assert(new_base_cycle >= base_cycle);", "assert(new_base_cycle >= base_cycle);\n   lane_observer::advance(this, new_base_cycle);")
scheduler.write_text(s)

uarch = root / "uarchsim.cc"
s = uarch.read_text()
s = replace(s, '#include "resource_schedule.h"', '#include "resource_schedule.h"\n#include "observer.h"')
s = replace(s, "uint64_t seq_no = num_uop;", "uint64_t seq_no = num_uop;\n   lane_observer::seq = seq_no; lane_observer::pc = inst->pc;")
s = replace(s, "uint64_t exec_cycle = fetch_cycle + PIPELINE_FILL_LATENCY;", "lane_observer::fetch = fetch_cycle; lane_observer::site = \"demand\";\n   uint64_t exec_cycle = fetch_cycle + PIPELINE_FILL_LATENCY;")
s = replace(s, "if (ldst_lanes) exec_cycle = ldst_lanes->try_schedule", "lane_observer::fetch = fetch_cycle; lane_observer::site = \"load-query\";\n   if (ldst_lanes) exec_cycle = ldst_lanes->try_schedule")
if "drain_prefetches(bfetch);" in s:
    s = replace(s, "drain_prefetches(prefetcher);", '{lane_observer::site = "stride"; drain_prefetches(prefetcher);}')
    s = replace(s, "drain_prefetches(bfetch);", 'lane_observer::site = "bfetch"; drain_prefetches(bfetch);')
else:
    s = replace(s, "if(ldst_lanes) cycle_pf_exec", 'lane_observer::site = "stride";\n            if(ldst_lanes) cycle_pf_exec')
uarch.write_text(s)
