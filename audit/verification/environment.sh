#!/usr/bin/env bash
# Run from repository root. Optional arguments: baseline ELF and statically linked revised ELF.
set -eu
uname -srm
. /etc/os-release
printf '%s\n' "$PRETTY_NAME"
g++ --version | head -1
ld --version | head -1
make --version | head -1
python3 --version
for p in binutils g++-14 libc6 libc6-dev libstdc++-14-dev make zlib1g-dev; do
  dpkg-query -W "$p"
done
for p in /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max; do
  test ! -e "$p" || cat "$p"
done
for f in cbp2025/cbp bin/cbp_runlts_v5 "$@"; do
  sha256sum "$f"
  file "$f"
done
sha256sum cbp2025/sample_traces/*/*.gz
git rev-parse 1700180:cbp2025 131fb62:cbp2025 2e66acc:cbp2025
git ls-tree -r --name-only 2e66acc | rg '(predictors/runlts|sample_traces/.+\.gz$)'
if test -d /proj/traces; then du -sh /proj/traces; else echo '/proj/traces absent'; fi
python3 -c 'import pandas, matplotlib, numpy; print("pandas",pandas.__version__,"numpy",numpy.__version__,"matplotlib",matplotlib.__version__)'
