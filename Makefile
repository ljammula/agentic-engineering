AAG ?= ../agent-approval-gate

.PHONY: verify build sync

verify:
	python3 build.py --check && python3 verify.py && python3 -m unittest discover -s tests && node --test src/*.test.js

build:
	python3 build.py

sync:
	make -C $(AAG) learn-export OUT=$(CURDIR)/data/aag
	python3 build.py
