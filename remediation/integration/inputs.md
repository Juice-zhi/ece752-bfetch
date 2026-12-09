# Integration inputs and source overlap

The clean checkout of https://github.com/Aidan-Liaw/ece752-bfetch.git initially had HEAD at 131fb6204a4ab1305c928ee29dc9df294fe3e66d (retry-probe). Both origin URLs named the personal fork. The remote advertised the following exact tips and had no integrated-correctness ref when integration began. The assigned local branch was created at A.

| Workstream | Remote branch | Pinned Git commit | Changed paths from common audit |
| --- | --- | --- | ---: |
| Audit | retry-probe-audit | 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb | 0 |
| A | simulator-correctness | 403c777bc8640887124c3c8fabfff32e1ca5c812 | 132 |
| B | predictor-correctness | 56e8f2f00260ca076271dff1f4c7c1d7161f9e64 | 117 |
| C | campaign-integrity | cf91cf582542281e1ce7fb59e78f830dd9eda29c | 54 |
| D | forensic-provenance | 129efc06c51f850f8d52c5d67d4b88dc4ad24e62 | 451 |

Verified all six pairwise merge bases equal the audit commit. A/B intersections comprise cbp2025/Makefile, cbp2025/cond_branch_predictor_interface.cc and seven files under cbp2025/lib (Makefile, bfetch.h, bp.cc, bp.h, core_lookahead.h, trace_reader.h, uarchsim.cc). A/C intersects only at README.md. A/D, B/C, B/D and C/D have empty intersections. Counts include evidence and documentation. Reproduce against immutable commits with the script below. The input branches carry the archived binaries and sample traces. Integration builds go into scratch directories.

```sh
git remote get-url origin
git remote get-url --push origin
git ls-remote --heads origin
git status --porcelain=v1
audit=0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb
a=403c777bc8640887124c3c8fabfff32e1ca5c812
b=56e8f2f00260ca076271dff1f4c7c1d7161f9e64
git merge-base "$a" "$b"
comm -12 <(git diff --name-only "$audit" "$a" | LC_ALL=C sort) <(git diff --name-only "$audit" "$b" | LC_ALL=C sort)
```

The historical release and diagnostic executable identities, flags and reference commands are retained in [3A matched runs](../simulator/verification/README.md), [3B matched runs](../predictors/integration.md), [3C native transport](../campaign/native-smoke.md) and [3D source lineage](../../forensic/lineage/README.md). Rebuild identities must be taken from the actual local ELF. An existing binary in a reused cbp2025 directory can be stale. The committed executables under bin/ retain their historical identities.
