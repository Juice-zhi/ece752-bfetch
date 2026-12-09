"""Render the two Mermaid diagrams with the pinned upstream project renderer.

Pass the temporary tool directory containing render.mjs and its npm dependencies.
Use explicit SVG presentation colors so slide importers also display the diagrams.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

here = Path(__file__).resolve().parent
colors = {
    'bg': '#ffffff', '_arrow': '#29424d', '_line': '#4a6675',
    '_node-fill': '#e8eff4', '_node-stroke': '#355067',
    '_text-muted': '#324b58', '_text-faint': '#abbac2', '_text': '#18282f', '_text-sec': '#324b58', '_group-hdr': '#edf2f5',
    '_inner-stroke': '#abbac2', '_group-fill': '#ffffff',
}
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(['node', Path(sys.argv[1]) / 'render.mjs', here, tmp], check=True)
    for path in Path(tmp).glob('*.svg'):
        source = path.read_text()
        source = re.sub(r'<style>.*?</style>',
                        "<style>text { font-family: 'DejaVu Sans', sans-serif; }</style>",
                        source, flags=re.S)
        source = re.sub(r' style="--bg:[^"]+"', ' style="background:#ffffff"', source, count=1)
        source = re.sub(r'var\(--([\w-]+)\)', lambda m: colors[m[1]], source)
        (here / path.name).write_text(source)
