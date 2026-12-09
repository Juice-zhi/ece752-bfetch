// -fno-access-control seeds exact pre-states. The observed transitions use
// production walk, fetch, publication and execute APIs with modeled cycles.
#include <iostream>
#include "spdlog/spdlog.h"
#include "spdlog/fmt/ostr.h"
#include "resource_schedule.h"
#include "stride_prefetcher.h"
#include "bfetch.h"
#include "cond_branch_predictor_interface.cc"
#include "tage_digest.h"

using namespace std;
using namespace tage_test;
#define CHECK(x) do { if (!(x)) throw runtime_error(#x); } while(false)
constexpr uint64_t A = 0x345670, B = A + 4, C = A + 4096;
constexpr InstClass Cond = InstClass::condBranchInstClass;
static auto &p = cbp2016_tage_sc_l;

static size_t install(uint64_t pc) {
    TagePrediction s{};
    s.predict(pc, p.active_hist);
    const size_t index = s.LI ^ (s.LIB << 2);
    auto &e = p.active_hist.ltable.at(index);
    e.TAG = s.LTAG; e.confid = 15; e.NbIter = 32; e.CurrentIter = 1; e.age = 3; e.dir = s.tage_pred;
    return index;
}

static BranchRecord cond(uint64_t pc, bool dir, uint64_t target) {
    BranchRecord r;
    r.pc = pc; r.cond = true; r.taken = dir; r.next_pc = dir ? target : pc + 4;
    return r;
}

static vector<uint64_t> paired(int shadow) {
    beginCondDirPredictor();
    const auto ai = install(A), bi = install(B);
    CHECK(ai != bi);
    vector<uint64_t> states;
    const auto save = [&]{ states.push_back(snapshot(p).combined()); };
    auto ar = cond(A, p.active_hist.ltable[ai].dir, A);
    auto br = cond(B, p.active_hist.ltable[bi].dir, B);
    ar.writes.emplace_back(1, 0xbad);
    BFetch e;
    BFetch::Config cfg;
    cfg.shadow = shadow; cfg.predictor = LookaheadPredictor::Oracle; cfg.max_depth = 3; cfg.lookahead_width = 1;
    cfg.conf_threshold = 0;
    e.configure(cfg, get_core_lookahead());
    e.brtc_update(e.bb_key(A, ar.next_pc), B, true, false);
    e.brtc_update(e.bb_key(B, br.next_pc), A, true, false);
    // 100. Both architectural branches have unresolved outstanding fetches.
    bool v0 = get_cond_dir_prediction(10, 0, A, 100); save();
    bool v1 = get_cond_dir_prediction(11, 0, B, 100); save();
    e.on_branch_decode({ar, br, ar}, 100);
    save();
    CHECK(e.walk && e.walk->depth == 1);
    // 101. Younger executes out of order. Loop history cannot advance until
    // the older branch resolves. The younger training checkpoint is released.
    ExecuteInfo younger;
    younger.dec_info.insn_class = Cond; younger.taken = br.taken; younger.next_pc = br.next_pc;
    notify_instr_execute_resolve(11, 0, B, v1, younger, 101); save();
    CHECK(p.active_hist.ltable[bi].CurrentIter == 1 && p.pred_time_histories.size() == 1);
    const auto hp = p.active_hist.ptghist;
    e.tick(101); save();
    CHECK(e.walk && e.walk->depth == 2 && p.active_hist.ptghist == hp);
    // 102. Publish both owners on a different timeline from fetch/train.
    spec_update(10, 0, A, Cond, ar.taken, v0, ar.next_pc); save();
    CHECK(p.active_hist.ltable[ai].CurrentIter == 2 && p.active_hist.ltable[bi].CurrentIter == 1);
    spec_update(11, 0, B, Cond, br.taken, v1, br.next_pc); save();
    CHECK(p.active_hist.ltable[bi].CurrentIter == 2);
    ExecuteInfo older;
    older.dec_info.insn_class = Cond; older.taken = ar.taken; older.next_pc = ar.next_pc;
    notify_instr_execute_resolve(10, 0, A, v0, older, 102); save();
    e.tick(102); save();
    CHECK(!e.walk && p.pred_time_histories.empty() && p.loop_events.empty());
    // Reinitialize a live observer before its second step. No private episode
    // from the old run can consume another callback or contaminate cold state.
    e.on_branch_decode({ar, br, ar}, 103);
    CHECK(e.walk);
    e.configure(cfg, get_core_lookahead());
    CHECK(!e.walk && e.lookups.empty() && e.predictions.empty());
    save();
    e.on_branch_decode({ar}, 104);
    CHECK(!e.walk);
    endCondDirPredictor();
    return states;
}

