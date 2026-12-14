# Part D results

Total run time: 107s

Leaky core under weak budget (seeds=1, programs=5): looks clean = True

| candidate | accepted | reason/cost | weak-check agrees |
|---|---|---|---|
| repair1_disable_skip | yes | {'store_heavy': 26, 'mem_copy': 36, 'table_lookup': 13, 'mixed': 25} | True |
| repair3_disable_cache | no | still leaks: [(0, 11)] | - |
| repair4_zero_all_penalties | no | regression: fwd_x0: x6: expected 0x00000009, got 0x00000048 | - |
