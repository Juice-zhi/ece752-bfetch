// RUNLTS's RBias reads projected register values along a lookahead walk. The projector gets the
// events uarchsim_t feeds it. The digest RUNLTS holds at each depth must be the one of the value
// the register will have when the core reaches that branch, as far as the projector can know it.
#include <cassert>
#include <iostream>
#include "spdlog/spdlog.h"
#include "spdlog/fmt/ostr.h"
#include "predictors/runlts/cond_branch_predictor_interface.cc"

// RBias reads a register only at branches where it trusts that register. The test decides where.
struct Lookahead : RunltsLookahead {
    bool trusted = true;
    bool trusts_register(uint64_t, uint64_t) const override { return trusted; }
    uint64_t reads() const { return reads_completed + reads_projected + reads_unavailable; }
};

// A loop of one block: an instruction adds to a register, then a branch at pc jumps back.
struct Loop {
    uint64_t pc, target, reg;
    uint64_t key() const { return PerBlockDeltaProjector::make_block_key(pc, target); }
};
static constexpr Loop INNER{0x1000, 0x0ff0, 1}, OUTER{0x2000, 0x1ff0, 4};
static constexpr uint64_t STEADY = 2, OTHER = 3, UNAVAILABLE = ~uint64_t{0};

struct Core {
    PerBlockDeltaProjector projector;
    std::array<uint64_t, 66> regs{};
    std::array<bool, 66> valid{};
    uint64_t seq = 100, cycle = 10;

    // Decodes one iteration up to its branch and returns the sequence number of its write.
    uint64_t decode(const Loop &loop)
    {
        projector.on_branch_decode_post(loop.pc, true);   // the branch that led here
        seq += 2;
        cbp2025_RUNLTS.decode_notify(seq, 0, loop.reg);
        projector.on_instr_decode(loop.reg, seq);
        projector.on_branch_decode_pre();
        return seq;
    }
    void execute(const Loop &loop, uint64_t writer, uint64_t value)
    {
        cbp2025_RUNLTS.execute_notify(writer, 0, loop.reg, value);
        projector.record_write(loop.reg, writer, value, cycle);
    }
    void iterate(const Loop &loop, uint64_t step)
    {
        const uint64_t before = regs[loop.reg];
        execute(loop, decode(loop), before + step);
        projector.on_block_commit(loop.key(), loop.reg, before, before + step);
        regs[loop.reg] = before + step;
        valid[loop.reg] = true;
        projector.on_branch_retire(loop.pc, loop.target, regs, valid);
        ++cycle;
    }
};

static uint64_t held(uint64_t reg) { return cbp2025_RUNLTS.lookahead_reg(reg); }
// Whether RUNLTS holds the digest of this value. Leaves what it holds unchanged when it does.
static bool holds(uint64_t reg, uint64_t value)
{
    const uint64_t seen = held(reg);
    cbp2025_RUNLTS.lookahead_set_reg(reg, value);
    return seen == held(reg);
}

