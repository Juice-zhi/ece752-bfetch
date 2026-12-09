#!/usr/bin/env python3
"""Build exact simulator sources and distinguish live component reports from requested globals."""
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
TEST = Path(__file__).with_suffix('.cc')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('revision', nargs='?', default='HEAD')
    args = parser.parse_args()
    rev = subprocess.check_output(['git','-C',ROOT,'rev-parse',args.revision+'^{commit}'], text=True).strip()
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        subprocess.run(['git','-C',ROOT,'archive','-o',tmp/'src.tar',rev,'cbp2025'],check=True)
        subprocess.run(['tar','xf','src.tar'],cwd=tmp,check=True)
        sim = tmp/'cbp2025'
        subprocess.run(['make','--no-print-directory','-j2','cbp'],cwd=sim,check=True,
                       stdout=subprocess.DEVNULL)
        prod = sim/'lib/campaign.cc'
        exe = tmp/'readback'
        cmd = ['g++','-std=c++17','-O1','-DGZSTREAM_NAMESPACE=gz','-I.','-Ilib',TEST,
               'cond_branch_predictor_interface.o','my_cond_branch_predictor.o','lib/libcbp.a',
               '-lcrypto','-lz','-o',exe]
        subprocess.run(cmd,cwd=sim,check=True)
        subprocess.run([exe],check=True)
        # Deliberately reinstate one common failure: echo the parser's lane width.
        old = prod.read_text()
        assert old.count('{"alu_lanes",sim.alu_width()}') == 1
        prod.write_text(old.replace('{"alu_lanes",sim.alu_width()}', '{"alu_lanes",NUM_ALU_LANES}'))
        subprocess.run(cmd,cwd=sim,check=True)
        mutant = subprocess.run([exe],capture_output=True,text=True)
        assert mutant.returncode == 1 and 'alu_lanes declared=' not in mutant.stdout
        print(f'{rev}: detected mirror-of-parser mutant, exit {mutant.returncode}')


if __name__ == '__main__':
    main()
