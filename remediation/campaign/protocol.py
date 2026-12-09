"""Emit the preregistered conditions as a manifest.py --configs input."""
import argparse
import json


PREDICTORS = ("oracle", "tournament", "tage-sc-l", "runlts")
BLOCKS = {
    "primary": [{}],
    "disambiguation": [{"memory_disambiguation": "conservative"}],
    "bandwidth": [{"memory_cycles_per_block": w} for w in (10, 20)],
    "width": [{"ldst_lanes": 4}, {"fetch_width": 8}],
    "core": [{"core_branch_predictor": "tage-sc-l"}],
    "window": [{"warmup": "half"}],
    "sampler": [{}],
}


def configurations(block, predictors):
    if not predictors or len(set(predictors)) != len(predictors) or set(predictors) - set(PREDICTORS):
        raise ValueError("provide at least one distinct, named predictor")
    rows = []
    for shared in BLOCKS[block]:
        for mode in ("none", "stride"):
            rows.append(dict(shared, prefetch=mode, predictor="none", retry_period=0))
        treatments = [(0, 0), (64, 0)]
        if block == "sampler":
            treatments.extend([(16, 0), (256, 0), (64, 16), (64, 32), (64, 48)])
        for predictor in sorted(predictors):
            for period, phase in treatments:
                rows.append(dict(shared, prefetch="bfetch", predictor=predictor,
                                 retry_period=period, retry_phase=phase))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("block", choices=BLOCKS)
    parser.add_argument("--predictors", choices=PREDICTORS, nargs="+", required=True)
    args = parser.parse_args()
    print(json.dumps(configurations(args.block, args.predictors), indent=2, sort_keys=True))
