"""A bounded computer-use loop over a simulated form and text accessibility tree."""
import json
import os
import re
import sys

OPTIONS = ("Starter", "Team", "Enterprise")


class ActionError(ValueError):
    """The requested action is invalid for the current screen."""


def parse_action(raw):
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        raise ActionError("expected a JSON action")
    try:
        action = json.loads(match.group(0))
    except json.JSONDecodeError as err:
        raise ActionError("invalid JSON action") from err
    if not isinstance(action, dict) or action.get("action") not in ("click", "type", "select", "done"):
        raise ActionError("unknown action")
    required = {"action", "target"} | ({"text"} if action["action"] in ("type", "select") else set())
    if set(action) != required or not isinstance(action["target"], str):
        raise ActionError("invalid action fields")
    if action["action"] in ("type", "select") and not isinstance(action["text"], str):
        raise ActionError("action text must be a string")
    return action


def screen(state, error=""):
    return ("- name field [name] value=" + json.dumps(state["name"]) + "\n"
            "- plan dropdown [plan] options=Starter, Team, Enterprise selected=" + state["plan"] + "\n"
            "- button [submit] Submit; submitted=" + str(state["submitted"]).lower() + "\n"
            + ("Error: " + error + "\n" if error else ""))


def apply_action(state, action):
    target = action["target"]
    if target not in ("name", "plan", "submit"):
        raise ActionError("unknown target")
    kind = action["action"]
    if kind == "type":
        if target != "name":
            raise ActionError("type requires the name field")
        if not action["text"].strip():
            raise ActionError("typed text must be non-empty")
        state["name"] = action["text"].strip()
    elif kind == "select":
        if target != "plan":
            raise ActionError("select requires the plan dropdown")
        if action.get("text") not in OPTIONS:
            raise ActionError("option is not in the dropdown")
        state["plan"] = action["text"]
    elif kind == "click":
        if target != "submit":
            raise ActionError("click requires the Submit button")
        if not state["name"] or not state["plan"]:
            raise ActionError("complete the form before submitting")
        state["submitted"] = True
    elif kind == "done":
        if target != "submit" or not state["submitted"]:
            raise ActionError("done requires a submitted form")
    return state


def run(complete, name="Ada Park", plan="Team", max_steps=10):
    state = {"name": "", "plan": "", "submitted": False}
    observation = screen(state)
    system = ("You operate a form through its accessibility tree. Goal: register the name " + json.dumps(name)
              + " on the " + plan + " plan, then submit. Reply with one JSON action per turn: "
              '{"action":"type","target":"name","text":"..."}, {"action":"select","target":"plan","text":"..."}, '
              '{"action":"click","target":"submit"} or, once the screen shows submitted=true, '
              '{"action":"done","target":"submit"}. Each turn you see only the current screen: do the next step '
              "that is not yet reflected on it, and never repeat a field that already shows its goal value. "
              "Only use ids shown in the tree. Reply with JSON only.")
    for _ in range(min(max_steps, 10)):
        raw = complete(system, observation)
        try:
            action = parse_action(raw)
            apply_action(state, action)
            if action["action"] == "done":
                break
            observation = screen(state)
        except ActionError as err:
            observation = screen(state, str(err))
    else:
        raise ActionError("step limit reached before done")
    if not state["submitted"] or (state["name"], state["plan"]) != (name, plan):
        raise ActionError("form was not submitted with the requested name and plan")
    return state


def _model_complete():
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    from model import Request, model_from_env
    model = model_from_env()
    return lambda system, prompt: model.complete(Request(system=system, prompt=prompt)).text


if __name__ == "__main__":
    state = run(_model_complete())
    print("name=" + state["name"])
    print("plan=" + state["plan"])
    print("submitted=" + str(state["submitted"]).lower())
