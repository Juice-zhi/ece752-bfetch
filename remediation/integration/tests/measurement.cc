// Use -fno-access-control in this test TU to inject one gate candidate without
// a profile-dependent training prefix. Execution, tags, fill, feedback and
// both boundary snapshots run in the production chronological core.
#include "value_predictor_interface.h"
#include "trace_reader.h"
#include "cache.h"
#include "bp.h"
#include "cbp.h"
#include "resource_schedule.h"
#include "uarchsim.h"

#include <cassert>
#include <iostream>

static db_t op(InstClass cls, uint64_t pc) {
    db_t i{};
    i.insn_class = cls;
    i.pc = pc;
    i.next_pc = pc + 4;
    i.is_last_piece = true;
    return i;
}

static void common() {
    FETCH_MODEL_ICACHE = PREFETCHER_ENABLE = false;
    BFETCH_ENABLE = true;
    BFETCH_FILTER_INIT = 0;
    BFETCH_PROBE_PERIOD = 2;
    BFETCH_PROBE_PHASE = 1;
    L1_SIZE = L2_SIZE = L3_SIZE = IC_SIZE = 128;
    IC_ASSOC = L1_ASSOC = L2_ASSOC = L3_ASSOC = 1;
    IC_BLOCKSIZE = L1_BLOCKSIZE = L2_BLOCKSIZE = 64;
    L3_BLOCKSIZE = 128;
    L1_LATENCY = 3;
    L2_LATENCY = L3_LATENCY = 1;
    MAIN_MEMORY_LATENCY = 10;
    PIPELINE_FILL_LATENCY = 10;
    NUM_LDST_LANES = 1;
    PERFECT_BRANCH_PRED = true;
    beginCondDirPredictor();
}

static void pending_and_warmup(uint64_t warmup) {
    common();
    uarchsim_t sim(true);
    sim.begin_measurement(warmup, 2);
    sim.bfetch.candidate(0x400, 0x100, 1, nullptr);
    // A cracked ALU macro retires both pieces at cycle 11. The following
    // load merges at 14 and is served on the probe's fill at 16.
    auto alu = op(InstClass::aluInstClass, 0x1000);
    alu.is_last_piece = false;
    sim.step(&alu);
    alu.is_last_piece = true;
    sim.step(&alu);
    auto load = op(InstClass::loadInstClass, 0x1004);
    load.is_load = true;
    load.size = 8;
    load.addr = 0x400;
    sim.step(&load);
    sim.finish();
    const auto window = sim.measurement_window();
    const auto m = sim.measured_metrics();
    assert(sim.retired_macroinstructions() == 2);
    assert(window.at("start_cycle") == (warmup ? 11 : 0));
    assert(window.at("end_cycle") == 16);
    assert(m.at("instructions") == 2-warmup);
    assert(m.at("retry_phase_at_start") == (warmup ? 0 : 1));
    assert(m.at("retry_phase_at_end") == 0);
    assert(m.at("retry_issued") == 1-warmup);
    assert(m.at("retry_unresolved_at_start") == warmup);
    assert(m.at("retry_untouched_pending_at_start") == warmup);
    assert(m.at("retry_unresolved") == 0);
    assert(m.at("retry_memory_requests") == 1-warmup);
    assert(m.at("llc_read_fills") == 1-warmup && m.at("memory_requests") == 1-warmup);
    assert(m.at("memory_read_bytes") == 128*(1-warmup));
    assert(m.at("retry_useful") == 1 && m.at("retry_first_load_touch") == 1);
    assert(m.at("retry_recovered_pcs") == 1 && m.at("retry_recovered_later_allowed_pcs") == 0);
    assert(m.at("retry_data_late") == 1 && m.at("retry_data_timely") == 0);
    endCondDirPredictor();
}

