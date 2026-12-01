"""Dienstplan (#2635, Review): Die Frist für Begründungen läuft im Job ``ops_retention`` unabhängig von den anderen Schritten - bricht
ein früherer Schritt ab, werden Grund und Antwort trotzdem geleert."""
import pytest

import database
from services import duty_requests, ops_alerts, scheduler


@pytest.mark.asyncio
async def test_frist_fuer_begruendungen_laeuft_auch_wenn_ein_frueherer_schritt_scheitert(monkeypatch):
    calls: list[object] = []
    db = object()

    async def broken(_db, **_kwargs):
        raise RuntimeError("Protokoll nicht erreichbar")

    async def purge(given):
        calls.append(given)
        return 0

    monkeypatch.setattr(database, "get_db", lambda: db)
    monkeypatch.setattr(ops_alerts, "purge_old_logs", broken)
    monkeypatch.setattr(duty_requests, "purge_reasons", purge)
    await scheduler._safe_ops_retention()
    assert calls == [db]


@pytest.mark.asyncio
async def test_scheitert_die_frist_selbst_laufen_die_anderen_schritte_weiter(monkeypatch):
    seen: list[str] = []

    async def purge(_db):
        raise RuntimeError("Wünsche nicht erreichbar")

    async def logs(_db, **_kwargs):
        seen.append("logs")
        return {}

    monkeypatch.setattr(database, "get_db", lambda: object())
    monkeypatch.setattr(duty_requests, "purge_reasons", purge)
    monkeypatch.setattr(ops_alerts, "purge_old_logs", logs)
    await scheduler._safe_ops_retention()
    assert seen == ["logs"]
