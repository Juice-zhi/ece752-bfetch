// Independent bit-history reference. Recompute each fold from the complete
// chronological history, including after the predictor's 4096-slot ring wraps.
#include "cbp2016_tage_sc_l.h"
#include "tage_digest.h"
#include <stdexcept>

struct Reference {
    std::vector<uint8_t> bits;
    uint64_t path = 0;
    uint64_t backward = 0;
    std::array<uint64_t, NLOCAL> primary{};
    std::array<uint64_t, NSECLOCAL> second{};
    std::array<uint64_t, NTLOCAL> third{};

    Reference() { second.fill(3); } // CBP cold initialization of the second local component.

    void push(uint64_t pc, int type, bool taken) {
        if (type == 1) {
            // The stimulus gives every taken conditional a backward target.
            backward = backward * 2 + taken;
            auto& a = primary[(pc ^ (pc >> 2)) % NLOCAL];
            auto& b = second[(pc ^ (pc >> 5)) % NSECLOCAL];
            auto& c = third[(pc ^ (pc >> LOGTNB)) % NTLOCAL];
            a = a * 2 + taken;
            b = (b * 2 + taken) ^ (pc % 16);
            c = c * 2 + taken;
        }
        const uint64_t data = pc ^ (pc / 4) ^ unsigned(taken);
        const uint64_t path_bits = pc ^ (pc / 4) ^ (pc / 16);
        for (int j = 0; j < (type == 2 ? 3 : 2); ++j) {
            bits.push_back((data >> j) & 1);
            path = ((path * 2) ^ ((path_bits >> j) % 128)) % (1UL << PHISTWIDTH);
        }
    }

    unsigned fold(int length, int width) const {
        unsigned result = 0;
        size_t count = std::min(bits.size(), size_t(length));
        for (size_t age = 0; age < count; ++age)
            result ^= unsigned(bits[bits.size() - 1 - age]) << (age % width);
        return result;
    }

    void compare(const cbp_hist_t& h, uint64_t start) const {
        if (h.ptghist != start - bits.size() || h.GHIST != backward || h.phist != path ||
            h.L_shist != primary || h.S_slhist != second || h.T_slhist != third)
            throw std::runtime_error("cursor/path/global/local history");
        for (size_t age = 0; age < h.ghist.size(); ++age) {
            const uint8_t bit = age < bits.size() ? bits[bits.size() - 1 - age] : 0;
            if (h.ghist[(h.ptghist + age) % h.ghist.size()] != bit)
                throw std::runtime_error("circular history");
        }
        for (const auto* bank : {&h.ch_i, &h.ch_t[0], &h.ch_t[1]}) {
            for (size_t i = 1; i < bank->size(); ++i) {
                const auto& item = (*bank)[i];
                if (item.comp != fold(item.OLENGTH, item.CLENGTH))
                    throw std::runtime_error("fold differs from full chronological history");
            }
        }
    }
};

int main() {
    auto& p = cbp2016_tage_sc_l;
    p.setup();
    TageLookahead w;
    p.lookahead_begin(w);
    // A full ring multiple has the same physical origin as zero. The second
    // subtract crosses the old signed-int minimum immediately in this scenario.
    constexpr uint64_t start = UINT64_MAX - uint64_t(INT32_MAX);
    w.hist.ptghist = start;
    Reference reference;
    uint64_t stimulus = 0x0bab5eed;
    for (int i = 0; i < 4500; ++i) {
        stimulus = stimulus * 6364136223846793005ULL + 1;
        const uint64_t pc = UINT64_C(0xabcdef0000000000) | ((stimulus >> 19) & 0xfffffffc);
        const int type = i % 5 < 3 ? 1 : (i % 5 == 3 ? 2 : 0);
        const bool dir = type != 1 || (stimulus >> 63);
        if (type == 1) p.lookahead_predict(pc, w);
        p.lookahead_push(pc, type, dir, dir ? pc - 20 : pc + 4, w);
        reference.push(pc, type, dir);
        if (i % 113 == 0 || i == 4499) reference.compare(w.hist, start);
    }
    std::cout << "branches=4500 history_bits=" << reference.bits.size()
              << " comparisons=41 folds_per_comparison=" << 3 * NHIST
              << " history=" << tage_test::history_hash(w.hist) << '\n';
}
