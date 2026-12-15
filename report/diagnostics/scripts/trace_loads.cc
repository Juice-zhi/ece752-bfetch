// Scratch analysis, not part of the project: which loads of a trace go to main memory, how regular
// their addresses are, and whether each one has to wait for an earlier one.
// Functional caches with the simulator's sizes (L1D 128 KB, L2 4 MB, L3 32 MB), LRU, no timing.
#include <algorithm>
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <memory>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>
#include "lib/sim_common_structs.h"
#include "lib/gzstream.h"
#include "lib/trace_reader.h"

struct Cache {
    uint64_t sets, assoc, shift, now = 0;
    std::vector<uint64_t> tag, used;
    Cache(uint64_t size, uint64_t a, uint64_t block) : sets(size / a / block), assoc(a), shift(__builtin_ctzll(block)), tag(sets * a, ~0ull), used(sets * a, 0) {}
    bool access(uint64_t addr) {
        const uint64_t b = addr >> shift, s = (b % sets) * assoc;
        uint64_t v = s;
        for (uint64_t w = s; w < s + assoc; ++w) {
            if (tag[w] == b) { used[w] = ++now; return true; }
            if (used[w] < used[v]) v = w;
        }
        tag[v] = b; used[v] = ++now;
        return false;
    }
};

struct PcStat {
    uint64_t n = 0, mem = 0, dep = 0, last = 0, same_block_branches = 0;
    bool seen = false;
    std::unordered_map<int64_t, uint32_t> delta;      // all instances
    std::unordered_map<int64_t, uint32_t> mem_delta;  // instances that go to memory
};

