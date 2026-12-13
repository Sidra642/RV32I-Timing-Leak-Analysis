#!/usr/bin/env python3
"""
Part D -- repair tool (real implementation).

Tries each candidate in REPAIR_DICTIONARY (a set of compile-time -D
defines for RTL/mem_timing.sv). A candidate is ACCEPTED only if:
  1. the 80-test functional regression passes under these defines, AND
  2. the rv32ui riscv-tests gate passes (same 2 expected failures as the
     leaky core) under these defines, AND
  3. find_leaks.py, run with the FULL budget (5 seeds, 100 programs/seed
     -- the same budget shown in Part C to reliably find the planted
     leak), finds ZERO hardware_leak results under constant_time.

For every ACCEPTED candidate, measures cycle cost on 4 small benchmarks
and also re-checks acceptance under a deliberately small ("weak") budget
(1 seed, 5 programs) to see whether the weak check would have wrongly
accepted something the full check correctly rejects.

Needs patches to test_pipeline.py, run_pair.py and run_riscv_tests.py's
build() functions to accept a `defines` dict -- see notes/part_d_outline.md.

Usage:
    python3 tools/repair.py --tests ~/riscv-tests
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, 'tests'))
import test_pipeline as tp          # noqa: E402
import run_riscv_tests as rv        # noqa: E402
sys.path.insert(0, HERE)
import run_pair as rp               # noqa: E402
import contracts as ct              # noqa: E402
import gen_secret_program as gsp    # noqa: E402

REPAIR_DICTIONARY = {
    'repair1_disable_skip':        {'CFG_SILENT_SKIP': 0},
    'repair3_disable_cache':       {'CFG_CACHE_EN': 0},             # expected to FAIL (control)
    'repair4_zero_all_penalties':  {'CFG_MISS_PENALTY': 0, 'CFG_WRITE_PENALTY': 0,
                                    'CFG_SILENT_SKIP': 0},
}

BENCHMARKS = {
    # idempotent stores: silent in the leaky core, real in any repair that
    # disables the skip -- this is where cost should differ
    'store_heavy': """
addi x5, x0, 7
addi x6, x0, 256
sw x5, 0(x6)
sw x5, 0(x6)
sw x5, 0(x6)
sw x5, 0(x6)
""",
    # changing values each time -- never silent even in the leaky core,
    # so no repair should show any cost difference here
    'mem_copy': """
addi x6, x0, 300
addi x5, x0, 1
sw x5, 0(x6)
addi x5, x0, 2
sw x5, 4(x6)
addi x5, x0, 3
sw x5, 8(x6)
lw  x7, 0(x6)
lw  x8, 4(x6)
lw  x9, 8(x6)
""",
    # loads only -- repairs 1/2 should show zero difference; repair 4
    # (which also zeroes the miss penalty) is expected to differ here
    'table_lookup': """
addi x6, x0, 400
lw x1, 0(x6)
lw x2, 4(x6)
lw x3, 8(x6)
lw x4, 12(x6)
""",
    'mixed': """
