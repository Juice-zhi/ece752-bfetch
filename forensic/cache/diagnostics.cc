#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <new>
#include "parameters.h"
#include "cache.h"

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    alignas(cache_t) unsigned char storage[sizeof(cache_t)];
    std::memset(storage, std::atoi(argv[1]), sizeof(storage));
    auto *cache = new(storage) cache_t(128,2,64,3,nullptr);
    cache->stats();
    cache->~cache_t();
}
