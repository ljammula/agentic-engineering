"""The timed "Explain it in 10 minutes" walkthrough and the "Learn more with an LLM" prompt for one Entry."""
WPM = 130
BUDGET_MINUTES = 10
PROMPT_MAX_WORDS = 700
EXAMPLE_MINUTES = 3
RESULT_MINUTES = 1
CHECK_MINUTES = 0.75
PITCH_MINUTES = 1

TUTOR_INSTRUCTION = (
    "You are a tutor. Teach me the agent design pattern below. First ask my level and what I build. "
    "Then teach in short steps, and after each step ask me one question to check I understood. "
    "Ground your claims in the references listed and say when you are unsure or going beyond them. "
    "Finish by having me explain the pattern in 60 seconds."
)
HEADINGS = ("Flow:", "Easily confused with:", "By the end the learner should be able to:", "References:")
SCENARIO_NOTE = "Note: the problem text uses this site's example scenario; my own setting may differ."


def _words(text):
    return len(str(text or "").split())


def _scenario_text(entry):
    scenario = (entry.get("evidence") or {}).get("scenario")
    return scenario.get("text") if isinstance(scenario, dict) else None


def _confused_text(entry):
    return [c.get("difference") for c in entry.get("confused_with") or []]


def _group_words(entry):
    """Spoken words for steps a (problem), b (flow), c (cost and boundaries)."""
    problem = [entry.get("summary"), entry.get("problem"), _scenario_text(entry)]
    flow = entry.get("flow") or []
    rest = [entry.get("cost"), entry.get("use_when"), entry.get("not_for"), *_confused_text(entry)]
    return [sum(_words(t) for t in group) for group in (problem, flow, rest)]


def spoken_words(entry):
    return sum(_group_words(entry))


def _half_minutes(minutes):
    return round(minutes * 2) / 2


def _has_result(entry):
    evidence = entry.get("evidence") or {}
    comparison = entry.get("comparison") or {}
    return bool(evidence.get("result") or comparison.get("results"))


def walkthrough(entry):
    """The ordered steps, each {"title", "minutes"}, in the lesson's order (src/app.js renderUnit); a step for an absent
    section is left out."""
    titles = ("Read the problem and the summary", "Follow the flow", "Weigh cost, use when, not for and what it is confused with")
    problem, flow, weigh = [(t, w / WPM) for t, w in zip(titles, _group_words(entry))]
    steps = [problem, flow]
    if entry.get("checks"):
        steps.append(("Check yourself", CHECK_MINUTES * len(entry["checks"])))
    if _has_result(entry):
        steps.append(("Read the measured result and the with-and-without comparison", RESULT_MINUTES))
    steps.append(weigh)
    if entry.get("pitch"):
        steps.append(("Explain it in 60 seconds", PITCH_MINUTES))
    if entry.get("example"):
        steps.append(("Walk the key part of the example", EXAMPLE_MINUTES))
    return [{"title": t, "minutes": max(0.5, _half_minutes(m))} for t, m in steps]


def explain_minutes(entry):
    return sum(step["minutes"] for step in walkthrough(entry))


def _line(label, value):
    return f"{label}: {value}" if value else None


def _reference_line(ref):
    return f'- {ref["title"]} ({ref["kind"]}, {ref["year"]}): {ref["url"]}'


def _fact_lines(entry):
    confused = [f'- {c["id"]}: {c["difference"]}' for c in entry.get("confused_with") or []]
    aliases = ", ".join(entry.get("aliases") or [])
    return [
        f'Pattern: {entry["title"]}', f'Canonical name: {entry["canonical"]}', _line("Also called", aliases),
        f'Summary: {entry["summary"]}', f'Problem: {entry["problem"]}',
        HEADINGS[0], *entry["flow"],
        f'Cost: {entry["cost"]}', _line("Use it when", entry.get("use_when")), f'Not for: {entry["not_for"]}',
        HEADINGS[1] if confused else None, *confused,
    ]


def _goal_lines(entry):
    rubric = (entry.get("pitch") or {}).get("rubric") or []
    return [HEADINGS[2], *[f"- {r}" for r in rubric]] if rubric else []


def learn_prompt(entry):
    """A deterministic tutoring prompt built from the entry's facts and references."""
    lines = [TUTOR_INSTRUCTION, SCENARIO_NOTE, "", *_fact_lines(entry), "", *_goal_lines(entry)]
    refs = [_reference_line(r) for r in entry.get("references") or []]
    lines += ["", HEADINGS[3], *refs] if refs else []
    return "\n".join(line for line in lines if line is not None).strip()


def explain_fields(entry):
    """What catalogue adds to an Entry."""
    return {"explain": {"minutes": explain_minutes(entry), "steps": walkthrough(entry)}, "learn_prompt": learn_prompt(entry)}
