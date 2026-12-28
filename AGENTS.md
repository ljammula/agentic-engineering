# AGENTS.md

How this repo is built, checked and extended. The README covers what the repo is and how to run an example.

| Rule | Detail |
|------|--------|
| Python | 3.10+; targets use `python3.12` when it is installed, else `python3` (override with `PYTHON=`) |
| Done | `make verify` passes; `docs/` is generated and committed, so rebuild after any content change |
| Public repo | nothing private (hosts, base URLs, keys, email); the leak check scans the whole tree |

This repo owns every pattern (concept, paths, references, questions); agent-approval-gate supplies only the evidence
(state, result, traces, code label, scenario, out of scope, loss), and code paths link to the exported commit. agent-configs
supplies the "Building with agents" band: only owner-reviewed concepts export; with none, the page is unchanged.

## Refresh the content

```text
make sync   # patterns: `make -C $(AAG) learn-export OUT=data/aag VIDEO=$(VIDEO)`
            # concepts: `$(CONFIGS)/learn/export.py --out data/configs --deny $(DENY) --commit <HEAD>`; then build
make sync-track2  # measured practices: `$(STARTER)/scripts/export_hub.py --out data/track2`; then build
make build  # rebuild docs/ from patterns/, paths.json, data/aag (evidence), data/configs and src/
make verify                     # every target takes PYTHON (default python3.12 if installed, else python3)
make rank [RANK_FLAGS=--json]   # every measured result ranked (rank.py), as the site's Ranked band shows it
make evidence                   # EVIDENCE.md from data/published/evidence.json (published_evidence.py); verify checks it is current
make new P=<id>                 # start patterns/<id>/ from templates/pattern/ and mark it written in catalogue.json
make live [P=<id>]              # run each example on the model in AE_MODEL and check stdout against `example.expect`
make phone-check                # the phone layout (390x844) in headless Chrome; needs Chrome; checks listed below
make trace P=<id> [LABEL=<label>] # run one example on the model in AE_MODEL and write patterns/<id>/trace.json, or with LABEL an extra run trace-<label>.json (TRACE_FLAGS=--scripted-tools: canned tool-calling model from `patterns/<id>/scripted_tools.json`)
```

`make phone-check` checks `docs/index.html`, then every lesson page `p/<id>.html` (`build.LESSON_PAGES`), at 390x844:

- index: no script or console error; search box and quiz option borders at 3:1 contrast or more in light and dark;
  page no wider than the screen; no pinned top bar or hidden section link; no ledger name over its bars; the Measured
  table and every lesson's tables present and within the screen; no flow or prompt block running off the edge; every
  step player line names the lit stage as the diagram's `<title>` does; in a lesson, agent-approval-gate's result,
  named by its example, comes directly before this site's own with/without; lesson sections come in lesson order with
  the folded reference sections last (folds are opened before measuring).
- lesson pages: no script or console error; reading copy hidden and the lesson shown with its Check yourself and step
  player; the player's lines name the lit stage; nothing past the right edge; with scripts disabled, the reading copy
  is visible with the problem text.

`make live` is an integration target, outside `make verify`: one `PASS|FAIL|SKIP <id> (<s>s)` line per example (600 s
timeout each, the first 400 characters of output on FAIL, exit 1 on any FAIL; a `requires_tools` pattern that prints `SKIP:`
is skipped). `LIVE_LOG=<path>` also writes each run's output to that file. `make new` leaves `pattern.json` without
`reviewed` and `expect` empty, so `make verify` fails until the pattern is filled and reviewed.

| Variable | Default |
|----------|---------|
| `AAG` | `../agent-approval-gate` |
| `CONFIGS` | `../agent-configs` |
| `STARTER` | `../agentic-engineering-starter` |
| `VIDEO` | `$(AAG)-notes/release/aag-v2.mp4` |
| `DENY` | `~/.config/agentic-engineering/leak-words.txt` (exported to `verify.py`; keep the list outside the repo) |

`data/aag/` and `data/configs/` are generated; never edit them by hand. A missing `data/configs/` is treated as zero concepts.

