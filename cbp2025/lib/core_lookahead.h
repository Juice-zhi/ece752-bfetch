#pragma once

#include "projected_registers.h"

// One engine may own one active walk. Begin snapshots mutable histories, loop
// state, lookup scratch and random stream. Each lookup reads trained tables at
// its own modeled cycle. Push advances only the private history on the chosen
// edge. A conditional push must follow that same PC's lookup. End discards the
// context and cannot restore state over intervening architectural activity.
struct CoreLookahead
{
    virtual bool supports_isolated_observation() const { return false; }
    virtual void begin() = 0;
    virtual bool predict(uint64_t pc) = 0;
    virtual void push(uint64_t pc, bool cond, bool indirect, bool taken, uint64_t target) = 0;
    virtual void end() {}
    // A future RBias adapter can consult a causal provider at this step.
    virtual void register_inputs(const ProjectedRegisterSource *, uint64_t /*walk_id*/,
                                 uint64_t /*pc*/, uint64_t /*depth*/, uint64_t /*cycle*/) {}
    // Used only by the explicitly trace-informed shadow observer.
    virtual void set_observer_reg(uint64_t, uint64_t) {}
    virtual ~CoreLookahead() = default;
};

CoreLookahead *get_core_lookahead();
const char *linked_predictor_family();
uint64_t linked_predictor_seed();
