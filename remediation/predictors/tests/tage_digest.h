// Test-only. Include after cbp2016_tage_sc_l.h in its owning translation unit.
// Explicit values, little-endian FNV-1a, no addresses, padding or container layout.
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <type_traits>
#include <vector>

namespace tage_test {

struct Hash {
    uint64_t value = UINT64_C(14695981039346656037);

    template<class T, std::enable_if_t<std::is_integral_v<T>, int> = 0>
    void add(T x) {
        uint64_t bits = static_cast<uint64_t>(x);
        for (unsigned i = 0; i < sizeof(T); ++i) {
            value ^= bits & 255;
            value *= UINT64_C(1099511628211);
            bits >>= 8;
        }
    }

    template<class T, size_t N> void add(const T (&a)[N]) {
        for (const auto& x : a) add(x);
    }
    template<class T, size_t N> void add(const std::array<T, N>& a) {
        for (const auto& x : a) add(x);
    }
};

inline void add_loop_entry(Hash& d, const lentry& e) {
    d.add(e.NbIter); d.add(e.CurrentIter); d.add(e.TAG);
    d.add(e.confid); d.add(e.age); d.add(e.dir);
}

inline uint64_t history_hash(const cbp_hist_t& h) {
    Hash d;
    d.add(h.GHIST); d.add(h.ghist); d.add(h.phist); d.add(h.ptghist);
    const auto folded = [&](const auto& bank) {
        for (const auto& f : bank) {
            d.add(f.comp); d.add(f.CLENGTH); d.add(f.OLENGTH); d.add(f.OUTPOINT);
        }
    };
    folded(h.ch_i);
    for (const auto& bank : h.ch_t) folded(bank);
    d.add(h.L_shist); d.add(h.S_slhist); d.add(h.T_slhist);
    d.add(h.IMHIST); d.add(h.IMLIcount); d.add(h.WITHLOOP);
    d.add(uint64_t(h.ltable.size()));
    for (const auto& e : h.ltable) add_loop_entry(d, e);
    d.add(h.seed);
    return d.value;
}

inline uint64_t scratch_hash(const TagePrediction& s) {
    Hash d;
    d.add(s.GI); d.add(s.GTAG); d.add(s.BI); d.add(s.THRES);
    d.add(s.predloop); d.add(s.LIB); d.add(s.LI); d.add(s.LHIT);
    d.add(s.LTAG); d.add(s.LVALID); d.add(s.tage_pred); d.add(s.alttaken);
    d.add(s.LongestMatchPred); d.add(s.HitBank); d.add(s.AltBank);
    d.add(s.pred_inter); d.add(s.LowConf); d.add(s.HighConf); d.add(s.MedConf);
    d.add(s.AltConf); d.add(s.BIM); d.add(s.LSUM);
    return d.value;
}

inline uint64_t tables_hash() {
    Hash d;
    for (int i = 0; i < (1 << LOGB); ++i) {
        d.add(btable[i].pred); d.add(btable[i].hyst);
    }
    // All logical gtable pointers alias these two physical allocations.
    for (int physical : {1, BORN}) {
        for (int i = 0; i < SizeTable[physical]; ++i) {
            const auto& e = gtable[physical][i];
            d.add(e.ctr); d.add(e.tag); d.add(e.u);
        }
    }
    d.add(NOSKIP); d.add(SizeTable); d.add(m); d.add(TB); d.add(logg);
    d.add(use_alt_on_na); d.add(TICK);
    d.add(Bias); d.add(BiasSK); d.add(BiasBank); d.add(FirstH); d.add(SecondH);
    d.add(updatethreshold); d.add(Pupdatethreshold);
    d.add(WG); d.add(WL); d.add(WS); d.add(WT);
    d.add(WP); d.add(WI); d.add(WIM); d.add(WB);
    d.add(GGEHLA); d.add(LGEHLA); d.add(SGEHLA); d.add(TGEHLA);
    d.add(PGEHLA); d.add(IGEHLA); d.add(IMGEHLA);
    d.add(Gm); d.add(Lm); d.add(Sm); d.add(Tm);
    d.add(Pm); d.add(Im); d.add(IMm);
    return d.value;
}

struct Snapshot {
    uint64_t history, tables, checkpoints, scratch, seed;
    uint64_t combined() const {
        Hash d;
        d.add(history); d.add(tables); d.add(checkpoints); d.add(scratch); d.add(seed);
        return d.value;
    }
};

inline Snapshot snapshot(const CBP2016_TAGE_SC_L& p) {
    Hash checkpoints;
    std::vector<uint64_t> keys;
    for (const auto& kv : p.pred_time_histories) keys.push_back(kv.first);
    std::sort(keys.begin(), keys.end());
    checkpoints.add(uint64_t(keys.size()));
    for (auto key : keys) {
        checkpoints.add(key);
        checkpoints.add(history_hash(p.pred_time_histories.at(key)));
    }
    checkpoints.add(uint64_t(p.loop_events.size()));
    for (const auto& [id, e] : p.loop_events) {
        checkpoints.add(id);
        for (const auto& entry : e.before) add_loop_entry(checkpoints, entry);
        checkpoints.add(e.chooser_before); checkpoints.add(e.pc);
        checkpoints.add(e.tage_prediction); checkpoints.add(e.predicted);
        checkpoints.add(e.direction); checkpoints.add(e.resolved);
        checkpoints.add(e.seed); checkpoints.add(e.phist); checkpoints.add(e.ptghist);
    }
    return {history_hash(p.active_hist), tables_hash(), checkpoints.value,
            scratch_hash(p.scratch), p.active_hist.seed};
}
} // namespace tage_test
