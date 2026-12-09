#include <cstdint>
#include <iostream>
#include "resource_schedule.h"

// Only the CVP1 interface: an unrestricted request returns its granted cycle.
int main() {
    resource_schedule wrap(8);
    wrap.advance_base_cycle(190);
    unsigned first = 0, extra = 0;
    for (int i = 0; i < 8; ++i) first += wrap.schedule(333) == 333;
    const auto first_roll = wrap.schedule(333);
    const auto growth = wrap.schedule(480);
    for (int i = 0; i < 8; ++i) extra += wrap.schedule(333) == 333;
    resource_schedule alias(1);
    alias.advance_base_cycle(200);
    const auto distant = alias.schedule(900);
    const auto at520 = alias.schedule(520);
    const auto at776 = alias.schedule(776);
    std::cout << "common-api first=" << first << " initial_overflow=" << first_roll
              << " growth=" << growth << " extra_at_333=" << extra
              << " distant=" << distant << " first_cycle=" << at520
              << " requested_776_granted=" << at776 << '\n';
    return first == 8 && first_roll == 334 && growth == 480 && extra == 8 &&
           distant == 900 && at520 == 520 && at776 == 777 ? 0 : 1;
}
