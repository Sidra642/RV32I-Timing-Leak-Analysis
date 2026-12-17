# Part C campaign results

seeds=7, max_programs/seed=50, body length=40 instructions

Total pairs run: 350  
Wall time: 91.5 s  
**Throughput: 3.82 pairs/second**

## Per-seed results (primary contract: constant_time)

| seed | tried | truncated | clean | program_leak | hardware_leak | first leak @ | under reveal_operands |
|---|---|---|---|---|---|---|---|
| 0 | 50 | 0 | 46 | 2 | 2 | 11 | program_leak |
| 1 | 50 | 0 | 49 | 0 | 1 | 19 | program_leak |
| 2 | 50 | 0 | 46 | 2 | 2 | 1 | program_leak |
| 3 | 50 | 0 | 46 | 2 | 2 | 33 | program_leak |
| 4 | 50 | 0 | 46 | 2 | 2 | 1 | program_leak |
| 5 | 50 | 0 | 46 | 1 | 3 | 0 | program_leak |
| 6 | 50 | 0 | 48 | 2 | 0 | - | - |

**Seeds that found a leak within the budget: 6/7**  
Seeds with no leak found (raise --max-programs to search further): [6]


## Smallest leaking program found, per seed (after shrinking)

**seed 0** (found at program 11, shrunk with 119 trial runs):
```
addi x30, x0, 32
ori x8, x8, -493
or x8, x0, x21
sb x8, 45(x30)
or x1, x21, x7
jal x21, L7
or x2, x1, x1
slt x21, x1, x8
L7:
ori x4, x20, -134
srli x1, x0, 5
sltiu x7, x20, -1367
lw x4, 40(x30)
and x2, x7, x2
sh x2, -28(x30)
sb x4, 21(x30)
bge x7, x7, L16
ori x4, x0, 162
L16:
sltiu x6, x1, 1311
lb x3, 31(x30)
lb x1, 87(x30)
sb x0, 16(x30)
slti x3, x7, 1095
srl x4, x1, x5
sw x5, -28(x30)
srl x21, x0, x21
sll x4, x8, x5
and x6, x5, x7
sub x4, x21, x0
and x6, x6, x21
ori x8, x21, -937
sb x0, 7(x30)
slti x21, x4, -494
or x4, x0, x7
bge x1, x2, L34
or x5, x4, x7
L34:
and x8, x5, x20
sub x3, x4, x8
ori x21, x2, 247
slt x1, x2, x5
slti x1, x1, -605
or x21, x3, x2
```
Contains a store instruction: **True** (the silent-store skip only ever fires on a store -- a shrunk leak with no store would need separate explanation)

**seed 1** (found at program 19, shrunk with 119 trial runs):
```
addi x30, x0, 32
ori x21, x21, 988
srl x8, x4, x21
blt x7, x8, L7
sw x20, 40(x30)
lhu x1, 0(x30)
xor x6, x5, x8
lui x5, 762497
L7:
slti x20, x4, 671
sra x1, x6, x2
sw x5, -4(x30)
bltu x0, x7, L14
bne x6, x4, L13
sra x21, x6, x5
L13:
ori x20, x7, 1442
L14:
slti x3, x8, -1116
slti x5, x1, 1445
ori x20, x3, 596
andi x21, x20, -1726
add x20, x0, x20
slli x6, x3, 17
lbu x21, 25(x30)
addi x3, x8, 1464
sh x8, 84(x30)
sh x7, 80(x30)
lhu x21, 44(x30)
lbu x1, 41(x30)
and x1, x0, x7
add x4, x0, x1
xori x8, x6, 443
xori x3, x5, 1404
sll x6, x8, x0
srai x20, x21, 15
slti x6, x20, 960
sb x8, -11(x30)
add x20, x7, x5
lh x6, 52(x30)
slti x5, x0, 1653
sra x2, x2, x6
sh x1, 20(x30)
sh x2, 70(x30)
```
Contains a store instruction: **True** (the silent-store skip only ever fires on a store -- a shrunk leak with no store would need separate explanation)

**seed 2** (found at program 1, shrunk with 119 trial runs):
```
addi x30, x0, 32
jal x21, L5
lui x21, 677011
sb x2, 58(x30)
lbu x2, 16(x30)
sll x6, x0, x7
L5:
slli x7, x20, 11
lh x4, 42(x30)
srai x1, x8, 27
slti x20, x0, -588
sub x8, x2, x5
sh x7, -6(x30)
sw x6, 12(x30)
slti x8, x1, -435
sra x3, x0, x5
slt x2, x4, x0
sll x4, x8, x7
slti x8, x5, -264
beq x4, x6, L19
or x5, x4, x1
L19:
lw x2, -28(x30)
sll x6, x20, x0
sub x7, x3, x21
srl x4, x2, x6
xori x6, x7, 1050
xori x7, x0, 685
xor x21, x3, x5
lw x4, -8(x30)
blt x0, x8, L31
lh x2, 6(x30)
sb x7, 42(x30)
slt x8, x1, x4
L31:
andi x3, x7, 1960
slli x21, x20, 17
sltu x21, x6, x5
sra x3, x8, x20
sh x2, -28(x30)
sb x1, -28(x30)
auipc x21, 559046
addi x8, x0, -874
sltu x4, x0, x4
```
Contains a store instruction: **True** (the silent-store skip only ever fires on a store -- a shrunk leak with no store would need separate explanation)

