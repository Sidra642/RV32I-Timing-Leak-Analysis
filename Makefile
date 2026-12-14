# Leak, Find, Fix -- one command per result.
# Override any variable on the command line, e.g.:
#   make campaign SEEDS=10 MAX_PROGRAMS=200
#   make repair RISCV_TESTS=/path/to/riscv-tests

RISCV_TESTS   ?= $(HOME)/riscv-tests
SEEDS         ?= 5
MAX_PROGRAMS  ?= 100
BODY_N        ?= 40
WEAK_SEEDS    ?= 1
WEAK_PROGRAMS ?= 5

.PHONY: all regress riscv-tests attack-cache attack-silentstore attacks \
        campaign repair clean-results

all: regress riscv-tests attacks campaign repair

## Part A -- correctness gate
regress:
	python3 tests/test_pipeline.py --src RTL --timeout 5

riscv-tests:
	python3 tests/run_riscv_tests.py --tests $(RISCV_TESTS) --src RTL | tee results/riscv_tests.txt

## Part B -- attacks (each writes its own results/*.csv and results/*.png)
attack-cache:
	python3 tools/attack_cache.py

attack-silentstore:
	python3 tools/attack_silentstore.py

attacks: attack-cache attack-silentstore

## Part C -- the campaign (writes results/part_c_campaign.md)
campaign:
	python3 tools/find_leaks.py --seeds $(SEEDS) --max-programs $(MAX_PROGRAMS) --n $(BODY_N)

## Part D -- the repair search (writes results/part_d_results.md)
repair:
	python3 tools/repair.py --tests $(RISCV_TESTS) \
	    --weak-seeds $(WEAK_SEEDS) --weak-programs $(WEAK_PROGRAMS)

## housekeeping
clean-results:
	rm -f results/*.png results/*.csv results/*.md results/*.txt
