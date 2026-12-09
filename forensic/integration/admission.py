"""Run one candidate-stream fixture on historical headers and single-cause diagnostic variants."""
import argparse
import difflib
import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
IMPORT="9dd961f14ff42f6145f684d0d5489df379c98d49"
RETRY="131fb6204a4ab1305c928ee29dc9df294fe3e66d"

def changes(code,arm):
    if arm=="cold-validity":
        edits=[("int recent_next = 0;", "int recent_next = 0;\n    size_t recent_size = 0;"),
               ("std::find(recent.begin(), recent.end(), block) != recent.end()", "std::find(recent.begin(), recent.begin() + recent_size, block) != recent.begin() + recent_size"),
               ("recent[recent_next] = block;", "recent[recent_next] = block;\n        recent_size = std::min(recent_size + 1, recent.size());")]
    elif arm=="cancel-history":
        # No aligned block passed to candidate can equal this odd value.
        edits=[("++stat_dropped_old;", "++stat_dropped_old;\n        for (auto &entry : recent)\n            if (entry == p.address) entry = UINT64_MAX;")]
    elif arm=="unsigned-product":
        edits=[("static_cast<int64_t>(loop_cnt) * r.loop_delta","static_cast<uint64_t>(loop_cnt) * static_cast<uint64_t>(r.loop_delta)")]
    else:
        edits=[]
    for old,new in edits:
        assert code.count(old)==1
        code=code.replace(old,new)
    return code

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("empty_directory",type=Path)
    args=p.parse_args()
    dest=args.empty_directory.resolve()
    dest.mkdir(parents=True,exist_ok=False)
    results=[]
    for name,rev,arm,modes in [
        ("import",IMPORT,"original",("cold","expiry","cadence","address")),
        ("retry",RETRY,"original",("cold","expiry","cadence","address")),
        ("valid",RETRY,"cold-validity",("cold",)),
        ("cancel",RETRY,"cancel-history",("expiry",)),
        ("unsigned",RETRY,"unsigned-product",("address",))]:
        d=dest/name
        d.mkdir()
        raw=subprocess.check_output(["git","archive",rev,"cbp2025/lib"],cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            archive.extractall(d,filter="data")
        h=d/"cbp2025/lib/bfetch.h"
        original=h.read_text()
        changed=changes(original,arm)
        if changed!=original:
            h.write_text(changed)
            (d/"cause.patch").write_text("".join(difflib.unified_diff(original.splitlines(True),changed.splitlines(True),fromfile="a/cbp2025/lib/bfetch.h",tofile="b/cbp2025/lib/bfetch.h")))
        build=["g++","-O1","-std=c++17","-fsanitize=undefined","-fno-sanitize-recover=all","-fno-access-control","-Icbp2025/lib",str(HERE/"admission.cc"),"-o","witness"]
        subprocess.run(build,cwd=d,check=True)
        for mode in modes:
            proc=subprocess.run(["./witness",mode],cwd=d,capture_output=True,text=True)
            if mode=="address" and arm=="original":
                assert proc.returncode and "signed integer overflow" in proc.stderr
            else:
                assert proc.returncode==0, (mode,proc.stderr)
            results.append(dict(revision=rev,arm=arm,build=build,elf_sha256=hashlib.sha256((d/"witness").read_bytes()).hexdigest(),mode=mode,rc=proc.returncode,stdout=proc.stdout,stderr=proc.stderr))
    print(json.dumps(results,indent=2))

if __name__=="__main__":
    main()
