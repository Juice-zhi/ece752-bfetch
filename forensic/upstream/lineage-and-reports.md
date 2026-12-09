# Public source history and prior reports

The fetched upstream main ref was `607496629452740887dc1b90a46834cc90dda1e0`, tree `366bfd668e6ce675538a4cf05d2e9b899da91293`. This is the named import revision. No subsequent main revision was advertised. Git returned seven heads and no tags. The 49 commits reachable from those heads include maintenance branches; later separately advertised PR heads include work outside main. Neither commit messages nor the identities attached to these commits establish who wrote earlier code. [Remote heads](evidence/remote-heads.tsv) · [Ancestry and dates](evidence/upstream-commits.tsv) · [PR heads](evidence/pr-heads.tsv)

## A predecessor with independently matching blobs

| Public source | What the code establishes |
|---|---|
| CVP1 source tag cvp1v6, d4cab874081139cf49a1862f59bd7610658bda55, 2019-12-25 | Fixed 256-slot increments, bitmask indexing and copying the old array at unchanged offsets. Single-argument schedule API. Empty destructor in both cache and schedule. Cache access computes future availability and installs the tag immediately. Ordinary B and C sources read their own validity/registers. This snapshot has no separate PF access/miss counters. |
| CVP2 release eaa83ef341f1f0de1954bbd68761cd9877513b9b, 2020-11-15, direct child of d4cab874 | Adds bounded scheduling and try_schedule. Introduces two uninitialized cache PF counters at the same commit that introduces their measurements. Cache and scheduler blobs match the first CBP infrastructure exactly. |
| CVP tag cvp2v2.2, 6620860424c0874b70d23f543b1fe6e13b0f1e54, 2021-01-07 | Both cache files and scheduler files retain the CVP2 blob IDs. Readiness code still checks each operand independently. This is a later public comparison point with different register/trace conventions. |
| CBP 7e05549d5e7cc153301414660f1a3d547ba484f5 → 7c98b2db91c5085d581a7ad5f6f640591c3491d8 | Parent contains only README. The child adds the infrastructure. Its scheduler and cache source identities establish direct reuse of the CVP2 file content. CBP adds the mismatched register guard to both execution paths somewhere before or at this snapshot. No Git ancestry connects CVP to CBP to identify the editing step. |
| CBP 607496629452740887dc1b90a46834cc90dda1e0 → project 9dd961f14ff42f6145f684d0d5489df379c98d49 | Two scheduler files are byte-identical. The cache and driver already differ in the integrated import. The repository and path change at import. Baseline, retry and audit file hashes are tabulated below. |

