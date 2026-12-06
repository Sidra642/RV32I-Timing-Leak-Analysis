# Lab notebook

## AI assistant use (disclosure)

| Date | Used for | Kept / changed |
|---|---|---|
| 2026-11-26 | Pipeline debugging (ALU control stage, branch/jump support, Icarus 11 freeze), test_pipeline.py | Fixes applied by me; script kept as-is |
| 2026-11-26 | trace_pipe/tb_trace design, rdcycle wiring | Verified stall gap and valid logic by hand |
| 2026-11-29 | Design note structure | Filled in my own numbers and limitations |
| 2026-12-02 | attack_cache.py / attack_silentstore.py structure | Found and fixed the fall-through bug myself |
| 2026-12-02 to 2026-12-06 | Part C tools (contracts, generator, runner, classifier, shrinker, campaign) | Self-tested each module; found the shrinker limitation myself from campaign output; found and fixed a partial-write bug in my own shrinker commit |

## Entries

**2026-11-26 Baseline.** 5-stage RV32I, forwarding, load-use stall, branch/jump in EX. 80-test regression passes (Icarus 12; v11 froze on branches).

**2026-11-26 rdcycle.** inst_mem loads program.hex. Added is_csr + free-running cycle_cnt, muxed into EX result. Check: rdcycle/10 nops/rdcycle/sub = 11. Regression 80/80.

**2026-11-26 Retirement trace.** trace_pipe + tb_trace, format `RET <cycle> <pc> <addr|-> <opA> <opB>`. Valid bit distinguishes bubbles from real nops. Checked load-use gap (lw@6, add@8), operand forwarding, halt loop (3 cyc/retire, due to jump flush). Found: unused operand fields show up in the trace (immediate bits alias rs2) -- second contract must pick operands by opcode, not blindly.

**2026-11-26 Blocking cache + silent-store skip.** Added mem_timing (tags-only direct-mapped cache), pipeline freeze (hold on ID/EX, EX/MEM, MEM/WB; gated PCWrite/IF_ID_Write/MemWrite), silent-store skip. Measured latencies: load hit 0, load miss +8, store hit (value changes) +3, store hit (silent) +0, store miss (changes) +8+3, store miss (silent) +8. Verified: with CFG_CACHE_EN=0 and CFG_WRITE_PENALTY=0, trace is bit-identical to the pre-feature baseline.

**2026-11-26 rv32ui gate.** Added run_riscv_tests.py (minimal riscv_test.h, no CSRs/traps; tohost-based pass/fail). 40 pass, 2 expected fails (ma_data: no misaligned-access trap; fence_i: separate I/D memory).

**2026-11-29 Part A complete.** rv32um not implemented -- third feature is the silent-store skip. design_note.md written (diagram, latency table, contract reasoning, limitations).

**2026-12-02 Part B complete.** Attack 1 (cache prime+probe): 16/16. Attack 2 (silent-store): 16/16. Dead end: first version of attack_silentstore.py fell through into `victim:` on the last loop iteration (missing jump-over) -- infinite loop, nonsense 1442-cycle reading for secret=15. Fixed with an explicit jump-over, matching attack_cache.py's pattern.

**2026-12-02 Part C, step 1 -- contracts.py.** Trace parser, trim_halt_loop (cuts at first repeat of final PC), two contracts: constant_time (pc,addr) and reveal_operands (+ operands for mem instructions only). classify() = 3-way rule. Self-tested against saved trace.

**2026-12-02 Part C, step 2 -- gen_secret_program.py.** Extends gen_random with 2 secret registers (x20/x21) in the pool. One shared random body + two secret-prologue variants. Addressing stays pinned to x30 (secret affects stored values, never addresses). Self-test: bodies byte-identical after prologue.

**2026-12-04 Part C, step 3 -- run_pair.py.** Builds RTL + real tb_trace.sv once, runs a program, returns parsed trace. looks_truncated() guards against a program that never reached its halt loop within the cycle budget (same failure mode as the Part B bug, now checked automatically).

**2026-12-04 Part C, step 4 -- validate_classifier.py.** 3 known-outcome pairs: identical -> clean; planted silent-store leak -> hardware_leak (constant_time) / program_leak (reveal_operands, demonstrates contract swap); secret-dependent branch -> program_leak under both. All passed.

**2026-12-04 Part C, step 5 -- shrink.py (v1).** Nop-based delta-debugging. Self-test: 12-line padded leak shrunk to the real 2 lines in 14 calls.

**2026-12-06 Part C, step 6 -- find_leaks.py.** Campaign driver: generate/run/classify (both contracts from one simulation)/shrink per seed. First real run (5 seeds x 100 programs, n=40): 5/5 found the leak (first at programs 11,19,1,33,1), 0 false leaks on the cache, 5/5 reclassified under reveal_operands, 14.4 pairs/s.

**2026-12-06 Shrinker limitation found.** Campaign's "shrunk" examples were still ~40 lines (one failed pass, no reduction). Cause: dense register reuse (small pool) means removing any single instruction perturbs an unrelated later one, so single-line nop rarely survives -- worked on the synthetic self-test only because its filler was truly inert.

**2026-12-06 Shrinker fix, attempt 1 -- incomplete.** Added a ddmin-style chunk-removal phase (halving block size) before the single-line sweep. Committed and re-ran the campaign, but shrunk examples were unchanged (still ~40 lines, still 41 calls) -- `grep -n "chunk" tools/shrink.py` came back empty, showing the commit had only captured a partial edit (the paste was cut off before the chunk-phase code). Self-test alone did not catch this because the trivial synthetic example is reducible by the old single-line sweep too.

**2026-12-06 Shrinker fix, attempt 2.** Overwrote tools/shrink.py completely via a single heredoc (no manual editor). Verified `grep -n "chunk"` now finds the phase. Re-ran self-test and the full campaign. Next: Part C write-up (results table, smallest-leak explanation), then the Part D outline (repair as parameter-flip, acceptance criteria, multiplicity, weak-check discussion -- implementation not required per Dean Sullivan's scope note).

Re-ran with a verified, complete chunk-phase (grep confirms it's present; self-test
still reduces 12->2 lines in 9 calls). On the real campaign, all 5 shrinks made ZERO
reduction (119-121 calls, output byte-identical to the pre-fix run). Root cause: nop
doesn't delete an instruction, it deletes a WRITE -- if a later instruction masks an
earlier secret-dependent write to the same register, nop-ing the masking instruction
unmasks that value, which can reach a branch and flip its outcome between the two
secret variants, changing the PC sequence itself (reclassified as program_leak,
correctly, by the classifier). This makes most instructions load-bearing in
branch-heavy, register-starved random programs, regardless of chunk size. Proper
fix needs dependency-aware slicing, out of scope given time. Reporting the step
4/5 hand-built 2-line example as the verified minimal leak instead.

