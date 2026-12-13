#pragma once
// B-Fetch: branch prediction directed data prefetching (Kadjo et al., MICRO 2014),
// adapted to the CBP2025 trace-driven timing model. docs/bfetch_design.md maps each
// structure of the paper to this code and lists where we had to make choices.

#include <algorithm>
#include <array>
#include <cstdint>
#include <cassert>
#include <cmath>
#include <memory>
#include <optional>
#include <stdexcept>
#include <cstdio>
#include <deque>
#include <unordered_set>
#include <map>
#include <string>
#include <vector>
#include "sim_common_structs.h"
#include "core_lookahead.h"
#include "predictor_policy.h"

// A register write between two branches of the trace, for shadow scoring only.
struct RegisterWrite
{
    uint64_t reg;
    uint64_t value;
    bool loaded;   // a load since the last branch wrote the value or one it was computed from
    RegisterWrite(uint64_t reg, uint64_t value, bool loaded = false) : reg(reg), value(value), loaded(loaded) {}
};

// A branch in the dynamic stream. The simulator keeps the branch being simulated and the
// branches after it, read ahead from the trace, so the oracle can follow the true path and
// every lookahead can be checked against it.
struct BranchRecord
{
    uint64_t pc = 0;
    uint64_t next_pc = 0;               // taken target, or pc + 4 when not taken
    bool taken = false;
    bool cond = false;
    bool indirect = false;
    std::vector<std::pair<uint64_t, uint64_t>> loads;   // (pc, address) of the loads between this branch and the next
    std::vector<RegisterWrite> writes;                  // written from this branch up to the next
};

enum class LookaheadPredictor : uint8_t { Oracle = 0, Tournament = 1, Core = 2 };

// Alpha 21264 style tournament predictor, about 6.1 KB, close to the 6.55 KB baseline of the paper.
class TournamentPredictor
{
    static constexpr int LHT_BITS = 10;     // 1K local histories
    static constexpr int LHIST_BITS = 11;   // of 11 bits, indexing 2K 3-bit counters
    static constexpr int GHIST_BITS = 13;   // 8K global and 8K choice 2-bit counters
    static constexpr uint64_t LMASK = (1u << LHIST_BITS) - 1;
    static constexpr uint64_t GMASK = (1u << GHIST_BITS) - 1;
    std::array<uint16_t, 1 << LHT_BITS> lht{};
    std::array<uint8_t, 1 << LHIST_BITS> local_pht;
    std::array<uint8_t, 1 << GHIST_BITS> global_pht;
    std::array<uint8_t, 1 << GHIST_BITS> choice;   // >= 2 selects the global prediction

    static uint8_t sat(uint8_t c, bool up, uint8_t max) { return up ? (c < max ? c + 1 : c) : (c > 0 ? c - 1 : c); }
public:
    using LocalHistory = decltype(lht);
    const LocalHistory &local_histories() const { return lht; }
    static uint16_t next_local(uint16_t h, bool taken) { return ((h << 1) | taken) & LMASK; }
    static size_t lht_index(uint64_t pc) { return (pc >> 2) & ((1u << LHT_BITS) - 1); }

    TournamentPredictor() { local_pht.fill(3); global_pht.fill(1); choice.fill(2); }

    uint16_t local_history(uint64_t pc) const { return lht[lht_index(pc)]; }

    struct Prediction {
        uint16_t local_index, global_index;
        bool local, global, chosen;
    };

    Prediction observe(uint64_t ghist, uint16_t lhist) const
    {
        const auto li = static_cast<uint16_t>(lhist & LMASK);
        const auto gi = static_cast<uint16_t>(ghist & GMASK);
        const bool local = local_pht[li] >= 4;
        const bool global = global_pht[gi] >= 2;
        return {li, gi, local, global, choice[gi] >= 2 ? global : local};
    }

    bool predict(uint64_t ghist, uint16_t lhist) const { return observe(ghist, lhist).chosen; }

    void update(uint64_t pc, const Prediction &sample, bool taken)
    {
        uint16_t &lh = lht[lht_index(pc)];
        uint8_t &lc = local_pht[sample.local_index];
        uint8_t &gc = global_pht[sample.global_index];
        auto &which = choice[sample.global_index];
        if (sample.local != sample.global)
            which = sat(which, sample.global == taken, 3);
        lc = sat(lc, taken, 7);
        gc = sat(gc, taken, 3);
        lh = next_local(lh, taken);
    }
};

// Path confidence in the style of Malik et al. (PaCo), which the paper builds on: a JRS
// resetting counter per branch gives its confidence level, and the measured correctness rate
// of each level is used as the probability that the branch is predicted correctly.
class PathConfidence
{
    static constexpr int ENTRIES = 2048;
    std::array<uint8_t, ENTRIES> jrs{};   // 4-bit resetting counters
    std::array<uint32_t, 16> correct{};
    std::array<uint32_t, 16> total{};

    static size_t index(uint64_t pc, uint64_t ghist) { return ((pc >> 2) ^ ((ghist & 0xff) << 3)) % ENTRIES; }

public:
    struct Observation { size_t index; uint8_t level; };

    Observation observe(uint64_t pc, uint64_t ghist) const
    {
        const auto i = index(pc, ghist);
        return {i, jrs[i]};
    }

    double probability(uint64_t pc, uint64_t ghist) const
    {
        const uint8_t level = observe(pc, ghist).level;
        return (correct[level] + 1.0) / (total[level] + 2.0);
    }

    void update(const Observation &sample, bool was_correct)
    {
        correct[sample.level] += was_correct;
        if (++total[sample.level] >= (1u << 16)) {
            correct[sample.level] >>= 1;
            total[sample.level] >>= 1;
        }
        auto &level = jrs[sample.index];
        level = was_correct ? std::min<uint8_t>(level + 1, 15) : 0;
    }
};

