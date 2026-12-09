// Compile with the adapter under test on the include path. The entries below
// are legal loop table states. Setting them directly separates scratch identity
// from the question of which training trace first reaches that state.
#include "cond_branch_predictor_interface.cc"
#include <cstdlib>
#include <cstring>
#include <iostream>

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    const bool interleaved = std::strcmp(argv[1], "interleaved") == 0;
    auto &p = cbp2016_tage_sc_l;
    const uint64_t a = 0x345670, b = a + 4;
#ifdef INTEGRATED
    beginCondDirPredictor();
    auto lookup = [&](uint64_t pc) { return p.scratch.predict(pc, p.active_hist); };
    auto &select = p.scratch;
    auto &seed = p.active_hist.seed;
#else
    auto lookup = [&](uint64_t pc) { return p.lookahead_predict(pc, p.active_hist); };
    auto &select = p;
    auto &seed = Seed;
#endif
    auto install = [&](uint64_t pc) {
        lookup(pc);
        const auto index = select.LI ^ (select.LIB << 2);
        auto &e = p.active_hist.ltable.at(index);
        e.TAG = select.LTAG;
        e.confid = 15;
        e.NbIter = 32;
        e.CurrentIter = 1;
        e.age = 3;
        e.dir = select.tage_pred;
        return index;
    };
    const auto index_a = install(a), index_b = install(b);
    if (index_a == index_b) return 2;
    const bool dir = get_cond_dir_prediction(0, 0, a, 0);
    if (!select.LVALID || select.predloop != dir) return 2;
    if (interleaved) get_cond_dir_prediction(1, 0, b, 0);
    const auto count = p.pred_time_histories.size();
    const uint64_t expected_seed = seed;
    // Direct relookup must read state without changing the RNG, creating
    // a prediction checkpoint, or advancing either loop's history.
    lookup(interleaved ? b : a);
    if (seed != expected_seed || p.pred_time_histories.size() != count ||
        p.active_hist.ltable.at(index_a).CurrentIter != 1 ||
        p.active_hist.ltable.at(index_b).CurrentIter != 1) return 2;
    spec_update(0, 0, a, InstClass::condBranchInstClass, dir, dir, dir ? a : a + 4);
    const auto iter_a = p.active_hist.ltable.at(index_a).CurrentIter;
    const auto iter_b = p.active_hist.ltable.at(index_b).CurrentIter;
    std::cout << argv[1] << " older_index=" << index_a << " younger_index=" << index_b
              << " iterations=" << iter_a << ',' << iter_b
              << " prediction_checkpoints=" << p.pred_time_histories.size() << '\n';
    return iter_a == 2 && iter_b == 1 && p.pred_time_histories.size() == count ? 0 : 1;
}
