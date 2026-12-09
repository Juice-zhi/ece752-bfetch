#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(git -C "$here" rev-parse --show-toplevel)
mods=$(realpath "$1")
dest=$(realpath -m "$2")
tmp=$(mktemp -d)
ln -s "$mods" "$tmp/node_modules"
cp "$root/docs/retry/diagrams/render.mjs" "$tmp/"
node "$tmp/render.mjs" "$here" "$dest"
python3 "$here/portable.py" "$dest"
"$mods/.bin/wavedrom-cli" -i "$here/grants.json" -s "$dest/grants.svg"
