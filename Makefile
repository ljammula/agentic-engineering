# python3.12 when installed (system python3 may be 3.9), else python3.
ifeq ($(origin PYTHON),undefined)
PYTHON := $(shell command -v python3.12 >/dev/null 2>&1 && echo python3.12 || echo python3)
endif
AAG ?= ../agent-approval-gate
CONFIGS ?= ../agent-configs
STARTER ?= ../agentic-engineering-starter
JOBS ?= 4
REPEATS ?= 3
CASES ?= 0
VIDEO ?= $(AAG)-notes/release/aag-v2.mp4
DENY ?= $(HOME)/.config/agentic-engineering/leak-words.txt
export DENY

.PHONY: verify build sync sync-track2 new live trace compare promptfoo phone-check rank evidence

verify:
	$(PYTHON) build.py --check && $(PYTHON) verify.py && $(PYTHON) published_evidence.py --check && $(PYTHON) -m unittest discover -s tests && $(PYTHON) -m unittest discover -s patterns -t . && node --test src/*.test.js

build:
	$(PYTHON) build.py

sync:
	make -C $(AAG) learn-export OUT=$(CURDIR)/data/aag VIDEO=$(VIDEO)
	mkdir -p $(CURDIR)/data/configs
	$(PYTHON) $(CONFIGS)/learn/export.py --out $(CURDIR)/data/configs --deny $(DENY) --commit $$(git -C $(CONFIGS) rev-parse HEAD)
	$(PYTHON) build.py

# Measured track-2 practices from the starter repo's results/ (only practices with both arms that are hub concepts).
sync-track2:
	$(PYTHON) $(STARTER)/scripts/export_hub.py --out $(CURDIR)/data/track2 \
	  --concepts $$($(PYTHON) -c 'import json; print(",".join(c["id"] for c in json.load(open("data/configs/bundle.json"))["concepts"]))')
	$(PYTHON) build.py

new:
	$(PYTHON) new_pattern.py $(P)

# Published evidence per pattern and practice: EVIDENCE.md from data/published/evidence.json.
evidence:
	$(PYTHON) published_evidence.py

# Every measured result in one ranked Markdown table (the site's Ranked band); RANK_FLAGS=--json for the rows.
rank:
	$(PYTHON) rank.py $(RANK_FLAGS)

live:
	$(PYTHON) live.py $(P)

trace:
	$(PYTHON) record.py $(P) $(TRACE_FLAGS) $(if $(LABEL),--label $(LABEL))

compare:
	JOBS=$(JOBS) REPEATS=$(REPEATS) CASES=$(CASES) $(PYTHON) compare_run.py $(P) $(LABEL)

promptfoo:
	$(if $(P),,$(error P=<pattern id> is required))
	PYTHON=$(PYTHON) sh scripts/promptfoo.sh $(P) $(CASES) $(JOBS) $(REPEATS)

# Phone layout at 390x844 in headless Chrome (needs Chrome; not part of verify).
phone-check:
	node scripts/phone_check.mjs docs/index.html
