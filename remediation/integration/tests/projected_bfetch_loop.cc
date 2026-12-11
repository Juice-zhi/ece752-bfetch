#include <cassert>
#include <iostream>
#include <optional>
#include <vector>
#include <array>
#include "spdlog/spdlog.h"
#include "spdlog/fmt/ostr.h"
#include "resource_schedule.h"
#include "stride_prefetcher.h"
#include "bfetch.h"
#include "projected_registers.h"

class DummyConsumer final : public CoreLookahead {
public:
    bool active = false;
    void begin() override { active = true; }
    bool predict(uint64_t) override { return true; }
    void push(uint64_t, bool, bool, bool, uint64_t) override {}
    void end() override { active = false; }
    void register_inputs(const ProjectedRegisterSource *, uint64_t, uint64_t, uint64_t, uint64_t) override {}
    void set_observer_reg(uint64_t, uint64_t) override {}
};

static void test_directed_loop()
{
    PerBlockDeltaProjector projector;
    std::array<uint64_t, 66> vals{};
    std::array<bool, 66> valid{};
    vals[3] = 0x2000;
    valid[3] = true;
    projector.on_branch_retire(0x1000, 0x1000, vals, valid);

    uint64_t bkey = PerBlockDeltaProjector::make_block_key(0x1000, 0x1000);
    projector.on_block_commit(bkey, 3, 0x2000, 0x2080);
    projector.on_block_commit(bkey, 3, 0x2080, 0x2100);

    DummyConsumer consumer;
    BFetch::Config cfg;
    cfg.predictor = LookaheadPredictor::Core;
    cfg.registers = {nullptr, &projector};
    cfg.max_depth = 3;
    cfg.lookahead_width = 1;
    cfg.conf_threshold = 0;
    BFetch bf;
    bf.configure(cfg, &consumer);

    bf.btb_update(0x1000, 0x1000);
    bf.brtc_update(bkey, 0x1000, true, false);
    bf.record_write(3, 1, 0x2000, 5);
    bf.bb_key_cur = bkey;
    bf.learn_load(0x200, 3, 0x2040, 0x1fc0, 0x2000);
    for (auto &r : bf.mht[bkey % bf.mht.size()].regs) if (r.valid && r.load_pc == 0x200) r.loop_delta = 0x80;

    BranchRecord br{};
    br.pc = 0x1000;
    br.next_pc = 0x1000;
    br.cond = br.taken = true;

    bf.on_branch_decode({br, br, br}, 10);
    bf.tick(11);

    uint64_t expected[3] = {0x2040, 0x20c0, 0x2140};
    for (size_t i = 0; i < 3; ++i) {
        bf.tick(12 + i);
        Prefetch req;
        bool issued = bf.issue(req, 12 + i);
        assert(issued);
        assert(req.pc == 0x200);
        assert(req.address == expected[i]);
    }
}

static void test_unstable_delta_fallback()
{
    PerBlockDeltaProjector projector;
    uint64_t bkey0 = PerBlockDeltaProjector::make_block_key(0x1000, 0x1008);
    uint64_t bkey1 = PerBlockDeltaProjector::make_block_key(0x1008, 0x1010);

    std::array<uint64_t, 66> vals{};
    std::array<bool, 66> valid{};
    vals[3] = 0x2000;
    valid[3] = true;
    projector.on_branch_retire(0x1000, 0x1008, vals, valid);

    projector.on_block_commit(bkey0, 3, 0x2000, 0x2100);
    projector.on_block_commit(bkey0, 3, 0x2100, 0x2200);
    projector.on_block_commit(bkey0, 3, 0x2200, 0x2400);

    projector.notify_walk_block(99, 0, bkey0);
    auto val = projector.lookup({99, 0x1008, 1, 10, 3});
    assert(!val.has_value());

    DummyConsumer consumer;
    BFetch::Config cfg;
    cfg.predictor = LookaheadPredictor::Core;
    cfg.registers = {nullptr, &projector};
    cfg.max_depth = 2;
    cfg.lookahead_width = 1;
    cfg.conf_threshold = 0;
    BFetch bf;
    bf.configure(cfg, &consumer);

    bf.btb_update(0x1000, 0x1008);
    bf.btb_update(0x1008, 0x1010);
    bf.brtc_update(bkey0, 0x1008, true, false);
    bf.record_write(3, 1, 0x2000, 5);
    bf.bb_key_cur = bkey1;
    bf.learn_load(0x200, 3, 0x2040, 0x2000, 0x2000);

    BranchRecord br0{}, br1{};
    br0.pc = 0x1000; br0.next_pc = 0x1008; br0.cond = br0.taken = true;
    br1.pc = 0x1008; br1.next_pc = 0x1010; br1.cond = br1.taken = true;

    bf.on_branch_decode({br0, br1}, 10);
    bf.tick(11);
    bf.tick(12);
    bf.tick(13);
    Prefetch req;
    assert(bf.issue(req, 13));
    assert(req.pc == 0x200);
    assert(req.address == 0x2040);
}

static void test_causality()
{
    PerBlockDeltaProjector proj1, proj2;

    std::array<uint64_t, 66> vals{};
    std::array<bool, 66> valid{};
    vals[3] = 0x100;
    valid[3] = true;
    proj1.on_branch_retire(0x1000, 0x1004, vals, valid);
    proj2.on_branch_retire(0x1000, 0x1004, vals, valid);

    proj1.on_instr_decode(3, 1);
    proj2.on_instr_decode(3, 1);
    proj1.on_branch_decode_pre();
    proj2.on_branch_decode_pre();
    proj1.record_write(3, 1, 0x150, 10);
    proj2.record_write(3, 1, 0x150, 10);
    proj1.notify_walk_block(1, 0, 0x1234);
    proj2.notify_walk_block(1, 0, 0x1234);

    proj2.record_write(3, 2, 0x999, 25);

    ProjectedRegisterQuery q{1, 0x1000, 0, 20, 3};
    auto val1 = proj1.lookup(q);
    auto val2 = proj2.lookup(q);

    assert(val1.has_value());
    assert(val2.has_value());
    assert(val1->value == 0x150);
    assert(val1->producer_sequence == 1);
    assert(val1->available_cycle == 10);
    assert(val1->value == val2->value);
    assert(val1->producer_sequence == val2->producer_sequence);
    assert(val1->available_cycle == val2->available_cycle);
}

static void test_epoch_reset()
{
    PerBlockDeltaProjector projector;
    uint64_t bkey = PerBlockDeltaProjector::make_block_key(0x1000, 0x1000);

    std::array<uint64_t, 66> vals{};
    std::array<bool, 66> valid{};
    vals[3] = 0x500;
    valid[3] = true;
    projector.on_branch_retire(0x1000, 0x1000, vals, valid);

    projector.notify_walk_block(1, 0, bkey);

    ProjectedRegisterQuery q{1, 0x1000, 0, 10, 3};
    auto val_before = projector.lookup(q);
    assert(val_before.has_value());
    assert(val_before->value == 0x500);

    projector.reset();

    auto val_after = projector.lookup(q);
    assert(!val_after.has_value());
}

int main()
{
    test_directed_loop();
    test_unstable_delta_fallback();
    test_causality();
    test_epoch_reset();
    std::cout << "All projected_bfetch_loop tests passed successfully.\n";
}
