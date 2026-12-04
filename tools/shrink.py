#!/usr/bin/env python3
"""
Part C, step 5 -- shrinker.

Given a (asm_a, asm_b) pair that classify()s as a hardware_leak under some
contract, reduce it to the smallest program that still leaks under that
same contract, by replacing instructions with 'nop' one at a time (never
deleting a line), so branch/jump targets and labels never need
re-resolving.

Strategy: 1-minimal delta-debugging. Repeatedly scan every non-prologue,
non-nop, non-label line; try replacing it with 'nop'; keep the change if
the pair still classifies as the SAME leak under the SAME contract;
otherwise revert. Repeat full passes until one pass makes zero changes
(a fixed point) -- this is simple and easy to explain/defend line-by-line,
which matters more here than the asymptotically faster ddmin would.

The prologue (the lines that set the secret registers) is never touched:
removing it would stop testing a secret-dependent difference at all, which
isn't a smaller leaking program, it's a different (non-)experiment.

Usage:
    python3 tools/shrink.py        # shrinks the known silent-store example
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_pair as rp   # noqa: E402
import contracts as ct  # noqa: E402

HALT = '\nhalt: jal x0, halt\n'


def split_asm(asm_text, n_prologue):
    """Split assembled text into (prologue_lines, body_lines), given the
    KNOWN number of prologue lines (gen_secret_program.py always writes
    exactly len(SECRET_REGS) prologue lines, so the caller already knows
    this -- no pattern-matching needed). The trailing halt line(s) are
    stripped from body_lines; HALT is re-appended by the caller when
    reassembling, exactly as gen_secret_program.py does."""
    lines = asm_text.strip('\n').split('\n')
    prologue = lines[:n_prologue]
    rest = lines[n_prologue:]
    body = [l for l in rest
           if l.strip() != 'halt:' and 'jal x0, halt' not in l]
    return prologue, body


def shrink_pair(prologue, body_a, body_b, contract_name, work, max_passes=20):
    """body_a and body_b must already be identical except where secret
    values appear literally in the text (used by the standalone
    secret-as-immediate style pairs from validate_classifier.py). Returns
    the shrunk (prologue, body_a, body_b, n_calls)."""
    def asm(body):
        return '\n'.join(prologue + body) + HALT

    def still_leaks(ba, bb):
        ta, tb, truncated = rp.run_two(work, asm(ba), asm(bb))
        if truncated:
            return False  # never trust a truncated run; treat as "no longer leaks"
        return ct.classify(ta, tb, contract_name) == 'hardware_leak'

    assert len(body_a) == len(body_b), 'bodies must be line-aligned to shrink in lockstep'
    n = len(body_a)
    calls = 0
    changed = True
    passes = 0
    while changed and passes < max_passes:
        changed = False
        passes += 1
        for i in range(n):
            if body_a[i].strip() == 'nop' and body_b[i].strip() == 'nop':
                continue
            if body_a[i].rstrip().endswith(':') or body_a[i].strip() == '':
                continue  # never remove a label or blank line
            trial_a = body_a.copy()
            trial_b = body_b.copy()
            trial_a[i] = 'nop'
            trial_b[i] = 'nop'
            calls += 1
            if still_leaks(trial_a, trial_b):
                body_a, body_b = trial_a, trial_b
                changed = True
    return body_a, body_b, calls


if __name__ == '__main__':
    # Self-test: take the known silent-store leak (2 real instructions),
    # pad it with 10 irrelevant nops, confirm the shrinker removes them
    # and arrives back at (close to) the original 2-instruction core.
    prologue = []  # this example embeds the secret as a literal immediate,
                  # not via a separate prologue register -- same idea,
                  # simpler for a quick self-test
    body_a = (['addi x20, x0, 4', 'sw x20, 64(x0)'] +
             [f'addi x{r}, x0, {r}' for r in range(1, 11)])  # 10 irrelevant filler lines
    body_b = (['addi x20, x0, 5', 'sw x20, 64(x0)'] +
             [f'addi x{r}, x0, {r}' for r in range(1, 11)])

    work = rp.build()
    try:
        asm_a = '\n'.join(body_a) + HALT
        asm_b = '\n'.join(body_b) + HALT
        ta, tb, truncated = rp.run_two(work, asm_a, asm_b)
        assert not truncated
        before = ct.classify(ta, tb, 'constant_time')
        print(f'before shrinking: {len(body_a)} body lines, classify = {before}')
        assert before == 'hardware_leak', 'self-test setup is wrong'

        shrunk_a, shrunk_b, calls = shrink_pair(
            [], body_a, body_b, 'constant_time', work)
        print(f'after shrinking: {len(shrunk_a)} body lines '
             f'({calls} trial runs), remaining non-nop lines:')
        for l in shrunk_a:
            if l.strip() != 'nop':
                print(f'    {l}')

        asm_a2 = '\n'.join(shrunk_a) + HALT
        asm_b2 = '\n'.join(shrunk_b) + HALT
        ta2, tb2, truncated2 = rp.run_two(work, asm_a2, asm_b2)
        assert not truncated2
        after = ct.classify(ta2, tb2, 'constant_time')
        print(f'shrunk pair still classifies as: {after}')
        assert after == 'hardware_leak', 'shrinker broke the leak -- bug!'

        non_nop = sum(1 for l in shrunk_a if l.strip() != 'nop')
        print(f'\nshrunk from 12 body lines to {non_nop} non-nop lines')
        assert non_nop <= 2, 'expected the shrinker to reduce to exactly the 2 real lines'
        print('self-test OK')
    finally:
        rp.cleanup(work)
