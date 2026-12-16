"""Schnelle JSON-Antwort (#1804): dasselbe Ergebnis wie FastAPIs ``jsonable_encoder`` + ``JSONResponse``, ohne Umweg."""
import json
import math
import pathlib
import sys
from datetime import date, datetime, timezone
from enum import Enum

import pytest
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services.fast_json import FastJSONResponse, dumps  # noqa: E402


class Farbe(Enum):
    ROT = "rot"


class Spiel(BaseModel):
    id: str
    runde: int


def classic(content) -> bytes:
    return JSONResponse(jsonable_encoder(content)).body


def test_same_bytes_as_the_classic_path_for_plain_data():
    content = {"name": "Löwen-Cup ü", "matches": [{"id": "a", "round": 1, "score": [2, 1], "ok": True, "note": None}],
               "f": 1.5, "nested": {"x": {"y": []}}, "tuple": (1, 2)}
    assert dumps(content) == classic(content)
    assert FastJSONResponse(content).body == classic(content)


def test_unusual_values_go_through_jsonable_encoder():
    content = {"at": datetime(2026, 12, 13, 10, 0, tzinfo=timezone.utc), "day": date(2026, 12, 13),
               "colour": Farbe.ROT, "match": Spiel(id="m1", runde=2), "keys": {"b"}}
    assert json.loads(dumps(content)) == json.loads(classic(content))


def test_nan_is_refused_like_before():
    with pytest.raises(ValueError):
        dumps({"x": math.nan})


def test_keys_json_does_not_know_fall_back_to_the_classic_path():
    """QA-Hinweis zu #2983: ``default`` greift nicht für Schlüssel - ein Datum als Schlüssel darf kein Fehler werden."""
    content = {"by_day": {date(2026, 12, 13): 3}, Farbe.ROT: "x"}
    assert dumps(content) == classic(content)
