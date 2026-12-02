#!/usr/bin/env python3
"""
Part C, step 2 -- secret-program generator.

Produces matched PAIRS of RV32I programs for two-run leak testing:
  - one shared random instruction body (the "public" program), generated
    once per seed, reusing test_pipeline.py's op tables so there is a
    single source of truth for the ISA encoding;
  - two different short prologues that load different values into a fixed
    pair of SECRET_REGS before the shared body runs.

Secret registers sit in the random body's register pool like any other
register, so the secret may (or may not, depending on the random draw)
flow into branch conditions, ALU results, and store data as the shared
body executes -- "some registers... marked secret", per the task.

Load/store addressing always uses the fixed x30 base, exactly as in
test_pipeline.gen_random -- a secret value can influence what gets
STORED, never WHERE. This keeps every generated program in-bounds
regardless of the secret's value, and it means any timing difference the
classifier later finds can only be explained by a data value, not an
address -- precisely the class of leak Part A's silent-store skip is (and
the class prime+probe on the cache is NOT, since that one depends only on
addresses, which the contract already allows).

Usage (self-test, no simulator needed):
    python3 tools/gen_secret_program.py
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tests'))
import test_pipeline as tp  # noqa: E402

SECRET_REGS = (20, 21)      # extends gen_random's register pool with these two
SECRET_RANGE = (0, 15)      # keep secrets small, matching Part B's 4-bit secrets


def _gen_body(seed, n=60):
    """Same structure as test_pipeline.gen_random, with the register pool
    widened to include SECRET_REGS, and no HALT appended (the caller
    controls prologue + body + HALT ordering so two variants can share
    one body)."""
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
        elif k == 'ld':
            op = rnd.choice(list(tp.LD_OPS))
            step = {'lw': 4, 'lh': 2, 'lhu': 2}.get(op, 1)
            body.append(f'{op} {R()}, {rnd.randrange(-32, 96, step)}(x30)')
        elif k == 'st':
            op = rnd.choice(list(tp.ST_OPS))
            step = {'sw': 4, 'sh': 2}.get(op, 1)
            body.append(f'{op} {S()}, {rnd.randrange(-32, 96, step)}(x30)')
        elif k == 'br':
            t = min(i + 1 + rnd.randint(1, 4), n)
            labels.setdefault(t, f'L{t}')
            body.append(f'{rnd.choice(list(tp.BR_OPS))} {S()}, {S()}, {labels[t]}')
        elif k == 'jal':
            t = min(i + 1 + rnd.randint(1, 4), n)
            labels.setdefault(t, f'L{t}')
            body.append(f'jal {R()}, {labels[t]}')
        else:
            body.append(f'{rnd.choice(["lui", "auipc"])} {R()}, {rnd.randint(0, 0xFFFFF)}')
    lines = ['addi x30, x0, 32']           # public data base, unchanged from gen_random
    for i, ins in enumerate(body):
        if i in labels:
            lines.append(labels[i] + ':')
        lines.append(ins)
    if n in labels:
        lines.append(labels[n] + ':')
    return '\n'.join(lines)


def _prologue(secret_vals):
    return '\n'.join(f'addi x{r}, x0, {v}' for r, v in zip(SECRET_REGS, secret_vals))


def gen_pair(seed, n=60, rng=None):
    """Return (asm_a, asm_b, secrets_a, secrets_b): two full assembly
    texts sharing the same random body, differing only in the secret
    values loaded into SECRET_REGS before the body runs. secrets_a and
    secrets_b always differ in at least one register, so the pair always
    genuinely tests a secret-dependent difference."""
    rng = rng or random.Random(seed ^ 0xC0FFEE)
    body = _gen_body(seed, n)
    while True:
        secrets_a = tuple(rng.randint(*SECRET_RANGE) for _ in SECRET_REGS)
        secrets_b = tuple(rng.randint(*SECRET_RANGE) for _ in SECRET_REGS)
        if secrets_a != secrets_b:
            break
    asm_a = _prologue(secrets_a) + '\n' + body + tp.HALT
    asm_b = _prologue(secrets_b) + '\n' + body + tp.HALT
    return asm_a, asm_b, secrets_a, secrets_b


if __name__ == '__main__':
    # Self-test: generate a few pairs, confirm both assemble, and confirm
    # the two variants of each pair are byte-identical AFTER the prologue
    # -- i.e. truly "same public instructions, different secret".
    for seed in range(5):
        asm_a, asm_b, sa, sb = gen_pair(seed, n=20)
        words_a = tp.assemble(asm_a)
        words_b = tp.assemble(asm_b)
        n_prologue = len(SECRET_REGS)
        body_a, body_b = words_a[n_prologue:], words_b[n_prologue:]
        same_body = (body_a == body_b)
        print(f'seed={seed}: secrets_a={sa} secrets_b={sb}, '
             f'{len(words_a)} words, body identical after prologue: {same_body}')
        assert same_body, 'bodies must be identical -- only the prologue may differ'
        assert sa != sb, 'a pair must always differ in at least one secret register'
    print('self-test OK')
