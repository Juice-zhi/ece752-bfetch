#!/usr/bin/env bash
# Reproduce the incremental build hazard using an isolated copy of a built tree.
set -euo pipefail
repo=$PWD
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
cp -a cbp2025 "$scratch/"
cd "$scratch/cbp2025"
test -x cbp && test -s lib/libcbp.a
before=$(sha256sum cbp | cut -d' ' -f1)
sed -i 's/Retry L1 redundant :/AUDIT_MARKER Retry L1 redundant :/' lib/cache.cc
make cbp > "$scratch/build.log" 2>&1
after=$(sha256sum cbp | cut -d' ' -f1)
printf 'Old ELF %s\nIncremental make cbp ELF %s\n' "$before" "$after"
test "$before" = "$after"
strings lib/libcbp.a | rg 'AUDIT_MARKER' > "$scratch/lib-marker"
if strings cbp | rg 'AUDIT_MARKER' > "$scratch/elf-marker"; then exit 1; fi
mv cbp "$scratch/stale-cbp"
make cbp > "$scratch/relink.log" 2>&1
strings cbp | rg 'AUDIT_MARKER' > "$scratch/relinked-marker"
printf 'Explicit relink ELF %s\n' "$(sha256sum cbp | cut -d' ' -f1)"
cat "$scratch/lib-marker" "$scratch/relinked-marker"
