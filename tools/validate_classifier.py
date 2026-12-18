#!/usr/bin/env python3
"""
Part C, step 4 -- validate the classifier against known-outcome pairs.

Before trusting the classifier on random generated programs, check it
gets three ground-truth cases right:

  1. identical program, different secret never used anywhere   -> clean
  2. a deliberately planted silent-store leak (same pc/addr    -> hardware_leak
     sequence, only the stored VALUE differs)                     under constant_time
                                                                 -> program_leak
                                                                    under reveal_operands
                                                                    (the leak "disappears"
                                                                    because that contract
                                                                    now legitimately reveals
                                                                    the operand that explains
                                                                    the timing difference)
  3. a secret-dependent branch (program breaks the rules, not   -> program_leak under
     the hardware)                                                 BOTH contracts

Usage:
    python3 tools/validate_classifier.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_pair as rp   # noqa: E402
import contracts as ct  # noqa: E402

HALT = '\nhalt: jal x0, halt\n'


def check(name, asm_a, asm_b, work, expected):
    """expected: dict contract_name -> expected classification"""
    ta, tb, truncated = rp.run_two(work, asm_a, asm_b)
    assert not truncated, f'{name}: a run looked truncated -- raise the cycle budget'
    ok = True
    for contract_name, exp in expected.items():
        got = ct.classify(ta, tb, contract_name)
        mark = 'OK' if got == exp else 'MISMATCH'
        if got != exp:
            ok = False
        print(f'  [{mark}] {name} under {contract_name}: expected {exp}, got {got}')
    return ok


def main():
    work = rp.build()
    try:
        all_ok = True

        # ---- 1. identical program, secret set but never used ----
        print('1. identical program (secret set, never read)')
        asm_a = 'addi x20, x0, 4\naddi x5, x0, 1\n' + HALT
        asm_b = 'addi x20, x0, 9\naddi x5, x0, 1\n' + HALT
        all_ok &= check('identical', asm_a, asm_b, work,
                        {'constant_time': 'clean'})
        # NOTE: under reveal_operands this MAY show as program_leak even
        # though nothing architecturally observable differs -- the
        # immediate's low bits are reused as the (unused) rs2 field, so a
        # different immediate can read a different (irrelevant) register
        # as opB. This is the same "unused operand" quirk documented in
        # the Part A design note. It is a known, benign imprecision of the
        # reveal_operands contract: it never hides a real leak, it can
        # only over-report a clean pair as program_leak (never falsely
        # report a hardware_leak). Printed for visibility, not asserted.
        ta, tb, _ = rp.run_two(work, asm_a, asm_b)
        extra = ct.classify(ta, tb, 'reveal_operands')
        print(f'  [info] identical under reveal_operands: {extra} '
             '(clean or program_leak both acceptable -- see comment)')

        # ---- 2. planted silent-store leak ----
        print('\n2. planted silent-store leak (mem[64] starts at 4)')
        asm_a = 'addi x20, x0, 4\nsw x20, 64(x0)\n' + HALT   # silent: 4 == existing value
        asm_b = 'addi x20, x0, 5\nsw x20, 64(x0)\n' + HALT   # real write: 5 != 4
        all_ok &= check('silent_store', asm_a, asm_b, work, {
            'constant_time': 'hardware_leak',
            'reveal_operands': 'program_leak',
        })

        # ---- 3. secret-dependent branch ----
        print('\n3. secret-dependent branch (program leak, not hardware)')
        asm_a = ('addi x20, x0, 0\n'
                'beq x20, x0, taken\n'
                'addi x5, x0, 111\n'
                'taken: addi x6, x0, 222\n') + HALT
        asm_b = ('addi x20, x0, 1\n'
                'beq x20, x0, taken\n'
                'addi x5, x0, 111\n'
                'taken: addi x6, x0, 222\n') + HALT
        all_ok &= check('secret_branch', asm_a, asm_b, work, {
            'constant_time': 'program_leak',
            'reveal_operands': 'program_leak',
        })

        print()
        if all_ok:
            print('ALL REQUIRED CHECKS PASSED')
        else:
            print('SOME CHECKS FAILED -- see MISMATCH lines above')
        return 0 if all_ok else 1
    finally:
        rp.cleanup(work)


if __name__ == '__main__':
    sys.exit(main())#!/usr/bin/env python3
"""
Part C, step 4 -- validate the classifier against known-outcome pairs.

