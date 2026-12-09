"""Generate a deterministic CBP2025 register-offset-load loop with two phases."""
import argparse
import gzip
import struct
from pathlib import Path


def instruction(pc, kind, extra=b"", sources=(), outputs=()):
    header = struct.pack("<QB", pc, kind)
    registers = bytes([len(sources), *sources, len(outputs), *(name for name, _ in outputs)])
    values = b"".join(struct.pack("<Q", value) for _, value in outputs)
    return header + extra + registers + values


def displacement(iteration, phase):
    changing = phase == "always-changing" or (phase == "change-then-stable" and iteration < 100)
    return (iteration % 7) * 0x400 if changing else 0


def make_loop(phase, compact):
    trace = bytearray()
    first_base = 0x1000000
    trace.extend(instruction(0xff8, 0, outputs=[(1, first_base)]))
    trace.extend(instruction(0xffc, 0, outputs=[(3, 0)]))
    # In compact mode the demand immediately precedes the next branch.
    load_slot, write_slot, branch_slot = (8, 2, 9) if compact else (20, 32, 55)
    for i in range(180):
        base = first_base + i * 4096
        for slot in range(branch_slot + 1):
            pc = 0x1000 + slot * 4
            if slot == load_slot:
                # Arm-style register-offset load: r1 is the base and r3 the varying offset.
                ea = (base + 4096 if compact else base) + displacement(i + (1 if compact else 0), phase)
                record = instruction(pc, 1, struct.pack("<QBB", ea, 8, 0), (1, 3), [(2, i)])
            elif slot == write_slot:
                record = instruction(pc, 0, sources=[1], outputs=[(1, base + 4096)])
            elif slot == write_slot + 1:
                record = instruction(pc, 0, outputs=[(3, displacement(i + 1, phase))])
            elif slot == branch_slot:
                record = instruction(pc, 4, struct.pack("<BQ", 1, 0x1000))
            else:
                record = instruction(pc, 0)
            trace.extend(record)
    return bytes(trace)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--phase", choices=["change-then-stable", "always-changing", "always-stable"],
                        default="change-then-stable")
    parser.add_argument("--compact", action="store_true", help="ten-instruction loop, load just before branch")
    args = parser.parse_args()
    path = args.output
    # Explicit filename/mtime make the gzip header stable across directories.
    with path.open("wb") as out, gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0) as gz:
        gz.write(make_loop(args.phase, args.compact))
