#include <array>
#include <cassert>
#include <cstdint>
#include <iostream>
#include <optional>
#include "spdlog/spdlog.h"
#include "spdlog/fmt/ostr.h"
#include "resource_schedule.h"
#include "stride_prefetcher.h"
#include "bfetch.h"

// Exercise actual MHT learning and issue using only BFetch's public hooks.
// seq increases in fetch order; the 32 younger values are still executing.
static bool ready_access(int younger) {
    constexpr uint64_t base = 0x10000;
    BFetch b;
    BFetch::Config cfg;
    cfg.max_depth = 1;
    b.configure(cfg, nullptr);
    BranchRecord br;
    br.pc = 0x1010;
    br.next_pc = 0x1014;
    br.cond = false;
    auto branch = ExecuteInfo{};
    branch.dec_info.insn_class = InstClass::uncondDirectBranchInstClass;
    branch.next_pc = br.next_pc;
    b.record_write(1, 1, base, 10);
    b.on_branch_decode({br}, 11);
    b.on_commit(br.pc, branch);
    auto load = ExecuteInfo{};
    load.dec_info.insn_class = InstClass::loadInstClass;
    load.dec_info.src_reg_info = {1};
    load.mem_va = base;
    b.on_commit(br.next_pc, load);
    for (int j = 0; j < younger; ++j)
        b.record_write(1, j + 2, base + (j + 1) * 64, 500);
    b.on_branch_decode({br}, 100);
    Prefetch p;
    auto issued = b.issue(p, 102);
    assert(!issued || (p.address == base && p.cycle_generated == 102));
    return issued;
}
int main() {
    auto below = ready_access(31);
    auto at = ready_access(32);
    std::cout << "lookup 101, old write ready 10, all younger writes ready 500; "
              << "31 younger pending => queued " << below << ", 32 => queued " << at << '\n';
    assert(below && !at);
}
