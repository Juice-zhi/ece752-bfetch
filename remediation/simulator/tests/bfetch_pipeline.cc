// Deterministic production component check. Private access is enabled only in
// this test build to seed history directly and inspect latches at the boundary.
#include <array>
#include <cstdlib>
#include <deque>
#include <iostream>
#include <map>
#include <optional>
#include <random>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>

#include "spdlog/spdlog.h"
#include "spdlog/fmt/ostr.h"
#include "resource_schedule.h"
#include "stride_prefetcher.h"
#include "bfetch.h"

#define CHECK(condition) do { if (!(condition)) throw std::runtime_error( \
    std::string("line ") + std::to_string(__LINE__) + " " #condition); } while (false)

using u64 = uint64_t;

static BranchRecord branch(u64 pc) {
    BranchRecord b;
    b.pc = pc;
    b.next_pc = pc + 8;
    b.taken = true;
    return b;
}

static BFetch engine(u64 period, int depth = 1, int width = 1, bool oracle = true) {
    BFetch b;
    BFetch::Config c;
    c.filter_init = 0;
    c.max_depth = depth;
    c.lookahead_width = width;
    c.probe_period = period;
    c.mht_entries = 1;
    c.conf_threshold = 0;
    c.predictor = oracle ? LookaheadPredictor::Oracle : LookaheadPredictor::Tournament;
    b.configure(c, nullptr);
    return b;
}

static void train(BFetch &b, const BranchRecord &br, u64 owner, u64 addr) {
    b.bb_key_cur = b.bb_key(br.pc, br.next_pc);
    b.learn_load(owner, BFetch::ZERO_REG, addr, 0);
}

static void prediction_context() {
    auto bf = engine(0, 1, 1, false);
    BranchRecord b = branch(0x40);
    b.cond = true;
    bf.tournament.global_pht[1] = 3;   // a lookup using newer history would say taken
    bf.confidence.jrs[bf.confidence.index(b.pc, 0)] = 5;
    bf.on_branch_prediction(1, b.pc, true, false);
    bf.on_branch_prediction(2, b.pc, true, false);
    bf.on_branch_resolve(1, b, true);
    bf.on_branch_resolve(2, b, true);
    CHECK(bf.stat_tournament_cond == 2 && bf.stat_tournament_correct == 0);
    CHECK(bf.tournament.global_pht[0] == 3 && bf.confidence.total[5] == 2);
    CHECK(bf.confidence.correct[5] == 0 && bf.predictions.empty());

    b = branch(0);
    b.indirect = true;
    b.next_pc = 0;
    bf.on_branch_prediction(3, 0, false, true);
    bf.on_branch_prediction(4, 0, false, true);
    bf.on_branch_resolve(3, b, true);
    bf.on_branch_resolve(4, b, true);
    CHECK(bf.indirect_total == 2 && bf.indirect_correct == 0);
    bf.on_branch_prediction(5, 0, false, true);
    bf.on_branch_resolve(5, b, true);
    CHECK(bf.indirect_total == 3 && bf.indirect_correct == 1);
    std::cout << "two in-flight dynamic instances score fetch-time tournament, PaCo and indirect target samples\n";
}

