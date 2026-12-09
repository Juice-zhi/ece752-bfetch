"""Verify incremental TAGE and library rebuilds in disposable source trees."""
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REVISIONS = [('base', '0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb'),
             ('repaired', '477b6634eec531d5b67a62e2cc03e4f53daeb7cb')]

def inject(path, anchor, text):
    src = path.read_text()
    assert src.count(anchor) == 1
    path.write_text(src.replace(anchor, anchor + '\n' + text))

def build_measure(label, revision, scratch, trace):
    stage = scratch / label
    stage.mkdir()
    archive = stage / 'source.tar'
    subprocess.run(['git','archive','-o',archive,revision,'cbp2025'], cwd=ROOT, check=True)
    subprocess.run(['tar','xf',archive], cwd=stage, check=True)
    cbp = stage / 'cbp2025'
    with (stage/'make.log').open('w') as log:
        for step in ('clean', 'header', 'archive', 'noop'):
            if step == 'header':
                inject(cbp/'cbp2016_tage_sc_l.h', 'void setup()\n        {',
                       'std::cerr << "TASK3B_HEADER" << std::endl;')
            if step == 'archive':
                inject(cbp/'lib/bp.cc', 'bp_t::bp_t()\n{', 'fprintf(stderr, "TASK3B_LIBRARY\\n");')
            subprocess.run(['make','-j2','cbp'], cwd=cbp, check=True, stdout=log, stderr=subprocess.STDOUT)
            exe = cbp/'cbp'
            stamp = exe.stat().st_mtime_ns
            report = subprocess.run([exe,'-N',trace], capture_output=True, check=True)
            header, library = (marker in report.stderr for marker in (b'TASK3B_HEADER',b'TASK3B_LIBRARY'))
            print(label, revision[:12], step, 'header', int(header), 'library', int(library),
                  'elf', hashlib.sha256(exe.read_bytes()).hexdigest(), flush=True)
            if step == 'noop':
                assert stamp == previous_stamp
            previous_stamp = stamp
            assert header == (label == 'repaired' and step != 'clean')
            assert library == (label == 'repaired' and step in ('archive','noop'))

if __name__ == '__main__':
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    trace = work/'phased.gz'
    subprocess.run(['python3', ROOT/'audit/predictors/loop_trace.py',trace,'phased'], check=True)
    for name, commit in REVISIONS:
        build_measure(name, commit, work, trace)
