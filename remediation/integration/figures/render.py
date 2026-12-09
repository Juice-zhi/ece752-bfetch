"""Use the repository Mermaid renderer, then freeze CSS colors for static SVG viewers."""
import argparse
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
# These concrete colors match the renderer's configured theme.
COLORS = {
    "bg":"#ffffff", "_text":"#18282f", "_text-sec":"#324b58", "_text-muted":"#324b58",
    "_text-faint":"#c5c9cb", "_line":"#4a6675", "_arrow":"#29424d",
    "_node-fill":"#e8eff4", "_node-stroke":"#355067", "_group-fill":"#ffffff",
    "_group-hdr":"#f3f4f5", "_inner-stroke":"#e3e5e6", "_key-badge":"#e8eaeb"
}
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("renderer", type=Path, help="copy of docs/retry/diagrams/render.mjs beside its node_modules")
a = p.parse_args()
subprocess.run(["node", a.renderer, HERE, HERE], check=True)
for name in ("visibility","probe"):
    dest = HERE/(name+".svg")
    svg = dest.read_text()
    svg = re.sub(r"  svg \{.*?\n  \}", "", svg, flags=re.S)
    svg = re.sub(r"var\(--([a-z_-]+)\)", lambda m: COLORS[m[1]], svg)
    dest.write_text(svg)
