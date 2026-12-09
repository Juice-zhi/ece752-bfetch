"""Clean historical builds, matched full-sample runs and an incremental-build intervention."""
import argparse
import gzip
import hashlib
import json
import re
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REVISIONS = {
    "upstream": "607496629452740887dc1b90a46834cc90dda1e0",
    "import": "9dd961f14ff42f6145f684d0d5489df379c98d49",
    "baseline": "1700180f864a2bc9a36183a3c2252bf6605d7f79",
    "implementation": "131fb6204a4ab1305c928ee29dc9df294fe3e66d",
}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def run(argv, cwd, check=True):
    proc = subprocess.run(argv, cwd=cwd, text=True, capture_output=True, check=check)
    return dict(argv=list(map(str, argv)), stdout=proc.stdout, stderr=proc.stderr, rc=proc.returncode)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("empty_work", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    work = args.empty_work.resolve()
    work.mkdir(parents=True, exist_ok=False)
    evidence = {"compiler":run(["g++","--version"],ROOT)["stdout"], "make":run(["make","--version"],ROOT)["stdout"], "builds":{}}
    for name, rev in REVISIONS.items():
        dest = work/name
        dest.mkdir()
        upstream = name == "upstream"
        repo = args.upstream if upstream else ROOT
        paths = [] if upstream else ["cbp2025"]
        with subprocess.Popen(["git","-C",repo,"archive",rev,*paths],stdout=subprocess.PIPE) as archive:
            with tarfile.open(fileobj=archive.stdout, mode="r|") as tree:
                tree.extractall(dest, filter="data")
            if archive.wait():
                raise RuntimeError("git archive failed")
        src = dest if upstream else dest/"cbp2025"
        elf = src/"cbp"
        record = {"revision":rev, "clean":run(["make","clean"],src), "build":run(["make","-j2","cbp"],src), "elf_sha256":digest(elf), "runs":[]}
        evidence["builds"][name] = record
        for category in ("int","fp"):
            trace = Path(f"sample_traces/{category}/sample_{category}_trace.gz")
            configs = [[]] if upstream else [[], ["-b","-N","-B","oracle","-K","brtc=4096,mht=2048,width=4,probe=0"], ["-b","-N","-B","oracle","-K","brtc=4096,mht=2048,width=4,probe=64"]]
            for opt in configs:
                rec = run(["./cbp",*opt,str(trace)],src)
                assert "EOF" in rec["stdout"]+rec["stderr"] and rec["stdout"].count("instructions = ")==1
                rec["trace_sha256"] = digest(src/trace)
                record["runs"].append(rec)
        if name in ("baseline","implementation"):
            trace = "sample_traces/int/sample_int_trace.gz"
            for knob in ("probe=4294967297","probe=1","probe=64,filterinit=2junk","probe=64,filterinit=2","probe=64,filterinit=-1","probe=64,filterthr=garbage","proeb=64"):
                record.setdefault("cli",[]).append(run(["./cbp","-b","-N","-B","oracle","-K","brtc=4096,mht=2048,width=4,"+knob,trace],src,check=False))
        if name in ("upstream","implementation"):
            path = src/"lib/uarchsim.cc"
            needle = 'printf("FETCH_WIDTH = '
            code = path.read_text()
            assert code.count(needle)==1
            path.write_text(code.replace(needle,'printf("DIAGNOSTIC_FETCH_WIDTH = '))
            stale = run(["make","cbp"],src)
            library = src/"lib/libcbp.a"
            marker = b"DIAGNOSTIC_FETCH_WIDTH = "
            record["incremental"] = {"build":stale, "elf_sha256":digest(elf),"archive_has_marker":marker in library.read_bytes(),"elf_has_marker":marker in elf.read_bytes()}
            assert digest(elf)==record["elf_sha256"] and record["incremental"]["archive_has_marker"] and not record["incremental"]["elf_has_marker"]
            elf.rename(src/"pristine-cbp")
            record["relink"] = {"build":run(["make","cbp"],src),"elf_sha256":digest(elf),"elf_has_marker":marker in elf.read_bytes()}
            assert record["relink"]["elf_has_marker"]
        print(name,record["elf_sha256"],flush=True)
    with args.output.open("xb") as stream:
        stream.write(gzip.compress((json.dumps(evidence,sort_keys=True)+"\n").encode(),mtime=0))

if __name__ == "__main__":
    main()
