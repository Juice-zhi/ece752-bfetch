#!/usr/bin/env python3
"""Bind human-reviewed, content-addressed evidence and list the proposed run scope."""
import argparse
from pathlib import Path
import sys

import manifest as m


def asset(store, digest):
    m.hexdigest(digest, 64, "asset digest")
    p = store / digest
    m.require(p.is_file() and not p.is_symlink() and m.sha256_file(p) == digest,
              f"missing or corrupt review input {digest}")
    return p


def verify_candidate(build, store):
    m.validate_build(build, "architecture", executable=False)
    m.require(not build["gate_evidence"], "expected pre-review build receipt")
    m.require(m.git(m.REPO, "rev-parse", build["source_revision"] + "^{tree}") == build["source_tree"],
              "source revision/tree mismatch")
    m.require(asset(store, build["sha256"]).stat().st_size == build["bytes"], "binary size mismatch")
    for key in ("compile_log_sha256", "link_log_sha256", "package_inventory_sha256"):
        asset(store, build["dependencies"][key])


def bind(candidate, reviews, store):
    verify_candidate(candidate, store)
    gates = {"simulator", "report", "core:" + candidate["core_family"], *candidate["capabilities"]}
    evidence = {}
    for path in reviews:
        document = m.read_json(path)
        m.keys(document, ("schema", "gate", "reviewer", "verdict", "candidate_sha256", "evidence_sha256"), "review")
        gate = document["gate"]
        m.require(document["schema"] == "bfetch-gate-review-v1" and gate in gates and gate not in evidence,
                  "unknown or duplicate review gate")
        m.require(document["verdict"] == "pass" and type(document["reviewer"]) is str and
                  bool(document["reviewer"].strip()), "missing passing reviewer decision")
        m.require(document["candidate_sha256"] == m.digest(candidate), "review concerns a different candidate")
        raw = document["evidence_sha256"]
        m.require(type(raw) is list and raw and len(raw) == len(set(raw)), "expected distinct evidence digests")
        for digest in raw:
            asset(store, digest)
        evidence[gate] = m.stage(path, store)[0]
    m.require(gates == set(evidence), "missing component review")
    return {**candidate, "gate_evidence": evidence}


def scope(plan, store, expected_id):
    m.validate_plan(plan, executable=False)
    m.require(plan["matrix"]["purpose"] == "architecture" and plan["campaign_id"] == expected_id,
              "requires the independently registered architecture draft")
    reviewed = plan["matrix"]["build"]
    inputs = [asset(store, sha) for sha in reviewed["gate_evidence"].values()]
    candidate = {**reviewed, "gate_evidence": {}}
    m.require(bind(candidate, inputs, store) == reviewed, "build disagrees with supplied reviews")
    for t in plan["matrix"]["traces"]:
        m.require(asset(store, t["sha256"]).stat().st_size == t["bytes"], "trace size mismatch")
    return {m.digest(reviewed): sorted(r["run_id"] for r in plan["runs"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    b = sub.add_parser("bind")
    b.add_argument("--build", type=Path, required=True)
    b.add_argument("--review", nargs="+", type=Path, required=True)
    s = sub.add_parser("scope")
    s.add_argument("--plan", type=Path, required=True)
    s.add_argument("--expect-id", required=True)
    for cmd in (b, s):
        cmd.add_argument("--assets", type=Path, required=True)
        cmd.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "bind":
        result = bind(m.read_json(args.build), args.review, args.assets)
    else:
        result = scope(m.read_json(args.plan), args.assets, args.expect_id)
    m.publish_json(args.out, result)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(str(exc))
