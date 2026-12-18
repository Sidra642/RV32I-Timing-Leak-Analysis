# Part C campaign results

seeds=[0, 1, 2, 3, 4], programs/seed=100, body=40, primary contract=constant_time

Pairs: 500, search time 67.5 s, **7.4 pairs/s** (shrinking not included)

## Verdicts under `constant_time`

| seed | tried | truncated | clean | program_leak | hardware_leak |
|---|---|---|---|---|---|
| 0 | 100 | 0 | 74 | 12 | 14 |
| 1 | 100 | 0 | 73 | 12 | 15 |
| 2 | 100 | 0 | 81 | 7 | 12 |
| 3 | 100 | 0 | 75 | 10 | 15 |
| 4 | 100 | 0 | 71 | 12 | 17 |

## Verdicts under `reveal_operands`

| seed | tried | truncated | clean | program_leak | hardware_leak |
|---|---|---|---|---|---|
| 0 | 100 | 0 | 55 | 39 | 6 |
| 1 | 100 | 0 | 54 | 38 | 8 |
| 2 | 100 | 0 | 58 | 36 | 6 |
| 3 | 100 | 0 | 49 | 45 | 6 |
| 4 | 100 | 0 | 47 | 44 | 9 |

## Programs needed before the first leak of each kind

"Kind" = class of the instruction that caused the first timing difference (store / load / branch / ...), derived from the trace and the program text only.

| seed | branch | store |
|---|---|---|
| 0 | not found | 9 |
| 1 | not found | 2 |
| 2 | not found | 1 |
| 3 | not found | 18 |
| 4 | 92 | 6 |

## The same first leaks under each contract

| seed | kind | constant_time | reveal_operands |
|---|---|---|---|
| 0 | store | hardware_leak | hardware_leak |
| 1 | store | hardware_leak | program_leak |
| 2 | store | hardware_leak | hardware_leak |
| 3 | store | hardware_leak | hardware_leak |
| 4 | store | hardware_leak | hardware_leak |
| 4 | branch | hardware_leak | hardware_leak |

## Smallest leaking program per kind (after shrinking)

**branch** (seed 4, 44 lines -> 4); timing first differs at `jal x0, halt`

```
addi x30, x0, 32
lh x6, 86(x30)
bltu x21, x6, L40
L40:
```
secret x20,x21: run A (0, 0), run B (0, 0)  
secret words at 96..127: run A ['0x0', '0x0', '0x0', '0x0', '0x0', '0x0', '0x0', '0x0'], run B ['0x0', '0x0', '0x0', '0x0', '0x0', '0xffffffff', '0x0', '0x0']

**store** (seed 0, 42 lines -> 2); timing first differs at `sh x0, 68(x30)`

```
addi x30, x0, 32
sh x0, 68(x30)
```
secret x20,x21: run A (0, 0), run B (0, 0)  
secret words at 96..127: run A ['0x0', '0x0', '0x0', '0x0', '0x0', '0x0', '0x0', '0x0'], run B ['0x0', '0x1', '0x0', '0x0', '0x0', '0x0', '0x0', '0x0']

