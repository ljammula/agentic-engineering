import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "harness"))
import model as m  # noqa: E402


def envelope(**fields):
    base = {"type": "result", "is_error": False, "result": "hello", "usage": {}}
    base.update(fields)
    return json.dumps(base)


class FakeRunner:
    def __init__(self, out):
        self.out, self.calls = out, []

    def __call__(self, argv, stdin, env, timeout_s):
        self.calls.append((argv, stdin, env, timeout_s))
        return self.out


class FakeTransport:
    def __init__(self, payload):
        self.payload, self.calls = payload, []

    def __call__(self, url, headers, body, timeout_s):
        self.calls.append((url, headers, body, timeout_s))
        return self.payload


class ScriptedTest(unittest.TestCase):
    def test_answers_in_order_then_errors(self):
        s = m.ScriptedModel(["a", {"k": 1}])
        self.assertEqual(s.complete(m.Request("sys", "p1")).text, "a")
        self.assertEqual(s.complete(m.Request("sys", "p2")).text, '{"k": 1}')
        with self.assertRaises(m.ModelError):
            s.complete(m.Request("sys", "p3"))
        self.assertEqual([r.prompt for r in s.requests], ["p1", "p2", "p3"])

    def test_from_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.json"
            path.write_text('["x"]')
            self.assertEqual(m.ScriptedModel.from_file(path).complete(m.Request("s", "p")).text, "x")
            path.write_text('{"not": "a list"}')
            with self.assertRaises(ValueError):
                m.ScriptedModel.from_file(path)


class ClaudeCliTest(unittest.TestCase):
    def test_isolation_flags_prompt_on_stdin_and_key_stripped(self):
        run = FakeRunner(m.RunOutput(0, envelope(usage={"input_tokens": 2, "cache_creation_input_tokens": 900,
                                                        "cache_read_input_tokens": 5000, "output_tokens": 7}), ""))
        env = {"PATH": "/bin", "ANTHROPIC_API_KEY": "k", "ANTHROPIC_AUTH_TOKEN": "t"}
        reply = m.ClaudeCli("haiku", runner=run, environ=env).complete(m.Request("be brief", "hi", timeout_s=9))
        argv, stdin, sent_env, timeout = run.calls[0]
        self.assertEqual(argv[:4], ["claude", "-p", "--output-format", "json"])
        for flag in (["--tools", ""], ["--strict-mcp-config"], ["--setting-sources", ""],
                     ["--no-session-persistence"], ["--model", "haiku"], ["--system-prompt", "be brief"]):
            i = argv.index(flag[0])
            self.assertEqual(argv[i:i + len(flag)], flag)
        self.assertNotIn("--json-schema", argv)
        self.assertEqual((stdin, sent_env, timeout), ("hi", {"PATH": "/bin"}, 9))
        self.assertEqual(reply, m.Reply("hello", "claude-cli:haiku", 902, 7, 5000))

    def test_schema_passes_through_and_structured_output_wins(self):
        run = FakeRunner(m.RunOutput(0, envelope(structured_output={"a": 1}), ""))
        reply = m.ClaudeCli(runner=run, environ={}).complete(m.Request("s", "p", schema={"type": "object"}))
        argv = run.calls[0][0]
        self.assertEqual(argv[argv.index("--json-schema") + 1], '{"type": "object"}')
        self.assertEqual(reply.text, '{"a": 1}')

    def test_failures_raise(self):
        cases = [
            m.RunOutput(1, "", "boom"),
            m.RunOutput(0, "not json", ""),
            m.RunOutput(0, envelope(is_error=True), ""),
            m.RunOutput(0, envelope(stop_reason="refusal"), ""),
            m.RunOutput(1, envelope(stop_reason="refusal"), ""),
        ]
        for out in cases:
            with self.subTest(out=out), self.assertRaises(m.ModelError):
                m.ClaudeCli(runner=FakeRunner(out), environ={}).complete(m.Request("s", "p"))


