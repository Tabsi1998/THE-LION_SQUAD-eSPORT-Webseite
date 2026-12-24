"""Reine ASGI-Schichten statt ``@app.middleware("http")`` (#1804).

Jede ``@app.middleware("http")``-Schicht ist eine ``BaseHTTPMiddleware``: je Anfrage eine eigene Task-Gruppe, ein
Speicher-Kanal für den Antwortkörper und ein neues Antwort-Objekt. Bei fünf Schichten waren das spürbare Grundkosten
jeder Anfrage - auch für Antworten, die keine der Schichten anfasst. Diese drei Bausteine machen dasselbe direkt auf den
ASGI-Nachrichten:

* ``RequestGate`` - prüft die Anfrage vorab und antwortet selbst (CSRF-Absage) oder lässt durch.
* ``OnResponseStart`` - sieht Status und Kopfzeilen, bevor die Antwort hinausgeht, und darf die Kopfzeilen ändern
  (Sicherheits-Kopfzeilen, Änderungsmeldung).
* ``BodyRewrite`` - puffert nur die Antworten, die sie wirklich ändern kann, und schickt sie mit neuer Länge weiter
  (PNG-Logos für die App, Wächter für Liga-Verfahren). Alles andere läuft ungepuffert durch.

Die Reihenfolge bleibt wie bei den Dekoratoren: zuletzt angemeldet = ganz außen.
"""
from __future__ import annotations

from typing import Awaitable, Callable

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request


class RequestGate:
    """``check(request)`` liefert eine Antwort (die dann statt der App antwortet) oder ``None``."""

    def __init__(self, app, check: Callable[[Request], object | None]):
        self.app = app
        self.check = check

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            rejection = self.check(Request(scope, receive))
            if rejection is not None:
                await rejection(scope, receive, send)
                return
        await self.app(scope, receive, send)


class OnResponseStart:
    """``hook(request, status_code, headers)`` läuft einmal, bevor der Beginn der Antwort hinausgeht; ``headers`` sind
    die veränderbaren Kopfzeilen dieser Antwort."""

    def __init__(self, app, hook: Callable[[Request, int, MutableHeaders], Awaitable[None]]):
        self.app = app
        self.hook = hook

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)

        async def send_after_hook(message):
            if message["type"] == "http.response.start":
                await self.hook(request, message["status"], MutableHeaders(scope=message))
            await send(message)

        await self.app(scope, receive, send_after_hook)


class BodyRewrite:
    """Grundform: ``wants(request)`` und ``wants_response(request, headers)`` entscheiden, ob gepuffert wird;
    ``rewrite(request, body)`` liefert den neuen Körper. Status und alle Kopfzeilen (auch mehrere ``Set-Cookie``)
    bleiben, nur ``content-length`` wird neu gesetzt - wie vorher das neu gebaute ``Response``-Objekt."""

    def __init__(self, app):
        self.app = app

    def wants(self, request: Request) -> bool:
        return True

    def wants_response(self, request: Request, headers: Headers) -> bool:
        return True

    async def rewrite(self, request: Request, body: bytes) -> bytes:
        return body

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        if not self.wants(request):
            await self.app(scope, receive, send)
            return
        start: dict | None = None
        chunks: list[bytes] = []
        passthrough = False

        async def buffered_send(message):
            nonlocal start, passthrough
            if passthrough:
                await send(message)
                return
            kind = message["type"]
            if kind == "http.response.start":
                if not self.wants_response(request, Headers(raw=list(message.get("headers") or []))):
                    passthrough = True
                    await send(message)
                    return
                start = message
                return
            if kind == "http.response.body" and start is not None:
                chunks.append(message.get("body", b""))
                if message.get("more_body", False):
                    return
                body = await self.rewrite(request, b"".join(chunks))
                headers = [(key, value) for key, value in start.get("headers") or [] if key.lower() != b"content-length"]
                headers.append((b"content-length", str(len(body)).encode("latin-1")))
                passthrough = True
                await send({**start, "headers": headers})
                await send({"type": "http.response.body", "body": body})
                return
            await send(message)

        await self.app(scope, receive, buffered_send)
