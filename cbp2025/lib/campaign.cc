#include "campaign.h"
#include "campaign_stream.h"
#include "../third_party/nlohmann/json.hpp"
#include "cbp.h"
#include "trace_reader.h"
#include "fifo.h"
#include "cache.h"
#include "bp.h"
#include "resource_schedule.h"
#include "uarchsim.h"
#include "parameters.h"
#include "predictor_policy.h"

#include <sys/auxv.h>
#include <unistd.h>
#include <set>

namespace {
using J = nlohmann::json;
using campaign_io::require;
constexpr auto version = "bfetch-report-v2";

std::string canonical(const J &j) {
    return j.dump(-1, ' ', true);
}
J read_run(const char *path) {
    std::ifstream file(path, std::ios::binary);
    require(file.is_open(), "cannot open manifest");
    std::string raw(1024 * 1024 + 1, '\0');
    file.read(raw.data(), raw.size());
    require(file.eof() && !file.bad(), "unreadable manifest or exceeds one MiB");
    raw.resize(file.gcount());
    std::vector<std::set<std::string>> object_keys;
    auto check = [&](int depth, J::parse_event_t event, J &value) {
        require(depth < 32, "manifest nesting exceeds limit");
        if (event == J::parse_event_t::object_start) object_keys.emplace_back();
        if (event == J::parse_event_t::object_end) object_keys.pop_back();
        if (event == J::parse_event_t::key)
            require(object_keys.back().insert(value.get<std::string>()).second, "duplicate JSON key");
        if (event == J::parse_event_t::value)
            require(!value.is_null() && !value.is_number_float() &&
                    (!value.is_number_integer() || value.is_number_unsigned()), "invalid JSON scalar");
        return true;
    };
    return J::parse(raw, check);
}
void fields(const J &j, std::initializer_list<const char *> names) {
    require(j.is_object() && j.size() == names.size(), "unexpected object members");
    for (auto name : names) require(j.contains(name), std::string("missing ") + name);
}
uint64_t number(const J &j, uint64_t lo = 0, uint64_t hi = UINT64_MAX) {
    require(j.is_number_integer() && !j.is_boolean() &&
            (j.is_number_unsigned() || j.get<int64_t>() >= 0), "expected unsigned integer");
    auto n = j.get<uint64_t>();
    require(lo <= n && n <= hi, "integer outside supported range");
    return n;
}
bool nonempty(const J &j) { return j.is_string() && !j.get_ref<const std::string &>().empty(); }
bool hex(const J &j, size_t n) {
    return j.is_string() && j.get_ref<const std::string &>().size() == n &&
        j.get_ref<const std::string &>().find_first_not_of("0123456789abcdef") == std::string::npos;
}
bool trace_name(const std::string &s) {
    size_t slash = s.find('/');
    if (slash == std::string::npos || slash == 0 || s.size() <= slash + 4 ||
        s.compare(s.size() - 3, 3, ".gz") != 0) return false;
    auto token = [](std::string_view part) {
        return part.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")
               == std::string_view::npos;
    };
    return token(std::string_view(s).substr(0, slash)) &&
           token(std::string_view(s).substr(slash+1, s.size()-slash-4));
}
void build(const J &b, const campaign_io::Identity &binary, bool architecture) {
#if !defined(__x86_64__) || !defined(__linux__)
    throw std::runtime_error("native campaign requires Linux x86-64");
#endif
    fields(b, {"source_revision","source_tree","clean","sha256","bytes","recipe","toolchain",
               "dependencies","target","linkage","capabilities","core_family","gate_evidence"});
    require(b.at("core_family") == linked_predictor_family() &&
            b.at("core_family") == "tage-sc-l", "unverified linked family");
    require(b.at("clean") == true && b.at("linkage") == "static-elf" && getauxval(AT_BASE) == 0 &&
            b.at("target") == "linux-x86_64", "requires clean static Linux x86-64 build");
    require(hex(b.at("source_revision"), 40) && hex(b.at("source_tree"), 40), "invalid source identity");
    require(b.at("sha256") == binary.sha256 && number(b.at("bytes"),1) == binary.bytes,
            "running executable differs from build attestation");
    for (auto k : {"dependencies","toolchain"}) {
        const auto &map = b.at(k);
        require(map.is_object() && !map.empty(), std::string("invalid ") + k);
        for (const auto &entry : map) require(nonempty(entry), "empty build entry");
    }
    const auto &recipe = b.at("recipe");
    require(recipe.is_array() && !recipe.empty() &&
            std::all_of(recipe.begin(), recipe.end(), nonempty), "invalid build recipe");
    const auto &cap = b.at("capabilities");
    require(cap.is_array() && !cap.empty() && std::is_sorted(cap.begin(),cap.end()) &&
            std::adjacent_find(cap.begin(),cap.end()) == cap.end(), "invalid capabilities");
    for (const auto &x : cap) require(x == "oracle" || x == "tournament" || x == "tage-sc-l",
                                      "unsupported predictor capability");
    const auto &gates = b.at("gate_evidence");
    require(gates.is_object(), "invalid evidence");
    for (const auto &x : gates) require(hex(x,64), "invalid evidence digest");
    if (architecture) {
        for (auto k : {"simulator","report","core:tage-sc-l"}) require(gates.contains(k), "missing review");
        for (const auto &x : cap) require(gates.contains(x.get<std::string>()), "missing predictor review");
    }
}

const J caches = {
    {"icache",{{"bytes",131072},{"ways",8},{"block_bytes",64}}},
    {"l1",{{"bytes",131072},{"ways",8},{"block_bytes",64},{"latency_cycles",3}}},
    {"l2",{{"bytes",4194304},{"ways",8},{"block_bytes",64},{"latency_cycles",12}}},
    {"llc",{{"bytes",33554432},{"ways",16},{"block_bytes",128},{"latency_cycles",50}}}
};
// Direct runtime knobs without separate configuration storage in the model.
J runtime_fields() {
    return {{"window_size",WINDOW_SIZE},{"fetch_width",FETCH_WIDTH},
        {"pipeline_fill_latency",PIPELINE_FILL_LATENCY},{"fetch_max_branches",FETCH_NUM_BRANCH},
        {"fetch_stop_at_indirect",FETCH_STOP_AT_INDIRECT},{"fetch_stop_at_taken",FETCH_STOP_AT_TAKEN},
        {"fetch_model_icache",FETCH_MODEL_ICACHE},{"perfect_indirect_predictor",PERFECT_INDIRECT_PRED},
        {"perfect_cache",PERFECT_CACHE},{"write_allocate",WRITE_ALLOCATE},
        {"main_memory_latency",MAIN_MEMORY_LATENCY},{"default_exec_latency",DEFAULT_EXEC_LATENCY},
        {"fp_exec_latency",FP_EXEC_LATENCY},{"slow_alu_exec_latency",SLOW_ALU_EXEC_LATENCY},
        {"dispatch_queue_latency",DQ_LATENCY},{"vp_enable",VP_ENABLE},{"vp_perfect",VP_PERFECT},
        {"vp_track",VP_TRACK},{"misp_reduction_percent",MISP_REDUCTION_PERC},
        {"epoch_size_instructions",EPOCH_SIZE_INSTS},{"print_epochs",PRINT_PER_EPOCH_STATS},
        {"log_level",LOG_LEVEL},{"log_start_cycle",LOG_START_CYCLE},{"log_end_cycle",LOG_END_CYCLE}};
}
void geometry(const J &j, const std::string &key, uint64_t &size, uint64_t &ways,
              uint64_t &line, uint64_t *latency) {
    if (latency) fields(j, {"bytes","ways","block_bytes","latency_cycles"});
    else fields(j, {"bytes","ways","block_bytes"});
    auto power = [](const J &v) {
        auto n = number(v, 1, 1U << 30);
        require((n & (n - 1)) == 0, "cache dimension must be a power of two");
        return n;
    };
    size = power(j.at("bytes"));
    ways = power(j.at("ways"));
    line = power(j.at("block_bytes"));
    require(ways <= size / line && line == caches.at(key).at("block_bytes"),
            "unsupported cache geometry");
    if (latency) *latency = number(j.at("latency_cycles"), 1, 1U << 30);
}
J configure(const J &request, uint64_t total, const J &cap) {
    J params = {{"retry_phase",0},{"core_branch_predictor","perfect"},{"seed",0},
        {"memory_cycles_per_block",0},{"warmup","none"},{"window_size",1024},
        {"fetch_width",16},{"ldst_lanes",8},{"alu_lanes",16},{"bfetch_width",4},
        {"brtc_entries",4096},{"mht_entries",2048},{"pipeline_fill_latency",10},
        {"memory_disambiguation","ideal_disjoint"},{"core_history_policy","resolved-prefix"},
        {"bfetch_training_policy","retirement"}};
    params.update(caches);
    require(request.is_object(), "expected requested parameters");
    for (auto k : {"prefetch","predictor","retry_period"}) params[k] = request.at(k);
    for (const auto &entry : request.items()) require(params.contains(entry.key()),
                                                       "unknown request " + entry.key());
    params.update(request);
    const auto &pf = params.at("prefetch");
    const auto &pred = params.at("predictor");
    const auto &core = params.at("core_branch_predictor");
    require(pf == "bfetch" || pf == "stride" || pf == "none", "unknown prefetcher");
    BFETCH_ENABLE = pf == "bfetch";
    PREFETCHER_ENABLE = pf == "stride";
    BFETCH_PROBE_PERIOD = number(params.at("retry_period"));
    BFETCH_PROBE_PHASE = number(params.at("retry_phase"), 0,
                                 BFETCH_PROBE_PERIOD ? BFETCH_PROBE_PERIOD - 1 : 0);
    if (BFETCH_ENABLE) require(std::find(cap.begin(),cap.end(),pred) != cap.end(), "unsupported lookahead");
    else require(pred == "none" && BFETCH_PROBE_PERIOD == 0, "invalid disabled B-Fetch configuration");
    BFETCH_PRED = pred == "tage-sc-l" ? 2 : pred == "tournament" ? 1 : 0;
    require(core == "perfect" || core == linked_predictor_family(), "unsupported core");
    PERFECT_BRANCH_PRED = core == "perfect";
    number(params.at("seed"),0,0);
    MEM_CYCLES_PER_BLOCK = number(params.at("memory_cycles_per_block"),0,65535);
    auto small = [&](const char *k) { return number(params.at(k),1,65536); };
    WINDOW_SIZE = small("window_size");
    FETCH_WIDTH = small("fetch_width");
    NUM_LDST_LANES = small("ldst_lanes");
    NUM_ALU_LANES = small("alu_lanes");
    BFETCH_LA_WIDTH = small("bfetch_width");
    BFETCH_BRTC_ENTRIES = small("brtc_entries");
    BFETCH_MHT_ENTRIES = small("mht_entries");
    for (auto n : {BFETCH_BRTC_ENTRIES,BFETCH_MHT_ENTRIES})
        require((n & (n - 1)) == 0,"B-Fetch table size must be power of two");
    PIPELINE_FILL_LATENCY = small("pipeline_fill_latency");
    geometry(params.at("icache"),"icache",IC_SIZE,IC_ASSOC,IC_BLOCKSIZE,nullptr);
    geometry(params.at("l1"),"l1",L1_SIZE,L1_ASSOC,L1_BLOCKSIZE,&L1_LATENCY);
    geometry(params.at("l2"),"l2",L2_SIZE,L2_ASSOC,L2_BLOCKSIZE,&L2_LATENCY);
    geometry(params.at("llc"),"llc",L3_SIZE,L3_ASSOC,L3_BLOCKSIZE,&L3_LATENCY);
    auto memory = parse_memory_disambiguation(params.at("memory_disambiguation").get<std::string>());
    require(memory.has_value(),"unknown disambiguation");
    MEMORY_DISAMBIGUATION = *memory;
    CORE_HISTORY_POLICY = core_history_policy(params.at("core_history_policy").get<std::string>());
    BFETCH_TRAINING_POLICY = bfetch_training_policy(params.at("bfetch_training_policy").get<std::string>());
    validate_predictor_policies(CORE_HISTORY_POLICY, BFETCH_ENABLE, BFETCH_PRED == 2, BFETCH_SHADOW != 0);
    const auto &warmup = params.at("warmup");
    uint64_t start = warmup == "none" ? 0 : warmup == "half" ? total / 2 : number(warmup,1,total-1);
    params.erase("warmup");
    params["warmup_instructions"] = start;
    params["measurement_instructions"] = total - start;
    // Independent fixed defaults. Component readback below also detects drift in
    // defaults if the planner supplied a sealed configuration from another build.
    params.update(runtime_fields());
    params.update(J{{"compiled_core_family",linked_predictor_family()},
        {"l1_prefetch_fill_lru",false},{"llc_prefetch_fill_lru",false},{"bfetch_depth",32},
        {"bfetch_confidence_percent",75},{"bfetch_filter",true},{"bfetch_filter_init",2},
        {"bfetch_filter_threshold",3},{"shadow_mode",0}});
    return params;
}
J readback(const uarchsim_t &sim, uint64_t warm, uint64_t measured) {
    J result = runtime_fields();
    const auto &cfg = sim.bfetch_configuration();
    const std::string pf = sim.prefetch_mode();
    const auto family = linked_predictor_family();
    const auto pred = cfg.predictor == LookaheadPredictor::Core ? family :
                      cfg.predictor == LookaheadPredictor::Tournament ? "tournament" : "oracle";
    result.update(J{{"prefetch",pf},{"predictor",pf == "bfetch" ? pred : "none"},
        {"retry_period",cfg.probe_period},{"retry_phase",cfg.probe_phase},
        {"core_branch_predictor",sim.perfect_core_prediction() ? "perfect" : family},
        {"seed",linked_predictor_seed()},{"memory_cycles_per_block",sim.bandwidth_period()},
        {"warmup_instructions",warm},{"measurement_instructions",measured},
        {"ldst_lanes",sim.ldst_width()},{"alu_lanes",sim.alu_width()},
        {"bfetch_width",cfg.lookahead_width},{"brtc_entries",cfg.brtc_entries},{"mht_entries",cfg.mht_entries},
        {"memory_disambiguation",std::string(sim.memory_disambiguation())},
        {"core_history_policy",std::string(sim.core_history_policy())},
        {"bfetch_training_policy",std::string(sim.bfetch_training_policy())},
        {"compiled_core_family",family},{"l1_prefetch_fill_lru",sim.l1_prefetch_lru()},
        {"llc_prefetch_fill_lru",sim.llc_prefetch_lru()},{"bfetch_depth",cfg.max_depth},
        {"bfetch_confidence_percent",static_cast<uint64_t>(cfg.conf_threshold * 100)},
        {"bfetch_filter",cfg.per_load_filter},{"bfetch_filter_init",cfg.filter_init},
        {"bfetch_filter_threshold",cfg.filter_threshold},{"shadow_mode",cfg.shadow}});
    result.update(J(sim.cache_geometry()));
    return result;
}

const J sample = {
    {"b0f1389085ff737b813b58e03950e45060df29e58cf1433b07f9556800edd810", "int/sample_int_trace.gz"},
    {"2bb41fdbd05e67c4f2cc40edfab9a963d2d1c101b4492e7771bb5cc085d2ce2c", "fp/sample_fp_trace.gz"}
};
} // namespace

