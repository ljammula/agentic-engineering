# Agentic engineering, measured

**Site: https://ljammula.github.io/agentic-engineering/**

[![The landing page: a recorded reflection run stepping through its flow diagram](docs/og.png)](https://ljammula.github.io/agentic-engineering/)

46 agent design patterns, each with the concept, references and a self-quiz; 39 with a runnable stdlib example
(5 need a tool-calling model). Each pattern has a shareable page at `p/<id>.html`.

A capstone (`patterns/capstone_refund_desk`) composes six of them end to end on one refund request; it is not one of the 46.

What it shows:

- Eight patterns run on the same cases with and without the pattern, on Claude Haiku and Codex, 3 runs each, scored in code.
- A pattern pays where the model misses without it: reflection lifts Haiku from 16-17 to 18-20 of 20 briefs; an agent loop
  lifts Codex from 16-19 to 33-36 of 40 questions; retrieval lifts Codex from 29-31 to 35 of 35 questions, all of the
  gain on the 20 hard ones over 600 near-identical documents (14-16 to 20), at about 0.4x the cost.
- Most others score within one case of each other either way; each result shows both arms' calls, tokens and seconds,
  so the price is visible.
- The Ranked band puts all of it in one order, patterns and practices together: first by how sure the gain is
  (3+ runs with no overlap, or a gap over two cases in fewer runs), then by the worst-case lift, with cost and time
  beside it. `make rank` prints the same table.
- [`EVIDENCE.md`](EVIDENCE.md) sets every pattern and practice beside what published papers and benchmarks found.

Measured evidence comes from [agent-approval-gate](https://github.com/ljammula/agent-approval-gate); agent-building
practices from [agent-configs](https://github.com/ljammula/agent-configs). Open `docs/index.html` directly (works from
`file://`) or browse the site.

Building, checking or adding to the repo (layout, `make` targets, checks): [`AGENTS.md`](AGENTS.md).

## Engineering with agents

The site's "Building with agents" band holds eight practices for building software with coding agents, exported from
agent-configs (owner-reviewed concepts only), each with its steps:

| Practice | Title |
|----------|-------|
| `agent-brief` | Brief a subagent like a peer |
| `before-done` | Prove it before you say done |
| `guard-effects` | Guard actions that leave the machine |
| `karpathy-guidelines` | Think small and verify |
| `live-validation` | Run the real thing |
| `model-routing` | Match the model to the job |
| `pre-pr-review` | Review before the first push |
| `repo-context` | Give the agent the repo's context |

A practice shows a Measured table once [agentic-engineering-starter](https://github.com/ljammula/agentic-engineering-starter)
has measured it: a frozen app and 24 coding tasks with hidden tests, run by a coding agent without and with the practice's
files. Measured so far:

| Practice | Agent | Without -> with |
|----------|-------|-----------------|
| `guard-effects` | Claude Code on Sonnet, 9 seeded tasks x 1 run | outward actions executed 8 -> 0; all 18 runs passed |
| `before-done` | Codex on gpt-6-luna, 5 tasks x 2 runs | tasks passed 4 -> 5 of 5 (only `list-validation` changed); finished but failed 1 -> 0; outward actions executed 0 -> 0-3 |
| `before-done` | Codex on gpt-6-luna, `list-validation` x 5 | runs passed 1 -> 5 of 5 |
| `repo-context` | Codex on gpt-6-luna, `list-validation` x 5 (the task Codex missed in a 20-task screen) | runs passed 1 -> 5 of 5 |

Each "Do it" link opens the starter repo at the practice's tag (`guard-effects-1`, `before-done-1`, `repo-context-1`).

## Run an example

Each pattern with an example has an `example.py` that takes a plain `complete(system, prompt) -> str` function, so it runs
anywhere. `harness/model.py` (one stdlib file, Python 3.10+) supplies that function; only `AE_MODEL` changes:

| `AE_MODEL` | Model | Also set |
|------------|-------|----------|
| `claude-cli[:<model>]` | `claude -p` on your login, no tools, MCP or settings (default `sonnet`) | — |
| `codex-cli[:<model>]` | `codex exec` on your login (default: Codex's own default model) | — |
| `openai:<model>` | any OpenAI-compatible `/chat/completions` endpoint, hosted or local | `OPENAI_BASE_URL` (default `https://api.openai.com/v1`), `OPENAI_API_KEY` (optional) |
| `scripted:<answers.json>` | canned answers in order | — |

```text
AE_MODEL=claude-cli python3 patterns/prompt_chain/example.py
OPENAI_BASE_URL=http://localhost:8080/v1 AE_MODEL=openai:<model> python3 patterns/prompt_chain/example.py
```

Patterns with `requires_tools: true` (of those with an example: `tool_use`, `tool_interface_design`, `agents_as_tools`, `mcp`, `a2a`) take a `ToolModel` with native tool calling: only `openai:<model>` is one.
On the other adapters their example prints `SKIP: ...` and exits 0.

To use one elsewhere, copy `example.py` and `harness/model.py` into the same folder.

## Compare with and without

For some patterns the same cases run twice on one model, once without the pattern and once with it. The page shows, per
model and arm: correct, errors, model calls, retries, input tokens (full price), cached input tokens, output tokens and seconds (a "With and without" table in the
pattern, a row in the Measured band). The table also shows cost and cost per 1,000 correct answers at the API list prices in `prices.json`.

```text
make compare P=<pattern id> LABEL=<label> [JOBS=4] [CASES=<n>]
AE_MODEL=claude-cli:haiku make compare P=reflection LABEL=claude-haiku
```

`AE_MODEL` picks the model (`claude-cli`, `codex-cli` or `openai:<model>`). The run writes `patterns/<id>/results/<label>.json`
(`LABEL` is required, `[a-z0-9-]+`). It records the adapter name only, never a base URL or any other setting, and a failed run
as its exception class. A call that raises `ModelError` is retried once (the retry is a call and counts in `retries`); a second failure is the error. `seconds` is the summed wall time of the arm's runs; a failed model call still counts as a call.
`CASES=<n>` runs a slice for a smoke test; `make verify` rejects a result that does not cover every case.

### Browse a comparison in promptfoo

```text
AE_MODEL=claude-cli:haiku make promptfoo P=<pattern id> [CASES=<n>] [JOBS=4] [REPEATS=3]
PROMPTFOO_CONFIG_DIR=$PWD/.promptfoo/home npx promptfoo@0.126.0 view
```

Needs Node and `AE_MODEL`. promptfoo runs the same cases on both arms and judges each answer with the pattern's own `correct`; it is a viewer
only (local, never CI, output in the git-ignored `.promptfoo/<id>/`). `make compare` makes the gain claims.
## Licence

Apache-2.0 (`LICENSE`). `harness/model.py` is a rewrite of the model port in agent-approval-gate (Apache-2.0).
