"""Schnelle JSON-Antwort für große, reine Lese-Antworten (#1804).

FastAPI schickt jeden zurückgegebenen ``dict`` erst durch ``jsonable_encoder`` - einen rekursiven Gang in Python über
jedes Feld. Beim Turnierbaum war das im Lasttest die Hälfte der Rechenzeit. Diese Antwort übergibt den Inhalt direkt an
``json.dumps`` (in C) mit denselben Einstellungen wie ``JSONResponse``; nur Werte, die ``json`` nicht kennt (Datum,
Menge, Pydantic-Modell …), gehen einzeln über ``jsonable_encoder`` - das Ergebnis bleibt gleich.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse


def _fallback(value: Any) -> Any:
    if isinstance(value, (set, frozenset)):
        return list(value)
    return jsonable_encoder(value)


def _dumps(content: Any, **extra) -> bytes:
    return json.dumps(content, ensure_ascii=False, allow_nan=False, indent=None, separators=(",", ":"),
                      **extra).encode("utf-8")


def dumps(content: Any) -> bytes:
    try:
        return _dumps(content, default=_fallback)
    except TypeError:
        # Schlüssel, die ``json`` nicht kennt (Datum, Enum …), fängt ``default`` nicht ab - dann wie bisher der volle Weg.
        return _dumps(jsonable_encoder(content))


class FastJSONResponse(JSONResponse):
    def render(self, content: Any) -> bytes:
        return dumps(content)
