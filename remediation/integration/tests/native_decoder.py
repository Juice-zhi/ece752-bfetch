#!/usr/bin/env python3
"""Check gzip framing, record completeness and skipped SIMD upper halves in the native reader."""
import gzip
from pathlib import Path
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
LIB = ROOT / 'cbp2025/lib'


def main():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / 'decode'
        subprocess.run(['g++', '-std=c++17', '-O2', '-DGZSTREAM_NAMESPACE=gz', '-I', str(LIB),
                        str(Path(__file__).with_suffix('.cc')), str(LIB / 'gzstream.cc'),
                        '-lcrypto', '-lz', '-o', out], check=True)
        path = Path(tmp) / 'fixture.gz'
        pc = struct.pack('<Q', 0x8000)
        ea = 0x13440
        # Paired SIMD load. First output has zero upper half, second has two halves.
        rec = pc + b'\x01' + struct.pack('<Q', ea) + bytes([16, 0, 1, 1, 2, 32, 33])
        rec += struct.pack('<4Q', 10, 0, 20, 21)
        good = gzip.compress(rec, mtime=0)
        expected = [f'PIECE 32 10 {ea} 8 0', f'PIECE 33 20 {ea+8} 4 0',
                    f'PIECE 33 21 {ea+12} 4 1']
        for encoded in (good, gzip.compress(rec[:7]) + gzip.compress(rec[7:])):
            path.write_bytes(encoded)
            output = subprocess.check_output([out, path], text=True).splitlines()
            assert [x for x in output if x.startswith('PIECE ')] == expected
            assert 'RECORDS 1' in output
        # Run the same encoded witness through the immutable 3A decoder.
        # The gzip envelope and the C++ output oracle are otherwise identical.
        old = Path(tmp) / 'prior'
        old.mkdir()
        sha = '403c777bc8640887124c3c8fabfff32e1ca5c812'
        (old/'trace_reader.h').write_bytes(subprocess.check_output(
            ['git','-C',ROOT,'show',sha+':cbp2025/lib/trace_reader.h']))
        harness = Path(__file__).with_suffix('.cc').read_text()
        start = harness.index('        campaign_io::TraceBuffer buffer(')
        end = harness.index('        while (auto op', start)
        harness = harness[:start] + '        TraceReader reader(argv[1]);\n' + harness[end:]
        harness = harness.replace('        if (!buffer.verified()) return 1;', '')
        (old/'decode.cc').write_text(harness)
        subprocess.run(['g++','-std=c++17','-O2','-DGZSTREAM_NAMESPACE=gz','-I',str(LIB),
                        str(old/'decode.cc'),str(LIB/'gzstream.cc'),'-lcrypto','-lz',
                        '-o',old/'decode'], check=True)
        path.write_bytes(good)
        old_output = subprocess.check_output([old/'decode', path], text=True).splitlines()
        old_pieces = [line for line in old_output if line.startswith('PIECE ')]
        assert old_pieces == [f'PIECE 32 10 {ea} 5 0', f'PIECE 32 0 {ea+5} 5 0',
                              f'PIECE 33 20 {ea+10} 5 1']
        print('3A witness emitted wrong destination/value and only 15 of 16 encoded bytes')
        bad_crc = bytearray(good)
        bad_crc[-8] ^= 1
        failures = [good + b'extra', good[:-1], bad_crc, gzip.compress(rec[:-1]),
                    gzip.compress(rec+b'\x01'), rec, gzip.compress(pc+b'\xfe\x00\x00'),
                    gzip.compress(pc+b'\x03\x02\x00\x00'), gzip.compress(pc+b'\x00\x01\xff\x00'),
                    gzip.compress(pc+bytes([3, 0, 0, 2, 1, 2])+struct.pack('<2Q', 1, 2))]
        for index, data in enumerate(failures):
            path.write_bytes(data)
            process = subprocess.run([out, path], capture_output=True)
            assert process.returncode != 0 and b'RECORDS' not in process.stdout, index
        print(f'2 complete gzip encodings: 1 macro, three expected destination/value/byte ranges; '
              f'{len(failures)} malformed gzip/record encodings rejected')


if __name__ == '__main__':
    main()