int main(int argc, char **argv)
{
    const char *path = argv[1];
    const uint64_t dump_at = argc > 2 ? strtoull(argv[2], nullptr, 0) : 0;   // PC whose loop is printed
    TraceReader reader(path);
    Cache l1(1 << 17, 8, 64), l2(1 << 22, 8, 64), l3(1 << 25, 16, 128);
    std::unordered_map<uint64_t, PcStat> pcs;
    uint64_t taint[66] = {};     // youngest instruction that went to memory and that this register depends on
    uint64_t seq = 0, instrs = 0, loads = 0, mem_loads = 0, dep_loads = 0, branches = 0, prev_pc = 0;
    std::vector<std::string> buf; bool dumping = false; int dumped = 0;
    std::unordered_set<uint64_t> code;
    while (true) {
        std::unique_ptr<db_t> i(reader.get_inst());
        if (!i) break;
        ++seq;
        if (i->is_last_piece) ++instrs;
        code.insert(i->pc);
        uint64_t in = 0;
        for (const auto *s : {&i->A, &i->B, &i->C}) if (s->valid && s->log_reg < 66 && s->log_reg != 65) in = std::max(in, taint[s->log_reg]);
        bool mem = false;
        const bool first_piece = i->pc != prev_pc || !i->is_load;
        if (i->is_load || i->is_store) {
            for (uint64_t a = i->addr & ~63ull; a < i->addr + std::max<uint64_t>(i->size, 1); a += 64)
                if (!l1.access(a) && !l2.access(a) && !l3.access(a)) mem = true;
        }
        if (i->is_load && instrs > 10000000) {           // the first quarter only warms the caches
            auto &p = pcs[i->pc];
            if (first_piece) {
                ++loads; ++p.n;
                if (p.seen) ++p.delta[static_cast<int64_t>(i->addr - p.last)];
                if (mem) {
                    ++mem_loads; ++p.mem;
                    if (p.seen) ++p.mem_delta[static_cast<int64_t>(i->addr - p.last)];
                    if (in && seq - in < 1024) { ++dep_loads; ++p.dep; }
                }
                p.last = i->addr; p.seen = true;
            }
        }
        if (i->D.valid && i->D.log_reg < 66) taint[i->D.log_reg] = (i->is_load && mem) ? seq : in;
        if (is_br(i->insn_class)) ++branches;
        if (dump_at && instrs > 20000000 && dumped < 3) {
            if (i->pc == dump_at && first_piece) {
                if (dumping) {
                    printf("--- one round, %zu pieces\n", buf.size());
                    for (size_t k = 0; k < buf.size() && k < 90; ++k) puts(buf[k].c_str());
                    ++dumped;
                }
                dumping = true; buf.clear();
            }
            if (dumping) {
                char t[256]; int o = snprintf(t, sizeof t, "  %" PRIx64 " %-13s", i->pc, cInfo[static_cast<uint8_t>(i->insn_class)]);
                for (const auto *s : {&i->A, &i->B, &i->C}) if (s->valid) o += snprintf(t + o, sizeof t - o, " r%" PRIu64 "=%" PRIx64, (uint64_t)s->log_reg, (uint64_t)s->value);
                if (i->is_load || i->is_store) o += snprintf(t + o, sizeof t - o, "  [%" PRIx64 "]%s", i->addr, mem ? " MEMORY" : "");
                if (is_br(i->insn_class)) o += snprintf(t + o, sizeof t - o, "  %s %" PRIx64, i->is_taken ? "taken to" : "not taken,", i->next_pc);
                if (i->D.valid) o += snprintf(t + o, sizeof t - o, "  -> r%" PRIu64 "=%" PRIx64, (uint64_t)i->D.log_reg, (uint64_t)i->D.value);
                buf.push_back(t);
            }
        }
        prev_pc = i->pc;
    }
    std::vector<std::pair<uint64_t, PcStat *>> order;
    for (auto &p : pcs) if (p.second.mem) order.push_back({p.first, &p.second});
    std::sort(order.begin(), order.end(), [](auto &a, auto &b) { return a.second->mem > b.second->mem; });
    uint64_t acc = 0; size_t n90 = 0;
    for (auto &p : order) { acc += p.second->mem; ++n90; if (acc >= 0.9 * mem_loads) break; }
    // regular: the step from the previous address equals one of the load's two most common steps
    uint64_t regular = 0, total = 0;
    auto top = [](const std::unordered_map<int64_t, uint32_t> &m, size_t k) {
        std::vector<std::pair<uint32_t, int64_t>> v; for (auto &d : m) v.push_back({d.second, d.first});
        std::sort(v.rbegin(), v.rend()); if (v.size() > k) v.resize(k); return v; };
    for (auto &p : order) {
        const auto t = top(p.second->delta, 1);
        for (auto &d : p.second->mem_delta) { total += d.second; for (auto &x : t) if (x.second == d.first) regular += d.second; }
    }
    const double ki = (instrs - 10000000) / 1000.0;
    printf("SUMMARY %s instrs %" PRIu64 " code_bytes_touched %zu instr_per_branch %.1f loads_to_memory_per_1000 %.2f waits_for_earlier_memory_load %.1f%% same_step %.1f%% static_loads_for_90%% %zu\n",
           path, instrs, code.size() * 4, double(instrs) / branches, mem_loads / ki, 100.0 * dep_loads / std::max<uint64_t>(mem_loads, 1), 100.0 * regular / std::max<uint64_t>(total, 1), n90);
    for (size_t k = 0; k < order.size() && k < 8; ++k) {
        auto &s = *order[k].second;
        printf("  load %" PRIx64 " runs %" PRIu64 " to_memory %" PRIu64 " (%.1f%% of all) waits %.0f%% steps:", order[k].first, s.n, s.mem, 100.0 * s.mem / mem_loads, 100.0 * s.dep / s.mem);
        for (auto &d : top(s.delta, 3)) printf(" %+" PRId64 " %.0f%%", d.second, 100.0 * d.first / s.n);
        printf(" | when to memory:");
        for (auto &d : top(s.mem_delta, 3)) printf(" %+" PRId64 " %.0f%%", d.second, 100.0 * d.first / s.mem);
        puts("");
    }
}
