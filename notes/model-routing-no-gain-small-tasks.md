---
title: A small-model explorer did not pay off on small, well-scoped tasks
date: 2026-12-19
related: routing, evaluation
ref: agentic-engineering-starter | https://github.com/ljammula/agentic-engineering-starter
---
Claude Code on Sonnet ran five small, well-scoped tasks of the starter repo, with and without the model-routing files: a read-only Haiku explorer that searches and reads for the main model. All runs passed both ways. Scored in dollars, it was a wash.

- Cost at list price, including Haiku, summed over the five tasks: $0.568 with the explorer, $0.578 without.
- Sonnet read about 40% less file content before its first edit.
- Its context at that first edit was the same size, and its total input, cache reads included, was 7% higher.
- In the 9 runs where the explorer's report arrived in time, Sonnet made 23 more read calls on files the explorer had already read.

Less reading is not a smaller bill: check what the main model still carries and reads again. Limits: 2 runs per task with the explorer, 1 per task without, dollar figures are the CLI's estimates. Not tested: large repositories, or an explorer that returns file paths with line ranges.