class BFetch
{
public:
    // Sizes from Table I of the paper unless noted. BrTC and MHT sizes are defaults that
    // configure() can change, for the storage sensitivity study.
    static constexpr int BRTC_ENTRIES = 256;
    static constexpr int MHT_ENTRIES = 128;
    static constexpr int REGS_PER_MHT_ENTRY = 3;
    static constexpr int FILTER_ENTRIES = 2048;     // per table, three tables of 3-bit counters
    static constexpr int FILTER_THRESHOLD = 3;      // Table II
    static constexpr int PF_QUEUE_ENTRIES = 100;
    static constexpr int BTB_ENTRIES = 4096;        // stands in for the core's BTB, which B-Fetch reads for targets
    static constexpr int NUM_REGS = 66;             // int r0-r31, fp/simd r32-r63, flags r64, zero r65
    static constexpr int ZERO_REG = 65;
    static constexpr int RECENT_PF_ENTRIES = 64;    // our addition: skip blocks prefetched very recently
    static constexpr uint64_t PF_AGE_LIMIT = 32;    // cycles a queued prefetch may wait for a load/store slot
    static constexpr int MAX_DEPTH_LIMIT = 64;

    enum Stop { StopMaxDepth, StopConfidence, StopBrTCMiss, StopNoTarget, StopOffPath, NumStops };

    struct Config
    {
        LookaheadPredictor predictor = LookaheadPredictor::Oracle;
        double conf_threshold = 0.75;
        int max_depth = 32;
        int brtc_entries = BRTC_ENTRIES;
        int mht_entries = MHT_ENTRIES;
        int lookahead_width = 1;      // branches the lookahead stage follows per cycle
        bool per_load_filter = true;
        int filter_init = 2;          // each of the three counters
        int filter_threshold = FILTER_THRESHOLD;   // a load is allowed while its three counters sum to at least this
        uint64_t probe_phase = 0;
        uint64_t probe_period = 0;         // 0 as in the paper; N lets one blocked candidate in N through
        BFetchTrainingPolicy training_policy = BFetchTrainingPolicy::Retirement;
        WalkRegisterInputs registers;
        int shadow = 0;               // oracle mode only: also score the core predictor along the true path,
                                      // 1 with register values from the lookahead start, 2 with true values
    };

    BFetch()
    {
        for (auto &t : filter) t.fill(2);   // sum 6, so a load is blocked after a net two useless prefetches
        brtc.resize(BRTC_ENTRIES);
        mht.resize(MHT_ENTRIES);
    }

    void configure(const Config &c, CoreLookahead *core_lookahead)
    {
        if (!std::isfinite(c.conf_threshold) || c.conf_threshold < 0 || c.conf_threshold > 1 ||
            c.max_depth < 0 || c.max_depth > MAX_DEPTH_LIMIT || c.lookahead_width <= 0 ||
            c.brtc_entries <= 0 || c.mht_entries <= 0 || c.filter_init < 0 || c.filter_init > 7 ||
            c.filter_threshold < 0 || c.shadow < 0 || c.shadow > 2 ||
            (c.predictor != LookaheadPredictor::Oracle && c.predictor != LookaheadPredictor::Tournament &&
             c.predictor != LookaheadPredictor::Core) ||
            ((c.predictor == LookaheadPredictor::Core || c.shadow) && !core_lookahead) ||
            (c.shadow && c.predictor != LookaheadPredictor::Oracle) ||
            (c.registers.rbias && c.predictor != LookaheadPredictor::Core && c.shadow != 1))
            throw std::invalid_argument("invalid B-Fetch configuration");
        if ((c.probe_period == 0 && c.probe_phase != 0) ||
            (c.probe_period != 0 && c.probe_phase >= c.probe_period))
            throw std::invalid_argument("invalid retry phase");
        if (c.shadow && !core_lookahead->supports_isolated_observation())
            throw std::invalid_argument("shadow scoring requires an observer-isolated predictor adapter");
        if (walk && (mode == LookaheadPredictor::Core || shadow)) core->end();
        *this = BFetch{};
        training = c.training_policy;
        registers = c.registers;
        mode = c.predictor;
        conf_threshold = c.conf_threshold;
        depth_limit = c.max_depth;
        la_width = c.lookahead_width;
        use_filter = c.per_load_filter;
        filter_init = c.filter_init;
        filter_threshold = c.filter_threshold;
        probe_period = c.probe_period;
        initial_probe_phase = probe_phase = c.probe_phase;
        shadow = c.shadow != 0 && c.predictor == LookaheadPredictor::Oracle && core_lookahead != nullptr;
        shadow_fresh = shadow && c.shadow == 2;
        for (auto &t : filter) t.fill(static_cast<uint8_t>(c.filter_init));
        brtc.assign(c.brtc_entries, BrTCEntry{});
        mht.assign(c.mht_entries, MHTEntry{});
        core = core_lookahead;
    }

    BFetchTrainingPolicy training_policy() const { return training; }

    // ---------------------------------------------------------------- core pipeline hooks

    // Called at writeback. An older instruction completing late cannot overwrite a
    // younger architecturally visible value. Pending writes live in the core window.
    void record_write(uint64_t reg, uint64_t seq, uint64_t value, uint64_t ready)
    {
        if (reg >= arf.size()) return;
        auto &slot = arf[reg];
        if (!slot || seq > slot->seq) slot = RegWrite{seq, value, ready};
    }

    // The driver visits every modeled cycle that has work, after writebacks,
    // retirement and feedback, before decode and prefetch issue.
    uint64_t next_event_cycle() const
    {
        return std::min({walk ? walk->next_cycle : MAX_CYCLE,
                         lookups.empty() ? MAX_CYCLE : lookups.front().cycle,
                         candidates.empty() ? MAX_CYCLE : candidates.front().cycle});
    }

    void tick(uint64_t now)
    {
        if (next_event_cycle() < now)
            throw std::logic_error("B-Fetch stage skipped its modeled cycle");
        while (!candidates.empty() && candidates.front().cycle == now) {
            auto &c = candidates.front();
            candidate(c.block, c.pc, now, c.truth.get(), c.unknown);
            candidates.pop_front();
        }
        while (!lookups.empty() && lookups.front().cycle == now) {
            lookup(lookups.front());
            lookups.pop_front();
        }
        if (walk && walk->next_cycle == now) advance_walk(now);
    }

    // A branch reaches decode at `decode_cycle`. recs[0] is this branch, recs[1..] the true
    // branches after it. Starts a lookahead if the engine is idle. Call before the branch
    // predictors are updated with this branch.
    using TraceContext = std::shared_ptr<const std::deque<BranchRecord>>;

