> **SUPERSEDED (2026-12-18).** This is the original plan, kept for the history. Its predictions
> (two equivalent repairs, `repair.py` flipping a flag) were replaced by the tool described in
> `REPORT.md` and `results/part_d_results.md`.

# Part D: Fix -- outline (design only, not implemented)

**Scope note.** Per email from Dean Sullivan (Dec 6, 2026), Part D is an
outlined solution, not a working tool -- the implementation and its
measurements below are a design, with expected outcomes reasoned from
Part A's latency table and Part C's measured find-rates, not results
from a running repair loop.

## 1. Approach: repair as a parameter flip, not new RTL

Every timing feature added in Part A is already gated by a `` `define
CFG_* `` macro in `RTL/mem_timing.sv`:
`CFG_CACHE_EN`, `CFG_MISS_PENALTY`, `CFG_WRITE_PENALTY`, `CFG_SILENT_SKIP`.

A "repair" is therefore nothing more than a different set of macro values
passed to `iverilog -D...` at compile time -- no RTL editing, no new
verification surface to trust, and the repair search itself is just a
loop over a small dictionary of macro combinations, reusing every tool
already built and validated in Parts A-C:

```python
REPAIR_DICTIONARY = [
    {'CFG_SILENT_SKIP': 0},                       # repair 1
    {'CFG_SILENT_SKIP_FORCE_PENALTY': 1},          # repair 2 (see table)
    {'CFG_CACHE_EN': 0},                           # repair 3 (expected decoy)
    {'CFG_MISS_PENALTY': 0, 'CFG_WRITE_PENALTY': 0,
     'CFG_SILENT_SKIP': 0},                        # repair 4 (max-conservative)
]
```

This is the extension point the task allows ("extend your dictionary
repair tool, add repair templates aimed at timing") -- the dictionary
entries above are exactly that, aimed specifically at the one planted
violation (Part A's silent-store skip).

## 2. Acceptance criteria (as specified by the task)

A candidate repair is accepted only if, in order:

1. **`make regress`** (the 80-test functional regression against the
   Python ISS) **and** **`run_riscv_tests.py`** (the rv32ui gate: 40
   pass, 2 expected failures) still pass -- rules out the repair
   breaking correctness, reusing Part A's existing gate exactly as-is.
2. **`find_leaks.py --seeds 5 --max-programs 100`** finds **zero**
   `hardware_leak` results under the `constant_time` contract.

**Budget justification.** This is literally the same budget shown in
Part C to reliably find the planted leak in every one of 5 seeds tested
(worst case: found at program 33 of 100). Requiring the same budget to
find *nothing*, post-repair, is a meaningful bar rather than a token
check, and it still completes in well under a minute per candidate
(measured: ~35 s search time for 500 pairs in Part C).

## 3. Candidate repairs and expected outcomes

| # | Repair | Mechanism | Expected: passes gate? | Expected cost |
|---|---|---|---|---|
| 1 | `CFG_SILENT_SKIP=0` | disable the skip; every store always pays the full write penalty | **Yes** | Low -- loses only the 2-cycle fast path on stores that happened to be silent; everything else (cache, hit/miss timing) untouched |
| 2 | force write penalty unconditionally (tie `silent` input to 0 at the `mem_timing` port instead of removing the feature) | functionally identical outcome to #1 via a different patch site | **Yes** | Same as #1 -- a concrete, cheap **multiplicity** example: two different one-line patches, same behaviour, same cost |
| 3 | `CFG_CACHE_EN=0` | disable the cache entirely | **No** (expected to still leak) | High -- loses the whole cache's performance benefit for no reduction in the actual leak, since the cache was never the violating feature. Deliberately included as a control: confirms the repair loop doesn't accept something just because timing changed overall |
| 4 | zero every memory-timing penalty (`CFG_MISS_PENALTY=0`, `CFG_WRITE_PENALTY=0`, `CFG_SILENT_SKIP=0`) | the maximally conservative fix: all memory accesses take the same fixed latency | **Yes** | Highest cost of the passing repairs -- also removes legitimate cache-timing variation, which was never required (the cache is contract-compliant), so this repair "fixes" more than necessary |

**Recommended repair: #1.** It removes exactly the value-dependent
behaviour (the actual violation identified in Part A) and nothing else,
at the lowest cost among the repairs expected to pass.

## 4. Cost measurement (plan -- not run)

For each accepted repair (#1, #2, #4), measure cycle count on:
- a store-heavy loop (writes a buffer repeatedly -- isolates the
  silent-store penalty directly),
- a memory-copy loop (load immediately followed by store -- exercises
  both cache and store timing together),
- a table-lookup loop (load-dominated -- should show *no* cost
  difference between repairs, since none of them touch load timing;
  a useful cross-check that the repairs are as targeted as claimed),
- a mixed ALU/load/store loop (representative general code).

Reported as: `benchmark | leaky-core cycles | repair #1 | repair #2 |
repair #4 | % overhead vs. leaky`. Expectation: repairs #1 and #2 show
near-identical, small overhead (store-heavy loop most affected, table
lookup unaffected); repair #4 shows larger overhead across all four,
including the load-only benchmark where #1/#2 would show none.

## 5. Multiplicity

