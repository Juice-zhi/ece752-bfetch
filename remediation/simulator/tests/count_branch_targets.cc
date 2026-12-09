#include <memory>
#include "trace_reader.h"
int main(int argc, char **argv) {
    for (int n = 1; n < argc; ++n) {
        TraceReader reader(argv[n]);
        unsigned cond = 0, taken = 0, fall = 0;
        while (auto i = std::unique_ptr<db_t>(reader.get_inst())) {
            if (!is_cond_br(i->insn_class)) continue;
            ++cond;
            taken += i->is_taken;
            fall += i->is_taken && i->next_pc == i->pc + 4;
        }
        std::cout << argv[n] << " conditional " << cond << " taken " << taken
                  << " taken_to_fallthrough " << fall << '\n';
    }
}