Before trusting the classifier on random generated programs, check it
gets three ground-truth cases right:

  1. identical program, different secret never used anywhere   -> clean
  2. a deliberately planted silent-store leak (same pc/addr    -> hardware_leak
     sequence, only the stored VALUE differs)                     under constant_time
                                                                 -> program_leak
                                                                    under reveal_operands
                                                                    (the leak "disappears"
                                                                    because that contract
                                                                    now legitimately reveals
                                                                    the operand that explains
                                                                    the timing difference)
  3. a secret-dependent branch (program breaks the rules, not   -> program_leak under
     the hardware)                                                 BOTH contracts

Usage:
    python3 tools/validate_classifier.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_pair as rp   # noqa: E402
import contracts as ct  # noqa: E402

HALT = '\nhalt: jal x0, halt\n'


def check(name, asm_a, asm_b, work, expected):
    """expected: dict contract_name -> expected classification"""
    ta, tb, truncated = rp.run_two(work, asm_a, asm_b)
    assert not truncated, f'{name}: a run looked truncated -- raise the cycle budget'
    ok = True
    for contract_name, exp in expected.items():
        got = ct.classify(ta, tb, contract_name)
        mark = 'OK' if got == exp else 'MISMATCH'
        if got != exp:
            ok = False
        print(f'  [{mark}] {name} under {contract_name}: expected {exp}, got {got}')
    return ok


def main():
    work = rp.build()
    try:
        all_ok = True

        # ---- 1. identical program, secret set but never used ----
        print('1. identical program (secret set, never read)')
        asm_a = 'addi x20, x0, 4\naddi x5, x0, 1\n' + HALT
        asm_b = 'addi x20, x0, 9\naddi x5, x0, 1\n' + HALT
        all_ok &= check('identical', asm_a, asm_b, work,
                        {'constant_time': 'clean'})
        # NOTE: under reveal_operands this MAY show as program_leak even
        # though nothing architecturally observable differs -- the
        # immediate's low bits are reused as the (unused) rs2 field, so a
        # different immediate can read a different (irrelevant) register
        # as opB. This is the same "unused operand" quirk documented in
        # the Part A design note. It is a known, benign imprecision of the
        # reveal_operands contract: it never hides a real leak, it can
        # only over-report a clean pair as program_leak (never falsely
        # report a hardware_leak). Printed for visibility, not asserted.
        ta, tb, _ = rp.run_two(work, asm_a, asm_b)
        extra = ct.classify(ta, tb, 'reveal_operands')
        print(f'  [info] identical under reveal_operands: {extra} '
             '(clean or program_leak both acceptable -- see comment)')

        # ---- 2. planted silent-store leak ----
        print('\n2. planted silent-store leak (mem[64] starts at 4)')
        asm_a = 'addi x20, x0, 4\nsw x20, 64(x0)\n' + HALT   # silent: 4 == existing value
        asm_b = 'addi x20, x0, 5\nsw x20, 64(x0)\n' + HALT   # real write: 5 != 4
        all_ok &= check('silent_store', asm_a, asm_b, work, {
            'constant_time': 'hardware_leak',
            'reveal_operands': 'program_leak',
        })

        # ---- 3. secret-dependent branch ----
        print('\n3. secret-dependent branch (program leak, not hardware)')
        asm_a = ('addi x20, x0, 0\n'
                'beq x20, x0, taken\n'
                'addi x5, x0, 111\n'
                'taken: addi x6, x0, 222\n') + HALT
        asm_b = ('addi x20, x0, 1\n'
                'beq x20, x0, taken\n'
                'addi x5, x0, 111\n'
                'taken: addi x6, x0, 222\n') + HALT
        all_ok &= check('secret_branch', asm_a, asm_b, work, {
            'constant_time': 'program_leak',
            'reveal_operands': 'program_leak',
        })

        print()
        if all_ok:
            print('ALL REQUIRED CHECKS PASSED')
        else:
            print('SOME CHECKS FAILED -- see MISMATCH lines above')
        return 0 if all_ok else 1
    finally:
        rp.cleanup(work)


if __name__ == '__main__':
    sys.exit(main())
