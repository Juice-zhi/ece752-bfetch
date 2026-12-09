#include <cassert>
#include <cstdint>
#include <iostream>
#include "cache.h"
#include "resource_schedule.h"

// Exit success when each inherited boundary effect has been reproduced.
int main() {
    resource_schedule live(1);
    live.advance_base_cycle(256);
    assert(live.schedule(256, 0) == 256);
    assert(live.schedule(256, 0) == MAX_CYCLE);
    assert(live.schedule(513, 0) == 513);  // resize 256 -> 512
    const auto again = live.schedule(256, 0);
    std::cout << "width=1 cycle=256 already occupied; after resize repeated issue at " << again << '\n';
    assert(again == 256);

    resource_schedule machine(8);
    machine.advance_base_cycle(256);
    for (int i = 0; i < 8; ++i) assert(machine.schedule(256, 0) == 256);
    assert(machine.schedule(256, 0) == MAX_CYCLE);
    assert(machine.schedule(513, 0) == 513);
    int extra = 0;
    while (machine.schedule(256, 0) != MAX_CYCLE) ++extra;
    std::cout << "configured 8 LDST lanes; total grants at cycle 256 across growth " << 8 + extra << '\n';
    assert(extra == 8);

    resource_schedule ghost(1);
    ghost.advance_base_cycle(256);
    assert(ghost.schedule(256, 0) == 256);
    const auto phantom = ghost.schedule(512, 0);
    std::cout << "width=1 cycle=256 occupied; first request at cycle 512 after expansion "
              << (phantom == MAX_CYCLE ? "fails" : "succeeds") << '\n';
    assert(phantom == MAX_CYCLE);

    resource_schedule aliases(1);
    assert(aliases.schedule(512, 0) == 512); // resize 256 -> 768
    assert(aliases.schedule(0, 0) == 0);
    auto free = aliases.schedule(256, 0);
    std::cout << "width=1 cycles 0 and 256 distinct; after resize to 768 the second reservation "
              << (free == MAX_CYCLE ? "fails" : "succeeds") << '\n';
    assert(free == MAX_CYCLE);

    mem_bandwidth_t bus(20);
    auto a = bus.reserve(19);
    auto b = bus.reserve(20);
    auto c = bus.reserve(20);
    std::cout << "W=20 arrivals 19,20,20 -> starts " << a << ',' << b << ',' << c
              << "; cumulative wait=" << bus.queued_cycles << '\n';
    assert(a == 19 && b == 20 && c == 40);
}
