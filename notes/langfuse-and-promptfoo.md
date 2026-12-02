---
title: Where Langfuse and promptfoo fit around these patterns
date: 2026-12-02
related: agent_loop, reflection, routing
ref: Langfuse data model | https://langfuse.com/docs/observability/data-model
ref: Langfuse observation types | https://langfuse.com/docs/observability/features/observation-types
ref: promptfoo configuration guide | https://www.promptfoo.dev/docs/configuration/guide/
ref: promptfoo Python provider | https://www.promptfoo.dev/docs/providers/python/
---
The hub records and measures runs with its own small tools, so every example stays one standard-library file. Langfuse is the usual tool for seeing runs, and promptfoo the usual tool for testing prompts. Here is where each hub piece maps onto them.

Seeing a run, in Langfuse terms:

- A recorded run (`patterns/<id>/trace.json`) is a Langfuse trace: one request from question to answer.
- Each model, tool or code step in it is an observation, of type generation, tool or span respectively.
- The step player shows one trace at a time. Langfuse also keeps many traces, groups them into sessions, and adds cost and latency views across them.

Measuring a pattern, in promptfoo terms:

- A comparison case in `compare.py` is a promptfoo test, and its fields are the test's vars.
- The "without" and "with" arms are two providers, so the promptfoo view shows them side by side.
- `correct(answer, case)` is a Python assertion. `make promptfoo P=<id>` generates the config, and the assertion calls the pattern's own `correct`, so there is one source of truth.
- `REPEATS` is promptfoo's `--repeat`.

What promptfoo does not do: it reports a pass rate per provider, but it never asks whether a gain is larger than the run-to-run spread. `make compare` counts a gain only when the lowest "with" run beats the highest "without" run. On the easy case sets most gains failed that test, so `make compare` stays the source of the hub's claims, and promptfoo is a way to browse the same cases.
