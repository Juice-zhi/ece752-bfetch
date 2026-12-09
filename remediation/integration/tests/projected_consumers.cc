// Seed a trained block and exercise *both* simulator lookups. The test stub
// records RBias inputs while holding branch direction and control flow fixed.
#include <cassert>
#include <iostream>
#include <optional>
#include <vector>
#include "spdlog/spdlog.h"
#include "spdlog/fmt/ostr.h"
#include "resource_schedule.h"
#include "stride_prefetcher.h"
#include "bfetch.h"

class ValueSource final : public ProjectedRegisterSource {
    std::optional<ProjectedRegisterValue> observe(const ProjectedRegisterQuery &q) const override
    {
        // The learned block ID equals the originating branch PC in this test.
        if (q.reg != 3 || q.depth != 0 || q.block_pc != 0x1000 || q.walk_id != 1)
            return {};
        return ProjectedRegisterValue{0x4000, 7, 10, ProjectedRegisterOrigin::projection};
    }
};

class BranchConsumer final : public CoreLookahead {
public:
    std::vector<uint64_t> observed;
    bool active = false;
    void begin() override { assert(!active); active = true; }
    bool predict(uint64_t) override { assert(active); return true; }
    void push(uint64_t, bool, bool, bool, uint64_t) override { assert(active); }
    void end() override { assert(active); active = false; }
    void register_inputs(const ProjectedRegisterSource *source, uint64_t id,
                         uint64_t pc, uint64_t depth, uint64_t at) override
    {
        assert(active && at == 10);
        if (source) {
            auto value = source->lookup({id, pc, depth, at, 3});
            assert(value && value->producer_sequence == 7);
            observed.push_back(value->value);
        }
    }
    void set_observer_reg(uint64_t, uint64_t) override { assert(false); }
};

static void exercise(bool branch_input, bool address_input)
{
    BranchConsumer branch;
    ValueSource source;
    BFetch::Config cfg;
    cfg.predictor = LookaheadPredictor::Core;
    cfg.registers = {branch_input ? &source : nullptr, address_input ? &source : nullptr};
    cfg.max_depth = 1;
    cfg.conf_threshold = 0;
    BFetch bf;
    bf.configure(cfg, &branch);
    BranchRecord br{};
    br.pc = 0x1000;
    br.next_pc = br.pc + 8;
    br.cond = br.taken = true;
    br.writes.emplace_back(3, 0xbad);  // inaccessible as a real register source
    bf.btb_update(br.pc, br.next_pc);
    bf.record_write(3, 7, 0x2000, 9);
    bf.bb_key_cur = bf.bb_key(br.pc, br.next_pc);
    bf.learn_load(0x200, 3, 0x2080, 0x2000);
    bf.on_branch_decode({br}, 10);
    assert(!branch.active && !bf.walk);  // delayed address lookup outlives owning walk
    assert(branch.observed == (branch_input ? std::vector<uint64_t>{0x4000}
                                            : std::vector<uint64_t>{}));
    bf.tick(11);
    bf.tick(12);
    Prefetch request;
    assert(bf.issue(request, 12) && request.pc == 0x200);
    assert(request.address == (address_input ? 0x4080 : 0x2080));
    assert(!bf.issue(request, 12));
}

int main()
{
    for (bool branch_input : {false, true})
        for (bool address_input : {false, true})
            exercise(branch_input, address_input);
}
