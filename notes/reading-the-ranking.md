---
title: Rank a measured practice by how sure the gain is before how big it is
date: 2026-12-17
related: agent_loop, retrieval, reflection, llm_as_judge, orchestrator_workers
---
The Ranked band puts all 30 measured results in one order: this repo's 16 pattern comparisons, agent-approval-gate's 10 measured patterns and the starter repo's 4 practice measurements. A row is one pattern or practice in one setting, so the same pattern can appear high on one model and low on another.

The rule has two steps. First, the tier: how sure the gain is. Then, within a tier, the size.

- Clear gain: 3 or more runs per arm, and the worst run with it scored above the best run without it. If the pattern did nothing, a clean split like that would happen about 1 time in 20 with 3 runs each, and 1 time in 6 with 2.
- Likely gain, few runs: fewer than 3 runs per arm, or one task, and the gap is more than two cases. Two cases or fewer is within run-to-run noise. These need repeating before they count as clear.
- No gain shown: the runs overlap, or the gap is two cases or fewer. Most of these are at the ceiling: the model already scored full marks without the pattern, so the case set had no room to show a gain.
- Lower with it: the best run with it scored below the worst run without it.

The size is the worst-case lift: lowest run with it minus highest run without it, in points of the case count. It is smaller than the average lift on purpose, so a lucky run cannot carry a row up the order.

Cost and time are shown beside the lift as multiples, with divided by without, and never folded into one score. A lift per token looks tidy but breaks in both directions: a pattern that changes nothing at no cost divides zero by almost zero, and retrieval, which cut Codex's input tokens to 0.39x, would have a negative denominator. Read the lift first, then ask whether the cost multiple is one you can pay.

What the order says today:

- Clear gains: agent loop on Codex (16-19 to 33-36 of 40, at about 7x the cost), retrieval on Codex (29-31 to 35 of 35, at 0.39x the cost) and reflection on Haiku (16-17 to 18-20 of 20, at about 4x).
- Likely gains still waiting on repeats: all five of agent-approval-gate's wins, which are one run each; guard-effects (8 outward actions to 0, one run); repo-context and before-done (1 to 5 of 5, both on one task).
- One lower result: LLM-as-judge on Haiku, 20 to 19 on every run. The order swap can only turn a wrong pick into a tie, and Haiku made no wrong picks.

Where a row lands also depends on the case set. A pattern at the ceiling has not failed; the test had no room. Before adopting anything from the bottom half, check whether its setting resembles yours.
