---
title: The agent never holds your login: a relay outside its box
date: 2026-12-28
related: credential_isolation, guardrails, prompt_injection_defences
ref: ticket-to-pr, the login relay | https://github.com/ljammula/ticket-to-pr/blob/main/local/README.md#the-login-relay
ref: ticket-to-pr, relay.py | https://github.com/ljammula/ticket-to-pr/blob/main/local/egress/relay.py
---
ticket-to-pr runs a coding agent in a container. The agent needs your Claude or Codex sign-in to call its model, and the same container runs the tests and package installs of a change nobody has reviewed yet. Anything in that container can read what the container holds. So the sign-in is not put there.

- Before each agent session the runner starts a second, small container: the relay. Only it gets the real token.
- The agent's container gets a made-up placeholder for that session and the relay's address (for Claude Code, ANTHROPIC_BASE_URL).
- The relay checks the placeholder, then the method and path (for Claude: POST /v1/messages and POST /v1/messages/count_tokens), then sends the call to one host with the real token.
- The container has no route to that host of its own, unless an allow-list file adds it. The relay is stopped before the checks on the change run.

Two halves make it work. The relay keeps your key out of the box. The missing direct route means a key that someone else brings into the box cannot reach that API either, so your code cannot be sent to their account there. Other hosts the box may reach, such as a package registry that accepts uploads, are still a way out.

What it does not stop: while the session runs, code in the container can call the model through the relay, on your subscription, and whatever it puts in the prompt leaves the box. The relay does not read the calls, so a call may also ask for the model API's own web tools, which reach sites your network lock never sees. It also protects only the credentials it holds. The code, the data and any other secret in the container are as exposed as before.

What it costs: the client is talking to an address that is not the real API. Claude Code then skips some beta features and part of its prompt caching. Codex has no web search tool behind the relay. The relay never refreshes a sign-in, so the token has to outlast the run.

Where it does not apply yet in ticket-to-pr: only the Claude and Codex agents use the relay. The other agents still hold their own sign-in in the box, and so does the agent on GitHub Actions. Turning the relay off (TP_LOGIN_RELAY=off) or the network lock off (TP_EGRESS=off) puts the sign-in back in the box.

The example on the pattern page is the same idea in one file, and simpler. It builds a brand new request, copies only the body and refuses a query string. The real relay streams answers back, accepts a plain query string, and passes on the client's other headers minus a list of ones it drops, because real clients need some of them. A strict copy is easier to reason about; a drop list is easier to live with, and has to be kept right.

Ideas for going further, none of them in ticket-to-pr today: a limit on calls or tokens per session, and a check of what a call asks for, such as refusing the API's web tools.