static void final_feedback() {
    common();
    // Change L1 tag delay to zero. On cycle 11, store AGEN touches the
    // pending probe before retirement; delivery follows the final retirement.
    L1_LATENCY = 0;
    uarchsim_t sim(true);
    sim.begin_measurement(0,1);
    sim.bfetch.candidate(0x400, 0x100, 1, nullptr);
    auto store = op(InstClass::storeInstClass, 0x1000);
    store.is_store = true;
    store.size = 8;
    store.addr = 0x400;
    sim.step(&store);
    sim.finish();
    auto m = sim.measured_metrics();
    assert(m.at("cycles") == 11);
    assert(m.at("retry_issued") == 1 && m.at("retry_first_store_touch") == 1);
    assert(m.at("retry_unresolved") == 1 && m.at("retry_feedback_pending") == 1);
    assert(m.at("retry_useful") == 0 && m.at("retry_recovered_pcs") == 0);
    assert(m.at("retry_data_timely") == 0 && m.at("retry_data_late") == 0);
    // Live state has advanced to delivery by the time finish() returns.
    assert(sim.L1.buffered_probe_feedback() == 0);
    assert(sim.bfetch.recovered_count() == 1);
    endCondDirPredictor();
}

static void queued_carry_in() {
    common();
    uarchsim_t sim(true);
    sim.begin_measurement(1, 2);
    // One probe loses to the load on the sole lane at 10. Warmup ends at
    // retirement in cycle 11, before this cycle's retry arbitration.
    sim.bfetch.candidates.push_back({10, 0x400, 0x100, nullptr, false});
    auto alu = op(InstClass::aluInstClass, 0x1000);
    auto load = op(InstClass::loadInstClass, 0x1004);
    load.is_load = true;
    load.size = 8;
    load.addr = 0x500;
    sim.step(&alu);
    sim.step(&load);
    sim.finish();
    const auto m = sim.measured_metrics();
    assert(m.at("retry_queue_at_start") == 1 && m.at("retry_queued") == 0);
    assert(m.at("retry_issued") == 1 && m.at("retry_queue_pending") == 0);
    assert(m.at("retry_unresolved_at_start") == 0 && m.at("retry_unresolved") == 1);
    assert(m.at("retry_untouched_resident") == 1);
    assert(m.at("retry_ldst_putbacks") == 0 && sim.bfetch.putbacks() == 1);
    endCondDirPredictor();
}

static void prewindow_recovery() {
    common();
    uarchsim_t sim(true);
    sim.begin_measurement(1, 2);
    // Inject a positive probe from warmup. The table remains allowed in the
    // ROI, but merely passing the gate here cannot establish an ROI recovery.
    sim.bfetch.filter_feedback(0x100, true, true, 0);
    sim.bfetch.candidates.push_back({12, 0x400, 0x100, nullptr, false});
    auto alu = op(InstClass::aluInstClass, 0x1000);
    auto slow = op(InstClass::slowAluInstClass, 0x1004);
    sim.step(&alu);
    sim.step(&slow);
    sim.finish();
    const auto m = sim.measured_metrics();
    assert(m.at("retry_recovered_pcs") == 0 && m.at("retry_recovered_later_allowed_pcs") == 0);
    assert(m.at("bfetch_issued") == 1 && m.at("retry_issued") == 0);
    endCondDirPredictor();
}

static void same_cycle_branch(bool zero_length) {
    common();
    BFETCH_ENABLE = false;
    uarchsim_t sim(true);
    sim.begin_measurement(zero_length ? 2 : 1, 3);
    auto prefix = op(InstClass::aluInstClass, 0x1000);
    // Complete/retire the first macro early; the final two then tie.
    sim.step(&prefix);
    sim.next_fetch = 5;
    sim.step(&prefix);
    auto branch = op(InstClass::condBranchInstClass, 0x1008);
    branch.is_taken = true;
    sim.step(&branch);
    sim.finish();
    if (zero_length) {
        try { sim.measured_metrics(); assert(false); }
        catch (const std::logic_error &) {}
    } else {
        auto m = sim.measured_metrics();
        assert(m.at("instructions") == 2 && m.at("cycles") == 5);
        assert(m.at("cond_branches") == 1);
    }
    endCondDirPredictor();
}

int main() {
    pending_and_warmup(0);
    pending_and_warmup(1);
    final_feedback();
    queued_carry_in();
    prewindow_recovery();
    same_cycle_branch(false);
    same_cycle_branch(true);
    std::cout << "7 retirement-window witnesses passed\n";
}
