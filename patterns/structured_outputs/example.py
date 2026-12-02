"""Structured outputs: ask for a fixed record, validate it in code, re-ask once with the exact errors.

    1. ask       the prompt states the schema; the model replies with one JSON object
    2. validate  code checks keys, types and the date format (no missing or extra keys)
    3. re-ask    on failure the model is shown the exact error list, once; a second failure raises

Native structured outputs (constrained decoding in the vendor API) make step 2 almost always pass, but the
code still owns the contract. `run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import re
import sys

SYSTEM = (
    "Extract an event record from the text. Reply with one JSON object and nothing else, with exactly these keys: "
    '"title" (string), "date" (string, YYYY-MM-DD), "seats" (integer), "online" (true or false).'
)
SCHEMA = {"title": str, "date": str, "seats": int, "online": bool}
DATE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
TEXT = (
    "Big news from the Riverside Makers Guild: our Soldering Basics workshop is on 14 March 2027. "
    "We can take 24 people in the workshop room, and it is in person only, so no livestream this time."
)


class GuardError(ValueError):
    """The model did not return a record that passes validation, even after one re-ask."""


def extract_json(text):
    """Return the first {...} object in text (fenced or surrounded by prose), or None."""
    start = text.find("{")
    while start != -1:
        try:
            value, _ = json.JSONDecoder().raw_decode(text[start:])
            return value if isinstance(value, dict) else None
        except json.JSONDecodeError:
            start = text.find("{", start + 1)
    return None


def validate(record):
    """Return a list of error strings; empty means the record matches SCHEMA."""
    if record is None:
        return ["reply contained no JSON object"]
    errors = [f"missing key: {key}" for key in SCHEMA if key not in record]
    errors += [f"unexpected key: {key}" for key in record if key not in SCHEMA]
    for key, kind in SCHEMA.items():
        value = record.get(key)
        # bool is a subclass of int in Python, so seats=true must be rejected by hand.
        wrong = not isinstance(value, kind) or (kind is int and isinstance(value, bool))
        if key in record and wrong:
            errors.append(f"{key} must be {kind.__name__}")
    if isinstance(record.get("date"), str) and not DATE.match(record["date"]):
        errors.append("date must look like YYYY-MM-DD")
    return errors


def run(complete, text):
    """Return the validated record. Re-ask once with the error list; raise GuardError on a second failure."""
    prompt = text
    for attempt in (1, 2):
        record = extract_json(complete(SYSTEM, prompt))
        errors = validate(record)
        if not errors:
            return record
        prompt = f"{text}\n\nYour previous reply was rejected:\n" + "\n".join(f"- {e}" for e in errors)
    raise GuardError("record still invalid after one re-ask: " + "; ".join(errors))


def _model_complete():
    """Adapt the repo's model layer (harness/model.py, or model.py beside this file) to complete()."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    from model import Request, model_from_env

    model = model_from_env()
    return lambda system, prompt: model.complete(Request(system=system, prompt=prompt)).text


if __name__ == "__main__":
    print(json.dumps(run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else TEXT), sort_keys=True))
