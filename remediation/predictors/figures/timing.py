"""Plot the observed callback timestamps and architectural seed in host call order."""
from pathlib import Path
import re
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt

here = Path(__file__).resolve().parent
records = {'base': [], 'candidate': []}
for line in (here.parent/'evidence/review/callback-timing.txt').read_text().splitlines():
    if line in records:
        variant = line
    else:
        assert 'seq=566 pc=10f08' in line
        records[variant].append(line)
assert all(len(rows) == 5 for rows in records.values())

def stamps(rows):
    return [int(re.search(r'stamp=(\d+)', rows[0])[1]),
            int(re.search(r'stamp=(\d+)', rows[1])[1]),
            int(re.search(r'args=\d+,(\d+),', rows[2])[1]),
            None, int(re.search(r'args=\d+,\d+,(\d+)', rows[4])[1])]

old, new = records.values()
ticks = stamps(old)
assert ticks == stamps(new)
matplotlib.rcParams.update({'svg.fonttype':'none', 'svg.hashsalt':'predictor-task-3b', 'font.family':'DejaVu Sans'})
fig = plt.figure(figsize=(10, 3.85), facecolor='white')
fig.text(.035, .91, 'One branch, observed in host call order', size=18, weight='bold', color='#162d38')
fig.text(.035, .83, 'Phased loop  ·  sequence 566  ·  PC 0x10f08  ·  oracle shadow on  ·  perfect conditional timing', size=10)
for x, title in zip((.035,.36,.51,.75), ('Callback','Modeled stamp','Original seed¹','Corrected seed¹')):
    fig.text(x,.69,title,weight='bold',size=10,color='#365366')
for idx, label in enumerate(('Enter B-Fetch decode', 'Return from decode', 'Predict direction', 'Advance history', 'Resolve / train')):
    y = .60 - .099*idx
    fig.text(.035,y,label,size=11)
    fig.text(.36,y,'—' if ticks[idx] is None else str(ticks[idx]),size=11)
    for x, rows in ((.51,old),(.75,new)):
        word=rows[idx].split('seed=')[1]
        color = '#9a462f' if rows is old and idx==1 else ('#17614b' if rows is new and idx==1 else '#243743')
        fig.text(x,y,word, size=10.5, color=color, family='DejaVu Sans Mono', weight='bold' if idx==1 else 'normal')
fig.text(.035,.075,'¹ Architectural seed at each hook. History advance has no independent timestamp in this interface.',size=9,color='#365366')
output = here/'timing.svg'
fig.savefig(output,metadata={'Date':None})
output.write_text('\n'.join(line.rstrip() for line in output.read_text().splitlines()) + '\n')
