#!/bin/bash
set -eu
mods=$(realpath "$1")
dest=$(realpath "$2")
root=$(git rev-parse --show-toplevel)
temp=$(mktemp -d)
ln -s "$mods" "$temp/node_modules"
cp "$root/docs/retry/diagrams/render.mjs" "$temp/render.mjs"
node "$temp/render.mjs" "$root/forensic/cache/figures" "$dest"
python3 "$root/forensic/cache/figures/portable.py" "$root/forensic/cache/figures" "$dest"
"$mods/.bin/wavedrom-cli" -i "$root/forensic/cache/figures/feedback-cycles.json" -s "$dest/feedback-cycles.svg"
