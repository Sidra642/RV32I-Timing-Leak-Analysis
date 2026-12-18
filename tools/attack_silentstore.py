#!/usr/bin/env python3
"""
Part B, Attack 2 -- silent-store contract-violation attack.

Victim (constant-time): always stores the SAME fixed register (holding the
secret, 0-15) to the SAME fixed address ADDR. No branch, no address, depends
on the secret -- only the stored *value* does, so a constant-time-style
victim still leaks.

Attacker: for each guess g in 0..15, first writes g into ADDR directly
(untimed), then calls the victim (which stores the secret into ADDR) and
times that one store with rdcycle. If g == secret the store is silent
(fast, ~2 cycles); otherwise it's a real write (~5 cycles, +3 write
penalty). The guess with the SMALLEST measured delta is the secret
-- the opposite of Attack 1, where the leaking line is the SLOWEST.

A one-time warm-up store installs ADDR's cache line before the loop so
every timed store is a hit; only the write-penalty signal is measured,
never a cache-miss penalty.

Usage:
    python3 tools/attack_silentstore.py
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import attack_common as ac  # noqa: E402

ADDR = 256  # byte address, word-aligned, outside the 32-word MEM_INIT preload
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def program(secret):
    lines = [
        f'addi x9, x0, {secret}',   # the secret value the victim will store
        f'addi x11, x0, {ADDR}',    # fixed address, known to the attacker too
        'sw   x0, 0(x11)',          # warm-up: install the line (untimed)
    ]
    for g in range(16):
        dest = 16 + g
        lines += [
            f'addi x12, x0, {g}',
            'sw   x12, 0(x11)',     # baseline: memory now holds g (untimed)
            'rdcycle x3',
            'jal  x1, victim',
            'rdcycle x5',
            f'sub x{dest}, x5, x3',
        ]
    # victim is defined ONCE, after the loop, reached only via jal/jalr
    lines += [
        'jal  x0, after_victim',   # skip over the victim body when falling through
        'victim:',
        'sw   x9, 0(x11)',          # the leaky store: timing depends on g==secret
        'jalr x0, 0(x1)',
        'after_victim:',
    ]
    return '\n'.join(lines) + ac.HALT


def run_all(work):
    rows = []
    for secret in range(16):
        regs = ac.run_program(work, program(secret))
        deltas = regs[16:32]
        recovered = deltas.index(min(deltas))   # fastest = silent = matches secret
        rows.append({
            'secret': secret,
            'recovered': recovered,
            'correct': recovered == secret,
            'delta_at_secret': deltas[secret],
            'deltas': deltas,
        })
    return rows


def main():
    work = ac.build()
    try:
        rows = run_all(work)
    finally:
        ac.cleanup(work)

    n_correct = sum(r['correct'] for r in rows)
    print(f'Attack 2 (silent-store leak): recovered {n_correct}/16 secrets correctly\n')
    print(f'{"secret":>6} {"recovered":>10} {"correct":>8} {"delta@secret":>13}')
    for r in rows:
        print(f'{r["secret"]:>6} {r["recovered"]:>10} {str(r["correct"]):>8} '
              f'{r["delta_at_secret"]:>13}')

    out_dir = os.path.join(REPO, 'results')
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, 'attack_silentstore.csv')
    with open(csv_path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['secret', 'recovered', 'correct', 'delta_at_secret'] +
                   [f'guess{i}' for i in range(16)])
        for r in rows:
            w.writerow([r['secret'], r['recovered'], r['correct'],
                       r['delta_at_secret']] + r['deltas'])
    print(f'\nCSV written to {csv_path}')

    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        print('matplotlib not available; skipping plot (CSV above has the raw data).')
        return 0 if n_correct == 16 else 1

    secrets = [r['secret'] for r in rows]
    at_secret = [r['delta_at_secret'] for r in rows]
    baseline = []
    for r in rows:
        others = [d for i, d in enumerate(r['deltas']) if i != r['secret']]
        others.sort()
        baseline.append(others[len(others) // 2])

    fig, ax = plt.subplots(figsize=(7, 4))
    colors = ['#2e8b57' if r['correct'] else '#c0392b' for r in rows]
    ax.bar(secrets, at_secret, color=colors,
           label='measured cycles for the store\nmatching the true secret (silent)')
    ax.plot(secrets, baseline, 'k--', marker='o', markersize=3,
            label='median cycles for the other 15 guesses (real store)')
    ax.set_xlabel('secret value (0-15)')
    ax.set_ylabel('measured cycles')
    ax.set_title('Attack 2: silent-store leak -- cycles vs. secret value\n'
                  'green = secret recovered correctly, red = not')
    ax.set_xticks(secrets)
    ax.legend(fontsize=8)
    fig.tight_layout()
    png_path = os.path.join(out_dir, 'attack_silentstore.png')
    fig.savefig(png_path, dpi=150)
    print(f'Plot written to {png_path}')
    return 0 if n_correct == 16 else 1


if __name__ == '__main__':
    sys.exit(main())#!/usr/bin/env python3
"""
Part B, Attack 2 -- silent-store contract-violation attack.

