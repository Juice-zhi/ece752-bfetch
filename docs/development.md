# Building and testing B-Fetch on Linux

For new collection and current campus transport commands, use the [campaign engineering guide](../remediation/campaign/README.md). The original build, sample and pilot observations below provide development history.

Run the build and sample checks from the repository root. The checked-in CBP2025 integer and floating-point samples exercise the trace reader, pipeline, and predictors. They provide small architectural regression cases. They do not establish accuracy or speedup across the 105 training traces, or agreement with physical hardware. All measurements here used the bundled traces. No synthetic inputs or external corpus are required.

## Current build

The corrected simulator links OpenSSL's libcrypto, so a build needs `pkg-config` and `libssl-dev` on top of the packages listed below. `docker/Dockerfile` installs them. From the repository root, build the image and both simulators:

```bash
docker build -t cbp-dev docker
docker run --rm -v "$PWD:/proj" -w /proj/cbp2025 cbp-dev make -j8 cbp cbp_runlts
```

`cbp_runlts` links RUNLTS from `cbp2025/predictors/runlts/`. Earlier revisions lacked that directory because the ignore rule meant for the downloaded release also matched it. `scripts/run_corrected.sh` runs the study on the corrected simulator, and `scripts/corrected_summary.py` summarizes it. `scripts/run_rbias.sh` and `scripts/rbias_summary.py` do the same for RUNLTS with projected register values. The sample references in `scripts/check_sample_regression.py` and in the tables below come from the historical simulator. Its parser rejects the extra retry counters that the corrected simulator prints, so that script fails on the current build.

The test of RUNLTS's register projection links the real predictor. Plain and sanitizer builds both pass, the second with leak detection off because RUNLTS never frees its history buffers:

```bash
src=(remediation/integration/tests/projected_rbias.cc cbp2025/predictors/runlts/my_cond_branch_predictor.cc)
g++ -std=c++17 -O1 -g1 -Icbp2025 -Icbp2025/lib "${src[@]}" -o /tmp/projected-rbias && /tmp/projected-rbias
g++ -std=c++17 -O1 -g1 -no-pie -fsanitize=address,undefined -fno-sanitize-recover=all -Icbp2025 -Icbp2025/lib "${src[@]}" -o /tmp/projected-rbias-asan
ASAN_OPTIONS=detect_leaks=0 /tmp/projected-rbias-asan
```

`remediation/simulator/regress.sh` needs git, which the image lacks. Under WSL2 the ASan builds in `components.py` can also hang, because GCC 12's ASan allocator can collide with a randomized PIE executable. [corrected_study.md](corrected_study.md#checks) describes both problems. `results/rbias/regress/run.sh` runs the same steps inside the image with a workaround for each, and its header gives the command.

## Native build

The reference checkout was `1700180f864a2bc9a36183a3c2252bf6605d7f79` on Debian 13 (trixie), Linux 6.18.57, x86-64. The native Makefiles select C++17 and `-O3`, build the library with zlib support, and link `cbp` against `libcbp.a` and `libz`. spdlog and fmt are vendored.

| Component | Tested version |
|---|---|
| Compiler and native linker tools | Debian `g++-14` 14.2.0-19, `binutils` 2.44-3, `make` 4.4.1-2 |
| C/C++ and static-link development libraries | `libc6` and `libc6-dev` 2.41-12+deb13u4, `libstdc++6`, `libstdc++-14-dev`, `libgcc-s1`, `libgcc-14-dev` 14.2.0-19 |
| Compressed trace input | `zlib1g` and `zlib1g-dev` 1:1.3.dfsg+really1.3.1-1+deb13u1 |
| Sample checks and profiling | CPython 3.12.14, standard library |
| Upstream batch sample runner | Same Python, pandas 2.2.3, NumPy 2.3.5 |
| Offline HTCondor validation | Official `htcondor==24.0.24` CPython 3.12 Linux x86-64 wheel, in a separate virtual environment |

On Debian, the native package names are `g++ make binutils libc6-dev zlib1g-dev`. The deployment link step uses the static archives from these packages and the compiler's development dependencies. The existing Dockerfile describes the project's separate Debian Bookworm environment. The cloud checks ran natively.

```bash
make -C cbp2025 clean
make -C cbp2025 -j4 cbp
python3 scripts/check_sample_regression.py
```