    void on_branch_decode(const std::deque<BranchRecord> &recs, uint64_t decode_cycle)
    {
        const size_t count = std::min(recs.size(), static_cast<size_t>(std::max(depth_limit, 1)));
        on_branch_decode(std::make_shared<const std::deque<BranchRecord>>(
                             recs.begin(), recs.begin() + count), decode_cycle);
    }

    void on_branch_decode(TraceContext recs, uint64_t decode_cycle)
    {
        if (!recs || recs->empty()) throw std::invalid_argument("missing B-Fetch initiating branch");
        // The paper reads RegVal into the MHT from the ARF as the branch goes by. Offsets learned
        // against that value absorb how far the ARF lags behind fetch, and the lookahead reads
        // the same lagging ARF, so the lag cancels out.
        DecodeSnapshot s;
        for (int r = 0; r < 32; r++) s.valid[r] = read_arf(r, decode_cycle, s.value[r]);
        decode_snaps.push_back(s);

        if (!walk && decode_cycle >= engine_free_cycle)
            start_walk(std::move(recs), decode_cycle);
        else
            ++stat_engine_busy;
    }

    // Width and history can leave several dynamic instances of the same PC in flight.
    // Save precisely the choices, indices and confidence level observed at prediction.
    void on_branch_prediction(uint64_t seq, uint64_t pc, bool cond, bool indirect)
    {
        BranchSample sample{};
        sample.seq = seq;
        sample.pc = pc;
        if (cond) {
            sample.direction = tournament.observe(ghist, tournament.local_history(pc));
            sample.confidence = confidence.observe(pc, ghist);
        }
        uint64_t target;
        if (indirect && btb_lookup(pc, target)) sample.target = target;
        predictions.push_back(sample);
    }

    void train_branch(uint64_t seq, uint64_t pc, uint64_t target, bool taken, InstClass cls, bool vote)
    {
        BranchRecord r;
        r.pc = pc;
        r.next_pc = target;
        r.taken = taken;
        r.cond = is_cond_br(cls);
        r.indirect = is_uncond_ind_br(cls);
        on_branch_resolve(seq, r, vote == taken);
    }

    // The configured in-order publication point consumes each fetch sample once.
    void on_branch_resolve(uint64_t seq, const BranchRecord &b, bool core_correct)
    {
        if (predictions.empty() || predictions.front().seq != seq || predictions.front().pc != b.pc)
            throw std::logic_error("B-Fetch prediction and resolution differ");
        const auto sample = predictions.front();
        predictions.pop_front();
        if (b.cond) {
            const bool tournament_correct = sample.direction.chosen == b.taken;
            ++stat_tournament_cond;
            stat_tournament_correct += tournament_correct;
            const bool correct = mode == LookaheadPredictor::Oracle ? true
                               : mode == LookaheadPredictor::Tournament ? tournament_correct : core_correct;
            confidence.update(sample.confidence, correct);
            tournament.update(b.pc, sample.direction, b.taken);
            ghist = (ghist << 1) | b.taken;
        }
        if (b.indirect) {
            ++indirect_total;
            indirect_correct += sample.target && *sample.target == b.next_pc;
        }
        if (b.taken) btb_update(b.pc, b.next_pc);
    }

    // An instruction commits: learn BrTC links and MHT offsets in program order.
    void on_commit(uint64_t pc, const ExecuteInfo &ei, const std::array<uint64_t, 66> *arch_entry = nullptr, const std::array<bool, 66> *arch_valid = nullptr)
    {
        const InstClass cls = ei.dec_info.insn_class;
        if (cls == InstClass::loadInstClass && bb_valid && ei.mem_va.has_value() && !ei.dec_info.src_reg_info.empty()) {
            const uint64_t reg = ei.dec_info.src_reg_info[0];   // base register
            if (reg == ZERO_REG) learn_load(pc, reg, ei.mem_va.value(), 0);
            else if (reg < 32 && bb_snap.valid[reg]) learn_load(pc, reg, ei.mem_va.value(), bb_snap.value[reg], (arch_entry && arch_valid && (*arch_valid)[reg]) ? std::optional<uint64_t>((*arch_entry)[reg]) : std::nullopt);
        }
        if (is_br(cls)) {
            const uint64_t target = ei.next_pc;
            const uint64_t key = bb_key(pc, target);
            if (have_prev_branch) brtc_update(prev_key, pc, is_cond_br(cls), is_uncond_ind_br(cls));
            prev_key = key;
            have_prev_branch = true;
            bb_key_cur = key;
            bb_valid = !decode_snaps.empty();
            if (bb_valid) {   // branches commit in the order they decoded
                bb_snap = decode_snaps.front();
                decode_snaps.pop_front();
            }
        }
    }

    // Feedback from the L1D about a block B-Fetch prefetched for `load_pc`.
    void filter_feedback(uint64_t load_pc, bool useful, bool probe = false, [[maybe_unused]] uint64_t cycle = 0)
    {
        if (probe) {
            stat_probe_useful += useful;
            stat_probe_unused += !useful;
        }
        // Cache ownership is typed. A B-Fetch load at PC zero is a known owner.
        int before = 0, after = 0;
        for (int t = 0; t < 3; t++) {
            uint8_t &c = filter[t][filter_index(load_pc, t)];
            before += c;
            c = useful ? std::min<uint8_t>(c + 1, 7) : (c > 0 ? c - 1 : 0);
            after += c;
        }
        if (probe) {
            stat_probe_increased += after > before;
            stat_probe_decreased += after < before;
            if (before < filter_threshold && after >= filter_threshold) {
                ++stat_probe_recovered;
                if (recovered_pcs.insert(load_pc).second)
                    awaiting_allowed.insert(load_pc);
            }
            stat_probe_suppressed += before >= filter_threshold && after < filter_threshold;
        }
    }

    // ---------------------------------------------------------------- prefetch queue, same interface as StridePrefetcher

    // A prefetch may take any free load/store slot up to PF_AGE_LIMIT cycles after it was made,
    // including cycles in which fetch was stalled; the drain loop drops it after that.
    uint64_t last_issue_cycle(const Prefetch &p) const { return p.cycle_generated + PF_AGE_LIMIT; }
    void drop(const Prefetch &p)
    {
        // An enqueue that never reaches the cache cannot suppress a later retry.
        for (auto &slot : recent)
            if (slot == p.address) slot.reset();
        ++stat_dropped_old;
        --stat_issued;
        stat_probe_expired += p.probe;
        stat_probe_issued -= p.probe;
    }

