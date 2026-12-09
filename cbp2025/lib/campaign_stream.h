// Stream exactly the compressed bytes whose identities are reported. Strict gzip
// decoding rejects uncompressed files, trailing garbage, failed CRCs and short trailers.
#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <memory>
#include <stdexcept>
#include <streambuf>
#include <string>
#include <openssl/evp.h>
#include <zlib.h>

namespace campaign_io {
inline void require(bool ok, const std::string &why) {
    if (!ok) throw std::runtime_error(why);
}
class Hash {
    std::unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)> ctx{EVP_MD_CTX_new(), EVP_MD_CTX_free};
public:
    Hash() { require(ctx && EVP_DigestInit_ex(ctx.get(), EVP_sha256(), nullptr) == 1, "SHA-256 init"); }
    void add(const void *p, size_t n) {
        require(EVP_DigestUpdate(ctx.get(), p, n) == 1, "SHA-256 update");
    }
    std::string finish() {
        unsigned char bytes[EVP_MAX_MD_SIZE];
        unsigned n = 0;
        require(EVP_DigestFinal_ex(ctx.get(), bytes, &n) == 1 && n == 32, "SHA-256 final");
        const char hex[] = "0123456789abcdef";
        std::string out;
        for (unsigned i = 0; i < n; ++i) {
            out += hex[bytes[i] >> 4];
            out += hex[bytes[i] & 15];
        }
        return out;
    }
};
struct Identity { uint64_t bytes; std::string sha256; };
inline Identity identify(std::istream &in) {
    Hash hash;
    uint64_t count = 0;
    std::array<char, 65536> buf;
    while (in.read(buf.data(), buf.size()) || in.gcount()) {
        hash.add(buf.data(), in.gcount());
        count += in.gcount();
    }
    require(in.eof() && !in.bad(), "error reading asset");
    return {count, hash.finish()};
}

class TraceBuffer : public std::streambuf {
    std::ifstream input;
    Hash hash;
    uint64_t count = 0;
    z_stream z{};
    std::array<unsigned char, 65536> compressed;
    std::array<char, 65536> decoded;
    bool member_complete = false;
    bool at_end = false;
    std::string digest;

    void refill() {
        if (z.avail_in || input.eof()) return;
        input.read(reinterpret_cast<char *>(compressed.data()), compressed.size());
        require(!input.bad() && (input || input.eof()), "compressed trace read failed");
        z.next_in = compressed.data();
        z.avail_in = static_cast<uInt>(input.gcount());
        count += z.avail_in;
        hash.add(compressed.data(), z.avail_in);
    }
public:
    Identity identity;
    explicit TraceBuffer(const std::string &path) : input(path, std::ios::binary) {
        require(input.is_open(), "cannot open trace");
        identity = identify(input);
        input.clear();
        input.seekg(0);
        require(input.good(), "cannot rewind opened trace");
        require(inflateInit2(&z, 15 + 16) == Z_OK, "gzip decoder init");
    }
    ~TraceBuffer() override { inflateEnd(&z); }
    bool verified() const { return at_end && count == identity.bytes && digest == identity.sha256; }
protected:
    int_type underflow() override {
        if (at_end) return traits_type::eof();
        while (true) {
            refill();
            if (member_complete) {
                if (!z.avail_in) {
                    digest = hash.finish();
                    at_end = true;
                    require(verified(), "trace changed during decode");
                    return traits_type::eof();
                }
                // Continue at the next member boundary. Non-gzip trailing data fails.
                require(inflateReset2(&z, 15 + 16) == Z_OK, "gzip member reset");
                member_complete = false;
            }
            z.next_out = reinterpret_cast<Bytef *>(decoded.data());
            z.avail_out = decoded.size();
            int rc = inflate(&z, Z_NO_FLUSH);
            require(rc == Z_OK || rc == Z_STREAM_END, "invalid or incomplete gzip stream");
            member_complete = rc == Z_STREAM_END;
            auto n = decoded.size() - z.avail_out;
            if (n) {
                setg(decoded.data(), decoded.data(), decoded.data() + n);
                return traits_type::to_int_type(*gptr());
            }
        }
    }
};
}
