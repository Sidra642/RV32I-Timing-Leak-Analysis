#!/usr/bin/env python3
"""
Part B, Attack 1 -- cache prime+probe attack.

Victim: lw from table_base + secret*16        (table_base = 512, 16 lines of 16 B)
Attacker: buffer_base = 768 (= table_base + 256, so each attacker line i
          aliases the victim's table entry i in the direct-mapped cache,
          same index, different tag).

  1. PRIME:  load all 16 attacker lines (installs them in the cache).
  2. CALL:   victim loads table_base + secret*16, evicting exactly the
             attacker line that aliases that index.
  3. PROBE:  reload all 16 attacker lines, timing each with rdcycle.
             The evicted line now misses (+8 cycles); the other 15 hit.
  4. The index of the slowest reload is the recovered secret.

Everything is unrolled into straight-line code (no runtime loop counters),
so the forwarding path for each probe is identical and easy to check by
hand. Results land in x16..x31 (one register per probe line).

Usage:
    python3 tools/attack_cache.py
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import attack_common as ac  # noqa: E402

TABLE_BASE  = 512   # byte address, multiple of 256 -> clean index alignment
BUFFER_BASE = 768   # table_base + 256 = 16 lines * 16 B -> aliases every line
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def program(secret):
    lines = [
        f'addi x10, x0, {secret}',      # secret (attacker never reads this)
        f'addi x11, x0, {TABLE_BASE}',  # table base   (victim's)
        f'addi x15, x0, {BUFFER_BASE}', # buffer base  (attacker's, aliases table)
    ]
    # ---- prime: touch all 16 attacker lines ----
    for i in range(16):
        lines.append(f'lw x2, {i*16}(x15)')
    # ---- call victim ----
    lines.append('jal x1, victim')
    lines.append('jal x0, after_victim')
    lines.append('victim:')
    lines.append('slli x12, x10, 4')
    lines.append('add  x12, x12, x11')
    lines.append('lw   x13, 0(x12)')        # the leaky access
    lines.append('jalr x0, 0(x1)')
    lines.append('after_victim:')
    # ---- probe: reload all 16 lines, time each, store delta in x16..x31 ----
    for i in range(16):
        dest = 16 + i
        lines.append('rdcycle x3')
        lines.append(f'lw x4, {i*16}(x15)')
        lines.append('rdcycle x5')
        lines.append(f'sub x{dest}, x5, x3')
    return '\n'.join(lines) + ac.HALT if hasattr(ac, 'HALT') else '\n'.join(lines) + '\nhalt: jal x0, halt\n'


def run_all(work):
    rows = []
    for secret in range(16):
        regs = ac.run_program(work, program(secret))
        deltas = regs[16:32]
        recovered = deltas.index(max(deltas))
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
    print(f'Attack 1 (cache prime+probe): recovered {n_correct}/16 secrets correctly\n')
    print(f'{"secret":>6} {"recovered":>10} {"correct":>8} {"delta@secret":>13}')
    for r in rows:
        print(f'{r["secret"]:>6} {r["recovered"]:>10} {str(r["correct"]):>8} '
              f'{r["delta_at_secret"]:>13}')

    out_dir = os.path.join(REPO, 'results')
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, 'attack_cache.csv')
    with open(csv_path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['secret', 'recovered', 'correct', 'delta_at_secret'] +
                   [f'line{i}' for i in range(16)])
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
    # baseline: median delta of the 15 non-leaking lines, per run
    baseline = []
    for r in rows:
        others = [d for i, d in enumerate(r['deltas']) if i != r['secret']]
        others.sort()
        baseline.append(others[len(others) // 2])

    fig, ax = plt.subplots(figsize=(7, 4))
    colors = ['#2e8b57' if r['correct'] else '#c0392b' for r in rows]
    ax.bar(secrets, at_secret, color=colors, label='measured cycles for the table line\n'
                                                     'matching the true secret')
    ax.plot(secrets, baseline, 'k--', marker='o', markersize=3,
           label='median cycles for the other 15 lines (cache hit)')
    ax.set_xlabel('secret value (0-15)')
    ax.set_ylabel('measured cycles')
    ax.set_title('Attack 1: cache prime+probe -- cycles vs. secret value\n'
                'green = secret recovered correctly, red = not')
    ax.set_xticks(secrets)
    ax.legend(fontsize=8)
    fig.tight_layout()
    png_path = os.path.join(out_dir, 'attack_cache.png')
    fig.savefig(png_path, dpi=150)
    print(f'Plot written to {png_path}')
    return 0 if n_correct == 16 else 1


if __name__ == '__main__':
    sys.exit(main())#!/usr/bin/env python3
"""
Part B, Attack 1 -- cache prime+probe attack.

