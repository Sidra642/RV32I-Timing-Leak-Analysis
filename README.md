# Leak, Find, Fix: timing leaks in a 5-stage RV32I core

A five-stage RV32I core with a cycle counter (`rdcycle`), a direct-mapped blocking data cache and a
silent-store skip, plus tools that attack it, automatically find its timing leaks, and automatically
repair them. Report: [`REPORT.md`](REPORT.md). Lab notebook: [`notes/notebook.md`](notes/notebook.md).

## Requirements
Icarus Verilog >= 12, Python 3 (+ matplotlib for the plots), `riscv64-unknown-elf-gcc`, and a clone of
[riscv-tests](https://github.com/riscv-software-src/riscv-tests) (`git clone --recursive`, default location `~/riscv-tests`).

## One command per result
| Command | Produces |
|---|---|
| `make selftest` | self-tests of every tool module |
| `make regress` | 80-test functional regression against a Python reference model (Part A) |
| `make riscv-tests` | rv32ui gate, `results/riscv_tests.txt` (Part A) |
| `make attacks` | both attacks, `results/attack_*.csv` and `.png` (Part B) |
| `make campaign` | leak-finding campaign, `results/part_c_campaign.md`, `results/leak_report.json` (Part C) |
| `make repair` | repair search, `results/part_d_results.md`, patched RTL in `results/repairs/` (Part D; about 10 minutes on 2 cores) |
| `make all` | everything above, in order |

`make repair` reads the report written by `make campaign`, so run the campaign first.

## Running on someone else's seeds or on a modified core
```bash
make campaign SEED_LIST=7,99,1234 MAX_PROGRAMS=200      # your own random seeds
make campaign SRC=/path/to/modified/RTL                 # an unseen version of the core
make repair   SRC=/path/to/modified/RTL RISCV_TESTS=~/riscv-tests
python3 tools/find_leaks.py --contracts constant_time reveal_operands reveal_all_operands
```
The finder only reads the retirement trace, so it needs no knowledge of what was changed. It does need
the testbench hooks `tb/tb_trace.sv` uses (`uut.tr.*`, `uut.cycle_cnt`, `uut.Data_Mem_inst.D_Memory`,
`uut.Reg_File_ID.Registers`); a core that renames them needs `tb_trace.sv` adjusted.

## Layout
`RTL/` core, `tb/` testbenches, `tests/` regression and riscv-tests runner, `tools/` attacks, finder,
shrinker, contracts, repair tool, `results/` generated outputs, `notes/` design note and history.