## Comparison contract

`patterns/<id>/compare.py` (stdlib; imports the example as `from .example import ...`) holds:

| Name | Contract |
|------|----------|
| `WITHOUT`, `WITH` | one-line plain-text descriptions of each arm, shown on the page (string literals) |
| `CASES` | list of `{"id": str, ..., "answer": <expected>}`; ids unique |
| `without(complete, case)` | the final answer text without the pattern; may raise (recorded as an error, counted wrong) |
| `with_pattern(complete, case)` | the final answer text with the pattern; same rules |
| `correct(answer, case)` | decided in code only, the same function for both arms |

Patterns with a comparison (cases): `agent_loop` (40: 20 fact + exact-arithmetic, 20 hard tier), `llm_as_judge` (20),
`prompt_injection_defences` (20), `reflection` (20), `retrieval` (35: 15 over a 40-document corpus, 20 hard tier over 600 documents in `hard_corpus.py`), `routing` (20),
`self_consistency` (20), `structured_outputs` (20). Each has `claude-haiku` and `codex-gpt-6-luna` results, 3 runs each.

A run of `make compare` (`AE_MODEL` = `claude-cli`, `codex-cli` or `openai:<model>`) writes
`patterns/<id>/results/<label>.json`; `LABEL` is required, `[a-z0-9-]+`. The file records the adapter name only, never
a base URL or any other setting, and a failed run as its exception class. A call that raises `ModelError` is retried
once (the retry is a call and counts in `retries`); a second failure is the error. `seconds` is the summed wall time
of the arm's runs; a failed model call still counts as a call. `CASES=<n>` runs a slice for a smoke test; `make verify`
rejects a result that does not cover every case.

The pattern's "With and without" table and its Measured row show, per model and arm: correct, errors, model calls,
retries, input tokens (full price), cached input tokens, output tokens and seconds, plus cost and cost per 1,000
correct answers at the API list prices in `prices.json`.

