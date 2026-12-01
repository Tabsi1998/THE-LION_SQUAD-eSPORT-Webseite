"""Tage mit der LionsAPP aus den Sitzungsdaten der App - ein Blatt-Modul für den Zähler „App-Nutzer“
(services/achievement_counters.py) und den Auslöser am Server (services/achievement_triggers.py).

Erneuerte Zugänge der App stehen bis zu ihrem Ablauf in ``refresh_tokens`` (je Erneuerung eine Zeile mit
``client: mobile``), ``auth_sessions`` kennt je Gerät Beginn und letzte Aktivität. Gezählt wird der Tag in Wien.
"""
from __future__ import annotations

from zoneinfo import ZoneInfo

from services.date_text import as_utc

APP_CLIENT = "mobile"
VIENNA = ZoneInfo("Europe/Vienna")


def vienna_day(value) -> str | None:
    """Der Tag (Wien) eines gespeicherten Zeitpunkts - ``None`` ohne gültigen Wert."""
    moment = as_utc(value)
    return moment.astimezone(VIENNA).date().isoformat() if moment else None


async def app_session_days(db, user_id: str) -> set[str]:
    """Die Tage (Wien), an denen die App eine Sitzung begonnen, erneuert oder benutzt hat."""
    days: set[str] = set()
    async for row in db.refresh_tokens.find({"user_id": user_id, "client": APP_CLIENT}, {"_id": 0, "created_at": 1}):
        day = vienna_day(row.get("created_at"))
        if day:
            days.add(day)
    async for row in db.auth_sessions.find({"user_id": user_id, "client": APP_CLIENT}, {"_id": 0, "created_at": 1, "last_active": 1}):
        for field in ("created_at", "last_active"):
            day = vienna_day(row.get(field))
            if day:
                days.add(day)
    return days
