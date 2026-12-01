AAG ?= ../agent-approval-gate
CONFIGS ?= ../agent-configs
VIDEO ?= $(AAG)-notes/release/aag-v2.mp4
DENY ?= ../agent-approval-gate-notes/leak-words.txt
export DENY

.PHONY: verify build sync

verify:
	python3 build.py --check && python3 verify.py && python3 -m unittest discover -s tests && node --test src/*.test.js

build:
	python3 build.py

sync:
	make -C $(AAG) learn-export OUT=$(CURDIR)/data/aag VIDEO=$(VIDEO)
	mkdir -p $(CURDIR)/data/configs
	python3 $(CONFIGS)/learn/export.py --out $(CURDIR)/data/configs --deny $(DENY) --commit $$(git -C $(CONFIGS) rev-parse HEAD)
	python3 build.py
