#!/usr/bin/env python3
"""
Part C, step 1 -- trace parsing and contracts.

Parses the fixed retirement-trace format from tb_trace.sv:
    RET <cycle> <pc> <addr|-> <opA> <opB>
(every line has exactly 6 whitespace-separated tokens; a non-memory
instruction prints '-' in the addr field, so parsing is uniform)

and defines the "contract" as a function: trace -> a hashable projection.
Two runs are "same contract trace" iff their projections compare equal.

Three contracts are provided (the first two are the ones the task asks for):
  - constant_time:     may reveal instruction addresses (pc) and data
                       addresses (addr), nothing else.
  - reveal_operands:   constant_time, PLUS the two operands of every
                       variable-latency instruction (here: every load/store,
                       identified by addr != '-' in the trace -- this core
                       has no other variable-latency instruction class).

Both contracts are plain functions of the same parsed trace, so adding a
third contract later is just adding another function to CONTRACTS.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)


def parse_trace(text):
    """Turn tb_trace.sv's stdout into a list of dicts, one per retired
    instruction, in program order. Ignores any non-RET lines (register
    dump, simulator banners, etc.) mixed into the same stdout."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith('RET '):
            continue
        toks = line.split()
        if len(toks) != 6:
            continue  # defensive: a malformed/truncated line, skip it
        _, cyc, pc, addr, opA, opB = toks
        out.append({
            'cycle': int(cyc),
            'pc': pc,
            'addr': None if addr == '-' else addr,
            'opA': opA,
            'opB': opB,
        })
    return out


def trim_halt_loop(trace):
    """The program's halt loop (jal x0, halt) retires forever once reached,
    since the testbench just runs for a fixed number of cycles. Keep only
    up through the FIRST time the final instruction's PC is reached, so
    comparisons and cycle counts reflect the real program, not however many
    extra times the halt loop happened to spin before the simulation ended."""
    if not trace:
        return trace
    halt_pc = trace[-1]['pc']
    for i, e in enumerate(trace):
        if e['pc'] == halt_pc:
            return trace[:i + 1]
    return trace  # unreachable in practice, but don't crash if it is


def total_cycles(trace):
    """Cycles elapsed across the (already-trimmed) trace. None if too
    short to measure (needs at least 2 retirements)."""
    if len(trace) < 2:
        return None
    return trace[-1]['cycle'] - trace[0]['cycle']


def contract_constant_time(trace):
    """May reveal: instruction addresses, data addresses. Nothing else."""
    return tuple((e['pc'], e['addr']) for e in trace)


def contract_reveal_operands(trace):
    """constant_time, plus both operands of every memory instruction
    (addr is not None marks a load or store -- the only variable-latency
    instructions this core has). Non-memory instructions are unaffected,
    since their timing never depends on a value."""
    out = []
    for e in trace:
        if e['addr'] is not None:
            out.append((e['pc'], e['addr'], e['opA'], e['opB']))
        else:
            out.append((e['pc'], e['addr']))
    return tuple(out)


def contract_reveal_all_operands(trace):
    """Most permissive: every instruction's operands are public as well. Only a
    difference in how long the SAME values take can still be a hardware leak."""
    return tuple((e['pc'], e['addr'], e['opA'], e['opB']) for e in trace)


CONTRACTS = {
    'constant_time': contract_constant_time,
    'reveal_operands': contract_reveal_operands,
    'reveal_all_operands': contract_reveal_all_operands,
}


def timing(trace):
    """Retirement cycle of every instruction, relative to the first one. Comparing
    the whole sequence (not only the total) also catches differences that cancel."""
    return tuple(e['cycle'] - trace[0]['cycle'] for e in trace)


def first_divergence(trace_a, trace_b):
    """(pc, previous pc, did the previous instruction see different operands in the
    two runs) for the first instruction whose retirement time differs."""
    ta, tb = trim_halt_loop(trace_a), trim_halt_loop(trace_b)
    for i, (x, y) in enumerate(zip(timing(ta), timing(tb))):
        if x != y:
            prev = int(ta[i - 1]['pc'], 16) if i else None
            prev_differs = bool(i) and (ta[i - 1]['opA'], ta[i - 1]['opB']) != (tb[i - 1]['opA'], tb[i - 1]['opB'])
            return int(ta[i]['pc'], 16), prev, prev_differs
    return None


def classify(trace_a, trace_b, contract_name):
    """The core two-run test. Returns one of:
        'hardware_leak'  -- same contract trace, different timing
        'program_leak'   -- different contract trace (not reported as a
                            hardware leak; the program itself branched or
                            addressed on the secret)
        'clean'          -- same contract trace, same timing
    Both traces are trimmed of their trailing halt loop first.
    """
    ta = trim_halt_loop(trace_a)
    tb = trim_halt_loop(trace_b)
    proj = CONTRACTS[contract_name]
    pa, pb = proj(ta), proj(tb)
    if pa != pb:
        return 'program_leak'
    if timing(ta) != timing(tb):
        return 'hardware_leak'
    return 'clean'


if __name__ == '__main__':
    # Self-test against the trace saved during Part A, step 1 -- no
    # simulator needed. Run: python3 tools/contracts.py
    example = os.path.join(REPO, 'tests', 'trace_example.txt')
    if not os.path.exists(example):
        print(f'(no {example} found -- nothing to self-test against, '
             'but the module imports cleanly)')
    else:
        text = open(example).read()
        trace = parse_trace(text)
        print(f'parsed {len(trace)} retired instructions from {example}')
        for e in trace[:4]:
            print(' ', e)
        print('...')
        trimmed = trim_halt_loop(trace)
        print(f'after trim_halt_loop: {len(trimmed)} entries '
             f'(was {len(trace)})')
        print(f'total_cycles(trimmed) = {total_cycles(trimmed)}')
        ct = contract_constant_time(trimmed)
        ro = contract_reveal_operands(trimmed)
        print(f'constant_time projection has {len(ct)} entries, '
             f'first 3: {ct[:3]}')
        print(f'reveal_operands projection has {len(ro)} entries, '
             f'first 3: {ro[:3]}')
        # sanity: classify a trace against itself -> must be 'clean'
        result = classify(trace, trace, 'constant_time')
        print(f'classify(trace, trace, "constant_time") = {result} '
             f'(must be "clean")')
        assert result == 'clean', 'a trace must always classify as clean against itself'
        print('self-test OK')
