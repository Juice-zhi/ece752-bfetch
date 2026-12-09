#include "projected_registers.h"
#include <cassert>

// A retained prediction becomes available two cycles after observing a writer.
class Witness : public ProjectedRegisterSource {
    std::optional<ProjectedRegisterValue> observe(const ProjectedRegisterQuery &query) const override
    {
        if (query.walk_id != 7 || query.block_pc != 0x800 || query.depth != 1 || query.reg != 3)
            return {};
        return ProjectedRegisterValue{0x1008, 98, 12, ProjectedRegisterOrigin::projection};
    }
};

int main()
{
    const WalkRegisterInputs off;
    assert(!off.rbias && !off.bfetch);
    Witness source;
    const WalkRegisterInputs both{&source, &source};
    const WalkRegisterInputs branch_only{&source, nullptr};
    const WalkRegisterInputs address_only{nullptr, &source};
    const ProjectedRegisterQuery point{7, 0x800, 1, 12, 3};
    assert(!branch_only.bfetch && !address_only.rbias);
    auto branch = both.rbias->lookup(point);
    auto address = both.bfetch->lookup(point);
    assert(branch && address && branch->value == 0x1008 && branch->value == address->value);
    assert(branch->producer_sequence == 98 && address->available_cycle == 12);
    assert(!source.lookup({6, 0x800, 1, 12, 3}));
    assert(!source.lookup({7, 0x800, 1, 12, 4}));
    try {
        (void)source.lookup({7, 0x800, 1, 11, 3});
        return 1;
    } catch (const std::logic_error &) {
        return 0;
    }
}
