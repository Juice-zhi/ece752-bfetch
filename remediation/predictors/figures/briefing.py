"""Generate a two-slide PDF from the archived predictor comparisons."""
import gzip
import json
import re
from pathlib import Path
from reportlab.lib.colors import HexColor
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import reportlab

fonts = Path(reportlab.__file__).resolve().parent/'fonts'
pdfmetrics.registerFont(TTFont('Vera', str(fonts/'Vera.ttf')))
pdfmetrics.registerFont(TTFont('Vera-Bold', str(fonts/'VeraBd.ttf')))

root = Path(__file__).resolve().parents[1]
pdf = canvas.Canvas(str(root/'briefing.pdf'), pagesize=(900, 506), invariant=1)
pdf.setTitle('B-Fetch predictor correctness')
pdf.setAuthor('Task 3B predictor remediation')
ink, muted, teal, red = '#142E37', '#48616A', '#0F615D', '#964129'
def line(x, y, value, size=16, color=ink, face='Vera'):
    size = min(size, size * (855-x) / max(pdfmetrics.stringWidth(str(value),face,size), 1))
    pdf.setFont(face, size)
    pdf.setFillColor(HexColor(color))
    pdf.drawString(x, y, str(value))
def heading(kicker, title):
    line(40, 465, kicker, 14, teal, 'Vera-Bold')
    line(40, 418, title, 29, ink, 'Vera-Bold')
def table(labels, rows, widths, y):
    for x, label in zip(widths, labels):
        line(x,y,label,13,muted,'Vera-Bold')
    for data in rows:
        y -= 33
        pdf.setStrokeColor(HexColor('#CFDDDF'))
        pdf.line(40,y+22,852,y+22)
        for x,value in zip(widths,data):
            line(x,y,value)
def source(text, url):
    line(40,25,text,11,teal)
    pdf.linkURL(url,(40,20,850,38),relative=0,thickness=0)
def get(name):
    with gzip.open(root/'evidence'/name, 'rt') as f:
        return json.load(f)

heading('B-Fetch  /  Predictor correctness','Shadow scoring changed the original fetch predictor')
line(40,377,'Bundled FP sample, oracle lookahead, ordinary conditional branch penalties.',17)
rows=[]
for version,title in [('base','Original'),('candidate','Repaired')]:
    data=get('integration/'+version+'-native.json.gz')
    for setting in [0,1]:
        row=next(r for r in data['runs'] if r['case']==['fp','real','oracle',setting,32])
        s=row['stdout']
        cycles=int(re.search(r'^cycles\s*=\s*(\d+)',s,re.M)[1])
        misses=int(re.search(r'^CondDirect\s+111265\s+(\d+)',s,re.M)[1])
        rows.append((title,('Off','On')[setting],f'{cycles:,}',f'{misses:,}'))
table(('Implementation','Observer','Cycles','Misses / 111,265 conditionals'),rows,(40,270,430,570),336)
line(40,155,'The original walk wrote shared lookup scratch and consumed architectural randomness.',17)
line(40,125,'The repaired walk owns both. Its lookup still reads the trained tables.',17)
line(40,83,'16 observer pairs matched on common report lines, architectural event streams and sampled state.',16,teal,'Vera-Bold')
source('Evidence and methods  /  Integrated report',
       'https://github.com/Aidan-Liaw/ece752-bfetch/blob/e71d36356bad1b89ffdac7560d55727749c028c0/remediation/predictors/integration.md')
pdf.showPage()
heading('B-Fetch  /  Predictor readiness','RUNLTS has separate public and frozen results')
line(40,377,'Frozen v5, full FP, perfect conditional timing and core-directed lookahead at period zero.',16)
frozen=get('frozen/reports.json.gz')
rows=[]
for fill,name in [('0','All bytes 0x00'),('1','All bytes 0x01')]:
    row=next(r for r in frozen['runs'] if r['case']=='core-'+fill and r['fill']=={'AUDIT_FILL':fill})
    _,misses,walks,issues,cycles=(int(x) for x in row['observed'])
    rows.append((name,f'{misses:,}',f'{walks:,}',f'{issues:,}',f'{cycles:,}'))
table(('Allocation before setup','Misses','Walks','Requests issued','Cycles'), rows, (40,277,400,530,745),340)
line(40,233,'Three undefined ranges affect allocation policy, forward-path history and call-stack history.',16)
line(40,202,'The public source repair passes cold and repeated reset tests. The team source is still missing.',16)
line(40,145,'GO',15,teal,'Vera-Bold')
line(136,145,'TAGE walk isolation, commit-trained tournament, oracle as a diagnostic.',16)
line(40,104,'NO-GO',15,red,'Vera-Bold')
line(136,104,'Public release as shipped, team RUNLTS and architectural performance ranking.',16)
source('Evidence and methods  /  Frozen binary investigation',
       'https://github.com/Aidan-Liaw/ece752-bfetch/blob/c811aac28804b207fb7fd56354e243c06f370fa0/remediation/predictors/runlts-frozen.md')
pdf.showPage()
pdf.save()
