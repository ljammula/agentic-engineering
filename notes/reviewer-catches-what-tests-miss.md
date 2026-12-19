---
title: A pre-PR reviewer catches the second broken place, where the tests don't
date: 2026-12-19
related: reflection, evaluation
ref: agentic-engineering-starter | https://github.com/ljammula/agentic-engineering-starter
---
Measured on the whole change, pre-pr-review could show nothing: the bare agent passed all 40 runs of the review tasks on Sonnet and Haiku. So the reviewer was tested on its own. Each case was a correct fix with one of two broken places left unfixed, such as the delete path left open while edit was fixed. The reviewer got the task's instruction and nothing else, on Opus 5.5, one run per case.

- It named the missed place in 10 of 10 cases.
- In 4 of those, the app's own Go tests also failed, so the author's `make verify` would have caught the miss for free.
- In the other 6 the tests stayed green, and only the review found the miss.
- On 4 correct fixes it raised no false alarm. One of those reviews found a real gap that the hidden checks miss.
- Each review cost about 156k tokens and 36 seconds, mostly the prompt a fresh reviewer carries.

Adopt it where the tests don't cover the code next to your change: a second handler, a second query, a second field. Where they do, run the tests first; they are cheaper. Limits: one run per case, one reviewer model, and one kind of miss.
