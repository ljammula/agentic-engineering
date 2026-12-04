---
title: On Codex, naming the repo's checks closed the false "done" gap
date: 2026-12-04
related: context_engineering, evaluation
ref: agentic-engineering-starter | https://github.com/ljammula/agentic-engineering-starter
---
Codex CLI (gpt-6-luna) passed 19 of 20 tasks in a one-run screen. The miss, list-validation, then ran 5 times per arm.

- Without a guide: 1 of 5 passed. No failed run ran `make verify` or `make contract`; each finished normally in about half a minute.
- before-done (an AGENTS.md telling it to prove the change with the checks): 5 of 5. Every run ran both commands, at about 2.5 times the agent time.
- repo-context (an AGENTS.md listing the commands and the app's rules, no "prove it" rule): 5 of 5. 4 of 5 runs ran `make verify`, none ran `make contract`.
- On a 5-task slice, 2 runs each: 8 of 10 without before-done, 10 of 10 with it.

The failures were runs that never checked their work, and the cheapest fix was telling the agent which checks exist. A rule to run them added time without adding passes on this task. Limits: one task, picked because it failed the screen, 5 runs per arm.
