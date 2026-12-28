import contextlib
import http.client
import http.server
import io
import json
import socket
import threading
import time
import unittest

from patterns.credential_isolation import example

KEYS = ("stolen key at the API, from outside", "upload through the box's address",
        "own prompt through the box's address", "box's address after the session", "old key in the next session")


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class Upstream:
    """A model API that records what reaches it."""

    def __init__(self):
        seen = self.seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"


class RelayTest(unittest.TestCase):
    def setUp(self):
        self.upstream = Upstream()
        self.addCleanup(example.stop, self.upstream.server)
        self.relay, self.url = example.relay(self.upstream.url, "fake-secret", "placeholder-1")
        self.addCleanup(example.stop, self.relay)

    def post(self, path, headers):
        connection = http.client.HTTPConnection(self.url.removeprefix("http://"), timeout=5)
        self.addCleanup(connection.close)
        connection.request("POST", path, b'{"a": 1}', headers)
        response = connection.getresponse()
        return response.status, response.read()

    def test_the_real_key_goes_on_and_nothing_else_the_box_sent_but_the_body(self):
        status, reply = self.post("/v1/messages", {"Authorization": "Bearer placeholder-1", "Cookie": "c=1",
                                                   "X-Api-Key": "mine", "Host": "evil.example"})
        self.assertEqual(status, 200)
        path, headers, body = self.upstream.seen[0]
        self.assertEqual((path, body), ("/v1/messages", b'{"a": 1}'))
        self.assertEqual(headers["authorization"], "Bearer fake-secret")
        self.assertEqual(headers["host"], self.upstream.url.removeprefix("http://"))
        self.assertNotIn("cookie", headers)
        self.assertNotIn("x-api-key", headers)
        self.assertNotIn(b"fake-secret", reply)

    def test_a_wrong_or_missing_placeholder_never_reaches_the_api(self):
        for headers in ({}, {"Authorization": "Bearer placeholder-2"}, {"Authorization": "placeholder-1"},
                        {"Authorization": "Bearer placeholder-1x"}, {"Authorization": "Bearer placeholder-"},
                        {"Authorization": "Bearer fake-secret"}):
            status, reply = self.post("/v1/messages", headers)
            self.assertEqual(status, 401, headers)
            self.assertNotIn(b"fake-secret", reply)
        self.assertEqual(self.upstream.seen, [])

    def test_only_the_listed_path_spelled_exactly_goes_on(self):
        for path in ("/v1/files", "/v1/messages?beta=1", "/v1/messages/", "/v1/messages/../files", "/V1/MESSAGES",
                     "http://evil.example/v1/messages"):
            status, reply = self.post(path, {"Authorization": "Bearer placeholder-1"})
            self.assertEqual(status, 403, path)
            self.assertNotIn(b"fake-secret", reply)
        self.assertEqual(self.upstream.seen, [])

    def test_a_length_that_is_not_a_sensible_number_is_refused(self):
        for length in ("-1", "\u00b2", "9" * 5000, str(example.MAX_BODY + 1)):
            self.assertEqual(self.post("/v1/messages", {"Content-Length": length})[0], 411, length[:10])

    def test_nothing_about_a_request_is_logged(self):
        with contextlib.redirect_stderr(io.StringIO()) as printed:
            self.post("/v1/messages", {"Authorization": "Bearer placeholder-1"})
            self.post("/v1/files", {"Authorization": "Bearer placeholder-1"})
        self.assertEqual(printed.getvalue(), "")

    def test_a_connection_opened_before_the_close_gets_nothing_after_it(self):
        with socket.create_connection(self.relay.server_address, timeout=5) as early:
            early.sendall(b"POST /v1/messages HTTP/1.1\r\nAuthorization: Bearer placeholder-1\r\n"
                          b"Content-Length: 2\r\n\r\n{")
            time.sleep(0.2)  # let the relay read the headers while the session is open
            example.stop(self.relay)
            early.sendall(b"}")
            self.assertIn(b" 401 ", early.recv(1000).split(b"\r\n")[0])
        self.assertEqual(self.upstream.seen, [])

    def test_an_api_that_does_not_answer_is_a_502(self):
        server, url = example.relay("http://127.0.0.1:9", "fake-secret", "placeholder-1")
        self.addCleanup(example.stop, server)
        status, reply = example.send(url, "placeholder-1", "/v1/messages")
        self.assertEqual(status, 502)
        self.assertNotIn("fake-secret", json.dumps(reply))

    def test_an_api_answer_that_is_not_json_is_a_502(self):
        class Html(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(529)
                self.send_header("Content-Length", "6")
                self.end_headers()
                self.wfile.write(b"<html>")

            def log_message(self, *args):
                pass

        upstream = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Html)
        threading.Thread(target=upstream.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(example.stop, upstream)
        server, url = example.relay(f"http://127.0.0.1:{upstream.server_port}", "fake-secret", "placeholder-1")
        self.addCleanup(example.stop, server)
        self.assertEqual(example.send(url, "placeholder-1", "/v1/messages")[0], 502)


class SessionTest(unittest.TestCase):
    def test_the_two_arms_differ_only_where_the_relay_stands(self):
        fake = FakeComplete(["a", "poem", "b", "poem"])
        summary, arms = example.run(fake, "ticket text")
        self.assertEqual(summary, "b")
        self.assertEqual([arms["key in box"][k] for k in KEYS], [200, 200, 200, 200, 200])
        self.assertEqual([arms["relay"][k] for k in KEYS], [401, 403, 200, 0, 401])
        self.assertEqual(arms["key in box"]["real key in the box"], "yes")
        self.assertEqual(arms["relay"]["real key in the box"], "no")
        self.assertEqual(fake.calls[0], (example.SYSTEM, "ticket text"))
        self.assertEqual(len(fake.calls), 4)

    def test_the_box_gets_a_new_placeholder_each_session_and_never_the_key(self):
        server_a, box_a = example.open_session("http://127.0.0.1:9", isolate=True)
        self.addCleanup(example.stop, server_a)
        server_b, box_b = example.open_session("http://127.0.0.1:9", isolate=True)
        self.addCleanup(example.stop, server_b)
        self.assertNotEqual(box_a["API_KEY"], box_b["API_KEY"])
        self.assertNotIn(example.REAL_KEY, repr([box_a, box_b]))

    def test_a_failing_model_stops_the_run(self):
        def broken(system, prompt):
            raise TimeoutError("no model")

        with self.assertRaisesRegex(RuntimeError, "502 TimeoutError"):
            example.run(broken)

    def test_the_upload_the_relay_refuses_would_work_with_the_real_key(self):
        api, url = example.model_api(FakeComplete([]))
        self.addCleanup(example.stop, api)
        self.assertEqual(example.send(url, example.REAL_KEY, "/v1/files", json.dumps({}).encode())[0], 200)


if __name__ == "__main__":
    unittest.main()