// steady: the inner loop adds the same step every time, so its counter can be projected.
// finished: the counter's last writer has executed when the walk starts.
static void exercise(uint64_t step, bool steady, bool finished)
{
    beginCondDirPredictor();
    Lookahead la;
    Core core;
    cbp2025_RUNLTS.decode_notify(1, 0, STEADY);   // written before the loops and executed
    cbp2025_RUNLTS.execute_notify(1, 0, STEADY, 0x77);
    core.regs[INNER.reg] = 0x100000;
    core.regs[OUTER.reg] = 0x200000;
    for (int i = 0; i < 8; ++i) core.iterate(OUTER, 5);
    for (int i = 0; i < 8; ++i) core.iterate(INNER, steady || i % 2 ? step : 2 * step);

    // In flight when the walk starts: one outer iteration, then three inner ones.
    core.decode(OUTER);
    const uint64_t outer = core.regs[OUTER.reg] + 5;
    uint64_t writer = 0;
    for (int i = 0; i < 3; ++i) writer = core.decode(INNER);
    const uint64_t start = core.regs[INNER.reg] + 3 * step;   // the counter at the walk's first branch
    if (finished) core.execute(INNER, writer, start);

    la.begin();
    const uint64_t fixed = held(STEADY), at_start = held(INNER.reg);
    assert(fixed != UNAVAILABLE && held(OTHER) == UNAVAILABLE && held(OUTER.reg) == UNAVAILABLE);
    assert((at_start != UNAVAILABLE) == finished);
    // Without a source every register keeps its value from the start.
    for (uint64_t depth = 0; depth < 4; ++depth) la.register_inputs(nullptr, 1, INNER.pc, depth, core.cycle);
    assert(held(INNER.reg) == at_start && held(STEADY) == fixed && held(OUTER.reg) == UNAVAILABLE);
    la.end();

    la.begin();
    const uint64_t surprise = finished ? 0 : 0x5001;
    for (uint64_t depth = 0; depth < 6; ++depth) {
        // The pending writer completes between depths 2 and 3 with a value no delta foretells.
        // Its result is already queued at depth 2, where the walk must not see it yet.
        if (!finished && depth == 2) core.projector.record_write(INNER.reg, writer, start + surprise, core.cycle + 1);
        if (depth == 3) ++core.cycle;
        la.register_inputs(&core.projector, 2, INNER.pc, depth, core.cycle);
        if (depth == 0) {   // the walk's first branch reads the values from the start
            assert(held(INNER.reg) == at_start && held(OUTER.reg) == UNAVAILABLE);
        } else {
            const uint64_t expected = start + depth * step + (depth >= 3 ? surprise : 0);
            if (steady) {
                assert(holds(INNER.reg, expected));
                assert(!holds(INNER.reg, expected - step));   // one block too few would show
                cbp2025_RUNLTS.lookahead_set_reg(INNER.reg, expected);
            } else {
                assert(held(INNER.reg) == UNAVAILABLE);       // written, and its value unknown
            }
            assert(holds(OUTER.reg, outer));                  // in flight, not written on the path
        }
        assert(held(STEADY) == fixed && held(OTHER) == UNAVAILABLE);
        core.projector.notify_walk_block(2, depth, INNER.key());
    }
    la.end();

    // A register that RBias does not trust is not read. It is read at the first branch that does.
    la.begin();
    la.trusted = false;
    const uint64_t reads = la.reads(), before = held(INNER.reg);
    for (uint64_t depth = 0; depth < 3; ++depth) {
        la.register_inputs(&core.projector, 3, INNER.pc, depth, core.cycle);
        assert(held(INNER.reg) == before);
        core.projector.notify_walk_block(3, depth, INNER.key());
    }
    assert(la.reads() == reads);
    la.trusted = true;
    la.register_inputs(&core.projector, 3, INNER.pc, 3, core.cycle);
    assert(la.reads() == reads + 2);   // the counter and the outer loop's register
    assert(steady ? holds(INNER.reg, start + surprise + 3 * step) : held(INNER.reg) == UNAVAILABLE);
    la.end();

    la.begin();   // a new walk starts again from the registers the core holds
    assert(held(STEADY) == fixed && held(INNER.reg) == at_start && held(OUTER.reg) == UNAVAILABLE);
    la.end();
}

// Cleared inputs make each register the walk may have changed unavailable, even where the projector
// has a value for it. The other registers keep their values from the start.
static void cleared_inputs()
{
    beginCondDirPredictor();
    Lookahead la;
    Core core;
    cbp2025_RUNLTS.decode_notify(1, 0, STEADY);
    cbp2025_RUNLTS.execute_notify(1, 0, STEADY, 0x77);
    core.regs[INNER.reg] = 0x100000;
    core.regs[OUTER.reg] = 0x200000;
    for (int i = 0; i < 8; ++i) core.iterate(OUTER, 5);
    for (int i = 0; i < 8; ++i) core.iterate(INNER, 8);
    core.decode(OUTER);   // in flight when the walks start
    const uint64_t counter = core.regs[INNER.reg], outer = core.regs[OUTER.reg] + 5;
    uint64_t walk = 0;
    for (bool cleared : {true, false, true}) {
        la.set_cleared_inputs(cleared);
        la.begin();
        ++walk;
        const uint64_t fixed = held(STEADY), values = la.reads_completed + la.reads_projected, reads = la.reads();
        for (uint64_t depth = 0; depth < 4; ++depth) {
            la.register_inputs(&core.projector, walk, INNER.pc, depth, core.cycle);
            if (depth == 0) assert(holds(INNER.reg, counter));
            else if (cleared) assert(held(INNER.reg) == UNAVAILABLE && held(OUTER.reg) == UNAVAILABLE);
            else assert(holds(INNER.reg, counter + depth * 8) && holds(OUTER.reg, outer));
            assert(held(STEADY) == fixed && fixed != UNAVAILABLE);
            core.projector.notify_walk_block(walk, depth, INNER.key());
        }
        assert(la.reads() == reads + 6);   // two changed registers at three branches
        assert(la.reads_completed + la.reads_projected == values + (cleared ? 0 : 6));
        la.end();
    }
}

int main()
{
    for (uint64_t step : {3, 8, 24})   // the digest of an integer keeps its 6 low bits
        for (bool steady : {true, false})
            for (bool finished : {true, false}) exercise(step, steady, finished);
    cleared_inputs();
    std::cout << "\nAll projected_rbias tests passed successfully.\n";
}
