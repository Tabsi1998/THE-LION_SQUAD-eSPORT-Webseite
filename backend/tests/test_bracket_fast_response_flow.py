"""Turnierbaum ohne Umweg über jsonable_encoder (#1804): dieselbe Antwort, Byte für Byte, nur schneller."""
import pathlib
import sys

import pytest
import pytest_asyncio
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402

from routes import tournament_view_routes  # noqa: E402
from services.fast_json import FastJSONResponse  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


@pytest.mark.asyncio
async def test_bracket_answers_the_same_bytes_as_the_classic_path(flow, monkeypatch):
    seen = []

    class Spy(FastJSONResponse):
        def render(self, content):
            body = super().render(content)
            seen.append((body, JSONResponse(jsonable_encoder(content)).body))
            return body

    monkeypatch.setattr(tournament_view_routes, "FastJSONResponse", Spy)
    staff = await flow.add_staff()
    flow.act_as(staff)
    tournament, _users, _regs = await flow.with_participants(8, format="double_elim")
    built = await flow.post(f"/api/tournaments/{tournament['id']}/bracket/from-format")
    assert built.status_code == 200, built.text

    res = await flow.get(f"/api/tournaments/{tournament['id']}/bracket")

    assert res.status_code == 200, res.text
    assert res.headers["content-type"].startswith("application/json")
    assert len(res.json()["matches_v2"]) > 0
    assert len(seen) == 1
    fast, classic = seen[0]
    assert fast == classic
    assert res.content == fast
