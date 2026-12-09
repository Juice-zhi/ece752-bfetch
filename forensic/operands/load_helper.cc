// White-box component test. These slot tuples do not assert load ISA legality.
#include "trace_reader.h"
#include "cache.h"
#include "bp.h"
#include "cbp.h"
#include "resource_schedule.h"
#include "uarchsim.h"
#include <cstdio>

int main() {
    uarchsim_t model;
    model.RF[1] = 100;
    // The constructor sets fetch and every RF timestamp to zero. No prior
    // lane reservations; try_schedule probes without reserving a slot.
    for (int pos = 0; pos < 3; ++pos) {
        db_t op{};
        op.is_load = true;
        op.A = {true, true, 65, 0};
        op.B = {true, true, 65, 0};
        op.C = {true, true, 65, 0};
        db_operand_t *slot[] = {&op.A, &op.B, &op.C};
        slot[pos]->log_reg = 1;
        std::printf("%c pre_RF1=%lu fetch=%lu AGEN_end=%lu\n",
                    "ABC"[pos], model.RF[1], model.fetch_cycle,
                    model.get_load_exec_cycle(&op));
    }
}
