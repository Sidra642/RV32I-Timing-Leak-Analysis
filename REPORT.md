# Leak, Find, Fix: Timing Side Channels in a 5-Stage RV32I Core
**Sidra Naveed** -- research task report. Repository: https://github.com/Sidra642/RV32I-Timing-Leak-Analysis
Every number below is rebuilt by one `make` target (see `README.md`). AI-assistant use is disclosed in `notes/notebook.md`.

## Part A: Build
My 5-stage RV32I core (forwarding, load-use stall, branches resolved in EX; 80/80 against a Python reference model) gained:
1. **`rdcycle`**: free-running `cycle_cnt`, one decode bit, muxed into the EX result.
2. **Blocking direct-mapped data cache**: 16 lines x 16 B, miss penalty 8. Tags only (`mem_timing.sv`), so correctness never depends on it. A `mem_stall` freezes PC, IF/ID and holds ID/EX, EX/MEM, MEM/WB.
3. **Silent-store skip**: a store that writes the value memory already holds avoids the 3-cycle write penalty.
4. **Retirement trace** (`trace_pipe.sv`, `tb_trace.sv`): `RET <cycle> <pc> <addr|-> <opA> <opB>` per retired instruction.

| Case | Extra cycles (measured by probe programs) |
|---|---|
| Load hit / miss | 0 / +8 |
| Store, value changes / silent | +3 / +0 |
| Store miss | +8 on top |
| Branch not taken / taken | 0 / +2 (flush) |

**Contract reasoning.** The cache is compliant: hit or miss depends only on the address sequence, which the contract already reveals. The silent-store skip violates the contract: the latency depends on a data value (and on the old memory value). Part C then showed my argument was incomplete: a **branch whose two outcomes reach the same address** has an identical PC trace but a different timing (a taken branch flushes), so it is a second leak that Part A missed.

**Gate:** regression 80/80; rv32ui 41 pass, 2 expected failures (`ma_data`: no misaligned trap; `fence_i`: separate instruction and data memories). RV32M and `rv32um` not implemented (cut: the silent store is the third feature).

## Part B: Attack (both written in RV32I assembly, `make attacks`)
- **Attack 1, cache prime+probe:** victim loads `table + 16*secret`; attacker primes 16 aliasing lines, calls the victim, times 16 reloads. The evicted line takes 10 cycles against 2. **16/16 secrets recovered.**
- **Attack 2, silent store (the important one):** the victim always stores its secret to one fixed address; no branch or address depends on it. The attacker writes guess g to that address, calls the victim, times the store: 8 cycles if g equals the secret (silent), 11 otherwise. **16/16 recovered**, the secret is never loaded.
Plots: `results/attack_cache.png`, `results/attack_silentstore.png` (cycles against secret).
**On real hardware** a 3-cycle gap is easy here because simulation is deterministic. An FPGA or bigger core adds interrupts, DRAM refresh, bus contention and out-of-order noise, needing repeated trials and statistics. A set-associative cache with a real replacement policy complicates prime+probe, and a store buffer that merges or compares stores would blur or move the silent-store signal.

## Part C: Find (`make campaign`)
A black-box finder: it reads only the retirement trace and the program text.
- **Generator:** random RV32I bodies (forward branches only, so every program terminates; memory always via a public base register). Secrets are **two registers plus 8 words of data memory**, written by the testbench so no instruction ever reads them; values include corner cases and full-range words.
- **Pairs and classifier:** same body, different secrets; contract trace equal and retirement times of **every instruction** equal means clean; contract trace equal but timing different is a hardware leak; contract trace different is a program leak (counted only).
- **Contracts as a parameter:** `constant_time` = (pc, addr); `reveal_operands` adds the operands of memory instructions; `reveal_all_operands` is a degenerate check.
- **Shrinker:** deletes lines (labels kept consistent), then simplifies operands and secrets. 40-line leaks shrink to 1-4 lines.
- **Leak classes** (store / load / branch) are read from the trace: a branch is blamed only if its operands differ between the two runs.

Campaign (5 seeds x 100 programs of 40 instructions, constant-time contract):

| seed | clean | program leak | hardware leak | programs until first **store** leak | first **branch** leak |
|---|---|---|---|---|---|
| 0 | 74 | 12 | 14 | 9 | not found |
| 1 | 73 | 12 | 15 | 2 | not found |
| 2 | 81 | 7 | 12 | 1 | not found |
| 3 | 75 | 10 | 15 | 18 | not found |
| 4 | 71 | 12 | 17 | 6 | 92 |

