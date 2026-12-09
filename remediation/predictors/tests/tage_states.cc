// Logical event orders for unit verification. No cycles or timing assumptions.
#include "cbp2016_tage_sc_l.h"
#include "tage_digest.h"
#include <sstream>
#include <stdexcept>

namespace {
auto& p = cbp2016_tage_sc_l;
constexpr uint64_t loop_pc = 0x345670;
constexpr uint64_t other_pc = 0x5578;

void check(bool cond, const char* label) {
    if (!cond) throw std::runtime_error(label);
}

void aliases() {
    for (int bank = 1; bank <= NHIST; ++bank) {
        check(gtable[bank] == (bank < BORN ? low_banks : high_banks), "physical TAGE bank mapping");
    }
    const auto rows = [](const auto& pointers, const auto& entries) {
        for (size_t i = 0; i < std::size(pointers); ++i)
            check(pointers[i] == entries[i], "GEHL table row mapping");
    };
    rows(GGEHL, GGEHLA); rows(LGEHL, LGEHLA); rows(SGEHL, SGEHLA);
    rows(TGEHL, TGEHLA); rows(PGEHL, PGEHLA);
    rows(IGEHL, IGEHLA); rows(IMGEHL, IMGEHLA);
}

void same(const tage_test::Snapshot& expected, const char* label) {
    aliases();
    const auto got = tage_test::snapshot(p);
    if (expected.history == got.history && expected.tables == got.tables &&
        expected.checkpoints == got.checkpoints && expected.scratch == got.scratch &&
        expected.seed == got.seed) return;
    std::cerr << label << " expected/got history " << expected.history << "/" << got.history
              << " tables " << expected.tables << "/" << got.tables
              << " checkpoints " << expected.checkpoints << "/" << got.checkpoints
              << " scratch " << expected.scratch << "/" << got.scratch
              << " seed " << expected.seed << "/" << got.seed << '\n';
    throw std::runtime_error(label);
}

// Inject a representable state with a valid loop in way zero. Set its direction
// to agree with TAGE so loopupdate must draw a random number on a correct push.
int install_loop(uint64_t pc) {
    TageLookahead w;
    p.lookahead_begin(w);
    p.lookahead_predict(pc, w);
    const uint64_t shifted = pc >> (LOGL - 2);
    const int index = w.scratch.lindex(pc) ^ ((shifted & ((1 << (LOGL - 2)) - 1)) << 2);
    auto& e = p.active_hist.ltable[index];
    e.TAG = (shifted ^ (shifted >> LOOPTAG)) & ((1 << LOOPTAG) - 1);
    e.NbIter = 32;
    e.CurrentIter = 1;
    e.confid = CONFLOOP;
    e.age = 3;
    e.dir = w.scratch.tage_pred;
    p.active_hist.WITHLOOP = 0;
    return index;
}

uint64_t reference_draw(uint64_t seed, uint64_t path, uint64_t cursor) {
    // Equivalent multiply and division in the ring of unsigned 64-bit values.
    uint64_t x = (seed + 1) ^ path;
    x = (x / (1u << 21)) + (x * (1u << 11));
    x ^= cursor;
    return (x / 1024) + (x * (1u << 22));
}

void ownership() {
    p.setup();
    const int index = install_loop(loop_pc);
    p.predict(1, 0, other_pc);
    p.predict(1, 1, other_pc + 4);
    check(p.pred_time_histories.size() == 2, "distinct piece keys");
    const auto before = tage_test::snapshot(p);
    {
        TageLookahead walk, noise;
        p.lookahead_begin(walk);
        p.lookahead_begin(noise);
        same(before, "begin");
        check(tage_test::history_hash(walk.hist) == before.history, "begin copied history");
        const bool prediction = p.lookahead_predict(loop_pc, walk);
        same(before, "private prediction changed architecture");
        check(walk.scratch.LVALID && prediction == walk.scratch.tage_pred, "valid RNG witness");
        // Intervene between predict and push using another context.
        p.lookahead_predict(other_pc, noise);
        p.lookahead_push(other_pc, 1, true, other_pc - 16, noise);
        const auto noise_hash = tage_test::history_hash(noise.hist);
        const uint64_t seed = reference_draw(walk.hist.seed, walk.hist.phist, walk.hist.ptghist);
        p.lookahead_push(loop_pc, 1, prediction, loop_pc - 4, walk);
        check(walk.hist.ltable[index].CurrentIter == 2, "private loop increment");
        check(walk.hist.seed == seed && seed != before.seed, "private draw");
        check(tage_test::history_hash(noise.hist) == noise_hash, "second context changed");
        same(before, "private push changed architecture");
        std::cout << "draw arch=" << p.active_hist.seed << " walk=" << walk.hist.seed
                  << " arch_iter=" << p.active_hist.ltable[index].CurrentIter
                  << " walk_iter=" << walk.hist.ltable[index].CurrentIter << '\n';
        p.lookahead_begin(walk);
        check(tage_test::history_hash(walk.hist) == before.history, "restart dirty walk");
    }
    same(before, "context destruction");

    // Immediate architectural changes after begin must not supply the RNG inputs
    // for this walk. Its own seed, cursor and path evolve across both draws.
    TageLookahead ongoing;
    p.lookahead_begin(ongoing);
    p.TrackOtherInst(0x7740, 2, true, true, 0x1024);
    for (int step = 0; step < 2; ++step) {
        p.lookahead_predict(loop_pc, ongoing);
        check(ongoing.scratch.LVALID && ongoing.scratch.predloop == ongoing.scratch.tage_pred,
              "two consecutive RNG draws reachable");
        const auto expected = reference_draw(ongoing.hist.seed, ongoing.hist.phist, ongoing.hist.ptghist);
        const auto arch = tage_test::snapshot(p);
        p.lookahead_push(loop_pc, 1, ongoing.scratch.predloop, loop_pc - 4, ongoing);
        check(ongoing.hist.seed == expected, "continuous private stream uses private path/cursor");
        same(arch, "interleaved architectural/walk calls");
        std::cout << "continuation " << step << " cursor=" << ongoing.hist.ptghist
                  << " private_seed=" << ongoing.hist.seed << '\n';
    }
}

void paired_histories() {
    p.setup();
    install_loop(loop_pc);
    TageLookahead walk;
    p.lookahead_begin(walk);
    for (int i = 0; i < 25; ++i) {
        const int kind = i % 5 == 1 ? 0 : (i % 5 == 2 ? 2 : 1);
        const auto pc = kind == 1 ? loop_pc : other_pc + 4 * i;
        bool direction = true;
        if (kind == 1) {
            direction = p.predict(i, 0, pc);
            check(direction == p.lookahead_predict(pc, walk), "same history prediction");
        }
        const auto target = direction ? pc - 16 : pc + 4;
        p.lookahead_push(pc, kind, direction, target, walk);
        if (kind == 1) p.history_update(i, 0, pc, kind, direction, direction, target);
        else p.TrackOtherInst(pc, kind, direction, direction, target);
        check(tage_test::history_hash(p.active_hist) == tage_test::history_hash(walk.hist),
              "matched fetch/walk history transition");
    }
    std::cout << "matching directed history steps=25 final=" << tage_test::history_hash(walk.hist) << '\n';
}

// An older loop miss resolves after a younger correct-path conditional has
// already advanced another valid entry. Both resolution orders must retain it.
void recovery(bool younger_first) {
    p.setup();
    const auto old_index = install_loop(loop_pc);
    const auto new_index = install_loop(other_pc);
    check(old_index != new_index, "distinct loop entries");
    const bool a = p.predict(20, 0, loop_pc);
    const bool actual_a = !a;
    p.history_update(20, 0, loop_pc, 1, a, actual_a, actual_a ? loop_pc - 4 : loop_pc + 4);
    const bool b = p.predict(20, 1, other_pc);
    p.history_update(20, 1, other_pc, 1, b, b, b ? other_pc - 4 : other_pc + 4);
    const auto resolve_b = [&] { p.update(20, 1, other_pc, b, b, b ? other_pc - 4 : other_pc + 4); };
    if (younger_first) resolve_b();
    const auto young_before = p.active_hist.ltable[new_index];
    check(young_before.CurrentIter == 2, "younger fetch hit");
    p.update(20, 0, loop_pc, actual_a, a, actual_a ? loop_pc - 4 : loop_pc + 4);
    const auto& young_after = p.active_hist.ltable[new_index];
    tage_test::Hash before, after;
    tage_test::add_loop_entry(before, young_before);
    tage_test::add_loop_entry(after, young_after);
    check(before.value == after.value, "older recovery erased younger loop event");
    check(p.active_hist.ltable[old_index].NbIter == 0, "older wrong loop invalidated");
    if (!younger_first) resolve_b();
    check(p.loop_events.empty() && p.pred_time_histories.empty(), "recovery records drained");
    std::cout << "recovery younger_first=" << younger_first << " restored_older_NbIter=0"
              << " younger_iter=" << young_after.CurrentIter << '\n';
}

// Two branches hit the *same* loop entry. After repairing the older miss,
// replay the younger correct direction against the now-invalidated entry.
void same_entry_replay() {
    p.setup();
    const int index = install_loop(loop_pc);
    const bool a = p.predict(51, 0, loop_pc);
    const bool actual_a = !a;
    p.history_update(51, 0, loop_pc, 1, a, actual_a, actual_a ? loop_pc - 4 : loop_pc + 4);
    const bool b = p.predict(52, 0, loop_pc);
    check(a == b && b == p.active_hist.ltable[index].dir, "two matching loop predictions");
    p.history_update(52, 0, loop_pc, 1, b, b, b ? loop_pc - 4 : loop_pc + 4);
    check(p.active_hist.ltable[index].CurrentIter == 3, "shared entry before recovery");
    p.update(52, 0, loop_pc, b, b, b ? loop_pc - 4 : loop_pc + 4);
    p.update(51, 0, loop_pc, actual_a, a, actual_a ? loop_pc - 4 : loop_pc + 4);
    const auto& e = p.active_hist.ltable[index];
    check(e.CurrentIter == 1 && e.NbIter == 0 && e.confid == 0 && e.age == 0,
          "younger hit failed to replay on repaired alias");
    std::cout << "aliased replay initial_iter=1 fetch_iter=3 resolve_iter=" << e.CurrentIter << '\n';
}

std::vector<uint64_t> trajectory(bool shadow) {
    p.setup();
    std::vector<uint64_t> events;
    for (int i = 0; i < 192; ++i) {
        const uint64_t pc = (i % 11 < 8) ? loop_pc : other_pc + 4 * (i % 7);
        if (shadow) {
            TageLookahead walk;
            p.lookahead_begin(walk);
            const int depths[] = {0, 1, 4, 17, 32};
            for (int d = 0; d < depths[i % 5]; ++d) {
                const auto walk_pc = (d % 3 == 0) ? pc : loop_pc;
                p.lookahead_predict(walk_pc, walk);
                // Predicted path and teacher-forced scoring can both push directions.
                const bool dir = (d % 5 != 0);
                p.lookahead_push(walk_pc, 1, dir, dir ? walk_pc - 8 : walk_pc + 4, walk);
            }
        }
        const bool pred = p.predict(i, 0, pc);
        const bool actual = i % 11 < 7 || i % 5 == 4;
        const auto target = actual ? pc - 8 : pc + 4;
        events.push_back(pred);
        events.push_back(tage_test::snapshot(p).combined());
        p.history_update(i, 0, pc, 1, pred, actual, target);
        events.push_back(tage_test::snapshot(p).combined());
        p.update(i, 0, pc, actual, pred, target);
        events.push_back(tage_test::snapshot(p).combined());
    }
    return events;
}

void run() {
    p.setup();
    const auto cold = tage_test::snapshot(p);
    ownership();
    paired_histories();
    recovery(false);
    recovery(true);
    same_entry_replay();
    const auto control = trajectory(false);
    check(tage_test::snapshot(p).tables != cold.tables, "training exercised");
    const auto observer = trajectory(true);
    check(control == observer, "shadow changed architectural trajectory");
    tage_test::Hash rolling;
    for (auto event : control) rolling.add(event);
    std::cout << "paired trajectory branches=192 observations=" << control.size()
              << " digest=" << rolling.value << '\n';
    // Exercise reset of state that is occasionally unused for this stream.
    GGEHLA[0][1] = 12;
    FirstH = 5;
    WIM[0] = 9;
    p.active_hist.IMHIST[200] = 236;
    p.active_hist.T_slhist[7] = 31;
    p.predict(957, 3, other_pc);
    p.setup();
    same(cold, "dirty reset differs from cold start");
    std::cout << "reset snapshot=" << cold.combined() << '\n';
}
}

int main() {
    try { run(); }
    catch (const std::exception& e) {
        std::cerr << "FAIL " << e.what() << '\n';
        return 1;
    }
    return 0;
}