`make promptfoo` needs Node and `AE_MODEL`. promptfoo runs the same cases on both arms and judges each answer with the
pattern's own `correct`. It is a viewer only (local, never CI, output in the git-ignored `.promptfoo/<id>/`).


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
| `paths.json` | the content paths, owned here: ids, titles, order, units, requires, summary, choosing scenarios; build and verify read paths from it. `practices` lists the agent-configs concept ids in Building band order (every exported concept exactly once) |
| `catalogue.json` | every pattern the hub covers or plans (an entry with `"capstone": true` is left out of Coverage): `id`, `title`, `status` (`written` = a `patterns/<id>` folder, `planned` = none), one `reference`; rendered as the Coverage band |
| `data/aag/` | evidence only: `bundle.json`, `manifest.json` (commit, sha256, unit count, video) and `video/` (demo mp4, captions) from the export; each unit attaches to the pattern of the same id |
| `data/configs/` | `bundle.json` (reviewed concepts), `manifest.json` (commit, sha256, concept count) from agent-configs |
| `data/track2/` | `bundle.json` (measured practices: per arm, ranges over rounds of tasks passed, rework, tokens, seconds; per task n/runs) and `manifest.json` (commit, bundle_sha256, practice count) from the starter repo (`make sync-track2`); a practice shows a Measured table on its concept card; verify requires each one to be an exported concept with `exercise` |
| `patterns/<id>/` | one folder per pattern: `pattern.json` (concept, references, checks, reviewed; `example` optional: `file`, `run`, `expect`; `capstone: true` marks a unit that composes other patterns end to end: the page counts it in no "N patterns" stat and no Coverage count, and its map card carries a "capstone" badge), and for patterns with an example `example.py` (stdlib only, takes `complete(system, prompt)`) and `test_example.py`; for compared patterns also `compare.py`, `test_compare.py` and `results/<label>.json` |
| `templates/pattern/` | the skeleton `make new` copies (`pattern.json`, `example.py`, `test_example.py`, `__init__.py`); not a pattern, never built or verified |
| `new_pattern.py` | `make new`: creates `patterns/<id>/`, flips `<id>` to `written` in `catalogue.json` (or adds it with an empty reference); refuses an existing or non-`[a-z][a-z0-9_]*` id |
| `compare_run.py` | `make compare` (`JOBS`, `REPEATS` default 3, `CASES`): runs a pattern's cases on both arms `REPEATS` times, counts calls, tokens and seconds, writes `results/<label>.json` (header fields plus `runs`, one `{arms, per_case}` per repeat); the model and the clock sit behind interfaces |
| `prices.json` | API list price per million tokens (input, cached input, output) per result label, with model, source URL and date checked; the compare tables and Measured band price the recorded tokens with it |
| `cost.py` | `load_prices`, `arm_cost`, `priced` (result plus `price` and each arm's `cost_usd`), `cost_per_correct`, `format_usd` (two significant figures) |
| `data/factory/` | `results.json`, written by hand: the factory experiments (buildgate, sealed hidden checks on pinned open-source repos), one entry per with/without comparison with per-run task counts and median minutes; each links its note in `notes/` |
| `data/published/evidence.json` | written by hand: published evidence for every pattern and practice (`id`, `kind`, `group`, `evidence`: controlled, benchmark, vendor, anecdote, opinion or none, `benchmark`, `finding`, `ours`, `sources` with https urls); every catalogue pattern and `paths.json` practice needs exactly one entry |
| `published_evidence.py` | `make evidence`: validates `data/published/evidence.json` and renders `EVIDENCE.md`, one table per group; `--check` (in `make verify`) fails on bad data or a stale page |
| `rank.py` | `make rank`: every measured result in one order (this repo's `results/`, agent-approval-gate's measured units, every starter-repo measurement in `data/track2/`, both of a practice measured twice, and the factory experiments in `data/factory/`); a row is one pattern or practice in one setting. Tier first (`clear`: `MIN_RUNS` = 3+ runs per arm and the lowest with-run above the highest without-run; `likely`: fewer runs, or one task pooled into one sample, and a gap over `NOISE_CASES` = 2; `none`; `lower`), then the worst-case lift in points of the case count, then the cost multiple; cost and time are with / without, never folded into the lift; guard-effects is scored on outward actions (`PRACTICE_METRIC`); build renders the rows as the Ranked band after Measured, one table per tier |
| `compare_load.py`, `compare_check.py` | load `patterns/<id>/compare.py` from any repo root; the "comparisons valid" check |
| `live.py` | `make live`: runs each `example.py` and matches stdout to `example.expect`; the subprocess call sits behind a runner interface |
| `record.py` | `make trace`: runs one `example.py` on a recording model and writes `patterns/<id>/trace.json`: `{schema: 1, source, model, example_sha256, stdout, outcome, steps}`; `--label <label>` (`[a-z0-9][a-z0-9-]*`) writes the extra run `trace-<label>.json` instead (`make trace P=<id> LABEL=<label>`); `--scripted-tools` plays `patterns/<id>/scripted_tools.json`, a list of turns `{text, calls: [{id, name, arguments}]}` or `{turns, replies}` when the example also makes plain calls; a step is `{n, actor, name, system?, input?, output?, tokens?, note?}` with `actor` `model` (each `complete`, named by the example function that called it), `tool` (each tool call with its observation) or `code` (a public top-level function of the example returning, or `note: "raised"` when it raises; once the first model call has happened and outside a tool's run); code steps count from the first model call, or from the start of the function named by `example.trace_from` when set; code steps of functions in `example.trace_skip` are left out, and consecutive calls of one function fold into its last with `note: "called N times"`; text is cut at 2000 characters, visible suffix included |
| `patterns/<id>/trace.json` | the recorded run of that example; `patterns/<id>/trace-<label>.json` are extra runs of it on other models, same schema, label as in `results/` (`claude-haiku`, `codex-gpt-6-luna`) (pilots: `reflection`, `prompt_chain` live on `claude-cli:haiku`, `tool_use` scripted); `model` is an adapter label, never a URL |
| `harness/model.py` | the model interface every example runs on: `Request`, `Reply`, `ScriptedModel`, `ClaudeCli`, `CodexCli`, `OpenAiCompatible`, `model_from_env`; a `Reply` has `input_tokens` (full-price input, cache writes included), `cached_input_tokens` (input read from the cache, never counted in `input_tokens`; Claude `cache_read_input_tokens`, Codex `cached_input_tokens`, OpenAI `prompt_tokens_details.cached_tokens` taken out of `prompt_tokens`) and `output_tokens` |
| `explain.py` | per pattern: `walkthrough` (timed steps: spoken text at 130 words a minute, example 3, result 1, 0.75 a check, pitch 1; each step rounded to 0.5), `explain_minutes` and `learn_prompt` (a tutoring prompt built from the pattern's facts and references); `catalogue.py` adds `explain` and `learn_prompt` to each Entry |
| `notes.py` | `load_notes` reads `notes/*.md` (and `<id>.checks.json`) into note dicts, newest first; a bad file raises `ValueError` naming it |
| `notes/` | one lesson per `<id>.md` plus optional `<id>.checks.json`; rendered as the Notes band |
| `catalogue.py` | `load_entries` reads `patterns/*/pattern.json` into Entries in `paths.json` order and attaches the AAG unit of the same id as `evidence` (`None` when there is none; an AAG unit with no pattern is ignored); `load_practices` reads `data/configs/` in `paths.json` `practices` order; `load_catalogue` reads `catalogue.json`; `load_comparison` reads a pattern's arm descriptions (without running `compare.py`) and its results |
| `src/page.html` | page template; build fills the hero, ledger, cards, unit containers, Recorded runs band, Building with agents band (only with concepts) and data |
| `src/app.js` | DOM rendering and events (a lesson reads: title, `summary`, the timed plan, The problem, How it flows (diagram, step player), Check yourself, both measurements, Use it when, Not for, What it costs, Explain it in 60 seconds, then reference sections folded in `<details class="fold">`: Example, Runs and traces, source, Copy the example, Easily confused with, References, Learn more with an LLM; `explain.py`'s walkthrough lists its steps in the same order), including the without/with run traces per pattern and the inline questions under each concept |
| `src/compare.js` | the unit's "With and without" tables, one row per measure and a Without and a With column (text nodes only; takes the element factory); ES module, tested under node |
| `src/quiz.js` | pure quiz logic (seeded shuffle, deck, filter, grade, score); ES module, tested under node |
| `src/search.js` | pure pattern search: `rank(query, units)` (every whitespace token must match; title prefix 10, alias/id prefix 8, substring of title/alias/canonical 4, summary 2, problem/use_when 1; ties keep input order) and `statusText`; app.js wires it to the Patterns map box (hides non-matching cards, `/` focuses, Escape clears, Enter opens the top match); ES module, tested under node |
| `src/explain.js` | the unit's first section "Explain it in 10 minutes" and last section "Learn more with an LLM" (copy button); ES module, tested under node |
| `src/player.js` | the step player's pure logic (current step, Next/Prev/first/last, "Step 3 of 9" and with its lit stage "Step 3 of 9 · stage 2: optimize", key to move, step to diagram stage, `runs()`: the primary and extra runs to offer); ES module, tested under node |
| `src/player_view.js` | the "Step through a recorded run" block under each flow diagram: loads `traces/<id>.js` on first click, shows one step, lights the step's stage with `Diagram.highlight`; with extra runs a "Recorded on" toggle (one button per model, `aria-pressed`) restarts the player on the chosen run; classic script |
| `trace_files.py` | build helpers: the player's fields of a trace, the step-to-stage map, `alternate_stages` (an extra run's k-th step of an (actor, name) lights the stage of the primary's k-th such step, lit or not; past the primary's count, the stage all those steps share, else none), the `traces/<id>.js` script text |
| `diagram.py`, `diagram_check.py` | the swimlane diagram of each `pattern.json` `diagram`, and its "diagrams valid" check: one `{actor, steps?}` per flow stage; `steps` lists the trace step numbers (`n`) that belong to the stage (optional, only with a `trace.json`; each an integer that exists in the trace, in at most one stage; unlisted steps, such as a run's closing return, light no stage) |
| `src/review.js` | pure spaced-repetition logic (Leitner boxes, due queue, stats, progress file parse); ES module, tested under node |
| `src/style.css` | styles; system fonts, light and dark, reduced motion; under 760 px the top bar scrolls away and its links wrap |
| `src/og.png` | the share card (1200x630 screenshot of the landing page; `og:image` and the README picture), copied to `docs/og.png`; regenerate with headless Chrome `--window-size=1200,630 --screenshot` on `docs/index.html` |
| `src/demo-poster.png` | the demo video's poster frame (the title card at 2 s, 960 px), copied to `docs/demo-poster.png` with the video; regenerate with `ffmpeg -ss 2 -i data/aag/video/aag-demo.mp4 -frames:v 1 -map_metadata -1 -vf scale=960:-2 src/demo-poster.png` after the video changes |
| `build.py` | writes `docs/` (the Measured band after Coverage, then the Ranked band from `rank.py`, with one row per pattern and result label; each cell has a `data-label`, and under 760 px the rows stack as label and value lines); `--check` exits 1 naming stale files |
| `pattern_pages.py` | `render(entry, site_url, lesson=None)`: one pattern as a static page with its own title and og/twitter meta, sections from the entry, references and a link into the hub (no script without `lesson`); with `lesson` (`data`, `diagram`, `sprite` from `build.lesson_payload`) the page is the interactive lesson: the static copy in `<div id="reading-copy">` (the no-script fallback), a hidden `<article class="unit lesson-page">` with the diagram, the one-unit data block and the classic scripts with a `../` prefix, `<body data-page="pattern" data-base="../">`; `src/app.js` renders the unit, shows it and hides the copy; also owns the favicon `src/page.html` uses |
| `verify.py` | data and site checks |
| `scripts/phone_check.mjs` | `make phone-check`: the phone layout check over the Chrome DevTools protocol (mobile emulation, every lesson with a table opened by `#u-<id>`); exit 1 naming each problem |
| `tests/`, `src/*.test.js` | unittest for build, catalogue, verify, `new_pattern.py` and `live.py` (pattern tests run with `python3 -m unittest discover -s patterns -t .`); `node --test src/*.test.js` for quiz logic |
| `docs/` | generated site (committed), including `video/aag-demo.mp4`, `video/captions.vtt` and `p/<id>.html` (one shareable page per pattern, `SITE_URL` in `build.py`; each is the full interactive lesson (`LESSON_PAGES`: every pattern) over a static reading copy that shows without scripts; `build.py --check` also names a page no pattern owns) and `traces/<id>.js`, one per pattern with a `trace.json` (`window.AE_TRACES[<id>]` = source, model, outcome, steps, plus `alternates` [label, source, model, outcome, steps, step_stages] when extra runs exist; loaded by a script tag, so it works from `file://`; `build.py --check` also names a trace file no pattern owns) |

Build turns `src/quiz.js`, `src/search.js`, `src/review.js`, `src/compare.js`, `src/explain.js`, `src/diagram.js` and `src/player.js` into classic scripts exposing `window.Quiz`, `window.Search`, `window.Review`, `window.Compare`, `window.Explain`, `window.Diagram` and `window.Player`, because browsers
block ES modules on `file://`. Each pattern with traces shows them side by side (without, with), labelled by source (`trace_sources`: scripted, recorded, live, illustrative); illustrative traces are hand-written and drawn dashed. The Recorded runs band plays the captioned demo video.

With concepts, the page gains the band (after Choosing), a "Building" nav link, a path filter option, an `agent-configs @ <commit>`
source citation and an "agent-building practices" stat. Their checks join the Review and Quiz deck as `cfg:<concept>:<i>` cards
(path `building`). A concept with an `exercise` (`repo`, `tag`, `check`) gets a "Do it" link to `<repo>/tree/<tag>` and may have
no checks.

## Checks (`make verify`)

```text
build.py --check   docs/ matches a fresh build
published_evidence.py --check   evidence data valid, EVIDENCE.md current
verify.py          1 manifest sha256, unit count, video and captions sha256 and bytes
                   (data/configs, when present: sha256 and concept count; ids unique, no unknown keys, text fields
                   and practice non-empty, `reviewed` has by and date: an unreviewed concept fails; `exercise`
                   has a non-empty https repo, tag and check; no checks only with an exercise; paths.json
                   `practices` lists every concept exactly once)
                   2 trace sources labelled; every agent-approval-gate verdict agrees with the words the site shows (win: more
                     passes; tie: same passes; loss: same passes and a higher cost)           3 quiz schema: pattern checks, scenarios, concept checks
                   4 requires/confused_with resolve to patterns; every pattern in exactly one path in
                     paths.json; every path unit is a pattern
                   5 every AAG unit has a patterns/<id> (evidence never drops silently)
                   6 catalogue.json: ids unique, status written|planned, written <-> patterns/<id> folder
                     both ways, valid reference
                   7 notes valid: every notes/*.md parses (title, ISO date, https refs), `related` ids are patterns,
                     checks pass the quiz schema, no `<id>.checks.json` without its `.md`
                   8 in-page anchors, u-<id>, c-<id> and n-<id> containers   9 no external resource loads
                     (also: one docs/p/<id>.html per pattern and none other, each with its reading copy (the hub link, whose `u-<id>` is in index.html), no external load, and no `<script>` unless its id is in `build.LESSON_PAGES`, where scripts must be local)
                   10 comparisons valid: each compare.py imports and has the six names, case ids unique; each results/<label>.json
                      has the schema, label = file stem, a non-empty `runs` list where each run has per_case ids = CASES ids in order and arm totals = per_case sums; prices.json entries are well formed and every result label has a price
                   11 leak check against $DENY over every file in the repo but .git/ and caches (mp4 not read;
                      a png passes only with no tEXt/zTXt/iTXt chunks, its pixels are not read)
                   12 explain: every pattern's walkthrough is at most 10 minutes; its learn prompt is at most 700 words,
                      has the title and every reference url, no `None`, no empty section
                   13 traces: each patterns/<id>/trace.json sits next to an example, `example_sha256` is current
                      ("trace stale: run make trace P=<id>"), stdout passes `expect`, only schema keys, `source` a
                      known trace source, `model` an adapter label, steps numbered 1..N, text <= 2000 characters and free of absolute paths, memory addresses and email addresses outside the example domains, `tokens` only non-negative integer `input`/`output`,
                      file <= 40 KB, all traces <= 600 KB; every example has a primary one ("missing, run make trace P=<id>"); each `trace-<label>.json` gets the same checks (messages name the file), label `[a-z0-9][a-z0-9-]*`, needs a primary, one run per `model`
                   patterns complete: every patterns/*/pattern.json has all fields, id equal to its folder,
                   >=1 reference (title, https url, kind paper|vendor|post|book, int year), `reviewed`, an optional boolean `capstone`, valid
                   checks and a `pitch` (prompt, >=2 rubric lines); `example`, when present, has a run command, an `expect` that compiles as a regex, and a file inside the folder, and an optional `trace_skip` list and `trace_from` name of a top-level function of the file
unittest + node    build, catalogue, notes, verify, harness, pattern examples and quiz logic
```

The leak check reads the deny list named by `DENY` (default
`~/.config/agentic-engineering/leak-words.txt`) and never stores its words here. It scans every file in the repo
except `.git/`, caches and `.mp4` video, since all of it is public; a `.png` is checked for text metadata chunks only. Without a deny list it prints `SKIPPED`; with `REQUIRE_DENY=1` a missing or empty list fails.
The CI workflow (`.github/workflows/verify.yml`: the same `make verify` with the list from the `LEAK_WORDS` secret and
`REQUIRE_DENY=1`) is disabled in the repository settings to save Actions minutes, so run
`make verify` locally before every merge; `gh workflow enable verify` turns it back on.

