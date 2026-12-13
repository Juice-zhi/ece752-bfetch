#pragma once

#include <bitset>
#include <cstdint>
#include <optional>
#include <stdexcept>
#include <deque>
#include <array>
#include <map>
#include <list>
#include <unordered_map>
#include <vector>
#include <utility>
#include <algorithm>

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

using RegisterSet = std::bitset<66>;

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

    virtual void notify_walk_block(uint64_t, uint64_t, uint64_t) const {}

    // Registers whose value a walk may have changed since it started: those written by an
    // instruction still in flight when it started, and those its block at `depth` is known to
    // write from earlier executions. Both are empty until the walk's first block is notified.
    virtual void inflight_writes(uint64_t /*walk_id*/, RegisterSet &) const {}
    virtual void block_writes(uint64_t /*walk_id*/, uint64_t /*depth*/, RegisterSet &) const {}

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

class PerBlockDeltaProjector : public ProjectedRegisterSource {
public:
    struct RegWrite {
        uint64_t seq;
        uint64_t value;
        uint64_t ready;
    };

    struct InflightBlock {
        uint64_t key = 0;
        std::vector<std::pair<uint8_t, uint64_t>> writers;
    };

    struct WalkSnapshot {
        std::array<uint64_t, 66> committed_vals{};
        std::array<bool, 66> committed_valid{};
        std::deque<InflightBlock> inflight;
        std::map<uint64_t, uint64_t> walk_blocks;
    };

    static uint64_t make_block_key(uint64_t pc, uint64_t target) {
        uint64_t h = pc * 0x9E3779B97F4A7C15ull ^ (target + 0x632BE59BD9B4E019ull) * 0xC2B2AE3D27D4EB4Full;
        return h ^ (h >> 29);
    }

    void reset() {
        arf_writes = {};
        delta_table.clear();
        walk_snapshots.clear();
        walk_lru.clear();
        walk_lru_map.clear();
        btb.clear();
        inflight_blocks.clear();
        cur_block = {};
        committed_vals = {};
        committed_valid = {};
    }

    void record_write(uint64_t reg, uint64_t seq, uint64_t value, uint64_t ready) {
        if (reg >= 66) return;
        auto &d = arf_writes[reg];
        d.push_back({seq, value, ready});
        if (d.size() > 128) {
            d.pop_front();
        }
    }

    void on_instr_decode(uint64_t reg, uint64_t seq) {
        if (reg < 66 && reg != 65) {
            bool found = false;
            for (auto &w : cur_block.writers) {
                if (w.first == static_cast<uint8_t>(reg)) {
                    w.second = seq;
                    found = true;
                    break;
                }
            }
            if (!found) {
                cur_block.writers.push_back({static_cast<uint8_t>(reg), seq});
            }
        }
    }

    void on_branch_decode_pre() {
        inflight_blocks.push_back(cur_block);
        cur_block = {};
    }

    void on_branch_decode_post(uint64_t pc, bool pred_taken) {
        uint64_t target = pred_taken ? (btb.count(pc) ? btb[pc] : 0) : (pc + 4);
        cur_block.key = target ? make_block_key(pc, target) : 0;
    }

    void on_branch_retire(uint64_t pc, uint64_t actual_target, const std::array<uint64_t, 66> &vals, const std::array<bool, 66> &valid) {
        btb[pc] = actual_target;
        committed_vals = vals;
        committed_valid = valid;
        if (!inflight_blocks.empty()) {
            inflight_blocks.pop_front();
        }
    }

    void on_block_commit(uint64_t block_pc, uint64_t reg, uint64_t entry_val, uint64_t exit_val) {
        if (reg == 65 || reg >= 66) return;
        int64_t delta = static_cast<int64_t>(exit_val - entry_val);
        auto key = std::make_pair(block_pc, reg);
        auto it = delta_table.find(key);
        if (it == delta_table.end()) {
            delta_table[key] = {delta, 1};
        } else {
            if (it->second.delta == delta) {
                if (it->second.confidence < 3) {
                    it->second.confidence++;
                }
            } else {
                if (it->second.confidence > 0) {
                    it->second.confidence--;
                } else {
                    it->second.delta = delta;
                    it->second.confidence = 1;
                }
            }
        }
    }

    void notify_walk_block(uint64_t walk_id, uint64_t depth, uint64_t block_key) const override {
        auto it = walk_snapshots.find(walk_id);
        if (it == walk_snapshots.end()) {
            auto lru_it = walk_lru_map.find(walk_id);
            if (lru_it == walk_lru_map.end()) {
                walk_lru.push_back(walk_id);
                walk_lru_map[walk_id] = std::prev(walk_lru.end());
            } else {
                walk_lru.splice(walk_lru.end(), walk_lru, lru_it->second);
            }
            WalkSnapshot snap;
            if (depth == 0) {
                snap.committed_vals = committed_vals;
                snap.committed_valid = committed_valid;
                snap.inflight = inflight_blocks;
            }
            snap.walk_blocks[depth] = block_key;
            walk_snapshots[walk_id] = snap;
        } else {
            auto lru_it = walk_lru_map.find(walk_id);
            if (lru_it != walk_lru_map.end()) {
                walk_lru.splice(walk_lru.end(), walk_lru, lru_it->second);
            }
            if (depth == 0 && it->second.walk_blocks.find(depth) == it->second.walk_blocks.end()) {
                it->second.committed_vals = committed_vals;
                it->second.committed_valid = committed_valid;
                it->second.inflight = inflight_blocks;
            }
            it->second.walk_blocks[depth] = block_key;
        }

        if (walk_snapshots.size() > 4096) {
            while (walk_snapshots.size() > 2048 && !walk_lru.empty()) {
                uint64_t oldest = walk_lru.front();
                walk_lru.pop_front();
                walk_lru_map.erase(oldest);
                walk_snapshots.erase(oldest);
            }
        }
    }

