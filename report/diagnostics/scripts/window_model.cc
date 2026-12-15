// Scratch analysis, not part of the project: an idealized out-of-order core over a trace, to see which
// loads hold up the machine and whether a load's address has to wait for an earlier trip to memory.
// 1024-entry window, 16 instructions per cycle, perfect branches, the simulator's cache sizes and
// latencies, no bandwidth or port limits, no prefetching. It is an estimate, not the simulator.
#include <algorithm>
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <unordered_map>
#include <vector>
#include <deque>
#include <string>
#include "lib/sim_common_structs.h"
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
struct Load { uint64_t n = 0, mem = 0, l1miss = 0, stall = 0, mem_wait = 0, waited = 0, last = 0; std::unordered_map<int64_t, uint32_t> step; };

int main(int argc, char **argv)
{
    const uint64_t dump_at = argc > 2 ? strtoull(argv[2], nullptr, 0) : 0;   // print what runs just before this load
    TraceReader reader(argv[1]);
    Cache l1(1 << 17, 8, 64), l2(1 << 22, 8, 64), l3(1 << 25, 16, 128);
    constexpr uint64_t WIN = 1024, WIDTH = 16, WARM = 10000000;
    std::vector<uint64_t> commit(WIN, 0), disp(WIDTH, 0);
    uint64_t ready[66] = {};
    std::unordered_map<uint64_t, uint64_t> arrive;                    // 64-byte block -> when its data is there
    struct St { uint64_t seq, data; };
    std::unordered_map<uint64_t, St> stores;                          // 8-byte word -> youngest store
    std::unordered_map<uint64_t, Load> loads;
    uint64_t seq = 0, instrs = 0, last_commit = 0, slots = 0, warm_cycle = 0, warm_instr = 0, other = 0;
    std::deque<std::string> recent; int dumped = 0; uint64_t skip = 0;
    while (true) {
        std::unique_ptr<db_t> i(reader.get_inst());
        if (!i) break;
        const uint64_t w = seq % WIN, f = seq % WIDTH;
        const uint64_t d = std::max(disp[f] + 1, commit[w]);          // 16 per cycle, and a free window entry
        disp[f] = d;
        uint64_t r = d;
        for (const auto *s : {&i->A, &i->B, &i->C}) if (s->valid && s->log_reg < 65) r = std::max(r, ready[s->log_reg]);
        uint64_t done = r + 1; bool mem = false;
        if (i->is_load || i->is_store) {
            int level = 0;
            for (uint64_t a = i->addr & ~63ull; a < i->addr + std::max<uint64_t>(i->size, 1); a += 64) {
                const int l = l1.access(a) ? 0 : l2.access(a) ? 1 : l3.access(a) ? 2 : 3;
                level = std::max(level, l);
                if (l) arrive[a >> 6] = r + (l == 1 ? 15 : l == 2 ? 65 : 215);
            }
            mem = level == 3;
            if (i->is_load) {
                done = r + 3;
                const auto b = arrive.find(i->addr >> 6);
                if (b != arrive.end()) done = std::max(done, b->second);
                const auto s = stores.find(i->addr >> 3);
                if (s != stores.end() && seq - s->second.seq < WIN) done = std::max(r + 1, s->second.data + 1);
                auto &L = loads[i->pc];
                if (instrs >= WARM) {
                    if (L.n && i->addr != L.last) ++L.step[static_cast<int64_t>(i->addr - L.last)];
                    ++L.n; L.mem += mem; L.l1miss += level > 0;
                    if (mem) { L.mem_wait += r - d; L.waited += r - d >= 50; }
                    if (done > last_commit) L.stall += done - last_commit;
                }
                L.last = i->addr;
            } else for (uint64_t a = i->addr >> 3; a <= (i->addr + std::max<uint64_t>(i->size, 1) - 1) >> 3; ++a) stores[a] = {seq, r};
        }
        if (!i->is_load && instrs >= WARM && done > last_commit) other += done - last_commit;
        if (done > last_commit) { last_commit = done; slots = 0; }
        if (++slots >= WIDTH) { ++last_commit; slots = 0; }
        commit[w] = last_commit;
        if (i->D.valid && i->D.log_reg < 65) ready[i->D.log_reg] = done;
        if (i->is_last_piece) ++instrs;
        if (instrs == WARM && !warm_cycle) { warm_cycle = last_commit; warm_instr = instrs; }
        if (arrive.size() > 4000000) arrive.clear();
        if (stores.size() > 8000000) stores.clear();
        if (dump_at && instrs > 20000000 && dumped < 3) {
            char t[256]; int o = snprintf(t, sizeof t, "  %" PRIx64 " %-13s", i->pc, cInfo[static_cast<uint8_t>(i->insn_class)]);
            for (const auto *s : {&i->A, &i->B, &i->C}) if (s->valid) o += snprintf(t + o, sizeof t - o, " r%" PRIu64, (uint64_t)s->log_reg);
            if (i->is_load || i->is_store) o += snprintf(t + o, sizeof t - o, "  [%" PRIx64 "]%s", i->addr, mem ? " MEMORY" : "");
            if (is_br(i->insn_class)) o += snprintf(t + o, sizeof t - o, "  %s %" PRIx64, i->is_taken ? "taken to" : "not taken,", i->next_pc);
            if (i->D.valid) o += snprintf(t + o, sizeof t - o, "  -> r%" PRIu64 "=%" PRIx64, (uint64_t)i->D.log_reg, (uint64_t)i->D.value);
            recent.push_back(t); if (recent.size() > 70) recent.pop_front();
            if (i->pc == dump_at && i->is_load && mem && ++skip % 40 == 0) { printf("--- before a trip to memory\n"); for (auto &x : recent) puts(x.c_str()); ++dumped; }
        }
        ++seq;
    }
    const double cyc = last_commit - warm_cycle, ins = instrs - warm_instr;
    uint64_t memt = 0, waited = 0, st = 0, l1m = 0;
    std::vector<std::pair<uint64_t, Load>> v(loads.begin(), loads.end());
    for (auto &x : v) { memt += x.second.mem; waited += x.second.waited; st += x.second.stall; l1m += x.second.l1miss; }
    printf("SUMMARY %s model IPC %.2f | window held up by loads %.1f%% of cycles, by others %.1f%% | L1 misses %.1f, trips to memory %.2f per 1000 | trips whose address waits 50+ cycles %.1f%%\n",
           argv[1], ins / cyc, 100 * st / cyc, 100 * other / cyc, 1000 * l1m / ins, 1000 * memt / ins, 100.0 * waited / std::max<uint64_t>(1, memt));
    auto top = [](const Load &x) { uint64_t s = 0, m = 0; int64_t d = 0; for (auto &p : x.step) { s += p.second; if (p.second > m) { m = p.second; d = p.first; } } return std::pair<double, int64_t>(s ? 100.0 * m / s : 0, d); };
    double reg = 0; for (auto &x : v) reg += x.second.stall * top(x.second).first;
    std::sort(v.begin(), v.end(), [](auto &a, auto &b) { return a.second.stall > b.second.stall; });
    size_t k80 = 0; uint64_t acc = 0; while (k80 < v.size() && acc < 0.8 * st) acc += v[k80++].second.stall;
    printf("REGULAR %s one-step share of the loads that hold up the core, weighted by the cycles they hold: %.1f%% | loads for 80%% of those cycles: %zu\n", argv[1], reg / std::max<uint64_t>(1, st), k80);
    for (size_t k = 0; k < v.size() && k < 7; ++k) {
        auto &x = v[k].second;
        printf("  load %" PRIx64 " holds %.1f%% of cycles, runs %" PRIu64 ", L1 misses %" PRIu64 ", memory %" PRIu64 " (%.1f%% of trips), address waits 50+ on %.0f%%, mean wait %.0f, main step %+" PRId64 " %.0f%%\n",
               v[k].first, 100 * x.stall / cyc, x.n, x.l1miss, x.mem, 100.0 * x.mem / std::max<uint64_t>(1, memt), 100.0 * x.waited / std::max<uint64_t>(1, x.mem), x.mem_wait / std::max<double>(1, x.mem), top(x).second, top(x).first);
    }
}
