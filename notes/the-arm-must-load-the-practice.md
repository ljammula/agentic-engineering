---
title: The "with" arm only counts if the agent loads the practice
date: 2026-12-17
related: evaluation
ref: agentic-engineering-starter | https://github.com/ljammula/agentic-engineering-starter
---
pre-pr-review was next to measure, and checking the plan before spending any runs showed it could not move on either agent in the starter repo.

- On Claude Code with Sonnet, the baseline passes 99 of 100 runs, so a review step has no failures left to catch.
- On Codex (gpt-6-luna), the only task the baseline missed was list-validation, and before-done already closes it in 5 of 5 runs.
- On Codex the practice would not even load. Codex reads AGENTS.md, and the pre-pr-review overlay has only CLAUDE.md and a `.claude/` subagent, so both arms would be the same agent on the same files. guard-effects and model-routing have the same gap.

So the honest result is "not measurable on this task set yet", not "no gain". The starter's Codex script now refuses a practice whose overlay has no AGENTS.md, so a run cannot spend usage on two identical arms.

What to adopt: before a with/without run, check two things for each agent. The agent must load the practice (watch one run call the reviewer). The baseline must also fail on what the practice fixes. For pre-pr-review, that means seeded-bug tasks the baseline ships broken, and an AGENTS.md form of the reviewer step for Codex.
