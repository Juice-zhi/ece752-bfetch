// Link with pristine objects. Observe only width and every granted absolute cycle.
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <map>
using Cycle=unsigned long;
constexpr Cycle never=std::numeric_limits<Cycle>::max();
struct Pool {
    Cycle width, grants=0, excess=0, peak=0, first=never;
    std::map<Cycle,Cycle> counts;
};
static std::map<void*,Pool> pools;
static bool reference() {
    static bool enabled=std::getenv("ABSOLUTE_REFERENCE")!=nullptr;
    return enabled;
}
static Cycle next_slot(const Pool& pool,Cycle t,Cycle limit) {
    while (t<=limit) {
        auto hit=pool.counts.find(t);
        if (hit==pool.counts.end() || hit->second<pool.width) return t;
        ++t;
    }
    return never;
}
extern "C" {
void __real__ZN17resource_scheduleC1Em(void*,Cycle);
Cycle __real__ZN17resource_schedule8scheduleEmm(void*,Cycle,Cycle);
Cycle __real__ZN17resource_schedule12try_scheduleEm(void*,Cycle);
void __wrap__ZN17resource_scheduleC1Em(void* ptr,Cycle width) {
    __real__ZN17resource_scheduleC1Em(ptr,width);
    pools.emplace(ptr,Pool{width});
}
Cycle __wrap__ZN17resource_schedule8scheduleEmm(void* ptr,Cycle start,Cycle delta) {
    auto& p=pools.at(ptr);
    Cycle t=reference() ? next_slot(p,start,delta==never ? never : start+delta)
                        : __real__ZN17resource_schedule8scheduleEmm(ptr,start,delta);
    if (t!=never) {
        Cycle count=++p.counts[t];
        ++p.grants;
        p.peak=std::max(p.peak,count);
        if (count>p.width) {
            if (!p.excess) p.first=t;
            ++p.excess;
        }
    }
    return t;
}
Cycle __wrap__ZN17resource_schedule12try_scheduleEm(void* ptr,Cycle t) {
    return reference() ? next_slot(pools.at(ptr),t,never) : __real__ZN17resource_schedule12try_scheduleEm(ptr,t);
}
}
static void report() {
    for (const auto& item : pools) {
        const auto& p=item.second;
        std::fprintf(stderr,"width=%lu successful=%lu excess_grants=%lu peak=%lu first_overbooked=%lu\n",p.width,p.grants,p.excess,p.peak,p.first);
    }
}
struct Register { Register() {std::atexit(report);} };
static Register register_report;