class OpenAiCompatibleTest(unittest.TestCase):
    PAYLOAD = {"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 11, "completion_tokens": 3}}

    def test_body_url_and_key_header(self):
        t = FakeTransport(self.PAYLOAD)
        reply = m.OpenAiCompatible("gpt-x", base_url="http://h:1/v1/", api_key="sk-1", transport=t).complete(
            m.Request("sys", "hi", schema={"type": "object"}, timeout_s=5))
        url, headers, body, timeout = t.calls[0]
        self.assertEqual(url, "http://h:1/v1/chat/completions")
        self.assertEqual(headers["Authorization"], "Bearer sk-1")
        self.assertEqual(body["messages"], [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}])
        self.assertEqual(body["response_format"]["json_schema"]["schema"], {"type": "object"})
        self.assertEqual(timeout, 5)
        self.assertEqual(reply, m.Reply("ok", "openai:gpt-x", 11, 3))

    def test_cached_prompt_tokens_are_split_out_of_input(self):
        payload = {"choices": [{"message": {"content": "ok"}}], "usage": {
            "prompt_tokens": 1000, "completion_tokens": 3, "prompt_tokens_details": {"cached_tokens": 800}}}
        reply = m.OpenAiCompatible("gpt-x", transport=FakeTransport(payload)).complete(m.Request("s", "p"))
        self.assertEqual(reply, m.Reply("ok", "openai:gpt-x", 200, 3, 800))

    def test_no_key_no_header(self):
        t = FakeTransport(self.PAYLOAD)
        m.OpenAiCompatible("x", transport=t).complete(m.Request("s", "p"))
        self.assertNotIn("Authorization", t.calls[0][1])
        self.assertNotIn("response_format", t.calls[0][2])
        self.assertTrue(t.calls[0][0].startswith("https://api.openai.com/v1/"))

    def test_empty_or_refused_raises(self):
        for payload in ({}, {"choices": []}, {"choices": [{"message": {"content": ""}}]},
                        {"choices": [{"message": {"content": None, "refusal": "no"}}]}):
            with self.subTest(payload=payload), self.assertRaises(m.ModelError):
                m.OpenAiCompatible("x", transport=FakeTransport(payload)).complete(m.Request("s", "p"))


