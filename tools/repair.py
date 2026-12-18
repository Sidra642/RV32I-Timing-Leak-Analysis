#!/usr/bin/env python3
"""
Part D -- repair tool.

Input : an RTL folder and the leak report written by tools/find_leaks.py.
Output: patched RTL (results/repairs/<id>/RTL + patch.diff) and results/part_d_results.md.

Candidate patches (all automatic, none written for a specific leak):
  flag     flip a `define CFG_*` style configuration constant
  tie      tie one instance port connection to 1'b0 / 1'b1
  const    replace the right-hand side of one `assign` / `wire x = ...` by 1'b0 / 1'b1
  template constant-latency branches (every branch flushes, taken or not)
  none     no change (control)
The trace instrumentation (module trace_pipe and its instance) is never mutated, so a
patch cannot hide a leak by blinding the finder.

A candidate is ACCEPTED for a leak class C only if
  1. it compiles and the functional regression passes,
  2. the rv32ui riscv-tests pass (same expected failures as Part A),
  3. the contract trace of fixed programs is unchanged (a repair changes timing only), and
  4. the Part C finder, run on the patched core with the fixed budget, finds no leak of
     class C and no class that the unpatched core did not already have.
The shrunk leak cases are replayed first as a cheap extra requirement; the finder run decides.
Every leak the finder sees is recorded once per candidate, so the "weak check" (smaller
budgets) is evaluated on the very same data, for any budget.
"""
import argparse
import difflib
import glob
import json
import multiprocessing as mp
import os
import re
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, 'tests'))
sys.path.insert(0, HERE)
import test_pipeline as tp          # noqa: E402
import run_riscv_tests as rv        # noqa: E402
import run_pair as rp               # noqa: E402
import contracts as ct              # noqa: E402
import find_leaks as fl             # noqa: E402
import shrink as sh                 # noqa: E402

CONTRACT = 'constant_time'
WEAK_SCAN = 20      # programs per seed scanned for candidates that fix nothing

BENCHMARKS = {
    'store_heavy': 'addi x5, x0, 7\naddi x6, x0, 256\n' + 'sw x5, 0(x6)\n' * 6,
    'mem_copy': '\n'.join(['addi x6, x0, 300'] +
                          [f'addi x5, x0, {i + 1}\nsw x5, {4 * i}(x6)' for i in range(4)] +
                          [f'lw x{7 + i}, {4 * i}(x6)' for i in range(4)]),
    'table_lookup': 'addi x6, x0, 400\n' + '\n'.join(f'lw x{1 + i}, {16 * i}(x6)' for i in range(6)) + '\n' +
                    '\n'.join(f'lw x{1 + i}, {16 * i}(x6)' for i in range(6)),
    'branch_loop': 'addi x5, x0, 12\nloop: addi x5, x5, -1\nbne x5, x0, loop',
    'mixed': 'addi x5, x0, 9\naddi x6, x0, 500\nsw x5, 0(x6)\nlw x7, 0(x6)\nadd x8, x7, x7\n'
             'sw x5, 0(x6)\nsw x8, 4(x6)\nbeq x7, x8, skip\naddi x9, x0, 1\nskip: addi x10, x0, 2',
}

TEMPLATES = [   # (id, description, file regex, [(pattern, replacement)])
    ('branch_constant_latency',
     'every conditional branch flushes and refetches, taken or not (constant penalty)',
     r'.*\.sv', [
         (r"\(\(jump_EX == 2'b11\) & branch_taken_EX\)", "(jump_EX == 2'b11)"),
         (r"(assign\s+redirect_target_EX\s*=\s*\(jump_EX == 2'b10\)\s*\?\s*\{jalr_target_EX\[31:1\], 1'b0\}\s*):\s*branch_target_EX;",
          r"\1 : ((jump_EX == 2'b11) && !branch_taken_EX) ? (PC_EX + 32'd4) : branch_target_EX;"),
     ]),
]


# ----------------------------------------------------------------------------- candidates
def read_src(src):
    return {os.path.basename(f): open(f).read()
            for f in sorted(glob.glob(os.path.join(src, '*.sv')) + glob.glob(os.path.join(src, '*.v')))}


