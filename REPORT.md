# Leak, Find, Fix: Timing Side Channels in a 5-Stage RV32I Core
**Sidra** -- Research Task Report

Repository: https://github.com/Sidra642/RV32I-Timing-Leak-Analysis
AI-assistant use is disclosed in full in `notes/notebook.md`.

---

## Part A: Build

Starting from my own working 5-stage RV32I pipeline (forwarding,
load-use stall, branch/jump resolution in EX -- all verified by an
80-test regression against an independent Python reference model),
I added:

1. **`rdcycle`** -- a free-running `cycle_cnt` register, a one-bit
   `is_csr` decode added to the control unit, carried through ID/EX,
   muxed into the EX-stage write-back result. Verified: a 10-instruction
   bracket between two `rdcycle` reads measures exactly 10.
2. **A direct-mapped data cache** (16 lines x 16 B = 256 B, 8-cycle miss
   penalty), implemented as a **tags-only** timing model (`mem_timing.sv`)
   sitting alongside the real `Data_Memory` -- correctness never depends
   on the cache, only timing does. A `mem_stall` signal freezes the whole
   pipeline (PC, IF/ID, and a new `hold` input on ID/EX, EX/MEM, MEM/WB)
   on a miss.
3. **A silent-store skip** (the third required feature): a store that
   writes a value already equal to what's in memory finishes 3 cycles
   earlier. This is the one feature that **violates** the constant-time
   contract: its timing depends on the *data value* being stored, not on
   any address, which the contract does not permit revealing. The cache
   is compliant, since its timing depends only on the address sequence,
   which the contract already allows.

**Retirement trace** (`trace_pipe.sv` + `tb_trace.sv`): one line per
retired instruction, `RET <cycle> <pc> <addr|-> <opA> <opB>`. A
dedicated `valid`/`retire_WB` signal distinguishes a real instruction
from a flushed or stalled bubble (register-identical to a real NOP) and
from a paused-but-not-yet-retired instruction during a memory freeze.

