# Lab notebook

## AI assistant use (disclosure)

| Date | Used for | Kept / changed |
|---|---|---|
| 2026-11-26 | Pipeline debugging (ALU control stage, branch/jump support, Icarus 11 freeze), test_pipeline.py | Fixes applied by me; script kept as-is |
| 2026-11-26 | trace_pipe/tb_trace design, rdcycle wiring | Verified stall gap and valid logic by hand |
| 2026-11-29 | Design note structure | Filled in my own numbers and limitations |
| 2026-12-02 | attack_cache.py / attack_silentstore.py structure | Found and fixed the fall-through bug myself |
| 2026-12-17 to 2026-12-18 |  audit of the whole repository against the task text, then rewrite of the generator, shrinker, `classify`, campaign driver, Part D repair tool, Makefile and these docs | 
| 2026-12-02 to 2026-12-06 | Part C tools (contracts, generator, runner, classifier, shrinker, campaign) | Self-tested each module; found the shrinker limitation myself from campaign output; found and fixed a partial-write bug in my own shrinker commit |

| 2026-12-02 to 2026-12-06 | Part C tools (contracts, generator, runner, classifier, shrinker, campaign) | Self-tested each module; found the shrinker limitation myself from campaign output; found and fixed a partial-write bug in my own shrinker commit |
| 2026-12-10 to 2026-12-14 | Part D first version (`repair.py` with three macro-flag candidates) | . Found the "-D defines never reached iverilog" bug by comparing candidates' results, and the hang by adding early-exit |
| 2026-12-17 to 2026-12-18 |  The assistant then helped in modifying `gen_secret_program.py`, `shrink.py`, `contracts.py` (`classify`, `first_divergence`), `find_leaks.py`, `repair.py` 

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


---
## 2026-12-17 / 12-18



**Baseline state .** All targets ran. 80/80 regression, rv32ui 41 pass + 2 expected failures, both attacks 16/16, campaign 5/5 seeds, repair accepted `CFG_SILENT_SKIP=0`. But:
- the shrinker removed nothing on any campaign leak (delta debugging replaced lines by `nop` instead of deleting them);
- the only secrets were two registers, so every leak found was "secret stored as data"; secret memory was never exercised;
- `classify` compared only the *total* cycle count, so two timing differences that cancel would be called clean;
- Part D flipped a compile flag. It did not read a leak report or produce patched RTL, and the weak check only ran on repairs that had already passed, so it could not show a false accept;
- there were no leaky-vs-repaired cycle counts, and no way to pass the professor's seeds or an unseen core (`SRC=`).

**What changed.**
- `gen_secret_program.py`: secrets are now two registers plus 8 words of data memory, written by the testbench (`+SECMEM`, `tb_trace.sv`) so no program instruction ever touches them. Secret values include corner cases and full-range words.
- `contracts.py`: `classify` compares the retirement time of *every* instruction. Added `first_divergence` and a third contract `reveal_all_operands`.
- `shrink.py`: really deletes lines (keeping labels consistent), then simplifies operands and secrets. Campaign leaks now shrink from ~40 lines to 1-4.
- `find_leaks.py`: `--seed-list`, `--src` (unseen core), `--contracts`, leak classes read off the trace, writes `results/leak_report.json`.
- `repair.py`: new. 382 candidate patches (text mutations + one timing template) produce patched RTL, accepted only through regression, riscv-tests, contract-trace equivalence and the finder.
- `top.sv`: the trace now reports opB = 0 for loads (a load has no rs2; its immediate bits aliased rs2 and made `reveal_operands` noisy).

**Dead ends and bugs found on the way (mine and the assistant's).**
1. First Part D run accepted only `tie MemRead_in=1` ("every instruction is a load"). That patch makes ALU results show up as data addresses in the trace, so every pair turns into a program leak and the hardware leak "disappears". It blinds the contract rather than fixing the hardware. Fix: a repair must leave the contract trace of fixed programs unchanged (timing only).
2. I then rejected the real repairs, because my short-scan optimisation made the leaky core look like it had only the store class. Fix: baseline classes come from the leak report.
3. A leak class was attributed to a branch just because a branch came before the store that really leaked. Fix: blame the branch only if its operands differ between the two runs.
4. The written `composite/RTL` was the wrong patch (loop variable shadowing), and flag repairs were only `-D` defines, not edits to the RTL. Caught because a large fresh-seed validation of the written RTL still showed 3 branch leaks while the in-memory check said 0. Both fixed; flags are source edits now.
5. A 5-seed x 100-program held-out check said "0 leaks" for a composite that still had a rare branch leak. Only the 1500-pair fresh-seed run showed it: a lesson about small budgets that matches Part D's weak-check result.

**New finding: a leak in a feature Part A did not discuss.** A branch whose taken and not-taken targets are the same address leaves the PC trace identical, but a taken branch flushes the pipeline (+2 cycles). Part A argued only about the cache and the silent store; this one is real. Repair: every branch flushes and refetches (constant penalty), `template:branch_constant_latency`.

**Next.** RV32M (data-dependent multiplier) as a second variable-latency unit; SymbiYosys equivalence proof for the repaired store path; Verilator for throughput; a smarter repair search than blind mutation.
