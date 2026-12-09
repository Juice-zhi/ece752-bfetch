# Reading the probe counters

This table records the historical checkpoint contract. The corrected simulator reports terminal queue occupancy, cache-resolved and pending outcomes, data-consuming loads, and timely use separately. A B-Fetch owner at PC zero trains its own banks. [Corrected B-Fetch contract](../../remediation/simulator/bfetch.md) · [Cache and reporting contract](../../remediation/simulator/cache.md)

The simulator prints a cumulative B-Fetch section at the end of the trace. Raw counters count events unless labeled PCs or cycles. `scripts/parse_logs.py` maps each `Retry` line to a `retry_` CSV column. A blank field in an archived log means that binary did not report the metric. Keep blanks distinct from measured zeros.

| Log label following `Retry` | What increments it | Useful denominator |
|---|---|---|
| `blocked candidates` | A generated primary or spatial candidate fails the active filter's threshold. Includes candidates later admitted as probes. | All B-Fetch candidates |
| `opportunities` | A blocked candidate reaches the active retry sequencer (`N > 0`). | Blocked candidates |
| `eligible` | The opportunity advances the global phase to its terminal value. The original “Candidates let through as filter probes” counts the same event. | Opportunities |
| `recent duplicates`, `queue duplicates`, `queue full` | First applicable ordinary admission check rejects an eligible candidate, in the listed order. | Eligible |
| `queued` | An eligible candidate enters the normal prefetch queue. | Eligible |
| `LDST putbacks` | A temporary issue attempt fails and the request returns to the queue head. One request may contribute multiple times. | Queued probes, for events per enqueue |
| `expired` | The age window elapsed without a free LDST slot. | Queued |
| `issued` | A probe consumes a free LDST slot and requests its line from L1. Includes redundant hits. | Queued |
| `L1 redundant` | An issuing probe finds an existing L1 tag, including a block pending arrival. It neither takes ownership nor trains the filter. | Issued |
| `useful` | The first demand touch resolves a probe fill as useful. A late first touch still qualifies. | Useful + unused evictions, for resolved-fill usefulness |
| `unused evictions` | The probe's line is evicted untouched. This is the unsuccessful-fill outcome with negative feedback. | Useful + unused evictions |
| `score increases`, `score decreases` | Probe feedback changes the producer's summed confidence in the respective direction. Counts update events, not the number of bits or banks changed. Saturated updates need not move the score. | Useful or unused evictions, respectively |
| `blocked to allowed`, `allowed to blocked` | The update by this probe crosses the threshold for its producer's current PC hashes in the indicated direction. Multiple pending requests can generate a later crossing in either direction. | Useful or unused evictions, respectively |
| `recovered PCs` | Distinct producer PCs for which probe feedback caused a blocked-to-allowed crossing. Repeated crossings by one PC count once. | Report as a distinct count; crossing events give events per recovered PC |
| `recovered PCs later allowed` | Distinct recovered PCs observed subsequently passing the ordinary filter. The pass can still lose resource arbitration. | Recovered PCs |
| `memory requests`, `memory wait cycles` | Probe-origin requests that miss through the last level, and their accumulated bandwidth reservation delay. | Issued probes for miss fraction; direct memory requests for mean delay |

**Conservation checks.** With retry enabled, opportunities minus eligible counts the negative eligibility decisions. With retry disabled there are zero eligibility decisions. The existing filtered-candidate counter counts candidates actually discarded at the confidence gate. Add it to eligible to recover blocked candidates. Eligible equals recent duplicates + queue duplicates + queue full + queued. Queued minus expired minus issued gives probes still in the queue. Issued minus L1 redundant minus useful minus unused evictions gives probes without a resolved outcome at the reporting boundary. The simulator does not turn such an outcome into negative feedback. Rates with a zero denominator are undefined.

**Traffic.** Direct traffic is `issued` at L1 and `memory requests` at main memory. Multiply the latter by the configured last-level cache line size for modeled direct read-transfer bytes. The sample defaults are 64 bytes at L1 and 128 bytes at L3, so each last-level reservation represents one 128-byte block in these runs. The bandwidth model delays requests and counts stalls. It has no bandwidth-refusal event. An expired probe lost its LDST issue window and cannot in general be labeled a DRAM-bandwidth rejection. Measure the **net** effect by differencing total B-Fetch issues, per-level prefetch accesses/misses and total memory traffic across matched `probe=N` and `probe=0` runs. When `-W` is disabled, the shared bandwidth object's total request counter is absent. Use the appropriate cache-level miss counts when estimating traffic and state which streams they include.

**Aliasing and causality.** Feedback trains the banks addressed by the original representative load PC, even if the MHT now holds a different entry. The crossing metrics describe that PC at feedback time. They do not enumerate incidental changes to other PCs whose hashes overlap. The later-pass count is temporal evidence about a previously recovered PC. Intervening feedback can also affect it. IPC and traffic differences require paired simulations.
