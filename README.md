# Agentic engineering, measured

A static learning page: refresh agentic-engineering concepts with a self-quiz, and see
measured evidence for each pattern. It covers 41 agent design patterns. This repo owns every pattern (concept, paths,
references, questions); [agent-approval-gate](https://github.com/ljammula/agent-approval-gate) supplies only the evidence
(state, result, traces, code label, scenario, out of scope, loss), and code paths link to the exported commit.

A second source adds a "Building with agents" band: practices for building software with coding agents, exported from
[agent-configs](https://github.com/ljammula/agent-configs). Only owner-reviewed concepts export; with none, the page is
unchanged. Concepts are practices, not measured results.

Open `docs/index.html` directly (works from `file://`) or serve `docs/` with GitHub Pages.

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

Patterns with `requires_tools: true` (`tool_use`) take a `ToolModel` with native tool calling: only `openai:<model>` is one.
On the other adapters their example prints `SKIP: ...` and exits 0.

To use one elsewhere, copy `example.py` and `harness/model.py` into the same folder.

## Refresh the content

```text
make sync   # patterns: `make -C $(AAG) learn-export OUT=data/aag VIDEO=$(VIDEO)`
            # concepts: `$(CONFIGS)/learn/export.py --out data/configs --deny $(DENY) --commit <HEAD>`; then build
make build  # rebuild docs/ from patterns/, paths.json, data/aag (evidence), data/configs and src/
make verify PYTHON=python3.12   # every target takes PYTHON (default python3)
make new P=<id>                 # start patterns/<id>/ from templates/pattern/ and mark it written in catalogue.json
make live [P=<id>]              # run each example on the model in AE_MODEL and check stdout against `example.expect`
make trace P=<id>               # run one example on the model in AE_MODEL and write patterns/<id>/trace.json (TRACE_FLAGS=--scripted-tools: canned tool-calling model from `patterns/<id>/scripted_tools.json`)
```

`make live` is an integration target, outside `make verify`: one `PASS|FAIL|SKIP <id> (<s>s)` line per example (600 s
timeout each, the first 400 characters of output on FAIL, exit 1 on any FAIL; a `requires_tools` pattern that prints `SKIP:`
is skipped). `LIVE_LOG=<path>` also writes each run's output to that file. `make new` leaves `pattern.json` without
`reviewed` and `expect` empty, so `make verify` fails until the pattern is filled and reviewed.

| Variable | Default |
|----------|---------|
| `AAG` | `../agent-approval-gate` |
| `CONFIGS` | `../agent-configs` |
| `VIDEO` | `$(AAG)-notes/release/aag-v2.mp4` |
| `DENY` | `~/.config/agentic-engineering/leak-words.txt` (exported to `verify.py`; keep the list outside the repo) |

`data/aag/` and `data/configs/` are generated; never edit them by hand. A missing `data/configs/` is treated as zero concepts.

## Compare with and without

For some patterns the same cases run twice on one model, once without the pattern and once with it. The page shows, per
model and arm: correct, errors, model calls, retries, input tokens (full price), cached input tokens, output tokens and seconds (a "With and without" table in the
pattern, a row in the Measured band).

```text
make compare P=<pattern id> LABEL=<label> [JOBS=4] [CASES=<n>] PYTHON=python3.12
AE_MODEL=claude-cli:haiku make compare P=reflection LABEL=claude-haiku
```

`AE_MODEL` picks the model (`claude-cli`, `codex-cli` or `openai:<model>`). The run writes `patterns/<id>/results/<label>.json`
(`LABEL` is required, `[a-z0-9-]+`). It records the adapter name only, never a base URL or any other setting, and a failed run
as its exception class. A call that raises `ModelError` is retried once (the retry is a call and counts in `retries`); a second failure is the error. `seconds` is the summed wall time of the arm's runs; a failed model call still counts as a call.
`CASES=<n>` runs a slice for a smoke test; `make verify` rejects a result that does not cover every case.

### Browse a comparison in promptfoo

```text
AE_MODEL=claude-cli:haiku make promptfoo P=<pattern id> [CASES=<n>] [JOBS=4] [REPEATS=3] PYTHON=python3.12
PROMPTFOO_CONFIG_DIR=$PWD/.promptfoo/home npx promptfoo@0.126.0 view
```

Needs Node and `AE_MODEL`. promptfoo runs the same cases on both arms and judges each answer with the pattern's own `correct`; it is a viewer
only (local, never CI, output in the git-ignored `.promptfoo/<id>/`). `make compare` makes the gain claims.

`patterns/<id>/compare.py` (stdlib; imports the example as `from .example import ...`) holds:

| Name | Contract |
|------|----------|
| `WITHOUT`, `WITH` | one-line plain-text descriptions of each arm, shown on the page (string literals) |
| `CASES` | list of `{"id": str, ..., "answer": <expected>}`; ids unique |
| `without(complete, case)` | the final answer text without the pattern; may raise (recorded as an error, counted wrong) |
| `with_pattern(complete, case)` | the final answer text with the pattern; same rules |
| `correct(answer, case)` | decided in code only, the same function for both arms |

Patterns with a comparison: `self_consistency` (20 word problems), `agent_loop` (20 fact + exact-arithmetic questions),
`reflection` (20 briefs with word-limit, required-word and banned-word or banned-letter checks), `retrieval` (15 questions over
a 40-document corpus).

## Add a note

A note is one lesson: `notes/<id>.md`, with `<id>` matching `[a-z0-9][a-z0-9-]*`, then `make build`.

```text
---
title: <required>
date: YYYY-MM-DD            (required)
related: prompt_chain, ...  (optional, pattern ids)
ref: <title> | https://...  (optional, repeatable)
---
Paragraphs separated by blank lines.

- a run of lines starting with "- " is a bullet list
```

The body is plain text only: no links, bold or HTML. An optional `notes/<id>.checks.json` holds a JSON list of checks
in the pattern quiz schema; they join the Review and Quiz decks as `note:<id>:<i>` cards (Quiz path "Notes"). The page
shows a Notes band, newest date first, only when notes exist.

## Layout

| Path | Role |
|------|------|
| `paths.json` | the content paths, owned here: ids, titles, order, units, requires, summary, choosing scenarios; build and verify read paths from it |
| `catalogue.json` | every pattern the hub covers or plans: `id`, `title`, `status` (`written` = a `patterns/<id>` folder, `planned` = none), one `reference`; rendered as the Coverage band |
| `data/aag/` | evidence only: `bundle.json`, `manifest.json` (commit, sha256, unit count, video) and `video/` (demo mp4, captions) from the export; each unit attaches to the pattern of the same id |
| `data/configs/` | `bundle.json` (reviewed concepts), `manifest.json` (commit, sha256, concept count) from agent-configs |
| `patterns/<id>/` | one folder per pattern: `pattern.json` (concept, references, checks, reviewed; `example` optional: `file`, `run`, `expect`), and for patterns with an example `example.py` (stdlib only, takes `complete(system, prompt)`) and `test_example.py`; for compared patterns also `compare.py`, `test_compare.py` and `results/<label>.json` |
| `templates/pattern/` | the skeleton `make new` copies (`pattern.json`, `example.py`, `test_example.py`, `__init__.py`); not a pattern, never built or verified |
| `new_pattern.py` | `make new`: creates `patterns/<id>/`, flips `<id>` to `written` in `catalogue.json` (or adds it with an empty reference); refuses an existing or non-`[a-z][a-z0-9_]*` id |
| `compare_run.py` | `make compare` (`JOBS`, `REPEATS` default 3, `CASES`): runs a pattern's cases on both arms `REPEATS` times, counts calls, tokens and seconds, writes `results/<label>.json` (header fields plus `runs`, one `{arms, per_case}` per repeat); the model and the clock sit behind interfaces |
| `compare_load.py`, `compare_check.py` | load `patterns/<id>/compare.py` from any repo root; the "comparisons valid" check |
| `live.py` | `make live`: runs each `example.py` and matches stdout to `example.expect`; the subprocess call sits behind a runner interface |
| `record.py` | `make trace`: runs one `example.py` on a recording model and writes `patterns/<id>/trace.json`: `{schema: 1, source, model, example_sha256, stdout, outcome, steps}`; `--scripted-tools` plays `patterns/<id>/scripted_tools.json`, a list of turns `{text, calls: [{id, name, arguments}]}` or `{turns, replies}` when the example also makes plain calls; a step is `{n, actor, name, system?, input?, output?, tokens?, note?}` with `actor` `model` (each `complete`, named by the example function that called it), `tool` (each tool call with its observation) or `code` (a public top-level function of the example returning, or `note: "raised"` when it raises; once the first model call has happened and outside a tool's run); code steps of functions in `example.trace_skip` are left out, and consecutive calls of one function fold into its last with `note: "called N times"`; text is cut at 2000 characters, visible suffix included |
| `patterns/<id>/trace.json` | the recorded run of that example (pilots: `reflection`, `prompt_chain` live on `claude-cli:haiku`, `tool_use` scripted); `model` is an adapter label, never a URL |
| `harness/model.py` | the model interface every example runs on: `Request`, `Reply`, `ScriptedModel`, `ClaudeCli`, `CodexCli`, `OpenAiCompatible`, `model_from_env`; a `Reply` has `input_tokens` (full-price input, cache writes included), `cached_input_tokens` (input read from the cache, never counted in `input_tokens`; Claude `cache_read_input_tokens`, Codex `cached_input_tokens`, OpenAI `prompt_tokens_details.cached_tokens` taken out of `prompt_tokens`) and `output_tokens` |
| `explain.py` | per pattern: `walkthrough` (timed steps: spoken text at 130 words a minute, example 3, result 1, 0.75 a check, pitch 1; each step rounded to 0.5), `explain_minutes` and `learn_prompt` (a tutoring prompt built from the pattern's facts and references); `catalogue.py` adds `explain` and `learn_prompt` to each Entry |
| `notes.py` | `load_notes` reads `notes/*.md` (and `<id>.checks.json`) into note dicts, newest first; a bad file raises `ValueError` naming it |
| `notes/` | one lesson per `<id>.md` plus optional `<id>.checks.json`; rendered as the Notes band |
| `catalogue.py` | `load_entries` reads `patterns/*/pattern.json` into Entries in `paths.json` order and attaches the AAG unit of the same id as `evidence` (`None` when there is none; an AAG unit with no pattern is ignored); `load_practices` reads `data/configs/`; `load_catalogue` reads `catalogue.json`; `load_comparison` reads a pattern's arm descriptions (without running `compare.py`) and its results |
| `src/page.html` | page template; build fills the hero, ledger, cards, unit containers, Recorded runs band, Building with agents band (only with concepts) and data |
| `src/app.js` | DOM rendering and events (each unit shows its `summary` under the title and `use_when` before Not for), including the without/with run traces per pattern and the inline questions under each concept |
| `src/compare.js` | the unit's "With and without" tables (text nodes only; takes the element factory); ES module, tested under node |
| `src/quiz.js` | pure quiz logic (seeded shuffle, deck, filter, grade, score); ES module, tested under node |
| `src/explain.js` | the unit's first section "Explain it in 10 minutes" and last section "Learn more with an LLM" (copy button); ES module, tested under node |
| `src/player.js` | the step player's pure logic (current step, Next/Prev/first/last, "Step 3 of 9", key to move, step to diagram stage); ES module, tested under node |
| `src/player_view.js` | the "Step through a recorded run" block under each flow diagram: loads `traces/<id>.js` on first click, shows one step, lights the step's stage with `Diagram.highlight`; classic script |
| `trace_files.py` | build helpers: the player's fields of a trace, the step-to-stage map, the `traces/<id>.js` script text |
| `diagram.py`, `diagram_check.py` | the swimlane diagram of each `pattern.json` `diagram`, and its "diagrams valid" check: one `{actor, steps?}` per flow stage; `steps` lists the trace step numbers (`n`) that belong to the stage (optional, only with a `trace.json`; each an integer that exists in the trace, in at most one stage; unlisted steps, such as a run's closing return, light no stage) |
| `src/review.js` | pure spaced-repetition logic (Leitner boxes, due queue, stats, progress file parse); ES module, tested under node |
| `src/style.css` | styles; system fonts, light and dark, reduced motion |
| `build.py` | writes `docs/` (the Measured band after Coverage, with one row per pattern and result label); `--check` exits 1 naming stale files |
| `verify.py` | data and site checks |
| `tests/`, `src/*.test.js` | unittest for build, catalogue, verify, `new_pattern.py` and `live.py` (pattern tests run with `python3 -m unittest discover -s patterns -t .`); `node --test src/*.test.js` for quiz logic |
| `docs/` | generated site (committed), including `video/aag-demo.mp4`, `video/captions.vtt` and `traces/<id>.js`, one per pattern with a `trace.json` (`window.AE_TRACES[<id>]` = source, model, outcome, steps; loaded by a script tag, so it works from `file://`; `build.py --check` also names a trace file no pattern owns) |

Build turns `src/quiz.js`, `src/review.js`, `src/compare.js`, `src/explain.js`, `src/diagram.js` and `src/player.js` into classic scripts exposing `window.Quiz`, `window.Review`, `window.Compare`, `window.Explain`, `window.Diagram` and `window.Player`, because browsers
block ES modules on `file://`. Each pattern with traces shows them side by side (without, with), labelled by source (`trace_sources`: scripted, recorded, live, illustrative); illustrative traces are hand-written and drawn dashed. The Recorded runs band plays the captioned demo video.

With concepts, the page gains the band (after Choosing), a "Building" nav link, a path filter option, an `agent-configs @ <commit>`
source citation and an "agent-building practices" stat. Their checks join the Review and Quiz deck as `cfg:<concept>:<i>` cards
(path `building`).

## Checks (`make verify`)

```text
build.py --check   docs/ matches a fresh build
verify.py          1 manifest sha256, unit count, video and captions sha256 and bytes
                   (data/configs, when present: sha256 and concept count; ids unique, text fields and
                   practice non-empty, `reviewed` has by and date: an unreviewed concept fails)
                   2 trace sources labelled           3 quiz schema: pattern checks, scenarios, concept checks
                   4 requires/confused_with resolve to patterns; every pattern in exactly one path in
                     paths.json; every path unit is a pattern
                   5 every AAG unit has a patterns/<id> (evidence never drops silently)
                   6 catalogue.json: ids unique, status written|planned, written <-> patterns/<id> folder
                     both ways, valid reference
                   7 notes valid: every notes/*.md parses (title, ISO date, https refs), `related` ids are patterns,
                     checks pass the quiz schema, no `<id>.checks.json` without its `.md`
                   8 in-page anchors, u-<id>, c-<id> and n-<id> containers   9 no external resource loads
                   10 comparisons valid: each compare.py imports and has the six names, case ids unique; each results/<label>.json
                      has the schema, label = file stem, a non-empty `runs` list where each run has per_case ids = CASES ids in order and arm totals = per_case sums
                   11 leak check against $DENY over every file in the repo but .git/ and caches (mp4 not read)
                   12 explain: every pattern's walkthrough is at most 10 minutes; its learn prompt is at most 700 words,
                      has the title and every reference url, no `None`, no empty section
                   13 traces: each patterns/<id>/trace.json sits next to an example, `example_sha256` is current
                      ("trace stale: run make trace P=<id>"), stdout passes `expect`, only schema keys, `source` a
                      known trace source, `model` an adapter label, steps numbered 1..N, text <= 2000 characters and free of absolute paths and memory addresses, `tokens` only non-negative integer `input`/`output`,
                      file <= 40 KB, all traces <= 600 KB; every example has one ("missing, run make trace P=<id>")
                   patterns complete: every patterns/*/pattern.json has all fields, id equal to its folder,
                   >=1 reference (title, https url, kind paper|vendor|post|book, int year), `reviewed`, valid
                   checks and a `pitch` (prompt, >=2 rubric lines); `example`, when present, has a run command, an `expect` that compiles as a regex, and a file inside the folder
unittest + node    build, catalogue, notes, verify, harness, pattern examples and quiz logic
```

The leak check reads the deny list named by `DENY` (default
`~/.config/agentic-engineering/leak-words.txt`) and never stores its words here. It scans every file in the repo
except `.git/`, caches and `.mp4` video, since all of it is public. Without a deny list it prints `SKIPPED`; with `REQUIRE_DENY=1` a missing or empty list fails.
CI runs the same `make verify` (`.github/workflows/verify.yml`) with the list from the `LEAK_WORDS` secret and
`REQUIRE_DENY=1`; only fork pull requests, which get no secrets, skip it with a warning.

## Licence

Apache-2.0 (`LICENSE`). `harness/model.py` is a rewrite of the model port in agent-approval-gate (Apache-2.0).
