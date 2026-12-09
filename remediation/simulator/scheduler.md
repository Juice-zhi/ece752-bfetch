# Execution lane reservations

## Decision before implementation

The LDST scheduler represents one shared issue width for demand memory instructions, stride prefetches and B-Fetch requests. The ALU scheduler has its own width. The caller supplies the arbitration order. For a positive width, an absolute cycle holds at most that many grants across all clients. A query reads the earliest possible cycle given existing grants. A reservation commits one slot in the earliest admissible cycle, within an inclusive delay bound. A failed reservation and a query leave all claims intact. Advancing the oldest possible arrival retires exactly the claims strictly before the new lower bound. MAX_CYCLE denotes failure and lies outside the valid issue domain. No future retirement, register value, cache tag, or measured statistic participates in this component.

At the checkpoint the dense array grows to multiples of 256 and uses a mask as an index. The mask aliases slots at depth 768. Changing the mask also changes the location of live cycles on a power-of-two expansion, even when both masks independently implement modulo correctly. Copying physical indices preserves neither the old cycle identity nor the intended capacity. The imported and audited implementation have identical Git blob `e8f854db9fd9c86c433ccb806347d1af2ab9f360`. [Audit and controlled observations](../../audit/hardware/README.md) · [Index definition](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/resource_schedule.h#L25-L26) · [Resize, lookup and expiry](https://github.com/Aidan-Liaw/ece752-bfetch/blob/0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb/cbp2025/lib/resource_schedule.cc#L41-L119)

We use an ordered sparse table keyed by absolute issue cycle. Growth adds an occupied cycle, and expiry erases an ordered prefix. Looking up an empty distant cycle requires no allocation and puts no bound on the separation of live cycles. A corrected dense ring with absolute-cycle remapping was also examined in the audit. It makes a distant reservation proportional in memory to the distance from the oldest live cycle and needs a separate overflow policy near the end of the timestamp domain. The sparse table trades a tree lookup and host allocation on first reservation for direct cycle identity. The storage complexity is proportional to occupied live cycles. Each lane grant still costs one unit of the modeled cycle's issue width. The table is host accounting for that existing model. A hardware design would arbitrate ready demand and prefetch queues against its execution lanes on each cycle.

This contract constrains capacity. Validating the cycles on which requests become eligible, and the caller's ordering among requests that become eligible together, also requires a test at the simulator entry point. An oracle for the table alone cannot establish those properties.

## Verification receipts

| Witness | Checkpoint behavior | Corrected behavior |
|---|---|---|
| Width 1, reserve 256, grow with 513, reserve 256 again | Grants cycle 256 twice | Refuses second reservation |
| Width 1, empty during growth to cover 512, then reserve 0 and 256 | Refuses distinct cycle 256 | Grants both distinct cycles |
| Width 8, all lanes in use at 256 before growth | Audit granted 16 at cycle 256 | All eight claims survive, ninth refused |
| Audit absolute-cycle differential, 80,000 operations | 14,462 query and 34,891 reservation disagreements, first at operation 2,400 | Zero disagreements |
| Separate calendars for individual physical lanes, 288,000 operations | Additional corrected-model control | Zero disagreements at widths 1, 2, 3, and 8 under optimized and ASan/UBSan builds |
| Eight complete traces of independent integer operations, one fetch bundle | 771 ops, width 1, 771 cycles, violates 781-cycle minimum | 781 cycles, all eight cases exactly equal closed form |
| One-lane, 100k INT prefix, forced initially suppressed candidates, matched period 0/64 | 112,168 / 113,203 cycles | 106,443 / 106,443 cycles with only scheduler changed |

The closed form is 10 cycles of pipeline fill plus ceiling(instructions/ALU lanes) for independent one-cycle integer operations in a single fetch bundle. Seventeen instructions give a negative control below ring growth. In the stressed prefix, changing the scheduler removes the apparent 1,035-cycle penalty before any other component changes. This validates the audit sensitivity with a different scheduler implementation. Among 18 synthetic load/ALU chain decompositions, the independent implementation matches the audit's reindexed counts in all 18. For example, 1,200 dependent hot loads with one LDST lane fall from 5,037 to 5,023 cycles, while 1,200 dependent cold loads remain at 259,211. All scheduler-only complete executions deliberately retain the checkpoint's cache and event ordering. They isolate the source of a discrepancy and do not estimate a corrected performance effect. [Pressure receipts](evidence/scheduler-pressure.txt) · [Prefix summary](evidence/scheduler-prefix.txt) · [Full prefix reports with input and executable identities](evidence/scheduler-prefix.json.gz) · [Closed-form original](evidence/lane-throughput-checkpoint.txt) · [Closed-form scheduler only](evidence/lane-throughput-scheduler-only.txt)

The regression driver compiles two single-defect historical variants in temporary directories. Fixing the historical index alone passes the alias witness and fails the growth witness. Remapping live absolute cycles alone has the inverse signature. Two mutations of the corrected source make a query reserve a lane, or expire the base cycle inclusively. Their designated controls fail on the changed behavior. Directed checks also exercise a full final issuable cycle, overflow of a finite search deadline, large time gaps, stale queries, backwards advancement and zero-width construction. The sanitizer check uses both AddressSanitizer with leak detection and UndefinedBehaviorSanitizer. [Raw component and mutation results](evidence/scheduler.txt) · [Directed tests and independent lane calendars](tests/scheduler.cc)

Run from the repository root. These commands create fresh executables in a temporary directory. The checkout and its existing simulator binary can remain in place. The source change is exactly the difference in the two named library files against the pinned checkpoint.

```sh
python3 remediation/simulator/tests/check_scheduler.py
s=$(mktemp -d)
git archive 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb cbp2025 | tar -xf - -C "$s"
make -s -C "$s/cbp2025" -j2 cbp
cp "$s/cbp2025/cbp" "$s/original"
make -s -C "$s/cbp2025" clean
cp cbp2025/lib/resource_schedule.{cc,h} "$s/cbp2025/lib/"
make -s -C "$s/cbp2025" -j2 cbp
sha256sum "$s/original" "$s/cbp2025/cbp"
python3 remediation/simulator/tests/lane_throughput.py "$s/original" --checkpoint
python3 remediation/simulator/tests/lane_throughput.py "$s/cbp2025/cbp"
python3 audit/hardware/pressure.py "$s/original" "$s/cbp2025/cbp"
bash audit/hardware/prefix.sh "$s/original" "$s/cbp2025/cbp" "$s/prefix" 0
git diff 0449ce48fe5c93c5ebd7d3b100be069fb1fb34bb -- cbp2025/lib/resource_schedule.{cc,h}
```

The scheduler prototype and both isolated binaries used GCC 14.2.0 and libstdc++ on x86-64 Linux. Differential event choices use fixed Mersenne Twister seeds 752, 2025 and 24301 and modulo operations on generator outputs. The dedicated historical oracle uses seed 752. Native traces use the simulator's reset defaults. All instruction/cycle counts cover the complete small input or specified prefix. The per-lane reference records accepted cycle sets per physical lane, computes each lane's first gap, and selects the minimum. It uses the expected response to evolve its state even if the implementation differs.

The final integrated core also reaches the closed-form cycle count in every independent-ALU case. The same driver runs against the normally built `cbp2025/cbp`. [Integrated executable identity and counts](evidence/lane-throughput-integrated.txt)
