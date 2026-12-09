"""Disassemble witness A64 words independently with LLVM's C disassembler."""
import ctypes as C
import ctypes.util
import struct

lib = C.CDLL(ctypes.util.find_library("LLVM-19") or "libLLVM.so")
for component in ("TargetInfo", "TargetMC", "Disassembler"):
    getattr(lib, "LLVMInitializeAArch64" + component)()
lib.LLVMCreateDisasm.argtypes = [C.c_char_p, C.c_void_p, C.c_int, C.c_void_p, C.c_void_p]
lib.LLVMCreateDisasm.restype = C.c_void_p
decoder = lib.LLVMCreateDisasm(b"aarch64-linux-gnu", None, 0, None, None)
assert decoder
lib.LLVMDisasmInstruction.argtypes = [C.c_void_p, C.c_char_p, C.c_uint64, C.c_uint64, C.c_char_p, C.c_size_t]
lib.LLVMDisasmInstruction.restype = C.c_size_t
for word, expected in ((0x8b1f0021, "add x1, x1, xzr"),
                       (0x8b0103e1, "add x1, xzr, x1"),
                       (0x9b0207e1, "madd x1, xzr, x2, x1"),
                       (0x8b0203e1, "add x1, xzr, x2")):
    out = C.create_string_buffer(128)
    assert lib.LLVMDisasmInstruction(decoder, struct.pack("<I", word), 4, 0x1000, out, len(out)) == 4
    decoded = " ".join(out.value.decode().split())
    assert decoded == expected, (decoded, expected)
    print(f"0x{word:08x}   {decoded}")
