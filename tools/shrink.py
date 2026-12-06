#!/usr/bin/env python3
"""
Part C, step 5 -- shrinker.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_pair as rp
import contracts as ct

HALT = '\nhalt: jal x0, halt\n'


def split_asm(asm_text, n_prologue):
    lines = asm_text.strip('\n').split('\n')
    prologue = lines[:n_prologue]
    rest = lines[n_prologue:]
    body = [l for l in rest if l.strip() != 'halt:' and 'jal x0, halt' not in l]
    return prologue, body


def _removable(line):
    s = line.strip()
    return s != 'nop' and s != '' and not s.endswith(':')


def shrink_pair(prologue, body_a, body_b, contract_name, work, max_passes=20):
    assert len(body_a) == len(body_b), 'bodies must be line-aligned to shrink in lockstep'

    def asm(body):
        return '\n'.join(prologue + body) + HALT

    def still_leaks(ba, bb):
        ta, tb, truncated = rp.run_two(work, asm(ba), asm(bb))
        if truncated:
            return False
        return ct.classify(ta, tb, contract_name) == 'hardware_leak'

    n = len(body_a)
    calls = 0

    chunk = max(1, n // 2)
    while chunk >= 1:
        i = 0
        while i < n:
            lo, hi = i, min(i + chunk, n)
            trial_a, trial_b = body_a.copy(), body_b.copy()
            any_removed = False
            for j in range(lo, hi):
                if _removable(body_a[j]):
                    trial_a[j] = 'nop'
                    trial_b[j] = 'nop'
                    any_removed = True
            if any_removed:
                calls += 1
                if still_leaks(trial_a, trial_b):
                    body_a, body_b = trial_a, trial_b
            i += chunk
        chunk //= 2

    changed, passes = True, 0
    while changed and passes < max_passes:
        changed, passes = False, passes + 1
        for i in range(n):
            if not _removable(body_a[i]):
                continue
            trial_a, trial_b = body_a.copy(), body_b.copy()
            trial_a[i] = 'nop'
            trial_b[i] = 'nop'
            calls += 1
            if still_leaks(trial_a, trial_b):
                body_a, body_b = trial_a, trial_b
                changed = True

    return body_a, body_b, calls


if __name__ == '__main__':
    body_a = (['addi x20, x0, 4', 'sw x20, 64(x0)'] +
             [f'addi x{r}, x0, {r}' for r in range(1, 11)])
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
        assert before == 'hardware_leak'

        shrunk_a, shrunk_b, calls = shrink_pair([], body_a, body_b, 'constant_time', work)
        non_nop = [l for l in shrunk_a if l.strip() != 'nop']
        print(f'after shrinking: {len(shrunk_a)} body lines ({calls} trial runs), non-nop lines:')
        for l in non_nop:
            print(f'    {l}')

        asm_a2 = '\n'.join(shrunk_a) + HALT
        asm_b2 = '\n'.join(shrunk_b) + HALT
        ta2, tb2, truncated2 = rp.run_two(work, asm_a2, asm_b2)
        assert not truncated2
        after = ct.classify(ta2, tb2, 'constant_time')
        print(f'shrunk pair still classifies as: {after}')
        assert after == 'hardware_leak'
        print(f'\nshrunk from 12 body lines to {len(non_nop)} non-nop lines')
        assert len(non_nop) <= 2
        print('self-test OK')
    finally:
        rp.cleanup(work)