class FromEnvTest(unittest.TestCase):
    def test_kinds(self):
        c = m.model_from_env({"AE_MODEL": "claude-cli"})
        self.assertIsInstance(c, m.ClaudeCli)
        self.assertEqual(c.model, "sonnet")
        self.assertEqual(m.model_from_env({"AE_MODEL": "claude-cli:opus"}).model, "opus")
        self.assertEqual(m.model_from_env({"AE_MODEL": "codex-cli"}).model, "")
        self.assertEqual(m.model_from_env({"AE_MODEL": "codex-cli:gpt-x"}).model, "gpt-x")
        o = m.model_from_env({"AE_MODEL": "openai:qwen", "OPENAI_BASE_URL": "http://h:8080/v1", "OPENAI_API_KEY": ""})
        self.assertEqual((o.model, o.base_url, o._key), ("qwen", "http://h:8080/v1", None))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.json"
            path.write_text("[]")
            self.assertIsInstance(m.model_from_env({"AE_MODEL": f"scripted:{path}"}), m.ScriptedModel)

    def test_unset_or_unknown_is_an_error(self):
        for value in ("", "openai", "openai:", "scripted", "gpt-4", "codex"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                m.model_from_env({"AE_MODEL": value} if value else {})


class CodexCliTest(unittest.TestCase):
    EVENTS = "\n".join([
        '{"type":"thread.started","thread_id":"t"}',
        "not json",
        '{"type":"item.completed","item":{"id":"i0","type":"agent_message","text":"5"}}',
        '{"type":"turn.completed","usage":{"input_tokens":18025,"cached_input_tokens":13696,'
        '"cache_write_input_tokens":4,"output_tokens":5}}',
    ])

    def test_flags_stdin_env_and_tokens(self):
        run = FakeRunner(m.RunOutput(0, self.EVENTS, ""))
        env = {"PATH": "/bin", "OPENAI_API_KEY": "k", "CODEX_API_KEY": "c"}
        reply = m.CodexCli(runner=run, environ=env).complete(m.Request("sys", "q", schema={"type": "object"}))
        argv, stdin, sent_env, _ = run.calls[0]
        self.assertEqual(argv[:2], ["codex", "exec"])
        self.assertNotIn("-m", argv)
        for flag in ("--ignore-user-config", "--ignore-rules", "--ephemeral", "--skip-git-repo-check", "--json"):
            self.assertIn(flag, argv)
        self.assertEqual(argv[argv.index("-s") + 1], "read-only")
        self.assertEqual(argv[-1], "-")
        self.assertTrue(stdin.startswith("sys\n\nThe answer must be JSON"))
        self.assertTrue(stdin.endswith("\n\nq"))
        self.assertEqual(sent_env, {"PATH": "/bin"})
        self.assertEqual(reply, m.Reply("5", "codex-cli:default", 18025 - 13696 + 4, 5, 13696))

    def test_model_flag_and_empty_workdir(self):
        seen = []

        def runner(argv, stdin, env, timeout_s):
            workdir = argv[argv.index("-C") + 1]
            seen.append(sorted(Path(workdir).iterdir()))
            return m.RunOutput(0, self.EVENTS, "")

        m.CodexCli("gpt-x", runner=runner, environ={}).complete(m.Request("s", "p"))
        self.assertEqual(seen, [[]])

    def test_failures_raise(self):
        for out in (m.RunOutput(2, "", "boom"), m.RunOutput(0, '{"type":"turn.failed","error":{}}', ""),
                    m.RunOutput(0, '{"type":"turn.completed","usage":{}}', "")):
            with self.subTest(out=out), self.assertRaises(m.ModelError):
                m.CodexCli(runner=FakeRunner(out), environ={}).complete(m.Request("s", "p"))


class ToolModelTest(unittest.TestCase):
    TOOLS = [m.Tool("lookup", "Look up a word.", {"type": "object", "properties": {"w": {"type": "string"}}})]

    def test_tool_call_turn(self):
        raw_call = {"id": "c1", "type": "function", "function": {"name": "lookup", "arguments": '{"w": "x"}'}}
        t = FakeTransport({"choices": [{"message": {"content": None, "tool_calls": [raw_call]}}],
                           "usage": {"prompt_tokens": 9, "completion_tokens": 2}})
        msgs = [{"role": "user", "content": "hi"}]
        turn = m.OpenAiCompatible("x", transport=t).complete_tools(msgs, self.TOOLS, timeout_s=7)
        url, _, body, timeout = t.calls[0]
        self.assertEqual(body["tools"][0]["function"]["name"], "lookup")
        self.assertEqual(body["messages"], msgs)
        self.assertEqual(timeout, 7)
        self.assertEqual(turn.calls, [m.ToolCall("c1", "lookup", {"w": "x"})])
        self.assertEqual(turn.message, {"role": "assistant", "content": None, "tool_calls": [raw_call]})
        self.assertEqual((turn.text, turn.input_tokens, turn.output_tokens), ("", 9, 2))

    def test_final_text_turn(self):
        t = FakeTransport({"choices": [{"message": {"content": "done"}}]})
        turn = m.OpenAiCompatible("x", transport=t).complete_tools([], self.TOOLS)
        self.assertEqual((turn.text, turn.calls, turn.message), ("done", [], {"role": "assistant", "content": "done"}))

    def test_bad_turns_raise(self):
        bad_args = {"id": "c", "function": {"name": "lookup", "arguments": "{nope"}}
        for payload in ({"choices": [{"message": {}}]},
                        {"choices": [{"message": {"tool_calls": [bad_args]}}]},
                        {"choices": [{"message": {"tool_calls": [{"id": "c", "function": {"arguments": "{}"}}]}}]}):
            with self.subTest(payload=payload), self.assertRaises(m.ModelError):
                m.OpenAiCompatible("x", transport=FakeTransport(payload)).complete_tools([], self.TOOLS)

    def test_supports_tools(self):
        self.assertTrue(m.supports_tools(m.OpenAiCompatible("x")))
        for model in (m.ClaudeCli(), m.CodexCli(), m.ScriptedModel([])):
            self.assertFalse(m.supports_tools(model))


if __name__ == "__main__":
    unittest.main()