    bool issue(Prefetch &p, uint64_t cycle)
    {
        if (!queue.empty() && queue.front().cycle_generated <= cycle) {
            p = queue.front();
            queue.pop_front();
            ++stat_issued;
            stat_probe_issued += p.probe;
            return true;
        }
        return false;
    }

    void put_back(const Prefetch &p)
    {
        ++stat_put_back;
        --stat_issued;
        stat_probe_put_back += p.probe;
        stat_probe_issued -= p.probe;
        queue.push_front(p);
    }

    uint64_t get_oldest_pf_cycle() const { return queue.empty() ? MAX_CYCLE : queue.front().cycle_generated; }

    Config configuration() const
    {
        Config c;
        c.predictor = mode;
        c.training_policy = training_policy();
        c.conf_threshold = conf_threshold;
        c.max_depth = depth_limit;
        c.brtc_entries = static_cast<int>(brtc.size());
        c.mht_entries = static_cast<int>(mht.size());
        c.lookahead_width = la_width;
        c.per_load_filter = use_filter;
        c.filter_init = filter_init;
        c.filter_threshold = filter_threshold;
        c.probe_period = probe_period;
        c.probe_phase = initial_probe_phase;
        c.shadow = shadow_fresh ? 2 : static_cast<int>(shadow);
        return c;
    }

    // These sets observe only recoveries and subsequent passes within the ROI.
    void begin_recovery_window() { recovered_pcs.clear(); awaiting_allowed.clear(); }
    uint64_t recovered_count() const { return recovered_pcs.size(); }
    uint64_t later_allowed_count() const { return recovered_pcs.size() - awaiting_allowed.size(); }
    uint64_t retry_phase() const { return probe_phase; }
    uint64_t pending_probes() const {
        return std::count_if(queue.begin(), queue.end(), [](const Prefetch &p) { return p.probe; });
    }
    uint64_t putbacks() const { return stat_put_back; }
    std::map<std::string, uint64_t> cumulative_metrics() const {
        const uint64_t blocked = stat_filtered + stat_probes;
        return {{"bfetch_issued", stat_issued}, {"blocked_candidates", blocked},
                {"retry_opportunities", probe_period ? blocked : 0},
                {"retry_eligible", stat_probes}, {"retry_recent_duplicates", stat_probe_dup_recent},
                {"retry_queue_duplicates", stat_probe_dup_queue}, {"retry_queue_full", stat_probe_queue_full},
                {"retry_queued", stat_probe_queued}, {"retry_expired", stat_probe_expired},
                {"retry_issued", stat_probe_issued}, {"retry_ldst_putbacks", stat_probe_put_back},
                {"retry_useful", stat_probe_useful}, {"retry_unused", stat_probe_unused}};
    }

