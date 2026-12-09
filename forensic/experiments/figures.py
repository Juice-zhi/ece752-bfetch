"""Rebuild the two-panel vector figure from archive_study.py outputs."""
import csv
import sys
from pathlib import Path
from statistics import geometric_mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

folder = Path(sys.argv[1])
rows = list(csv.DictReader((folder / "oracle-windows.csv").open()))
bw = list(csv.DictReader((folder / "bandwidth.csv").open()))
fig, (axes, cost) = plt.subplots(1, 2, figsize=(13, 4.7), layout="constrained",
                                 gridspec_kw={"width_ratios": [1.15,1]})
fig.suptitle("What changes when the experimental question changes?", fontsize=17)
for i, (name, subset) in enumerate((("Highest 16", rows[:16]), ("Other 89",rows[16:]), ("All 105",rows))):
    for j, (metric, color) in enumerate((("paired_pct","#11697A"),("window_paired_pct","#98511c"))):
        value = 100 * (geometric_mean(1 + float(r[metric])/100 for r in subset) - 1)
        bar = axes.barh(i+(j-.5)*.30,value,.27,color=color,label=["Full run","Final epochs"][j] if i==0 else None)
        axes.bar_label(bar,fmt="%+.2f",padding=3,fontsize=9)
axes.set(yticks=range(3), yticklabels=["Highest 16","Other 89","All 105"],
         xlabel="Geometric mean IPC change, period 64 vs period 0 (%)",
         title="Selection and measurement window",xlim=(-5.5,21))
axes.invert_yaxis()
axes.axvline(0, color="0.45",lw=.8)
axes.legend(frameon=False,loc="lower right")
arms=["nopf","stride","oracle","tage","tourn","runlts"]
for i,a in enumerate(arms):
    subset=[r for r in bw if r["arm"]==a and r["width"]=="20"]
    xs=[100 * (int(r["unrestricted_cycles"])/int(r["restricted_cycles"])-1) for r in subset]
    cost.scatter(xs,[i]*len(xs),s=8,alpha=.45,color="#94561b")
    avg=100 * (geometric_mean(1+x/100 for x in xs)-1)
    cost.scatter([avg],[i],color="#14475A",marker="D",s=32,label="Geometric mean" if i==0 else None)
cost.set(yticks=range(6), yticklabels=["No prefetch","Stride","Oracle","TAGE-SC-L","Tournament","RUNLTS"],
         title="Absolute bandwidth sensitivity, 45 traces",
         xlabel="IPC change, W=20 vs unlimited for the same arm (%)", xlim=(-32,2.5))
cost.invert_yaxis()
cost.axvline(0,color="0.5",lw=.8)
cost.legend(frameon=False,loc="lower left")
for ax in (axes,cost):
    ax.spines[["top","right"]].set_visible(False)
fig.savefig(folder/"archive-questions.svg",format="svg",metadata={"Date":None})
