#include "my_cond_branch_predictor.cc"

int main() {
    nRUNLTS::RUNLTS predictor;
    const auto& history = predictor.active_hist;
    auto base = reinterpret_cast<uintptr_t>(&predictor);
    auto history_start = reinterpret_cast<uintptr_t>(&history);
    auto history_offset = [history_start](const auto& member) -> size_t {
        return reinterpret_cast<uintptr_t>(&member) - history_start;
    };
    std::printf("\nobject=%zu history=%zu start=%zu forward-in-hist=%zu "
                "callstack-in-hist=%zu call-ptr-in-hist=%zu\n",
                sizeof(predictor), sizeof(history), size_t(history_start - base),
                history_offset(history.fphist), history_offset(history.C_hist),
                history_offset(history.CallStackPtr));
}
