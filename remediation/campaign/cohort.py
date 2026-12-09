"""Fixed CBP2025 population and nested historical replication strata."""
import csv
import hashlib
import io
from pathlib import Path


REFERENCE = Path(__file__).resolve().parents[2] / "cbp2025/reference_results_training_set.csv"
REFERENCE_SHA256 = "1b32c0b092ba1012fcedec75eec5d6a6407a9d33e0d1769ba5d081c7ae84d976"

# Names in results/noprobe_test at the immutable audit checkpoint. Selection
# stays fixed if a new model changes every performance outcome.
PILOT = frozenset(("fp/fp_0_trace.gz", "int/int_0_trace.gz"))

SELECTED = frozenset(
    f"{group}/{group}_{index}_trace.gz"
    for group, indices in {
        "fp": (0, 1, 4, 5, 8, 13),
        "infra": (1, 3, 4, 5, 7, 8),
        "int": (15, 22),
        "web": (16, 21),
    }.items()
    for index in indices
)


def official_inventory():
    """Return public names/counts only. Compressed bytes must be bound on campus."""
    source = REFERENCE.read_bytes()
    if hashlib.sha256(source).hexdigest() != REFERENCE_SHA256:
        raise ValueError("upstream training roster has changed; review cohort protocol")
    inventory = {}
    for row in csv.DictReader(io.StringIO(source.decode("utf-8"))):
        name = f"{row['Workload']}/{row['Run']}.gz"
        if name in inventory:
            raise ValueError(f"duplicate training identity {name}")
        inventory[name] = {
            "instructions": int(row["Instr"]),
            "bytes": round(float(row["TraceSize"]) * 1048576),
            "category": row["Workload"],
            "selected16": name in SELECTED,
        }
    if len(inventory) != 105 or len(SELECTED) != 16 or not SELECTED <= inventory.keys():
        raise ValueError("reference roster or replication cohort incomplete")
    return inventory


def population_names(population):
    inventory = official_inventory()
    if population == "training105":
        return set(inventory)
    if population == "pilot2":
        return set(PILOT)
    if population == "selected16":
        return set(SELECTED)
    if population == "complement89":
        return inventory.keys() - SELECTED
    raise ValueError(f"unknown training population {population!r}")
