"""Bausteine der Sponsor-Reichweite (#1955): Bots, DNT/GPC, Ziel-Adresse, Quellen und Summen je Zeitraum."""
import pathlib
import sys

import pytest
from mongomock_motor import AsyncMongoMockClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import sponsor_reach  # noqa: E402


@pytest.mark.parametrize("agent", ["Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/140.0 Mobile Safari/537.36",
                                   "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile Safari/604.1"])
def test_browsers_count(agent):
    assert sponsor_reach.should_count({"user-agent": agent})


@pytest.mark.parametrize("agent", ["Googlebot/2.1", "bingbot/2.0", "Discordbot/2.0", "WhatsApp/2.23", "python-requests/2.32",
                                   "Mozilla/5.0 HeadlessChrome/140.0", "Mozilla/5.0 (compatible; YandexBot/3.0)", ""])
def test_bots_do_not_count(agent):
    assert not sponsor_reach.should_count({"user-agent": agent})


def test_opt_out_signals():
    browser = {"user-agent": "Mozilla/5.0 Firefox/140.0"}
    assert not sponsor_reach.should_count({**browser, "dnt": "1"})
    assert not sponsor_reach.should_count({**browser, "sec-gpc": "1"})
    assert sponsor_reach.should_count({**browser, "dnt": "0"})


@pytest.mark.parametrize("link, expected", [
    ("https://probefirma.example/seite?a=1", "https://probefirma.example/seite?a=1"),
    ("http://probefirma.example", "http://probefirma.example"),
    ("  https://probefirma.example  ", "https://probefirma.example"),
    ("javascript:alert(1)", None), ("//fremd.example", None), ("probefirma.example", None),
    ("https://", None), ("https://a.example/\r\nSet-Cookie: x", None), (None, None),
])
def test_safe_target(link, expected):
    assert sponsor_reach.safe_target(link) == expected


def test_clean_source():
    assert sponsor_reach.clean_source("Home") == "home"
    assert sponsor_reach.clean_source("irgendwas") == "other"
    assert sponsor_reach.clean_source(None) == "other"
    assert set(sponsor_reach.SOURCE_LABELS) == {*sponsor_reach.SOURCES, sponsor_reach.OTHER_SOURCE}


@pytest.mark.asyncio
async def test_totals_sum_per_source_within_the_period():
    db = AsyncMongoMockClient()["reach"]
    await db[sponsor_reach.COLLECTION].insert_many([
        {"sponsor_id": "s1", "day": "2026-01-10", "kind": "click", "source": "home", "count": 3},
        {"sponsor_id": "s1", "day": "2026-02-01", "kind": "click", "source": "footer", "count": 2},
        {"sponsor_id": "s1", "day": "2026-03-01", "kind": "click", "source": "home", "count": 5},
        {"sponsor_id": "s2", "day": "2026-02-01", "kind": "click", "source": "home", "count": 9},
    ])
    result = await sponsor_reach.totals(db, "s1", start="2026-01-01", end="2026-02-28")
    assert result == {"total": 5, "by_source": {"home": 3, "footer": 2}, "first_day": "2026-01-10"}
    assert (await sponsor_reach.totals(db, "s1"))["total"] == 10
    assert await sponsor_reach.totals(db, "leer") == {"total": 0, "by_source": {}, "first_day": None}


@pytest.mark.asyncio
async def test_count_rejects_unknown_kind():
    db = AsyncMongoMockClient()["reach"]
    with pytest.raises(ValueError):
        await sponsor_reach.count(db, "s1", "view", "home")