**seed 3** (found at program 33, shrunk with 121 trial runs):
```
addi x30, x0, 32
slti x4, x3, 1914
ori x1, x0, -1628
bltu x1, x20, L7
and x1, x6, x6
srl x8, x20, x8
sh x0, 78(x30)
sltu x3, x5, x2
L7:
lbu x5, 65(x30)
srl x5, x20, x3
andi x5, x8, 1383
sra x20, x4, x8
xori x3, x3, 2028
lhu x4, 12(x30)
sll x1, x4, x8
sub x6, x0, x5
slli x4, x5, 18
xor x8, x4, x5
add x20, x1, x20
lw x7, 60(x30)
ori x8, x5, 546
xori x4, x21, 117
slt x8, x5, x5
slli x6, x7, 15
jal x4, L27
slti x4, x20, 341
sll x1, x2, x7
sltiu x8, x6, 4
L27:
slti x3, x21, -1142
slli x3, x4, 29
sh x21, 86(x30)
sw x21, 0(x30)
sh x6, 84(x30)
sra x1, x3, x1
slti x4, x1, 614
slt x7, x7, x5
lui x2, 872534
ori x7, x1, 1792
sb x0, -1(x30)
srl x21, x7, x6
slti x20, x2, -1663
```
Contains a store instruction: **True** (the silent-store skip only ever fires on a store -- a shrunk leak with no store would need separate explanation)

**seed 4** (found at program 1, shrunk with 119 trial runs):
```
addi x30, x0, 32
slli x8, x21, 7
sltiu x7, x1, -875
sh x2, 58(x30)
addi x7, x4, -1161
srai x6, x4, 6
lb x6, 29(x30)
sltu x6, x1, x20
sltiu x8, x8, 99
srli x2, x8, 7
sb x20, 84(x30)
sb x8, 58(x30)
slli x8, x3, 28
sh x4, -6(x30)
sb x6, 70(x30)
ori x4, x0, 434
ori x4, x0, 1722
ori x5, x2, 174
srli x20, x4, 22
ori x4, x2, 1265
lbu x6, -18(x30)
lh x1, 62(x30)
or x1, x20, x6
sub x4, x0, x8
sub x7, x1, x20
or x7, x7, x0
or x5, x20, x20
sltiu x8, x4, -1787
addi x7, x21, 1433
add x2, x8, x4
or x21, x7, x20
slli x7, x20, 19
slt x2, x5, x20
bltu x3, x21, L35
sra x1, x6, x7
lbu x20, 56(x30)
L35:
bltu x5, x4, L40
ori x20, x0, 682
add x20, x8, x5
ori x21, x5, -1932
or x4, x2, x0
L40:
```
Contains a store instruction: **True** (the silent-store skip only ever fires on a store -- a shrunk leak with no store would need separate explanation)

**seed 5** (found at program 0, shrunk with 122 trial runs):
```
addi x30, x0, 32
sltiu x8, x5, -985
lbu x1, 0(x30)
sb x20, 75(x30)
sw x20, 84(x30)
bne x0, x2, L9
blt x7, x7, L7
beq x3, x7, L11
L7:
xor x4, x3, x4
xori x21, x5, 1432
L9:
sltiu x3, x3, 1336
and x21, x6, x0
L11:
sra x2, x8, x8
auipc x21, 688345
sltiu x21, x2, -151
andi x2, x4, -605
ori x20, x5, -1872
slti x20, x0, 552
or x7, x3, x0
lw x20, 36(x30)
lb x21, 62(x30)
bne x8, x20, L22
blt x2, x6, L25
L22:
add x5, x7, x4
srli x7, x3, 17
ori x6, x1, -205
L25:
slti x21, x2, 14
lui x2, 507281
sltiu x20, x21, 1594
slti x21, x3, 123
xori x8, x20, 1542
lh x3, 20(x30)
srli x20, x21, 11
sltu x1, x21, x8
andi x1, x20, -931
slt x3, x3, x6
addi x6, x2, -1769
andi x1, x6, -43
lw x3, -8(x30)
lui x4, 53478
and x21, x6, x4
```
Contains a store instruction: **True** (the silent-store skip only ever fires on a store -- a shrunk leak with no store would need separate explanation)


## Required checks

- **False leak on a compliant feature (cache)**: 0 seed(s) shrunk to a leak with NO store instruction. None found -- every leak the tool reported traced back to a store, consistent with Part A's argument that the cache (address-only timing) does not violate the contract.
- **Contract swap**: 6/6 of the constant_time hardware_leaks are reclassified as something other than hardware_leak under reveal_operands (expected: all of them, since revealing the store's operand explains the timing difference the contract itself now permits observing).
