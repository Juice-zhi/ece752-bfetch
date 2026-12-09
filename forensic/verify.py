#!/usr/bin/env python3
"""Fast offline evidence check. From the repository root: python3 forensic/verify.py"""
import csv
import gzip
import hashlib
import io
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

F = Path(__file__).resolve().parent
ROOT = F.parent
AUDIT = "0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb"
IMPORT = "9dd961f14ff42f6145f684d0d5489df379c98d49"
TRACE_SHA = {
    "int": "b0f1389085ff737b813b58e03950e45060df29e58cf1433b07f9556800edd810",
    "fp": "2bb41fdbd05e67c4f2cc40edfab9a963d2d1c101b4492e7771bb5cc085d2ce2c",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def read(path):
    path = F / path
    if path.suffix == ".gz":
        return gzip.decompress(path.read_bytes()).decode()
    return path.read_text()


def rows(path, delimiter=","):
    return list(csv.DictReader(io.StringIO(read(path)), delimiter=delimiter))


def field(report, name):
    hits = re.findall(r"^" + re.escape(name) + r"\s*[=:]\s*(\d+)\s*$", report, re.M)
    require(len(hits) == 1, f"Expected one {name!r} field, found {len(hits)}")
    return int(hits[0])


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    require(git("rev-parse", AUDIT + "^{tree}").decode().strip() ==
            "7247e89d959971ed53464f96d997bbf42710fd59", "Wrong audit tree")
    for comparison in ([AUDIT, "HEAD"], ["HEAD"], ["--cached", "HEAD"]):
        diff = git("diff", "--name-only", *comparison, "--", ".", ":(exclude)forensic/**")
        require(not diff, "Tracked changes outside forensic/: " + diff.decode())
    listing = {}
    for line in git("ls-tree", "-r", IMPORT + ":cbp2025").decode().splitlines():
        metadata, path = line.split("\t")
        mode, _, blob = metadata.split()
        listing[path] = (mode, blob)
    records = rows("lineage/import-files.tsv", "\t")
    require(len(records) == len(listing) == 126, "Imported file population")
    for r in records:
        path = r["path"]
        mode, blob = listing.pop(path)
        require((mode, blob) == (r["project_mode"], r["project_git_blob"]), path)
        require(sha(git("cat-file", "blob", blob)) == r["project_sha256"], path + " SHA-256")
        if r["relation"] in ("mode", "identical"):
            require((blob, r["project_sha256"]) == (r["up_git_blob"], r["up_sha256"]), path)
    for kind, digest in TRACE_SHA.items():
        path = ROOT / "cbp2025" / "sample_traces" / kind / f"sample_{kind}_trace.gz"
        require(sha(path.read_bytes()) == digest, str(path))
    for suffix, blob in (("cc", "e8f854db9fd9c86c433ccb806347d1af2ab9f360"),
                         ("h", "a41f250660281fd2291441a3f9e4a4a61ef0b2f3")):
        require(git("rev-parse", f"{IMPORT}:cbp2025/lib/resource_schedule.{suffix}").decode().strip()
                == blob, "Pinned scheduler blob " + suffix)


def scheduler_and_operands():
    entries = [json.loads(line) for line in read("scheduler/evidence/components.jsonl").splitlines()]
    witness = next(r for r in entries if (r["cohort"], r["mode"]) == ("cbp-import-revision", "original"))
    require("total_grants=16" in witness["observations"][0] and
            "second_grant=none" in witness["observations"][1], "Component growth witnesses")
    for kind, stock, corrected in (("int", 338411, 338409), ("fp", 192691, 192689)):
        domain = "scheduler/evidence/upstream/"
        for arm, cycles in (("clean", stock), ("corrected", corrected)):
            report = read(f"{domain}{arm}.{kind}.stdout.gz")
            require(field(report, "cycles") == cycles, f"{arm} scheduler {kind}")
        require(field(read(f"upstream/evidence/{kind}.log"), "cycles") == stock,
                f"Independent pristine {kind} observation")
    ledger = read("scheduler/evidence/upstream/observed.int.stderr.gz")
    for seq, count, live in ((5614, 6, 8), (5615, 7, 9)):
        require(any(f"seq={seq} " in line and "cycle=55700 slot=2196 " in line and
                    f"ring_count={count} actual_live_grants={live} commit=1" in line
                    for line in ledger.splitlines()), f"Live grants seq {seq}")
    for name, expected in (("upstream", [138, 15, 15, 42, 12, 15, 12]),
                           ("fix", [138, 138, 138, 42, 42, 138, 12])):
        data = [json.loads(line) for line in read(f"operands/raw/{name}.jsonl").splitlines()]
        cycles = {r["case"]: r["cycles"] for r in data}
        cases = ("slow_A", "slow_B", "slow_C", "add_A", "add_B", "madd_C", "independent")
        require([cycles[k] for k in cases] == expected, name + " operand controls")
    require(read("operands/raw/scan.txt").count("masked=0 masked_memory=0") == 2, "Sample reachability")


def cache_and_integration():
    events = iter(read("cache/evidence/compact-N1.events.gz").splitlines())
    chain = ("STEP 70 4128 211", "LOAD 4128 222 16805888", "FB 222 16805888 4128 1 1 211",
             "DEL 211 4128 1 1", "DEC 4132 214", "GATE 216 16819200 4128 1 1 1 1",
             "ENQ 216 16819200 4128 0 0", "ISS 216 216 16819200 4128 0", "TAG 216 16819200 1 0 268")
    for event in chain:
        require(event in events, "Missing or out-of-order event " + event)
    for arm, outcomes in (("clean", (29, 29)), ("fence", (15, 14))):
        report = read(f"cache/evidence/compact-{arm}-N1.stdout.gz")
        require((field(report, "Retry useful"), field(report, "Retry blocked to allowed")) == outcomes,
                arm + " cache feedback outcomes")
    cases = json.loads(read("integration/admission.json"))
    for arm, text in (("original", "first_block=0 issued=0"), ("cold-validity", "first_block=0 issued=1"),
                      ("original", "pc_a_grants=0 pc_b_grants=64"),
                      ("cancel-history", "expired=1 retries_at_44_243=1"),
                      ("unsigned-product", "third_prediction_block=c000000000000040")):
        require(any(c["arm"] == arm and c["rc"] == 0 and text in c["stdout"] for c in cases), text)
    factors = json.loads(read("crosscheck/factor.json.gz"))["cells"]
    observed = {(Path(c["trace"]).parent.name, c["absolute"], c["retire"]): field(c["stdout"], "cycles")
                for c in factors}
    for kind, expected in (("int", [338411, 338044, 338409, 338082]),
                           ("fp", [192691, 194375, 192689, 194373])):
        require([observed[kind, a, r] for a in (False, True) for r in (False, True)] == expected,
                "Scheduler/store factorial " + kind)


def competition_windows():
    expected = {
        "int.log": ("997301", "264", "34.3978"),
        "int-half.log": ("498651", "20", "11.8740"),
        "fp.log": ("997741", "1145", "61.5440"),
        "fp-half.log": ("498871", "494", "56.2470"),
    }
    for name, values in expected.items():
        report = read("upstream/evidence/" + name)
        match = re.search(r"MEASUREMENTS \(50 Perc instructions\)[^\n]*\n[^\n]*\n([^\n]+)", report)
        require(match is not None, "Missing 50 percent table in " + name)
        row = match[1].split()
        require((row[0], row[4], row[-1]) == values, name + " official metric fields")


def predictors():
    observations = {r["name"]: r for r in json.loads(read("predictor/raw/observation.json.gz"))}
    stock = observations["fp-stock"]
    restore = observations["fp-FORENSIC_RESTORE_SEED"]
    require(stock["binary_sha256"] == restore["binary_sha256"], "TAGE intervention executable")
    for row, n in ((stock, 21682), (restore, 21688)):
        require(row["exit"] == 0 and row["trace_sha256"] == TRACE_SHA["fp"], "TAGE invocation")
        require((field(row["stdout"], "Prefetches issued"), field(row["stdout"], "cycles")) ==
                (n, 156792), "TAGE restore comparison")
    records = json.loads(read("predictor/raw/frozen.json.gz"))
    digest = sha((ROOT / "bin/cbp_runlts_v5").read_bytes())
    for fill, expected in (("00", (22489, 158056)), ("01", (20509, 158137))):
        row, = [r for r in records if (r["version"], r["mode"], r["fill"]) == (5, "core-W20", fill)]
        require((row["sha256"], row["trace_sha256"], row["exit"]) == (digest, TRACE_SHA["fp"], 0),
                "Frozen RUNLTS identities")
        require(tuple(field(row["stdout"], k) for k in ("Prefetches issued", "cycles")) == expected,
                "Frozen RUNLTS result for fill " + fill)


def experiments():
    ex = "experiments/"
    for r in rows(ex + "binaries.csv"):
        require(sha((ROOT / r["path"]).read_bytes()) == r["sha256"], r["path"])
    for r in rows(ex + "inputs.csv"):
        require(sha((ROOT / "results" / r["path"]).read_bytes()) == r["sha256"], r["path"])
    paired = rows(ex + "oracle-windows.csv")
    require(len(paired) == 105 and len({r["key"] for r in paired}) == 105, "Trace pairing")
    for r in paired:
        for arm, directory in (("off","main_v5/bf_oracle"), ("on","main_v2/bf_oracle"), ("base","round1/nopf")):
            report = (ROOT / "results" / directory / r["key"]).read_text()
            require(field(report, "cycles") == int(r[arm]), r["key"] + " " + arm)
    ranked = sorted(paired, key=lambda r: int(r["base"]) / int(r["on"]), reverse=True)
    require([r["selected"] for r in ranked] == ["1"] * 16 + ["0"] * 89, "Selected 16 membership")
    for cohort, expected in ((ranked[:16], 17.7273), (ranked[16:], -0.8531), (ranked, 1.7763)):
        paired_gain = 100 * (statistics.geometric_mean(int(r["off"])/int(r["on"]) for r in cohort) - 1)
        require(round(paired_gain, 4) == expected, f"Geometric mean {len(cohort)}")
    bandwidth = rows(ex + "bandwidth.csv")
    require(len(bandwidth) == 540 and all(float(r["mean_bandwidth_delay"]) > 0 for r in bandwidth),
            "Finite-bandwidth population")


def links():
    # Inline Markdown paths (and reference-style link definitions), outside fenced code.
    targets = 0
    for page in sorted(F.rglob("*.md")):
        prose = re.sub(r"(?ms)^\s*```[^\n]*\n.*?^\s*```\s*$", "", page.read_text())
        inline = re.findall(r"\]\(\s*(<[^>]+>|[^\s)]+)", prose)
        refs = re.findall(r"(?m)^\s*\[[^\]]+\]:\s*(<[^>]+>|\S+)", prose)
        for target in inline + refs:
            url = urlsplit(target.strip("<>"))
            if url.scheme or url.netloc or not url.path:
                continue
            file = (page.parent / unquote(url.path)).resolve()
            require(file.is_relative_to(ROOT) and file.exists(), f"{page.relative_to(ROOT)} → {target}")
            targets += 1
    require(targets > 50, "Too few local Markdown targets")
    return f"{targets} local Markdown targets"


if __name__ == "__main__":
    try:
        for check in (sources, scheduler_and_operands, cache_and_integration, competition_windows, predictors, experiments, links):
            result = check()
            print("PASS", result or check.__name__)
    except (ValueError, OSError, KeyError, StopIteration, subprocess.CalledProcessError) as err:
        sys.exit(f"FAIL {check.__name__}: {err}")
