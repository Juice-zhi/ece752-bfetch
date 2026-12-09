#pragma once
#include <cinttypes>
#include <cstdio>
#include <map>

// An absolute-cycle ledger in an observer translation unit. Never read by
// simulator decisions. Replay committed grants (including erroneous ones).
namespace lane_observer {
inline uint64_t seq, pc, fetch;
inline const char *site = "demand";
struct Ledger {
    std::map<uint64_t, uint64_t> live;
    uint64_t offers=0, capacity_disagreements=0, different_counts=0, overbooked_grants=0, max_depth=256;
    ~Ledger() {
        std::fprintf(stderr, "SUMMARY width=%lu offers=%lu unequal_counts=%lu capacity_disagreements=%lu overbooked_grants=%lu max_depth=%lu\n",
            width, offers, different_counts, capacity_disagreements, overbooked_grants, max_depth);
    }
    uint64_t width;
};
inline std::map<const void *, Ledger> pools;
inline void offer(const void *pool, uint64_t width, uint64_t base, uint64_t depth,
                  uint64_t cycle, uint64_t slot, uint64_t count, bool commit) {
    auto &ledger = pools[pool];
    ledger.width = width;
    auto existing = ledger.live.find(cycle);
    const auto occupied = existing == ledger.live.end() ? 0 : existing->second;
    const bool disagree = (occupied < width) != (count < width);
    if (depth > ledger.max_depth) {
        std::fprintf(stderr,"GROW width=%lu seq=%lu base=%lu old=%lu depth=%lu cycle=%lu site=%s\n",
                     width,seq,base,ledger.max_depth,depth,cycle,site);
        ledger.max_depth = depth;
    }
    if ((count != occupied && ledger.different_counts == 0) ||
        (disagree && ledger.capacity_disagreements < 4)) {
        std::fprintf(stderr,"OFFER width=%lu op=%lu seq=%lu pc=%#" PRIx64 " fetch=%lu site=%s base=%lu depth=%lu cycle=%lu slot=%lu ring_count=%lu actual_live_grants=%lu commit=%d\n",
                     width,ledger.offers+1,seq,pc,fetch,site,base,depth,cycle,slot,count,occupied,commit);
    }
    ++ledger.offers;
    ledger.different_counts += count != occupied;
    ledger.capacity_disagreements += disagree;
    if (commit && count < width) {
        ledger.overbooked_grants += occupied >= width;
        ++ledger.live[cycle];
    }
}
inline void advance(const void *pool, uint64_t new_base) {
    auto &live = pools[pool].live;
    live.erase(live.begin(), live.lower_bound(new_base));
}
}
