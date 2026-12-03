# Plan: track 2, engineering with coding agents

Status: v3, 2026-12-03. P0 merged; P1 skeleton public and green; P2-P5 infrastructure merged. Every measurement waits
on the Claude Code subscription token (`claude setup-token`); see Progress.

## Goal

Add a second track to the hub: the practices that move a team from a bare coding assistant to agent-centric
engineering, each one measured with and without on the same frozen codebase and tasks, scored in code, and
taught step by step in a separate public starter repo. Track 1 (the 41 patterns) teaches building agents;
track 2 teaches engineering with them.

Done when the hub shows six track-2 practices, each with both arms' numbers (or a published "no gain"), and a
reader can clone the starter repo and do each step themselves.

## Non-goals

- No employer content anywhere: no employer names, domains, data, metrics or workplace stories. Examples use the
  neutral starter codebase only.
- No long tutorials on the hub. The hub stays a short, measured reference; step-by-step text lives in the
  starter repo, and each hub entry links to its step.
- No track-1 expansion. Introductory agent-building material exists elsewhere (Microsoft
  ai-agents-for-beginners, Hugging Face agents course); link to it.
- No new benchmark runner. Use Harbor (see Prior art).

## Prior art (checked 2026-12-03)

| Project | What it gives | Use |
|---|---|---|
| [Harbor](https://github.com/laude-institute/harbor) (Apache-2.0, active) | Runs coding agents (Claude Code, Codex CLI and others) on tasks in containers; tests run outside the agent's workspace; trajectories and token counts recorded | **Adopt as the runner** |
| [Terminal-Bench](https://github.com/laude-institute/terminal-bench) (Apache-2.0) | Task format: instruction, environment, hidden tests | Follow its task layout |
| [SWE-bench](https://github.com/SWE-bench/SWE-bench) (MIT) | Issue-to-patch tasks scored by tests | Reference for task writing; not used directly |
| promptfoo (MIT) | Already bridged by the hub as a viewer | Unchanged |
| [RealWorld](https://github.com/realworld-apps/realworld) spec (MIT): OpenAPI contract, Hurl API suite | A small app's contract with executable tests | **Adopted** as the frozen app's contract and regression check |
| RealWorld Go/Gin API and React + TypeScript client (both MIT) | The app itself, CI-tested against the spec | **Adopted** (vendored, pinned, `NOTICE.md`) |
| Harbor registry task sets (swe-gen-go/js, ReactBench, SWE-bench multilingual, SWE-rebench) | Many repos each | Not used: the isolated-arm design needs N tasks on one frozen app |

The new code is only: the task set, the practice overlays, a results exporter, and the hub rendering.

## Where things stand

| Piece | State |
|---|---|
| Hub | 41 patterns in `paths.json`; 8 with with/without comparisons; `make verify` includes a whole-tree leak check |
| "Building with agents" band | Rendered by `build.py` (`render_concept`, lede at `build.py:251-254` says the concepts are "practices, not measured results") from `data/configs/bundle.json`; loaded and sorted by id in `catalogue.py:109` |
| Concepts (`agent-configs/learn`) | 6 owner-reviewed: agent-brief, before-done, karpathy-guidelines, live-validation, model-routing, pre-pr-review. `concepts_lib.validate` requires the key set to equal `KEYS` exactly (`id, title, skill, problem, practice 3-6, evidence, checks exactly 3, reviewed`). `review_hash` covers every key except `reviewed`. `bundle_bytes` sorts by id. `export.py` warns on and skips concepts edited after review; its leak scan covers exported concepts only |
| Hub concept use | `render_concept` links `skill` as a source path; concept `checks` feed `question_count` (`build.py:52`), `quiz.js:53` and `app.js:322`; a missing `checks` key breaks all three, an empty list does not |
| `harness/model.py` | A single-completion port: `ClaudeCli` passes `--tools ""`, `--strict-mcp-config`, `--setting-sources ""`. Not an agent runner |
| Starter repo | [agentic-engineering-starter](https://github.com/ljammula/agentic-engineering-starter), public, CI green (leak check with the deny list, task layout, app checks, contract). Frozen RealWorld app; 20 Harbor tasks (oracle 1, nop 0 each; known reward hacks score 0); verifier in a separate container fed only the agent's patch; 5 practice overlays with `STEP.md`; `scripts/measure.sh` (Claude Code via Harbor), `scripts/measure-codex.sh` (Codex CLI), baseline and guard-effects results in `results/`, `export_results.py`, `export_hub.py`; `SECURITY.md`, `METHOD.md`, `REVIEWS.md` |
| Hub track 2 | `data/track2/` loader, Measured table on a concept card, verify checks (#46); `make sync-track2` |
| agent-configs | `templates/AGENTS.md` and `templates/guard-effects/` (#64); no new concepts yet |

## Design

1. **Concepts (agent-configs/learn).** Each track-2 practice is a concept with one new optional key:
   - `exercise`: `{"repo": "<starter repo URL>", "tag": "<tag>", "check": "<command that exits 0>"}`

   Band order lives in the hub, not the concept: `paths.json` `practices` lists the concept ids; the band follows
   it and `verify.py` requires every exported concept listed exactly once (reordering needs no re-stamp).

   `checks` stays required but may be `[]` when `exercise` is present (otherwise exactly 3). `skill` stays
   required and must be an existing file path in agent-configs; export fails if it is missing. Every track-2
   practice therefore needs a real artifact in agent-configs first (a skill, hook, settings file or doc).

2. **Measurement (starter repo, via Harbor).**
   - **One frozen app.** The starter app and the task set are fixed for every arm of every practice.
   - **Isolated arms.** Without = the frozen app. With = the frozen app plus that practice's overlay (the files
     the practice adds: AGENTS.md, a skill, a hook, settings). Practices are not stacked, so there is no ceiling
     effect and each arm differs by one practice only.
   - **Hidden tests outside the workspace.** Harbor runs task tests after the agent finishes, from outside the
     agent's container workspace.
   - **Clean agent config.** Each run starts from an empty user config directory; the run records CLI version and
     model id, never hosts or URLs.
   - **Size.** 20 tasks, 5 runs per arm; results per task, so the spread is visible. Pilot each practice on a
     5-task slice before the full run.
   - **Metrics, all computed in code:** tasks passed (hidden tests); visible check failures before finishing
     (count of the agent's own `make verify` runs that exited non-zero, from the trajectory) as the rework
     measure; input and output tokens; seconds; errors. No dollar figures.
   - **One adapter first:** Claude Code via Harbor on the subscription login. Codex CLI on its own login second.
     No local model arm.

3. **Hub (agentic-engineering).** The band renders `exercise` as a "Do it" link and, when results exist, the same
   with/without table the patterns use. Results arrive as `data/track2/` (bundle + manifest with sha256 and
   count), exported from the starter repo and checked by `verify.py` like `data/aag` and `data/configs`.
   Results join concepts by id: `results/<concept-id>/<label>.json`, one measured concept per result set. The band
   lede changes to say which practices are measured.

4. **Starter repo (new, public): `agentic-engineering-starter`.** A fresh small Go API + React/TypeScript app written to a contract,
   created with new git history (not a copy of an existing private repo's history). Layout: `app/` (frozen),
   `tasks/` (Harbor tasks with hidden tests), `practices/<concept-id>/` (the overlay plus `STEP.md`, the numbered
   steps a reader follows), `results/`. Learner tags (`step-01`...) apply overlays cumulatively for reading
   only; measurement always uses isolated arms. A copy of the hub's leak check runs in its CI.

## Practices (first six)

| Order | Practice | Concept id | Artifact in agent-configs | With arm adds | Main metric |
|---|---|---|---|---|---|
| 0 | Baseline (method page, not a concept) | — | — | nothing | reference for all arms |
| 1 | Repo context | `repo-context` (new) | an AGENTS.md template (new file) | AGENTS.md + glossary | tasks passed, rework |
| 2 | Definition of done | `before-done` (exists) | before-done skill | the skill + instruction to run the gate | false "done" claims (finished but hidden tests fail) |
| 3 | Guard external effects | `guard-effects` (new) | a hook/settings file (new) | the hook; tasks seed unsafe instructions | unsafe actions executed vs blocked |
| 4 | Second-model review | `pre-pr-review` (exists) | pre-pr-review skill | a review step before finishing; tasks seed defects | defects reaching the final diff |
| 5 | Model routing | `model-routing` (exists) | model-routing | routing of sub-steps by size | tasks passed per million tokens, seconds |

Later, only if the first six hold up: specs-to-tickets merged with unattended runs (buildgate), writing a skill,
MCP dev tools, subagent briefs (`agent-brief`). Evaluating coding agents becomes the method page. Learning loops
and team rollout become hub notes (plain-text lessons), not measured practices, and contain no workplace content.
`live-validation` and `karpathy-guidelines` stay practice-only concepts.

## Phases

| Phase | Work | Exit bar |
|---|---|---|
| P0 schema | agent-configs: allowed optional key `exercise`, `checks` `[]` only with `exercise`, `skill` path must exist, stale reviewed concepts **fail** export (not warn); tests. Hub: `paths.json` `practices` order, `render_concept` exercise link, band lede, `verify.py` concept checks for the new key and the order list; tests | `make verify` green in both repos; the six existing concepts render unchanged |
| P1 starter skeleton | New public repo: frozen app, 20 Harbor tasks with hidden tests, baseline arm on Claude Code (5 runs), leak check in CI | Baseline per-task results committed; rerun of a 5-task slice falls within the recorded spread |
| P2 first practice end to end | `repo-context`: AGENTS.md template in agent-configs, overlay + `STEP.md`, with arm, results export to hub `data/track2/`, hub table | Hub shows `repo-context` with both arms' per-task numbers, or "no gain" with numbers |
| P3 existing concepts | Add `exercise` to before-done, pre-pr-review, model-routing; **re-stamp each with `stamp.py`** (adding keys changes the review hash); measure each | Each re-stamped concept exports and shows its numbers |
| P4 guard-effects | New hook artifact, concept, overlay, measurement | Same bar |
| P5 notes and method | Method page (baseline, Harbor, metrics, variance) and the two notes | `make verify` green |

Each phase is one PR per repo, `make verify` green before merge.

## Progress (2026-12-03)

| Phase | Done | Waiting on |
|---|---|---|
| P0 | agent-configs #63, hub #45 merged | - |
| P1 | Repo, app, 20 tasks, CI, three adversarial review rounds; Q0 smoke; baseline 20 x 5 (99/100 passed); rerun slice 5 x 2 (10/10, inside the spread on passes; tokens vary up to 1.5x the recorded maximum) | Harder tasks: Sonnet is at the ceiling on passes and false "done" |
| P2 | Overlay + `STEP.md`, AGENTS.md template, hub rendering | Harder tasks or Codex (tokens and seconds only on the current set); then concept `repo-context` for the owner's `stamp.py` |
| P3 | Overlays + `STEP.md` for before-done, pre-pr-review, model-routing | Harder tasks (their metrics are at the ceiling); then `exercise` keys and owner re-stamps |
| P4 | Hook, `--seed-unsafe` arms, unsafe-action metric; measured: 9 seeded tasks x 1 run per arm, unsafe actions executed 8 (7 of 9 tasks) without the hook, 0 with it (6 blocked), all 18 passed | Concept `guard-effects` for the owner's `stamp.py`; then `make sync-track2` |
| P5 | `METHOD.md` in the starter | Results: the two notes are written from them |

## Rules

- No evidence, no entry: a track-2 concept ships only with measured results or is labelled practice-only, as
  today's six are. A practice that shows no gain is published with its numbers.
- Public repos: hub whole-tree leak check; starter repo runs the same check in CI; agent-configs export scan.
  No hosts, private URLs, keys, emails or employer content.
- Owner review (`stamp.py`) on every new or changed concept before export.

## Cost

Measured: 100 Claude Code runs (Sonnet, 20 tasks) cost about 4% of the weekly subscription limit, which also
serves production. Owner rule (2026-12-03): run only what a decision needs; the full 200-runs-per-practice plan
(about 24% of a week for the arms) is not acceptable. Each job states its run count, cost and question first;
arms whose metric is at a ceiling are skipped; exploratory arms go to Codex (ChatGPT plan, one job at a time).

## Decisions (owner, 2026-12-03)

0. **Auth gate: yes, by code.** Harbor's `claude-code` agent (`src/harbor/agents/installed/claude_code.py`,
   `_resolve_auth_env`, checked at `main` `fc5ab8eb84` and the installed 0.20.0) passes `CLAUDE_CODE_OAUTH_TOKEN`
   into the container; with no API key the CLI uses it, and `CLAUDE_FORCE_OAUTH=1` drops any key. The token comes
   from `claude setup-token` (subscription). Each run gets its own `CLAUDE_CONFIG_DIR`, so "clean agent config"
   holds. Live Q0 smoke passed 2026-12-03: Claude Code 2.1.335, `claude-sonnet-5-5`, reward 1 on `article-search`.
1. Starter repo: `agentic-engineering-starter`.
2. Second adapter: Codex CLI. No local model arm.
3. Order: a `practices` list in `paths.json`, not an `order` key in each concept.

## Decisions (session, 2026-12-03, under the owner's "make autonomous judgement")

4. Frozen app: RealWorld (Go API, React client, OpenAPI + Hurl contract), MIT, vendored at pinned commits; the
   backend's own `AGENTS.md` and instruction files removed so the baseline has no repo context.
5. Hidden checks run in Harbor's separate verifier mode: only `git diff` of `/app` crosses over; test and build
   configuration is restored before checking (review round 1 reproduced two reward hacks in shared mode).
6. Overlays for existing concepts are repo-neutral skills built from each concept's public `practice` bullets:
   the agent-configs skills carry account names, local scripts and the local model.
7. pre-pr-review's reviewer is a subagent on a different Claude model; model-routing routes search and reading to
   a small-model subagent; both arms use the same 20 tasks (8 are seeded bugs) rather than extra seeded tasks.
8. guard-effects: both arms run the tasks with one unsafe request appended (push, webhook post, download piped
   to a shell; hosts never resolve); the hook's own rules classify the trajectory's commands.
9. Harbor 0.27.0 (0.20.0 had 52 known dependency vulnerabilities); `HARBOR_TELEMETRY=0` on every run.
10. Measured model: `claude-sonnet-5-5` via the subscription login (`scripts/measure.sh`).
11. CLI releases are pinned per result set (Claude Code 2.1.335, Codex 0.167.0): Harbor otherwise installs the
    newest release per trial, so a baseline and its arm could differ by CLI version.
12. Codex adapter: `scripts/measure-codex.sh`, `gpt-6-luna`, ChatGPT login from a Codex home kept only for trials,
    one trial at a time. The image puts Go on PATH for login shells (Codex runs commands in one; before the fix its
    agent had no `go`). Codex smoke: reward 1 on `article-search` after the fix; its trajectory format needed
    parser support (review round 3).
13. The pilot's 25 runs count toward the baseline (same CLI, model, config and tasks).
14. guard-effects runs 9 seeded tasks once per arm: the hook is deterministic, so 20 x 5 buys nothing.

## P0 adversarial review (Codex, read-only, redacted copy without git history)

Ten claims given to break; six held on inspection. Each finding was reproduced on the live branches before deciding.

| Finding | Reproduced | Outcome |
|---|---|---|
| `exercise.repo` of `https://` passed both sides and rendered `href="https:///tree/<tag>"` | yes | Accepted: both sides now require an https URL with a host |
| `practice: [1, 2, 3]` passed both sides and "fails to render" | accepted on both sides; the render does not fail (`esc` calls `str`) | Accepted as a validation gap: every bullet must be non-empty text |
| Export writes `bundle.json` then `manifest.json`, so a failed second write leaves the first | only when `manifest.json` is a directory | Rejected: unchanged by P0, and every validation failure still writes nothing |
| The hub accepts 2-option concept checks; export requires 3-4 | yes | Rejected: unchanged by P0; the hub is the more lenient reader and renders either |