    void print_stats() const
    {
        const double la = std::max<uint64_t>(stat_lookaheads, 1);
        printf("BFETCH_LOOKAHEAD_PREDICTOR = %s\n", mode == LookaheadPredictor::Oracle ? "oracle" : mode == LookaheadPredictor::Tournament ? "tournament" : "core");
        printf("BFETCH_CONF_THRESHOLD = %.17g\n", conf_threshold);
        printf("BFETCH_MAX_DEPTH = %d\n", depth_limit);
        printf("BFETCH_BRTC_ENTRIES = %zu\n", brtc.size());
        printf("BFETCH_MHT_ENTRIES = %zu\n", mht.size());
        printf("BFETCH_LOOKAHEAD_WIDTH = %d\n", la_width);
        printf("BFETCH_PER_LOAD_FILTER = %d\n", use_filter ? 1 : 0);
        printf("BFETCH_FILTER_INIT = %d\n", filter_init);
        printf("BFETCH_FILTER_THRESHOLD = %d\n", filter_threshold);
        printf("BFETCH_PROBE_PERIOD = %lu\n", probe_period);
        // Printed only when on, so that logs with both off match earlier builds.
        if (registers.bfetch) printf("BFETCH_PROJECTED_REG = 1\n");
        if (registers.rbias) printf("BFETCH_PROJECTED_RBIAS = %d\n", registers.rbias_cleared ? 2 : 1);
        printf("Lookaheads started :%lu\n", stat_lookaheads);
        printf("Branches skipped while engine busy :%lu\n", stat_engine_busy);
        printf("Avg lookahead depth :%.3f\n", stat_depth_sum / la);
        printf("Avg on-path depth :%.3f\n", stat_onpath_depth_sum / la);
        static const char *stop_names[NumStops] = {"max depth", "confidence", "BrTC miss", "no target", "off true path (oracle)"};
        for (int s = 0; s < NumStops; s++) printf("Lookahead stop, %s :%lu\n", stop_names[s], stat_stop[s]);
        printf("Lookahead cond predictions checked :%lu\n", stat_la_cond);
        printf("Lookahead cond predictions correct :%lu\n", stat_la_cond_correct);
        {   // depth buckets 0, 1, 2, 3, 4-7, 8-15, 16-31, 32 and deeper
            static const int lo[] = {0, 1, 2, 3, 4, 8, 16, 32}, hi[] = {0, 1, 2, 3, 7, 15, 31, MAX_DEPTH_LIMIT};
            for (int b = 0; b < 8; b++) {
                uint64_t n = 0, c = 0;
                for (int d = lo[b]; d <= hi[b]; d++) { n += stat_la_cond_d[d]; c += stat_la_correct_d[d]; }
                printf("Lookahead cond at depth %d-%d : %lu checked, %lu correct\n", lo[b], hi[b], n, c);
            }
            if (shadow) {
                printf("Shadow register values : %s\n", shadow_fresh ? "true values along the path" :
                       registers.rbias_cleared ? "unavailable once the path may change them" :
                       registers.rbias ? "projected along the path" : "from the lookahead start");
                for (int b = 0; b < 8; b++) {
                    uint64_t n = 0, c = 0;
                    for (int d = lo[b]; d <= hi[b]; d++) { n += stat_shadow_d[d]; c += stat_shadow_correct_d[d]; }
                    printf("Shadow core predictor at depth %d-%d : %lu checked, %lu correct\n", lo[b], hi[b], n, c);
                }
                if (registers.rbias) {
                    const char *uses[] = {"", ", trusted by RBias"}, *kinds[] = {"computed", "loaded"};
                    for (int use = 0; use < 2; use++)
                        for (int loaded = 0; loaded < 2; loaded++) {
                            const auto &s = stat_projection[use][loaded];
                            printf("Path writes, %s%s : %lu, %lu projected, %lu right\n",
                                   kinds[loaded], uses[use], s.written, s.projected, s.right);
                        }
                }
            }
        }
        printf("Blocks visited on true path :%lu\n", stat_onpath_blocks);
        printf("Blocks visited off true path :%lu\n", stat_offpath_blocks);
        printf("Blocks without trace truth :%lu\n", stat_unknown_blocks);
        printf("MHT misses :%lu\n", stat_mht_miss);
        printf("Register values not yet available :%lu\n", stat_arf_unavailable);
        printf("B-Fetch walk active at measurement end :%d\n", walk.has_value());
        printf("B-Fetch block lookups pending at measurement end :%zu\n", lookups.size());
        printf("B-Fetch candidates pending at measurement end :%zu\n", candidates.size());
        printf("B-Fetch queue occupancy at measurement end :%zu\n", queue.size());
        printf("Retry queue occupancy at measurement end :%zu\n",
               static_cast<size_t>(std::count_if(queue.begin(), queue.end(), [](const Prefetch &p) { return p.probe; })));
        printf("Candidates without trace truth :%lu\n", stat_unknown_candidates);
        printf("Prefetch candidates :%lu\n", stat_candidates);
        printf("Candidates on true path :%lu\n", stat_onpath_candidates);
        printf("Candidates on true path with correct address :%lu\n", stat_onpath_correct);
        printf("Primary candidates on true path whose load executes in that block :%lu\n", stat_onpath_primary);
        printf("  same block as that load's real address :%lu\n", stat_primary_exact);
        printf("  within 4 blocks of it :%lu\n", stat_primary_near);
        printf("Candidates off true path :%lu\n", stat_offpath_candidates);
        printf("Candidates filtered by per-load filter :%lu\n", stat_filtered);
        printf("Candidates let through as filter probes :%lu\n", stat_probes);
        printf("Candidates dropped, recently prefetched :%lu\n", stat_dup_recent);
        printf("Candidates dropped, already queued :%lu\n", stat_dup_queue);
        printf("Candidates dropped, queue full :%lu\n", stat_queue_full);
        printf("Prefetches queued :%lu\n", stat_queued);
        printf("Prefetches issued :%lu\n", stat_issued);
        printf("Prefetches dropped, too old :%lu\n", stat_dropped_old);
        printf("Prefetches delayed by LDST contention :%lu\n", stat_put_back);
        const uint64_t blocked = stat_filtered + stat_probes;
        printf("Retry blocked candidates :%lu\n", blocked);
        printf("Retry opportunities :%lu\n", probe_period ? blocked : 0);
        printf("Retry eligible :%lu\n", stat_probes);
        printf("Retry recent duplicates :%lu\n", stat_probe_dup_recent);
        printf("Retry queue duplicates :%lu\n", stat_probe_dup_queue);
        printf("Retry queue full :%lu\n", stat_probe_queue_full);
        printf("Retry queued :%lu\n", stat_probe_queued);
        printf("Retry issued :%lu\n", stat_probe_issued);
        printf("Retry expired :%lu\n", stat_probe_expired);
        printf("Retry LDST putbacks :%lu\n", stat_probe_put_back);
        printf("Retry useful :%lu\n", stat_probe_useful);
        printf("Retry unused evictions :%lu\n", stat_probe_unused);
        printf("Retry score increases :%lu\n", stat_probe_increased);
        printf("Retry score decreases :%lu\n", stat_probe_decreased);
        printf("Retry blocked to allowed :%lu\n", stat_probe_recovered);
        printf("Retry allowed to blocked :%lu\n", stat_probe_suppressed);
        printf("Retry recovered PCs :%zu\n", recovered_pcs.size());
        printf("Retry recovered PCs later allowed :%zu\n", recovered_pcs.size() - awaiting_allowed.size());
        printf("Tournament cond branches :%lu\n", stat_tournament_cond);
        printf("Tournament cond correct :%lu\n", stat_tournament_correct);
    }

private:
    struct BrTCEntry { bool valid = false; uint64_t key = 0; uint64_t next_pc = 0; bool next_cond = false; bool next_indirect = false; };
    struct RegHistory {
        bool valid = false;
        uint8_t reg = 0;
        uint64_t load_pc = 0;     // first load seen using this register in the block (indexes the filter)
        uint64_t offset = 0;       // address minus register value at the block's leading branch
        uint64_t proj_offset = 0;
        bool has_proj_offset = false;
        uint64_t loop_delta = 0;   // address change between consecutive executions of that load
        uint64_t last_ea = 0;
        uint8_t pos_patt = 0;     // further blocks touched by other loads off this register, +1..+5
        uint8_t neg_patt = 0;     // and -1..-5
    };
    struct MHTEntry { bool valid = false; uint64_t key = 0; std::array<RegHistory, REGS_PER_MHT_ENTRY> regs{}; uint8_t victim = 0; };
    struct RegWrite { uint64_t seq = 0; uint64_t value = 0; uint64_t ready = MAX_CYCLE; };
    struct DecodeSnapshot { std::array<uint64_t, 32> value{}; std::array<bool, 32> valid{}; };

    LookaheadPredictor mode = LookaheadPredictor::Oracle;
    double conf_threshold = 0.75;
    int depth_limit = 32;
    int la_width = 1;
    bool use_filter = true;
    int filter_init = 2;
    int filter_threshold = FILTER_THRESHOLD;
    uint64_t probe_period = 0;
    CoreLookahead *core = nullptr;
    BFetchTrainingPolicy training = BFetchTrainingPolicy::Retirement;
    WalkRegisterInputs registers;

    struct BranchSample {
        uint64_t seq, pc;
        TournamentPredictor::Prediction direction;
        PathConfidence::Observation confidence;
        std::optional<uint64_t> target;
    };
    std::deque<BranchSample> predictions;
    TournamentPredictor tournament;
    PathConfidence confidence;
    uint64_t ghist = 0;
    uint64_t indirect_total = 0, indirect_correct = 0;
    struct Target { uint64_t pc, target; };
    std::array<std::optional<Target>, BTB_ENTRIES> btb{};

