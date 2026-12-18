> **SUPERSEDED (2026-12-18).** Written for the first version of the finder (nop-based shrinker, register-only
> secrets). Current numbers: `results/part_c_campaign.md` and `REPORT.md`.

# Part C results

## Pipeline
- `tools/gen_secret_program.py` -- shared random body (reuses test_pipeline's
  op tables), two secret registers (x20, x21) widen the register pool,
  addressing stays pinned to a fixed public base (x30), so a secret can only
  ever change a *stored value*, never an address.
- `tools/run_pair.py` -- builds RTL + the real `tb/tb_trace.sv` once, runs
  each program exactly once; `looks_truncated()` guards against a program
  that never reached its halt loop within the cycle budget (the exact
  failure mode behind the Part B attack bug, now checked automatically).
- `tools/contracts.py` -- parses the fixed `RET <cycle> <pc> <addr|-> <opA>
  <opB>` trace; two contracts as plain functions over the same trace:
  `constant_time` (pc, addr only) and `reveal_operands` (+ operands for
  memory instructions only). One simulation per program is classified under
  both contracts with no re-simulation.
- `tools/shrink.py` -- nop-based reduction (never deletes a line, so
  branch/jump targets never need re-resolving): a ddmin-style chunk-removal
  phase, then a single-line cleanup sweep.
- `tools/find_leaks.py` -- the campaign driver, one command per the task's
  requirement.

## Validation against known-outcome pairs (tools/validate_classifier.py)
Before trusting the classifier on random search, it was checked against
three ground-truth cases: identical program -> clean; a hand-built
silent-store leak -> hardware_leak under constant_time; the same leak
reclassified as program_leak under reveal_operands; a secret-dependent
branch -> program_leak under both contracts. All passed on the first run.

## Campaign (5 seeds, 100 programs/seed, 40-instruction random bodies)

| seed | tried | clean | program_leak | hardware_leak | first leak @ program |
|---|---|---|---|---|---|
| 0 | 100 | 94 | 3 | 3 | 11 |
| 1 | 100 | 97 | 1 | 2 | 19 |
| 2 | 100 | 93 | 5 | 2 | 1 |
| 3 | 100 | 94 | 2 | 4 | 33 |
| 4 | 100 | 95 | 2 | 3 | 1 |

- **5/5 seeds found the planted leak** within the budget (first found at
  programs 11, 19, 1, 33, 1 -- median 11, worst case 33).
- **0/5 false leaks reported on the cache.** Every leak traced back to a
  store instruction in its unshrunk program; none were loads-only. This
  confirms, under random search rather than only hand-built cases, Part
  A's argument that the cache (timing depends only on the address
  sequence, which the contract already reveals) does not violate the
  constant-time contract.
- **5/5 reclassified under reveal_operands.** Every constant_time
  hardware_leak became something other than hardware_leak once the
  store's operand joined the contract trace -- exactly the expected
  "explain what changes between contracts" result: the leak doesn't
  disappear, it becomes explainable by information the more permissive
  contract already allows observing.
- **Search throughput: ~14.4 pairs/second** (500 pairs, 34.7 s, measured
  before any shrinking overhead). 1000 simulations (both halves of 500
  pairs) in well under a minute.

## Smallest known leaking program
The auto-found campaign leaks did **not** reduce under shrinking (see
"shrinker limitation" below). The smallest *verified* instance of the leak
is the hand-built pair from `validate_classifier.py`:
A: addi x20, x0, 4 B: addi x20, x0, 5
sw x20, 64(x0) sw x20, 64(x0)
(memory word at byte 64 is preloaded with 4). Classifies as hardware_leak
under constant_time (same pc/addr sequence, 3-cycle timing difference) and
program_leak under reveal_operands (the store's data operand now differs
in the trace, explaining the timing). **Why it leaks:** the silent-store
skip finishes a store 3 cycles early exactly when the value being written
already equals the value in memory -- timing depends on a data value, not
an address, which is precisely what the constant-time contract forbids.

## Shrinker limitation (honest result, not swept under the rug)
The chunk-based shrinker was verified correct on the hand-built case above
(reduces 12 padded lines to the 2 real ones in 9 calls) but made **zero**
reduction on any of the 5 campaign-found leaks (119-121 calls each,
output byte-identical before and after). Root cause: `nop` removes a
*write*, not an instruction's existence. In these branch-heavy, 10-register
random programs, an instruction that looks irrelevant to the leak is often
*masking* an earlier secret-tainted write to the same register; nop-ing it
unmasks that value, which can reach a later branch and flip its outcome
differently between the two secret variants -- changing the instruction
address sequence itself, so the classifier (correctly) calls that reduction
a program_leak, not the same hardware_leak, and rejects it. This happens for
nearly every line, regardless of chunk size. A real fix needs
dependency-aware program slicing (tracking def-use chains to prove no later
read differs between variants), which is out of scope given the revised
timeline.
