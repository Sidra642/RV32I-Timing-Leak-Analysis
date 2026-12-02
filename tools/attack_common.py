#!/usr/bin/env python3
"""
Shared helpers for the Part B attack scripts.

Reuses the exact compile/run/parse machinery from tests/test_pipeline.py
(build, iss, run_rtl) instead of a second, possibly-inconsistent toolchain.
"""
import os
import sys
import shutil
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'tests'))
import test_pipeline as tp  # noqa: E402

HALT = tp.HALT
assemble = tp.assemble

TIMEOUT = 30  # seconds per simulation, same default as test_pipeline.py


def build():
    """Compile the RTL once into a fresh temp dir; call once per script run."""
    work = tempfile.mkdtemp(prefix='attack_')
    tp.build(os.path.join(REPO, 'RTL'), work)
    return work

def run_program(work, text):
    """Assemble `text`, run it on the compiled RTL, return x0..x31 as a list."""
    words = tp.assemble(text)
    # We don't use iss() for a step count: its reference memory model is
    # only 32 words (matching the regression's small preload), and our
    # attack programs touch addresses well past that (the 8 KB cache
    # attack buffer, etc.). We don't need golden register/memory values
    # here anyway -- only real-RTL timing -- so just use the instruction
    # count directly. run_rtl budgets cycles = steps*16 + 100, which is
    # generous enough to cover per-instruction stalls (miss penalty 8,
    # write penalty 3) many times over.
    steps = len(words)
    regs, mem, err = tp.run_rtl(work, words, steps, TIMEOUT)
    if err:
        raise RuntimeError(f'simulation error: {err}')
    return [regs[i] for i in range(32)]

def cleanup(work):
    shutil.rmtree(work, ignore_errors=True)
