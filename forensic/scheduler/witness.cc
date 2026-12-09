#include <cstdint>
#include <iostream>
#include <string>
#include "resource_schedule.h"

// Each case uses only the external scheduler API with checked preconditions.
int main() {
    resource_schedule wrapped(8);
    wrapped.advance_base_cycle(190);
    unsigned before = 0, after = 0;
    while (before < 32 && wrapped.schedule(333, 0) == 333) ++before;
    const auto pre = wrapped.try_schedule(333);
    const auto distant = wrapped.schedule(480, 0);
    const auto post = wrapped.try_schedule(333);
    while (after < 32 && wrapped.schedule(333, 0) == 333) ++after;
    std::cout << "wrap base=190 cycle=333 pre_grants=" << before << " before_query=" << pre
              << " distant_grant=" << distant << " after_query=" << post << " extra_grants="
              << after << " total_grants=" << before + after << '\n';

    // Grow by querying an empty calendar: no old reservations can be misplaced.
    resource_schedule wide(1);
    wide.advance_base_cycle(200);
    const auto grow = wide.try_schedule(900);
    const auto first = wide.schedule(520, 0);
    const auto other = wide.schedule(776, 0);
    std::cout << "alias base=200 growth_query=" << grow << " first_grant=" << first
              << " second_grant=" << (other == MAX_CYCLE ? "none" : std::to_string(other)) << '\n';

    // Independently fill the later alias, then expire only the earlier cycle.
    resource_schedule expiry(1);
    expiry.advance_base_cycle(200);
    expiry.try_schedule(900);
    const auto reserved = expiry.schedule(776, 0);
    const auto full = expiry.try_schedule(776);
    expiry.advance_base_cycle(521);
    const auto live = expiry.try_schedule(776);
    std::cout << "expiry reserved=" << reserved << " before_advance_query=" << full
              << " base_now=521 after_advance_query=" << live << '\n';

    // Monotone request times, reserves only. Grow on a virgin ring; retire
    // that reservation before the two monotone exact-cycle attempts.
    resource_schedule sorted(1);
    const auto first_growth = sorted.schedule(512, 0);
    sorted.advance_base_cycle(513);
    const auto sorted_first = sorted.schedule(520, 0);
    const auto sorted_second = sorted.schedule(776, 0);
    std::cout << "sorted first_growth=" << first_growth << " sorted_first=" << sorted_first
              << " sorted_at_776=" << (sorted_second == MAX_CYCLE ? "none" : std::to_string(sorted_second)) << '\n';

    // With power-of-two growth a physical copy can block a later empty
    // cycle even when reservation requests are strictly increasing.
    resource_schedule phantom(1);
    phantom.advance_base_cycle(190);
    const auto used = phantom.schedule(333, 0);
    const auto ghost = phantom.schedule(589, 0);
    std::cout << "sorted copied=" << used << " sorted_at_589="
              << (ghost == MAX_CYCLE ? "none" : std::to_string(ghost)) << '\n';

    // Negative control: wrap the calendar several times without growing it.
    resource_schedule steady(1);
    for (uint64_t base = 0; base < 1024; ++base) {
        steady.advance_base_cycle(base);
        auto target = base + 120;
        if (steady.schedule(target, 0) != target || steady.schedule(target, 0) != MAX_CYCLE)
            return 2;
    }
    std::cout << "no_growth_wraps=4 checks=2048 pass\n";
    return (before == 8 && pre == 334 && distant == 480 && first == 520 && grow == 900
            && reserved == 776 && full == 777) ? 0 : 3;
}