def protected_spans(text):
    """Character spans that hold the trace instrumentation (never mutated)."""
    spans = [m.span() for m in re.finditer(r'\btrace_pipe\s+\w+\s*\(.*?\)\s*;', text, re.S)]
    if re.search(r'^\s*module\s+trace_pipe\b', text, re.M):
        spans.append((0, len(text)))
    return spans


def line_of(text, pos):
    return text.count('\n', 0, pos) + 1


def make_candidates(files):
    """Yield dicts {id, family, desc, edits:[(file,start,end,new)], defines:{}}."""
    yield {'id': 'none', 'family': 'none', 'desc': 'no change (control)', 'edits': [], 'defines': {}}
    for fn, text in files.items():
        for m in re.finditer(r'`ifndef\s+(\w+)\s*\n\s*`define\s+\1\s+(\d+)', text):
            for alt in (0, 1):
                if alt != int(m.group(2)):   # the default value is edited in the source itself
                    yield {'id': f'flag:{m.group(1)}={alt}', 'family': 'flag', 'defines': {},
                           'edits': [(fn, m.start(2), m.end(2), str(alt))],
                           'desc': f'{m.group(1)} {m.group(2)} -> {alt}'}
    for tid, desc, fre, subs in TEMPLATES:
        for fn, text in files.items():
            if re.fullmatch(fre, fn) and all(len(re.findall(p, text)) == 1 for p, _ in subs):
                edits = []
                for p, r in subs:
                    m = re.search(p, text)
                    edits.append((fn, m.start(), m.end(), m.expand(r)))
                yield {'id': f'template:{tid}', 'family': 'template', 'desc': desc,
                       'edits': edits, 'defines': {}}
    for fn, text in files.items():
        prot = protected_spans(text)
        inside = lambda a, b: any(s <= a and b <= e for s, e in prot)
        for m in re.finditer(r'\.(\w+)\s*\(\s*([^()]*(?:\([^()]*\))?[^()]*?)\s*\)', text):
            port, expr = m.group(1), m.group(2).strip()
            a, b = m.span(2)
            if (not expr or port in ('clk', 'reset', 'rst') or re.fullmatch(r"\d*'?[bdh]?\d+", expr)
                    or inside(a, b)):
                continue
            for c in ("1'b0", "1'b1"):
                yield {'id': f'tie:{fn}:{line_of(text, a)}:{port}={c[-1]}', 'family': 'tie',
                       'desc': f'{fn}:{line_of(text, a)} tie .{port}({expr}) to {c}',
                       'edits': [(fn, a, b, c)], 'defines': {}}
        for m in re.finditer(r'^[ \t]*(?:assign\s+(\w+)|wire\s+(?:\[[^\]]*\]\s*)?(\w+))\s*=\s*([^;]+);', text, re.M):
            name = m.group(1) or m.group(2)
            a, b = m.span(3)
            if inside(a, b):
                continue
            for c in ("1'b0", "1'b1"):
                yield {'id': f'const:{fn}:{line_of(text, a)}:{name}={c[-1]}', 'family': 'const',
                       'desc': f'{fn}:{line_of(text, a)} {name} = {c}', 'edits': [(fn, a, b, c)],
                       'defines': {}}


def apply_candidate(files, cand):
    out = dict(files)
    by_file = {}
    for fn, a, b, new in cand['edits']:
        by_file.setdefault(fn, []).append((a, b, new))
    for fn, eds in by_file.items():
        eds.sort(reverse=True)
        for (a, b, _), (a2, b2, _) in zip(eds, eds[1:]):
            if b2 > a:
                raise ValueError('overlapping edits')
        t = out[fn]
        for a, b, new in eds:
            t = t[:a] + new + t[b:]
        out[fn] = t
    return out


def write_src(files, folder):
    os.makedirs(folder, exist_ok=True)
    for fn, t in files.items():
        open(os.path.join(folder, fn), 'w').write(t)


