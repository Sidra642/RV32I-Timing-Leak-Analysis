#!/usr/bin/env python3
"""
Part C, step 3 -- two-run runner.

Builds the RTL once with the real tb/tb_trace.sv (the retirement-trace
testbench from Part A, unchanged), then runs an assembled program through
it and returns the parsed trace. run_two() runs a matched (asm_a, asm_b)
pair and returns both traces plus a flag for whether either run looked
truncated (reached the cycle budget without ever reaching its halt loop
-- in which case the trace must NOT be trusted for classification, since
a cut-off trace is a simulation artifact, not a measurement; see the
Part B silent-store bug in the notebook for why this check exists).

Usage (needs the real RTL + Icarus; no self-test without them):
    python3 tools/run_pair.py            # tiny smoke-test program, both runs
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, 'tests'))
import test_pipeline as tp   # noqa: E402  (for assemble() -- single source of truth for the ISA)
sys.path.insert(0, HERE)
import contracts as ct       # noqa: E402


def build(src_dir=None, tb_path=None):
    """Compile RTL/*.sv + tb/tb_trace.sv once. Returns the temp folder
    containing sim.out. Caller is responsible for cleanup()."""
    src_dir = src_dir or os.path.join(REPO, 'RTL')
    tb_path = tb_path or os.path.join(REPO, 'tb', 'tb_trace.sv')
    if not os.path.exists(tb_path):
        sys.exit(f'{tb_path} not found -- Part A step 1 (retirement trace) '
                 'must exist before Part C can run')
    work = tempfile.mkdtemp(prefix='findleak_')
    import glob
    rtl_files = sorted(glob.glob(os.path.join(src_dir, '*.sv')) +
                       glob.glob(os.path.join(src_dir, '*.v')))
    r = subprocess.run(['iverilog', '-g2012', '-s', 'tb_trace', '-o', 'sim.out'] +
                       rtl_files + [tb_path], cwd=work, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout + r.stderr)
        sys.exit('iverilog compile failed')
    return work


def cleanup(work):
    import shutil
    shutil.rmtree(work, ignore_errors=True)


def run_one(work, asm_text, cycles=None, timeout=10):
    """Assemble asm_text, run it on the already-built sim.out, return the
    parsed (untrimmed) trace as a list of dicts. Raises on a simulator
    timeout (the subprocess kind -- a true zero-delay hang), but a run
    that merely never reached its halt loop within +CYCLES returns a
    valid-looking trace that the caller must check with looks_truncated()."""
    words = tp.assemble(asm_text)
    if cycles is None:
        cycles = len(words) * 20 + 100   # generous: worst case every instr misses+writes
    with open(os.path.join(work, 'program.hex'), 'w') as f:
        f.write('\n'.join(f'{w:08x}' for w in words) + '\n')
    try:
        r = subprocess.run(['vvp', 'sim.out', f'+CYCLES={cycles}'], cwd=work,
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError('simulator timed out (zero-delay loop?) -- this is '
                           'a real hang, not a cycle-budget issue')
    trace = ct.parse_trace(r.stdout)
    if not trace:
        raise RuntimeError(f'no RET lines in simulator output; stdout tail:\n'
                           f'{r.stdout[-1000:]}')
    return trace


def looks_truncated(trace):
    """True if the run was cut off before the program reached its halt
    loop -- i.e. trim_halt_loop found no earlier repeat of the final PC,
    meaning the program was still running (not looping) when +CYCLES ran
    out. A truncated trace must never be fed to classify(): see the Part B
    notebook entry for what happens when a cut-off run is mistaken for a
    real measurement."""
    trimmed = ct.trim_halt_loop(trace)
    return len(trimmed) == len(trace)   # trim removed nothing -> no loop was ever seen


def run_two(work, asm_a, asm_b, cycles=None, timeout=10):
    """Run both halves of a pair. Returns (trace_a, trace_b, truncated)
    where truncated is True if EITHER run looks cut off -- the caller
    should discard such a pair rather than classify it."""
    ta = run_one(work, asm_a, cycles, timeout)
    tb = run_one(work, asm_b, cycles, timeout)
    truncated = looks_truncated(ta) or looks_truncated(tb)
    return ta, tb, truncated


if __name__ == '__main__':
    # Smoke test: the same sw/lw/add/rdcycle program from Part A step 1,
    # run twice (it's deterministic, so both runs must be identical and
    # classify as 'clean' under both contracts).
    PROG = """
addi x1, x0, 5
sw   x1, 64(x0)
lw   x2, 64(x0)
add  x3, x2, x2
rdcycle x4
halt: jal x0, halt
"""
    work = build()
    try:
        ta, tb, truncated = run_two(work, PROG, PROG)
        print(f'run A: {len(ta)} retirements, run B: {len(tb)} retirements, '
             f'truncated={truncated}')
        for name in ('constant_time', 'reveal_operands'):
            result = ct.classify(ta, tb, name)
            print(f'  classify under {name}: {result} (must be "clean")')
            assert result == 'clean'
        print('self-test OK')
    finally:
        cleanup(work)