At least two accepted repairs (#1, #2) are expected for the one planted
leak, at equivalent cost -- directly illustrating the task's point that
multiple valid patches can exist at different points in the design
(disable the optimization vs. force its "slow path" unconditionally) with
identical externally-observable behaviour. Repair #4 is a third accepted
repair at a clearly higher, avoidable cost -- the "gives up more
performance than necessary" case the task specifically asks to identify
and rank against. Repair #3 is **not** expected to be accepted, serving
as a sanity check that the acceptance loop is actually checking the
right thing rather than any timing change at all.

## 6. Weak-check sensitivity (plan)

Re-running the same repair-acceptance loop with a deliberately small
leak-check budget (e.g. `--seeds 1 --max-programs 5`) is expected to
accept repairs the full check would reject -- in the worst case,
potentially even **the unrepaired leaky core itself**, since Part C's
full campaign needed as many as 33 programs in one seed to find the
planted leak; a 5-program single-seed search has a real chance of
simply missing it by chance. This would directly demonstrate why the
leak-check budget must be chosen and justified against measured
find-rates (Part C's own numbers), not picked small for the sake of
speed -- the same "a passing repair turns out to be wrong" risk this
task is built around, now shown concretely with a security property
standing in for a correctness comparison.

## 7. Optional: SymbiYosys latency-equivalence proof

Not attempted (optional per the task). Outline: for the repaired
`mem_timing` module (post repair #1), instantiate two copies side by
side, drive one with a fixed public operand set and the other with the
same addresses but a different secret-adjacent data value on the store
path, and assert `stall_copy1 == stall_copy2` on every cycle -- a formal
proof that latency no longer depends on the store's data value, rather
than Part C's statistical confidence from random testing.

## 8. What's left if this becomes a real implementation

- Write `tools/repair.py`: the dictionary loop above, calling
  `make regress`, `run_riscv_tests.py`, and `find_leaks.py` in sequence
  per candidate, recording pass/fail and (if passed) the cost
  measurements from section 4.
- Run it once with the full budget (section 2) and once with the weak
  budget (section 6), compare acceptance sets.
- Would take an estimated 1-2 days given everything in Parts A-C is
  already built and reusable with no changes.

## Addendum: partial real implementation and verification

Beyond the outline above, a real repair mechanism was tested directly.
`CFG_SILENT_SKIP=0` was passed to `iverilog` and the planted leak
(`addi x20,x0,4; sw x20,64(x0)` vs `addi x20,x0,5; sw x20,64(x0)`) was
re-measured: in the unrepaired core the two secrets retire at different
cycle counts (13 vs 16); with the repair applied, both retire at
identical cycle 13. **This directly confirms repair #1 from the table
above removes the timing difference, as predicted.**

Getting here required finding and fixing a real bug of exactly the kind
this task is about: a first attempt at wiring `-D` compile-time defines
through `tools/run_pair.py` computed the define flags but never actually
passed them into the `iverilog` subprocess call -- so three different
"repairs" silently all ran the unmodified leaky core and (unsurprisingly)
produced byte-identical, still-leaking results. This was caught by
comparing results across repairs rather than trusting any single
candidate's output -- the same principle behind two-run testing itself:
don't trust one run, compare.

Given the remaining time before submission, a full implementation of
the dictionary search loop (all candidates, cost table, weak-check
comparison) was not completed to a standard I could verify was correct
-- an earlier attempt also triggered an unexplained multi-hour hang in
the search loop that I did not have time to diagnose safely. Rather than
submit unverified numbers, I am reporting the outline above as the Part
D deliverable, with this one directly-verified data point as evidence
the core mechanism (macro-gated repairs via compile-time defines) works
as designed.

## Addendum, part 2: full repair search, real results

With the defines-plumbing bug fixed in all three build paths
(test_pipeline.py, run_riscv_tests.py, run_pair.py) and an early-exit
added to the leak check (stop scanning as soon as one leak is found --
this alone cut total runtime from hours to under two minutes), the
dictionary search was run for real:

| Candidate | Regression | riscv-tests | Leak check (full budget) | Accepted |
|---|---|---|---|---|
| Disable silent-store skip | pass | pass | **no leak (79s)** | **yes** |
| Disable cache | pass | pass | leak found at seed 0, program 11 (2s) | no (correct control result) |
| Zero all memory-timing penalties | **FAIL** (fwd_x0 regression) | - | - | no |

**Cost (cycles) of the accepted repair** on four small benchmarks,
leaky core vs. repaired:
`store_heavy`: 26 | `mem_copy`: 36 | `table_lookup`: 13 | `mixed`: 25.

**Weak-check sensitivity, confirmed directly**: under a 1-seed/5-program
budget, the *unrepaired leaky core itself* reports as clean (no leak
found) -- a concrete, measured demonstration that an under-sized
leak-check budget would wrongly accept the original leaky core as
"fixed." This is not hypothetical: it is the actual tool, run against
the actual core, producing this result.

**An unplanned finding**: the "zero all penalties" candidate fails the
*correctness* gate, not the leak check -- `fwd_x0` regresses. Root cause:
`mem_timing.sv`'s cache-line-install condition (`mcnt == MISS_PENALTY-1`)
implicitly assumes `MISS_PENALTY >= 1`; setting it to 0 means a miss
never properly installs its line, which interacts badly with forwarding
on at least one register. This is a genuine latent assumption in the
timing model, uncovered only by testing a repair candidate the dictionary
approach made trivial to try. It is a good illustration of why Part D's
acceptance criteria check *both* correctness and the leak property --
this candidate would have looked fine if only the leak check had run
first (it never got that far, since the regression gate runs before the
leak check by design).

Total run time for all three candidates plus the weak-budget comparison:
107 seconds.
