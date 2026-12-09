// Compile with the selected revision's cache.cc and parameters.cc as separate units.
#include <initializer_list>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <new>
#include "cache.h"

int main() {
    for (unsigned char byte : {0x00, 0x01}) {
        alignas(cache_t) unsigned char storage[sizeof(cache_t)];
        std::memset(storage, byte, sizeof(storage));
        auto *cache = new(storage) cache_t(128, 2, 64, 1, nullptr);
        cache->access(10, true, 0x1000, true);
        std::printf("storage=%u, 1 prefetch, 1 miss\n", static_cast<unsigned>(byte));
        cache->stats();
        cache->~cache_t();
    }
}
