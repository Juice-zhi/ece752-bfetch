// Native v2 campaign entry point. The regular decoder and core drive both CLIs.
#pragma once
#include <cstdint>
#include <istream>
#include <memory>
#include <string>

class uarchsim_t;
class Campaign {
public:
    Campaign(int argc, char **argv); // Validate the request and configure before constructing the model.
    ~Campaign();
    std::istream &trace();
    uint64_t warmup() const;
    uint64_t instructions() const;
    void check_settings(const uarchsim_t &sim);
    void emit(const uarchsim_t &sim, uint64_t decoded_records);
private:
    struct Impl;
    std::unique_ptr<Impl> impl;
};
