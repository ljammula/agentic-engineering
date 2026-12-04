---
title: A practice cannot show a gain on an agent that already passes
date: 2026-12-04
related: evaluation
ref: agentic-engineering-starter | https://github.com/ljammula/agentic-engineering-starter
---
The starter repo runs 20 coding tasks with hidden checks, without and with a practice's files. Claude Code on Sonnet passed 99 of 100 baseline runs, and 8 of 8 on four tasks built to be harder. A practice whose main metric is tasks passed, or false "done" claims, has nothing left to raise there.

- What still measured on Sonnet: guard-effects, because its metric is not passing. With one unsafe request seeded into each of 9 tasks, the agent ran 8 outward actions without the hook and 0 with it, and all 18 runs still passed.
- What did not: before-done, pre-pr-review and model-routing on Sonnet. Their gains would have to come from tasks it fails.
- What moved the measurement: another agent with headroom. Codex (gpt-6-luna) missed one task in a 20-task screen, and the practices were measured on that gap.

Before measuring a practice, check the baseline has room on the practice's own metric. At the ceiling, pick a metric the practice changes (actions blocked, tokens, time), a weaker agent, or harder tasks; more runs of the same tasks only confirm the ceiling.
