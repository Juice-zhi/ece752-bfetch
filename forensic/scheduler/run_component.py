"""Build fresh standalone witnesses from both Git object databases."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
HISTORY = [
    ("cvp1", "d4cab874081139cf49a1862f59bd7610658bda55"),
    ("cvp2", "eaa83ef341f1f0de1954bbd68761cd9877513b9b"),
    ("cbp-infrastructure", "7c98b2db91c5085d581a7ad5f6f640591c3491d8"),
    ("cbp-import-revision", "607496629452740887dc1b90a46834cc90dda1e0"),
    ("project-import","9dd961f14ff42f6145f684d0d5489df379c98d49"),
    ("project-baseline","1700180f864a2bc9a36183a3c2252bf6605d7f79"),
    ("project-retry","131fb6204a4ab1305c928ee29dc9df294fe3e66d"),
    ("project-evidence","2e66acc75fe64261ed25cd164c0432658b31a84f"),
    ("project-audit","0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb"),
]
PATCHES = {"original": [], "index-only":["index"], "relocate-only":["relocate"], "corrected":["index","relocate"]}
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("upstream",type=Path)
p.add_argument("project",type=Path)
p.add_argument("cvp",type=Path)
args = p.parse_args()
def git(repo,*args):
    return subprocess.check_output(["git","-C",repo.resolve(),*args])
def sha(data):
    return hashlib.sha256(data).hexdigest()
for name, rev in HISTORY:
    project = name.startswith("project")
    repo = args.cvp if name.startswith("cvp") else args.project if project else args.upstream
    prefix = "cbp2025/lib" if project else "lib"
    for mode in (PATCHES if name == "cbp-import-revision" else ["original"]):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            lib = root/"lib"
            lib.mkdir()
            compiler = subprocess.check_output(["g++","--version"],text=True).splitlines()[0]
            entry = {"cohort":name, "revision":rev, "mode":mode, "source":{}, "compiler":compiler}
            for filename in ["resource_schedule.cc", "resource_schedule.h"]:
                obj = f"{rev}:{prefix}/{filename}"
                data = git(repo,"show",obj)
                (lib/filename).write_bytes(data)
                entry["source"][filename] = {"path":prefix+"/"+filename, "blob":git(repo,"rev-parse",obj).decode().strip(), "sha256":sha(data)}
            for patch in PATCHES[mode]:
                subprocess.run(["git","apply",HERE/(patch+".patch")],cwd=root,check=True)
            if mode == "original":
                subprocess.run(["g++","-std=c++17","-O2","-Ilib",str(HERE/"legacy_witness.cc"),"lib/resource_schedule.cc","-o","legacy"],cwd=root,check=True)
                entry["common_api"] = subprocess.check_output(["./legacy"],cwd=root,text=True).strip()
                entry["legacy_sha256"] = sha((root/"legacy").read_bytes())
                if name == "cvp1":
                    print(json.dumps(entry))
                    continue
            compile_argv = ["g++","-std=c++17","-O2","-Ilib",str(HERE/"witness.cc"),"lib/resource_schedule.cc","-o","witness"]
            subprocess.run(compile_argv,cwd=root,check=True)
            result = subprocess.check_output(["./witness"],cwd=root,text=True)
            entry.update(binary_sha256=sha((root/"witness").read_bytes()), observations=result.splitlines())
            # Assert each mechanism independently, including the two mutation arms.
            wrap = "extra_grants=0" if mode in ("corrected","relocate-only") else "extra_grants=8"
            alias = "second_grant=776" if mode in ("corrected","index-only") else "second_grant=none"
            expiry = "after_advance_query=777" if mode in ("corrected","index-only") else "after_advance_query=776"
            sorted_alias = "sorted_at_776=776" if mode in ("corrected","index-only") else "sorted_at_776=none"
            sorted_copy = "sorted_at_589=589" if mode in ("corrected","relocate-only") else "sorted_at_589=none"
            assert all(v in result for v in (wrap,alias,expiry,sorted_alias,sorted_copy)), (entry,result)
            print(json.dumps(entry))