The clean step matters after simulator library edits because the top-level Makefile may leave the old executable linked. The default `all` target also builds RUNLTS, whose project-modified source directory `cbp2025/predictors/runlts/` is missing from this revision and its history. The frozen x86-64 executable `bin/cbp_runlts_v5` supplies that predictor for the sample checks. Its SHA-256 is `a2586fbf6da34759d408a03d2a2da22ea490987aa13e919f229447d5ed892378`. Use the frozen binaries for historical experiment comparisons. RUNLTS predictions can vary across builds. [Design notes](bfetch_design.md)

## Deterministic sample checks

The regression starts a fresh simulator twice per case. Each invocation must exit successfully and match reference counters. The two runs must agree on all metrics extracted by the project's log parser. The TAGE-SC-L B-Fetch case uses the main experiment's `-b -N -B core -K brtc=4096,mht=2048,width=4` flags, including perfect core branch prediction and disabled stride prefetching.

| Bundled input and configuration | Instructions | Simulated cycles | Conditional mispredictions |
|---|---:|---:|---:|
| Integer, native TAGE-SC-L, default flags | 997301 | 338411 | 264 |
| Floating point, native TAGE-SC-L, B-Fetch | 997741 | 156792 | 1167 |
| Floating point, frozen RUNLTS v5, no prefetching (`-b -N`) | 997741 | 156854 | 1081 |

All six default regression runs passed. The frozen RUNLTS v5 **B-Fetch** configuration exposed a separate repeatability issue on the FP trace. Across ten launches of the same binary, five runs reported 1,080 conditional mispredictions, 26,293 lookaheads and 23,457 prefetches issued. Five reported 1,106, 26,109 and 18,553 respectively. All ten reported 156,580 cycles. This variation occurs within a single build on this host. Its cause is unresolved. To reproduce the strict comparison against the first observed result, run `python3 scripts/check_sample_regression.py --runlts-bfetch`. A pass on an individual invocation can occur. The default regression uses the no-prefetch RUNLTS configuration, which matched across six independent launches.

The original Python batch runner also reported two passes on its default configuration. To repeat that independent check from the repository root:

```bash
(
  cd cbp2025
  out=$(mktemp -d)
  python3 scripts/trace_exec_training_list.py --trace_dir sample_traces/ --results_dir "$out"
  cat "$out/results.csv"
)
```

Look for a `Pass` row for each of `sample_int_trace` and `sample_fp_trace`. The existing round, main and sensitivity shell drivers use corpus paths under `/proj/traces` and write to `/proj/results`. The checks above use the two sample files directly.

## Prepare a campus pilot

For a TAGE-SC-L pilot, link the native objects into a stand-alone Linux x86-64 executable. This avoids a common deployment failure on older workers. The cloud's dynamic `cbp` requires symbols through `GLIBC_2.38` and `GLIBCXX_3.4.32`. The frozen RUNLTS v5 executable requires `GLIBC_2.34` and `GLIBCXX_3.4.29`. Both dynamic executables also load `libz.so.1`. The static pilot ran locally with no ELF program interpreter or shared-library dependency. Two clean native builds produced the same SHA-256 for `cbp`: `fd065259b593d71162b45c35458b3648318b5cfb7f889a9206b95d12a345ed6f`. The static pilot digest was `575e6cba81b334280238a5ad2439a62c3fe20dd70a1e7b92aa8d0a08242afd8d`.

After the native build, run the following in Bash from the repository root. Keep the same shell for the validation step.

```bash
repo=$PWD
stage=$(mktemp -d)
g++ -static -o "$stage/cbp-static" \
  cbp2025/cond_branch_predictor_interface.o cbp2025/my_cond_branch_predictor.o \
  cbp2025/lib/libcbp.a -lz
cp cbp2025/sample_traces/int/sample_int_trace.gz scripts/sample.sub "$stage/"
cd "$stage"
file cbp-static
./cbp-static -b -N -B core -K brtc=4096,mht=2048,width=4 sample_int_trace.gz > pilot.out
grep -E '^(instructions |cycles |IPC |Lookaheads started)' pilot.out
```

Expected output includes **997301 instructions, 315435 cycles, IPC 3.1617, and 97348 lookaheads**. Only the binary and compressed input are needed by the worker. The identical command runs in an execution directory with no project tree, Python environment, or `/proj` mount.

