#pragma once

#include <cstdint>
#include <optional>
#include <stdexcept>

// All identifiers refer to the local predicted path. A walk_id is unique until
// its last queued lookup is consumed. No method accepts future trace records.
struct ProjectedRegisterQuery {
    uint64_t walk_id;
    uint64_t block_pc;
    uint64_t depth;
    uint64_t cycle;
    uint64_t reg;
};

enum class ProjectedRegisterOrigin { completed_write, projection };

struct ProjectedRegisterValue {
    uint64_t value;
    uint64_t producer_sequence;  // dynamic identity of the observed source write
    uint64_t available_cycle;    // result of all modeled reads/computation
    ProjectedRegisterOrigin origin;
};

// Implementations are observation-only at lookup. They capture, train and
// advance through their own modeled events. An unavailable value is nullopt.
class ProjectedRegisterSource {
public:
    virtual ~ProjectedRegisterSource() = default;

    std::optional<ProjectedRegisterValue> lookup(const ProjectedRegisterQuery &query) const
    {
        const auto value = observe(query);
        if (value && value->available_cycle > query.cycle)
            throw std::logic_error("projected register result precedes availability");
        return value;
    }

private:
    virtual std::optional<ProjectedRegisterValue> observe(const ProjectedRegisterQuery &query) const = 0;
};

// Either enabled consumer may borrow the same causally fed source. Its owner
// outlives every outstanding walk and delayed address lookup. Both are off in
// the current campaign. Truth-based observer inputs use a separate interface.
struct WalkRegisterInputs {
    const ProjectedRegisterSource *rbias = nullptr;
    const ProjectedRegisterSource *bfetch = nullptr;
};
