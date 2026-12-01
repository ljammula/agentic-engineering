# Agentic engineering, measured

A static learning page: refresh agentic-engineering concepts with a self-quiz, and see
measured evidence for each pattern. Phase 1 covers 22 agent design patterns exported from
[agent-approval-gate](https://github.com/ljammula/agent-approval-gate); code paths link to the exported commit.

Open `docs/index.html` directly (works from `file://`) or serve `docs/` with GitHub Pages.

## Refresh the content

```text
make sync   # runs `make -C $(AAG) learn-export OUT=data/aag VIDEO=$(VIDEO)`, then build
make build  # rebuild docs/ from data/aag and src/
```

`AAG` defaults to `../agent-approval-gate`; `VIDEO` to `$(AAG)-notes/release/aag-v2.mp4`. `data/aag/` is generated; never edit it by hand.

## Layout

| Path | Role |
|------|------|
| `data/aag/` | `bundle.json`, `manifest.json` (commit, sha256, unit count, video) and `video/` (demo mp4, captions) from the export |
| `src/page.html` | page template; build fills the hero, ledger, cards, unit containers, Recorded runs band and data |
| `src/app.js` | DOM rendering and events, including the without/with run traces per pattern |
| `src/quiz.js` | pure quiz logic (seeded shuffle, deck, filter, grade, score); ES module, tested under node |
| `src/review.js` | pure spaced-repetition logic (Leitner boxes, due queue, stats, progress file parse); ES module, tested under node |
| `src/style.css` | styles; system fonts, light and dark, reduced motion |
| `build.py` | writes `docs/`; `--check` exits 1 naming stale files |
| `verify.py` | data and site checks |
| `tests/`, `src/*.test.js` | unittest for build and verify; `node --test src/*.test.js` for quiz logic |
| `docs/` | generated site (committed), including `video/aag-demo.mp4` and `video/captions.vtt` |

Build turns `src/quiz.js` and `src/review.js` into classic scripts exposing `window.Quiz` and `window.Review`, because browsers
block ES modules on `file://`. Each pattern with traces shows them side by side (without, with), labelled by source (`trace_sources`: scripted, recorded, live, illustrative); illustrative traces are hand-written and drawn dashed. The Recorded runs band plays the captioned demo video.

## Checks (`make verify`)

```text
build.py --check   docs/ matches a fresh build
verify.py          1 manifest sha256, unit count, video and captions sha256 and bytes
                   2 trace sources labelled           3 quiz schema (one correct, a why on every option)
                   4 references and path membership   5 in-page anchors and u-<id> containers
                   6 no external resource loads       7 leak check against $DENY (skipped if absent;
                                                        mp4 not read, captions scanned)
unittest + node    build, verify and quiz logic
```

The leak check reads the deny list named by `DENY` (default
`../agent-approval-gate-notes/leak-words.txt`) and never stores its words here.
CI runs the same `make verify` (`.github/workflows/verify.yml`).
