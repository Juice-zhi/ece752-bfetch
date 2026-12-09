// Included only in the disposable instrumented simulator, after the predictor header.
#include <cinttypes>
#include <cstdio>

namespace probe {
uint64_t events = 0, scans = 0, seed_changes = 0, state_changes = 0;
uint64_t entered_seed = 0, entered_state = 0;
uint64_t stream = 14695981039346656037ull;

uint64_t seed()
{
#ifdef TRACE_BASELINE
    return Seed;
#else
    return cbp2016_tage_sc_l.active_hist.seed;
#endif
}

uint64_t state()
{
#ifdef TRACE_BASELINE
    // The historical layout predates the canonical field serializer.
    return seed();
#else
    return tage_test::snapshot(cbp2016_tage_sc_l).combined();
#endif
}

// FNV-1a over explicit little-endian 64-bit fields, independent of layout.
void field(uint64_t value)
{
    for (unsigned i = 0; i < 8; ++i) {
        stream = (stream ^ static_cast<uint8_t>(value)) * 1099511628211ull;
        value >>= 8;
    }
}

void checkpoint()
{
    std::fprintf(stderr, "ARCH %" PRIu64 " %016" PRIx64 " %016" PRIx64 " %016" PRIx64 "\n",
                 events, stream, state(), seed());
}

void event(char kind, uint64_t seq, uint8_t piece, uint64_t pc, uint64_t a, uint64_t b, uint64_t c)
{
    ++events;
    field(kind); field(seq); field(piece); field(pc);
    field(a); field(b); field(c);
    field(seed());
    field(cbp2016_tage_sc_l.active_hist.phist);
    field(cbp2016_tage_sc_l.active_hist.ptghist);
    field(cbp2016_tage_sc_l.pred_time_histories.size());
    if (events % 4096 == 0)
        checkpoint();
}

void finish()
{
    checkpoint();
    std::fprintf(stderr, "DECODE calls=%" PRIu64 " seed_changes=%" PRIu64 " sampled_state_changes=%" PRIu64 "\n",
                 scans, seed_changes, state_changes);
}
} // namespace probe

// Bracket the existing on_branch_decode call. Nothing else runs between the two probes.
void integration_probe_decode(bool entry, uint64_t seq, uint64_t pc, uint64_t cycle)
{
    using namespace probe;
    if (entry) {
        ++scans;
        entered_seed = seed();
        if (scans == 1 || scans % 2048 == 0)
            entered_state = state();
        return;
    }
    if (entered_seed != seed()) {
        if (++seed_changes <= 8)
            std::fprintf(stderr, "ESCAPE seq=%" PRIu64 " pc=%" PRIx64 " decode=%" PRIu64
                         " seed=%016" PRIx64 " to=%016" PRIx64 "\n", seq, pc, cycle, entered_seed, seed());
    }
    if ((scans == 1 || scans % 2048 == 0) && entered_state != state())
        ++state_changes;
}