# ----------------------------------------------------------------------------- checks
def check_regression(folder, defines, extra_random=30):
    w = tempfile.mkdtemp(prefix='rep_reg_')
    try:
        try:
            tp.build(folder, w, defines=defines)
        except (SystemExit, RuntimeError):
            return False, 'compile'
        tests = tp.directed_tests() + [(f'random_{s}', tp.gen_random(s)) for s in range(extra_random)]
        for name, text in tests:
            words = tp.assemble(text + tp.HALT)
            exp_regs, exp_mem, steps = tp.iss(words)
            regs, mem, err = tp.run_rtl(w, words, steps, 10)
            bad = [err] if err else tp.compare(exp_regs, exp_mem, regs, mem)
            if bad:
                return False, f'{name}: {bad[0]}'
        return True, f'{len(tests)} tests'
    finally:
        shutil.rmtree(w, ignore_errors=True)


def check_riscv_tests(folder, defines, tests_dir):
    w = tempfile.mkdtemp(prefix='rep_rv_')
    try:
        os.makedirs(os.path.join(w, 'env'))
        open(os.path.join(w, 'env', 'riscv_test.h'), 'w').write(rv.RISCV_TEST_H)
        open(os.path.join(w, 'link.ld'), 'w').write(rv.LINK_LD)
        try:
            rv.build_rtl(folder, w, defines=defines)
        except (SystemExit, RuntimeError):
            return False, 'compile'
        bad = []
        for s in sorted(glob.glob(os.path.join(tests_dir, 'isa', 'rv32ui', '*.S'))):
            name = os.path.splitext(os.path.basename(s))[0]
            status, detail = rv.run_one(w, tests_dir, s, 60, 200000)
            if status != 'PASS' and name not in rv.EXPECTED_FAIL:
                bad.append(name)
        return not bad, ('unexpected failures: ' + ','.join(bad)) if bad else 'ok'
    finally:
        shutil.rmtree(w, ignore_errors=True)


PROBES = {   # tiny programs whose differences give the latency of each case
    'load_hit':  'addi x6, x0, 600\nlw x1, 0(x6)\nlw x2, 0(x6)',
    'load_miss': 'addi x6, x0, 600\nlw x1, 0(x6)\nlw x2, 16(x6)',
    'st_silent': 'addi x6, x0, 700\naddi x5, x0, 1\naddi x7, x0, 2\nlw x1, 0(x6)\nsw x5, 0(x6)\nsw x5, 0(x6)',
    'st_real':   'addi x6, x0, 700\naddi x5, x0, 1\naddi x7, x0, 2\nlw x1, 0(x6)\nsw x5, 0(x6)\nsw x7, 0(x6)',
    'st_none':   'addi x6, x0, 700\naddi x5, x0, 1\naddi x7, x0, 2\nlw x1, 0(x6)\nsw x5, 0(x6)\nnop',
}


def measure_cycles(folder, defines):
    """(cycles per benchmark, latency probes). Probes: extra cycles of a cache miss over a
    hit, of a real store over a nop, and of a silent store over a nop."""
    work = rp.build(src_dir=folder, defines=defines)
    try:
        run = lambda b: ct.total_cycles(ct.trim_halt_loop(rp.run_one(work, b + '\nhalt: jal x0, halt\n')))
        costs = {n: run(b) for n, b in BENCHMARKS.items()}
        p = {k: run(b) for k, b in PROBES.items()}
        return costs, {'miss': p['load_miss'] - p['load_hit'], 'store_real': p['st_real'] - p['st_none'],
                       'store_silent': p['st_silent'] - p['st_none']}
    finally:
        rp.cleanup(work)


def reference_traces(work, n):
    """Contract traces (pc, addr) of a few fixed programs on the UNPATCHED core."""
    import gen_secret_program as gsp
    progs = [(gsp.asm(c, 0), c['mem'][0]) for c in (gsp.gen_case(7000 + i, n) for i in range(6))]
    progs += [(b + '\nhalt: jal x0, halt\n', None) for b in BENCHMARKS.values()]
    return [(a, m, ct.contract_constant_time(ct.trim_halt_loop(rp.run_one(work, a, secmem=m))))
            for a, m in progs]