static void staged() {
    const BranchRecord a = branch(0x20), b = branch(0x40);
    auto bf = engine(0);
    train(bf, b, 40, 0x2000);
    bf.tick(10);
    bf.on_branch_decode({a}, 10);
    CHECK(bf.next_event_cycle() == 11 && bf.stat_candidates == 0);
    train(bf, a, 0, 0);   // between discovery and lookup: newly visible
    bf.tick(11);
    CHECK(bf.next_event_cycle() == 12 && bf.stat_candidates == 0 && bf.candidates.size() == 1);
    train(bf, b, 40, 0x2000); // replacement after the latch: owner still A
    bf.filter_feedback(0, true, true, 12);
    bf.tick(12);
    Prefetch p;
    CHECK(bf.issue(p, 12) && p.address == 0 && p.pc == 0 && !p.probe);
    CHECK(bf.recovered_pcs.count(0) == 1 && bf.awaiting_allowed.empty());

    // Same request, with the positive one cycle later. It cannot open the gate.
    auto late = engine(0);
    train(late, a, 0, 0);
    late.on_branch_decode({a}, 10);
    late.tick(11);
    late.tick(12);
    late.filter_feedback(0, true, true, 13);
    CHECK(!late.issue(p, 13) && late.stat_filtered == 1);
    CHECK(late.recovered_pcs.count(0) == 1 && late.awaiting_allowed.count(0) == 1);

    auto skipped = engine(0);
    skipped.on_branch_decode({a}, 20);
    bool rejected = false;
    try { skipped.tick(22); } catch (const std::logic_error &) { rejected = true; }
    CHECK(rejected);
    std::cout << "staged lookup on cycle 11, owner=0 and block=0 retained through MHT replacement;"
              << " positive@12 opens gate@12, positive@13 leaves earlier query blocked\n";
}

static std::vector<u64> walk(bool truncated, bool mismatch, int width) {
    auto bf = engine(1, 2, width, false);
    auto a = branch(0x20), b = branch(0x40);
    // With the second target missing at start, only a real second-stage read can find it later.
    bf.btb_update(a.pc, a.next_pc);
    bf.brtc_update(bf.bb_key(a.pc, a.next_pc), b.pc, false, false);
    if (width == 2) bf.btb_update(b.pc, b.next_pc);
    std::deque<BranchRecord> truth{a};
    if (!truncated) {
        truth.push_back(b);
        if (mismatch) truth.back().pc += 4;
    }
    train(bf, a, 17, 0x1000);
    bf.on_branch_decode(truth, 100);
    CHECK(bf.lookups.size() == static_cast<size_t>(width));
    if (width == 1) bf.btb_update(b.pc, b.next_pc);
    bf.tick(101);
    train(bf, b, 18, 0x2000);
    bf.tick(102);
    if (width == 1) bf.tick(103);
    std::vector<u64> values;
    Prefetch p;
    while (bf.issue(p, 103)) {
        values.push_back(p.pc);
        values.push_back(p.cycle_generated);
    }
    CHECK(bf.stat_offpath_blocks == static_cast<u64>(mismatch));
    CHECK(bf.stat_unknown_blocks == static_cast<u64>(truncated));
    return values;
}

static void width_truth() {
    const std::vector<u64> expected{17, 102, 18, 103};
    CHECK(walk(false, false, 1) == expected);
    CHECK(walk(true, false, 1) == expected);
    CHECK(walk(false, true, 1) == expected);
    // Two same-cycle lookups compete for one MHT index. B is still absent.
    CHECK(walk(false, false, 2) == std::vector<u64>({17, 102}));
    // Serial lane forwarding in one cohort: phase grant survives older-lane dedup
    // and the ordinary preexisting fill does not consume a blocked opportunity.
    auto bf = engine(2, 1);
    auto a = branch(0x20);
    train(bf, a, 17, 0x8000);
    bf.learn_load(18, BFetch::ZERO_REG, 0x8040, 0);
    bf.on_branch_decode({a}, 200);
    bf.tick(201);
    bf.tick(202);
    Prefetch p;
    CHECK(bf.issue(p, 202) && p.pc == 17 && p.address == 0x8040 && p.probe);
    CHECK(!bf.issue(p, 202) && bf.stat_probes == 1);
    std::cout << "walk target learned between groups; width=1/2, full/altered/truncated trace annotations pass\n";
}

static void expiry() {
    auto bf = engine(1);
    auto a = branch(0x20);
    train(bf, a, 1, 0x1000);
    bf.on_branch_decode({a}, 10);
    bf.tick(11);
    bf.tick(12);
    Prefetch p;
    CHECK(bf.issue(p, 44) && bf.last_issue_cycle(p) == 44);
    bf.put_back(p);
    CHECK(bf.stat_probe_issued == 0 && bf.queue.size() == 1);
    CHECK(bf.issue(p, 45));
    bf.drop(p);
    bf.on_branch_decode({a}, 45);
    bf.tick(46);
    bf.tick(47);
    CHECK(bf.issue(p, 47) && p.probe && p.address == 0x1000);
    CHECK(bf.stat_probe_expired == 1 && bf.stat_probe_put_back == 1 && bf.stat_probe_issued == 1);
    std::cout << "grant@12 deadline=44 putback@44 expire@45 identical address reissues@47\n";
}

