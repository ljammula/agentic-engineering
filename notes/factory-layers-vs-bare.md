---
title: A ticket-to-PR factory matched bare agents on hidden checks, and its extra layers only added time
date: 2026-12-17
related: evaluation, llm_as_judge, durable_execution
ref: buildgate | https://github.com/ljammula/buildgate
---
Two experiments on buildgate, the factory before ticket-to-pr. The tasks came from open-source repos pinned to a commit, and each was scored by sealed hidden checks and extra probes that no agent saw.

Factory against bare agents, on 22 new tasks over 10 repos in 6 languages:

- Bare Codex (gpt-6-luna): 22 of 22 hidden checks, 21 probes, about 7 minutes per task (median).
- Bare Claude Code: 21 and then 22 of 22 on two passes. That one-task swing is the noise band.
- The factory, with a challenger agent: 21 of 22, 21 probes, 56 minutes to a PR (median). With code review added as well: 21 of 22, 69 minutes.
- Its one loss was a valid bug report written as prose, which the factory refused at intake because it had no acceptance-criteria list. Both bare agents solved it. Every PR the factory did open passed.

Code review and challenger on against both off, on 18 tasks:

- Both on: 18 of 18 PRs passed the hidden checks, 12 of 18 probes, 58 minutes (median).
- Both off, run twice: 16 and 17 PRs, every one passing the hidden checks, 10 and 12 probes, 17 minutes on the run with no quota waits.
- The two identical off runs differed by one probe, so an effect of one or two tasks is invisible at this size.

On these tasks, the extra layers did not raise correctness above a strong bare agent. They cost several times the wall time and added one new way to fail: refusing a ticket a person would accept. The bare agents were near the ceiling, the same trap as measuring practices on an agent that already passes.

What to adopt: keep a layer only when the record shows it catching something. That means a gate the agent cannot skip, or a sandbox, while it earns its time. Leave review layers off by default until a task set shows a miss they would catch. Never let intake reject a ticket a human could work from.
