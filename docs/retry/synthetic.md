# Synthetic verification

The fixture calls the production B-Fetch decode, register-write and commit hooks to train one-load blocks and emit candidates. The cache tests use real `cache_t::access` and `take_pf_feedback`. Short, constructed event sequences allow the expected probe owner, block address and filter decision to be checked individually. These are functional tests. They supply no IPC or workload-level benefit estimate. [C++ fixture](../../tests/retry.cc) · [Regression driver](../../tests/check_retry.py)

## Reproduction

From the repository root:

```bash
python3 tests/check_retry.py
```

The recorded run used `python3 tests/check_retry.py --evidence docs/retry/synthetic.json.gz`. Give a fresh output path to save a new record. The driver compiles with g++ 14.2.0, C++17, `-O2` and assertions enabled, and links the checkout's cache, parameter and resource scheduler sources. It runs two fresh processes, compares complete stdout, and checks the production counters against the expected events. Both processes exited zero and every assertion and counter comparison passed. The compressed JSON contains the shared raw stdout, exact compiler command, executable and source digests, kernel/platform and dirty working-tree status at verification time. [Run record](synthetic.json.gz)

No trace file or seed is used. The fixture uses a single-block oracle walk, a ready base register and a committed load with a learned zero offset, unless a case below explicitly delays the register write. The threshold is 3 and the initial bucket value is 2, except for the PC-zero case. PCs and addresses are constructed inputs visible in the fixture. The test groups cover the following expectations and observations.

| Case | Checks that passed |
|---|---|
| Initial confidence and repeated recovery | First and second ordinary candidates issued and were evicted without demand use. Four later probes issued. Two first demands and two unused evictions produced two blocked-to-allowed transitions, one allowed-to-blocked transition, and one distinct recovered PC subsequently admitted. A late first demand counted useful. A second demand on the same fill produced no feedback. |
| Global cadence and disabled mode | With two interleaved blocked PCs, allowed accesses from a third PC and changing cycle numbers, only blocked opportunities 64 and 128 were eligible at period 64. At period zero, 128 blocked candidates produced zero opportunities and zero probes. Delayed ordinary feedback could still restore admission. Disabling the filter produced ordinary admission even with period one. |
| Duplicate and saturation boundaries | At period three a recent duplicate consumed eligibility on opportunity three. Opportunity six issued. A useful probe returned after ordinary feedback saturated the counters at seven. It counted useful with zero score increase. Six decrements retained admission at sum three. The seventh suppressed the load. Unused feedback at zero stayed at zero in the lifecycle case. |
| MHT replacement and partial filter alias | One MHT entry forced the original load history out while its probe was outstanding. A redundant access under another issuer left the original L1 feedback owner intact. Reloading its address history exposed its recovered admission. A separate pair of PCs shared only the third filter index (716). One PC's positive feedback raised the other's sum from two to three, illustrating how an alias can recover independently of direct ownership. |
| PC-zero sentinel | With the filter initially blocked, a probe for PC zero filled L1 and counted useful on demand. It produced zero score increases or recoveries. The next candidate still required a probe. |
| Spatial candidates and register availability | A primary candidate and a positive spatial neighbor shared a generation cycle. At period two only the neighbor passed, under the primary's load PC. A younger register write becoming ready at calculation was unavailable at the earlier lookup. The addresses used the older value. Queue issue before the generation cycle failed. |
| Queue/LDST pressure | Of 103 eligible candidates, one matched an in-queue address outside the recent ring and one exceeded the full 100-entry queue. Of 101 enqueues, one was put back and expired. The reported issue count was 100. The fixture exercised a single occupied LDST lane through the inclusive 32-cycle window. |
| Memory bandwidth | Two distinct same-cycle misses traversed two cache levels and reserved two slots ten cycles apart with a ten-cycle bandwidth period. The probe pair recorded two probe memory requests and ten probe wait cycles. An ordinary pair incurred the identical completion delay with zero probe-specific requests and waits. |

The fixture explicitly invokes queue and cache callbacks to place feedback before or after a candidate. For the resource-expiry case it uses the production scheduler and invokes the queue's put-back and drop operations. Whole-simulator trace comparisons exercise the `uarchsim_t::drain_prefetches` integration. The single-entry MHT, tiny caches and injected feedback sequences serve only to make replacement, saturation and contention observable in short fixtures. [Trace verification](verification.md)
