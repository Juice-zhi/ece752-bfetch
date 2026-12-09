"""Resolve the repository Mermaid renderer's CSS colors for SVG slide importers."""
import re
import sys
from pathlib import Path

palette = {
    "bg": "#ffffff", "_text": "#18282f", "_text-sec": "#324b58",
    "_text-muted": "#324b58", "_text-faint": "#77868b", "_line": "#4a6675",
    "_arrow": "#29424d", "_node-fill": "#e8eff4", "_node-stroke": "#355067",
    "_group-fill": "#ffffff", "_group-hdr": "#eef1f3", "_inner-stroke": "#cad1d4",
}
for source in Path(sys.argv[1]).glob("*.mmd"):
    file = Path(sys.argv[2]) / (source.stem + ".svg")
    svg = re.sub(r"<style>[\s\S]*?</style>", "<style>text{font-family:DejaVu Sans,sans-serif}</style>", file.read_text())
    for token, color in palette.items():
        svg = svg.replace(f"var(--{token})", color)
    # libpango and Chromium have slightly different advance widths.
    svg = re.sub(r'font-size="(\d+(?:\.\d+)?)"', lambda m: f'font-size="{float(m[1]) * 0.92:.2f}"', svg)
    assert "var(" not in svg
    file.write_text(svg)
