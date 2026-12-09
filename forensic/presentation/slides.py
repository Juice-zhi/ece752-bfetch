"""Generate the forensic briefing. Requires Python 3, ReportLab and DejaVu fonts."""
from pathlib import Path
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parent
FONT = Path('/usr/share/fonts/truetype/dejavu')
for internal, filename in [('Body', 'DejaVuSans.ttf'), ('Bold','DejaVuSans-Bold.ttf'), ('Mono','DejaVuSansMono.ttf')]:
    pdfmetrics.registerFont(TTFont(internal, FONT / filename))
W, H = 960, 540
pdf = Canvas(str(ROOT/'briefing.pdf'),pagesize=(W,H),pageCompression=1,invariant=1)
pdf.setTitle('B-Fetch and CBP2025 • Forensic findings')
pdf.setAuthor('Task 3D forensic investigation')
INK, MUTED, TEAL, RED = '#142b39', '#445c68', '#006a69', '#ab4539'
LINE, PAPER, TINT = '#c6d6d8', '#fafbf8', '#e6f1ed'
REPO = 'https://github.com/Aidan-Liaw/ece752-bfetch/blob/forensic-provenance/forensic/'

def fill(c):
    pdf.setFillColor(colors.HexColor(c))

def box(x,y,w,h,c):
    fill(c)
    pdf.rect(x,H-y-h,w,h,fill=1,stroke=0)

def text(x,y,s,size=18,font='Body',c=INK):
    fill(c)
    pdf.setFont(font,size)
    pdf.drawString(x,H-y-size,s)

def rule(x1,y1,x2,y2,c=LINE,width=1):
    pdf.setStrokeColor(colors.HexColor(c))
    pdf.setLineWidth(width)
    pdf.line(x1,H-y1,x2,H-y2)

def para(x,y,w,s,size=17,leading=26,c=INK,font='Body'):
    words=s.split()
    line=''
    for word in words:
        candidate = f'{line} {word}'.strip()
        if line and pdfmetrics.stringWidth(candidate,font,size)>w:
            text(x,y,line,size,font,c)
            y+=leading
            line=word
        else:
            line=candidate
    if line:
        text(x,y,line,size,font,c)
    return y+leading

def header(k,title,subtitle):
    box(0,0,W,H,PAPER)
    text(43,23,k.upper(),12,'Bold',TEAL)
    text(43,48,title,30,'Bold')
    text(44,98,subtitle,16,'Body',MUTED)

def footer(n,refs):
    rule(44,491,916,491)
    x=44
    for label,path in refs:
        assert (ROOT.parent/path.split('#')[0]).exists(), path
        text(x,506,label,11,'Body',TEAL)
        width=pdfmetrics.stringWidth(label,'Body',11)
        pdf.linkURL(REPO+path,(x,H-520,x+width,H-502),relative=0,thickness=0)
        x+=width+23
    text(876,506,f'{n} / 9',11,'Mono',MUTED)
    pdf.showPage()

def note(y,s,w=870):
    rule(44,y+3,44,y+42,TEAL,3)
    para(58,y,w-14,s,16,22,INK)

def table(x,y,columns,rows,widths,spacing=39,size=16):
    positions=[x+10]
    for a in widths[:-1]: positions.append(positions[-1]+a)
    total=sum(widths)
    box(x,y,total,31,TINT)
    for i,col in enumerate(columns):text(positions[i],y+6,col,13,'Bold',TEAL)
    for j,row in enumerate(rows):
        y1=y+31+j*spacing
        for i,val in enumerate(row):text(positions[i],y1+8,str(val),size,'Bold' if i==0 else 'Body')
        rule(x,y1+spacing,x+total,y1+spacing)

# Opening with the two measured comparisons used throughout the talk.
box(0,0,W,H,PAPER)
text(44,34,'FORENSIC INVESTIGATION  /  TASK 3D',14,'Bold',TEAL)
text(43,85,'What the simulator measured',41,'Bold')
para(46,157,800,'An independent examination of the CBP2025 infrastructure and the B-Fetch extension.',22,31)
rule(46,246,914,246)
text(46,268,'10 grants',29,'Bold',TEAL)
text(46,313,'on an eight-lane resource',18,'Bold')
para(46,347,382,'A ledger counted successful return values at one cycle on the bundled INT trace, with upstream defaults.',17,24)
rule(462,267,462,433)
text(493,268,'+17.73%  /  +1.78%',29,'Bold',TEAL)
text(493,313,'on 16 selected traces / all 105',18,'Bold')
para(493,347,403,'The same archived oracle retry comparison changes with the workload population.',17,24)
text(46,451,'Immutable audit 0449ce4  •  Upstream CBP2025 6074966',14,'Mono',MUTED)
footer(1,[('Absolute-cycle ledger','crosscheck/README.md'),('Historical reconstruction','experiments/README.md')])

