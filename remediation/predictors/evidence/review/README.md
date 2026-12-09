# Independent checks

The production tree is pinned at `477b6634eec531d5b67a62e2cc03e4f53daeb7cb`. The upstream, project baseline, initial checkout, compressed inputs and clean ELF identities are recorded in the [workspace record](workspace.txt).

**Incremental build.** The original Makefile silently leaves the executable stale after editing the included TAGE header. Its library prerequisite is order-only, so an edit to `bp.cc` reaches the archive but can still miss the executable. The paired regression inserts an observation marker in a temporary copy of each source, calls ordinary Make repeatedly and runs the synthetic trace. The corrected build emits both markers. An unmodified subsequent make retains the executable timestamp. [Output and ELF hashes](incremental.txt) · [Script](../../tests/incremental.py)

**Callback timing.** The diagnostic source snapshots are the same as the integration builds. A second probe logs one actual branch, including the architectural seed before and after the synchronous decode call and the prediction and execute stamps. Five lines per binary support the [rendered sequence](../../figures/timing.svg). Rebuild the integration stages and run the script with the base and candidate stage directories. [Raw records](callback-timing.txt) · [Script](../../tests/callback_timing.py)

**Compiler cross-check.** GCC 14.2 and Clang 19.1.7 each compiled the same directed state fixture at C++17 -O2. Running each with `MALLOC_PERTURB_=170` yielded byte-identical complete output, including the scratch/seed tests, ordered history comparison, older/younger recovery, paired trajectory and reset digest. The final Clang -O3 simulator produced byte-identical GCC reports for six oracle runs spanning the phased loop and both full samples, with shadow on and off. [Directed comparison](clang-gcc.txt) · [Six full native reports](clang-integrated.json.gz)

```bash
p=remediation/predictors/tests
s=$(mktemp -d)
for cxx in g++ clang++-19; do
    "$cxx" -std=c++17 -O2 -Icbp2025 "$p/tage_states.cc" -o "$s/states"
    MALLOC_PERTURB_=170 "$s/states" > "$s/$cxx.out"
done
cmp "$s/g++.out" "$s/clang++-19.out"
git archive 477b6634eec531d5b67a62e2cc03e4f53daeb7cb cbp2025 | tar -x -C "$s"
make -C "$s/cbp2025" -j2 cbp CC=clang++-19
python3 "$p/compiler_compare.py" "$s/cbp2025/cbp" "$s/clang-integrated.json.gz"
```
