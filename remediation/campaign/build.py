#!/usr/bin/env python3
"""Build a static campus artifact in an isolated export and freeze its inputs."""
import argparse
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

from manifest import (REPO, git, hexdigest, publish_json, require, sha256_file,
                      stage, validate_build)


def capture(args, env, cwd=None):
    return subprocess.check_output(args, env=env, cwd=cwd, text=True).strip()


def build_revision(repo, revision, predictor, assets, out, tool_path, lookaheads=None):
    possible = {"oracle", "tournament", predictor}
    admitted = sorted(possible) if lookaheads is None else sorted(lookaheads)
    require(admitted and len(admitted) == len(set(admitted)) and set(admitted) <= possible,
            "invalid lookahead admissions for linked core")
    hexdigest(revision, 40, "full source commit")
    require(git(repo, "rev-parse", revision + "^{commit}") == revision, "not a commit")
    tree = git(repo, "rev-parse", revision + "^{tree}")
    env = {"PATH": tool_path, "LC_ALL": "C", "TZ": "UTC",
           "SOURCE_DATE_EPOCH": git(repo, "show", "-s", "--format=%ct", revision)}
    prefix = "predictors/runlts/" if predictor == "runlts" else ""
    objects = [prefix + x + ".o" for x in ("cond_branch_predictor_interface", "my_cond_branch_predictor")]
    compile_argv = ["make", "--no-print-directory", "CC=g++", "DEBUG=0", "-j1", *objects, "lib"]
    crypto_libs = shlex.split(capture(["pkg-config", "--static", "--libs", "libcrypto"], env))
    link_argv = ["g++", "-static", "-Wl,-t", "-o", "simulator", *objects, "lib/libcbp.a", "-lz", *crypto_libs]
    with tempfile.TemporaryDirectory(prefix="campaign-build-") as tmp:
        base = Path(tmp)
        archive = base / "src.tar"
        subprocess.run(["git", "-C", repo, "archive", "-o", archive, revision, "cbp2025"], check=True)
        subprocess.run(["tar", "xf", archive], cwd=tmp, check=True)
        src = base / "cbp2025"
        # Makefiles with incomplete dependency edges cannot reuse earlier products.
        stale = [p for p in src.rglob("*") if p.suffix in (".o", ".a")]
        require(not stale, "source export contains prebuilt objects")
        build_log = base / "build.log"
        with build_log.open("wb") as log:
            subprocess.run(compile_argv, env=env, cwd=src, stdout=log, stderr=subprocess.STDOUT, check=True)
        with (base / "link.log").open("wb") as log:
            subprocess.run(link_argv, env=env, cwd=src, stdout=log, stderr=subprocess.STDOUT, check=True)
        linked = (base / "link.log").read_text(encoding="utf-8")
        binary = src / "simulator"
        elf = capture(["readelf", "-hlWd", binary], env)
        require("Advanced Micro Devices X86-64" in elf and "(NEEDED)" not in elf and "INTERP" not in elf,
                "expected static Linux x86-64 ELF")
        deps = {}
        for line in linked.splitlines():
            path = Path(line.strip())
            if path.is_absolute() and path.is_file():
                key = str(path.resolve())
                deps[key] = sha256_file(path)
        require(any(k.endswith("/libz.a") for k in deps) and any(k.endswith("/libc.a") for k in deps)
                and any(k.endswith("/libcrypto.a") for k in deps),
                "linker did not identify expected static archives")
        # Capture header/tool provenance for rebuilds. Archive every evidence blob by digest.
        deps["source_archive_sha256"] = sha256_file(archive)
        deps["compile_log_sha256"] = stage(build_log, assets)[0]
        deps["link_log_sha256"] = stage(base / "link.log", assets)[0]
        package_tool = next((x for x in ("dpkg-query", "rpm") if shutil.which(x, path=tool_path)), None)
        require(package_tool, "need dpkg-query or rpm to capture native package versions")
        pkg_argv = (["dpkg-query", "-W", "-f=${binary:Package}\t${Version}\n"] if package_tool == "dpkg-query"
                    else ["rpm", "-qa", "--qf", "%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}\n"])
        packages = base / "packages.txt"
        packages.write_text("\n".join(sorted(capture(pkg_argv, env).splitlines())) + "\n", encoding="utf-8")
        deps["package_inventory_sha256"] = stage(packages, assets)[0]
        toolchain = {}
        for name in ("g++", "as", "ld", "ar", "make", "pkg-config"):
            path = shutil.which(name, path=tool_path)
            toolchain[name] = capture([name, "--version"], env).splitlines()[0]
            toolchain[name + "_sha256"] = sha256_file(path)
        toolchain["cc1plus_sha256"] = sha256_file(capture(["g++", "-print-prog-name=cc1plus"], env))
        toolchain["target"] = capture(["g++", "-dumpmachine"], env)
        toolchain["path"] = tool_path
        sha, size = stage(binary, assets)
        recipe = ["git archive " + revision + " cbp2025", shlex.join(compile_argv), shlex.join(link_argv)]
        receipt = {"source_revision": revision, "source_tree": tree, "clean": True, "sha256": sha,
                   "bytes": size, "recipe": recipe, "toolchain": toolchain, "dependencies": deps,
                   "target": "linux-x86_64", "linkage": "static-elf",
                   "core_family": predictor, "capabilities": admitted, "gate_evidence": {}}
        validate_build(receipt, "architecture", executable=False)
        publish_json(out, receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=REPO)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--predictor", choices=["tage-sc-l", "runlts"], required=True)
    parser.add_argument("--admit-lookahead", nargs="+", choices=["oracle", "tournament", "tage-sc-l", "runlts"],
                        help="limit reviewed capabilities independently of the compiled core")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--tool-path", default=os.defpath, help="explicit native build-tool PATH")
    args = parser.parse_args()
    try:
        build_revision(args.repo, args.revision, args.predictor, args.assets, args.out, args.tool_path, args.admit_lookahead)
    except (ValueError, OSError, subprocess.CalledProcessError) as err:
        sys.exit(str(err))
