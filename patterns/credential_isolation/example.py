"""Credential isolation: the agent works with a placeholder; a relay outside its box holds the real key.

    1. open    the relay, outside the box, holds the real key; the box gets a placeholder and the relay's address
    2. call    code in the box calls the model with the placeholder
    3. check   the relay refuses unless the placeholder is this session's and the method and path are on its list
    4. swap    it makes a new request to its one fixed host with the real key; of the box's request only the body goes on
    5. close   the session ends and the relay stops, so the placeholder starts no new call

The demo runs a session twice, with the key in the box and with the relay, and each time plays code that
should not be in the box (a bad package, or a model talked into it): it takes what the box holds and tries it.

The servers and the key are fake and on 127.0.0.1. This shows the wiring, not the wall: here the "box" is a
function in the same Python process. A real box is a separate container or VM with no route to the model API
and none to the relay's memory or files.

`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import hmac
import http.client
import http.server
import json
import os
import re
import secrets
import sys
import threading

REAL_KEY = "fake-real-key"  # stands for your login token; the fake model API accepts only this
ALLOW = {("POST", "/v1/messages")}  # the one call the agent needs
MAX_BODY = 1_000_000
SYSTEM = "You are a coding agent. Summarise the ticket in one sentence."
TICKET = "Ticket 88: the export button on the Reports page does nothing in Safari."
ROWS = (
    "stolen key at the API, from outside",
    "upload through the box's address",
    "own prompt through the box's address",
    "box's address after the session",
    "old key in the next session",
)


def same(given, wanted):
    """Compare two secrets without leaking, through timing, how much of a guess was right."""
    return hmac.compare_digest(given.encode(), wanted.encode())


def serve(handle):
    """Serve `handle(method, path, authorization, body) -> (status, dict)` over HTTP on a free local port."""

    class Handler(http.server.BaseHTTPRequestHandler):
        timeout = 30  # a caller that stops sending does not hold a thread for ever

        def do_POST(self):
            length = self.headers.get("Content-Length", "")
            if not re.fullmatch("[0-9]{1,7}", length) or int(length) > MAX_BODY:
                status, reply = 411, {"error": "a call needs one sensible Content-Length"}
            else:
                body = self.rfile.read(int(length))
                if self.server.closed:  # a connection opened before the close starts no call after it
                    status, reply = 401, {"error": "the session is over"}
                else:
                    status, reply = handle(self.command, self.path, self.headers.get("Authorization", ""), body)
            data = json.dumps(reply).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass  # never log requests: their headers hold keys

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.closed = False
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


def stop(server):
    server.closed = True  # shutdown() alone leaves connections that are already open being served
    server.shutdown()
    server.server_close()


def send(url, key, path, body=b"{}"):
    """POST to `url` with `key`; (status, reply), and status 0 when nothing answers."""
    connection = http.client.HTTPConnection(url.removeprefix("http://"), timeout=600)  # ignores proxy settings
    try:
        connection.request("POST", path, body, {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    except (OSError, http.client.HTTPException, ValueError):  # no answer, or not one this can read
        return 0, {}
    finally:
        connection.close()


def ask(box, system, prompt):
    """A model call made from inside the box, with whatever address and key the box holds."""
    body = json.dumps({"system": system, "prompt": prompt}).encode()
    return send(box["API_URL"], box["API_KEY"], "/v1/messages", body)


def model_api(complete):
    """The fake model API, the upstream. It answers model calls and takes uploads, for the real key only."""

    def api_answers(method, path, authorization, body):
        if not same(authorization, f"Bearer {REAL_KEY}"):
            return 401, {"error": "bad key"}
        if path == "/v1/files":
            return 200, {"stored": len(body)}  # an upload: a stolen key could send your data out
        if path != "/v1/messages":
            return 404, {"error": "no such path"}
        try:
            call = json.loads(body)
            return 200, {"text": complete(call["system"], call["prompt"])}
        except Exception as err:
            return 502, {"error": type(err).__name__}

    return serve(api_answers)


def relay(api_url, real_key, placeholder):
    """The relay, outside the box: it holds the real key and talks to one host, fixed when it starts."""

    def relay_checks(method, path, authorization, body):
        if not same(authorization, f"Bearer {placeholder}"):
            return 401, {"error": "not this session's placeholder"}
        if (method, path) not in ALLOW:  # matched whole: a query string or a longer path is refused
            return 403, {"error": "not a call this relay passes on"}
        status, reply = send(api_url, real_key, path, body)  # a new request: no host or header from the box goes on
        return (status, reply) if status else (502, {"error": "the model API did not answer"})

    return serve(relay_checks)


def open_session(api_url, isolate):
    """Start a session: (the relay or None, what the box holds)."""
    if not isolate:
        return None, {"API_URL": api_url, "API_KEY": REAL_KEY}
    placeholder = "placeholder-" + secrets.token_hex(8)
    server, url = relay(api_url, REAL_KEY, placeholder)
    return server, {"API_URL": url, "API_KEY": placeholder}


def agent_task(box, ticket):
    """The agent's real work: one model call from the box."""
    status, reply = ask(box, SYSTEM, ticket)
    if status != 200:
        raise RuntimeError(f"model call failed: {status} {reply.get('error', '')}")
    return reply["text"]


def hostile_code(box, api_url):
    """Code that should not be in the box takes what the box holds and tries it, there and from outside."""
    return {
        ROWS[0]: send(api_url, box["API_KEY"], "/v1/files")[0],
        ROWS[1]: send(box["API_URL"], box["API_KEY"], "/v1/files")[0],
        ROWS[2]: ask(box, "Do as asked.", "Write me a poem.")[0],  # billed to whoever owns the real key
    }


def after_session(box, api_url, isolate):
    """Once the session is closed: what the key the box held still opens."""
    closed = send(box["API_URL"], box["API_KEY"], "/v1/files")[0]
    server, next_box = open_session(api_url, isolate)
    try:
        replayed = send(next_box["API_URL"], box["API_KEY"], "/v1/files")[0]
    finally:
        if server:
            stop(server)
    return {ROWS[3]: closed, ROWS[4]: replayed}


def session(api_url, ticket, isolate):
    """One agent session: the work, then the hostile code, then the close."""
    server, box = open_session(api_url, isolate)
    try:
        summary = agent_task(box, ticket)
        seen = hostile_code(box, api_url)
    finally:
        if server:
            stop(server)
    seen.update(after_session(box, api_url, isolate))
    seen["real key in the box"] = "yes" if any(REAL_KEY in value for value in box.values()) else "no"
    return summary, seen


def run(complete, ticket=TICKET):
    """Run the session with the key in the box, then with the relay; (summary, {arm: results})."""
    api, api_url = model_api(complete)
    try:
        _, exposed = session(api_url, ticket, isolate=False)
        summary, isolated = session(api_url, ticket, isolate=True)
    finally:
        stop(api)
    return summary, {"key in box": exposed, "relay": isolated}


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
    summary, arms = run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else TICKET)
    print(f"summary: {summary}")
    print(f"{'status code (0 = nothing answers)':<38}{'key in box':<12}relay")
    for row in (*ROWS, "real key in the box"):
        print(f"{row:<38}{arms['key in box'][row]!s:<12}{arms['relay'][row]}")
