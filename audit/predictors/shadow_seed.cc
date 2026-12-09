// A legal high-confidence loop entry. Exercise the same TAGE calls as a
// conditional lookahead branch. The fetch predictor's history is untouched.
#include "cbp2016_tage_sc_l.h"

int main() {
    auto &p = cbp2016_tage_sc_l;
    const uint64_t pc = 0x345670;
    cbp_hist_t history;
    p.lookahead_begin(history);
    p.lookahead_predict(pc, history);
    auto &entry = p.active_hist.ltable[p.LI ^ (p.LIB << 2)];
    entry.TAG = p.LTAG;
    entry.NbIter = 32;
    entry.CurrentIter = 1;
    entry.confid = 15;
    entry.age = 3;
    entry.dir = p.tage_pred;

    p.lookahead_begin(history);
    const bool dir = p.lookahead_predict(pc, history);
    const auto seed_before = Seed;
    const auto fetch_iter = entry.CurrentIter;
    p.lookahead_push(pc, 1, dir, pc + 4, history);
    std::cout << "valid=" << p.LVALID << " dir=" << dir
              << " loop=" << p.predloop << " tage=" << p.tage_pred
              << " fetch_iter_before=" << fetch_iter
              << " fetch_iter_after=" << entry.CurrentIter << " seed_before="
              << seed_before << " seed_after=" << Seed << '\n';
    return seed_before == Seed || fetch_iter != entry.CurrentIter;
}
