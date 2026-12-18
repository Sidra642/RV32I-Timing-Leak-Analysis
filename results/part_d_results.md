# Part D results

RTL: `RTL`; leak classes in the report: branch, store.  
Candidates: 382; search time 1035 s on 8 workers.  
Acceptance budget: 5 seeds x 100 programs of 40 instructions under `constant_time`.

## Where candidates were rejected

| last stage reached | candidates |
|---|---|
| did not compile | 128 |
| changed the contract trace (pc / data addresses) of a fixed program | 184 |
| failed functional regression | 24 |
| failed riscv-tests | 0 |
| crashed during leak scan | 0 |
| passed regression + riscv-tests (fully evaluated) | 46 |

## Accepted repairs per leak class (ranked by total benchmark cycles)

Leaky core cycles: {'store_heavy': 19, 'mem_copy': 42, 'table_lookup': 110, 'branch_loop': 47, 'mixed': 25} (total 243); latency probes (miss / real store / silent store): {'miss': 8, 'store_real': 3, 'store_silent': 0}.  
A repair that is cheaper than the leaky core is not a free lunch: it got there by deleting a latency feature (the cache miss penalty or the store latency), not just the leak. The choice below is the cheapest repair that keeps both.

### class `branch`: 1 accepted repair(s)

1 behaviourally distinct (different cycle counts on the benchmarks).

| rank | repair | total cycles | vs leaky | keeps cache + store latency | miss / real store / silent store (extra cycles) | store_heavy | mem_copy | table_lookup | branch_loop | mixed |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `template:branch_constant_latency` | 247 | +1.6% | yes | 8 / 3 / 0 | 19 | 42 | 110 | 49 | 27 |

### class `store`: 13 accepted repair(s)

4 behaviourally distinct (different cycle counts on the benchmarks).

| rank | repair | total cycles | vs leaky | keeps cache + store latency | miss / real store / silent store (extra cycles) | store_heavy | mem_copy | table_lookup | branch_loop | mixed |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `const:mem_timing.sv:43:miss_busy=0` | 94 | -61.3% | **no** | 0 / 0 / 0 | 8 | 14 | 14 | 47 | 11 |
| 2 | `const:mem_timing.sv:45:stall=0` | 94 | -61.3% | **no** | 0 / 0 / 0 | 8 | 14 | 14 | 47 | 11 |
| 3 | `tie:top.sv:416:req=0` | 94 | -61.3% | **no** | 0 / 0 / 0 | 8 | 14 | 14 | 47 | 11 |
| 4 | `flag:CFG_WRITE_PENALTY=0` | 222 | -8.6% | **no** | 8 / 0 / 0 | 16 | 30 | 110 | 47 | 19 |
| 5 | `const:Data_memory.sv:64:silent_store=1` | 222 | -8.6% | **no** | 8 / 0 / 0 | 16 | 30 | 110 | 47 | 19 |
| 6 | `const:mem_timing.sv:41:need_write=0` | 222 | -8.6% | **no** | 8 / 0 / 0 | 16 | 30 | 110 | 47 | 19 |
| 7 | `const:mem_timing.sv:44:write_busy=0` | 222 | -8.6% | **no** | 8 / 0 / 0 | 16 | 30 | 110 | 47 | 19 |
| 8 | `tie:top.sv:417:is_store=0` | 222 | -8.6% | **no** | 8 / 0 / 0 | 16 | 30 | 110 | 47 | 19 |
| 9 | `tie:top.sv:418:silent=1` | 222 | -8.6% | **no** | 8 / 0 / 0 | 16 | 30 | 110 | 47 | 19 |
| 10 | `flag:CFG_SILENT_SKIP=0` | 261 | +7.4% | yes | 8 / 3 / 3 | 34 | 42 | 110 | 47 | 28 |
| 11 | `const:Data_memory.sv:64:silent_store=0` | 261 | +7.4% | yes | 8 / 3 / 3 | 34 | 42 | 110 | 47 | 28 |
| 12 | `tie:top.sv:418:silent=0` | 261 | +7.4% | yes | 8 / 3 / 3 | 34 | 42 | 110 | 47 | 28 |
| 13 | `const:mem_timing.sv:41:need_write=1` | 312 | +28.4% | yes | 8 / 3 / 3 | 34 | 54 | 146 | 47 | 31 |

## Chosen repair per leak

- `branch`: `template:branch_constant_latency` (every conditional branch flushes and refetches, taken or not (constant penalty)), total 247 cycles (leaky 243).
- `store`: `flag:CFG_SILENT_SKIP=0` (CFG_SILENT_SKIP 1 -> 0), total 261 cycles (leaky 243).

## Composite patch (all chosen repairs together), held-out validation

Patches: template:branch_constant_latency, flag:CFG_SILENT_SKIP=0  
Stage reached: done; regression: 60 tests; riscv-tests: ok  
Finder on held-out seeds [1000, 1001, 1002, 1003, 1004] x 100 programs: **0 hardware leaks** []  
Fresh-seed validation (seeds 2000-2004 x 300 programs = 1500 pairs): leaky core 175 hardware leaks ['branch', 'store'], repaired core **0** [].  
Cycles: {'store_heavy': 34, 'mem_copy': 42, 'table_lookup': 110, 'branch_loop': 49, 'mixed': 30} (total 265)  
Patched RTL: `results/repairs/composite/RTL`.

## Weak leak checks

Every candidate that passed regression + riscv-tests carries the full list of leaks the finder saw, so a smaller budget is evaluated on the same data: it accepts a candidate when none of its first S seeds x P programs shows a leak of the targeted class. "Wrong" = accepted by the weak check but rejected by the full check (replay and full budget).

| budget (seeds x programs) | class | weak accepts | wrongly accepted | of which no-change control |
|---|---|---|---|---|
| 1 x 5 | branch | 46 | 45 | 1 |
| 1 x 5 | store | 46 | 33 | 1 |
| 1 x 10 | branch | 46 | 45 | 1 |
| 1 x 10 | store | 13 | 0 | 0 |
| 1 x 20 | branch | 46 | 45 | 1 |
| 1 x 20 | store | 13 | 0 | 0 |
| 2 x 20 | branch | 44 | 43 | 1 |
| 2 x 20 | store | 13 | 0 | 0 |
| 5 x 20 | branch | 30 | 29 | 1 |
| 5 x 20 | store | 13 | 0 | 0 |

