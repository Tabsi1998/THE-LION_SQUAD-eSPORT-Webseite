"""Vorfilter für das Routen-Matching (#1804): eingebundene Router, die den Pfad nicht treffen können, gleich überspringen.

Warum: FastAPI 0.167 prüft je Anfrage der Reihe nach jeden eingebundenen Router (hier rund 190) und darin jede Route - mit
Buchhaltung im Scope je Kandidat. Bei ~1600 Routen kostet das Finden einer weit hinten liegenden Route mehrere Millisekunden
CPU, bevor der Handler überhaupt läuft (Lasttest #1683: ~6 ms Grundkosten je Anfrage).

Wie: Jede Pfad-Route von Starlette/FastAPI hat einen regulären Ausdruck, der mit dem festen Pfad-Anfang beginnt (alles vor
dem ersten ``{``, siehe ``starlette.routing.compile_path``). Fängt der angefragte Pfad mit keinem der festen Anfänge der Routen
eines Routers an, kann keine davon passen - weder ganz (``FULL``) noch nur ohne passende Methode (``PARTIAL``). Der Router
antwortet dann sofort ``Match.NONE``, genau wie nach dem vollen Durchlauf. Sonst läuft das Matching wie bisher.

Was nicht gefiltert wird (Router läuft dann immer den normalen Weg): ``Host``-Routen (hängen am Host, nicht am Pfad),
Frontend-Gruppen und alles, was dieser Filter nicht kennt. Neue Routen nach dem Start (Versionsnummer des Routers) berechnen
die Anfänge neu. Passen die FastAPI-Interna nicht mehr (anderes FastAPI), bleibt alles beim Alten und eine Warnung steht im
Protokoll; der Test ``test_route_prefilter_unit`` schlägt dann an.
"""
from __future__ import annotations

import logging

from fastapi import routing as fastapi_routing
from starlette import routing as starlette_routing
from starlette._utils import get_route_path
from starlette.routing import Match

logger = logging.getLogger("tls.route_prefilter")

_PREFIX_ATTR = "_tls_route_prefixes"
_VERSION_ATTR = "_tls_route_prefixes_version"
_PATH_SCOPES = frozenset({"http", "websocket"})


def _static_prefix(path_format: object) -> str | None:
    if not isinstance(path_format, str) or not path_format.startswith("/"):
        return None
    return path_format.split("{", 1)[0]


_PATH_ROUTE_TYPES = (starlette_routing.Route, starlette_routing.WebSocketRoute, starlette_routing.Mount)


def _candidate_prefixes(candidate) -> tuple[str, ...] | None:
    """Feste Pfad-Anfänge eines Kandidaten; ``None``, wenn er sich nicht filtern lässt."""
    if isinstance(candidate, fastapi_routing._IncludedRouter):
        return router_prefixes(candidate)
    original = getattr(candidate, "original_route", None)
    if isinstance(original, fastapi_routing.APIRoute):
        prefix = _static_prefix(getattr(candidate, "path_format", None))
        return None if prefix is None else (prefix,)
    route = getattr(candidate, "starlette_route", None)
    if isinstance(route, _PATH_ROUTE_TYPES):
        prefix = _static_prefix(getattr(route, "path_format", None))
        return None if prefix is None else (prefix,)
    return None


def router_prefixes(included_router) -> tuple[str, ...] | None:
    """Alle festen Pfad-Anfänge eines eingebundenen Routers (mit Unter-Routern), je Routen-Version einmal gerechnet."""
    version = included_router.original_router._get_routes_version()
    if getattr(included_router, _VERSION_ATTR, object()) == version:
        return getattr(included_router, _PREFIX_ATTR)
    prefixes: set[str] | None = set()
    for candidate in included_router.effective_candidates():
        found = _candidate_prefixes(candidate)
        if found is None:
            prefixes = None
            break
        prefixes.update(found)
    result = None if prefixes is None else tuple(sorted(prefixes))
    setattr(included_router, _PREFIX_ATTR, result)
    setattr(included_router, _VERSION_ATTR, version)
    return result


def install() -> bool:
    """Hängt den Filter einmal vor ``_IncludedRouter.matches``. Gibt zurück, ob er aktiv ist."""
    try:
        included = fastapi_routing._IncludedRouter
        original_matches = included.matches
        fields = getattr(included, "__dataclass_fields__", {})
        if not callable(getattr(included, "effective_candidates", None)) or "original_router" not in fields:
            raise AttributeError("_IncludedRouter")
        if not callable(getattr(fastapi_routing.APIRouter, "_get_routes_version", None)):
            raise AttributeError("_get_routes_version")
    except AttributeError as exc:
        logger.warning("Routen-Vorfilter aus: FastAPI-Interna passen nicht (%s)", exc)
        return False
    if getattr(original_matches, "_tls_prefilter", False):
        return True

    def matches(self, scope):
        if scope.get("type") in _PATH_SCOPES:
            prefixes = router_prefixes(self)
            if prefixes is not None and not get_route_path(scope).startswith(prefixes):
                return Match.NONE, {}
        return original_matches(self, scope)

    matches._tls_prefilter = True  # type: ignore[attr-defined]
    matches._tls_original = original_matches  # type: ignore[attr-defined]
    included.matches = matches
    return True


def uninstall() -> None:
    """Nur für Tests: den ursprünglichen Weg wiederherstellen."""
    current = fastapi_routing._IncludedRouter.matches
    original = getattr(current, "_tls_original", None)
    if original is not None:
        fastapi_routing._IncludedRouter.matches = original
