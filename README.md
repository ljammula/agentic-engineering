# Agentic engineering, measured

A static learning page: refresh agentic-engineering concepts with a self-quiz, and see
measured evidence for each pattern. It covers 22 agent design patterns. This repo owns every pattern (concept, paths,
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
| `patterns/<id>/` | one folder per pattern: `pattern.json` (concept, references, checks, reviewed; `example` optional: `file`, `run`, `expect`), and for patterns with an example `example.py` (stdlib only, takes `complete(system, prompt)`) and `test_example.py` |
| `templates/pattern/` | the skeleton `make new` copies (`pattern.json`, `example.py`, `test_example.py`, `__init__.py`); not a pattern, never built or verified |
| `new_pattern.py` | `make new`: creates `patterns/<id>/`, flips `<id>` to `written` in `catalogue.json` (or adds it with an empty reference); refuses an existing or non-`[a-z][a-z0-9_]*` id |
| `live.py` | `make live`: runs each `example.py` and matches stdout to `example.expect`; the subprocess call sits behind a runner interface |
| `harness/model.py` | the model interface every example runs on: `Request`, `Reply`, `ScriptedModel`, `ClaudeCli`, `CodexCli`, `OpenAiCompatible`, `model_from_env` |
| `notes.py` | `load_notes` reads `notes/*.md` (and `<id>.checks.json`) into note dicts, newest first; a bad file raises `ValueError` naming it |
| `notes/` | one lesson per `<id>.md` plus optional `<id>.checks.json`; rendered as the Notes band |
| `catalogue.py` | `load_entries` reads `patterns/*/pattern.json` into Entries in `paths.json` order and attaches the AAG unit of the same id as `evidence` (`None` when there is none; an AAG unit with no pattern is ignored); `load_practices` reads `data/configs/`; `load_catalogue` reads `catalogue.json` |
| `src/page.html` | page template; build fills the hero, ledger, cards, unit containers, Recorded runs band, Building with agents band (only with concepts) and data |
| `src/app.js` | DOM rendering and events (each unit shows its `summary` under the title and `use_when` before Not for), including the without/with run traces per pattern and the inline questions under each concept |
| `src/quiz.js` | pure quiz logic (seeded shuffle, deck, filter, grade, score); ES module, tested under node |
| `src/review.js` | pure spaced-repetition logic (Leitner boxes, due queue, stats, progress file parse); ES module, tested under node |
| `src/style.css` | styles; system fonts, light and dark, reduced motion |
| `build.py` | writes `docs/`; `--check` exits 1 naming stale files |
| `verify.py` | data and site checks |
| `tests/`, `src/*.test.js` | unittest for build, catalogue, verify, `new_pattern.py` and `live.py` (pattern tests run with `python3 -m unittest discover -s patterns -t .`); `node --test src/*.test.js` for quiz logic |
| `docs/` | generated site (committed), including `video/aag-demo.mp4` and `video/captions.vtt` |

Build turns `src/quiz.js` and `src/review.js` into classic scripts exposing `window.Quiz` and `window.Review`, because browsers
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
                   10 leak check against $DENY over every file in the repo but .git/ and caches (mp4 not read)
                   patterns complete: every patterns/*/pattern.json has all fields, id equal to its folder,
                   >=1 reference (title, https url, kind paper|vendor|post|book, int year), `reviewed`, valid
                   checks; `example`, when present, has a run command, an `expect` that compiles as a regex, and a file inside the folder
unittest + node    build, catalogue, notes, verify, harness, pattern examples and quiz logic
```

The leak check reads the deny list named by `DENY` (default
`~/.config/agentic-engineering/leak-words.txt`) and never stores its words here. It scans every file in the repo
except `.git/`, caches and `.mp4` video, since all of it is public. Without a deny list it prints `SKIPPED`; with `REQUIRE_DENY=1` a missing or empty list fails.
CI runs the same `make verify` (`.github/workflows/verify.yml`) with the list from the `LEAK_WORDS` secret and
`REQUIRE_DENY=1`; only fork pull requests, which get no secrets, skip it with a warning.

## Licence

Apache-2.0 (`LICENSE`). `harness/model.py` is a rewrite of the model port in agent-approval-gate (Apache-2.0).