struct Campaign::Impl {
    J run, actual_argv;
    campaign_io::Identity binary;
    std::string name;
    std::unique_ptr<campaign_io::TraceBuffer> buffer;
    std::unique_ptr<std::istream> trace;
    std::unique_ptr<FILE, decltype(&fclose)> report{nullptr, fclose};
    uint64_t total = 0, warm = 0;
};
Campaign::~Campaign() = default;
Campaign::Campaign(int argc, char **argv) : impl(std::make_unique<Impl>()) {
    auto &p = *impl;
    p.actual_argv = std::vector<std::string>(argv, argv + argc);
    require(p.actual_argv == J::array({"./simulator","--campaign-input","run.json","trace.gz"}),
            "expected ./simulator --campaign-input run.json trace.gz");
    p.run = read_run(argv[2]);
    auto &r = p.run;
    fields(r, {"run_id","purpose","build","trace","requested","effective","argv","report_schema"});
    require(r.at("argv") == p.actual_argv && r.at("report_schema") == version, "command/schema mismatch");
    auto without_id = r;
    without_id.erase("run_id");
    auto bytes = canonical(without_id);
    campaign_io::Hash hash;
    hash.add(bytes.data(),bytes.size());
    require(r.at("run_id") == hash.finish(), "run identity mismatch");
    const bool local = r.at("purpose") == "validation";
    require(local || r.at("purpose") == "architecture", "unsupported native purpose");
    std::ifstream image("/proc/self/exe", std::ios::binary);
    require(image.is_open(), "could not open running image");
    p.binary = campaign_io::identify(image);
    build(r.at("build"), p.binary, !local);

    const auto &t = r.at("trace");
    fields(t, {"sha256","bytes","instructions","name"});
    require(hex(t.at("sha256"),64) && nonempty(t.at("name")), "invalid trace identity");
    p.total = number(t.at("instructions"),1);
    p.name = t.at("name").get<std::string>();
    require(trace_name(p.name), "invalid trace name");
    p.buffer = std::make_unique<campaign_io::TraceBuffer>(argv[3]);
    const auto &id = p.buffer->identity;
    require(id.bytes == number(t.at("bytes"),1) && t.at("sha256") == id.sha256, "opened trace identity mismatch");
    if (local || sample.contains(id.sha256)) {
        require(sample.contains(id.sha256) && sample.at(id.sha256) == p.name, "unregistered bundled trace");
        const uint64_t expected = p.name.rfind("int/",0) == 0 ? 997301 : 997741;
        require(p.total == expected, "sample count mismatch");
    }
    auto expanded = configure(r.at("requested"), p.total, r.at("build").at("capabilities"));
    require(canonical(expanded) == canonical(r.at("effective")), "requested and sealed effective config disagree");
    p.warm = number(expanded.at("warmup_instructions"));
    p.trace = std::make_unique<std::istream>(p.buffer.get());
    p.trace->exceptions(std::ios::badbit);

    // Legacy predictor and decoder diagnostics can use stdio or iostreams.
    // Preserve the original stdout exclusively for a complete successful report.
    int fd = dup(STDOUT_FILENO);
    require(fd >= 0, "cannot preserve report stream");
    p.report.reset(fdopen(fd,"wb"));
    require(p.report && fflush(stdout) == 0 && dup2(STDERR_FILENO, STDOUT_FILENO) >= 0,
            "cannot isolate diagnostics");
}
std::istream &Campaign::trace() { return *impl->trace; }
uint64_t Campaign::warmup() const { return impl->warm; }
uint64_t Campaign::instructions() const { return impl->total; }
void Campaign::check_settings(const uarchsim_t &sim) {
    const auto settings = readback(sim, warmup(), instructions() - warmup());
    require(canonical(settings) == canonical(impl->run.at("effective")), "instantiated configuration mismatch");
}
void Campaign::emit(const uarchsim_t &sim, uint64_t records) {
    const auto &p = *impl;
    require(p.buffer->verified() && records == p.total &&
            sim.retired_macroinstructions() == records, "incomplete decode or retirement");
    J window = sim.measurement_window();
    require(number(window.at("start_instruction")) == p.warm && number(window.at("end_instruction")) == records &&
            number(window.at("start_cycle")) < number(window.at("end_cycle")), "invalid measured interval");
    auto effective = readback(sim, number(window.at("start_instruction")),
                              number(window.at("end_instruction")) - number(window.at("start_instruction")));
    require(canonical(effective) == canonical(p.run.at("effective")), "final configuration mismatch");
    window["kind"] = "retired-macroinstructions";
    const auto &id = p.buffer->identity;
    J report = {{"schema",version},{"purpose",p.run.at("purpose")},{"run_id",p.run.at("run_id")},
        {"argv",p.actual_argv},{"binary_sha256",p.binary.sha256},{"effective",effective},
        {"trace",{{"name",p.name},{"bytes",id.bytes},{"sha256",id.sha256},{"instructions",records}}},
        {"termination",{{"reason","clean-eof"},{"decoded_records",records},
                        {"retired_instructions",sim.retired_macroinstructions()}}},
        {"window",window},{"metrics",sim.measured_metrics()}};
    auto json = canonical(report) + "\n";
    require(json.size() <= 1024*1024 &&
            fwrite(json.data(),1,json.size(),p.report.get()) == json.size() && fflush(p.report.get()) == 0,
            "failed to write report");
}