def same_contract_trace(work, refs):
    """A repair may change timing, never which instructions retire or which data
    addresses they use. Without this check a patch could 'fix' a leak by changing
    what the instrumentation reports (e.g. making every instruction look like a load)."""
    for asm, mem, proj in refs:
        if ct.contract_constant_time(ct.trim_halt_loop(rp.run_one(work, asm, secmem=mem))) != proj:
            return False
    return True


def replay(work, cases):
    """Classes whose shrunk leak case no longer leaks (None = patch broke the run)."""
    fixed = set()
    for cls, case in cases:
        try:
            ta, tb, trunc = sh.run_case(work, case)
        except RuntimeError:
            return None
        if trunc:
            return None
        if ct.classify(ta, tb, CONTRACT) != 'hardware_leak':
            fixed.add(cls)
    return fixed


def evaluate(job):
    cand, files, ctx = job
    t0 = time.time()
    res = {'id': cand['id'], 'family': cand['family'], 'desc': cand['desc'], 'stage': 'compile'}
    tmp = tempfile.mkdtemp(prefix='rep_src_')
    try:
        try:
            write_src(apply_candidate(files, cand), tmp)
            work = rp.build(src_dir=tmp, defines=cand['defines'])
        except (RuntimeError, ValueError):
            return res
        try:
            res['stage'] = 'trace-equivalence'
            try:
                if not same_contract_trace(work, ctx['refs']):
                    return res
            except RuntimeError:
                return res
            res['stage'] = 'regression'
            ok, res['regression'] = check_regression(tmp, cand['defines'])
            if not ok:
                return res
            res['stage'] = 'riscv-tests'
            ok, res['riscv'] = check_riscv_tests(tmp, cand['defines'], ctx['tests'])
            if not ok:
                return res
            res['replay_fixed'] = None
            fixed = replay(work, ctx['cases'])
            res['replay_fixed'] = sorted(fixed) if fixed is not None else None
            res['stage'] = 'scan'
            # A patch whose replay shows every leak still present is already rejected for
            # certain, so it only gets the short scan the weak-check sweep needs.
            progs = ctx['programs'] if fixed else min(ctx['programs'], WEAK_SCAN)
            found, trunc = fl.scan_leaks(work, ctx['seeds'], progs, ctx['n'], CONTRACT)
            res['scan'], res['truncated'], res['scan_programs'] = found, trunc, progs
            res['cost'], res['probe'] = measure_cycles(tmp, cand['defines'])
            res['stage'] = 'done'
        finally:
            rp.cleanup(work)
    except Exception as e:      # a broken mutant must never kill the whole search
        res['error'] = f'{type(e).__name__}: {e}'
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        res['secs'] = round(time.time() - t0, 1)
    return res


# ----------------------------------------------------------------------------- analysis
def verdict(res, cls, base_classes, seeds, programs):
    """Full-budget acceptance of one candidate for one class."""
    if res['stage'] != 'done' or not res.get('replay_fixed') or cls not in res['replay_fixed']:
        return False
    if any(c == cls for _, _, c in res['scan']):
        return False
    if any(c not in base_classes for _, _, c in res['scan']):
        return False                      # introduced a new kind of leak
    return True


def weak_accepts(res, cls, n_seeds, n_programs):
    """Would a check with only n_seeds x n_programs programs have accepted it?"""
    if res['stage'] != 'done':
        return False
    return not any(c == cls and s < n_seeds and i < n_programs for s, i, c in res['scan'])


def preserves_features(res, leaky_probe):
    """True if the cache miss penalty and the latency of a real store are unchanged, i.e. the
    repair removed the data-dependent shortcut but did not delete a latency feature."""
    p = res['probe']
    return p['miss'] == leaky_probe['miss'] and p['store_real'] == leaky_probe['store_real']


