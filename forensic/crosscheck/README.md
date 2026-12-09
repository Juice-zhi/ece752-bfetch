# Independent check at the linked simulator interface

To test the scheduler observation independently of the audited ring implementation and the instrumentation that reads its slots, the linker redirects the resource constructor, `schedule` and `try_schedule` across translation units. In observation mode the wrapper calls the original function and counts every successful *return value* by resource object and absolute cycle. All objects of the original static library are unmodified. Fetch advances monotonically. A later reservation for the same absolute cycle cannot represent a different lifetime of that cycle. Neither speculative queries nor failed bounded attempts count as grants. The complete observed stdout equals the stock stdout for each input.

In the reference arm a separate ordered map answers both calls. It retains old entries because the caller never requests an expired cycle. Keeping these entries in the diagnostic simplifies the argument but consumes more host memory. GNU's link wrapper is specific to this ABI. No production implementations use the map.

| Default bundled input | Successful LD/ST grants | Max at one cycle | Grants beyond eight | First excess cycle | Wrong-path cycles, stock → map | Conditional misses |
|---|---:|---:|---:|---:|---:|---:|
| INT | 541,931 | 10 | 34 | 55,700 | 34,305 → 34,303 | 264 in both |
| FP | 587,442 | 9 | 1 | 5,901 | 61,405 → 61,403 | 1,145 in both |

A second experiment crossed lane semantics with the store write-allocation access timestamp. It used one executable for all eight cells, identical seed policy, default upstream options, original reference predictor and complete sample inputs. Every cell below comes from the simulator's direct conditional 50-percent row. The samples are shorter than one default epoch. Their row therefore covers the full trace. The alternative store access uses the window's in-order retire stamp and retains the existing host ordering, SQ and cache approximations. The joint intervention diagnoses interaction.

| Sample | LD/ST and ALU reservation model | Store at | Cycles | BrMisPKI | CycWpPKI |
|---|---|---|---:|---:|---:|
| INT | stock | execution | 338411 | 0.2647 | 34.3978 |
| INT | absolute map | execution | 338409 | 0.2647 | 34.3958 |
| INT | stock | retirement | 338044 | 0.2617 | 32.9991 |
| INT | absolute map | retirement | 338082 | 0.2617 | 32.9961 |
| FP | stock | execution | 192691 | 1.1476 | 61.5440 |
| FP | absolute map | execution | 192689 | 1.1476 | 61.5420 |
| FP | stock | retirement | 194375 | 1.1666 | 63.7891 |
| FP | absolute map | retirement | 194373 | 1.1666 | 63.7871 |

At execution-time store lookup the map saves two INT cycles. At retirement-time lookup it costs 38. The 40-cycle difference of differences demonstrates that the individual timing deltas cannot simply be added. The FP difference of differences for total cycles was zero. Both samples use standard inputs and flags. Inferring the effect on a multi-predictor scored corpus would require measurements of that corpus and matched predictors. [Full factorial reports](factor.json.gz) · [Underlying upstream store path](../cache/stores.md) · [Branch-specific timing and dependence slices](../scheduler/README.md)

```sh
d=$(mktemp -d)
git clone -q https://github.com/ramisheikh/cbp2025 "$d/cbp"
bash forensic/crosscheck/grants.sh "$d/cbp" "$d/ledger"
python3 forensic/crosscheck/store-factor.py "$d/ledger" "$d/factor" "$d/factor.json.gz"
cat "$d/ledger/"*.ledger
```

Output includes all returned-grant totals, pristine/observed/corrected sample stdout, executable and trace hashes. The map and stock arms also build against the immutable source tree in [the primary scheduler suite](../scheduler/README.md).
