#!/usr/bin/env python3
"""
Part C, step 6 -- campaign driver ("one command that runs a campaign").

For each of several random seeds, generates up to --max-programs secret
program pairs, runs each pair ONCE through the simulator, and classifies
the resulting traces under BOTH contracts (constant_time, reveal_operands)
without re-simulating. Tracks, per seed:
  - how many programs were tried before the first hardware_leak was found
    (under constant_time -- the primary contract),
  - what that same pair classifies as under reveal_operands (the
    "explain what changes between contracts" comparison),
  - the shrunk (minimal) form of that first leak, and whether it contains
    a store instruction (evidence for *why* it leaks -- the silent-store
    skip only ever acts on a store; if a shrunk leak has NO store, that
    would mean the cache alone produced a reportable leak, which Part A
    argued it should not -- this script checks for that explicitly).

Also reports overall throughput (pairs/second) and a results table,
written to results/part_c_campaign.md.

Usage:
    python3 tools/find_leaks.py                          # defaults: 5 seeds, 40 programs each
    python3 tools/find_leaks.py --seeds 10 --max-programs 100
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import run_pair as rp              # noqa: E402
import contracts as ct             # noqa: E402
import gen_secret_program as gsp   # noqa: E402
import shrink as sh                # noqa: E402

PRIMARY_CONTRACT = 'constant_time'
SECONDARY_CONTRACT = 'reveal_operands'
N_PROLOGUE = len(gsp.SECRET_REGS)


def contains_store(lines):
    return any(l.strip().split(' ', 1)[0] in ('sb', 'sh', 'sw') for l in lines)


def run_seed(work, master_seed, max_programs, body_n, timeout):
    """Returns a dict of everything measured for one seed."""
    stats = {
        'seed': master_seed, 'tried': 0, 'truncated': 0,
        'clean_ct': 0, 'program_leak_ct': 0, 'hardware_leak_ct': 0,
        'hardware_leak_ro': 0,  # how many of the ct-hardware-leaks are STILL
                               # hardware_leak under reveal_operands (should be ~0)
        'first_leak_idx': None,
        'first_leak_secondary_result': None,
        'shrunk_lines': None,
        'shrunk_contains_store': None,
        'shrunk_calls': None,
    }
    first_leak_pair = None  # (prologue, body_a, body_b) once found

    for i in range(max_programs):
        program_seed = master_seed * 1_000_003 + i
        asm_a, asm_b, sa, sb = gsp.gen_pair(program_seed, n=body_n)
        stats['tried'] += 1
        ta, tb, truncated = rp.run_two(work, asm_a, asm_b, timeout=timeout)
        if truncated:
            stats['truncated'] += 1
            continue

        result_ct = ct.classify(ta, tb, PRIMARY_CONTRACT)
        if result_ct == 'clean':
            stats['clean_ct'] += 1
        elif result_ct == 'program_leak':
            stats['program_leak_ct'] += 1
        else:  # hardware_leak
            stats['hardware_leak_ct'] += 1
            result_ro = ct.classify(ta, tb, SECONDARY_CONTRACT)
            if result_ro == 'hardware_leak':
                stats['hardware_leak_ro'] += 1
            if stats['first_leak_idx'] is None:
                stats['first_leak_idx'] = i
                stats['first_leak_secondary_result'] = result_ro
                prologue, body_a = sh.split_asm(asm_a, N_PROLOGUE)
                _, body_b = sh.split_asm(asm_b, N_PROLOGUE)
                first_leak_pair = (prologue, body_a, body_b)

    if first_leak_pair is not None:
        prologue, body_a, body_b = first_leak_pair
        shrunk_a, shrunk_b, calls = sh.shrink_pair(
            prologue, body_a, body_b, PRIMARY_CONTRACT, work)
        non_nop = [l for l in shrunk_a if l.strip() != 'nop']
        stats['shrunk_lines'] = non_nop
        stats['shrunk_contains_store'] = contains_store(non_nop)
        stats['shrunk_calls'] = calls

    return stats


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--seeds', type=int, default=5, help='number of random seeds (>=5 per the task)')
    ap.add_argument('--max-programs', type=int, default=40, help='programs generated per seed')
    ap.add_argument('--n', type=int, default=40, help='instructions per generated body')
    ap.add_argument('--timeout', type=int, default=10, help='seconds per simulation run')
    args = ap.parse_args()

    work = rp.build()
    t0 = time.time()
    all_stats = []
    try:
        for s in range(args.seeds):
            print(f'--- seed {s} ---', flush=True)
            stats = run_seed(work, s, args.max_programs, args.n, args.timeout)
            all_stats.append(stats)
            found = (f'first hardware_leak at program {stats["first_leak_idx"]}'
                    if stats['first_leak_idx'] is not None else 'NO leak found')
            print(f'  tried={stats["tried"]} truncated={stats["truncated"]} '
                 f'clean={stats["clean_ct"]} program_leak={stats["program_leak_ct"]} '
                 f'hardware_leak={stats["hardware_leak_ct"]} -- {found}')
    finally:
        rp.cleanup(work)
    elapsed = time.time() - t0

    total_pairs = sum(s['tried'] for s in all_stats)
    throughput = total_pairs / elapsed if elapsed > 0 else float('inf')

    # ---- the required checks ----
    seeds_with_leak = [s for s in all_stats if s['first_leak_idx'] is not None]
    seeds_without_leak = [s for s in all_stats if s['first_leak_idx'] is None]
    false_cache_leaks = [s for s in seeds_with_leak
                         if s['shrunk_contains_store'] is False]
    reclassified = [s for s in seeds_with_leak
                   if s['first_leak_secondary_result'] != 'hardware_leak']

    # ---- write the results table ----
    out_dir = os.path.join(REPO, 'results')
    os.makedirs(out_dir, exist_ok=True)
    md_path = os.path.join(out_dir, 'part_c_campaign.md')
    with open(md_path, 'w') as f:
        f.write('# Part C campaign results\n\n')
        f.write(f'seeds={args.seeds}, max_programs/seed={args.max_programs}, '
               f'body length={args.n} instructions\n\n')
        f.write(f'Total pairs run: {total_pairs}  \n')
        f.write(f'Wall time: {elapsed:.1f} s  \n')
        f.write(f'**Throughput: {throughput:.2f} pairs/second**\n\n')
        f.write('## Per-seed results (primary contract: constant_time)\n\n')
        f.write('| seed | tried | truncated | clean | program_leak | hardware_leak '
               '| first leak @ | under reveal_operands |\n')
        f.write('|---|---|---|---|---|---|---|---|\n')
        for s in all_stats:
            fl = s['first_leak_idx'] if s['first_leak_idx'] is not None else '-'
            ro = s['first_leak_secondary_result'] or '-'
            f.write(f'| {s["seed"]} | {s["tried"]} | {s["truncated"]} | '
                   f'{s["clean_ct"]} | {s["program_leak_ct"]} | '
                   f'{s["hardware_leak_ct"]} | {fl} | {ro} |\n')
        f.write(f'\n**Seeds that found a leak within the budget: '
               f'{len(seeds_with_leak)}/{args.seeds}**  \n')
        if seeds_without_leak:
            f.write(f'Seeds with no leak found (raise --max-programs to search further): '
                   f'{[s["seed"] for s in seeds_without_leak]}\n\n')
        f.write('\n## Smallest leaking program found, per seed (after shrinking)\n\n')
        for s in seeds_with_leak:
            f.write(f'**seed {s["seed"]}** (found at program {s["first_leak_idx"]}, '
                   f'shrunk with {s["shrunk_calls"]} trial runs):\n```\n')
            for l in s['shrunk_lines']:
                f.write(l + '\n')
            f.write('```\n')
            f.write(f'Contains a store instruction: **{s["shrunk_contains_store"]}** '
                   '(the silent-store skip only ever fires on a store -- a shrunk '
                   'leak with no store would need separate explanation)\n\n')
        f.write('\n## Required checks\n\n')
        f.write(f'- **False leak on a compliant feature (cache)**: '
               f'{len(false_cache_leaks)} seed(s) shrunk to a leak with NO store '
               f'instruction. ')
        if false_cache_leaks:
            f.write('**This needs investigation -- see the shrunk programs above '
                   'for the offending seed(s).**\n')
        else:
            f.write('None found -- every leak the tool reported traced back to a '
                   'store, consistent with Part A\'s argument that the cache '
                   '(address-only timing) does not violate the contract.\n')
        f.write(f'- **Contract swap**: {len(reclassified)}/{len(seeds_with_leak)} '
               f'of the constant_time hardware_leaks are reclassified as something '
               f'other than hardware_leak under reveal_operands (expected: all of '
               f'them, since revealing the store\'s operand explains the timing '
               f'difference the contract itself now permits observing).\n')

    print(f'\nResults written to {md_path}')
    print(f'Total pairs: {total_pairs}, wall time: {elapsed:.1f}s, '
         f'throughput: {throughput:.2f} pairs/s')
    print(f'Seeds that found a leak: {len(seeds_with_leak)}/{args.seeds}')
    print(f'False leaks on a compliant feature: {len(false_cache_leaks)} '
         '(expected 0)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
