# Part A design note — timing features added to the 5-stage RV32I core

## What I changed

Starting from my working 5-stage pipeline (IF, ID, EX, MEM, WB, with forwarding
and load-use stall detection already in place from earlier debugging), I added:

1. **`rdcycle`** — minimal CSR support for reading a free-running cycle counter.
2. **A blocking, direct-mapped data cache** (tags only — `Data_Memory` always
   holds the correct data; the cache only decides whether an access is a hit
   or a miss, and therefore how long it takes).
3. **A silent-store skip** as the third timing feature — a store that would
   not change the value already in memory finishes 3 cycles faster than one
   that does.
4. **A pipeline freeze** mechanism so the new variable-latency memory stage
   can stall the whole pipeline without breaking forwarding or correctness.
5. **A retirement trace** (`trace_pipe` + `tb_trace`) that prints one line per
   retired instruction, which Parts B–D depend on.

## Block diagram

```mermaid
flowchart LR
    subgraph IF["IF"]
        PC[PC]
        IMEM[Instruction_Memory]
    end
    subgraph ID["ID"]
        REGF[Register_File]
        CTRL[control_unit]
        IMMG[ImmGen]
    end
    subgraph EX["EX"]
        FWD[forwarding muxes]
        ALU[ALU]
        CSRMUX["EX result mux<br/>(CSR / jump+4 / AUIPC / LUI / ALU)"]
    end
    subgraph MEM["MEM"]
        DMEM[Data_Memory]
        CACHE["mem_timing<br/>(cache tags + silent-store check)"]
    end
    subgraph WB["WB"]
        WBMUX[WriteBack mux]
    end

    PC --> IMEM --> IFID[IF/ID reg] --> ID
    ID --> IDEX[ID/EX reg] --> EX
    EX --> EXMEM[EX/MEM reg] --> MEM
    MEM --> MEMWB[MEM/WB reg] --> WB
    WB -. write back .-> REGF

    %% NEW: cycle counter -> CSR mux
    CYC["cycle_cnt<br/>(free-running counter)"]:::new -->|is_csr_EX| CSRMUX
    CTRL -->|is_csr| IDEX

    %% NEW: mem_timing stall fan-out
    EXMEM -->|addr, MemRead, MemWrite| CACHE:::new
    DMEM -->|silent_store| CACHE
    CACHE -->|mem_stall| STALL{{mem_stall}}:::new
    STALL -.freeze.-> PC
    STALL -.freeze.-> IFID
    STALL -.hold.-> IDEX
    STALL -.hold.-> EXMEM
    STALL -.hold.-> MEMWB

    %% NEW: trace shadow pipeline
    IDEX -.-> TR1[trace_pipe: ID]:::new
    TR1 --> TR2[EX]:::new --> TR3[MEM]:::new --> TR4[WB]:::new
    STALL -.freeze.-> TR1
    TR4 -->|retire_WB: cycle,pc,addr,opA,opB| OUT[/retirement trace/]:::new

    classDef new fill:#ffe9a8,stroke:#b8860b,stroke-width:2px;
```

(Yellow boxes/signals are new for Part A; everything else is the pipeline I
already had.)

## Latency table

| Feature | Case | Extra cycles | Measured |
|---|---|---|---|
| Load | hit | 0 | 2 |
| Load | miss | +8 | 10 |
| Store | hit, value changes | +3 | 5 |
| Store | hit, silent (no change) | +0 | 2 |
| Store | miss, value changes | +8 +3 | 13 |
| Store | miss, silent | +8 | 10 |
| `rdcycle` | always | 0 | — |

All measured by bracketing the instruction under test with two `rdcycle`
reads and subtracting (see `scratch/` runs in the notebook). Cache: 16
lines × 16-byte lines (256 B), miss penalty 8 cycles. Store write penalty
3 cycles.

## Contract-violation reasoning

I use the constant-time contract from the background section: an observer
may learn the sequence of instruction addresses and data addresses, but
nothing about data values.

- **Cache (compliant).** A hit or miss is determined entirely by the
  sequence of addresses touched (whether the same cache line was accessed
  recently). The contract already reveals the address sequence, so cache
  timing adds no information beyond what the contract allows.
- **Silent-store skip (violates the contract).** Whether the store takes 3
  extra cycles depends on whether the *value* being written equals the
  value already in memory — not on any address. Two runs with the same
  instruction and data addresses but different secret values can produce
  different timing. This is the feature Part B's attack 2 exploits.
- **`rdcycle` (not a leak by itself).** It reveals nothing about program
  state on its own; it is the measurement tool an attacker uses to turn
  the silent-store timing difference into an observation.

## Correctness gate

- **rv32ui (riscv-tests):** 40 passed, 2 expected failures, 0 unexpected
  failures.
  - `ma_data` fails: my `Data_Memory` does not trap on misaligned accesses
    (unaligned `sh`/`sw` are silently ignored), and the core has no trap
    mechanism at all.
  - `fence_i` fails: instruction memory and data memory are separate
    arrays, so a store can never change what the instruction fetch stage
    sees (no self-modifying code is possible by construction).
  - `rv32um` was not run: RV32M (multiply/divide) is not implemented. My
    third timing feature is the silent-store skip instead of a
    variable-latency multiplier, per the task's listed options.
- **Functional regression:** 80 directed + random RV32I programs checked
  against a Python reference model (all registers + all data-memory words),
  covering forwarding (EX/MEM, MEM/WB, register-file write-through),
  load-use stalls, all branch types and corner cases, `jal`/`jalr`, and
  `lui`/`auipc`. All 80 pass before and after the Part A changes, including
  with the cache/stall features switched on.

## Honest limitations

- The cache stores **tags only**; `Data_Memory` is the single source of
  truth for data, so a tag-array bug cannot cause wrong results, only wrong
  *timing* — which is appropriate here since timing is the subject of the
  study, not a risk to correctness.
- I found (and documented in the notebook) a **false load-use stall**:
  an instruction's unused `rs2` field can coincidentally match a prior
  load's destination register (because immediate bits overlap the `rs2`
  field position), triggering an unnecessary stall. It does not affect
  correctness and does not depend on secret data, but it does add noise to
  hand-computed cycle counts and will add noise to Part C's random
  programs.
- No interrupts, exceptions, or misaligned-access traps are implemented,
  which is why `ma_data` fails the correctness gate (documented above
  rather than silently skipped).

## Addendum (Part C findings that change the reasoning above)

- **The branch flush is a second, unplanned leak.** I argued only about the cache and the silent-store skip. A conditional branch whose taken and not-taken paths reach the same address has the same PC trace in both outcomes, but a taken branch flushes IF/ID and ID/EX (+2 cycles). Timing therefore depends on a secret-dependent comparison while the contract trace is identical. It is rare in random programs (it needs the branch target to equal the fall-through), which is why it appeared in 1 of 5 seeds at 100 programs/seed. For ordinary branches the PC trace already reveals the direction, so the contract allows that.
- **The silent store leaks through memory contents, not only operands.** `silent_store` compares the stored value with what memory already holds, so the timing also depends on the old memory value. A contract that reveals store operands does not cover that, which is why 4 of 5 first store leaks stay hardware leaks under `reveal_operands`.
- **Latencies re-measured** with the probes in `tools/repair.py` (`PROBES`): cache miss +8 over a hit, real store +3, silent store +0, taken branch +2 over not-taken.
- The retirement trace reports opB = 0 for loads (a load has no rs2).
