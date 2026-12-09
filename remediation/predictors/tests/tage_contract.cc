// Compile against either the immutable project header or the repaired one.
// Callback order is synthetic. Both cases use legal directions/targets.
#include "cbp2016_tage_sc_l.h"
#include <string>
#include <climits>

int main(int argc, char** argv) {
    const bool expect_repaired = argc == 2 && std::string(argv[1]) == "repaired";
    auto& p = cbp2016_tage_sc_l;
    p.setup();

    if (argc == 2 && std::string(argv[1]) == "cursor") {
        // Reachable after 2^31 ring inserts. Resume exactly at the old signed
        // boundary without simulating a billion branches.
        p.active_hist.ptghist = INT32_MIN;
        p.TrackOtherInst(0x1000, 0, true, true, 0x1010);
        const auto position = static_cast<uint64_t>(p.active_hist.ptghist);
        std::cout << "cursor after two inserts=" << position << '\n';
        return position == static_cast<uint64_t>(INT32_MIN) - 2 ? 0 : 6;
    }

    // Distinct way-zero entries. A predicts false, advances in that direction
    // and resolves true, after B has already advanced and resolved correctly.
    const uint64_t a = 0x343670, b = 0x7780;
    auto install = [&](uint64_t pc) {
        const uint64_t bank = (pc ^ (pc >> 2)) & 7;
        const uint64_t skew = (pc >> 3) & 7;
        const auto index = (bank ^ skew) << 2;
        const uint64_t tag = pc >> 3;
        auto& e = p.active_hist.ltable[index];
        e.TAG = (tag ^ (tag >> LOOPTAG)) & ((1 << LOOPTAG) - 1);
        e.NbIter = 32;
        e.CurrentIter = 1;
        e.confid = CONFLOOP;
        e.age = 3;
        e.dir = false;
        return index;
    };
    const auto ia = install(a);
    const auto ib = install(b);
    if (ia == ib) return 2;
    p.active_hist.WITHLOOP = 0;
    const auto pred_a = p.predict(1, 0, a);
    p.history_update(1, 0, a, 1, pred_a, !pred_a, !pred_a ? a - 16 : a + 4);
    const auto pred_b = p.predict(2, 0, b);
    p.history_update(2, 0, b, 1, pred_b, pred_b, pred_b ? b - 16 : b + 4);
    p.update(2, 0, b, pred_b, pred_b, pred_b ? b - 16 : b + 4);
    auto before = p.active_hist.ltable[ib].CurrentIter;
    p.update(1, 0, a, !pred_a, pred_a, !pred_a ? a - 16 : a + 4);
    auto after = p.active_hist.ltable[ib].CurrentIter;
    std::cout << "younger entry=" << ib << " iter before older resolve=" << before
              << " after=" << after << " older_entry=" << ia << '\n';
    if (pred_a || pred_b || before != 2 || after != (expect_repaired ? 2 : 1)) return 3;

    // The callbacks carry a dynamic successor, including fallthrough on exit.
    // Observe whether an exit from a repeated backward conditional resets IMLI.
    constexpr uint64_t pc = 0x4550;
    const uint64_t initial = p.active_hist.IMLIcount;
    for (uint64_t seq = 3; seq < 7; ++seq) {
        const bool dir = seq < 6;
        const uint64_t next_pc = dir ? pc - 16 : pc + 4;
        const auto pred = p.predict(seq, 0, pc);
        p.history_update(seq, 0, pc, 1, pred, dir, next_pc);
        p.update(seq, 0, pc, dir, pred, next_pc);
        std::cout << "IMLI dir=" << dir << " pc=" << pc << " successor=" << next_pc
                  << " count=" << p.active_hist.IMLIcount << '\n';
    }
    if (p.active_hist.IMLIcount != initial + 3) return 4;

    // A legal training-table intervention between fetch and resolve makes the
    // lookup using the original checkpoint vote in the opposite direction.
    // Correctness of the speculative loop transition follows the direction
    // actually installed at fetch, independently of this later vote.
    const uint64_t c = 0x8834;
    const auto ic = install(c);
    for (int i = 0; i < (1 << LOGBIAS); ++i)
        Bias[i] = BiasSK[i] = BiasBank[i] = -32;
    const bool fetch_dir = p.predict(7, 0, c);
    p.history_update(7, 0, c, 1, fetch_dir, true, c - 16);
    for (int i = 0; i < (1 << LOGBIAS); ++i)
        Bias[i] = BiasSK[i] = BiasBank[i] = 31;
    const auto& checkpoint = p.pred_time_histories.at(p.get_unique_inst_id(7, 0));
#ifdef REPAIRED_TAGE
    TagePrediction lookup{};
    const bool later_dir = lookup.predict(c, checkpoint);
#else
    const bool later_dir = p.predict_using_given_hist(7, 0, c, checkpoint, false);
#endif
    p.update(7, 0, c, true, fetch_dir, c - 16);
    const auto trip_count = p.active_hist.ltable[ic].NbIter;
    std::cout << "trained-bias intervention: fetch_dir=" << fetch_dir
              << " recomputed_dir=" << later_dir << " actual=1 after_NbIter=" << trip_count << '\n';
    return !fetch_dir && later_dir && trip_count == (expect_repaired ? 0 : 32) ? 0 : 5;
}