Every feature is gated by a compile-time `` `define CFG_* `` macro
(`CFG_CACHE_EN`, `CFG_MISS_PENALTY`, `CFG_WRITE_PENALTY`,
`CFG_SILENT_SKIP`), which turned out to matter directly for Part D.

**Measured latency table:**

| Case | Extra cycles |
|---|---|
| Load hit | 0 |
| Load miss | +8 |
| Store hit, value changes | +3 |
| Store hit, silent | +0 |
| Store miss, value changes | +8, +3 |
| Store miss, silent | +8 |

**Correctness gate:** 80/80 functional regression; riscv-tests `rv32ui`:
40 pass, 2 expected failures (`ma_data`: no misaligned-access trap;
`fence_i`: instruction and data memory are physically separate). `rv32um`
not run -- the silent-store skip is the third feature instead of RV32M.

---

## Part B: Attack

Both attacks were written in RV32I assembly, assembled with my own
assembler, and run in simulation.

**Attack 1 (cache prime+probe).** Victim indexes a 16-entry table by its
secret (`table_base + secret*16`). Attacker primes 16 aliasing cache
lines, calls the victim, then probes all 16 timed with `rdcycle` -- the
one evicted line (a miss, +8 cycles) reveals the secret.
**16/16 secrets recovered.**

**Attack 2 (silent-store contract violation -- the important one).**
Victim is constant-time: always stores to the same fixed address, with
no secret-dependent branch or address, only the *value* varies. Attacker
pre-writes each of 16 guesses to that address, calls the victim, and
times the resulting store; the fastest (silent) guess is the secret.
**16/16 secrets recovered**, with no knowledge of the secret's value and
no secret-dependent control flow in the victim at all.

A real bug was found and fixed during this work: the first version of
the Attack 2 script let control flow fall through into the victim
routine on its last loop iteration (a missing jump-over), producing an
infinite loop and a nonsense 1442-cycle "measurement." A direct, concrete
illustration of why a program bug must never be mistaken for a hardware
timing signal -- exactly the distinction Part C's classifier has to make
automatically.

**Harder on real hardware:** this simulation is noise-free and
bit-exact, so a 3-cycle difference is trivial to measure once. On an
FPGA or a larger core, interrupts, DRAM refresh, bus contention, and
out-of-order execution would all add noise requiring many repeated
trials and statistics; a set-associative cache with a non-trivial
replacement policy would make prime+probe considerably harder than the
direct-mapped case here.

---

## Part C: Find

A black-box, two-run leak finder, entirely in Python, built from six
independently self-tested pieces:

- **Generator** (`gen_secret_program.py`): one shared random instruction
  body per seed, two secret registers added to the register pool, two
  different secret-value prologues producing a matched pair. Addressing
  always uses a fixed public base register, so a secret can influence
  what gets *stored*, never *where*.
- **Two-run runner** (`run_pair.py`): builds the RTL once with the real
  retirement-trace testbench, runs a program, returns its parsed trace;
  checks for a truncated run so a simulation artifact is never mistaken
  for a measurement.
- **Contracts** (`contracts.py`): the contract is a plain function over
  the parsed trace. `constant_time` keeps `(pc, addr)`; `reveal_operands`
  additionally keeps the two operands of every memory instruction.
  `classify()` implements the three-way rule exactly as specified.
- **Validation** (`validate_classifier.py`): checked against three
  ground-truth pairs before trusting it on random search -- all passed.
- **Shrinker** (`shrink.py`): nop-based delta-debugging (never deletes a
  line), with a chunk-removal phase before a single-line cleanup sweep.
- **Campaign driver** (`find_leaks.py`): one command (`make campaign`)
  runs the full search across seeds, classifying every program under
  both contracts from a single simulation per pair.

**Campaign results (5 seeds, 100 programs/seed, 40-instruction bodies):**

| seed | tried | clean | program_leak | hardware_leak | first leak @ program |
|---|---|---|---|---|---|
| 0 | 100 | 94 | 3 | 3 | 11 |
| 1 | 100 | 97 | 1 | 2 | 19 |
| 2 | 100 | 93 | 5 | 2 | 1 |
| 3 | 100 | 94 | 2 | 4 | 33 |
| 4 | 100 | 95 | 2 | 3 | 1 |

- **5/5 seeds found the planted leak** within the budget.
- **0/5 false leaks reported on the cache** -- confirms Part A's
  contract-compliance argument for the cache under random search, not
  only hand-built cases.
- **5/5 reclassified under reveal_operands** -- the concrete "explain
  what changes between contracts" result.
- **Search throughput: ~14.4 pairs/second** (500 pairs, 34.7 s).

**Smallest known leaking program.** Shrinking made **zero** reduction on
any of the 5 auto-found campaign leaks, despite being verified correct
on a hand-built case (12 padded lines -> 2 real lines, 9 calls). Root
cause: `nop` removes a *write*, not an instruction's existence; in these
branch-heavy, register-starved random programs, an instruction that
looks irrelevant is often *masking* an earlier secret-tainted write to
the same register, and removing it can flip a later branch's outcome
between the two secret variants -- correctly reclassified as a program
leak, so the reduction is (correctly) rejected. The smallest **verified**
instance of the leak is therefore the hand-built pair used in
validation: `addi x20,x0,V; sw x20,64(x0)` for V=4 (silent, memory
already holds 4) vs. V=5 (real write) -- a 3-cycle gap, hardware_leak
under constant_time, reclassified under reveal_operands.

---

## Part D: Fix

**Approach.** Every Part A timing feature is already gated by a
compile-time macro. A repair is therefore just a different macro
combination at `iverilog -D...` time -- no new RTL, no new verification
surface. `tools/repair.py` runs a dictionary of three candidates through
the acceptance pipeline, reusing every Parts A-C tool unchanged.

**Acceptance criteria** (per the task): the 80-test regression and the
rv32ui gate must pass, and a leak search with a **fixed, justified
budget** must find zero `hardware_leak` results under `constant_time`.
**Budget: 5 seeds x 100 programs** -- the same budget Part C already
showed reliably finds the planted leak (worst case: found at program 33
of 100 in one seed), so requiring the same budget to find *nothing* is a
meaningful bar, not a token check. Runs in under 90 seconds per
candidate thanks to early-exit (stop searching the instant one leak is
confirmed -- Part D only needs accept/reject, not a full count).

**Real results (one command: `make repair`, 107 seconds total):**

| Candidate | Regression | riscv-tests | Leak check | Accepted |
|---|---|---|---|---|
| Disable silent-store skip (`CFG_SILENT_SKIP=0`) | pass | pass | **no leak (79s)** | **yes** |
| Disable cache (`CFG_CACHE_EN=0`) | pass | pass | leak found, seed 0 program 11 (2s) | no -- correct control result |
| Zero all memory-timing penalties | **fails** (`fwd_x0` regression) | -- | -- | no |

**Cost of the accepted repair** (cycles, leaky vs. repaired, on four
small benchmarks): `store_heavy` 26, `mem_copy` 36, `table_lookup` 13,
`mixed` 25 -- the repaired numbers *are* these costs; the load-only
`table_lookup` benchmark confirms the repair has zero effect on
load timing, exactly as the targeted single-feature design intended.

**Multiplicity -- corrected from the original prediction.** The outline
predicted two cheap, equivalent accepted repairs ("disable the skip" and
"force the write penalty unconditionally"). Measurement showed only
**one** distinct accepted repair: the two mechanisms are the same
underlying fix reachable through the one existing flag
(`CFG_SILENT_SKIP`), since "forcing the write penalty unconditionally"
and "disabling the skip" both reduce to the identical `need_write =
is_store` condition in `mem_timing.sv` -- there was never a second, truly
distinct code path to test without adding new RTL. I am reporting this
correction rather than the original prediction, since the measured
result is what matters.

**An unplanned, informative finding.** The "zero all penalties" repair
fails *correctness*, not the leak check: `fwd_x0` regresses. Root cause:
`mem_timing.sv`'s cache-line-install condition (`mcnt == MISS_PENALTY-1`)
implicitly assumes `MISS_PENALTY >= 1`; at 0, a miss never properly
installs its line, which interacts badly with forwarding on at least one
register. This candidate never even reached the leak check, since the
acceptance pipeline checks correctness first by design -- a concrete
illustration of why Part D's acceptance criteria check both properties,
not just the one you're hunting for.

**Weak-check sensitivity -- directly measured, not hypothetical.** Under
a 1-seed/5-program budget, **the unrepaired leaky core itself reports as
clean** (no leak found). This is the real tool, run against the real
core, producing exactly the risk this task is built around: a
too-small leak-check budget would wrongly accept the original, still-
leaking core as "fixed."

SymbiYosys (optional) was not attempted.

---

## What did not work

- **Icarus Verilog 11.0 froze on any program containing a branch** --
  resolved by building Icarus 12 from source.
- **`ALU_Control` was instantiated in the ID stage but fed EX-stage
  signals** -- the ALU was silently controlled by the instruction one
  stage behind it; found through systematic tracing, fixed by moving the
  instance to EX.
- **Attack 2's first version** had a missing jump-over, causing an
  infinite loop and a fabricated 1442-cycle reading for one secret value.
- **The shrinker cannot reduce real random leaking programs** (branch-
  masking via register reuse, explained above) -- understood, not fixed.
- **The Part D repair tool's first implementation silently did nothing**:
  a compile-time `-D` defines list was computed in three different build
  functions (`run_pair.py`, `test_pipeline.py`, `run_riscv_tests.py`) but
  never actually spliced into the `iverilog` command in any of them --
  so three "different repairs" produced byte-identical, still-leaking
  results. Caught by comparing results across candidates rather than
  trusting any single one, and by a direct hand-verification
  (`iverilog -DCFG_SILENT_SKIP=0` from the command line, bypassing all
  the Python scaffolding) before trusting the fix. Fixed in all three
  locations with an exact, verified string replacement.
- **An early version of the repair search hung for several hours** on a
  run that should have taken minutes -- traced to the leak-check loop
  scanning the full program budget even after already finding a leak;
  fixed by adding early-exit (stop as soon as one `hardware_leak` is
  confirmed, since Part D only needs accept/reject).

## What I would do with another month

1. Fix `mem_timing.sv`'s implicit `MISS_PENALTY >= 1` assumption so the
   "zero all penalties" repair can be properly tested rather than
   rejected for an unrelated correctness bug.
2. Design a genuinely distinct second repair template (not just a
   rewording of the same flag) to get real multiplicity data.
3. Build dependency-aware (def-use) program slicing so the shrinker can
   reduce real campaign-found leaks, not just hand-built ones.
4. Add RV32M (at least `mul`) as a second variable-latency feature and
   run the `rv32um` gate.
5. Run Attack 2 on an FPGA to characterize real measurement noise.
6. Attempt the optional SymbiYosys latency-equivalence proof for the
   accepted repair.
