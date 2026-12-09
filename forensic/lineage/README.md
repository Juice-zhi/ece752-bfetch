# Source reconstruction

The supplied workspace was clean on `retry-probe` at 131fb6204a4ab1305c928ee29dc9df294fe3e66d. Fetch and push URLs identified https://github.com/Aidan-Liaw/ece752-bfetch.git. The assigned branch was absent locally and in the server ref listing. The fetched audit head was 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb, tree 7247e89d959971ed53464f96d997bbf42710fd59. We created a clean worktree at that commit.

| Repository and revision | Relation |
|---|---|
| eric-rotenberg/CVP, d4cab874081139cf49a1862f59bd7610658bda55 | Public 2019 predecessor. Several scheduling and cache statements can be traced here. |
| eric-rotenberg/CVP, eaa83ef341f1f0de1954bbd68761cd9877513b9b | CVP2 release with prefetch infrastructure. Its Git graph is separate from CBP2025. |
| ramisheikh/cbp2025, 7c98b2db91c5085d581a7ad5f6f640591c3491d8 | First CBP infrastructure snapshot. Its parent contains no corresponding implementation. Multiple statements have CVP equivalents. |
| ramisheikh/cbp2025, 607496629452740887dc1b90a46834cc90dda1e0 | Import reference. Direct HEAD and refs/heads/main reads both resolved here. |
| Aidan-Liaw/ece752-bfetch, 9dd961f14ff42f6145f684d0d5489df379c98d49 | Root of visible project history, already integrated. Earlier integration history is unavailable. |
| Aidan-Liaw/ece752-bfetch, 1700180f864a2bc9a36183a3c2252bf6605d7f79 | Baseline. Its complete simulator subtree matches the project root. Intervening commits added credits, executable mode, results and tools. |
| Aidan-Liaw/ece752-bfetch, 131fb6204a4ab1305c928ee29dc9df294fe3e66d | Child of baseline. Six simulator files changed to validate the period, track phase and propagate measurement state. |
| Aidan-Liaw/ece752-bfetch, 2e66acc75fe64261ed25cd164c0432658b31a84f through 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb | Evidence commits. Simulator tree stays 41391822f5597dfa3b9b011041286e6a79637382. |

Of 126 paths, 111 have identical contents and mode, one differs only in mode, 12 have modified contents and two exist only in the integrated simulator. The manifest compares Git objects before checkout filters and includes independent SHA-256 digests. The complete full-index diff generated below has SHA-256 `f61c0fdefe37fddcc0cbbcd0c1f29436b77fbd8532ddf4e1dc524bf6a3ee7fd0`.

```sh
u=$(mktemp -d)
git clone --quiet https://github.com/ramisheikh/cbp2025 "$u/cbp"
git -C "$u/cbp" ls-remote origin HEAD refs/heads/main
python3 forensic/lineage/compare.py "$u/cbp" --diff-dir "$u/diff" > "$u/import.tsv"
cmp "$u/import.tsv" forensic/lineage/import-files.tsv
sha256sum "$u/diff/upstream-to-import.patch"
git diff --find-renames 9dd961f 1700180 -- cbp2025
git diff --find-renames 1700180 131fb62 -- cbp2025
git diff --exit-code 131fb62 0449ce4 -- cbp2025
git -C "$u/cbp" log --follow -p -- lib/resource_schedule.cc
```

[File identities](import-files.tsv) · [Project commits](project-history.tsv) · [CBP commits](upstream-history.tsv) · [Predecessor and public reports](../upstream/lineage-and-reports.md) · [CBP source](https://github.com/ramisheikh/cbp2025/tree/607496629452740887dc1b90a46834cc90dda1e0) · [Project root](https://github.com/Aidan-Liaw/ece752-bfetch/tree/9dd961f14ff42f6145f684d0d5489df379c98d49)