[CVP scheduler, 2019](https://github.com/eric-rotenberg/CVP/blob/d4cab874081139cf49a1862f59bd7610658bda55/lib/resource_schedule.cc#L41-L86) · [Mask definition](https://github.com/eric-rotenberg/CVP/blob/d4cab874081139cf49a1862f59bd7610658bda55/lib/resource_schedule.h#L25-L26) · [CVP2 changes](https://github.com/eric-rotenberg/CVP/commit/eaa83ef341f1f0de1954bbd68761cd9877513b9b) · [CVP2 readiness](https://github.com/eric-rotenberg/CVP/blob/6620860424c0874b70d23f543b1fe6e13b0f1e54/lib/uarchsim.cc#L397-L408) · [First CBP infrastructure](https://github.com/ramisheikh/cbp2025/commit/7c98b2db91c5085d581a7ad5f6f640591c3491d8) · [Cross-repository Git and SHA-256 file identities](evidence/source-identities.tsv) · [CVP counter introduction diff](evidence/cvp-cache-counters.diff)

Organizers advertised CVPv6 in October 2018. The direct historical kit link returned HTTP 403 to the execution environment and the web reader could not return ZIP contents. CVP's official Git tag cvp1v6 is independently accessible. A separate May 2018 v5 mirror contains a compiled archive (SHA-256 4d762b1ea663c4e7e3e6fbf7ef82ec222051f3ba7984c84e12b1ba1733864d11) containing cvp.o, parameters.o, uarchsim.o and cache.o. Its README mentions the window and width. That evidence cannot establish identity with the later scheduler implementation or date the source edit to 2018. [CVP1 rules and archive](https://microarch.org/cvp1/cvp1online/rules.html) · [2018 mirror](https://github.com/rileytuttle/valuePrediction/tree/88ca12c6df04ce46935f4718384b6ba59135aa8a/cvp1_sim_v5_noboost) · [CVP histories](evidence/cvp-commits.tsv)

## Maintenance and search coverage

On the review date the GitHub provider returned no issue-only results for `repo:ramisheikh/cbp2025 is:issue` and fourteen PRs for the corresponding PR query. The 14 PR IDs matched Git's advertised pull heads. Search also covered CVP issue titles/bodies, the CBP organizer site/remarks, targeted public web queries for RFZERO, register readiness, resource_schedule, scheduler, cache replacement, uninitialized history and errata, and searches restricted to the competition Google Group. The latter queries did not yield discussion of the audited failure sequences. Private or unindexed communications and unreviewed forks remain outside coverage. [Upstream issue search](https://github.com/ramisheikh/cbp2025/issues) · [Public PR index](evidence/pr-index.tsv) · [CVP issues](https://github.com/eric-rotenberg/CVP/issues) · [Competition group](https://groups.google.com/g/cbp2025)

| Prior public action | Scope of evidence |
|---|---|
| PR 3, e224bdc | Reports new[]/delete mismatch and a crash. Corrects deallocation in resize. Leaves cycle indexing and raw copy untouched. |
| PR 4, d6531c9 and 70071b1 | Discussion reports platform drift, UB in signed history shifts, and nondeterministic prefetch sorting. The patches change predictor history/seed types and sort comparator tie semantics. They do not establish deterministic initialization in a subsequently integrated separate predictor object. |
| PR 5 and PR 6 | Add contestant fetch and AGEN callbacks. Availability in the simulator's host data structures precedes some callbacks. |
| PR 7, aa68e07 and 9679c2d | Loop-predictor update behavior and reference results change. The source moves loop state into the history snapshot and revises speculative and repair paths. Earlier results cannot be assumed applicable to this implementation. |
| PR 8 and PR 9, a5aef29 | Legacy output denominator used piece/uop counts. Change uses architectural instruction count. The scored epoch columns use a separate output path. |
| PR 10–12 | Budget accounting, 192 KiB reference predictor and comments. The May source contains the scaled header. The default interface includes the 64 KiB header. |
| PR 13 and PR 14 | Additional predictor/analysis work is advertised in pull refs; these are outside the pinned main tree. |

[PR 3](https://github.com/ramisheikh/cbp2025/pull/3) · [PR 4 discussion](https://github.com/ramisheikh/cbp2025/pull/4#issuecomment-2686429379) · [Loop changes](https://github.com/ramisheikh/cbp2025/commit/aa68e070c1123a422fd69124ee1afc22d7c7315f) · [Legacy denominator](https://github.com/ramisheikh/cbp2025/pull/9) · [192 KB reference](https://github.com/ramisheikh/cbp2025/pull/11)

A GitHub repository search for `cbp2025 fork:only` returned 56 names. A targeted sample compared the default tips of PR contributors' forks, a hardware-oriented fork, an “exact” fork, and indexed variants. The scheduler source hashes in the nine inspected tips correspond to the pre- or post-delete[] CBP versions. All nine caches match May main. In particular the entire tree named karlmose/cbp2025_fixed (5c69c983…) matches May main. Its only advertised ref was main and its history consists of a single parentless “Init” commit dated 2026-03-05. A full tree diff against 6074966 was empty; tree 366bfd668e6ce675538a4cf05d2e9b899da91293 in both repositories. The fork evidence records absolute hashes so these checks can be repeated after the refs move. No reviewed public report specifically identifies the 256→512 live reservation remap, the depth-768 alias, or A-qualified B/C. This is a bounded search result. The project audit itself documents those observations. [Sample tip and blob identities](evidence/forks.tsv) · [Fixed-labeled snapshot](https://github.com/karlmose/cbp2025_fixed/tree/5c69c983a3dbbc4bbc5c820a6368e408096bb90c)

## Rights and reproduction

NCSU's 2019 per-file notice permits source and binary redistribution subject to retention, disclaimer and endorsement conditions. It appears on the scheduler, cache and much of the driving infrastructure. The trace reader carries the Unlicense and attributes its CVP origin. The bundled gzstream has an LGPL-2.1-or-later notice. spdlog identifies its MIT license and bundled fmt has its own notice. The May tree has no top-level license or distinct license statement in either reference TAGE header. No general redistribution license for the bundled trace files was identified in that tree. Publications, independent artifacts and the corpus may have separate terms. These identities and URLs support retrieval of the original bytes without repackaging the simulator, PDFs, competition inputs or predictor releases in this report. [NCSU notice](evidence/NCSU-license.txt) · [Trace reader](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/trace_reader.h#L1-L36) · [gzstream](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/gzstream.h) · [fmt notice](https://github.com/ramisheikh/cbp2025/blob/607496629452740887dc1b90a46834cc90dda1e0/lib/spdlog/fmt/bundled/LICENSE.rst)

```sh
git clone https://github.com/eric-rotenberg/CVP /tmp/cvp-forensic-history
git -C /tmp/cvp-forensic-history show-ref --tags
git -C /tmp/cvp-forensic-history diff d4cab874 eaa83ef -- lib/cache.cc lib/cache.h
git ls-remote --heads --tags https://github.com/ramisheikh/cbp2025
git ls-remote https://github.com/ramisheikh/cbp2025 'refs/pull/*/head'
git -C /tmp/cbp-rules-verification log --all -S 'my_instr_count > target_instr_count' -- lib/bp.cc
git -C /tmp/cbp-rules-verification log --all -p -- lib/resource_schedule.cc
git -C /tmp/cbp-rules-verification ls-tree 7c98b2d:lib resource_schedule.cc resource_schedule.h cache.cc cache.h
git -C /tmp/cvp-forensic-history ls-tree eaa83ef:lib resource_schedule.cc resource_schedule.h cache.cc cache.h
git ls-tree 9dd961f:cbp2025/lib resource_schedule.cc resource_schedule.h cache.cc cache.h
```
