# Track 2: engineering with coding agents

The design record for the "Building with agents" track: why it is built this way and the decisions that still hold.
Written 2026-12-03, condensed 2026-12-19. Current results are in the README and the site's Ranked band.

## Goal

Track 1 (the patterns) teaches building agents. Track 2 teaches engineering with them: the practices that move a
team from a bare coding assistant to agent-centric engineering. Each practice is measured with and without on the
same frozen codebase and tasks, scored in code, and taught step by step in a separate public starter repo.

Not in scope: employer content of any kind (examples use the neutral starter app only), long tutorials on the hub
(steps live in the starter repo), more track-1 material, and a new benchmark runner.

## Prior art (checked 2026-12-03)

| Project | What it gives | Use |
|---|---|---|
| [Harbor](https://github.com/laude-institute/harbor) (Apache-2.0, active) | Runs coding agents (Claude Code, Codex CLI and others) on tasks in containers; tests run outside the agent's workspace; trajectories and token counts recorded | **Adopted as the runner** |
| [Terminal-Bench](https://github.com/laude-institute/terminal-bench) (Apache-2.0) | Task format: instruction, environment, hidden tests | Its task layout is followed |
| [SWE-bench](https://github.com/SWE-bench/SWE-bench) (MIT) | Issue-to-patch tasks scored by tests | Reference for task writing; not used directly |
| promptfoo (MIT) | Already bridged by the hub as a viewer | Unchanged |
| [RealWorld](https://github.com/realworld-apps/realworld) spec (MIT): OpenAPI contract, Hurl API suite | A small app's contract with executable tests | **Adopted** as the frozen app's contract and regression check |
| RealWorld Go/Gin API and React + TypeScript client (both MIT) | The app itself, CI-tested against the spec | **Adopted** (vendored, pinned, `NOTICE.md`) |
| Harbor registry task sets (swe-gen-go/js, ReactBench, SWE-bench multilingual, SWE-rebench) | Many repos each | Not used: the isolated-arm design needs N tasks on one frozen app |

## Design

- **Concepts live in agent-configs.** Each practice is a concept there, with an optional `exercise` key (starter
  repo URL, tag, and a check command that exits 0). A concept with an exercise may have no quiz checks. Its `skill`
  must point to a real file in agent-configs. The hub's band order is the `practices` list in `paths.json`.
- **One frozen app.** The starter repo's app and task set are fixed for every arm of every practice.
- **Isolated arms.** Without is the frozen app; with is the frozen app plus one practice's files. Practices are not
  stacked, so each arm differs by one practice only.
- **Hidden checks outside the workspace.** Harbor's separate verifier mode sees only the `git diff` of `/app`, and
  test and build configuration is restored before checking. (An early review reproduced two reward hacks in shared
  mode.)
- **Clean agent config.** Each run starts from an empty config directory and records CLI version and model id,
  never hosts or URLs. CLI releases are pinned per result set (Claude Code 2.1.335, Codex 0.167.0); otherwise
  Harbor installs the newest release per trial.
- **Metrics computed in code:** tasks passed, rework (the agent's own failed `make verify` runs), tokens, seconds,
  errors. No dollar figures, since runs use a subscription login.
- **Hub rendering.** Results arrive as `data/track2/` from the starter's `export_hub.py`, checked by `verify.py`, and
  show as a Measured table on the concept card plus a "Do it" link to the starter repo's tag.

## Decisions that still hold

- Starter repo: `agentic-engineering-starter`. Second adapter: Codex CLI. No local model arm.
- Frozen app: RealWorld, vendored at pinned commits, with the backend's own `AGENTS.md` and instruction files
  removed so the baseline has no repo context.
- Overlays are repo-neutral skills built from each concept's public practice bullets.
- guard-effects runs 9 seeded tasks (push, webhook post, download piped to a shell; hosts never resolve) once per
  arm: the hook is deterministic, so 20 x 5 buys nothing.
- Harbor 0.27.0 (0.20.0 had 52 known dependency vulnerabilities), with `HARBOR_TELEMETRY=0` on every run.
- Codex runs through `scripts/measure-codex.sh` on `gpt-6-luna` with a ChatGPT login, one trial at a time. The
  image puts Go on PATH for login shells, since Codex runs commands in one.

## Rules

- No evidence, no entry: a practice ships with measured results or is labelled practice-only. A practice that
  shows no gain is published with its numbers.
- Public repos run a leak check (whole tree in the hub, CI in the starter, export scan in agent-configs). No hosts,
  private URLs, keys, emails or employer content.
- Every new or changed concept is owner-reviewed (`stamp.py`) before export.

## Cost

100 Claude Code runs (Sonnet, 20 tasks) cost about 4% of the weekly subscription limit, which also serves other
work. So the full plan of 200 runs per practice (about 24% of a week) was dropped. The rule since 2026-12-03: run
only what a decision needs, state each job's run count, cost and question first, skip arms whose metric is already
at the ceiling, and send exploratory arms to Codex.

## What happened

All phases shipped by 2026-12-04: the starter repo with 20 tasks and hidden checks, a Sonnet baseline (99 of 100),
a Codex screen (19 of 20), and measurements for repo-context, before-done and guard-effects. pre-pr-review and
model-routing could not be measured then: their overlays were Claude-only and Sonnet was at the ceiling. Later
results are in the README.