    std::vector<BrTCEntry> brtc;
    std::vector<MHTEntry> mht;
    std::array<std::array<uint8_t, FILTER_ENTRIES>, 3> filter;
    uint64_t initial_probe_phase = 0;
    uint64_t probe_phase = 0;   // number of blocked candidates since last eligibility

    std::array<std::optional<RegWrite>, 32> arf{};

    // Commit-order learning state: ARF contents at the decode of every branch still in flight,
    // and those of the branch that leads the block now committing.
    std::deque<DecodeSnapshot> decode_snaps;
    DecodeSnapshot bb_snap;
    uint64_t bb_key_cur = 0, prev_key = 0;
    bool bb_valid = false, have_prev_branch = false;

    using TruthLoads = std::vector<std::pair<uint64_t, uint64_t>>;
    using TruthView = std::shared_ptr<const TruthLoads>;
    struct Walk {
        TraceContext truth;
        uint64_t next_cycle, ghist, pc;
        bool cond, indirect;
        bool on_path = true;
        double confidence = 1.0;
        int depth = 0, onpath_depth = 0;
        std::optional<TournamentPredictor::LocalHistory> local;
        uint64_t id = 0;
        std::array<uint64_t, MAX_DEPTH_LIMIT> keys{};
    };
    struct BlockLookup {
        uint64_t cycle, key;
        int visits;
        TruthView truth;
        bool unknown;
        uint64_t walk_id, block_pc, depth;
    };
    struct Candidate { uint64_t cycle, block, pc; TruthView truth; bool unknown; };
    std::optional<Walk> walk;
    std::deque<BlockLookup> lookups;
    std::deque<Candidate> candidates;
    uint64_t engine_free_cycle = 0;
    std::deque<Prefetch> queue;
    std::array<std::optional<uint64_t>, RECENT_PF_ENTRIES> recent{};
    int recent_next = 0;

    uint64_t stat_lookaheads = 0, stat_engine_busy = 0, stat_depth_sum = 0, stat_onpath_depth_sum = 0;
    std::array<uint64_t, NumStops> stat_stop{};
    uint64_t stat_la_cond = 0, stat_la_cond_correct = 0, stat_onpath_blocks = 0, stat_offpath_blocks = 0;
    // Conditional predictions checked and correct, by how many blocks the lookahead had already
    // visited when it made them (0 is the branch that started the lookahead).
    std::array<uint64_t, MAX_DEPTH_LIMIT + 1> stat_la_cond_d{}, stat_la_correct_d{};
    // Shadow mode: the core predictor's read-only predictions along the oracle's true path.
    bool shadow = false, shadow_fresh = false;
    std::array<uint64_t, MAX_DEPTH_LIMIT + 1> stat_shadow_d{}, stat_shadow_correct_d{};
    // Shadow mode with projected RBias registers: the registers each crossed block wrote, how
    // many had a projected value at the next branch and how many of those were right, for
    // computed and loaded values. The second set counts only the registers that the core
    // predictor trusts, at conditional branches.
    struct ProjectionScore { uint64_t written = 0, projected = 0, right = 0; };
    std::array<std::array<ProjectionScore, 2>, 2> stat_projection{};
    uint64_t stat_unknown_blocks = 0, stat_unknown_candidates = 0;
    uint64_t stat_mht_miss = 0, stat_arf_unavailable = 0, stat_candidates = 0, stat_onpath_candidates = 0;
    uint64_t stat_onpath_correct = 0, stat_offpath_candidates = 0, stat_filtered = 0, stat_probes = 0;
    uint64_t stat_onpath_primary = 0, stat_primary_exact = 0, stat_primary_near = 0;
    uint64_t stat_dup_recent = 0, stat_dup_queue = 0, stat_queue_full = 0, stat_queued = 0, stat_issued = 0;
    uint64_t stat_dropped_old = 0, stat_put_back = 0, stat_tournament_cond = 0, stat_tournament_correct = 0;

    // Measurement only. Neither per-PC set supplies input to the predictor, filter or queue.
    uint64_t stat_probe_dup_recent = 0, stat_probe_dup_queue = 0, stat_probe_queue_full = 0;
    uint64_t stat_probe_queued = 0, stat_probe_issued = 0, stat_probe_expired = 0, stat_probe_put_back = 0;
    uint64_t stat_probe_useful = 0, stat_probe_unused = 0, stat_probe_increased = 0, stat_probe_decreased = 0;
    uint64_t stat_probe_recovered = 0, stat_probe_suppressed = 0;
    std::unordered_set<uint64_t> recovered_pcs, awaiting_allowed;

    // A basic block is named by the branch that leads to it and that branch's outcome,
    // as in the paper's hash of branch PC, direction and target.
    static uint64_t bb_key(uint64_t pc, uint64_t target)
    {
        uint64_t h = pc * 0x9E3779B97F4A7C15ull ^ (target + 0x632BE59BD9B4E019ull) * 0xC2B2AE3D27D4EB4Full;
        return h ^ (h >> 29);
    }

    static size_t filter_index(uint64_t pc, int t)
    {
        static constexpr uint64_t mult[3] = {0x9E3779B97F4A7C15ull, 0xC2B2AE3D27D4EB4Full, 0x165667B19E3779F9ull};
        return ((pc >> 2) * mult[t]) >> (64 - 11);
    }

    bool btb_lookup(uint64_t pc, uint64_t &target) const
    {
        const auto &e = btb[(pc >> 2) % BTB_ENTRIES];
        if (!e || e->pc != pc) return false;
        target = e->target;
        return true;
    }

    void btb_update(uint64_t pc, uint64_t target) { btb[(pc >> 2) % BTB_ENTRIES] = Target{pc, target}; }

    double indirect_probability() const { return (indirect_correct + 1.0) / (indirect_total + 2.0); }

    void brtc_update(uint64_t key, uint64_t next_pc, bool next_cond, bool next_indirect)
    {
        BrTCEntry &e = brtc[key % brtc.size()];
        e.valid = true;
        e.key = key;
        e.next_pc = next_pc;
        e.next_cond = next_cond;
        e.next_indirect = next_indirect;
    }

    const BrTCEntry *brtc_lookup(uint64_t key) const
    {
        const BrTCEntry &e = brtc[key % brtc.size()];
        return (e.valid && e.key == key) ? &e : nullptr;
    }

