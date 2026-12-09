"""Render frozen, standalone SVGs using the same npm packages as the audit."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def render(modules, output):
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        (temp / "node_modules").symlink_to(modules)
        runner = temp / "render.mjs"
        shutil.copyfile(ROOT / "docs/retry/diagrams/render.mjs", runner)
        subprocess.run(["node", runner, HERE, output], check=True)
    # Older SVG/PDF readers do not implement CSS color-mix/custom properties.
    # Resolve the exact palette used by the common renderer for these flowcharts.
    colors = {"--_arrow": "#29424d", "--_line": "#4a6675", "--_node-fill": "#e8eff4",
              "--_node-stroke": "#355067", "--_text": "#18282f", "--bg": "#ffffff"}
    for source in HERE.glob("*.mmd"):
        path = output / source.with_suffix(".svg").name
        svg = path.read_text()
        svg = re.sub(r' style="--bg:[^"]+"', '', svg, count=1)
        svg = re.sub(r'  svg \{.*?\n  \}', '', svg, count=1, flags=re.S)
        for key, color in colors.items():
            svg = svg.replace("var(" + key + ")", color)
        assert "var(" not in svg
        path.write_text(svg)
    for source in HERE.glob("*.json"):
        subprocess.run([modules / ".bin/wavedrom-cli", "-i", source, "-s", output / source.with_suffix(".svg").name],
                       check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("node_modules", type=Path)
    parser.add_argument("output", type=Path)
    a = parser.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    render(a.node_modules.resolve(), a.output.resolve())
