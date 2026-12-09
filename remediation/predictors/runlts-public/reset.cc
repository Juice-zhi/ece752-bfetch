// Private candidate only. Hash typed values rather than object bytes, addresses or padding.
#define PUBLIC_RUNLTS_RESET_TEST
#include "my_cond_branch_predictor.cc"
#include <cinttypes>
#include <algorithm>

namespace nRUNLTS {
struct ResetObserver {
    uint64_t sum = 14695981039346656037ull;

    void value(uint64_t x) {
        for (unsigned i = 0; i < 8; ++i) {
            sum ^= x & 255;
            sum *= 1099511628211ull;
            x >>= 8;
        }
    }

    template<class T> void range(const T& values) {
        for (auto x : values) value(x);
    }

    template<class T> void component(const T& group) {
        range(group.weight_ctr);
        for (const auto& c : group.components) {
            value(c.log_size);
            value(c.ctr_width);
            range(c.values);
        }
    }

    void history(const cbp_hist_t& h) {
        auto folds = [this](const auto& a) {
            for (const auto& f : a) {
                value(f.comp); value(f.CLENGTH); value(f.OLENGTH); value(f.OUTPOINT);
            }
        };
        folds(h.ch_i); folds(h.ch_t[0]); folds(h.ch_t[1]);
        range(h.ghist); range(h.L_shist); range(h.S_slhist); range(h.T_slhist); range(h.C_hist);
        range(h.best_reg); range(h.register_values);
        value(h.perceptron_sum_at_prediction); value(h.phist); value(h.ptghist);
        value(h.GHIST); value(h.fphist); value(h.CallStackPtr);
        value(h.last_backward_target); value(h.last_backward_pc); value(h.BrIMLI); value(h.TaIMLI);
    }

    uint64_t fingerprint(const RUNLTS& p) {
        range(p.m); range(p.TB); range(p.logg); range(p.SizeTable); range(p.bim_pred);
        range(p.bim_hyst); range(p.use_alt_on_na); range(p.Pupdatethreshold);
        value(p.Seed); value(p.TICK); value(p.NewlyDecay); value(p.NewlyUseful);
        value(p.FirstH); value(p.SecondH); value(p.updatethreshold);
        for (auto bank : {1, BORN}) {
            assert(p.gtable[bank] == (bank == 1 ? p.low_storage.get() : p.high_storage.get()));
            for (int i = 0; i < p.SizeTable[bank]; ++i) {
                const auto& e = p.gtable[bank][i];
                value(e.ctr); value(e.tag); value(e.useful_or_newly_alloc);
            }
        }
        for (int i = 1; i <= NHIST; ++i)
            assert(p.gtable[i] == p.gtable[i < BORN ? 1 : BORN]);
        component(p.bias_components); component(p.IMLI_components); component(p.global_GEHL_components);
        component(p.path_GEHL_components); component(p.local1_GEHL_components);
        component(p.local2_GEHL_components); component(p.local3_GEHL_components);
        component(p.call_stack_GEHL_components);
        for (const auto& bank : p.RBias.array1) range(bank);
        for (const auto& bank : p.RBias.array2) range(bank);
        for (const auto& bank : p.RBias.array3) range(bank);
        range(p.WR.array1); range(p.WR.array2); range(p.WR.array3);
        for (const auto& r : p.RegFileState) {
            value(r.valid); value(r.payload); value(r.ctr);
        }
        const auto& v = p.pv;
        range(v.GI); range(v.GTAG); value(v.BI); value(v.HitBank); value(v.AltBank);
        value(v.LSUM); value(v.THRES); value(v.BIM); value(v.SCPRED); value(v.tage_pred);
        value(v.LowConf); value(v.MedConf); value(v.HighConf); value(v.AltConf);
        value(v.alttaken); value(v.LongestMatchPred); value(v.pred_inter); value(v.final_prediction);
        history(p.active_hist);
        std::vector<uint64_t> keys;
        for (const auto& kv : p.pred_time_histories) keys.push_back(kv.first);
        std::sort(keys.begin(), keys.end());
        value(keys.size());
        for (auto key : keys) { value(key); history(p.pred_time_histories.at(key)); }
        return sum;
    }
    static uint64_t rng(const RUNLTS& p) { return p.Seed; }
    static int tick(const RUNLTS& p) { return p.TICK; }
};
}

