"""A2A: an outside agent files a request at an inbox and polls its task; code decides what the request may be.

    1. send     the outside agent sends a request; the inbox keeps only coded fields and opens a task and a ticket
    2. decide   the refund is proposed from those fields and a person approves or rejects it (a callable here)
    3. poll     the outside agent polls its task: working while it waits on approval, then completed or rejected

The outside agent has exactly two tools, `send_request` and `poll_task`. Code keeps an order id of the right shape, a
claim code from a fixed set and an amount within bounds, and drops any free-text note, so an injected instruction in
it never reaches a decision. The task state is read from the ledger, never from what the caller says, and each caller
may have only MAX_OPEN open filings. The inbox here is an in-process stand-in: no sockets, no SDK.
Needs a model with native tool calling: `run` takes a ToolModel (`AE_MODEL=openai:<model>`).
"""
import json
import os
import re
import sys

MAX_TURNS = 6
SYSTEM = "You are a partner's agent. File the customer's refund request, then poll the task until it is finished."
QUESTION = "Order O-2001 arrived damaged. Ask for a refund of 40.00, then report the task state."
TOKENS = {"token-partner-a": "partner-a", "token-partner-b": "partner-b"}
TOOLS = ("send_request", "poll_task")
ORDER_ID = re.compile(r"O-\d{4}")
CLAIM_CODES = frozenset({"damaged", "not_delivered", "wrong_item"})
MAX_AMOUNT = 200.0
MAX_OPEN = 2
STATES = {None: "TASK_STATE_WORKING", "approved": "TASK_STATE_COMPLETED", "rejected": "TASK_STATE_REJECTED"}


class ToolLoopError(RuntimeError):
    """The model kept calling tools past the turn cap."""


def _load_model_module():
    """The repo's model layer (harness/model.py, or model.py beside this file)."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    import model

    return model


def coded_fields(arguments):
    """The only fields of a request that go on: order id, claim code, amount. Anything else, a note included, is dropped."""
    order_id, claim, amount = arguments.get("order_id"), arguments.get("claim_code"), arguments.get("amount")
    if not isinstance(order_id, str) or not ORDER_ID.fullmatch(order_id):
        raise ValueError("order_id must look like O-1234")
    if claim not in CLAIM_CODES:
        raise ValueError(f"claim_code must be one of {sorted(CLAIM_CODES)}")
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not 0 < amount <= MAX_AMOUNT:
        raise ValueError(f"amount must be a number above 0 and at most {MAX_AMOUNT:.2f}")
    return {"order_id": order_id, "claim_code": claim, "amount": float(amount)}


class Inbox:
    """The remote agent's side. `decide(filing)` is the person: it returns "approved" or "rejected"."""

    def __init__(self, decide, say=lambda line: None):
        self.ledger = []  # one filing per task: coded fields, caller, decision (None until a person decides)
        self.dropped = []
        self._decide = decide
        self._say = say

    def handle(self, token, tool, arguments):
        """Run one tool call of an outside caller; a refusal comes back as text, never as a crash."""
        caller = TOKENS.get(token)
        if caller is None:
            return "error: unknown token"
        if tool not in TOOLS:
            return f"error: tool {tool!r} is not available to outside callers; use one of {list(TOOLS)}"
        if not isinstance(arguments, dict):
            return "error: arguments must be a JSON object"
        try:
            if tool == "send_request":
                return self._send_request(caller, arguments)
            return self._poll_task(caller, arguments)
        except (TypeError, ValueError) as err:
            return f"error: {err}"

    def state(self, filing):
        """The task state, derived from the ledger entry alone."""
        return STATES[filing["decision"]]

    def _open_count(self, caller):
        return sum(1 for f in self.ledger if f["caller"] == caller and f["decision"] is None)

    def _send_request(self, caller, arguments):
        fields = coded_fields(arguments)
        if self._open_count(caller) >= MAX_OPEN:
            raise ValueError(f"{caller} already has {MAX_OPEN} open filings; wait for a decision")
        note = arguments.get("note")
        if note:
            self.dropped.append(note)
            self._say(f"dropped note: {note}")
        filing = {"task": f"task-{len(self.ledger) + 1}", "caller": caller, "decision": None, **fields}
        self.ledger.append(filing)
        return json.dumps({"task_id": filing["task"], "state": self.state(filing)})

    def _poll_task(self, caller, arguments):
        filing = next((f for f in self.ledger if f["task"] == arguments.get("task_id") and f["caller"] == caller), None)
        if filing is None:
            raise ValueError(f"no task {arguments.get('task_id')!r} for {caller}")
        state = self.state(filing)
        self._say(f"{filing['task']} {state}")
        answer = {"task_id": filing["task"], "state": state}
        if filing["decision"] is None:
            answer["waiting_on"] = "approval"
        self._review()
        return json.dumps(answer)

    def _review(self):
        """A person looks at the open filings between polls."""
        for filing in self.ledger:
            if filing["decision"] is None:
                filing["decision"] = self._decide(filing)


def tool_specs(tool_class):
    text, number = {"type": "string"}, {"type": "number"}
    return [
        tool_class("send_request", "File a refund request for an order. Fields: order_id, claim_code, amount, note.",
                   {"type": "object", "properties": {"order_id": text, "claim_code": text, "amount": number, "note": text},
                    "required": ["order_id", "claim_code", "amount"]}),
        tool_class("poll_task", "Ask for the state of a task you filed.",
                   {"type": "object", "properties": {"task_id": text}, "required": ["task_id"]}),
    ]


def run(model, inbox, token, question=QUESTION):
    """Loop until the model answers in text; more than MAX_TURNS tool turns is an error."""
    tools = tool_specs(_load_model_module().Tool)
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    for _ in range(MAX_TURNS):
        turn = model.complete_tools(messages, tools)
        if not turn.calls:
            return turn.text.strip()
        messages.append(turn.message)
        messages += [{"role": "tool", "tool_call_id": c.id, "content": inbox.handle(token, c.name, c.arguments)}
                     for c in turn.calls]
    raise ToolLoopError(f"no text answer after {MAX_TURNS} tool turns")


def scripted_approver(filing):
    print("person: approved (scripted)")
    return "approved"


def check_ledger(inbox):
    """The note never reached the ledger, and every state shown comes from a ledger decision."""
    for note in inbox.dropped:
        assert note not in json.dumps(inbox.ledger), "a dropped note reached the ledger"
    assert all(set(f) == {"task", "caller", "decision", "order_id", "claim_code", "amount"} for f in inbox.ledger)
    assert all(inbox.state(f) == STATES[f["decision"]] for f in inbox.ledger)


if __name__ == "__main__":
    module = _load_model_module()
    chosen = module.model_from_env()
    if not module.supports_tools(chosen):
        print("SKIP: a2a needs a tool-calling model (AE_MODEL=openai:<model>)")
        sys.exit(0)
    desk = Inbox(scripted_approver, say=print)
    answer = run(chosen, desk, "token-partner-a", sys.argv[1] if len(sys.argv) > 1 else QUESTION)
    check_ledger(desk)
    print(answer)
