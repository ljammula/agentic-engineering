"""One model interface for every pattern example: only the harness changes between runs.

Copy this file next to an example and pick the model with `AE_MODEL`:

    AE_MODEL=scripted:<answers.json>   canned answers, in order (tests, offline runs)
    AE_MODEL=claude-cli[:<model>]      `claude -p` on your own login (default model: sonnet)
    AE_MODEL=codex-cli[:<model>]       `codex exec` on your own login (default: Codex's own default model)
    AE_MODEL=openai:<model>            any OpenAI-compatible chat endpoint: OPENAI_BASE_URL
                                       (default https://api.openai.com/v1) and optional OPENAI_API_KEY

Tool-calling patterns need a `ToolModel` (`complete_tools`); only `openai:<model>` is one.

Stdlib only, Python 3.10+. A rewrite of the model port in agent-approval-gate
(https://github.com/ljammula/agent-approval-gate, Apache-2.0); the claude-cli isolation flags are
carried over verbatim.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

ENV_MODEL = "AE_MODEL"


class ModelError(Exception):
    """The model gave no answer: a failed call, a timeout, a refusal, or a script with nothing left."""


@dataclass(frozen=True)
class Request:
    system: str
    prompt: str
    schema: dict[str, Any] | None = None
    timeout_s: float = 180.0


@dataclass(frozen=True)
class Reply:
    """`input_tokens` is full-price input (cache writes included); `cached_input_tokens` is input read from the
    cache. The two never overlap, on every adapter."""

    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0


class Model(Protocol):
    def complete(self, request: Request) -> Reply: ...


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON schema of the arguments


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ToolTurn:
    """One assistant turn: either text (the final answer) or tool calls to run, and the message to append."""

    text: str
    calls: list[ToolCall]
    message: dict[str, Any]
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0


class ToolModel(Model, Protocol):
    """A model with native tool calling. `messages` are OpenAI chat messages; append `turn.message`, then
    one `{"role": "tool", "tool_call_id": call.id, "content": result}` per call, and ask again."""

    def complete_tools(self, messages: list[dict[str, Any]], tools: list[Tool], timeout_s: float = 180.0) -> ToolTurn: ...


def supports_tools(model: Model) -> bool:
    return callable(getattr(model, "complete_tools", None))


class ScriptedModel:
    """Answers from a list, in order; running out is an error, never a repeat. No per-call overhead."""

    def __init__(self, answers: list[Any]) -> None:
        self._answers = list(answers)
        self.requests: list[Request] = []

    @classmethod
    def from_file(cls, path: str | Path) -> ScriptedModel:
        answers = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(answers, list):
            raise ValueError(f"{path}: expected a JSON list of answers")
        return cls(answers)

    def complete(self, request: Request) -> Reply:
        self.requests.append(request)
        if not self._answers:
            raise ModelError(f"the script has no answer left (call {len(self.requests)})")
        answer = self._answers.pop(0)
        return Reply(text=answer if isinstance(answer, str) else json.dumps(answer), model="scripted")


# ---- claude -p --------------------------------------------------------------------------------


@dataclass
class RunOutput:
    returncode: int
    stdout: str
    stderr: str


Runner = Callable[[list[str], str, dict[str, str], float], RunOutput]

STRIPPED_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


def subprocess_runner(argv: list[str], stdin: str, env: dict[str, str], timeout_s: float) -> RunOutput:
    try:
        done = subprocess.run(
            argv, input=stdin, capture_output=True, text=True, env=env, timeout=timeout_s, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise ModelError(f"{argv[0]} timed out after {timeout_s:g} s") from exc
    except OSError as exc:
        raise ModelError(f"{argv[0]} could not start: {exc}") from exc
    return RunOutput(done.returncode, done.stdout, done.stderr)


class ClaudeCli:
    """`claude -p` on the user's own login. API-key variables are removed from its environment, so a key
    left in the shell is never billed by accident. No tools, no MCP servers, no settings, no saved
    session: the call is a plain completion.

    Per-call overhead: one process start (a few seconds) and the CLI's own system prompt, which is
    cached after the first call but still counted as input on a cold cache.
    """

    def __init__(
        self,
        model: str = "sonnet",
        *,
        binary: str = "claude",
        runner: Runner = subprocess_runner,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        self.model, self.binary, self._runner, self._environ = model, binary, runner, environ

    def argv(self, system: str, schema: dict[str, Any] | None) -> list[str]:
        argv = [
            self.binary, "-p", "--output-format", "json", "--model", self.model, "--tools", "",
            "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence",
            "--system-prompt", system,
        ]  # fmt: skip
        if schema is not None:
            argv += ["--json-schema", json.dumps(schema)]
        return argv

    def complete(self, request: Request) -> Reply:
        source = os.environ if self._environ is None else self._environ
        env = {k: v for k, v in source.items() if k not in STRIPPED_ENV}
        out = self._runner(self.argv(request.system, request.schema), request.prompt, env, request.timeout_s)
        return self._reply(out)

    def _reply(self, out: RunOutput) -> Reply:
        try:
            envelope: Any = json.loads(out.stdout)
        except json.JSONDecodeError:
            envelope = None
        if isinstance(envelope, dict) and envelope.get("stop_reason") == "refusal":
            raise ModelError("the model refused to answer")
        if out.returncode != 0:
            raise ModelError(f"claude exited {out.returncode}: {(out.stderr or out.stdout).strip()[:500]}")
        if not isinstance(envelope, dict) or envelope.get("is_error"):
            raise ModelError(f"claude gave no answer: {out.stdout[:500]!r}")
        usage = envelope.get("usage") if isinstance(envelope.get("usage"), dict) else {}
        structured = envelope.get("structured_output")
        text = json.dumps(structured) if structured is not None else str(envelope.get("result", ""))
        return Reply(
            text=text,
            model=f"claude-cli:{self.model}",
            # full-price input: the part after the last cache breakpoint plus what this call wrote to the cache
            input_tokens=int(usage.get("input_tokens") or 0) + int(usage.get("cache_creation_input_tokens") or 0),
            output_tokens=int(usage.get("output_tokens") or 0),
            cached_input_tokens=int(usage.get("cache_read_input_tokens") or 0),
        )


# ---- codex exec ------------------------------------------------------------------------------


class CodexCli:
    """`codex exec` on the user's own login, read-only sandbox, no user config or rules, no saved session,
    in an empty temporary directory. API-key variables are removed from its environment.

    Per-call overhead: one process start and Codex's own agent prompt, about 18k input tokens a call
    (mostly served from its cache after the first). Schemas go in the prompt, not `--output-schema`,
    which accepts only the strict subset.
    """

    STRIPPED = ("OPENAI_API_KEY", "CODEX_API_KEY")

    def __init__(
        self,
        model: str = "",
        *,
        binary: str = "codex",
        runner: Runner = subprocess_runner,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        self.model, self.binary, self._runner, self._environ = model, binary, runner, environ

    def argv(self, workdir: str) -> list[str]:
        model = ["-m", self.model] if self.model else []
        return [
            self.binary, "exec", *model, "-s", "read-only", "--skip-git-repo-check", "--ephemeral",
            "--ignore-user-config", "--ignore-rules", "--json", "-C", workdir, "-",
        ]  # fmt: skip

    def complete(self, request: Request) -> Reply:
        stdin = request.system
        if request.schema is not None:
            stdin += "\n\nThe answer must be JSON matching this schema:\n" + json.dumps(request.schema)
        stdin += "\n\n" + request.prompt
        source = os.environ if self._environ is None else self._environ
        env = {k: v for k, v in source.items() if k not in self.STRIPPED}
        with tempfile.TemporaryDirectory() as workdir:
            out = self._runner(self.argv(workdir), stdin, env, request.timeout_s)
        return self._reply(out)

    def _reply(self, out: RunOutput) -> Reply:
        if out.returncode != 0:
            raise ModelError(f"codex exited {out.returncode}: {(out.stderr or out.stdout).strip()[:500]}")
        text, usage = None, {}
        for event in _json_lines(out.stdout):
            kind = event.get("type")
            if kind in ("turn.failed", "error"):
                raise ModelError(f"codex reported an error: {json.dumps(event)[:500]}")
            item = event.get("item") if isinstance(event.get("item"), dict) else {}
            if kind == "item.completed" and item.get("type") == "agent_message":
                text = str(item.get("text") or "")
            if kind == "turn.completed" and isinstance(event.get("usage"), dict):
                usage = event["usage"]
        if text is None:
            raise ModelError("codex returned no agent message")
        spent = int(usage.get("input_tokens") or 0) - int(usage.get("cached_input_tokens") or 0)
        return Reply(
            text=text,
            model=f"codex-cli:{self.model or 'default'}",
            input_tokens=spent + int(usage.get("cache_write_input_tokens") or 0),
            output_tokens=int(usage.get("output_tokens") or 0),
            cached_input_tokens=int(usage.get("cached_input_tokens") or 0),
        )


def _json_lines(stdout: str) -> list[dict[str, Any]]:
    events = []
    for line in stdout.splitlines():
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            events.append(value)
    return events


# ---- OpenAI-compatible chat completions -------------------------------------------------------


Transport = Callable[[str, dict[str, str], dict[str, Any], float], dict[str, Any]]

DEFAULT_BASE_URL = "https://api.openai.com/v1"
MAX_TOKENS = 4096


def urllib_transport(url: str, headers: dict[str, str], body: dict[str, Any], timeout_s: float) -> dict[str, Any]:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as response:  # noqa: S310 (URL is the user's setting)
            payload: Any = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise ModelError(f"{url} answered HTTP {exc.code}: {detail}") from exc
    except TimeoutError as exc:
        raise ModelError(f"{url} timed out after {timeout_s:g} s") from exc
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        raise ModelError(f"{url} call failed: {exc}") from exc
    if not isinstance(payload, dict):
        raise ModelError(f"{url} returned a non-object body")
    return payload


class OpenAiCompatible:
    """Any OpenAI-compatible `/chat/completions` endpoint: a hosted provider with a key, or a local
    server (llama.cpp, vLLM, Ollama) without one. The key goes only in the Authorization header.

    Per-call overhead: one HTTPS request; no hidden system prompt, so the tokens are your own.
    """

    def __init__(
        self,
        model: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        api_key: str | None = None,
        transport: Transport = urllib_transport,
    ) -> None:
        if not model:
            raise ValueError("openai:<model> needs a model id")
        self.model, self.base_url, self._key, self._transport = model, base_url.rstrip("/"), api_key, transport

    def body(self, request: Request) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.prompt},
            ],
            "max_tokens": MAX_TOKENS,
        }
        if request.schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "schema": request.schema},
            }
        return body

    def headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._key:
            headers["Authorization"] = f"Bearer {self._key}"
        return headers

    def complete(self, request: Request) -> Reply:
        url = self.base_url + "/chat/completions"
        payload = self._transport(url, self.headers(), self.body(request), request.timeout_s)
        return self._reply(payload)

    def complete_tools(self, messages: list[dict[str, Any]], tools: list[Tool], timeout_s: float = 180.0) -> ToolTurn:
        body = {
            "model": self.model,
            "messages": messages,
            "max_tokens": MAX_TOKENS,
            "tools": [
                {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
                for t in tools
            ],
        }
        payload = self._transport(self.base_url + "/chat/completions", self.headers(), body, timeout_s)
        message = _first_message(payload)
        calls = [_tool_call(raw) for raw in message.get("tool_calls") or []]
        text = message.get("content") if isinstance(message.get("content"), str) else ""
        if not calls and not text:
            raise ModelError(f"{self.base_url} returned neither text nor tool calls")
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        kept = {"role": "assistant", "content": text or None}
        if message.get("tool_calls"):
            kept["tool_calls"] = message["tool_calls"]
        return ToolTurn(
            text=text,
            calls=calls,
            message=kept,
            model=f"openai:{self.model}",
            **_openai_tokens(usage),
        )

    def _reply(self, payload: dict[str, Any]) -> Reply:
        message = _first_message(payload)
        text = message.get("content")
        if not isinstance(text, str) or not text:
            raise ModelError(f"{self.base_url} returned no content")
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        return Reply(
            text=text,
            model=f"openai:{self.model}",
            **_openai_tokens(usage),
        )


def _openai_tokens(usage: dict[str, Any]) -> dict[str, int]:
    """Reply token fields from a chat-completions `usage`: prompt_tokens includes the cached part, so it is split."""
    details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
    cached = int(details.get("cached_tokens") or 0)
    return {
        "input_tokens": max(0, int(usage.get("prompt_tokens") or 0) - cached),
        "output_tokens": int(usage.get("completion_tokens") or 0),
        "cached_input_tokens": cached,
    }


def _first_message(payload: dict[str, Any]) -> dict[str, Any]:
    choices = payload.get("choices")
    first = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else {}
    message = first.get("message") if isinstance(first.get("message"), dict) else {}
    if message.get("refusal"):
        raise ModelError(f"the model refused to answer: {str(message['refusal'])[:200]}")
    return message


def _tool_call(raw: Any) -> ToolCall:
    fn = raw.get("function") if isinstance(raw, dict) and isinstance(raw.get("function"), dict) else {}
    try:
        arguments = json.loads(fn.get("arguments") or "{}")
    except json.JSONDecodeError as exc:
        raise ModelError(f"tool call {fn.get('name')!r} has arguments that are not JSON") from exc
    if not isinstance(arguments, dict) or not fn.get("name"):
        raise ModelError(f"malformed tool call: {str(raw)[:200]}")
    return ToolCall(id=str(raw.get("id") or ""), name=str(fn["name"]), arguments=arguments)


# ---- choosing a model -------------------------------------------------------------------------


def model_from_env(environ: Mapping[str, str] | None = None) -> Model:
    """The model `AE_MODEL` names; unset or unknown is a setting error, never a silent default."""
    env = os.environ if environ is None else environ
    setting = env.get(ENV_MODEL, "")
    kind, _, arg = setting.partition(":")
    if kind == "scripted" and arg:
        return ScriptedModel.from_file(arg)
    if kind == "claude-cli":
        return ClaudeCli(arg or "sonnet")
    if kind == "codex-cli":
        return CodexCli(arg)
    if kind == "openai" and arg:
        return OpenAiCompatible(
            arg,
            base_url=env.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL,
            api_key=env.get("OPENAI_API_KEY") or None,
        )
    raise ValueError(
        f"{ENV_MODEL}={setting!r}: use scripted:<answers.json>, claude-cli[:<model>], codex-cli[:<model>] or openai:<model>"
    )
