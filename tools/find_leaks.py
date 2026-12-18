#!/usr/bin/env python3
"""
Part C -- campaign driver.

For each random seed: generate cases, run each as a pair, classify under every
requested contract from the same two simulations, and shrink the first leak of
each KIND under the primary (first) contract. A kind is the mnemonic of the first
instruction whose timing differs; it is read from the trace, so the tool needs no
knowledge of which features the core has.

Writes results/part_c_campaign.md and results/leak_report.json (input to Part D).
"""
import argparse
import json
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

VERDICTS = ('clean', 'program_leak', 'hardware_leak')


def instruction_at(case, pc):
    text = gsp.asm(case, 0)
    insns = [l.split(':', 1)[-1].strip() for l in text.splitlines()]
    insns = [l for l in insns if l]
    return insns[pc // 4] if pc is not None and pc // 4 < len(insns) else '?'


def leak_class(case, divergence):
    """Class of the instruction that CAUSES the timing difference. A memory
    instruction stalls before it retires, so the cause is the instruction at the
    divergence; a taken branch/jump delays the instruction after it, so there the
    cause is the previous instruction."""
    at, prev, prev_differs = divergence
    mn_at = instruction_at(case, at).split()[0]
    mn_prev = instruction_at(case, prev).split()[0]
    prev_is_branch = mn_prev.startswith('b') or mn_prev in ('jal', 'jalr')
    cause = mn_prev if prev_is_branch and prev_differs else mn_at
    if cause in ('sb', 'sh', 'sw'):
        return 'store'
    if cause in ('lb', 'lh', 'lw', 'lbu', 'lhu'):
        return 'load'
    if cause.startswith('b') or cause in ('jal', 'jalr'):
        return 'branch'
    return cause


def diverging_instruction(work, case):
    ta, tb, _ = sh.run_case(work, case)
    d = ct.first_divergence(ta, tb)
    return leak_class(case, d), instruction_at(case, d[0])


def scan_leaks(work, seeds, programs, n, contract='constant_time', timeout=10):
    """Run `programs` cases for every seed; return every hardware leak seen as
    (seed, program index, class), plus the number of truncated runs."""
    found, truncated_runs = [], 0
    for s in seeds:
        for i in range(programs):
            case = gsp.gen_case(s * 1_000_003 + i, n)
            ta, tb, truncated = sh.run_case(work, case, timeout)
            if truncated:
                truncated_runs += 1
            elif ct.classify(ta, tb, contract) == 'hardware_leak':
                found.append((s, i, leak_class(case, ct.first_divergence(ta, tb))))
    return found, truncated_runs


def run_seed(work, seed, args):
    primary = args.contracts[0]
    stats = {'seed': seed, 'tried': 0, 'truncated': 0, 'leaks': {},
             'count': {c: {v: 0 for v in VERDICTS} for c in args.contracts}}
    for i in range(args.max_programs):
        case = gsp.gen_case(seed * 1_000_003 + i, args.n)
        ta, tb, truncated = sh.run_case(work, case, args.timeout)
        stats['tried'] += 1
        if truncated:
            stats['truncated'] += 1
            continue
        for c in args.contracts:
            stats['count'][c][ct.classify(ta, tb, c)] += 1
        if ct.classify(ta, tb, primary) != 'hardware_leak':
            continue
        kind = leak_class(case, ct.first_divergence(ta, tb))
        if kind not in stats['leaks']:
            stats['leaks'][kind] = {
                'programs': i + 1, 'case': case,
                'under': {c: ct.classify(ta, tb, c) for c in args.contracts}}
    return stats


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--src', default=os.path.join(REPO, 'RTL'), help='RTL folder to test')
    ap.add_argument('--seeds', type=int, default=5, help='number of seeds')
    ap.add_argument('--seed-base', type=int, default=0, help='first seed')
    ap.add_argument('--seed-list', help='explicit seeds, e.g. 7,99,1234')
    ap.add_argument('--max-programs', type=int, default=100)
    ap.add_argument('--n', type=int, default=40, help='instructions per body')
    ap.add_argument('--timeout', type=int, default=10)
    ap.add_argument('--contracts', nargs='+', default=['constant_time', 'reveal_operands'],
                    choices=sorted(ct.CONTRACTS), help='first one decides what is reported')
    ap.add_argument('--out', default=os.path.join(REPO, 'results'))
    args = ap.parse_args()
    seeds = ([int(s) for s in args.seed_list.split(',')] if args.seed_list
             else list(range(args.seed_base, args.seed_base + args.seeds)))
    primary = args.contracts[0]

    work = rp.build(src_dir=os.path.abspath(args.src))
    try:
        t0 = time.time()
        all_stats = []
        for s in seeds:
            st = run_seed(work, s, args)
            all_stats.append(st)
            print(f'seed {s}: {st["count"][primary]}  first leaks: '
                  f'{ {k: v["programs"] for k, v in st["leaks"].items()} }', flush=True)
        elapsed = time.time() - t0
        total = sum(s['tried'] for s in all_stats)

        # shrink the first leak of every (seed, kind); keep the smallest per final kind
        found, smallest, trials = [], {}, 0
        for st in all_stats:
            for kind, leak in st['leaks'].items():
                small, calls = sh.shrink(leak['case'], primary, work)
                trials += calls
                final, at_insn = diverging_instruction(work, small)
                entry = {'seed': st['seed'], 'kind_found': kind, 'kind': final,
                         'programs': leak['programs'], 'case': small,
                         'instruction': at_insn,
                         'original_lines': len(leak['case']['body'])}
                found.append(entry)
                if final not in smallest or len(small['body']) < len(smallest[final]['case']['body']):
                    smallest[final] = entry
        print(f'shrunk {len(found)} leaks with {trials} extra trials')
    finally:
        rp.cleanup(work)

    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, 'leak_report.json'), 'w') as f:
        json.dump({'contract': primary, 'n': args.n, 'leaks': found}, f, indent=1)

    kinds = sorted({k for s in all_stats for k in s['leaks']})
    with open(os.path.join(args.out, 'part_c_campaign.md'), 'w') as f:
        f.write('# Part C campaign results\n\n'
                f'seeds={seeds}, programs/seed={args.max_programs}, body={args.n}, '
                f'primary contract={primary}\n\n'
                f'Pairs: {total}, search time {elapsed:.1f} s, '
                f'**{total / elapsed:.1f} pairs/s** (shrinking not included)\n\n')
        for c in args.contracts:
            f.write(f'## Verdicts under `{c}`\n\n| seed | tried | truncated | clean | '
                    'program_leak | hardware_leak |\n|---|---|---|---|---|---|\n')
            for s in all_stats:
                n = s['count'][c]
                f.write(f'| {s["seed"]} | {s["tried"]} | {s["truncated"]} | {n["clean"]} | '
                        f'{n["program_leak"]} | {n["hardware_leak"]} |\n')
            f.write('\n')
        f.write('## Programs needed before the first leak of each kind\n\n'
                '"Kind" = class of the instruction that caused the first timing difference (store / load / branch / ...), derived from the trace and the program text only.\n\n'
                '| seed | ' + ' | '.join(kinds) + ' |\n|' + '---|' * (len(kinds) + 1) + '\n')
        for s in all_stats:
            f.write(f'| {s["seed"]} | ' + ' | '.join(
                str(s['leaks'][k]['programs']) if k in s['leaks'] else 'not found'
                for k in kinds) + ' |\n')
        f.write('\n## The same first leaks under each contract\n\n| seed | kind | '
                + ' | '.join(args.contracts) + ' |\n|' + '---|' * (len(args.contracts) + 2) + '\n')
        for s in all_stats:
            for k, v in s['leaks'].items():
                f.write(f'| {s["seed"]} | {k} | ' + ' | '.join(v['under'][c] for c in args.contracts) + ' |\n')
        f.write('\n## Smallest leaking program per kind (after shrinking)\n\n')
        for kind, e in sorted(smallest.items()):
            c = e['case']
            f.write(f'**{kind}** (seed {e["seed"]}, {e["original_lines"]} lines -> '
                    f'{len(c["body"])}); timing first differs at `{e["instruction"]}`\n\n```\n'
                    + '\n'.join(c['body']) + '\n```\n'
                    f'secret x20,x21: run A {c["regs"][0]}, run B {c["regs"][1]}  \n'
                    f'secret words at 96..127: run A {[hex(v) for v in c["mem"][0]]}, '
                    f'run B {[hex(v) for v in c["mem"][1]]}\n\n')
    print(f'{total} pairs, {total / elapsed:.1f} pairs/s; results in {args.out}')


if __name__ == '__main__':
    main()