header('Resource scheduling','How eight live reservations disappear','Directed component witness  •  Base cycle 190 for the growth case  •  Eight starts per cycle')
table(45,144,['Host operation','Depth','Slot for cycle 333','Grants at 333'],[
    ['Reserve cycle 333 eight times','256','77','8'],
    ['Reserve 480 → ring grows','512','333','8 in old slot 77'],
    ['Request 333 eight more times','512','333','16 granted in total']
],[384,90,205,188],40,16)
para(48,319,411,'Cycle identity',17,25,TEAL,'Bold')
para(48,348,406,'The resize copies slot 77 to slot 77. The new lookup for cycle 333 reads an empty counter.',17,24)
para(497,319,400,'A second failure at depth 768',17,25,TEAL,'Bold')
para(497,348,397,'The bitmask sends 520 and 776 to slot 520. Modulo gives slots 520 and 8.',17,24)
note(427,'The 2019 CVP1 source already contains both failures. Counting grants beyond eight on pristine CBP gives 34 excess grants on INT and one on FP.')
footer(2,[('Component controls','scheduler/evidence/components.jsonl'),('Growth diagram','scheduler/figures/growth.svg'),('Bundled observations','crosscheck/README.md')])

header('Operand readiness','A zero in operand A hides a dependency in C','Two generated MADD records  •  Both fetched at cycle 0  •  Four-cycle class in the fixture')
# Horizontal event timeline; aligned labels are actual modeled cycles.
xs={10:355,14:571,18:787}
for cycle,x in xs.items():
    text(x-9,145,str(cycle),19,'Bold',MUTED)
    rule(x,177,x,323,'#d4dedc',1)
stages=[('Producer',185,10,14,TEAL),('Consumer, stock',238,10,14,RED),('Consumer, own-C guard',291,14,18,TEAL)]
for label,y,a,b,color in stages:
    text(47,y-9,label,17,'Bold')
    rule(xs[a],y,xs[b],y,color,6)
    for cx in (xs[a],xs[b]):
        fill(color)
        pdf.circle(cx,H-y,5,fill=1,stroke=0)
text(349,329,'Segment runs from ALU start to result-ready cycle.',14,'Body',MUTED)
para(47,366,866,'The second MADD reads X1 through C. With A = RFZERO, stock skips RF[1] = 14 and starts at 10. Checking C restores the true wait.',18,26)
note(430,'The full INT and FP scans found zero triggering pieces. The ISA examples establish a legal dependency. The official trace producer’s treatment of that sequence remains unknown.')
footer(3,[('ISA and trace reachability','operands/README.md'),('Stock events','operands/raw/madd_C.obs.txt'),('Guard control','operands/raw/madd_C.fixedobs.txt')])

header('Store timing','The store searches L1 before retirement','The upstream output describes a commit-time lookup. Its driver calls L1.access(exec_cycle, …).')
table(45,145,['Default sample','Early store lookups','Total stores','First exec → retire'],[
    ['INT','201,647','210,858','3,294 → 3,508'],
    ['FP','153,026','164,773','2,601 → 2,821']
],[190,240,174,265],46,18)
para(46,298,866,'For INT store 165, changing the lookup timestamp moves line availability from 3,509 to 3,723. Across the full run, 13 conditional directions differ and total misses fall from 264 to 261.',19,29)
note(421,'The intervention changes one access argument. The first differing predictor-table entry and the contribution of store 165 to later branches remain unresolved.')
footer(4,[('Source and dynamic sequence','cache/stores.md'),('Store observations','cache/evidence/store.json'),('Same-executable control','cache/evidence/store-control.json')])

header('Counterfactual experiment','Lane and store timing interact on INT','CycWpPKI counts wrong-path cycles per thousand instructions. All eight cells use the same executable.')
table(45,144,['Store lookup','Lane model','INT cycles','INT CycWpPKI','FP cycles','FP CycWpPKI'],[
    ['Execution','Stock','338,411','34.3978','192,691','61.5440'],
    ['Execution','Absolute map','338,409','34.3958','192,689','61.5420'],
    ['Retirement','Stock','338,044','32.9991','194,375','63.7891'],
    ['Retirement','Absolute map','338,082','32.9961','194,373','63.7871']
],[163,161,138,145,123,136],40,16)
para(46,366,856,'On INT, changing only lane semantics saves 2 cycles with execution-time stores and costs 38 with retirement-time stores. The difference of differences is 40 cycles.',18,26)
note(429,'The reported half-window covers each entire bundled trace. These measurements establish a change in score fields on these inputs. Published competition rankings remain untested.')
footer(5,[('Factorial comparison','crosscheck/README.md'),('Raw rows and executable ID','crosscheck/factor.json.gz')])