static void tournament() {
    BFetch e;
    BFetch::Config cfg;
    cfg.predictor = LookaheadPredictor::Tournament; cfg.max_depth = 3; cfg.lookahead_width = 1;
    cfg.conf_threshold = 0;
    e.configure(cfg, nullptr);
    // A and C alias in the 1K local history table. Initial votes T at h=0,
    // N at h=1. A distinct PC B is initially h=0 with no private write.
    e.tournament.choice.fill(0);
    e.tournament.local_pht[0] = 4;
    auto a = cond(A,true,A), c = cond(C,false,0), b = cond(B,true,B);
    e.btb_update(A,A); e.btb_update(B,B);
    e.brtc_update(e.bb_key(A, A), C, true, false);
    e.brtc_update(e.bb_key(C, C+4), B, true, false);
    e.on_branch_decode({a,c,b}, 8);
    CHECK(e.walk && e.walk->depth == 1);
    // A training event during the walk changes a not-yet-visited LHT slot.
    // The active lineage stays at the value sampled at begin.
    e.on_branch_prediction(4,B,true,false);
    bool rejected = false;
    try { e.train_branch(5,B,B,true,Cond,true); } catch (const logic_error &) { rejected = true; }
    CHECK(rejected && e.predictions.size() == 1);
    e.train_branch(4,B,B,true,Cond,true);
    CHECK(e.tournament.local_history(B) == 1);
    e.tick(9); CHECK(e.walk && e.walk->pc == B && e.walk->depth == 2);
    e.tick(10); CHECK(!e.walk && e.stat_onpath_blocks == 3 && e.stat_la_cond_correct == 3);
    // A new walk samples the updated architectural history and current PHT.
    e.on_branch_decode({b}, 11);
    CHECK(e.stat_la_cond_correct == 3);
}

static void live_tables() {
    BFetch e;
    BFetch::Config cfg;
    cfg.predictor = LookaheadPredictor::Tournament; cfg.max_depth = 2; cfg.conf_threshold = 0;
    e.configure(cfg, nullptr);
    e.tournament.choice.fill(0);
    // A is unconditional. Both lookups of B use local history zero.
    // Training one true outcome switches that weak counter from 3 to 4.
    auto a = cond(A,true,A), b = cond(B,true,B);
    a.cond = false;
    e.btb_update(A,A); e.btb_update(B,B);
    e.brtc_update(e.bb_key(A,A), B, true, false);
    e.on_branch_decode({a,b}, 20);
    CHECK(e.walk && e.walk->depth == 1 && e.stat_la_cond == 0);
    e.on_branch_prediction(15,B,true,false);
    e.train_branch(15,B,B,true,Cond,true);
    e.tick(21);
    CHECK(e.stat_la_cond == 1 && e.stat_la_cond_correct == 1 && e.stat_onpath_blocks == 2);
}

static void lifetime() {
    beginCondDirPredictor();
    auto *adapter = get_core_lookahead();
    adapter->begin();
    bool duplicate = false, wrong_owner = false;
    try { adapter->begin(); } catch (const logic_error &) { duplicate = true; }
    (void)adapter->predict(A);
    try { adapter->push(B,true,false,true,B); } catch (const logic_error &) { wrong_owner = true; }
    CHECK(duplicate && wrong_owner);
    adapter->end();
    endCondDirPredictor();
}

int main() try {
    lifetime();
    auto a = paired(0), b = paired(1), c = paired(2);
    CHECK(a.size() == 10);
    CHECK(a == b && b == c);
    tournament();
    live_tables();
    cout << "10 boundary snapshots; multi-cycle shadow 0/1/2, younger execution before prefix, "
         << "owner-specific loop transition, cancellation, tournament aliases and intervening training pass\n";
    return 0;
} catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 1;
}
