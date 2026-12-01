---
title: A CLI harness adds thousands of input tokens to a one-line call
date: 2026-12-01
related: prompt_chain
ref: Claude Code CLI reference | https://code.claude.com/docs/en/cli-reference
ref: Codex CLI | https://developers.openai.com/codex/cli
---
The same one-line probe, "What is 2+3?", sent through four model ports of the harness. The model has little to do, so the input counts show what each port wraps around the question.

- claude-cli:haiku: 851 full-price input tokens and 3 output. The CLI's own system prompt is cache-written on a cold call.
- openai: hosted (Anthropic's OpenAI-compatible endpoint, haiku): 24 input tokens and 3 output.
- A local OpenAI-compatible server (Qwen): 28 input tokens and 34 output.
- codex-cli: 18,025 input tokens on a first call, of which 13,696 were cached and 4,329 were not. A later call had 5,261 uncached.

For many short calls (votes, workers, judges) the CLI harness overhead dominates the cost. Prefer an API endpoint, or batch the work into fewer calls.