header('B-Fetch integration','Feedback arrives before its modeled cause','Single static load PC 0x1020  •  N = 1  •  Threshold 3 across three confidence counters')
table(45,145,['C++ host order','Modeled cycle','Consequence'],[
    ['Load step, seq 70','222','Demand uses prefetched block 16805888.'],
    ['Same host step','Fetch 211','Feedback changes each bank from 0 to 1.'],
    ['Next branch, seq 71','216','Gate reads 1 + 1 + 1 and passes as ordinary.']
],[245,175,447],41,16)
para(47,323,853,'At cycle 216, the cycle-222 use is still in the future. Excluding it leaves 0 + 0 + 0, so the ordinary gate fails. N = 1 can still admit the request as a marked probe.',18,26)
note(423,'On this 1,802-instruction loop, 58 of 177 gate decisions disagree with time-ordered replay. In a live timing intervention, useful probes change from 29 to 15.')
footer(6,[('Call chain and states','cache/feedback.md'),('Cycle diagram','cache/figures/feedback-cycles.svg'),('Raw capture','cache/evidence/compact.json')])

header('Predictor state','What an allocator fill can establish','Two artifacts support different levels of historical attribution.')
rule(472,151,472,407)
text(48,155,'Frozen project RUNLTS v5',20,'Bold',TEAL)
para(48,208,391,'On bundled FP with B-Fetch and finite bandwidth, changing the fill before construction produces 22,489 or 20,509 prefetch issues.',17,26)
para(48,322,391,'Total cycles change from 158,056 to 158,137. The exact project member and its introducing source are unresolved.',17,26)
text(497,155,'Public secondary reconstruction',19,'Bold',TEAL)
para(497,208,402,'A one-byte change sets NewlyDecay to 256 instead of 0. At cycle 9,527 the direction predictions first disagree.',17,26)
para(497,322,402,'Explicitly initializing that member restores 1,075 misses in both fill arms. The original 2025 submission bytes were unavailable.',17,26)
note(424,'Separately, a project TAGE lookahead updates the shared random seed. Restoring it at the private-walk boundary changes FP fetch misses from 1,167 to 1,172.')
footer(7,[('Frozen executable evidence','predictor/README.md'),('Secondary-source controls','predictor/public-sources.md'),('Shared RNG path','predictor/figures/rng.svg')])

header('Historical experiments','The workload selection changes the estimate','Archived oracle runs  •  Geometric mean of per-trace IPC ratios  •  Full simulation')
table(45,145,['Cohort','Retry off / no PF','Retry on / no PF','Retry on / retry off'],[
    ['Top 16 enabled gains','+4.27%','+22.75%','+17.73%'],
    ['Remaining 89','+0.21%','−0.65%','−0.85%'],
    ['All 105','+0.81%','+2.60%','+1.78%']
],[267,192,192,217],43,17)
para(47,336,860,'The reported 4% and 23% use no prefetching as their common reference. All 16 selected traces rank among the largest enabled gains. On all 105, the final-epoch retry-on/off comparison is +0.90%.',17,26)
note(430,'The archived arms cross build tags and shadow settings. Their matched counts support historical reconstruction. A fixed cohort and identified rebuilds are needed for a causal retry estimate.')
footer(8,[('Archive analysis','experiments/README.md'),('Paired traces and windows','experiments/oracle-windows.csv'),('Archived input identities','experiments/inputs.csv')])

header('Scope of the evidence','What can be used in the next decision','Component failures, bundled score changes and historical claims have different evidence requirements.')
items=[
 ('Upstream simulator','Default execution exceeds lane width and searches many store lines before retirement. The new absolute-cycle ledger and store intervention reproduce the timing effects.'),
 ('B-Fetch research','Future cache feedback changes filter decisions. Missing initialization and shared predictor state add independent sources of variation to selected configurations.'),
 ('Competition results','The two scoring tracks use arithmetic means of BrMisPKI and CycWpPKI. Testing both bundled traces cannot determine final scores across predictors on the full evaluation set.'),
 ('Historical conclusions','Preserve the archived ratios and their cohort definitions. Re-estimating architectural benefit requires correction controls, explicit measurement windows and paired build identities.')
]
for j,(title,s) in enumerate(items):
    y=145+j*83
    rule(44,y,914,y)
    text(46,y+12,title,17,'Bold',TEAL)
    para(273,y+9,632,s,16,23)
footer(9,[('Competition methodology','upstream/README.md'),('Historical impact matrix','experiments/impact.md'),('Source and maintenance history','upstream/lineage-and-reports.md')])
pdf.save()
