// Diagnostic for the single RUNLTS::setup allocation in the audited v5 ELF.
// Count all matches so a successful run can confirm only one object was filled.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <new>

static unsigned matches;
void *operator new(std::size_t size) {
    void *storage = std::malloc(size == 0 ? 1 : size);
    if (!storage) throw std::bad_alloc();
    if (size == 0x61a8) {
        const char *fill = std::getenv("AUDIT_FILL");
        if (fill) {
            ++matches;
            const char *offset = std::getenv("AUDIT_OFFSET");
            const char *length = std::getenv("AUDIT_LENGTH");
            if (offset || length) {
                if (!offset || !length) std::abort();
                const unsigned long begin = std::strtoul(offset, nullptr, 0);
                const unsigned long count = std::strtoul(length, nullptr, 0);
                if (begin > size || count > size - begin) std::abort();
                std::memset(storage, 0, size);
                std::memset(static_cast<char *>(storage) + begin, std::atoi(fill), count);
            } else {
                std::memset(storage, std::atoi(fill), size);
            }
        }
    }
    return storage;
}

__attribute__((destructor)) static void report_matches() {
    std::fprintf(stderr, "audit_filled_allocations=%u\n", matches);
}
