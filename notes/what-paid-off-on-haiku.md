---
title: Over 3 runs, only reflection on Haiku beat its own run-to-run spread
date: 2026-12-02
related: reflection, self_consistency, agent_loop, routing, structured_outputs, retrieval, llm_as_judge, prompt_injection_defences
---
Eight patterns, each run 3 times on claude-cli:haiku and codex-cli:gpt-6-luna, with and without the pattern, on the same cases. A gain counts only when the lowest "with" run beats the highest "without" run.

On Haiku:

- Paid off: reflection, 16-17/20 without and 18-20/20 with, for about 3x the calls (20 to 56-60). Every with-run beat every without-run.
- Within the spread: agent_loop (18-19 to 19-20, about 5x the calls), self_consistency (19-20 to 20, 5x the calls).
- No gain at the ceiling: structured_outputs (20 to 20; the re-ask never fired), prompt_injection_defences (19 to 19, 2x the calls), retrieval (15/15 to 14-15/15).
- Slightly worse: routing (18 to 17-18, 2x the calls) and llm_as_judge (20 to 19 on every run). The judge's order swap can only turn a wrong winner into a tie. In the case order Haiku made no wrong picks, so the swap could only cost a case: one reversed order disagreed and became a tie.

On Codex, no pattern cleared the spread:

- agent_loop moved the most and still overlapped: 9-13/20 without and 9-14/20 with, at about 5x the calls.
- reflection and self_consistency were 19-20 on both arms. routing went from 20 to 19-20.
- llm_as_judge, prompt_injection_defences, structured_outputs and retrieval scored full marks on both arms.

The first Codex run of the injection defence scored 6-9/20 with 39 errors. The cause was a prompt problem, not the defence. The planner never sees the email, but its prompt did not say so. Codex read "read the latest email" as its own task and planned nothing (`[]`). Saying "the program fetches it and runs the steps you choose" fixed it: 9 of 9 plans were then valid.

Most of these case sets are too easy for either model to show a gain. A pattern that fixes rare failures needs cases where the plain call fails often, or a weaker model. Until then, the measured cost (2-5x the calls) is the only result that clears the noise.
