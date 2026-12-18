# Leak, Find, Fix -- one command per result.
# Override any variable on the command line, e.g.:
#   make campaign SEEDS=10 MAX_PROGRAMS=200
#   make campaign SEED_LIST=7,99,1234          # someone else's seeds
#   make campaign SRC=/path/to/modified/RTL    # an unseen version of the core
#   make repair RISCV_TESTS=/path/to/riscv-tests SRC=/path/to/modified/RTL

RISCV_TESTS   ?= $(HOME)/riscv-tests
SRC           ?= RTL
SEEDS         ?= 5
SEED_BASE     ?= 0
SEED_LIST     ?=
MAX_PROGRAMS  ?= 100
BODY_N        ?= 40
JOBS          ?= $(shell nproc)

SEED_ARGS = $(if $(SEED_LIST),--seed-list $(SEED_LIST),--seeds $(SEEDS) --seed-base $(SEED_BASE))

.PHONY: all selftest regress riscv-tests attack-cache attack-silentstore attacks \
        campaign repair clean-results

all: selftest regress riscv-tests attacks campaign repair

## sanity checks of every tool module (no result files are produced)
selftest:
	python3 tools/gen_secret_program.py
	python3 tools/contracts.py
	python3 tools/run_pair.py
	python3 tools/shrink.py
	python3 tools/validate_classifier.py

## Part A -- correctness gate
regress:
	python3 tests/test_pipeline.py --src $(SRC) --timeout 5

riscv-tests:
	mkdir -p results
	python3 tests/run_riscv_tests.py --tests $(RISCV_TESTS) --src $(SRC) | tee results/riscv_tests.txt

## Part B -- attacks (each writes results/*.csv and results/*.png)
attack-cache:
	python3 tools/attack_cache.py

attack-silentstore:
	python3 tools/attack_silentstore.py

attacks: attack-cache attack-silentstore

## Part C -- the campaign: writes results/part_c_campaign.md and results/leak_report.json
campaign:
	python3 tools/find_leaks.py --src $(SRC) $(SEED_ARGS) --max-programs $(MAX_PROGRAMS) --n $(BODY_N)

## Part D -- reads results/leak_report.json (run `make campaign` first), writes
## results/part_d_results.md and patched RTL under results/repairs/
repair:
	python3 tools/repair.py --src $(SRC) --tests $(RISCV_TESTS) --seeds $(SEEDS) \
	    --programs $(MAX_PROGRAMS) --jobs $(JOBS)

clean-results:
	rm -rf results/*.png results/*.csv results/*.md results/*.txt results/*.json results/repairs
