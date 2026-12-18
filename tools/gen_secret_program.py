#!/usr/bin/env python3
"""
Part C -- secret-program generator.

A "case" is one random public program plus two sets of secret values:
  * secret registers x20, x21 (set by a two-line prologue), and
  * secret memory: 8 words at byte addresses 96..127, written into memory by the
    testbench before the program starts (tb_trace.sv, +SECMEM).
Both runs execute the identical body. Loads and stores always use the public base
x30, so a secret can change what is stored or loaded, never (directly) where.
Branches and jumps only go forward, so every program terminates.

Secret values are mostly small, with corner cases and some full-range words, so
that both "happens to equal another value" and "large operand" behaviour occur.
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tests'))
import test_pipeline as tp  # noqa: E402

SECRET_REGS = (20, 21)
N_SECRET_WORDS = 8


def gen_body(seed, n=40):
    rnd = random.Random(seed)
    pool = [1, 2, 3, 4, 5, 6, 7, 8] + list(SECRET_REGS)
    R = lambda: f'x{rnd.choice(pool)}'
    S = lambda: f'x{rnd.choice(pool + [0])}'
    body, labels = [], {}
    kinds = ['r', 'i', 'sh', 'ld', 'st', 'br', 'jal', 'upper']
    weights = [30, 25, 8, 12, 10, 8, 2, 3]
    for i in range(n):
        k = rnd.choices(kinds, weights)[0]
        if k == 'r':
            body.append(f'{rnd.choice(list(tp.R_OPS))} {R()}, {S()}, {S()}')
        elif k == 'i':
            body.append(f'{rnd.choice(list(tp.I_OPS))} {R()}, {S()}, {rnd.randint(-2048, 2047)}')
        elif k == 'sh':
            body.append(f'{rnd.choice(list(tp.SH_OPS))} {R()}, {S()}, {rnd.randint(0, 31)}')
        elif k in ('ld', 'st'):
            op = rnd.choice(list(tp.LD_OPS if k == 'ld' else tp.ST_OPS))
            step = {'lw': 4, 'sw': 4, 'lh': 2, 'lhu': 2, 'sh': 2}.get(op, 1)
            reg = R() if k == 'ld' else S()
            body.append(f'{op} {reg}, {rnd.randrange(-32, 96, step)}(x30)')
        elif k in ('br', 'jal'):
            t = min(i + 1 + rnd.randint(1, 4), n)
            labels.setdefault(t, f'L{t}')
            if k == 'br':
                body.append(f'{rnd.choice(list(tp.BR_OPS))} {S()}, {S()}, {labels[t]}')
            else:
                body.append(f'jal {R()}, {labels[t]}')
        else:
            body.append(f'{rnd.choice(["lui", "auipc"])} {R()}, {rnd.randint(0, 0xFFFFF)}')
    lines = ['addi x30, x0, 32']
    for i, ins in enumerate(body):
        if i in labels:
            lines.append(labels[i] + ':')
        lines.append(ins)
    if n in labels:
        lines.append(labels[n] + ':')
    return lines


def _value(rng, wide):
    r = rng.random()
    if r < 0.6:
        return rng.randint(0, 7)
    if r < 0.8:
        return rng.choice([0, 1, -1, -2048, 2047])
    return rng.randint(-(1 << 31), (1 << 31) - 1) if wide else rng.randint(-2048, 2047)


def gen_case(seed, n=40):
    rng = random.Random(seed ^ 0xC0FFEE)
    while True:
        regs = [tuple(_value(rng, False) for _ in SECRET_REGS) for _ in range(2)]
        mem = [tuple(_value(rng, True) & 0xFFFFFFFF for _ in range(N_SECRET_WORDS))
               for _ in range(2)]
        if regs[0] != regs[1] or mem[0] != mem[1]:
            break
    return {'body': gen_body(seed, n), 'regs': regs, 'mem': mem}


def asm(case, which):
    prologue = [f'addi x{r}, x0, {v}' for r, v in zip(SECRET_REGS, case['regs'][which])]
    return '\n'.join(prologue + case['body']) + tp.HALT


if __name__ == '__main__':
    for seed in range(20):
        c = gen_case(seed)
        a, b = tp.assemble(asm(c, 0)), tp.assemble(asm(c, 1))
        assert len(a) == len(b) and a[2:] == b[2:]
    print('self-test OK')