static void alias_and_crossing() {
    const u64 owner = 0x23094636aec, alias = 0x1c3f8715c4c;
    auto bf = engine(1);
    for (int repeat = 0; repeat < 3; ++repeat) {
        CHECK(!bf.filter_allows(owner) && !bf.filter_allows(alias));
        bf.filter_feedback(owner, true, true);
        CHECK(bf.filter_allows(owner) && bf.filter_allows(alias));
        bf.filter_feedback(alias, false, true);
    }
    CHECK(bf.stat_probe_suppressed == 3 && bf.stat_probe_recovered == 3);
    CHECK(bf.recovered_pcs.count(owner) == 1 && bf.recovered_pcs.count(alias) == 0);
    std::cout << "audit triple-alias PCs: three alternating crossings each way, one distinct direct recovery\n";
}

struct Request { u64 block, owner, generated; bool probe; };
using Entry = std::pair<int, Request>;  // block id, captured inputs
static void comparison(u64 seed, u64 period) {
    constexpr u64 cycles = 29924; // cut inside a no-service burst to expose EOF residue
    std::mt19937_64 rng(seed);
    std::array<BranchRecord, 2> br{branch(0x20), branch(0x40)};
    // Non-aliasing owner PCs, so three equally initialized banks and unit feedback
    // reduce to a single independently saturated score per owner.
    constexpr std::array<u64, 2> owners{0x1000, 0x2000};
    auto bf = engine(period);
    for (int t = 0; t < 3; ++t) CHECK(bf.filter_index(owners[0], t) != bf.filter_index(owners[1], t));
    std::array<int,2> score{};
    int history_id = -1;
    u64 history_block = 0, blocked = 0, queued = 0, issued = 0, expired = 0;
    u64 choices = 0, passed = 0, downward = 0, upward = 0;
    // Independent calendar: each decode schedules a future lookup by date. Each
    // lookup snapshots the sole trained history into a different date's admission.
    std::map<u64, int> lookup_at;
    std::map<u64, Entry> admit_at;
    std::deque<Request> fifo;
    // An address is recent until 64 newer enqueues or cancellation. The serial
    // timestamp representation has no shared implementation with the production ring.
    std::map<u64, u64> last_enqueue;
    for (u64 t = 1; t <= cycles; ++t) {
        if (rng() % 4 == 0) {
            unsigned id = rng() % 2;
            bool positive = (rng() & 3) == 0;
            const int old = score[id];
            score[id] = std::clamp(old + (positive ? 1 : -1), 0, 7);
            upward += old == 0 && score[id] == 1;
            downward += old == 1 && score[id] == 0;
            bf.filter_feedback(owners[id], positive, true, t);
        }
        if (rng() % 3 == 0) {
            history_id = rng() % 2;
            history_block = (rng() % 192) * 64;
            train(bf, br[history_id], owners[history_id], history_block);
        }
        bf.tick(t);
        if (admit_at.count(t)) {
            auto [id, req] = admit_at.at(t);
            ++choices;
            if (score[id] == 0) {
                ++blocked;
                req.probe = period != 0 && blocked % period == 0;
            }
            if (score[id] != 0 || req.probe) {
                ++passed;
                bool recent = last_enqueue.count(req.block) &&
                              queued - last_enqueue.at(req.block) < BFetch::RECENT_PF_ENTRIES;
                bool waiting = std::any_of(fifo.begin(), fifo.end(),
                                           [&](const Request &other) { return other.block == req.block; });
                if (!recent && !waiting && fifo.size() < BFetch::PF_QUEUE_ENTRIES) {
                    fifo.push_back(req);
                    ++queued;
                    last_enqueue[req.block] = queued;
                }
            }
        }
        if (lookup_at.count(t) && lookup_at.at(t) == history_id) {
            admit_at[t+1] = {history_id, {history_block, owners[history_id], t+1, false}};
        }
        if (rng() % 4 != 0) {
            int id = rng() % 2;
            bf.on_branch_decode({br[id]}, t);
            lookup_at[t+1] = id;
            // Stand-in for retirement, to keep the snapshot FIFO bounded.
            ExecuteInfo ei;
            ei.dec_info.insn_class = InstClass::uncondDirectBranchInstClass;
            ei.next_pc = br[id].next_pc;
            bf.on_commit(br[id].pc, ei);
        }
        // Bursts of zero service exercise expiration and cancellation. Age 32
        // remains issuable. A failed attempt preserves the FIFO's front identity.
        unsigned slots = t % 151 >= 70 ? rng() % 3 : 0;
        Prefetch p;
        while (bf.issue(p,t)) {
            CHECK(!fifo.empty());
            auto r = fifo.front();
            CHECK(std::tie(p.address,p.pc,p.cycle_generated,p.probe) ==
                  std::tie(r.block,r.owner,r.generated,r.probe));
            if (t > r.generated + 32) {
                CHECK(bf.last_issue_cycle(p) < t);
                bf.drop(p);
                fifo.pop_front();
                last_enqueue.erase(r.block);
                ++expired;
            } else if (slots) {
                --slots;
                fifo.pop_front();
                ++issued;
            } else {
                bf.put_back(p);
                break;
            }
        }
        CHECK(bf.queue.size() == fifo.size());
        CHECK(bf.stat_candidates == choices && bf.stat_queued == queued);
        CHECK(bf.stat_issued == issued && bf.stat_dropped_old == expired);
        CHECK(bf.stat_probe_recovered == upward && bf.stat_probe_suppressed == downward);
        CHECK(bf.stat_filtered == choices - passed);
        CHECK(bf.stat_probes == (period == 0 ? 0 : blocked / period));
    }
    CHECK(issued && expired && choices > 1000 && queued == issued + expired + fifo.size());
    CHECK(fifo.size() == bf.queue.size());
    std::cout << "calendar seed=" << seed << " N=" << period << " cycles=" << cycles
              << " choices=" << choices << " blocked=" << blocked << " queued=" << queued
              << " issued=" << issued << " expired=" << expired << " terminal=" << fifo.size() << '\n';
}

