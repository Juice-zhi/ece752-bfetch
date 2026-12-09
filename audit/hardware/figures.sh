#!/usr/bin/env bash
# Usage: bash audit/hardware/figures.sh PATH_TO_NODE_MODULES EMPTY_OUTPUT_DIR
# Install the four npm packages as in docs/retry/diagrams/README.md lines 30-33.
set -euo pipefail
figures="$(git rev-parse --show-toplevel)/docs/retry/diagrams"
modules="$(realpath "$1")"
mkdir "$2"
dest="$(realpath "$2")"
node -v
node - "$modules" <<'JS'
const root = process.argv[2];
for (const n of ['mermaid','beautiful-mermaid','jsdom','wavedrom-cli']) {
    console.log(n, require(root+'/'+n+'/package.json').version);
}
JS
ln -s "$modules" "$dest/node_modules"
cp "$figures/render.mjs" "$dest/"
node "$dest/render.mjs" "$figures" "$dest/svg"
"$modules/.bin/wavedrom-cli" -i "$figures/pipeline-timing.json" -s "$dest/svg/pipeline-timing.svg"
for f in "$figures"/*.svg; do
    cmp "$f" "$dest/svg/$(basename "$f")"
    (cd "$dest/svg" && sha256sum "$(basename "$f")")
done
