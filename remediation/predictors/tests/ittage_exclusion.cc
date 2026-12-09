// Diagnostic for disabled indirect predictor; never used by the B-Fetch walk.
#include "ittage.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iterator>
#include <new>

int main(int argc, char** argv) {
    if (argc != 2) return 1;
    const auto fill = std::atoi(argv[1]);
    void* raw = ::operator new(sizeof(IPREDICTOR));
    std::memset(raw, fill, sizeof(IPREDICTOR));
    auto* p = new(raw) IPREDICTOR;
    const auto dirty = std::count_if(std::begin(p->ghist), std::end(p->ghist),
                                     [](uint8_t x) { return x != 0; });
    p->TrackOtherInst(0x1104, 0x10a4);
    const auto target = p->GetPrediction(0x440);
    std::printf("fill %d dirty_ring_bytes %td fold[8] %u lookup[8] %d pred %" PRIu64 "\n",
                fill, dirty, p->ch_i[8].comp, p->GI[8], target);
    for (int i = 0; i < 8; ++i) p->MYRANDOM();
    for (auto table : p->itable) delete[] table;
    p->~IPREDICTOR();
    ::operator delete(raw);
}
