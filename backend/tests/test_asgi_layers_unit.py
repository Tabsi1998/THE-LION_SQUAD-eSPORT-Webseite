"""Reine ASGI-Schichten (#1804): dieselbe Wirkung wie die früheren ``@app.middleware("http")``-Schichten, ohne deren Umweg."""
import asyncio
import pathlib
import sys

import pytest
from starlette.responses import JSONResponse, Response, StreamingResponse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services.asgi_layers import BodyRewrite, OnResponseStart, RequestGate  # noqa: E402


def http_scope(method="GET", path="/api/probe"):
    return {"type": "http", "method": method, "path": path, "headers": [], "query_string": b"",
            "server": ("testserver", 80), "scheme": "http", "root_path": ""}


async def run(app, scope):
    sent = []
    asked = []

    async def receive():
        # Einmal der (leere) Körper der Anfrage, danach bleibt die Verbindung offen - StreamingResponse lauscht darauf.
        if not asked:
            asked.append(True)
            return {"type": "http.request", "body": b"", "more_body": False}
        await asyncio.Event().wait()

    async def send(message):
        sent.append(message)

    await app(scope, receive, send)
    return sent


def body_of(sent) -> bytes:
    return b"".join(message.get("body", b"") for message in sent if message["type"] == "http.response.body")


def headers_of(sent) -> list:
    return [message for message in sent if message["type"] == "http.response.start"][0]["headers"]


class Upper(BodyRewrite):
    def wants(self, request):
        return request.url.path.startswith("/api/")

    def wants_response(self, request, headers):
        return headers.get("content-type", "").startswith("application/json")

    async def rewrite(self, request, body):
        return body.upper()


def two_cookies():
    response = JSONResponse({"name": "lion"})
    response.set_cookie("a", "1")
    response.set_cookie("b", "2")
    return response


@pytest.mark.asyncio
async def test_a_rewritten_body_keeps_status_and_every_header_with_the_new_length():
    response = two_cookies()
    response.status_code = 201
    sent = await run(Upper(response), http_scope())

    body = body_of(sent)
    assert body == '{"NAME":"LION"}'.encode("utf-8")
    start = [message for message in sent if message["type"] == "http.response.start"][0]
    assert start["status"] == 201
    headers = headers_of(sent)
    cookies = [value for key, value in headers if key == b"set-cookie"]
    assert cookies == [value for key, value in response.raw_headers if key == b"set-cookie"]
    assert [value for key, value in headers if key == b"content-length"] == [str(len(body)).encode()]


@pytest.mark.asyncio
async def test_a_streamed_json_body_is_joined_before_the_rewrite():
    async def parts():
        yield b'{"a":'
        yield b'"x"}'

    sent = await run(Upper(StreamingResponse(parts(), media_type="application/json")), http_scope())
    assert body_of(sent) == b'{"A":"X"}'
    assert [message for message in sent if message["type"] == "http.response.body"][-1].get("more_body", False) is False


@pytest.mark.asyncio
async def test_other_answers_pass_untouched_and_unbuffered():
    async def parts():
        yield b"eins"
        yield b"zwei"

    html = await run(Upper(StreamingResponse(parts(), media_type="text/html")), http_scope())
    assert body_of(html) == b"einszwei"
    assert len([message for message in html if message["type"] == "http.response.body"]) >= 2, "nicht gepuffert"

    outside = await run(Upper(JSONResponse({"a": "x"})), http_scope(path="/uploads/x"))
    assert body_of(outside) == b'{"a":"x"}'


@pytest.mark.asyncio
async def test_the_gate_answers_itself_or_lets_through():
    def check(request):
        return JSONResponse({"detail": "nein"}, status_code=403) if request.method == "POST" else None

    gate = RequestGate(Response("ok"), check=check)
    refused = await run(gate, http_scope(method="POST"))
    assert refused[0]["status"] == 403 and body_of(refused) == b'{"detail":"nein"}'
    passed = await run(gate, http_scope())
    assert passed[0]["status"] == 200 and body_of(passed) == b"ok"


@pytest.mark.asyncio
async def test_the_start_hook_sees_the_status_and_may_change_headers():
    seen = []

    async def hook(request, status_code, headers):
        seen.append((request.url.path, status_code))
        headers["X-Probe"] = "1"
        if "referrer-policy" not in headers:
            headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

    own = Response("ok", status_code=202, headers={"Referrer-Policy": "no-referrer"})
    sent = await run(OnResponseStart(own, hook=hook), http_scope())

    assert seen == [("/api/probe", 202)]
    headers = dict(headers_of(sent))
    assert headers[b"x-probe"] == b"1"
    assert headers[b"referrer-policy"] == b"no-referrer", "die strengere Regel der Route bleibt"


@pytest.mark.asyncio
async def test_other_scopes_go_straight_through():
    calls = []

    async def app(scope, receive, send):
        calls.append(scope["type"])

    async def never(*_args):
        raise AssertionError("darf nicht laufen")

    for layer in (RequestGate(app, check=never), OnResponseStart(app, hook=never), Upper(app)):
        await layer({"type": "lifespan"}, None, None)
    assert calls == ["lifespan"] * 3
