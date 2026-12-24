"""Wächter für jede JSON-Antwort der API (#1619, E.2, Nr. 133/137): Liga-Verfahren verlassen den Server nur gekürzt.

Ein Spiel-Datensatz trägt in ``disputes[]`` die Verfahren samt MOSS-Anforderungen, Entschuldigungsgründen, Zuständiger und Fristen.
Vollständig darf das nur die nicht befangene Leitung mit „Proteste“ oder „Ergebnisse“ sehen. Statt jede Route einzeln daran zu
erinnern, läuft **jede** JSON-Antwort unter ``/api/`` hier durch: Enthält sie kein ``"disputes"``, geht sie unverändert weiter (ein
Byte-Vergleich). Sonst kürzt ``league_procedures.guard`` jedes Spiel darin für die Person der Anfrage. Neue Routen sind damit von
selbst abgedeckt - eine vergessene Zeile in einer Route öffnet nichts mehr.

Die Person kommt aus der Anfrage, über dieselbe Abhängigkeit wie in den Routen (``auth.get_optional_user``, in Tests deren
Ersatz). Lässt sie sich nicht bestimmen, gilt die Anfrage als nicht angemeldet - es wird also gekürzt.

**Reihenfolge der Middleware:** Der Wächter liest den Inhalt der Antwort als JSON. Eine Komprimierung (``GZipMiddleware`` o. ä.)
darf deshalb nie *innerhalb* des Wächters liegen - also nie nach ihm eingehängt werden, ohne dass sie außen sitzt: Er sähe sonst
nur komprimierte Bytes, fände den Marker nicht und ließe alles durch. ``tests/test_league_procedures_leak_flow.py`` prüft die
Reihenfolge.
"""
from __future__ import annotations

import inspect
import json
import logging

from services.asgi_layers import BodyRewrite

logger = logging.getLogger("tls.procedure_guard")

MARKER = b'"disputes"'
# Diese Wege streamen ihre Antwort und kürzen selbst (mit eigenem Test) - sie werden hier nicht gepuffert:
# die Auskunft nach DSGVO schreibt tausende Zeilen und kürzt in ``league_procedures.export_view``.
SELF_GUARDED_PATHS = frozenset({"/api/dsgvo/export-my-data"})


def is_json(content_type: str | None) -> bool:
    """Jede JSON-Variante: ``application/json`` und alles auf ``+json`` (etwa ``application/problem+json``)."""
    kind = str(content_type or "").split(";", 1)[0].strip().lower()
    return kind == "application/json" or kind.endswith("+json")


async def _user_of(request) -> dict | None:
    from auth import get_optional_user

    provider = request.app.dependency_overrides.get(get_optional_user, get_optional_user)
    try:
        if "request" in inspect.signature(provider).parameters:
            return await provider(request)
        return await provider()
    except Exception:  # noqa: BLE001 - ohne erkennbare Person wird gekürzt, nie durchgelassen
        return None


class ProcedureGuard(BodyRewrite):
    """In server.py als reine ASGI-Middleware eingehängt (#1804, vorher ``@app.middleware("http")``). Gepuffert wird nur
    eine JSON-Antwort unter ``/api/`` außerhalb von ``SELF_GUARDED_PATHS``; alles andere läuft ungepuffert durch."""

    def wants(self, request) -> bool:
        return request.url.path.startswith("/api/") and request.url.path not in SELF_GUARDED_PATHS

    def wants_response(self, request, headers) -> bool:
        return is_json(headers.get("content-type"))

    async def rewrite(self, request, body: bytes) -> bytes:
        return await guarded_body(request, body)


async def guarded_body(request, body: bytes) -> bytes:
    """Der Körper einer JSON-Antwort, mit gekürzten Verfahren, wo die Person der Anfrage sie nicht ganz sehen darf."""
    if MARKER not in body:
        return body
    try:
        payload = json.loads(body)
    except ValueError:
        return body
    from database import get_db
    from services import league_procedures

    # Erst prüfen, ob überhaupt ein Verfahren mit Inhalt in der Antwort steckt - ein Zähler (``"disputes": 3``) oder schon gekürzte
    # Zeilen brauchen weder die Person der Anfrage (eine Datenbankabfrage) noch eine Kürzung.
    if not league_procedures.carries_details(payload):
        return body
    guarded = await league_procedures.guard(get_db(), payload, await _user_of(request))
    if guarded is payload or guarded == payload:
        return body
    return json.dumps(guarded, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
