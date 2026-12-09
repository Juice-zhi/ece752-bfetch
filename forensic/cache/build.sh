#!/bin/bash
set -euo pipefail
root=$(git rev-parse --show-toplevel)
suite="$root/forensic/cache"
up=$(realpath "$1")
dest=$(realpath -m "$2")
mkdir -p "$dest"
for v in up-clean up-log project-clean project-log project-invalid project-fence project-consumer; do
    mkdir "$dest/$v"
    if [[ $v == up-* ]]; then
        git -C "$up" archive 607496629452740887dc1b90a46834cc90dda1e0 | tar -x -C "$dest/$v"
        src="$dest/$v"
    else
        git -C "$root" archive 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb cbp2025 | tar -x -C "$dest/$v"
        src="$dest/$v/cbp2025"
    fi
    case "$v" in
        up-log) python3 "$suite/instrument.py" upstream "$src";;
        project-log) python3 "$suite/instrument.py" integration "$src";;
        project-fence) python3 "$root/audit/simulation/defer-feedback.py" "$src";;
        project-invalid) patch -s -p1 -d "$dest/$v" < "$root/audit/cache/invalid-first.patch";;
        project-consumer) patch -s -p1 -d "$dest/$v" < "$root/audit/cache/observe.patch";;
    esac
    make -j2 -C "$src" cbp >"$dest/$v.build" 2>&1
    sha256sum "$src/cbp"
done