addi x5, x0, 9
addi x6, x0, 500
sw   x5, 0(x6)
lw   x7, 0(x6)
add  x8, x7, x7
sw   x5, 0(x6)
sw   x8, 4(x6)
""",
}


def measure_cycles(work, defines):
    """Build once with these defines, run each benchmark, return
    {name: cycles}."""
    rp_work = rp.build(tb_path=os.path.join(REPO, 'tb', 'tb_trace.sv'), defines=defines)
    try:
        out = {}
        for name, body in BENCHMARKS.items():
            asm = body + '\nhalt: jal x0, halt\n'
            trace = rp.run_one(rp_work, asm)
            trimmed = ct.trim_halt_loop(trace)
            out[name] = ct.total_cycles(trimmed)
        return out
    finally:
        rp.cleanup(rp_work)


def check_regression(defines):
    work = tp.build.__globals__  # not used directly; call tp.build then run tests inline
    import tempfile
    w = tempfile.mkdtemp(prefix='repair_regress_')
    try:
        tp.build(os.path.join(REPO, 'RTL'), w, defines=defines)
        tests = tp.directed_tests() + [(f'random_seed_{s}', tp.gen_random(s)) for s in range(20)]
        tests = [(n, t + tp.HALT) for n, t in tests]
        for name, text in tests:
            words = tp.assemble(text)
            exp_regs, exp_mem, steps = tp.iss(words)
            regs, mem, err = tp.run_rtl(w, words, steps, 10)
            bad = [err] if err else tp.compare(exp_regs, exp_mem, regs, mem)
            if bad:
                return False, f'{name}: {bad[0]}'
        return True, f'{len(tests)} tests passed'
    finally:
        import shutil
        shutil.rmtree(w, ignore_errors=True)


def check_riscv_tests(defines, tests_dir):
    import tempfile
    w = tempfile.mkdtemp(prefix='repair_rv_')
    try:
        os.makedirs(os.path.join(w, 'env'))
        open(os.path.join(w, 'env', 'riscv_test.h'), 'w').write(rv.RISCV_TEST_H)
        open(os.path.join(w, 'link.ld'), 'w').write(rv.LINK_LD)
        rv.build_rtl(os.path.join(REPO, 'RTL'), w, defines=defines)
        import glob
        srcs = sorted(glob.glob(os.path.join(tests_dir, 'isa', 'rv32ui', '*.S')))
        unexpected = []
        for s in srcs:
            name = os.path.splitext(os.path.basename(s))[0]
            status, detail = rv.run_one(w, tests_dir, s, 60, 200000)
            if status != 'PASS' and name not in rv.EXPECTED_FAIL:
                unexpected.append((name, status, detail))
        return len(unexpected) == 0, unexpected
    finally:
        import shutil
        shutil.rmtree(w, ignore_errors=True)


def check_no_leak(defines, seeds, max_programs, n=40):
    work = rp.build(tb_path=os.path.join(REPO, 'tb', 'tb_trace.sv'), defines=defines)
    try:
        found = []
        for s in range(seeds):
            for i in range(max_programs):
                program_seed = s * 1_000_003 + i
                asm_a, asm_b, sa, sb = gsp.gen_pair(program_seed, n=n)
                ta, tb, truncated = rp.run_two(work, asm_a, asm_b)
                if truncated:
                    continue
                if ct.classify(ta, tb, 'constant_time') == 'hardware_leak':
                    found.append((s, i))
        return len(found) == 0, found
    finally:
        rp.cleanup(work)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tests', required=True, help='path to riscv-tests')
    ap.add_argument('--weak-seeds', type=int, default=1)
    ap.add_argument('--weak-programs', type=int, default=5)
    args = ap.parse_args()

    results = {}
    t_start = time.time()

    for name, defines in REPAIR_DICTIONARY.items():
        print(f'\n=== Candidate: {name}  defines={defines} ===')

        ok_regress, detail_r = check_regression(defines)
        print(f'  regression: {"PASS" if ok_regress else "FAIL"} ({detail_r})')
        if not ok_regress:
            results[name] = {'accepted': False, 'reason': 'regression'}
            continue

        ok_rv, detail_rv = check_riscv_tests(defines, args.tests)
        print(f'  riscv-tests: {"PASS" if ok_rv else "FAIL"} ({detail_rv if not ok_rv else "ok"})')
        if not ok_rv:
            results[name] = {'accepted': False, 'reason': 'riscv-tests'}
            continue

        ok_leak, found = check_no_leak(defines, seeds=5, max_programs=100)
        print(f'  full-budget leak check: {"PASS (no leak)" if ok_leak else f"FAIL (leak at {found})"}')
        if not ok_leak:
            results[name] = {'accepted': False, 'reason': 'still leaks (full budget)'}
            continue

        print('  ACCEPTED -- measuring cost and weak-check sensitivity...')
        costs = measure_cycles(None, defines)  # work arg unused inside, builds its own
        ok_weak, found_weak = check_no_leak(defines, seeds=args.weak_seeds,
                                            max_programs=args.weak_programs)
        results[name] = {
            'accepted': True, 'costs': costs,
            'weak_check_passed': ok_weak,
        }
        print(f'  costs: {costs}')
        print(f'  weak-budget check (seeds={args.weak_seeds}, programs={args.weak_programs}): '
             f'{"also passes" if ok_weak else "WOULD HAVE REJECTED (weak check is stricter here -- unusual, note it)"}')

    # leaky core's own weak-check behaviour (for comparison)
    print('\n=== Leaky core (no repair) under the WEAK budget ===')
    ok_leaky_weak, found_leaky_weak = check_no_leak({}, seeds=args.weak_seeds,
                                                     max_programs=args.weak_programs)
    print(f'  leaky core looks clean under weak budget: {ok_leaky_weak} '
         f'(if True, this demonstrates the weak-check risk directly: '
         'the UNREPAIRED core would be wrongly accepted)')

    elapsed = time.time() - t_start
    print(f'\n=== Summary (total time {elapsed:.0f}s) ===')
    accepted = [n for n, r in results.items() if r['accepted']]
    print(f'Accepted: {accepted}')
    print(f'Rejected: {[n for n in results if n not in accepted]}')
    if accepted:
        cheapest = min(accepted, key=lambda n: sum(results[n]['costs'].values()))
        print(f'Recommended (lowest total cost among accepted): {cheapest}')

    out_path = os.path.join(REPO, 'results', 'part_d_results.md')
    with open(out_path, 'w') as f:
        f.write('# Part D results\n\n')
        f.write(f'Leaky core under weak budget (seeds={args.weak_seeds}, '
               f'programs={args.weak_programs}): looks clean = {ok_leaky_weak}\n\n')
        f.write('| candidate | accepted | reason/cost | weak-check agrees |\n')
        f.write('|---|---|---|---|\n')
        for n, r in results.items():
            if r['accepted']:
                f.write(f'| {n} | yes | {r["costs"]} | {r["weak_check_passed"]} |\n')
            else:
                f.write(f'| {n} | no | {r["reason"]} | - |\n')
    print(f'\nWritten to {out_path}')


if __name__ == '__main__':
    main()
