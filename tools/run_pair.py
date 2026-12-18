#!/usr/bin/env python3
"""
Part C, step 3 -- two-run runner.
"""
import os
import subprocess
import sys
import tempfile
import glob
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, 'tests'))
import test_pipeline as tp
sys.path.insert(0, HERE)
import contracts as ct


def build(src_dir=None, tb_path=None, defines=None):
    src_dir = os.path.abspath(src_dir or os.path.join(REPO, 'RTL'))   # iverilog runs in a temp dir
    tb_path = tb_path or os.path.join(REPO, 'tb', 'tb_trace.sv')
    if not os.path.exists(tb_path):
        sys.exit(f'{tb_path} not found')
    work = tempfile.mkdtemp(prefix='findleak_')
    rtl_files = sorted(glob.glob(os.path.join(src_dir, '*.sv')) +
                       glob.glob(os.path.join(src_dir, '*.v')))
    define_flags = [f'-D{k}={v}' for k, v in (defines or {}).items()]
    cmd = ['iverilog', '-g2012'] + define_flags + ['-s', 'tb_trace', '-o', 'sim.out'] + rtl_files + [tb_path]
    r = subprocess.run(cmd, cwd=work, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError('iverilog compile failed:\n' + (r.stdout + r.stderr)[-800:])
    return work


def cleanup(work):
    shutil.rmtree(work, ignore_errors=True)


def run_one(work, asm_text, cycles=None, timeout=10, secmem=None):
    words = tp.assemble(asm_text)
    if cycles is None:
        cycles = len(words) * 20 + 100
    with open(os.path.join(work, 'program.hex'), 'w') as f:
        f.write('\n'.join(f'{w:08x}' for w in words) + '\n')
    args = ['vvp', 'sim.out', f'+CYCLES={cycles}']
    if secmem is not None:
        with open(os.path.join(work, 'secmem.hex'), 'w') as f:
            f.write('\n'.join(f'{v & 0xFFFFFFFF:08x}' for v in secmem) + '\n')
        args.append('+SECMEM=secmem.hex')
    try:
        r = subprocess.run(args, cwd=work,
                           capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError('simulator timed out')
    trace = ct.parse_trace(r.stdout)
    if not trace:
        raise RuntimeError(f'no RET lines; stdout tail:\n{r.stdout[-1000:]}')
    return trace


def looks_truncated(trace):
    trimmed = ct.trim_halt_loop(trace)
    return len(trimmed) == len(trace)


def run_two(work, asm_a, asm_b, cycles=None, timeout=10, mem_a=None, mem_b=None):
    ta = run_one(work, asm_a, cycles, timeout, mem_a)
    tb = run_one(work, asm_b, cycles, timeout, mem_b)
    truncated = looks_truncated(ta) or looks_truncated(tb)
    return ta, tb, truncated


if __name__ == '__main__':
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
        print(f'run A: {len(ta)} retirements, run B: {len(tb)} retirements, truncated={truncated}')
        for name in ('constant_time', 'reveal_operands'):
            result = ct.classify(ta, tb, name)
            print(f'  classify under {name}: {result} (must be "clean")')
            assert result == 'clean'
        print('self-test OK')
    finally:
        cleanup(work)
