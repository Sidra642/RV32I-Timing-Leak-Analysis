#!/usr/bin/env python3
"""
Part C -- shrinker (delta debugging).

Lines are DELETED from the one shared body (both runs stay identical, and labels
are kept so branches still assemble). Every trial is re-simulated and kept only if
it is still a hardware leak under the same contract. After deletion, operands and
secrets are simplified the same way. Repeats until nothing changes.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_pair as rp              # noqa: E402
import contracts as ct             # noqa: E402
import gen_secret_program as gsp   # noqa: E402


def run_case(work, case, timeout=10):
    return rp.run_two(work, gsp.asm(case, 0), gsp.asm(case, 1), timeout=timeout,
                      mem_a=case['mem'][0], mem_b=case['mem'][1])


def leaks(work, case, contract):
    ta, tb, truncated = run_case(work, case)
    return not truncated and ct.classify(ta, tb, contract) == 'hardware_leak'


def used_labels(lines):
    return {t for l in lines if not l.endswith(':') for t in re.findall(r'\bL\d+\b', l)}


def drop_dead_labels(lines):
    used = used_labels(lines)
    return [l for l in lines if not l.endswith(':') or l[:-1] in used]


def simpler(line):
    """Candidate simplifications of one instruction (registers -> x0, immediate -> 0)."""
    if line.endswith(':'):
        return
    mn, rest = line.split(None, 1)
    ops = [o.strip() for o in rest.split(',')]
    first_src = 0 if mn in tp_stores else 1
    for i in range(first_src, len(ops)):
        if re.fullmatch(r'x[1-9]\d*', ops[i]):
            yield f'{mn} ' + ', '.join(ops[:i] + ['x0'] + ops[i + 1:])
        elif re.fullmatch(r'-?[1-9]\d*', ops[i]):
            yield f'{mn} ' + ', '.join(ops[:i] + ['0'] + ops[i + 1:])


tp_stores = ('sb', 'sh', 'sw')


def shrink(case, contract, work):
    """Returns (smallest case found, number of trials)."""
    calls = 0

    def attempt(**change):
        nonlocal calls, case
        trial = dict(case, **change)
        calls += 1
        if leaks(work, trial, contract):
            case = trial
            return True
        return False

    changed = True
    while changed:
        changed = False
        # 1. delete chunks of instructions, halving the chunk size
        chunk = max(1, len(case['body']) // 2)
        while chunk >= 1:
            i = 0
            while i < len(case['body']):
                body = case['body']
                trial = drop_dead_labels(
                    [l for j, l in enumerate(body) if not (i <= j < i + chunk) or l.endswith(':')])
                if trial != body and attempt(body=trial):
                    changed = True
                else:
                    i += chunk
            chunk //= 2
        # 2. simplify operands
        i = 0
        while i < len(case['body']):
            for new in simpler(case['body'][i]):
                body = list(case['body'])
                body[i] = new
                if attempt(body=body):
                    changed = True
                    break
            i += 1
        # 3. simplify secrets: zero them, or make them equal in both runs
        for key in ('regs', 'mem'):
            for k in range(len(case[key][0])):
                a, b = case[key][0][k], case[key][1][k]
                for new in ((0, 0), (a, a), (0, b), (a, 0)):
                    if new == (a, b) or sum(map(bool, new)) > sum(map(bool, (a, b))):
                        continue
                    pair = [list(case[key][0]), list(case[key][1])]
                    pair[0][k], pair[1][k] = new
                    if attempt(**{key: [tuple(pair[0]), tuple(pair[1])]}):
                        changed = True
                        break
    return case, calls


if __name__ == '__main__':
    body = ['addi x1, x0, 1', 'addi x2, x0, 2', 'sw x20, 64(x0)'] + \
           [f'addi x{r}, x0, {r}' for r in range(3, 12)]
    case = {'body': body, 'regs': [(4, 0), (5, 0)], 'mem': [(0,) * 8, (0,) * 8]}
    work = rp.build()
    try:
        assert leaks(work, case, 'constant_time')
        small, calls = shrink(case, 'constant_time', work)
        print(f'{len(body)} lines -> {len(small["body"])} in {calls} trials: {small["body"]} '
              f'secrets {small["regs"]}')
        assert len(small['body']) == 1
        print('self-test OK')
    finally:
        rp.cleanup(work)
