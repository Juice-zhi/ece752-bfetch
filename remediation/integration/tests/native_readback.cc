// White-box fault injection in the two production configuration functions.
// No attestation or successful run report is synthesized by this component test.
#include "campaign.cc"

int main() {
    J requested{{"prefetch","bfetch"},{"predictor","tournament"},{"retry_period",64},
                {"retry_phase",7},{"alu_lanes",4},{"memory_cycles_per_block",12}};
    auto expected = configure(requested, 200, J::array({"oracle","tage-sc-l","tournament"}));
    // A failed resource constructor/configuration handoff is invisible if the
    // reporter consults the restored parser globals or simply echoes the request.
    NUM_ALU_LANES = 3;
    BFETCH_PROBE_PHASE = 5;
    MEM_CYCLES_PER_BLOCK = 9;
    uarchsim_t simulator(true);
    NUM_ALU_LANES = 4;
    BFETCH_PROBE_PHASE = 7;
    MEM_CYCLES_PER_BLOCK = 12;
    beginCondDirPredictor();
    auto observed = readback(simulator, 0, 200);
    int discrepancies = 0;
    for (const auto &entry : expected.items()) {
        if (canonical(entry.value()) != canonical(observed.at(entry.key()))) {
            ++discrepancies;
            std::cout << entry.key() << " declared=" << entry.value()
                      << " instantiated=" << observed.at(entry.key()) << '\n';
        }
    }
    if (discrepancies != 3 || observed.at("alu_lanes") != 3 ||
        observed.at("retry_phase") != 5 || observed.at("memory_cycles_per_block") != 9) return 1;
    // Reconstruct on the restored knobs. Both instances have the genuine reset seed.
    uarchsim_t control(true);
    beginCondDirPredictor();
    if (canonical(readback(control, 0, 200)) != canonical(expected) ||
        linked_predictor_seed() != 0) return 2;
    std::cout << "restored construction: all " << expected.size()
              << " fields match; initialized seed=" << linked_predictor_seed() << '\n';
}