static uint64_t hash(const CBP2025_RUNLTS& p) {
    return nRUNLTS::ResetObserver{}.fingerprint(*p.state_for_test());
}

static void step(CBP2025_RUNLTS& p, unsigned i, bool report) {
    uint64_t seq = 4ull * i + 1;
    unsigned reg = i % 65;
    p.decode_notify(seq, 0, reg);
    p.execute_notify(seq, 0, reg, (i * 263u) ^ 0x712u);
    uint64_t pc = 0x500 + (i % 8) * 4;
    bool taken = i % 13 != 0 && (i / 64) % 3 != 2;
    uint64_t next = taken ? 0x4a8 : pc + 4;
    if (i % 17 == 0) p.TrackOtherInst(0x200, 4, true, true, 0x480);
    bool direction = p.predict(seq + 1, 0, pc);
    p.history_update(seq + 1, 0, pc, 1, direction, taken, next);
    p.update(seq + 1, 0, pc, taken, direction, next);
    if (i % 17 == 8) p.TrackOtherInst(0x4e0, 10, true, true, 0x204);
    const auto& impl = *p.state_for_test();
    if (report && i == 0) std::putchar('\n');
    if (report)
        std::printf("row %u pc=%" PRIu64 " pred=%d truth=%d seed=%" PRIu64 " tick=%d\n",
                    i, pc, int(direction), int(taken), nRUNLTS::ResetObserver::rng(impl),
                    nRUNLTS::ResetObserver::tick(impl));
}

int main() {
    CBP2025_RUNLTS p, independent;
    p.setup();
    auto cold = hash(p);
    for (unsigned i = 0; i < 4; ++i) {
        p.setup();
        assert(hash(p) == cold);
        p.terminate();
        p.terminate();
        assert(p.state_for_test() == nullptr);
    }
    p.setup();
    independent.setup();
    for (unsigned i = 0; i < 512; ++i) step(p, i, true);
    auto trained = hash(p);
    assert(hash(independent) == cold && trained != cold);
    p.predict(900000, 0, 0x504);
    p.predict(900001, 0, 0x508);
    assert(p.state_for_test()->pred_time_histories.size() == 2);
    auto pending = hash(p);
    for (unsigned i = 0; i < 512; ++i) step(independent, i, false);
    assert(hash(independent) == trained && hash(p) == pending);
    // A copied public handle deliberately retains the old shared implementation.
    CBP2025_RUNLTS alias = p;
    assert(alias.state_for_test() == p.state_for_test());
    p.setup();
    assert(alias.state_for_test() != p.state_for_test() && hash(alias) == pending);
    alias.update(900000, 0, 0x504, true, true, 0x480);
    assert(alias.state_for_test()->pred_time_histories.size() == 1);
    alias.terminate();
    assert(hash(p) == cold && p.state_for_test()->pred_time_histories.empty());
    bool stale_rejected = false;
    try { p.update(900000, 0, 0x504, true, true, 0x480); }
    catch (const std::out_of_range&) { stale_rejected = true; }
    assert(stale_rejected && hash(p) == cold && hash(independent) == trained);
    for (unsigned i = 0; i < 512; ++i) step(p, i, true);
    assert(hash(p) == trained);
    p.predict(900002, 0, 0x510);
    p.terminate();
    p.setup();
    assert(hash(p) == cold && hash(independent) == trained);
    std::printf("\nPASS empty=4 independent=2 stale-checkpoints=2 "
                "cold=%016" PRIx64 " trained=%016" PRIx64 " pending=%016" PRIx64 "\n",
                cold, trained, pending);
    // Exercise destruction of both an empty predictor and one with live state.
}
