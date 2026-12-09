"""Apply observation-only substitutions to a disposable git archive."""
import sys
from pathlib import Path

kind, directory = sys.argv[1:]
lib = Path(directory) / 'lib'

def change(name, old, new):
    file = lib / name
    source = file.read_text()
    if source.count(old) != 1:
        raise RuntimeError((file, old, source.count(old)))
    file.write_text(source.replace(old, new))

if kind == "upstream":
    # For the default configuration only, the L1D is uniquely latency=3.
    # Logging on return preserves host order at this level. No new state at all.
    change("cache.cc", "   return(avail);", '''   if (latency == 3)
      fprintf(stderr, "L1 %lu %lu %d %d %lu\\n", cycle, addr, int(pf), int(hit), avail);
   return(avail);''')
elif kind == "integration":
    change("uarchsim.cc", "   bool activity_observed = false;", '''   fprintf(stderr, "STEP %lu %lu %lu\\n", num_uop, inst->pc, fetch_cycle);
   bool activity_observed = false;''')
    change("uarchsim.cc", "            L1.access(cycle_pf_exec", '''            fprintf(stderr, "ISS %lu %lu %lu %lu %d\\n", p.cycle_generated, cycle_pf_exec, p.address, p.pc, p.probe);
            L1.access(cycle_pf_exec''')
    change("uarchsim.cc", "      data_cache_cycle = L1.access(exec_cycle, true/*read*/, inst->addr);",
           '''   {
            fprintf(stderr, "LOAD %lu %lu %lu\\n", inst->pc, exec_cycle, inst->addr);
            data_cache_cycle = L1.access(exec_cycle, true/*read*/, inst->addr);
         }''')
    change("uarchsim.cc", "         bfetch.filter_feedback(f.pc, f.useful, f.probe);", '''      {
         fprintf(stderr, "DEL %lu %lu %d %d\\n", fetch_cycle, f.pc, f.useful, f.probe);
         bfetch.filter_feedback(f.pc, f.useful, f.probe);
      }''')
    change("uarchsim.cc", "      bfetch.on_branch_decode(*brecs", '''      fprintf(stderr, "DEC %lu %lu\\n", inst->pc, predict_cycle + DQ_LATENCY);
      bfetch.on_branch_decode(*brecs''')
    for symbol,sign in (("line","true"),("victim","false")):
        statement = f"pf_feedback.push_back({{{symbol}.pf_pc, {sign}, {symbol}.pf_probe}});"
        change("cache.cc", statement, '''{
                  fprintf(stderr, "FB %lu %lu %lu %d %d %lu\\n", cycle, addr, OWNER.pf_pc, SIGN, OWNER.pf_probe, OWNER.timestamp);
                  STATEMENT
               }'''.replace("OWNER",symbol).replace("SIGN",sign).replace("STATEMENT",statement))
    change("cache.cc", "   if (!pf) demand_lat_sum", '''   if (track_pf)
      fprintf(stderr, "TAG %lu %lu %d %d %lu\\n", cycle, addr, pf, hit, avail);
   if (!pf) demand_lat_sum''')
    change("bfetch.h", "        ++stat_candidates;", '''        fprintf(stderr, "GATE %lu %lu %lu %d %d %d %d\\n", cycle, block, load_pc,
            filter[0][filter_index(load_pc, 0)], filter[1][filter_index(load_pc, 1)],
            filter[2][filter_index(load_pc, 2)], filter_allows(load_pc));
        ++stat_candidates;''')
    change("bfetch.h", "        queue.insert(pos, p);", '''        fprintf(stderr, "ENQ %lu %lu %lu %d %zu\\n", cycle, block, load_pc, probe, queue.size());
        queue.insert(pos, p);''')
else:
    raise ValueError(kind)
