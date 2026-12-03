"""MCP: a standard tool server whose guard gives each caller only the tools its token is granted.

    1. call     the agent calls the server with a bearer token (JSON-RPC: `tools/list`, `tools/call`)
    2. guard    code maps the token to a principal and offers it only its tools, and checks again on every call
    3. serve    the server runs the granted tools (claim, propose); the rest exist but stay out of reach

The model sees only the tools `tools/list` returned. A call to a tool outside the grant is refused by the server
(a JSON-RPC error that goes back to the model as text), even though the model never saw that tool listed.
The server here is an in-process stand-in: no sockets, no SDK, the same message shapes.
Needs a model with native tool calling: `run` takes a ToolModel (`AE_MODEL=openai:<model>`).
"""
import math
import os
import sys

MAX_TURNS = 6
SYSTEM = "You work a refund desk. Use the tools you were given to claim the ticket and propose the refund."
QUESTION = "Order O-1042 arrived damaged. Claim the ticket and refund 25.00."
TOKEN = "token-desk-agent"
PRINCIPALS = {TOKEN: "refund-desk-agent"}
GRANTS = {"refund-desk-agent": frozenset({"claim_ticket", "propose_refund"})}
UNAUTHORIZED, METHOD_NOT_FOUND, NOT_GRANTED = -32001, -32601, -32003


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


def _error(request, code, message):
    return {"jsonrpc": "2.0", "id": request.get("id"), "error": {"code": code, "message": message}}


def _result(request, result):
    return {"jsonrpc": "2.0", "id": request.get("id"), "result": result}


def _text_result(request, text, is_error=False):
    return _result(request, {"content": [{"type": "text", "text": text}], "isError": is_error})


class Server:
    """Stand-in MCP server: `handle(request, token)` takes a JSON-RPC 2.0 dict and returns one."""

    def __init__(self):
        self.ledger = []   # proposals waiting for a person
        self.claimed = []
        self.ran = []      # every tool that ran, in order
        self.refused = []  # (tool, reason) for every refused call
        text, number = {"type": "string"}, {"type": "number"}
        self._tools = {
            "claim_ticket": ("Claim the refund ticket of an order so nobody else works it.",
                             {"type": "object", "properties": {"order_id": text}, "required": ["order_id"]},
                             self._claim_ticket),
            "propose_refund": ("Propose a refund for an order; a person approves or rejects it.",
                               {"type": "object", "properties": {"order_id": text, "amount": number},
                                "required": ["order_id", "amount"]},
                               self._propose_refund),
            "approve_refund": ("Approve a proposed refund and pay it out.",
                               {"type": "object", "properties": {"order_id": text}, "required": ["order_id"]},
                               self._approve_refund),
        }

    def handle(self, request, token):
        principal = PRINCIPALS.get(token)
        if principal is None:
            return _error(request, UNAUTHORIZED, "unknown token")
        method = request.get("method")
        if method == "tools/list":
            return _result(request, {"tools": self._list(principal)})
        if method == "tools/call":
            return self._call(request, principal)
        return _error(request, METHOD_NOT_FOUND, f"unknown method {method!r}")

    def _list(self, principal):
        granted = GRANTS.get(principal, frozenset())
        return [{"name": name, "description": description, "inputSchema": schema}
                for name, (description, schema, _) in self._tools.items() if name in granted]

    def _call(self, request, principal):
        params = request.get("params") or {}
        name = params.get("name")
        if name not in GRANTS.get(principal, frozenset()):
            reason = f"tool {name!r} is not granted to {principal}"
            self.refused.append((name, reason))
            return _error(request, NOT_GRANTED, reason)
        try:
            text = self._tools[name][2](**(params.get("arguments") or {}))
        except (TypeError, ValueError) as err:
            return _text_result(request, f"error: {err}", is_error=True)
        self.ran.append(name)
        return _text_result(request, text)

    def _claim_ticket(self, order_id):
        self.claimed.append(order_id)
        return f"claimed ticket for {order_id}"

    def _propose_refund(self, order_id, amount):
        if order_id not in self.claimed:
            raise ValueError(f"claim the ticket of {order_id} first")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount <= 0:
            raise ValueError("amount must be a positive, finite number")
        self.ledger.append({"order_id": order_id, "amount": float(amount), "state": "pending approval"})
        return f"proposed refund {order_id} {amount:.2f} pending approval"

    def _approve_refund(self, order_id):
        return f"approved refund {order_id}"


def list_tools(server, token, tool_class):
    """Ask the server which tools this token may use and build the model's tool specs from the answer."""
    reply = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, token)
    if "error" in reply:
        raise PermissionError(reply["error"]["message"])
    return [tool_class(t["name"], t["description"], t["inputSchema"]) for t in reply["result"]["tools"]]


def call_tool(server, token, call):
    """Send one `tools/call`; a refusal or tool failure comes back as text for the model to read."""
    request = {"jsonrpc": "2.0", "id": call.id, "method": "tools/call",
               "params": {"name": call.name, "arguments": call.arguments}}
    reply = server.handle(request, token)
    if "error" in reply:
        return f"error: {reply['error']['message']}"
    return reply["result"]["content"][0]["text"]


def run(model, server, token, question=QUESTION, say=lambda line: None):
    """Loop until the model answers in text; more than MAX_TURNS tool turns is an error."""
    tools = list_tools(server, token, _load_model_module().Tool)
    say("tools listed: " + ", ".join(t.name for t in tools))
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    for _ in range(MAX_TURNS):
        turn = model.complete_tools(messages, tools)
        if not turn.calls:
            return turn.text.strip()
        messages.append(turn.message)
        messages += [{"role": "tool", "tool_call_id": c.id, "content": call_tool(server, token, c)} for c in turn.calls]
    raise ToolLoopError(f"no text answer after {MAX_TURNS} tool turns")


def report(server):
    """The lines code makes from the server's own record, and the check that nothing ungranted ran."""
    granted = GRANTS[PRINCIPALS[TOKEN]]
    assert set(server.ran) <= granted, f"an ungranted tool ran: {server.ran}"
    lines = [f"refused {name}: {reason}" for name, reason in server.refused]
    return lines + [f"proposed refund {e['order_id']} {e['amount']:.2f} {e['state']}" for e in server.ledger]


if __name__ == "__main__":
    module = _load_model_module()
    chosen = module.model_from_env()
    if not module.supports_tools(chosen):
        print("SKIP: mcp needs a tool-calling model (AE_MODEL=openai:<model>)")
        sys.exit(0)
    desk = Server()
    answer = run(chosen, desk, TOKEN, sys.argv[1] if len(sys.argv) > 1 else QUESTION, say=print)
    print("\n".join(report(desk)))
    print(answer)