Victim (constant-time): always stores the SAME fixed register (holding the
secret, 0-15) to the SAME fixed address ADDR. No branch, no address, depends
on the secret -- only the stored *value* does, so a constant-time-style
victim still leaks.

Attacker: for each guess g in 0..15, first writes g into ADDR directly
(untimed), then calls the victim (which stores the secret into ADDR) and
times that one store with rdcycle. If g == secret the store is silent
(fast, ~2 cycles); otherwise it's a real write (~5 cycles, +3 write
penalty). The guess with the SMALLEST measured delta is the secret
-- the opposite of Attack 1, where the leaking line is the SLOWEST.

A one-time warm-up store installs ADDR's cache line before the loop so
every timed store is a hit; only the write-penalty signal is measured,
never a cache-miss penalty.

Usage:
    python3 tools/attack_silentstore.py
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import attack_common as ac  # noqa: E402

ADDR = 256  # byte address, word-aligned, outside the 32-word MEM_INIT preload
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def program(secret):
    lines = [
        f'addi x9, x0, {secret}',   # the secret value the victim will store
        f'addi x11, x0, {ADDR}',    # fixed address, known to the attacker too
        'sw   x0, 0(x11)',          # warm-up: install the line (untimed)
    ]
    for g in range(16):
        dest = 16 + g
        lines += [
            f'addi x12, x0, {g}',
            'sw   x12, 0(x11)',     # baseline: memory now holds g (untimed)
            'rdcycle x3',
            'jal  x1, victim',
            'rdcycle x5',
            f'sub x{dest}, x5, x3',
        ]
    # victim is defined ONCE, after the loop, reached only via jal/jalr
    lines += [
        'jal  x0, after_victim',   # skip over the victim body when falling through
        'victim:',
        'sw   x9, 0(x11)',          # the leaky store: timing depends on g==secret
        'jalr x0, 0(x1)',
        'after_victim:',
    ]
    return '\n'.join(lines) + ac.HALT


def run_all(work):
    rows = []
    for secret in range(16):
        regs = ac.run_program(work, program(secret))
        deltas = regs[16:32]
        recovered = deltas.index(min(deltas))   # fastest = silent = matches secret
        rows.append({
            'secret': secret,
            'recovered': recovered,
            'correct': recovered == secret,
            'delta_at_secret': deltas[secret],
            'deltas': deltas,
        })
    return rows


def main():
    work = ac.build()
    try:
        rows = run_all(work)
    finally:
        ac.cleanup(work)

    n_correct = sum(r['correct'] for r in rows)
    print(f'Attack 2 (silent-store leak): recovered {n_correct}/16 secrets correctly\n')
    print(f'{"secret":>6} {"recovered":>10} {"correct":>8} {"delta@secret":>13}')
    for r in rows:
        print(f'{r["secret"]:>6} {r["recovered"]:>10} {str(r["correct"]):>8} '
              f'{r["delta_at_secret"]:>13}')

    out_dir = os.path.join(REPO, 'results')
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, 'attack_silentstore.csv')
    with open(csv_path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['secret', 'recovered', 'correct', 'delta_at_secret'] +
                   [f'guess{i}' for i in range(16)])
        for r in rows:
            w.writerow([r['secret'], r['recovered'], r['correct'],
                       r['delta_at_secret']] + r['deltas'])
    print(f'\nCSV written to {csv_path}')

    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except ImportError:
        print('matplotlib not available; skipping plot (CSV above has the raw data).')
        return 0 if n_correct == 16 else 1

    secrets = [r['secret'] for r in rows]
    at_secret = [r['delta_at_secret'] for r in rows]
    baseline = []
    for r in rows:
        others = [d for i, d in enumerate(r['deltas']) if i != r['secret']]
        others.sort()
        baseline.append(others[len(others) // 2])

    fig, ax = plt.subplots(figsize=(7, 4))
    colors = ['#2e8b57' if r['correct'] else '#c0392b' for r in rows]
    ax.bar(secrets, at_secret, color=colors,
           label='measured cycles for the store\nmatching the true secret (silent)')
    ax.plot(secrets, baseline, 'k--', marker='o', markersize=3,
            label='median cycles for the other 15 guesses (real store)')
    ax.set_xlabel('secret value (0-15)')
    ax.set_ylabel('measured cycles')
    ax.set_title('Attack 2: silent-store leak -- cycles vs. secret value\n'
                  'green = secret recovered correctly, red = not')
    ax.set_xticks(secrets)
    ax.legend(fontsize=8)
    fig.tight_layout()
    png_path = os.path.join(out_dir, 'attack_silentstore.png')
    fig.savefig(png_path, dpi=150)
    print(f'Plot written to {png_path}')
    return 0 if n_correct == 16 else 1


if __name__ == '__main__':
    sys.exit(main())
