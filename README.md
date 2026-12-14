# Leak, Find, Fix: 5-stage RV32I core

Research task: timing leaks in my own RV32I core (Parts A to D).

## Layout
│
├── Makefile                 # Automated experiment runner
├── README.md                # Setup and execution instructions
│
├── RTL/
├── tests/
├── tools/
│
└── results/
    ├── part_c_campaign.md
    ├── part_d_results.md
    ├── riscv_tests.txt

## Automated Research Workflow

A Makefile is provided to simplify execution and evaluation of the Leak, Find, Fix research experiments.

### Run the complete workflow

```bash
make all
```

### Run individual stages

| Command | Description |
|---|---|
| `make regress` | Run pipeline regression tests (Part A) |
| `make riscv-tests` | Run RISC-V architectural tests |
| `make attacks` | Execute cache and silent-store attacks (Part B) |
| `make campaign` | Run automated leak-finding campaign (Part C) |
| `make repair` | Run repair search and validation (Part D) |

### Customize experiment parameters

```bash
make campaign SEEDS=10 MAX_PROGRAMS=200
```

```bash
make repair RISCV_TESTS=/path/to/riscv-tests
```

### Clean generated results

```bash
make clean-results
```

Generated experiment outputs are stored in the `results/` directory.

**Note:** Python 3, GNU Make, the required Python dependencies, and the RISC-V test suite must be available before running the workflow. Run commands from the repository root.
=======
# RV32I-Timing-Leak-Analysis
A five-stage pipelined RV32I processor extended with timing features for hardware security research. Implements cycle counting, data caching, and variable-latency execution to investigate timing side-channel vulnerabilities, with automated leak detection and RTL repair.
