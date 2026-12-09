// White-box access (-fno-access-control) only for installing exact pre-states
// and reading canonical field values. Walks and retirement use the production hooks.
#include <cassert>
#include <iostream>
#include <string>
#include "spdlog/spdlog.h"
#include "spdlog/fmt/ostr.h"
#include "resource_schedule.h"
#include "stride_prefetcher.h"
#include "bfetch.h"

#ifdef NDEBUG
#error "Assertions must be enabled"
#endif

namespace {
constexpr uint64_t A = 0x400, B = A + 4096, TA = 0x700, TB = 0x1700;

bool lookup(const BFetch &bf, uint64_t pc, uint64_t &target) {
#ifdef ORIGINAL
    return bf.btb_lookup(pc, target);
#else
    auto hit = bf.btb_lookup(pc);
    if (hit) target = *hit;
    return hit.has_value();
#endif
}

// Fixed-size, little-endian FNV-1a encoding of logical fields (no object bytes).
uint64_t digest(const BFetch &bf) {
    uint64_t h = 14695981039346656037ull;
    auto add = [&](uint64_t value) {
        for (int i = 0; i < 8; ++i) {
            h ^= value & 255;
            h *= 1099511628211ull;
            value >>= 8;
        }
    };
    for (auto v : bf.tournament.lht) add(v);
    for (auto v : bf.tournament.local_pht) add(v);
    for (auto v : bf.tournament.global_pht) add(v);
    for (auto v : bf.tournament.choice) add(v);
    for (auto v : bf.confidence.jrs) add(v);
    for (auto v : bf.confidence.correct) add(v);
    for (auto v : bf.confidence.total) add(v);
    add(bf.ghist);
    add(bf.indirect_total);
    add(bf.indirect_correct);
    for (const auto &e : bf.btb) {
#ifdef ORIGINAL
        add(e.first); add(e.second);
#else
        add(e.valid); add(e.pc); add(e.target);
#endif
    }
    return h;
}

struct Recorder : CoreLookahead {
    std::vector<std::string> events;
    void begin() override { events.emplace_back("begin"); }
    bool predict(uint64_t pc) override {
        events.emplace_back("predict " + std::to_string(pc));
        return false;  // Deliberately wrong on the first oracle edge.
    }
    void push(uint64_t pc, bool cond, bool indirect, bool taken, uint64_t target) override {
        events.emplace_back("push " + std::to_string(pc) + " " + std::to_string(cond) +
            " " + std::to_string(indirect) + " " + std::to_string(taken) + " " + std::to_string(target));
    }
    void set_reg(uint64_t reg, uint64_t value) override {
        events.emplace_back("reg " + std::to_string(reg) + " " + std::to_string(value));
    }
};

BranchRecord branch(uint64_t pc, bool taken, uint64_t target) {
    BranchRecord b;
    b.pc = pc;
    b.cond = true;
    b.taken = taken;
    b.next_pc = target;
    return b;
}

BFetch make_engine(LookaheadPredictor mode, int depth, int shadow = 0, Recorder *rec = nullptr) {
    BFetch::Config config;
    config.predictor = mode;
    config.max_depth = depth;
    config.brtc_entries = 4096;
    config.mht_entries = 2048;
    config.lookahead_width = 1;
    config.conf_threshold = 0.0;
    config.shadow = shadow;
    BFetch bf;
    bf.configure(config, rec);
    return bf;
}

void install_loop(BFetch &bf) {
    // Component pre-state with a local predictor that votes T at LHR 0 and N at 1.
    bf.tournament.local_pht[0] = 4;
    bf.tournament.choice.fill(0);
    bf.btb_update(A, TA);
    bf.btb_update(B, TB);
    for (auto edge : {std::make_pair(A, TA), std::make_pair(B, B + 4), std::make_pair(B, TB)}) {
        const auto key = bf.bb_key(edge.first, edge.second);
        const uint64_t next = edge.first == A ? B : A;
        bf.brtc_update(key, next, true, false);
        bf.bb_key_cur = key;
        bf.learn_load(edge.first + 16, bf.ZERO_REG, edge.second * 64, 0);
    }
}

std::vector<uint64_t> issues(BFetch &bf) {
    std::vector<uint64_t> out;
    Prefetch p;
    while (bf.issue(p, 200)) {
        out.push_back(p.pc);
        out.push_back(p.address);
        out.push_back(p.cycle_generated);
    }
    return out;
}

std::vector<uint64_t> walk(int depth, bool corrupt_truth) {
    auto bf = make_engine(LookaheadPredictor::Tournament, depth);
    install_loop(bf);
    auto r0 = branch(A, true, TA);
    r0.loads.emplace_back(A + 16, TA * 64);
    auto r1 = branch(B, false, B + 4);
    r1.loads.emplace_back(B + 16, (B + 4) * 64);
    if (corrupt_truth) {
        r0.taken = false;
        r0.next_pc = A + 4;
        r0.loads.clear();
        r1 = branch(B + 8, true, 0xbad);
        r0.writes.emplace_back(1, 0xbad);
    }
    const auto before = digest(bf);
    bf.on_branch_decode({r0, r1}, 100);
    assert(before == digest(bf));
    auto actual = issues(bf);
    std::cout << "depth=" << depth << " truth_perturbed=" << corrupt_truth
              << " visited=" << bf.stat_depth_sum << " onpath=" << bf.stat_onpath_blocks
              << " exact=" << bf.stat_primary_exact << " digest=" << before << " queue";
    for (auto i : actual) std::cout << ' ' << i;
    std::cout << '\n';
    assert(actual.size() >= 3 && actual[0] == A + 16 && actual[1] == TA * 64 && actual[2] == 102);
    if (depth >= 2) {
        assert(actual.size() >= 6 && actual[3] == B + 16 && actual[5] == 103);
#ifdef ORIGINAL
        assert(actual[4] == TB * 64);
#else
        assert(actual[4] == (B + 4) * 64);
        assert(bf.stat_primary_exact == (corrupt_truth ? 0u : 2u));
#endif
    }
    return actual;
}

void repeated_loop() {
    auto bf = make_engine(LookaheadPredictor::Tournament, BFetch::MAX_DEPTH_LIMIT);
    bf.tournament.global_pht.fill(3);
    bf.btb_update(A, TA);
    bf.brtc_update(bf.bb_key(A, TA), A, true, false);
    const auto before = digest(bf);
    for (int i = 0; i < 20; ++i)
        bf.on_branch_decode({branch(A, true, TA)}, 100 + 100 * i);
    assert(bf.stat_depth_sum == 20 * BFetch::MAX_DEPTH_LIMIT);
    assert(bf.stat_stop[BFetch::StopMaxDepth] == 20 && digest(bf) == before);
    std::cout << "20 full 64-branch walks isolated: visits=" << bf.stat_depth_sum << '\n';
}

void oracle() {
    std::vector<uint64_t> ordinary;
    for (int shadow : {0, 1, 2}) {
        Recorder rec;
        auto bf = make_engine(LookaheadPredictor::Oracle, 3, shadow, &rec);
        install_loop(bf);
        auto a = branch(A, true, TA);
        a.writes.emplace_back(7, 42);
        auto b = branch(B, false, B + 4);
        const auto before = digest(bf);
        bf.on_branch_decode({a,b}, 100);
        assert(before == digest(bf));
        auto out = issues(bf);
        if (shadow == 0) ordinary = out;
        assert(out == ordinary && out.size() == 6 && out[1] == TA * 64 && out[4] == (B + 4) * 64);
        assert(bf.stat_stop[BFetch::StopOffPath] == 1 && bf.stat_depth_sum == 2);
        std::vector<std::string> expected;
        if (shadow) {
            expected = {"begin", "predict 1024", "push 1024 1 0 1 1792", "predict 5120", "push 5120 1 0 0 5124"};
            if (shadow == 2) expected.insert(expected.begin() + 3, "reg 7 42");
            assert(bf.stat_shadow_correct_d[0] == 0 && bf.stat_shadow_correct_d[1] == 1);
        }
        assert(rec.events == expected);
        std::cout << "oracle shadow=" << shadow << " queue_equal=1 eof_stop=1";
        for (const auto &e : rec.events) std::cout << " [" << e << "]";
        std::cout << '\n';
    }
}

void commits() {
    auto bf = make_engine(LookaheadPredictor::Tournament, 1);
    auto a = branch(A, true, TA);
    auto b = branch(B, true, TB);
    bf.tournament.local_pht[0] = 4;
    auto before = digest(bf);
    uint64_t t = 0;
    std::cout << "cold_pc_zero_hit=" << lookup(bf, 0, t) << '\n';
#ifdef ORIGINAL
    assert(lookup(bf, 0, t));
#else
    assert(!lookup(bf, 0, t));
    bf.btb_update(0, 0);
    assert(lookup(bf, 0, t) && t == 0);
    before = digest(bf);
#endif
    bf.on_branch_decode({a}, 100);
#ifdef ORIGINAL
    bf.on_branch_fetch(a, true);
    assert(before != digest(bf) && bf.ghist == 1 && lookup(bf, A, t));
    std::cout << "original fetched unresolved A trained digest=" << digest(bf) << " ghist=" << bf.ghist << '\n';
#else
    // Two aliased LHT entries. Both observe (global N, local T, winner N) and
    // the same old JRS level. No training occurs between the two lookups.
    bf.on_branch_decode({b}, 101);
    assert(before == digest(bf) && !lookup(bf, A, t));
    const auto &s0 = bf.decode_snaps.front(), &s1 = bf.decode_snaps.back();
    assert(s0.ghist == 0 && s1.ghist == 0 && s0.prediction.local && !s1.prediction.global);
    std::cout << "two outstanding digest=" << before << " ghist=0 BTB_miss=1\n";
    ExecuteInfo ei;
    ei.dec_info.insn_class = InstClass::condBranchInstClass;
    ei.taken = true;
    ei.next_pc = TA;
    bf.on_commit(A, ei, false);
    assert(bf.ghist == 1 && bf.tournament.local_history(B) == 1 && lookup(bf, A, t) && t == TA);
    ei.next_pc = TB;
    bf.on_commit(B, ei, false);
    assert(bf.ghist == 3 && bf.tournament.local_history(A) == 3 && bf.decode_snaps.empty());
    assert(bf.tournament.global_pht[0] == 3 && bf.tournament.local_pht[0] == 6);
    assert(bf.tournament.local_pht[1] == 3 && bf.tournament.choice[0] == 0);
    assert(bf.stat_tournament_cond == 2 && bf.stat_tournament_correct == 0);
    assert(bf.confidence.total[0] == 2 && bf.confidence.correct[0] == 0);
    std::cout << "retired digest=" << digest(bf) << " ghist=3 LHR=3 global[0]=3 local[0]=6 choice[0]=0\n";

    // Two correct predictions at the same PC and JRS level. The second must
    // credit its saved calibration bucket and advance the *live* resetting counter.
    auto core = make_engine(LookaheadPredictor::Core, 0);
    Recorder rec;
    core.core = &rec;
    core.on_branch_decode({a}, 200);
    core.on_branch_decode({a}, 201);
    core.on_commit(A, ei, true);
    core.on_commit(A, ei, true);
    const auto ix = core.confidence.index(A, 0);
    assert(core.confidence.correct[0] == 2 && core.confidence.total[0] == 2 &&
           core.confidence.total[1] == 0 && core.confidence.jrs[ix] == 2);

    // Both indirects missed before either retired, including the first PC 0.
    auto ind = branch(0, true, 0);
    ind.cond = false;
    ind.indirect = true;
    core.on_branch_decode({ind}, 300);
    core.on_branch_decode({ind}, 301);
    ei.dec_info.insn_class = InstClass::uncondIndirectBranchInstClass;
    ei.next_pc = 0;
    core.on_commit(0, ei);
    core.on_commit(0, ei);
    assert(core.indirect_total == 2 && core.indirect_correct == 0);
    core.on_branch_decode({ind}, 302);
    core.on_commit(0, ei);
    assert(core.indirect_total == 3 && core.indirect_correct == 1);
    std::cout << "JRS=2 calibration[0]=2/2 indirect_correct=1/3\n";
#endif
    bf.configure(BFetch::Config{}, nullptr);
    BFetch fresh;
    std::cout << "reconfigure_fresh=" << (digest(bf) == digest(fresh) && bf.decode_snaps.empty()) << '\n';
#ifndef ORIGINAL
    assert(digest(bf) == digest(fresh) && bf.decode_snaps.empty() && bf.stat_lookaheads == 0);
#endif
}
} // namespace

int main() {
    commits();
    for (int depth : {1, 2, 8, 64}) {
        const auto original_truth = walk(depth, false);
        assert(original_truth == walk(depth, true));
    }
    repeated_loop();
    oracle();
}
