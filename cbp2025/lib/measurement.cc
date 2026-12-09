// Retirement-window observations for the native campaign interface.
// Cache and B-Fetch state continues across the boundary without a flush.
#include "value_predictor_interface.h"
#include "trace_reader.h"
#include "cache.h"
#include "bp.h"
#include "resource_schedule.h"
#include "uarchsim.h"

const char *uarchsim_t::prefetch_mode() const {
    if (BFETCH_ENABLE && PREFETCHER_ENABLE)
        throw std::logic_error("campaign mode requires exclusive prefetch sources");
    if (BFETCH_ENABLE) return "bfetch";
    return PREFETCHER_ENABLE ? "stride" : "none";
}

std::map<std::string, uarchsim_t::Counters> uarchsim_t::cache_geometry() const {
    std::map<std::string, Counters> result;
    for (const auto &[name, level] : std::map<std::string, const cache_t *>{
             {"icache", &IC}, {"l1", &L1}, {"l2", &L2}, {"llc", &L3}}) {
        const auto g = level->geometry();
        result[name] = {{"bytes", g.bytes}, {"ways", g.ways}, {"block_bytes", g.block_bytes}};
        if (level != &IC) result[name].emplace("latency_cycles", g.latency_cycles);
    }
    return result;
}

void uarchsim_t::begin_measurement(uint64_t warmup, uint64_t total) {
    if (num_uop || cycle || measurement_end || warmup >= total)
        throw std::invalid_argument("invalid retirement window or machine already started");
    warmup_limit = warmup;
    measurement_end = total;
    if (!warmup) {
        bfetch.begin_recovery_window();
        start_boundary = sample_boundary();
    }
}

void uarchsim_t::sample_retirement(const db_t &inst, bool missed) {
    ++retired_macros;
    if (is_cond_br(inst.insn_class)) {
        ++retired_conditional;
        retired_conditional_misses += missed;
    }
    if (!measurement_end) return;
    if (retired_macros == warmup_limit) {
        bfetch.begin_recovery_window();
        start_boundary = sample_boundary();
    }
    if (retired_macros == measurement_end) end_boundary = sample_boundary();
}

uarchsim_t::Boundary uarchsim_t::sample_boundary() const {
    const auto &l1 = L1.counts();
    const auto &llc = L3.counts();
    Boundary snapshot;
    snapshot.cumulative = bfetch.cumulative_metrics();
    snapshot.cumulative.insert({
        {"cycles", cycle}, {"instructions", retired_macros},
        {"cond_branches", retired_conditional}, {"cond_mispredictions", retired_conditional_misses},
        {"stride_issued", prefetcher.issued()}, {"ldst_contention", bfetch.putbacks() + prefetcher.putbacks()},
        {"l1_prefetch_accesses", l1.pf_accesses}, {"l1_prefetch_misses", l1.pf_misses},
        {"l3_prefetch_accesses", llc.pf_accesses}, {"l3_prefetch_misses", llc.pf_misses},
        {"llc_read_fills", llc.misses + llc.pf_misses}, {"memory_requests", llc.memory_requests},
        {"memory_read_bytes", llc.memory_read_bytes}, {"memory_wait_cycles", llc.memory_wait_cycles},
        {"retry_redundant", l1.probe_redundant}, {"retry_memory_requests", llc.probe_mem_requests},
        {"retry_memory_wait_cycles", llc.probe_mem_wait},
        {"retry_first_load_touch", l1.probe_first_load}, {"retry_first_store_touch", l1.probe_first_store},
        {"retry_first_forwarded_touch", l1.probe_first_forwarded},
        {"retry_data_timely", l1.probe_data_timely}, {"retry_data_late", l1.probe_data_late},
        {"prefetch_first_load_touch", l1.first_load}, {"prefetch_first_store_touch", l1.first_store},
        {"prefetch_first_forwarded_touch", l1.first_forwarded},
        {"prefetch_data_timely", l1.data_timely}, {"prefetch_data_late", l1.data_late},
        {"retry_recovered_pcs", bfetch.recovered_count()},
        {"retry_recovered_later_allowed_pcs", bfetch.later_allowed_count()}
    });
    snapshot.inventory = {{"retry_phase", bfetch.retry_phase()}, {"retry_queue", bfetch.pending_probes()},
                          {"retry_unlooked_up", l1.probe_pending_lookups},
                          {"retry_untouched_pending", L1.untouched_probes(false)},
                          {"retry_untouched_resident", L1.untouched_probes(true)},
                          {"retry_feedback_pending", L1.buffered_probe_feedback()}};
    return snapshot;
}

uarchsim_t::Counters uarchsim_t::measurement_window() const {
    if (!start_boundary || !end_boundary || retired_macros != measurement_end)
        throw std::logic_error("incomplete or inconsistent retirement window");
    const auto &a = start_boundary->cumulative;
    const auto &b = end_boundary->cumulative;
    if (b.at("cycles") <= a.at("cycles"))
        throw std::logic_error("selected retirement window has zero elapsed cycles");
    return {{"start_instruction", a.at("instructions")}, {"end_instruction", b.at("instructions")},
            {"start_cycle", a.at("cycles")}, {"end_cycle", b.at("cycles")}};
}

uarchsim_t::Counters uarchsim_t::measured_metrics() const {
    measurement_window(); // verify both endpoints before exposing any measurements
    Counters result;
    for (const auto &[name, end] : end_boundary->cumulative) {
        const auto start = start_boundary->cumulative.at(name);
        if (end < start) throw std::overflow_error("nonmonotonic counter " + name);
        result.emplace(name, end - start);
    }

    const auto &initial = start_boundary->inventory;
    const auto &final = end_boundary->inventory;
    result.emplace("retry_phase_at_start", initial.at("retry_phase"));
    result.emplace("retry_phase_at_end", final.at("retry_phase"));
    result.emplace("retry_queue_at_start", initial.at("retry_queue"));
    result.emplace("retry_queue_pending", final.at("retry_queue"));
    uint64_t start_outstanding = 0, end_outstanding = 0;
    for (const std::string name : {"retry_unlooked_up", "retry_untouched_pending",
                                  "retry_untouched_resident", "retry_feedback_pending"}) {
        result.emplace(name + "_at_start", initial.at(name));
        result.emplace(name, final.at(name));
        start_outstanding += initial.at(name);
        end_outstanding += final.at(name);
    }
    result.emplace("retry_unresolved_at_start", start_outstanding);
    result.emplace("retry_unresolved", end_outstanding);
    return result;
}
