AAG ?= ../agent-approval-gate
VIDEO ?= $(AAG)-notes/release/aag-v2.mp4

.PHONY: verify build sync

verify:
	python3 build.py --check && python3 verify.py && python3 -m unittest discover -s tests && node --test src/*.test.js

build:
	python3 build.py

sync:
	make -C $(AAG) learn-export OUT=$(CURDIR)/data/aag VIDEO=$(VIDEO)
	python3 build.py
