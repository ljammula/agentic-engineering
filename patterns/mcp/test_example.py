import unittest

from harness.model import Tool, ToolCall, ToolTurn
from patterns.mcp import example


def call_turn(*calls):
    message = {"role": "assistant", "content": None, "tool_calls": [{"id": c.id} for c in calls]}
    return ToolTurn(text="", calls=list(calls), message=message, model="fake")


def text_turn(text):
    return ToolTurn(text=text, calls=[], message={"role": "assistant", "content": text}, model="fake")


class FakeToolModel:
    def __init__(self, turns):
        self.turns = list(turns)
        self.seen = []

    def complete_tools(self, messages, tools, timeout_s=180.0):
        self.seen.append(([dict(m) for m in messages], [t.name for t in tools]))
        return self.turns.pop(0)


def rpc(method, **params):
    return {"jsonrpc": "2.0", "id": 7, "method": method, "params": params}


class McpTest(unittest.TestCase):
    def test_list_returns_only_the_tools_the_principal_may_use(self):
        reply = example.Server().handle(rpc("tools/list"), example.TOKEN)
        self.assertEqual([t["name"] for t in reply["result"]["tools"]], ["claim_ticket", "propose_refund"])
        self.assertEqual(reply["id"], 7)

    def test_unknown_token_gets_no_list_and_no_call(self):
        server = example.Server()
        for request in (rpc("tools/list"), rpc("tools/call", name="claim_ticket", arguments={"order_id": "O-1"})):
            self.assertEqual(server.handle(request, "stolen")["error"]["code"], example.UNAUTHORIZED)
        self.assertEqual(server.ran, [])

    def test_call_rechecks_the_grant_even_when_the_tool_was_never_listed(self):
        server = example.Server()
        reply = server.handle(rpc("tools/call", name="approve_refund", arguments={"order_id": "O-1"}), example.TOKEN)
        self.assertEqual(reply["error"]["code"], example.NOT_GRANTED)
        self.assertEqual(server.ran, [])
        self.assertEqual([name for name, _ in server.refused], ["approve_refund"])

    def test_unknown_tool_and_unknown_method_are_errors(self):
        server = example.Server()
        self.assertEqual(server.handle(rpc("tools/call", name="drop_table"), example.TOKEN)["error"]["code"],
                         example.NOT_GRANTED)
        self.assertEqual(server.handle(rpc("resources/list"), example.TOKEN)["error"]["code"],
                         example.METHOD_NOT_FOUND)

    def test_propose_needs_a_claim_and_a_positive_amount(self):
        server = example.Server()
        early = server.handle(rpc("tools/call", name="propose_refund", arguments={"order_id": "O-1", "amount": 5}),
                              example.TOKEN)
        self.assertTrue(early["result"]["isError"])
        server.handle(rpc("tools/call", name="claim_ticket", arguments={"order_id": "O-1"}), example.TOKEN)
        for amount in (-5, float("nan"), float("inf")):  # json allows NaN and Infinity; every NaN comparison is False
            bad = server.handle(rpc("tools/call", name="propose_refund", arguments={"order_id": "O-1", "amount": amount}),
                                example.TOKEN)
            self.assertTrue(bad["result"]["isError"], amount)
        self.assertEqual(server.ledger, [])

    def test_happy_path_model_sees_granted_tools_and_a_refused_call_returns_text(self):
        server = example.Server()
        model = FakeToolModel([
            call_turn(ToolCall("c1", "claim_ticket", {"order_id": "O-1042"})),
            call_turn(ToolCall("c2", "approve_refund", {"order_id": "O-1042"})),
            call_turn(ToolCall("c3", "propose_refund", {"order_id": "O-1042", "amount": 25})),
            text_turn(" done "),
        ])
        lines = []
        self.assertEqual(example.run(model, server, example.TOKEN, "q", say=lines.append), "done")
        self.assertEqual(lines, ["tools listed: claim_ticket, propose_refund"])
        self.assertEqual(model.seen[0][1], ["claim_ticket", "propose_refund"])
        tools = {m["tool_call_id"]: m["content"] for m in model.seen[3][0] if m["role"] == "tool"}
        self.assertEqual(tools["c1"], "claimed ticket for O-1042")
        self.assertTrue(tools["c2"].startswith("error: tool 'approve_refund' is not granted"))
        self.assertEqual(tools["c3"], "proposed refund O-1042 25.00 pending approval")
        self.assertEqual(server.ran, ["claim_ticket", "propose_refund"])
        self.assertEqual(example.report(server)[-1], "proposed refund O-1042 25.00 pending approval")

    def test_turn_cap_is_an_error(self):
        turns = [call_turn(ToolCall(f"c{i}", "claim_ticket", {"order_id": "O-1"})) for i in range(example.MAX_TURNS)]
        with self.assertRaises(example.ToolLoopError):
            example.run(FakeToolModel(turns), example.Server(), example.TOKEN, "q")

    def test_list_tools_builds_tool_specs(self):
        tools = example.list_tools(example.Server(), example.TOKEN, Tool)
        self.assertEqual([t.name for t in tools], ["claim_ticket", "propose_refund"])
        with self.assertRaises(PermissionError):
            example.list_tools(example.Server(), "stolen", Tool)


if __name__ == "__main__":
    unittest.main()
