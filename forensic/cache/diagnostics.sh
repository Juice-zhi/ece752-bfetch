#!/bin/bash
set -eu
root=$(git rev-parse --show-toplevel)
suite="$root/forensic/cache"
history=$(realpath "$1")
for name in cvp1 cvp2 upstream 9dd961f14ff42f6145f684d0d5489df379c98d49 131fb6204a4ab1305c928ee29dc9df294fe3e66d; do
    src="$history/$name/lib"
    test -d "$src" || src="$history/$name/cbp2025/lib"
    exe="$history/$name/report"
    g++ -std=c++17 -O0 -g -I"$src" "$suite/diagnostics.cc" "$src/cache.cc" "$src/parameters.cc" -o "$exe"
    sha256sum "$exe"
    for byte in 0 1; do
        echo "$name byte=$byte"
        "$exe" "$byte"
    done
done
src="$history/upstream/lib"
exe="$history/upstream/leak"
g++ -std=c++17 -g -O0 -fsanitize=leak -I"$src" "$suite/diagnostics.cc" "$src/cache.cc" "$src/parameters.cc" -o "$exe"
sha256sum "$exe"
set +e
LSAN_OPTIONS=exitcode=17 "$exe" 0
rc=$?
set -e
echo "LeakSanitizer status $rc"
test "$rc" = 17
