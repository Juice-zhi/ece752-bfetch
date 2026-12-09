"""Inventory two independent Git object databases. Optionally export the exact textual diffs."""
import argparse
import csv
import hashlib
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
UPREV = "607496629452740887dc1b90a46834cc90dda1e0"
IMPORT = "9dd961f14ff42f6145f684d0d5489df379c98d49"
def snapshot(repo, rev, prefix):
    spec = f"{rev}:{prefix}" if prefix else rev
    entries = subprocess.check_output(["git","-C",repo,"ls-tree","-rz",spec]).split(b"\0")
    files = {}
    for entry in filter(None,entries):
        metadata,path = entry.split(b"\t",1)
        mode,kind,oid=metadata.decode().split()
        if kind != "blob":
            raise ValueError(entry)
        data=subprocess.check_output(["git","-C",repo,"cat-file","blob",oid])
        files[path.decode()] = (mode,oid,hashlib.sha256(data).hexdigest(),data)
    return files

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("upstream",type=Path)
    p.add_argument("--diff-dir",type=Path)
    args=p.parse_args()
    left=snapshot(args.upstream,UPREV,"")
    right=snapshot(PROJECT,IMPORT,"cbp2025")
    out=csv.writer(sys.stdout,delimiter="\t",lineterminator="\n")
    out.writerow(("path","relation","up_mode","up_git_blob","up_sha256","project_mode","project_git_blob","project_sha256"))
    missing=("","","",b"")
    if args.diff_dir:
        args.diff_dir.mkdir(parents=True,exist_ok=False)
    for path in sorted(left.keys() | right.keys()):
        a,b=left.get(path,missing),right.get(path,missing)
        relation="only-project" if path not in left else "only-upstream" if path not in right else "identical" if a==b else "mode" if a[1]==b[1] else "modified"
        out.writerow((path,relation,*a[:3],*b[:3]))
        if args.diff_dir and relation!="identical":
            for name,data in (("upstream",a),("import",b)):
                if data is not missing:
                    target=args.diff_dir/name/path
                    target.parent.mkdir(parents=True,exist_ok=True)
                    target.write_bytes(data[3])
                    target.chmod(int(data[0][-3:],8))
    if args.diff_dir:
        diff = subprocess.run(["git","diff","--no-index","--binary","--full-index","--","upstream","import"],cwd=args.diff_dir,stdout=subprocess.PIPE)
        if diff.returncode!=1:
            raise RuntimeError(diff.returncode)
        (args.diff_dir/"upstream-to-import.patch").write_bytes(diff.stdout)
if __name__=="__main__":
    main()
