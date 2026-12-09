// Decode a strict gzip stream through the same reader as --campaign-input.
#include "campaign_stream.h"
#include "trace_reader.h"
int main(int argc, char **argv) {
    if (argc != 2) return 2;
    try {
        campaign_io::TraceBuffer buffer(argv[1]);
        std::istream input(&buffer);
        input.exceptions(std::ios::badbit);
        TraceReader reader(input);
        while (auto op = std::unique_ptr<db_t>(reader.get_inst())) {
            std::cout << "PIECE " << op->D.log_reg << ' ' << op->D.value << ' '
                      << op->addr << ' ' << op->size << ' ' << op->is_last_piece << '\n';
        }
        if (!buffer.verified()) return 1;
        std::cout << "RECORDS " << reader.nInstr << '\n';
    } catch (const std::exception &e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