    // Offset = EA - RegVal (equation 1 of the paper), with RegVal the register's value at the
    // branch that led into the current block.
    void learn_load(uint64_t load_pc, uint64_t reg, uint64_t ea, uint64_t reg_val, std::optional<uint64_t> arch_reg_val = std::nullopt)
    {
        MHTEntry &m = mht[bb_key_cur % mht.size()];
        if (!m.valid || m.key != bb_key_cur) {
            m = MHTEntry{};
            m.valid = true;
            m.key = bb_key_cur;
        }
        const uint64_t offset = ea - reg_val;
        for (auto &r : m.regs) {
            if (!r.valid || r.reg != reg) continue;
            if (r.load_pc == load_pc) {
                r.loop_delta = ea - r.last_ea;
                r.last_ea = ea;
                r.offset = offset;
                r.proj_offset = arch_reg_val ? (ea - *arch_reg_val) : offset;
                r.has_proj_offset = true;
            } else {
                const int64_t d = static_cast<int64_t>(ea >> 6) - static_cast<int64_t>((reg_val + r.offset) >> 6);
                if (d >= 1 && d <= 5) r.pos_patt |= 1 << (d - 1);
                else if (d <= -1 && d >= -5) r.neg_patt |= 1 << (-d - 1);
            }
            return;
        }
        RegHistory *slot = nullptr;
        for (auto &r : m.regs)
            if (!r.valid) { slot = &r; break; }
        if (!slot) {
            slot = &m.regs[m.victim];
            m.victim = (m.victim + 1) % REGS_PER_MHT_ENTRY;
        }
        *slot = RegHistory{};
        slot->valid = true;
        slot->reg = static_cast<uint8_t>(reg);
        slot->load_pc = load_pc;
        slot->offset = offset;
        slot->proj_offset = arch_reg_val ? (ea - *arch_reg_val) : offset;
        slot->has_proj_offset = true;
        slot->last_ea = ea;
    }

    // The ARF value of `reg` at `cycle`: the youngest write that has executed by then, which is
    // the paper's rule of only accepting updates from younger instructions.
    bool read_arf(uint64_t reg, uint64_t cycle, uint64_t &value) const
    {
        if (reg == ZERO_REG) { value = 0; return true; }
        if (reg >= arf.size() || !arf[reg] || arf[reg]->ready > cycle) return false;
        value = arf[reg]->value;
        return true;
    }

    bool filter_allows(uint64_t load_pc) const
    {
        int sum = 0;
        for (int t = 0; t < 3; t++) sum += filter[t][filter_index(load_pc, t)];
        return sum >= filter_threshold;
    }

    void candidate(uint64_t block, uint64_t load_pc, uint64_t cycle, const TruthLoads *truth, bool unknown = false)
    {
        ++stat_candidates;
        if (truth) {   // does any load of that block instance touch this 64B block?
            ++stat_onpath_candidates;
            stat_onpath_correct += std::any_of(truth->begin(), truth->end(), [block](const auto &l) { return (l.second & ~63ull) == block; });
        } else if (unknown) {
            ++stat_unknown_candidates;
        } else {
            ++stat_offpath_candidates;
        }
        bool probe = false;
        if (use_filter && !filter_allows(load_pc)) {
            // The Nth blocked candidate consumes its turn even if a later queue or resource check fails.
            if (probe_period == 0 || ++probe_phase != probe_period) { ++stat_filtered; return; }
            probe_phase = 0;
            probe = true;
            ++stat_probes;
        } else if (!awaiting_allowed.empty()) {
            awaiting_allowed.erase(load_pc);
        }
        if (std::find(recent.begin(), recent.end(), block) != recent.end()) {
            ++stat_dup_recent;
            stat_probe_dup_recent += probe;
            return;
        }
        if (std::any_of(queue.begin(), queue.end(), [block](const Prefetch &q) { return q.address == block; })) {
            ++stat_dup_queue;
            stat_probe_dup_queue += probe;
            return;
        }
        if (queue.size() >= PF_QUEUE_ENTRIES) {
            ++stat_queue_full;
            stat_probe_queue_full += probe;
            return;
        }
        Prefetch p{block, cycle};
        p.pc = load_pc;
        p.probe = probe;
        stat_probe_queued += probe;
        queue.push_back(p);   // chronological stage dispatch, stable within the group
        recent[recent_next] = block;
        recent_next = (recent_next + 1) % RECENT_PF_ENTRIES;
        ++stat_queued;
    }

    // Register Lookup and Prefetch Calculate stages for one predicted block (equation 3).
    void lookup(const BlockLookup &request)
    {
        const auto &[lookup_cycle, key, loop_cnt, truth, unknown, walk_id, block_pc, depth] = request;
        auto latch = [&](uint64_t block, uint64_t pc) {
            candidates.push_back({lookup_cycle + 1, block, pc, truth, unknown});
        };
        const MHTEntry &m = mht[key % mht.size()];
        if (!m.valid || m.key != key) { ++stat_mht_miss; return; }
        for (const auto &r : m.regs) {
            if (!r.valid) continue;
            uint64_t base;
            const auto projection = registers.bfetch && r.reg != ZERO_REG
                ? registers.bfetch->lookup({walk_id, block_pc, depth, lookup_cycle, r.reg}) : std::nullopt;
            const bool is_projected = projection && projection->origin == ProjectedRegisterOrigin::projection;
            if (projection) base = projection->value;
            else if (!read_arf(r.reg, lookup_cycle, base)) { ++stat_arf_unavailable; continue; }
            const uint64_t off = projection ? (r.has_proj_offset ? r.proj_offset : r.offset) : r.offset;
            const uint64_t addr = base + off + (is_projected ? 0 : static_cast<uint64_t>(loop_cnt) * r.loop_delta);
            const uint64_t block = addr & ~63ull;
            if (truth) {   // compare with the real address of the same load in that block instance
                const auto it = std::find_if(truth->begin(), truth->end(), [&r](const auto &l) { return l.first == r.load_pc; });
                if (it != truth->end()) {
                    ++stat_onpath_primary;
                    const int64_t dist = static_cast<int64_t>(block >> 6) - static_cast<int64_t>(it->second >> 6);
                    stat_primary_exact += dist == 0;
                    stat_primary_near += dist >= -4 && dist <= 4;
                }
            }
            latch(block, r.load_pc);
            for (int d = 1; d <= 5; d++) {
                if ((r.pos_patt >> (d - 1)) & 1) latch(block + 64 * d, r.load_pc);
                if ((r.neg_patt >> (d - 1)) & 1) latch(block - 64 * d, r.load_pc);
            }
        }
    }

