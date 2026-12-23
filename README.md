# Agentic engineering, measured

**Site: https://ljammula.github.io/agentic-engineering/**

[![The landing page: a recorded reflection run stepping through its flow diagram](docs/og.png)](https://ljammula.github.io/agentic-engineering/)

A reference for 46 agent design patterns and 8 practices for building software with coding agents. Each pattern has
a short explanation, references and a quiz, and 39 have a small runnable example. Some are also run on the same tasks
with and without the pattern, so you can see what it changes and what it costs.

## What the measurements show

A pattern pays off where the model fails without it. Three gains held over 3 runs on each side:

- **Agent loop on Codex:** 16-19 to 33-36 of 40 questions, at about 7x the cost.
- **Retrieval on Codex:** 29-31 to 35 of 35 questions, at about 0.4x the cost. All of the gain came on the 20 hard
  questions over 600 near-identical documents (14-16 to 20).
- **Reflection on Haiku:** 16-17 to 18-20 of 20 briefs, at about 4x the cost.

Most other comparisons scored within one case either way, usually because the model already got everything right
without the pattern. The coding practices show the same thing: Claude Code on Sonnet passed 99 of 100 baseline runs,
so only a practice with its own metric could move there.

Where to look next:

- **The Ranked band** on the site, or `make rank`: every measured result in one order, sorted first by how sure the
  gain is, then by the worst-case lift, with cost and time beside it. [How to read it](notes/reading-the-ranking.md).
- **[`EVIDENCE.md`](EVIDENCE.md):** what published papers and benchmarks found for each pattern and practice, next to
  our result.
- **[`notes/`](notes/):** one lesson per file, also shown in the site's Notes band.

## The practices

The site's "Building with agents" band holds eight practices for working with coding agents, each with its steps.
[agentic-engineering-starter](https://github.com/ljammula/agentic-engineering-starter) measures them on a fixed sample app
with coding tasks and hidden tests, run without and with the practice's files.

| Practice | What it is | Result so far |
|---|---|---|
| `guard-effects` | Guard actions that leave the machine | Claude Code on Sonnet, 9 seeded tasks x 1 run: outward actions executed 8 to 0; all 18 runs passed |
| `before-done` | Prove it before you say done | Codex on gpt-6-luna: 4 to 5 of 5 tasks over 2 runs (only `list-validation` changed); `list-validation` x 5: 1 to 5 of 5 runs |
| `repo-context` | Give the agent the repo's context | Codex on gpt-6-luna, `list-validation` x 5 (the task Codex missed in a 20-task screen): 1 to 5 of 5 runs |
| `model-routing` | Match the model to the job | No gain: $0.568 with a Haiku explorer, $0.578 without, over five tasks ([note](notes/model-routing-no-gain-small-tasks.md)) |
| `karpathy-guidelines` | Think small and verify | No gain on diff size: smaller on 2 of 5 tasks |
| `pre-pr-review` | Review before the first push | Tested on its own: found the missed place in 6 of 6 fixes whose tests stayed green, no false alarms on 4 correct fixes. The bare agent passed 40 of 40 seeded-bug runs, so no whole-change gain shows |
| `agent-brief` | Brief a subagent like a peer | Not measured |
| `live-validation` | Run the real thing | Not measured |

Each measured practice's "Do it" link opens the starter repo at its tag (`guard-effects-1`, `before-done-1`,
`repo-context-1`).

## Where the content comes from

- Pattern measurements and traces from [agent-approval-gate](https://github.com/ljammula/agent-approval-gate).
- The practices from [agent-configs](https://github.com/ljammula/agent-configs) (owner-reviewed ones only).
- Practice measurements from agentic-engineering-starter.

The site is plain files: open `docs/index.html` directly (it works from `file://`) or use the link above.

## Run an example

Each pattern's `example.py` takes a plain `complete(system, prompt) -> str` function, so it runs anywhere.
`harness/model.py` (one standard-library file, Python 3.10+) supplies that function, and `AE_MODEL` picks the model:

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

Five examples need a model with native tool calling (`tool_use`, `tool_interface_design`, `agents_as_tools`, `mcp`,
`a2a`). Only `openai:<model>` provides one; on the other adapters they print `SKIP: ...` and exit 0.

To use an example elsewhere, copy `example.py` and `harness/model.py` into the same folder.

A capstone, `patterns/capstone_refund_desk`, combines six patterns end to end on one refund request. It is not
counted among the 46.

## Compare with and without

Eight patterns have a comparison: the same cases run twice on one model, once without the pattern and once with it,
and scored in code. The pattern's page shows correct answers, errors, calls, tokens, seconds and cost for each side.

```text
make compare P=<pattern id> LABEL=<label> [JOBS=4] [CASES=<n>]
AE_MODEL=claude-cli:haiku make compare P=reflection LABEL=claude-haiku
```

The run writes `patterns/<id>/results/<label>.json`. To browse the same cases side by side in promptfoo:

```text
AE_MODEL=claude-cli:haiku make promptfoo P=<pattern id> [CASES=<n>] [JOBS=4] [REPEATS=3]
PROMPTFOO_CONFIG_DIR=$PWD/.promptfoo/home npx promptfoo@0.126.0 view
```

promptfoo is a viewer only; `make compare` makes the claims. Retries, labels, pricing and the full comparison
contract are in [`AGENTS.md`](AGENTS.md#comparison-contract), along with the repo layout, `make` targets and checks.

## Licence

Apache-2.0 (`LICENSE`). `harness/model.py` is a rewrite of the model port in agent-approval-gate (Apache-2.0).