static void stride() {
    StridePrefetcher s;
    const u64 pc = 0xdeadbeef;
    for (int i = 0; i != 3; ++i) s.train({pc, u64(0x1000 + 64*i), 4, false});
    s.lookahead(pc, 10);
    Prefetch p;
    CHECK(s.issue(p,10) && p.address == 0x1100);
    s.put_back(p);
    CHECK(s.stat_issued == 0);
    CHECK(!s.issue(p,19) && s.stat_dropped_untimely_pf == 1);
    auto &record = *std::find_if(s.rpt.begin(), s.rpt.end(), [&](const auto &e) {
        return e.state == PrefetcherState::SteadyState && e.tag == pc;
    });
    for (unsigned i = 0; i < PF_QUEUE_SIZE + 2; ++i) {
        record.current_address += 64;
        s.lookahead(pc, 20);
    }
    CHECK(s.queue.size() == PF_QUEUE_SIZE && s.stat_queue_full == 2);
    std::cout << "stride RPT sentinel PC trains correctly, putback cancels issue, bounded FIFO full and expiry pass\n";
}

int main() {
    try {
        prediction_context(); staged(); width_truth(); expiry(); alias_and_crossing(); stride();
        for (auto seed : {191u, 2025u}) for (auto period : {0u, 1u, 64u}) comparison(seed, period);
    } catch (const std::exception &error) {
        std::cerr << "FAIL " << error.what() << '\n';
        return EXIT_FAILURE;
    }
}