Victim: lw from table_base + secret*16        (table_base = 512, 16 lines of 16 B)
Attacker: buffer_base = 768 (= table_base + 256, so each attacker line i
          aliases the victim's table entry i in the direct-mapped cache,
          same index, different tag).

  1. PRIME:  load all 16 attacker lines (installs them in the cache).
  2. CALL:   victim loads table_base + secret*16, evicting exactly the
             attacker line that aliases that index.
  3. PROBE:  reload all 16 attacker lines, timing each with rdcycle.
             The evicted line now misses (+8 cycles); the other 15 hit.
  4. The index of the slowest reload is the recovered secret.

Everything is unrolled into straight-line code (no runtime loop counters),
so the forwarding path for each probe is identical and easy to check by
hand. Results land in x16..x31 (one register per probe line).

Usage:
    python3 tools/attack_cache.py
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import attack_common as ac  # noqa: E402

TABLE_BASE  = 512   # byte address, multiple of 256 -> clean index alignment
BUFFER_BASE = 768   # table_base + 256 = 16 lines * 16 B -> aliases every line
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def program(secret):
    lines = [
        f'addi x10, x0, {secret}',      # secret (attacker never reads this)
        f'addi x11, x0, {TABLE_BASE}',  # table base   (victim's)
        f'addi x15, x0, {BUFFER_BASE}', # buffer base  (attacker's, aliases table)
    ]
    # ---- prime: touch all 16 attacker lines ----
    for i in range(16):
        lines.append(f'lw x2, {i*16}(x15)')
    # ---- call victim ----
    lines.append('jal x1, victim')
    lines.append('jal x0, after_victim')
    lines.append('victim:')
    lines.append('slli x12, x10, 4')
    lines.append('add  x12, x12, x11')
    lines.append('lw   x13, 0(x12)')        # the leaky access
    lines.append('jalr x0, 0(x1)')
    lines.append('after_victim:')
    # ---- probe: reload all 16 lines, time each, store delta in x16..x31 ----
    for i in range(16):
        dest = 16 + i
        lines.append('rdcycle x3')
        lines.append(f'lw x4, {i*16}(x15)')
        lines.append('rdcycle x5')
        lines.append(f'sub x{dest}, x5, x3')
    return '\n'.join(lines) + ac.HALT if hasattr(ac, 'HALT') else '\n'.join(lines) + '\nhalt: jal x0, halt\n'


def run_all(work):
    rows = []
    for secret in range(16):
        regs = ac.run_program(work, program(secret))
        deltas = regs[16:32]
        recovered = deltas.index(max(deltas))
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
    print(f'Attack 1 (cache prime+probe): recovered {n_correct}/16 secrets correctly\n')
    print(f'{"secret":>6} {"recovered":>10} {"correct":>8} {"delta@secret":>13}')
    for r in rows:
        print(f'{r["secret"]:>6} {r["recovered"]:>10} {str(r["correct"]):>8} '
              f'{r["delta_at_secret"]:>13}')

    out_dir = os.path.join(REPO, 'results')
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, 'attack_cache.csv')
    with open(csv_path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['secret', 'recovered', 'correct', 'delta_at_secret'] +
                   [f'line{i}' for i in range(16)])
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
    # baseline: median delta of the 15 non-leaking lines, per run
    baseline = []
    for r in rows:
        others = [d for i, d in enumerate(r['deltas']) if i != r['secret']]
        others.sort()
        baseline.append(others[len(others) // 2])

    fig, ax = plt.subplots(figsize=(7, 4))
    colors = ['#2e8b57' if r['correct'] else '#c0392b' for r in rows]
    ax.bar(secrets, at_secret, color=colors, label='measured cycles for the table line\n'
                                                     'matching the true secret')
    ax.plot(secrets, baseline, 'k--', marker='o', markersize=3,
           label='median cycles for the other 15 lines (cache hit)')
    ax.set_xlabel('secret value (0-15)')
    ax.set_ylabel('measured cycles')
    ax.set_title('Attack 1: cache prime+probe -- cycles vs. secret value\n'
                'green = secret recovered correctly, red = not')
    ax.set_xticks(secrets)
    ax.legend(fontsize=8)
    fig.tight_layout()
    png_path = os.path.join(out_dir, 'attack_cache.png')
    fig.savefig(png_path, dpi=150)
    print(f'Plot written to {png_path}')
    return 0 if n_correct == 16 else 1


if __name__ == '__main__':
    sys.exit(main())