    void start_walk(TraceContext truth, uint64_t cycle)
    {
        ++stat_lookaheads;
        if (mode == LookaheadPredictor::Core || shadow) core->begin();
        const auto &first = truth->front();
        walk.emplace(Walk{std::move(truth), cycle, ghist, first.pc, first.cond, first.indirect});
        walk->id = stat_lookaheads;
        if (mode == LookaheadPredictor::Tournament) walk->local = tournament.local_histories();
        advance_walk(cycle);
    }

    void finish_walk(Stop reason, uint64_t cycle)
    {
        ++stat_stop[reason];
        stat_depth_sum += walk->depth;
        stat_onpath_depth_sum += walk->onpath_depth;
        if (mode == LookaheadPredictor::Core || shadow) core->end();
        walk.reset();
        engine_free_cycle = cycle + 1;
    }

    // Compares the last value the crossed block wrote to each register with the value projected
    // for the branch after it. Only counts, so nothing the engine does depends on it.
    void score_projections(const Walk &w, const std::vector<RegisterWrite> &writes, uint64_t cycle)
    {
        RegisterSet seen;
        for (auto write = writes.rbegin(); write != writes.rend(); ++write) {
            const uint64_t reg = write->reg;
            if (reg > 64 || seen[reg]) continue;   // the flags are register 64
            seen.set(reg);
            const auto value = registers.rbias->lookup({w.id, w.pc, static_cast<uint64_t>(w.depth), cycle, reg});
            for (int use = 0; use < (w.cond && core->trusts_register(w.pc, reg) ? 2 : 1); use++) {
                auto &s = stat_projection[use][write->loaded];
                ++s.written;
                s.projected += value.has_value();
                s.right += value && value->value == write->value;
            }
        }
    }

    void advance_walk(uint64_t cycle)
    {
        auto &w = *walk;
        const auto &recs = *w.truth;
        for (int lane = 0; lane < la_width && w.depth < depth_limit; lane++) {
            const BranchRecord *truth = (w.on_path && static_cast<size_t>(w.depth) < recs.size()) ? &recs[w.depth] : nullptr;
            if (truth && truth->pc != w.pc) { w.on_path = false; truth = nullptr; }   // the BrTC led off the true path
            if (mode == LookaheadPredictor::Oracle && !truth) { finish_walk(StopOffPath, cycle); return; }
            if (shadow_fresh && w.depth > 0)   // writes of the block the lookahead just crossed
                for (const auto &write : recs[w.depth - 1].writes) core->set_observer_reg(write.reg, write.value);

            if (mode == LookaheadPredictor::Core || shadow)
                core->register_inputs(registers.rbias, w.id, w.pc, w.depth, cycle);
            if (shadow && registers.rbias && w.depth > 0) score_projections(w, recs[w.depth - 1].writes, cycle);
            bool dir = true;
            double p = 1.0;
            if (w.cond) {
                if (mode == LookaheadPredictor::Oracle) {
                    dir = truth->taken;
                    if (shadow) {
                        ++stat_shadow_d[w.depth];
                        stat_shadow_correct_d[w.depth] += (core->predict(w.pc) == truth->taken);
                    }
                } else if (mode == LookaheadPredictor::Tournament) {
                    auto &lh = w.local.value()[TournamentPredictor::lht_index(w.pc)];
                    dir = tournament.predict(w.ghist, lh);
                    lh = TournamentPredictor::next_local(lh, dir);
                } else {
                    dir = core->predict(w.pc);
                }
                if (mode != LookaheadPredictor::Oracle) p = confidence.probability(w.pc, w.ghist);
                if (truth) {
                    ++stat_la_cond;
                    stat_la_cond_correct += (dir == truth->taken);
                    ++stat_la_cond_d[w.depth];
                    stat_la_correct_d[w.depth] += (dir == truth->taken);
                }
            }
            uint64_t target = w.pc + 4;
            if (dir) {
                if (mode == LookaheadPredictor::Oracle) target = truth->next_pc;   // the oracle knows indirect targets too
                else if (!btb_lookup(w.pc, target)) { finish_walk(StopNoTarget, cycle); return; }
            }
            if (w.indirect && mode != LookaheadPredictor::Oracle) p *= indirect_probability();
            w.confidence *= p;
            if (w.confidence < conf_threshold) { finish_walk(StopConfidence, cycle); return; }

            const bool unknown = w.on_path && !truth;
            ++w.depth;
            if (truth && truth->next_pc != target) { w.on_path = false; truth = nullptr; }
            if (truth) { ++w.onpath_depth; ++stat_onpath_blocks; } else if (unknown) ++stat_unknown_blocks;
            else ++stat_offpath_blocks;

            const uint64_t key = bb_key(w.pc, target);
            int loop_cnt = 0;
            for (int i = 0; i < w.depth - 1; i++) loop_cnt += w.keys[i] == key;
            w.keys[w.depth - 1] = key;
            TruthView loads;
            if (truth) loads = TruthView(w.truth, &truth->loads);
            if (registers.bfetch)
                registers.bfetch->notify_walk_block(w.id, static_cast<uint64_t>(w.depth - 1), key);
            if (registers.rbias && registers.rbias != registers.bfetch)
                registers.rbias->notify_walk_block(w.id, static_cast<uint64_t>(w.depth - 1), key);
            lookups.push_back({cycle + 1, key, loop_cnt, std::move(loads), unknown,
                               w.id, w.pc, static_cast<uint64_t>(w.depth - 1)});

            const BrTCEntry *e = brtc_lookup(key);
            if (!e) { finish_walk(StopBrTCMiss, cycle); return; }
            if (w.cond) w.ghist = (w.ghist << 1) | dir;
            if (mode == LookaheadPredictor::Core || shadow) core->push(w.pc, w.cond, w.indirect, dir, target);
            w.pc = e->next_pc;
            w.cond = e->next_cond;
            w.indirect = e->next_indirect;
        }
        if (w.depth == depth_limit) finish_walk(StopMaxDepth, cycle);
        else w.next_cycle = cycle + 1;
    }
};
