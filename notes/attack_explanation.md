# Part B: attack explanation

## Attack 1 — cache prime+probe
The victim indexes a 16-entry table by its 4-bit secret (table_base + secret*16),
so the address it touches depends on the secret. The attacker primes all 16
cache lines of an aliasing buffer (same cache index, different tag), calls the
victim, then probes (reloads) all 16 of its own lines, timing each with
rdcycle. The victim's single access evicted exactly the attacker line that
aliases its index, so that one probe measures a cache miss (+8 cycles) while
the other 15 are hits. Recovered 16/16 secrets. See results/attack_cache.png:
every secret shows the expected ~10-cycle bracket for the leaking line against
a flat ~2-cycle baseline for the rest, with no exceptions.

## Attack 2 — silent-store contract violation (the important one)
The victim is constant-time: it always stores to the same fixed address, and
no branch or address depends on the secret — only the stored *value* does.
The attacker never reads the secret. Instead, for each of the 16 possible
values it first writes that guess into the target address itself, then calls
the victim (which overwrites it with the real secret) and times that single
store with rdcycle. When the guess equals the secret, the store is silent
(write-skip fires, ~2 cycles); otherwise the store performs a real write
(~5 cycles). Scanning all 16 guesses and taking the fastest recovers the
secret with no knowledge of its value beforehand. Recovered 16/16 secrets.
See results/attack_silentstore.png: the correct guess measures ~8 cycles
(silent) against a ~11-cycle baseline (real write) for the other 15, a clean
3-cycle gap matching the write penalty from Part A's latency table.

Attack 2 is the one that matters: Attack 1 only shows a program that broke
the rules (secret-dependent addressing) gets caught by a known side channel.
Attack 2 shows code written *correctly*, in constant-time style with no
secret-dependent control flow or addressing, is still broken by this
hardware's value-dependent store timing — exactly the contract violation
identified and predicted in the Part A design note.

## What would make this harder on real hardware
This simulation is bit-exact and noise-free, so a 3-cycle (or 8-cycle)
difference is trivial to measure in a single trial. On a real FPGA or a
bigger, more realistic core, several things would raise the bar:
- **Measurement noise**: interrupts, DRAM refresh, other bus traffic, and
  clock jitter all add variance to rdcycle readings, so an attacker would
  need many repeated trials and statistics (e.g. taking a minimum or a mode
  over hundreds of runs) rather than a single measurement per guess.
- **Deeper, more associative caches** make prime+probe harder: a set-
  associative (rather than direct-mapped) cache needs eviction sets instead
  of single aliasing addresses, and replacement policies (LRU, random) add
  noise to which line actually gets evicted.
- **Out-of-order execution and deeper pipelines** blur the correspondence
  between a single rdcycle bracket and a single instruction's latency,
  since surrounding instructions can overlap with the timed one.
- **Smaller or disabled timing differences**: if the write-penalty gap were
  1 cycle instead of 3 (or masked by larger baseline jitter), far more
  trials would be needed to separate signal from noise.
