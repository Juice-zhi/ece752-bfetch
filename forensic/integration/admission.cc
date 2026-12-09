// Candidate input and pre-state are injected. Production issue/drop operate on the real queue.
#include <cassert>
#include <cstdint>
#include <iostream>
#include <string>
#include "spdlog/spdlog.h"
#include "spdlog/fmt/ostr.h"
#include "resource_schedule.h"
#include "stride_prefetcher.h"
#include "bfetch.h"

static BFetch configured(unsigned period) {
    BFetch b;
    BFetch::Config cfg;
    cfg.probe_period = period;
    cfg.filter_init = 0;
    b.configure(cfg, nullptr);
    return b;
}

static bool try_address(BFetch& b, uint64_t pc, uint64_t block, uint64_t cycle) {
    b.candidate(block, pc, cycle, nullptr);
    Prefetch item;
    if (!b.issue(item, cycle)) return false;
    assert(item.pc == pc && item.address == block);
    return true;
}

int main(int argc, char** argv) {
    assert(argc == 2);
    const std::string mode = argv[1];
    constexpr uint64_t a = 0x4010, c = 0x4020;
    if (mode == "cold") {
        for (auto first : {uint64_t{0}, uint64_t{64}}) {
            auto b = configured(1);
            std::cout << "at=7 first_block=" << first << " issued=" << try_address(b,a,first,7)
                      << " duplicate_recent=" << b.stat_dup_recent << "\n";
        }
    } else if (mode == "expiry") {
        for (bool expire : {false,true}) {
            auto b = configured(1);
            b.candidate(0x8000,a,10,nullptr);
            Prefetch item;
            assert(b.issue(item,expire ? 43 : 10));
            if (expire) { assert(b.last_issue_cycle(item)==42); b.drop(item); }
            unsigned copies = 0;
            for (unsigned t=44;t<=243;++t) copies += try_address(b,a,0x8000,t);
            const auto duplicates=b.stat_dup_recent;
            for (unsigned t=244;t<308;++t) assert(try_address(b,c,64*t,t));
            std::cout << "expired=" << expire << " retries_at_44_243=" << copies
                      << " duplicates=" << duplicates << " after_64_other_enqueues=" << try_address(b,a,0x8000,308) << "\n";
        }
    } else if (mode == "cadence") {
        for (unsigned shift=0;shift<2;++shift) {
            auto b=configured(4);
            unsigned ga=0,gc=0;
            for (unsigned i=0;i<256;++i) {
                const auto pc=(i+shift)%2==0 ? a : c;
                if (try_address(b,pc,0x10000+64*i,1000+i)) {
                    if (pc==a) ++ga; else ++gc;
                }
            }
            std::cout << "first_pc=" << (shift ? c : a) << " pc_a_grants=" << ga << " pc_b_grants=" << gc << "\n";
            assert(ga+gc==64 && (ga==0 || gc==0));
        }
    } else if (mode=="address") {
        auto b=configured(1);
        b.bb_key_cur=13;
        b.learn_load(a,BFetch::ZERO_REG,64,0);
        b.learn_load(a,BFetch::ZERO_REG,64+(uint64_t{1}<<62),0);
        b.generate(13,2,10,11,nullptr);
        Prefetch p;
        assert(b.issue(p,11));
        std::cout << "third_prediction_block=" << std::hex << p.address << "\n";
        assert(p.address==0xc000000000000040ULL);
    } else return 2;
}
