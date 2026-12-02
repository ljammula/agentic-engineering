---
title: Over 3 runs, reflection on Haiku and agent_loop on Codex beat their run-to-run spread
date: 2026-12-02
related: reflection, self_consistency, agent_loop, routing, structured_outputs, retrieval, llm_as_judge, prompt_injection_defences
---
Eight patterns, each run 3 times on claude-cli:haiku and codex-cli:gpt-6-luna, with and without the pattern, on the same cases. A gain counts only when the lowest "with" run beats the highest "without" run.

On Haiku:

- Paid off: reflection, 16-17/20 without and 18-20/20 with, for about 3x the calls (20 to 56-60). Every with-run beat every without-run.
- Within the spread: agent_loop (easy 19-20 to 20, hard 20 to 19-20, about 6.5x the calls), self_consistency (19-20 to 20, 5x the calls). Haiku did the hard tier's five-fact sums right without the loop.
- No gain at the ceiling: structured_outputs (20 to 20; the re-ask never fired), prompt_injection_defences (19 to 19, 2x the calls), retrieval (15/15 to 14-15/15).
- Slightly worse: routing (18 to 17-18, 2x the calls) and llm_as_judge (20 to 19 on every run). The judge's order swap can only turn a wrong winner into a tie. In the case order Haiku made no wrong picks, so the swap could only cost a case: one reversed order disagreed and became a tie.

On Codex, only agent_loop cleared the spread:

- agent_loop: easy 11-12/20 without and 16-18/20 with; hard 5-8/20 without and 17-18/20 with, at about 6.7x the calls. Before its prompt said to finish with a Final Answer line and do all arithmetic in the calculator, it was 9-13 to 9-14 on the easy tier: bare-number replies and head arithmetic, not the loop, were losing cases.
- reflection and self_consistency were 19-20 on both arms. routing went from 20 to 19-20.
- llm_as_judge, prompt_injection_defences, structured_outputs and retrieval scored full marks on both arms.

The first Codex run of the injection defence scored 6-9/20 with 39 errors. The cause was a prompt problem, not the defence. The planner never sees the email, but its prompt did not say so. Codex read "read the latest email" as its own task and planned nothing (`[]`). Saying "the program fetches it and runs the steps you choose" fixed it: 9 of 9 plans were then valid.

Most of these case sets are too easy for either model to show a gain. A pattern that fixes rare failures needs cases where the plain call fails often, or a weaker model. agent_loop's hard tier (a*b - c*d + e from five facts and two distractors) was picked that way on Codex; the same cases left Haiku at the ceiling, so how hard a case is depends on the model.
