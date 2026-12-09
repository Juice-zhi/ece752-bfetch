"""Render the measured issue, AGEN, and completion boundaries from the memory-policy evidence."""
import argparse
import gzip
import json
from pathlib import Path
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def render(evidence, output):
    runs = json.loads(gzip.decompress(evidence.read_bytes()))["cases"]
    runs = [r for r in runs if r["case"] in ("disjoint", "one-byte-overlap")]
    fig, axes = plt.subplots(2, 1, figsize=(9.4, 5.2), constrained_layout=True)
    colors = {"ISSUE": "#164f77", "AGEN": "#26766e", "COMPLETE": "#924515"}
    markers = {"ISSUE": "o", "AGEN": "s", "COMPLETE": "D"}
    with matplotlib.rc_context({"svg.fonttype": "none"}):
        for ax, group in zip(axes, ("disjoint", "one-byte-overlap")):
            subset = [r for r in runs if r["case"] == group]
            ax.set_xlim(9, 18)
            ax.set_xticks(range(10, 18))
            ax.set_ylim(-0.55, 1.55)
            ax.set_yticks([0, 1], ["Conservative", "Ideal disjoint"])
            title = "Disjoint ranges" if group == "disjoint" else "One overlapping byte"
            ax.set_title(title, loc="left", fontweight="bold", fontsize=12)
            ax.grid(axis="x", color="#e4e9ec", linewidth=0.7)
            for row in subset:
                y = int(row["policy"] == "ideal_disjoint")
                events = {(kind, int(seq)): int(t) for kind, t, seq in
                          re.findall(r"^E (ISSUE|AGEN|COMPLETE) (\d+) (\d+)$", row["events"], re.M)}
                store = events["AGEN", 1]
                ax.axvline(store, color="#78665c", linewidth=1, linestyle=":", zorder=0)
                issue, agen, complete = [events[k, 2] for k in ("ISSUE", "AGEN", "COMPLETE")]
                ax.plot([issue, agen], [y, y], color="#687984")
                for k, t in (("ISSUE", issue), ("AGEN", agen)):
                    ax.scatter([t], [y], color=colors[k], marker=markers[k], s=64, zorder=3)
                ax.annotate(f"Load complete at {complete}", xy=(17.8, y), ha="right",
                            xytext=(0, 9), textcoords="offset points", color=colors["COMPLETE"], fontsize=9)
            ax.spines[["top", "right", "left"]].set_visible(False)
            ax.tick_params(axis="y", length=0)
        axes[1].set_xlabel("Modeled cycle")
        axes[0].scatter([], [], marker="o", color=colors["ISSUE"], label="Load issue")
        axes[0].scatter([], [], marker="s", color=colors["AGEN"], label="Load AGEN")
        axes[0].plot([], [], linestyle=":", color="#78665c", label="Store address and data ready")
        axes[0].legend(loc="lower left", bbox_to_anchor=(0, 1.16), ncol=3, frameon=False)
        fig.savefig(output)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    render(a.evidence, a.output)
