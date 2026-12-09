"""Print Git IDs and SHA-256 digests of source and ELF objects from Git, independent of build state."""
import hashlib
import subprocess as sp
import sys
from pathlib import Path
root=Path(__file__).resolve().parents[2]
paths=["cbp2016_tage_sc_l.h","cbp2016_tage_sc_l_192kb.h","cond_branch_predictor_interface.cc","lib/bfetch.h","lib/core_lookahead.h","lib/uarchsim.cc","lib/uarchsim.h","lib/cache.cc","lib/cache.h"]
print("repository\trevision\tpath\tgit_blob\tsha256\tbytes")
for repo, family,revs,prefix in [(sys.argv[2],"CVP",["eaa83ef"],""),(sys.argv[1],"CBP",["7c98b2d","2694182","d2462e7","6074966"],""),(root,"project",["9dd961f","1700180","131fb62","2e66acc","0449ce4"],"cbp2025/")]:
    for rev in revs:
        sha=sp.check_output(["git","-C",repo,"rev-parse",rev]).decode().strip()
        files=[prefix+p for p in paths]
        if rev=="7c98b2d":
            files.append("sample_branch_predictor/my_cond_branch_predictor.h")
        if family=="project":
            files.extend([f"bin/cbp_runlts_v{i}" for i in range(1,6)])
        for name in files:
            cmd=["git","-C",repo]
            data=sp.run(cmd+["show",f"{sha}:{name}"],stdout=sp.PIPE,stderr=sp.DEVNULL)
            if data.returncode: continue
            blob=sp.check_output(cmd+["rev-parse",f"{sha}:{name}"]).decode().strip()
            print(family,sha,name,blob,hashlib.sha256(data.stdout).hexdigest(),len(data.stdout),sep="\t")
