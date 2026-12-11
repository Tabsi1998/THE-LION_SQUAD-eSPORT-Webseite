"""Sponsorenblock „Unterstützt von“ in Vereins-Mails (#2929): dieselben Regeln wie Website und Turnier-PDFs.

Nur laufende Verträge (Wiener Tag), höchstens drei Logos, Reihenfolge nach Stufe, dann Reihenfolge und Name - ein
Bronze-Sponsor mit kleiner Reihenfolge verdrängt keinen Platin-Sponsor mehr. Der Sponsoring-Bericht nennt den Mail-Platz
nach derselben Regel. Alle Firmen sind erfunden.
"""
import pathlib
import sys
from datetime import date, datetime, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import dolibarr_policy, sponsor_report  # noqa: E402


@pytest_asyncio.fixture
async def flow(monkeypatch):
    monkeypatch.setattr(dolibarr_policy, "now_utc", lambda: datetime(2026, 9, 25, 10, 0, tzinfo=timezone.utc))
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def sponsor(sid, tier, order, **extra):
    return {"id": sid, "name": f"Firma {sid}", "tier": tier, "order_index": order, "is_active": True, "show_in_emails": True,
            "logo_url": f"/uploads/{sid}.png", **extra}


async def mail_names(flow) -> list[str]:
    from email_service import _email_sponsor_block
    block = await _email_sponsor_block()
    return [name for name in ("bronze-1", "bronze-2", "silber", "gold", "platin", "abgelaufen", "geplant", "ohne-haken") if f"/uploads/{name}.png" in block]


@pytest.mark.asyncio
async def test_mail_block_orders_by_tier_and_skips_contracts_outside_their_term(flow):
    await flow.db.sponsors.insert_many([
        sponsor("bronze-1", "bronze", 0),
        sponsor("bronze-2", "bronze", 1),
        sponsor("abgelaufen", "main", 0, contract_end="2026-09-24"),
        sponsor("geplant", "main", 0, contract_start="2026-09-26"),
        sponsor("silber", "silver", 9, contract_start="2026-01-01", contract_end="2026-09-25"),
        sponsor("gold", "gold", 5),
        sponsor("platin", "platinum", 7),
        sponsor("ohne-haken", "platinum", 0, show_in_emails=False),
    ])
    # Früher: die ersten drei nach Reihenfolge - Bronze vor Platin, der abgelaufene und der geplante Vertrag mittendrin.
    assert await mail_names(flow) == ["silber", "gold", "platin"]


@pytest.mark.asyncio
async def test_contract_day_is_the_vienna_day(flow, monkeypatch):
    await flow.db.sponsors.insert_one(sponsor("gold", "gold", 0, contract_end="2026-12-31"))
    # 31.12., 23:30 in UTC: in Wien schon der 01.01.2027 - der Vertrag ist aus, obwohl UTC noch Silvester hat.
    monkeypatch.setattr(dolibarr_policy, "now_utc", lambda: datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc))
    assert await mail_names(flow) == []
    monkeypatch.setattr(dolibarr_policy, "now_utc", lambda: datetime(2026, 12, 31, 22, 30, tzinfo=timezone.utc))
    assert await mail_names(flow) == ["gold"], "23:30 in Wien: noch der letzte Vertragstag"


@pytest.mark.asyncio
async def test_sponsor_report_names_the_mail_slot_by_the_same_rule(flow):
    await flow.db.sponsors.insert_many([
        sponsor("bronze-1", "bronze", 0),
        sponsor("bronze-2", "bronze", 1),
        sponsor("abgelaufen", "main", 0, contract_end="2026-09-24"),
        sponsor("gold", "gold", 5),
        sponsor("platin", "platinum", 7),
    ])
    today = date(2026, 9, 25)
    keys = {}
    for sid in ("bronze-1", "bronze-2", "gold", "platin"):
        doc = await flow.db.sponsors.find_one({"id": sid}, {"_id": 0})
        keys[sid] = "web:emails" in [line["key"] for line in await sponsor_report.placements(flow.db, doc, today)]
    assert keys == {"platin": True, "gold": True, "bronze-1": True, "bronze-2": False}
