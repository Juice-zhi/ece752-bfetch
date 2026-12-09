// Compile against the privately staged, hash-checked CBP2025 submission copy.
#include "my_cond_branch_predictor.cc"
#include <cinttypes>

int main() {
    for (unsigned replay = 0; replay < 2; ++replay) {
        cbp2025_RUNLTS.setup();
        // Observe normal public hooks, including decode and register completion.
        // Namespace-scope RegFileState is defined even on the first launch.
        std::printf("\nreset %u valid0=%d selector1=%d selector2=%d seed=%" PRIu64 "\n",
                    replay, int(nRUNLTS::RegFileState[0].valid), int(nRUNLTS::FirstH),
                    int(nRUNLTS::SecondH), nRUNLTS::Seed);
        for (unsigned i = 0; i < 512; ++i) {
            uint64_t seq = 4ull * i + 1;
            auto reg = i % 65;
            cbp2025_RUNLTS.decode_notify(seq, 0, reg);
            cbp2025_RUNLTS.execute_notify(seq, 0, reg, (i * 263u) ^ 0x712u);
            uint64_t pc = 0x500 + (i % 8) * 4;
            bool taken = i % 13 != 0 && (i / 64) % 3 != 2;
            uint64_t next_pc = taken ? 0x4a8 : pc + 4;
            if (i % 17 == 0)
                cbp2025_RUNLTS.TrackOtherInst(0x200, 4, true, true, 0x480);
            bool direction = cbp2025_RUNLTS.predict(seq + 1, 0, pc);
            cbp2025_RUNLTS.history_update(seq + 1, 0, pc, 1, direction, taken, next_pc);
            cbp2025_RUNLTS.update(seq + 1, 0, pc, taken, direction, next_pc);
            if (i % 17 == 8)
                cbp2025_RUNLTS.TrackOtherInst(0x4e0, 10, true, true, 0x204);
            std::printf("step %u %u pc=%" PRIu64 " pred=%d truth=%d seed=%" PRIu64 " tick=%d\n",
                        replay, i, pc, int(direction), int(taken), nRUNLTS::Seed, nRUNLTS::TICK);
        }
        cbp2025_RUNLTS.terminate();
    }
}