- **Planted leak (silent store):** found in 5/5 seeds, median 6 programs.
- **Compliant feature (cache):** no load-class leak was ever reported in any run, and every shrunk leak is a store or a branch. The unplanned **branch leak** is real (see Part A) and rarer: 1 seed in 5 at this budget; it needs a branch whose target equals its fall-through.
- **Throughput:** 22.6 pairs/s (500 pairs, 22 s of search, one process, Icarus).
- **Contracts:** under `reveal_operands`, 73 constant-time hardware leaks fall to 35, because a store whose *data* is secret now has a public operand and the pair becomes a program leak. 4 of 5 first store leaks remain hardware leaks: the secret there is the **old memory content**, which the silent-store comparison reads and no operand reveals. Clean pairs also drop (74 to 55 in seed 0) since any pair whose revealed operands differ is no longer comparable.
- **Smallest leaks:** `sh x0, 68(x30)` where the secret word at that address is 0 in one run and 1 in the other: the store is silent only if the old half-word is 0. And `lh x6,86(x30); bltu x21,x6,L; L:`: the branch is taken in one run and not in the other, both reach `L`, but the flush costs 2 cycles.
- **Unseen cores** (live-session rehearsal, `SRC=`): A (silent compare on the low byte only) 5/5 seeds, store leak found and repaired; B (value-dependent cache hit) found; C (silent store removed) reports no store leak, only the rare branch one.

## Part D: Fix (`make repair`, about 10 minutes on 2 cores)
`tools/repair.py` takes the RTL and `leak_report.json` and writes patched RTL (`results/repairs/*/RTL`, with `patch.diff`). It tries **382 automatic candidates**: configuration-flag flips, tying a port connection to 0/1, replacing an `assign` by a constant, and a constant-latency-branch template. The trace instrumentation is never mutated. A candidate is accepted for a leak class only if: (1) it compiles and the 80-test regression passes; (2) rv32ui passes as before; (3) the **contract trace of fixed programs is unchanged**: a repair may change timing, nothing else; (4) the Part C finder, 5 seeds x 100 programs, finds no leak of that class and no new class. The budget equals the one in which Part C found the planted leak in 5/5 seeds; replaying the shrunk witnesses is a cheap extra filter.

| Where candidates stopped | Count |
|---|---|
| did not compile | 128 |
| changed the contract trace | 184 |
| failed regression | 24 |
| passed regression and rv32ui | 46 |

Check (3) was added after the first run accepted `tie MemRead_in=1`: it turns every instruction into a load, so ALU results appear as data addresses and every pair becomes a program leak. That blinds the contract; it does not repair the hardware.

**Multiplicity and cost** (cycles on 5 small programs; leaky total 243):

| Leak | Accepted | Behaviourally distinct | Examples (total cycles) |
|---|---|---|---|
| store | 13 | 4 | stall off 94 (**no cache, no store latency**); write penalty 0: 222 (**no store latency**); **`CFG_SILENT_SKIP=0`: 261 (+7.4%)**; `need_write=1`: 312 |
| branch | 1 | 1 | **every branch flushes: 247 (+1.6%)** |

Raw cycles mislead: the cheaper "repairs" win by deleting the cache miss penalty or the write latency, i.e. by giving up a feature (this is the "turn the cache off" case). Latency probes in the results table show which repairs keep the miss penalty (8) and real-store latency (3). **Recommendation:** `CFG_SILENT_SKIP=0` for the store leak (a single constant, the leak-free version of the same core) and `branch_constant_latency` for the branch leak. Composite: 265 cycles (+9.1%); regression 80/80, rv32ui unchanged, and **0 hardware leaks in 1500 fresh pairs (seeds 2000-2004 x 300) against 175 on the leaky core.**

**Weak checks.** The leak-check budget was varied on the same recorded data (store class; "wrong" = accepted but rejected by the full check):

| Budget | Accepted | Wrong |
|---|---|---|
| 1 seed x 5 programs | 46 | 33 (including the unmodified leaky core) |
| 1 x 10 and larger | 13 | 0 |

The store leak first appears at program 9 in seed 0, so any budget below about 10 programs accepts the leaky core; this matches Part C's first-leak numbers (1 to 18). The **branch** leak is far rarer (first at program 92, one seed): even 5 x 20 accepts 29 wrong repairs, and only replaying its shrunk witness rejects them. An independent illustration: a 5 x 100 held-out check once said "0 leaks" for a composite that still had a branch leak; the 1500-pair run caught it. Lesson: a check's budget has to be set from the discovery rate of the *rarest* leak, and a minimal witness is a cheap, strong extra check.

## What did not work
- First shrinker (nop-based) never reduced real leaks; replaced by line deletion plus operand/secret simplification.
- Register-only secrets hid the memory-content leak and the contract difference it causes.
- Early Part D versions: flags never reached `iverilog`; later a hack patch that blinded the contract; a short-scan bug that rejected correct repairs; a wrong composite written to disk. Each was caught by cross-checking, not by one result (details in the notebook).
- Icarus 11 froze on branches (built 12). `ALU_Control` sat in the wrong stage (fixed).

## Limits and cuts
No RV32M, no SymbiYosys proof, no FPGA run, Icarus instead of Verilator. Repairs come from blind text mutation plus one template, not synthesis; the contract-trace check uses 11 fixed programs. The finder's secrets are x20/x21 and 8 memory words; leaks that need a secret elsewhere will not be found. Contract traces use only PC and data address.

## With another month
RV32M with an early-exit multiplier as a second planted leak; a SymbiYosys proof that the repaired store latency is operand-independent; Verilator for 10x throughput; a smarter repair search (leak-cone guided); noise models for the attacks.
