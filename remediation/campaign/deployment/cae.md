# Running on one CAE Linux workstation

Use an assigned or permitted Linux workstation and its allowed CPU, memory, storage and session budget. CAE documents terminal access via `ssh NETID@best-tux.cae.wisc.edu` and an inactivity limit for Linux lab sessions. Record the actual machine after login. A load-balanced login name can select a different machine on reconnect. Use one local worker pool on that machine. Use CHTC for queued jobs across hosts. Site guidance checked 2026-11-30 (America/Chicago). [CAE remote Linux access](https://kb.wisc.edu/106117) · [Session limits](https://kb.wisc.edu/77522)

## Install and identify the host

Run Bash. Supply the published campaign commit in `CAMPAIGN_COMMIT`. Repeat the revision check in subsequent sessions. The trace and results directories may be private. Create them outside the checkout. Choose disk space by quota as well as available blocks. Save completed trial directories and manifests to approved durable storage before the session ends. [CAE quota](https://kb.wisc.edu/cae/27883) · [CAE filespace](https://kb.wisc.edu/cae/8526)

```bash
set -eu
umask 077
: "${CAMPAIGN_COMMIT:?set to the full published Task 3C SHA}"
git clone --branch campaign-integrity --single-branch https://github.com/Aidan-Liaw/ece752-bfetch.git
cd ece752-bfetch
git checkout --detach "$CAMPAIGN_COMMIT"
test "$(git rev-parse HEAD)" = "$CAMPAIGN_COMMIT"
test -z "$(git status --porcelain)"
: "${CAMPUS_SCRATCH:?set to an existing writable private directory on this host}"
trial=$(mktemp -d "$CAMPUS_SCRATCH/bfetch.XXXXXXXX")
camp=$PWD/remediation/campaign
mkdir "$trial/tmp"
export TMPDIR="$trial/tmp"
{
  hostname
  date -u
  uname -smr
  cat /etc/os-release
  command -v python3
  python3 --version
  /usr/bin/python3 --version
  python3 -c 'import sys, zlib; assert sys.version_info >= (3, 9)'
  lscpu
  taskset -pc $$
  free -h
  df -hP "$trial"
  findmnt -T "$trial"
} > "$trial/host.txt"
```

Use a host-local result directory with functioning POSIX flock and atomic same-filesystem rename. Keep the authoritative manifest and backup separate from expiring scratch. For any network-mounted result directory, verify locking across two sessions and rename semantics on the actual mount before accepting concurrent writers. Use the host-local directory when that guarantee is unavailable.

## One bounded transport trial

This exercises the campaign worker and integrity checks with a controlled executable and bundled bytes. Use the same plan and asset hashes when comparing sites. A nonzero run or status exit needs investigation. On reconnect, recover the recorded `trial` path and rerun the same runner command against the same results directory.

```bash
python3 "$camp/manifest.py" demo --smoke --out "$trial/plan.json" --assets "$trial/assets"
sha256sum "$trial/plan.json"
python3 "$camp/runner.py" run "$trial/plan.json" "$trial/results" --assets "$trial/assets" --workers 2 --timeout 120
python3 "$camp/runner.py" status "$trial/plan.json" "$trial/results" --assets "$trial/assets"
```

## Native compatibility

The repository's build uses C++17, zlib and vendored components. Compile on an authorized host with the intended compiler and runtime. A CPU-specific build flag such as `-march=native` can require instructions absent on another x86-64 worker. Build with an explicit portable ISA baseline. Use a fresh source tree for each build to avoid the stale archive relink documented by the audit. Build the `cbp` target explicitly. RUNLTS requires separate source and validation. Record source SHA, build command and transcript, compiler, linker, zlib version and actual binary SHA. Inspect dynamic dependencies on a trusted project binary inside the intended runtime. Static linking avoids many user-space library dependencies but still requires compatible architecture, ISA and kernel. A dynamic executable requires the right ELF loader, glibc, libstdc++, zlib and any remaining libraries. Record their identities or pin a tested container by digest. Compare the complete canonical run identity when combining sites. [Project build and static link instructions](../../../docs/development.md) · [Audit build checks](../../../audit/verification/README.md)

```bash
: "${SIM_BIN:?path to the exact trusted native smoke or validated simulator executable}"
{
  g++ --version
  ld --version
  file "$SIM_BIN"
  readelf -hW "$SIM_BIN"
  readelf -lW "$SIM_BIN"
  readelf -dW "$SIM_BIN"
  readelf -VW "$SIM_BIN"
  sha256sum "$SIM_BIN"
} > "$trial/binary.txt"
if readelf -lW "$SIM_BIN" | grep -q INTERP; then ldd "$SIM_BIN" >> "$trial/binary.txt"; fi
```

Complete the [profiling procedure](profiling.md) before choosing a local worker limit. Keep fresh campus compatibility observations with the binary digest and host record. The synthetic smoke, archived native sample and a corrected-model performance pilot answer separate questions.
