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
        self.assertEqual(reply, m.Reply("hello", "claude-cli:haiku", 902, 7))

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
        o = m.model_from_env({"AE_MODEL": "openai:qwen", "OPENAI_BASE_URL": "http://h:8080/v1", "OPENAI_API_KEY": ""})
        self.assertEqual((o.model, o.base_url, o._key), ("qwen", "http://h:8080/v1", None))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.json"
            path.write_text("[]")
            self.assertIsInstance(m.model_from_env({"AE_MODEL": f"scripted:{path}"}), m.ScriptedModel)

    def test_unset_or_unknown_is_an_error(self):
        for value in ("", "openai", "openai:", "scripted", "gpt-4", "codex-cli"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                m.model_from_env({"AE_MODEL": value} if value else {})


if __name__ == "__main__":
    unittest.main()