    void inflight_writes(uint64_t walk_id, RegisterSet &regs) const override {
        const auto snap = walk_snapshots.find(walk_id);
        if (snap == walk_snapshots.end()) return;
        for (const auto &blk : snap->second.inflight)
            for (const auto &w : blk.writers) regs.set(w.first);
    }

    void block_writes(uint64_t walk_id, uint64_t depth, RegisterSet &regs) const override {
        const auto snap = walk_snapshots.find(walk_id);
        if (snap == walk_snapshots.end()) return;
        const auto block = snap->second.walk_blocks.find(depth);
        if (block == snap->second.walk_blocks.end()) return;
        // The delta table holds an entry for every register the block changed when it committed.
        for (auto it = delta_table.lower_bound({block->second, 0});
             it != delta_table.end() && it->first.first == block->second; ++it)
            regs.set(it->first.second);
    }

private:
    std::optional<ProjectedRegisterValue> observe(const ProjectedRegisterQuery &query) const override {
        if (query.reg == 65) {
            return ProjectedRegisterValue{0, 0, query.cycle, ProjectedRegisterOrigin::projection};
        }
        if (query.reg >= 66) {
            return std::nullopt;
        }

        auto snap_it = walk_snapshots.find(query.walk_id);
        if (snap_it == walk_snapshots.end()) {
            return std::nullopt;
        }
        const auto &snap = snap_it->second;

        uint64_t base_val = 0;
        uint64_t prod_seq = 0;
        uint64_t avail = 0;
        size_t inflight_start_idx = 0;
        bool found_inflight_anchor = false;

        // Scan snap.inflight from back to front
        for (int i = static_cast<int>(snap.inflight.size()) - 1; i >= 0; --i) {
            const auto &blk = snap.inflight[i];
            uint64_t writer_seq = 0;
            bool wrote = false;
            for (const auto &w : blk.writers) {
                if (w.first == static_cast<uint8_t>(query.reg)) {
                    writer_seq = w.second;
                    wrote = true;
                    break;
                }
            }
            if (wrote) {
                const auto &writes = arf_writes[query.reg];
                auto w_it = std::find_if(writes.begin(), writes.end(), [writer_seq](const RegWrite &rw) {
                    return rw.seq == writer_seq;
                });
                if (w_it != writes.end() && w_it->ready <= query.cycle) {
                    base_val = w_it->value;
                    prod_seq = w_it->seq;
                    avail = w_it->ready;
                    inflight_start_idx = static_cast<size_t>(i + 1);
                    found_inflight_anchor = true;
                    break;
                }
            }
        }

        if (!found_inflight_anchor) {
            if (!snap.committed_valid[query.reg]) {
                return std::nullopt;
            }
            base_val = snap.committed_vals[query.reg];
            prod_seq = 0;
            avail = 0;
            inflight_start_idx = 0;
        }

        int64_t total_delta = 0;

        // Project remaining in-flight blocks
        for (size_t i = inflight_start_idx; i < snap.inflight.size(); ++i) {
            const auto &blk = snap.inflight[i];
            bool wrote = false;
            for (const auto &w : blk.writers) {
                if (w.first == static_cast<uint8_t>(query.reg)) {
                    wrote = true;
                    break;
                }
            }
            if (!wrote) continue;

            if (blk.key == 0) {
                return std::nullopt;
            }
            auto delta_it = delta_table.find({blk.key, query.reg});
            if (delta_it == delta_table.end() || delta_it->second.confidence < 2) {
                return std::nullopt;
            }
            total_delta += delta_it->second.delta;
        }

        // Project walk blocks d = 0 .. query.depth - 1
        for (uint64_t d = 0; d < query.depth; ++d) {
            auto block_it = snap.walk_blocks.find(d);
            if (block_it == snap.walk_blocks.end()) {
                return std::nullopt;
            }
            uint64_t block_key = block_it->second;

            auto delta_it = delta_table.find({block_key, query.reg});
            if (delta_it != delta_table.end()) {
                if (delta_it->second.confidence < 2) {
                    return std::nullopt;
    }
                total_delta += delta_it->second.delta;
            }
        }

        uint64_t final_value = static_cast<uint64_t>(static_cast<int64_t>(base_val) + total_delta);
        ProjectedRegisterOrigin origin = (total_delta != 0) ? ProjectedRegisterOrigin::projection : ProjectedRegisterOrigin::completed_write;

        return ProjectedRegisterValue{
            final_value,
            prod_seq,
            avail,
            origin
        };
    }

    struct DeltaEntry {
        int64_t delta;
        uint8_t confidence;
    };

    std::array<std::deque<RegWrite>, 66> arf_writes;
    std::map<std::pair<uint64_t, uint64_t>, DeltaEntry> delta_table;

    std::array<uint64_t, 66> committed_vals{};
    std::array<bool, 66> committed_valid{};
    std::unordered_map<uint64_t, uint64_t> btb;
    std::deque<InflightBlock> inflight_blocks;
    InflightBlock cur_block{};

    mutable std::map<uint64_t, WalkSnapshot> walk_snapshots;
    mutable std::list<uint64_t> walk_lru;
    mutable std::map<uint64_t, std::list<uint64_t>::iterator> walk_lru_map;
};

// Either enabled consumer may borrow the same causally fed source. Its owner
// outlives every outstanding walk and delayed address lookup. Both are off in
// the current campaign. Truth-based observer inputs use a separate interface.
struct WalkRegisterInputs {
    const ProjectedRegisterSource *rbias = nullptr;
    const ProjectedRegisterSource *bfetch = nullptr;
    bool rbias_cleared = false;   // for the run report, the core predictor applies the rule
};