def total(cost):
    return sum(cost.values())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--src', default=os.path.join(REPO, 'RTL'))
    ap.add_argument('--report', default=os.path.join(REPO, 'results', 'leak_report.json'))
    ap.add_argument('--tests', required=True, help='path to riscv-tests')
    ap.add_argument('--seeds', type=int, default=5)
    ap.add_argument('--programs', type=int, default=100)
    ap.add_argument('--n', type=int, default=None, help='body length (default: from report)')
    ap.add_argument('--heldout-seeds', type=int, default=5)
    ap.add_argument('--validate-programs', type=int, default=300,
                    help='programs per seed for the final fresh-seed validation (seeds 2000..2004)')
    ap.add_argument('--jobs', type=int, default=os.cpu_count() or 1)
    ap.add_argument('--max-candidates', type=int, default=0, help='0 = all')
    ap.add_argument('--out', default=os.path.join(REPO, 'results'))
    args = ap.parse_args()

    report = json.load(open(args.report))
    n = args.n or report['n']
    classes = sorted({l['kind'] for l in report['leaks']})
    cases = []
    for cls in classes:
        best = sorted((l for l in report['leaks'] if l['kind'] == cls), key=lambda l: len(l['case']['body']))
        cases += [(cls, l['case']) for l in best[:2]]
    files = read_src(args.src)
    cands = list(make_candidates(files))
    if args.max_candidates:
        cands = cands[:args.max_candidates]
    seeds = list(range(args.seeds))
    ref_work = rp.build(src_dir=args.src)
    try:
        refs = reference_traces(ref_work, n)
    finally:
        rp.cleanup(ref_work)
    ctx = {'tests': os.path.expanduser(args.tests), 'cases': cases, 'seeds': seeds,
           'programs': args.programs, 'n': n, 'refs': refs}
    print(f'leak classes in report: {classes}; {len(cands)} candidate patches; '
          f'budget {args.seeds} seeds x {args.programs} programs; {args.jobs} workers', flush=True)

    t0 = time.time()
    with mp.Pool(args.jobs) as pool:
        results = []
        for k, r in enumerate(pool.imap_unordered(evaluate, [(c, files, ctx) for c in cands]), 1):
            results.append(r)
            if k % 25 == 0 or r['stage'] == 'done':
                print(f'  [{k}/{len(cands)}] {r["id"]}: reached {r["stage"]}', flush=True)
    order = {c['id']: i for i, c in enumerate(cands)}
    results.sort(key=lambda r: order[r['id']])
    by_id = {c['id']: c for c in cands}
    base = next(r for r in results if r['id'] == 'none')
    base_classes = set(classes) | {c for _, _, c in base['scan']}
    print(f'search took {time.time() - t0:.0f}s; leaky core scan finds classes {sorted(base_classes)}')

    stage_count = {}
    for r in results:
        stage_count[r['stage']] = stage_count.get(r['stage'], 0) + 1
    survivors = [r for r in results if r['stage'] == 'done']

    # ---- per class: accepted repairs, ranking, choice
    chosen, table = {}, {}
    for cls in classes:
        acc = [r for r in survivors if verdict(r, cls, base_classes, args.seeds, args.programs)]
        acc.sort(key=lambda r: (total(r['cost']), len(by_id[r['id']]['edits']) + len(by_id[r['id']]['defines'])))
        table[cls] = acc
        keep = [r for r in acc if preserves_features(r, base['probe'])]
        if keep:
            chosen[cls] = keep[0]

    # ---- compose the chosen repairs and validate on held-out seeds
    comp = {'edits': [], 'defines': {}, 'ids': []}
    for cls, r in chosen.items():
        c = by_id[r['id']]
        if r['id'] in comp['ids']:
            continue
        comp['ids'].append(r['id'])
        comp['edits'] += c['edits']
        comp['defines'].update(c['defines'])
    composite, composite_cand = None, None
    if comp['ids']:
        composite_cand = {'id': 'composite', 'family': 'composite', 'desc': ' + '.join(comp['ids']),
                          'edits': comp['edits'], 'defines': comp['defines']}
        held = dict(ctx, seeds=list(range(1000, 1000 + args.heldout_seeds)))
        composite = evaluate((composite_cand, files, held))
        composite['heldout_seeds'] = held['seeds']
        # final validation on seeds the search never used, larger budget, repaired vs leaky
        vseeds = list(range(2000, 2005))
        composite['validation'] = {}
        for label, folder_files in (('repaired', apply_candidate(files, composite_cand)), ('leaky', files)):
            vtmp = tempfile.mkdtemp(prefix='rep_val_')
            try:
                write_src(folder_files, vtmp)
                vw = rp.build(src_dir=vtmp)
                try:
                    found, _ = fl.scan_leaks(vw, vseeds, args.validate_programs, n, CONTRACT)
                finally:
                    rp.cleanup(vw)
                composite['validation'][label] = found
            finally:
                shutil.rmtree(vtmp, ignore_errors=True)

    # ---- write patched RTL + diffs for accepted repairs
    rep_dir = os.path.join(args.out, 'repairs')
    shutil.rmtree(rep_dir, ignore_errors=True)
    accepted_ids = sorted({r['id'] for acc in table.values() for r in acc})
    for rid in accepted_ids + (['composite'] if composite else []):
        pc = by_id[rid] if rid != 'composite' else composite_cand
        patched = apply_candidate(files, pc)
        d = os.path.join(rep_dir, re.sub(r'[^\w.=-]+', '_', rid))
        write_src(patched, os.path.join(d, 'RTL'))
        with open(os.path.join(d, 'patch.diff'), 'w') as f:
            for fn in files:
                f.writelines(difflib.unified_diff(files[fn].splitlines(True), patched[fn].splitlines(True),
                                                  f'a/{fn}', f'b/{fn}'))
            if pc['defines']:
                f.write('// compile with ' + ' '.join(f'-D{k}={v}' for k, v in pc['defines'].items()) + '\n')

    # ---- report
    leaky = base['cost']
    lines = ['# Part D results\n',
             f'RTL: `{args.src}`; leak classes in the report: {", ".join(classes)}.  \n'
             f'Candidates: {len(cands)}; search time {time.time() - t0:.0f} s on {args.jobs} workers.  \n'
             f'Acceptance budget: {args.seeds} seeds x {args.programs} programs of {n} instructions '
             f'under `{CONTRACT}`.\n',
             '## Where candidates were rejected\n', '| last stage reached | candidates |', '|---|---|']
    for st in ('compile', 'trace-equivalence', 'regression', 'riscv-tests', 'scan', 'done'):
        label = {'compile': 'did not compile',
                 'trace-equivalence': 'changed the contract trace (pc / data addresses) of a fixed program',
                 'regression': 'failed functional regression',
                 'riscv-tests': 'failed riscv-tests', 'scan': 'crashed during leak scan',
                 'done': 'passed regression + riscv-tests (fully evaluated)'}[st]
        lines.append(f'| {label} | {stage_count.get(st, 0)} |')
    lines += ['', '## Accepted repairs per leak class (ranked by total benchmark cycles)\n',
              f'Leaky core cycles: {leaky} (total {total(leaky)}); latency probes (miss / real store / '
              f'silent store): {base["probe"]}.  \n'
              'A repair that is cheaper than the leaky core is not a free lunch: it got there by deleting a latency '
              'feature (the cache miss penalty or the store latency), not just the leak. The choice below is the '
              'cheapest repair that keeps both.\n']
    for cls in classes:
        acc = table[cls]
        lines.append(f'### class `{cls}`: {len(acc)} accepted repair(s)\n')
        if not acc:
            lines.append('No candidate in the library removes this leak without breaking the other checks.\n')
            continue
        groups = {}
        for r in acc:
            groups.setdefault(tuple(sorted(r['cost'].items())), []).append(r)
        lines.append(f'{len(groups)} behaviourally distinct (different cycle counts on the benchmarks).\n')
        lines.append('| rank | repair | total cycles | vs leaky | keeps cache + store latency | miss / real store / '
                     'silent store (extra cycles) | ' + ' | '.join(BENCHMARKS) + ' |')
        lines.append('|---|---|---|---|---|---|' + '---|' * len(BENCHMARKS))
        for k, r in enumerate(acc, 1):
            t, p = total(r['cost']), r['probe']
            lines.append(f'| {k} | `{r["id"]}` | {t} | {100 * (t - total(leaky)) / total(leaky):+.1f}% | '
                         f'{"yes" if preserves_features(r, base["probe"]) else "**no**"} | '
                         f'{p["miss"]} / {p["store_real"]} / {p["store_silent"]} | '
                         + ' | '.join(str(r['cost'][b]) for b in BENCHMARKS) + ' |')
        lines.append('')
    lines += ['## Chosen repair per leak\n']
    for cls in classes:
        if cls in chosen:
            r = chosen[cls]
            lines.append(f'- `{cls}`: `{r["id"]}` ({r["desc"]}), total {total(r["cost"])} cycles '
                         f'(leaky {total(leaky)}).')
        else:
            lines.append(f'- `{cls}`: no accepted repair found.')
    if composite:
        found = composite.get('scan', [])
        lines += ['', '## Composite patch (all chosen repairs together), held-out validation\n',
                  f'Patches: {", ".join(comp["ids"])}  ',
                  f'Stage reached: {composite["stage"]}; regression: {composite.get("regression")}; '
                  f'riscv-tests: {composite.get("riscv")}  ',
                  f'Finder on held-out seeds {composite["heldout_seeds"]} x {args.programs} programs: '
                  f'**{len(found)} hardware leaks** {sorted({c for _, _, c in found})}  ',
                  f'Fresh-seed validation (seeds 2000-2004 x {args.validate_programs} programs = '
                  f'{5 * args.validate_programs} pairs): leaky core {len(composite["validation"]["leaky"])} '
                  f'hardware leaks {sorted({c for _, _, c in composite["validation"]["leaky"]})}, '
                  f'repaired core **{len(composite["validation"]["repaired"])}** '
                  f'{sorted({c for _, _, c in composite["validation"]["repaired"]})}.  ',
                  f'Cycles: {composite.get("cost")} (total {total(composite["cost"]) if composite.get("cost") else "-"})  ',
                  f'Patched RTL: `results/repairs/composite/RTL`.\n']

    # ---- weak-check analysis
    lines += ['## Weak leak checks\n',
              'Every candidate that passed regression + riscv-tests carries the full list of leaks the finder '
              'saw, so a smaller budget is evaluated on the same data: it accepts a candidate when none of '
              'its first S seeds x P programs shows a leak of the targeted class. "Wrong" = accepted by the '
              'weak check but rejected by the full check (replay and full budget).\n',
              '| budget (seeds x programs) | class | weak accepts | wrongly accepted | of which no-change control |',
              '|---|---|---|---|---|']
    weak_rows = []
    for s_, p_ in [(1, 5), (1, 10), (1, 20), (2, 20), (5, 20)]:
        if s_ > args.seeds or p_ > min(args.programs, WEAK_SCAN):
            continue
        for cls in classes:
            wa = [r for r in survivors if weak_accepts(r, cls, s_, p_)]
            wrong = [r for r in wa if not verdict(r, cls, base_classes, args.seeds, args.programs)]
            ctrl = sum(r['id'] == 'none' for r in wrong)
            weak_rows.append((s_, p_, cls, len(wa), len(wrong), ctrl))
            lines.append(f'| {s_} x {p_} | {cls} | {len(wa)} | {len(wrong)} | {ctrl} |')
    lines.append('')
    errs = [r for r in results if 'error' in r]
    if errs:
        lines.append(f'{len(errs)} candidate(s) crashed the harness and were counted as rejected '
                     f'(first: {errs[0]["id"]}: {errs[0]["error"]}).\n')
    os.makedirs(args.out, exist_ok=True)
    open(os.path.join(args.out, 'part_d_results.md'), 'w').write('\n'.join(lines) + '\n')
    json.dump({'classes': classes, 'chosen': {c: r['id'] for c, r in chosen.items()},
               'accepted': {c: [r['id'] for r in a] for c, a in table.items()},
               'results': [{k: v for k, v in r.items() if k != 'scan'} for r in results]},
              open(os.path.join(args.out, 'repair_summary.json'), 'w'), indent=1)
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
