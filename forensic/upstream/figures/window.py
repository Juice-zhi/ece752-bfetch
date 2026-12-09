"""Render the measured-window comparison using only the captured measured-window fields."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parent
def reported(file):
    lines = (root.parent/'evidence'/file).read_text().splitlines()
    i = next(i for i,s in enumerate(lines) if '(50 Perc instructions)' in s)
    return dict(zip(lines[i+1].split(),lines[i+2].split()))

full = reported('int.log')
suffix = reported('int-half.log')
n = int(full['Instr'])
half = int(suffix['Instr'])
fig, ax = plt.subplots(figsize=(10.8,3.5))
fig.subplots_adjust(left=.21,right=.96,top=.74,bottom=.24)
fig.suptitle('Which instructions enter the reported score?',x=.064,ha='left',fontsize=19,fontweight='semibold')
fig.text(.064,.80,'Bundled INT trace  •  CBP2025 6074966  •  nominal 50% row',fontsize=12)
for y, start, width, label in [(1,0,n,full),(0,n-half,half,suffix)]:
    ax.barh(y,n,color='#e7ecf1',height=.58)
    ax.barh(y,width,left=start,color='#1d5864',height=.58)
    ax.text(start+.5*width,y,f'{int(label["MispBr"]):,} misses   •   {int(label["CycWP"]):,} wrong-path cycles',ha='center',va='center',color='white',fontsize=10)
ax.set_xlim(0,n)
ax.set_ylim(-.6,1.6)
ax.set_xticks([0,n-half,n],['0',f'{n-half:,}',f'{n:,}'])
ax.set_yticks([1,0],['Default epoch\n1,000,000','Diagnostic epoch\n498,650'])
ax.set_xlabel('Architectural instructions completed')
ax.spines[['top','left','right']].set_visible(False)
ax.tick_params(axis='y',length=0,pad=10)
fig.text(.064,.035,'Dark bars show measured instructions. Full-trace totals agree for both settings.',fontsize=10,color='#394553')
matplotlib.rcParams['svg.fonttype'] = 'none'
fig.savefig(root/'window.svg')
