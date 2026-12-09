"""Render the two observed policy discriminators from the compact four-instruction witness."""
import argparse
import gzip
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def render(record, out):
    records = json.loads(gzip.decompress(record.read_bytes()))["records"]
    selected = records[0]
    assert "resolved-prefix" in selected["args"] and "retirement" in selected["args"]
    events = {}
    for s in selected["events"]:
        fields = s.split()
        if len(fields) == 4 and fields[0] == "E":
            events[fields[1], int(fields[3])] = int(fields[2])
    times = sorted({events[k,i] for k in ("FETCH","PRED_TRAIN","CORE_HISTORY","BF_TRAIN","RETIRE") for i in (1,2,3)})
    assert len(times) >= 4
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width="820", height="273", viewBox="0 0 820 273")
    def text(x,y,s,size=15,**props):
        t = ET.SubElement(svg,"text",{"x":str(x),"y":str(y),"font-family":"DejaVu Sans, sans-serif",
                                      "font-size":str(size),"fill":"#192c40",**props})
        t.text=s
    ET.SubElement(svg,"rect",dict(width="820",height="273",fill="#fff"))
    text(16,29,"Branch table training, history publication and B-Fetch retirement",19)
    text(16,53,"Measured cycles for an older cache miss and three younger conditionals",14)
    step = 579 / (len(times)-1)
    for j,t in enumerate(times):
        x=190+j*step
        ET.SubElement(svg,"line",dict(x1=str(x),x2=str(x),y1="91",y2="229",stroke="#becbd4"))
        text(x,83,str(t),14,**{"text-anchor":"middle"})
    labels = dict(FETCH="F", PRED_TRAIN="T", CORE_HISTORY="H", BF_TRAIN="B", RETIRE="R")
    for i in (1,2,3):
        y=118+(i-1)*49
        text(16,y+5,f"Branch {i}",16)
        for j,t in enumerate(times):
            found = [labels[k] for (k,seq),cycle in events.items() if k in labels and seq == i and cycle == t]
            if found:
                x=190+j*step
                label=" ".join(found)
                w=len(label)*9+16
                ET.SubElement(svg,"rect",x=str(x-w/2),y=str(y-13),width=str(w),height="25",rx="4",fill="#d6e8ef")
                text(x,y+5,label,14,**{"text-anchor":"middle"})
    text(16,260,"F = fetch    •    T = TAGE tables    •    H = history    •    B = B-Fetch tables    •    R = retirement",14)
    ET.ElementTree(svg).write(out,encoding="unicode")


if __name__ == "__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("record",type=Path)
    ap.add_argument("output",type=Path)
    args=ap.parse_args()
    render(args.record,args.output)
