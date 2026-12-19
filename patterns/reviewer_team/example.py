"""Team of reviewers: several read-only reviewers check one change at once, each for one thing only.

    1. fan out  every reviewer gets the same change and one role (security, accessibility, correctness); it gets
                text to read and no way to edit, so a reviewer can report a problem but never "fix" it
    2. filter   code keeps findings with a known severity and a confidence of at least MIN_CONFIDENCE
    3. verdict  code merges the findings, tagged with the role that found them; any high finding blocks

One reviewer told to check everything spreads thin; a single focus per reviewer is what this buys.
`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

MIN_CONFIDENCE = 80
SEVERITIES = ("high", "medium", "low")
ROLES = {
    "security": "injection, secrets, authentication and data exposure",
    "accessibility": "labels, keyboard use, contrast and screen-reader text",
    "correctness": "logic errors, edge cases and broken behaviour",
}
SYSTEM = (
    "You review a change for {focus} only. Ignore every other kind of problem: other reviewers cover them. "
    "You cannot edit anything; report findings only. Reply with JSON only: {{\"findings\": [{{\"severity\": "
    "\"high|medium|low\", \"confidence\": <0-100>, \"issue\": \"<one sentence>\"}}]}}, or {{\"findings\": []}}."
)
CHANGE = '''--- a/signup.py
+++ b/signup.py
+def signup(db, email, password):
+    db.execute(f"INSERT INTO users (email, password) VALUES ('{email}', '{password}')")
+    return len(email) > 0
--- a/signup.html
+++ b/signup.html
+<input name="email" placeholder="Email">
+<div class="button" onclick="submit()">Sign up</div>
'''


def read_findings(text):
    """The findings list in a reply, or None when the reply has none to read."""
    start = text.find("{")
    while start != -1:
        try:
            found, _ = json.JSONDecoder().raw_decode(text[start:])
            findings = found.get("findings") if isinstance(found, dict) else None
            return findings if isinstance(findings, list) else None
        except json.JSONDecodeError:
            start = text.find("{", start + 1)
    return None


def keep(findings, role):
    """Findings with a known severity and enough confidence, tagged in code with the role that made them."""
    kept = []
    for f in findings:
        if (isinstance(f, dict) and f.get("severity") in SEVERITIES and isinstance(f.get("issue"), str)
                and type(f.get("confidence")) is int and f["confidence"] >= MIN_CONFIDENCE):
            kept.append({"role": role, "severity": f["severity"], "issue": f["issue"].strip()})
    return kept


def run(complete, change=CHANGE, roles=ROLES, workers=None):
    """Return (verdict, findings, unread roles). Verdict: "block" on any high finding, "review" when a reviewer's
    reply could not be read (that role went unchecked), else "pass"."""
    names = list(roles)
    with ThreadPoolExecutor(max_workers=workers or len(names)) as pool:
        replies = list(pool.map(lambda r: complete(SYSTEM.format(focus=roles[r]), f"Change:\n{change}"), names))
    findings, unread = [], []
    for role, reply in zip(names, replies):
        found = read_findings(reply)
        if found is None:
            unread.append(role)
        else:
            findings += keep(found, role)
    findings.sort(key=lambda f: SEVERITIES.index(f["severity"]))
    verdict = "block" if any(f["severity"] == "high" for f in findings) else "review" if unread else "pass"
    return verdict, findings, unread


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
    # A scripted model answers in call order, so it gets the reviewers one at a time.
    scripted = os.environ.get("AE_MODEL", "").startswith("scripted:")
    verdict, findings, unread = run(_model_complete(), workers=1 if scripted else None)
    print(f"verdict={verdict} findings={len(findings)} unread={','.join(unread) or 'none'}")
    for f in findings:
        print(f"{f['severity']} {f['role']}: {f['issue']}")
