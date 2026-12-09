// Independently exercise the unmodified header at the immutable start revision.
#include "cbp2016_tage_sc_l.h"

int main() {
    auto& p = cbp2016_tage_sc_l;
    constexpr uint64_t loop = 0x345670, arch_pc = 0x5578;
    cbp_hist_t walk;
    // Compute a legal way-0 tag and index independently of prediction scratch.
    const int base = p.lindex(loop);
    const int high = (loop >> (LOGL - 2)) & ((1 << (LOGL - 2)) - 1);
    const auto tag = loop >> (LOGL - 2);
    auto& entry = p.active_hist.ltable[base ^ (high << 2)];
    entry.TAG = (tag ^ (tag >> LOOPTAG)) & ((1 << LOOPTAG) - 1);
    entry.NbIter = 32;
    entry.CurrentIter = 1;
    entry.confid = CONFLOOP;
    entry.age = 3;
    p.predict(1, 0, loop);
    entry.dir = p.tage_pred;
    p.predict(2, 0, arch_pc);
    const int bi = p.BI;
    const uint64_t seed = Seed;
    p.lookahead_begin(walk);
    p.lookahead_predict(loop, walk);
    p.lookahead_push(loop, 1, entry.dir, loop - 4, walk);
    std::cout << "before bi=" << bi << " seed=" << seed << " arch_iter=1\n"
              << "after bi=" << p.BI << " seed=" << Seed
              << " arch_iter=" << entry.CurrentIter
              << " walk_iter=" << walk.ltable[base ^ (high << 2)].CurrentIter << '\n';
    const bool contaminated = p.BI != bi && Seed != seed && entry.CurrentIter == 1 &&
                              walk.ltable[base ^ (high << 2)].CurrentIter == 2;
    p.setup();
    std::cout << "setup after activity remaining checkpoints=" << p.pred_time_histories.size()
              << " seed=" << Seed << '\n';
    return contaminated && p.pred_time_histories.size() == 2 && Seed != seed ? 0 : 1;
}