**Offline submission check.** The cloud install script provides the official HTCondor Python bindings in `/workspace/.venvs/bfetch-htcondor`. To reproduce elsewhere with CPython 3.12, run `python3 -m venv "$stage/validator"` and `"$stage/validator/bin/python" -m pip install --only-binary=:all: 'htcondor==24.0.24'`. Use that interpreter in place of the cloud path below.

```bash
cd "$stage"
CONDOR_CONFIG=/dev/null /workspace/.venvs/bfetch-htcondor/bin/python \
  "$repo/scripts/check_sample_submit.py" > sample.ads
cat sample.ads
```

The validator uses HTCondor's own submit parser to generate a job ClassAd offline. It checks the job count, vanilla universe, executable, arguments, file transfer settings, input file, and numeric resource requests. It evaluates the requirements against example Linux x86-64, Linux AArch64 and Windows slots. The tested ad expands to one Linux x86-64 job, transfers the sample by basename, requests 1 CPU, 128 MiB memory and 32 MiB disk, and assigns stdout, stderr and event log names using the job ID. Replaying the executable, arguments and transferred input from that ad in a fresh local directory reproduced the pilot counters. The Python bindings suffice for this check without a scheduler or command-line client.

**CHTC.** Put `cbp-static`, `sample_int_trace.gz` and `sample.sub` together in a writable project directory on your assigned access point. From there, use `condor_submit -dry-run sample.ads sample.sub` with the site's configuration. For a live pilot, `condor_submit sample.sub` submits one job. Check the event log for normal termination with exit code zero and compare the counters in `sample.<cluster>.0.out` with the values above. Schedule simulations on an execution point. For a dynamic binary, use a matching execution environment or a site-supported container with the required libraries. [CHTC submission guide](https://chtc.cs.wisc.edu/uw-research-computing/htcondor-job-submission/) · [CHTC OS selection](https://chtc.cs.wisc.edu/uw-research-computing/os-request-htc/)

**UW–Madison CAE.** Use an authorized Linux x86-64 compute environment for the same staged pilot. Verify the host with `uname -sm`, retain executable permissions on `cbp-static`, and compare the integer trace counters. For source development, repeat the native build and regression on the target toolchain. For frozen RUNLTS use `ldd bin/cbp_runlts_v5` and its sample regression to check the target runtime. The campus access method, allocation policy and available toolchains depend on the assigned resources. Cloud validation covers the executable and transfer contract. A live CAE run and a CHTC job through the campus scheduler remain unverified. [CAE KnowledgeBase](https://kb.wisc.edu/cae/)

## CPU, memory and disk

The following measurements are for one simulator process per invocation on an AMD EPYC 9V45 cloud host with a 4-CPU quota and a 32 GiB memory limit. Run the profiler from the repository root. Use the same B-Fetch flags for all cells.

```bash
for binary in cbp2025/cbp bin/cbp_runlts_v5; do
  for sample in cbp2025/sample_traces/*/*.gz; do
    python3 scripts/profile_sample.py "$binary" "$sample"
  done
done
```

| Binary | Trace | Wall s | User CPU s | System CPU s | Peak RSS KiB | Final scratch bytes |
|---|---|---:|---:|---:|---:|---:|
| Native TAGE-SC-L | FP | 3.611 | 3.598 | 0.008 | 21112 | 1800839 |
| Native TAGE-SC-L | INT | 3.112 | 3.091 | 0.020 | 21972 | 1963940 |
| Frozen RUNLTS v5 | FP | 3.712 | 3.669 | 0.040 | 21884 | 1818984 |
| Frozen RUNLTS v5 | INT | 3.390 | 3.385 | 0.004 | 22704 | 1982085 |
| Static TAGE-SC-L pilot | INT | 2.992 | 2.986 | 0.005 | 21972 | 4490636 |

Each row is one observation. CPU and wall time cover simulator execution after staging. Peak RSS comes from the Linux child-process resource counters. Scratch size sums logical file lengths at exit for the executable, compressed trace, and combined output log. For the static pilot these occupied 3,082,728, 1,398,973 and 8,935 bytes respectively. Filesystem allocation, the build tree, shared libraries, and scheduler overhead are outside this measure. Re-run the profiler for larger inputs and use the job event log to size later submissions. The project reported memory exhaustion on `infra_8` with 22 concurrent jobs in 16 GB. [Experiment notes](../README.md)
