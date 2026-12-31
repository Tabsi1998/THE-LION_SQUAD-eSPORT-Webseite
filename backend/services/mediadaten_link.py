"""Öffentlicher Link auf das Mediadaten-Blatt (#1956): zum Weitergeben an neue Sponsoren, mit Ablaufdatum.

- Es gibt höchstens **einen** Link. „Neuer Link“ ersetzt ihn - die alte Adresse gilt sofort nicht mehr -, „Zurückziehen“
  beendet ihn. Gespeichert wird nur der SHA-256-Hash des Schlüssels (``settings`` mit ``id = "mediadaten_link"``): wer die
  Datenbank liest, baut daraus keine Adresse. Die Verwaltung sieht die Adresse nur einmal, direkt nach dem Erzeugen.
- Der Link zeigt nur das PDF, ohne Anmeldung, ohne Cookies, ohne fremden Dienst. Die Zahlen rechnet das Blatt bei jedem
  Abruf neu; gemerkt wird der Zeitraum, den die Verwaltung beim Erzeugen gewählt hat, als feste Tage (auch bei „Dieses
  Jahr“ - der Link springt zum Jahreswechsel nicht auf ein neues, fast leeres Jahr).
- Der Schlüssel steht als Parameter ``key`` in der Adresse: nginx schreibt solche Abrufe in kein Zugriffsprotokoll, im
  Protokoll von Uvicorn kürzt ``log_safe`` ihn auf „***“.
"""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import timedelta

from models import now_utc
from services.date_text import as_utc

LINK_ID = "mediadaten_link"
PATH = "/api/mediadaten/blatt.pdf"
TOKEN_BYTES = 32
DAYS_DEFAULT = 30
DAYS_MAX = 90
# token_urlsafe(32) ergibt 43 Zeichen; alles andere ist sicher kein Schlüssel und wird gar nicht erst nachgeschlagen.
_TOKEN_SHAPE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")


def token_hash(token: str) -> str:
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def _iso(value) -> str | None:
    moment = as_utc(value)
    return moment.isoformat() if moment else None


def _live(row: dict | None, now=None) -> bool:
    expires = as_utc((row or {}).get("expires_at"))
    return bool(row and row.get("token_hash") and expires and expires > (now or now_utc()))


async def status(db) -> dict:
    """Ob es einen gültigen Link gibt, bis wann, für welchen Zeitraum und wann er zuletzt geöffnet wurde - die Adresse nie."""
    row = await db.settings.find_one({"id": LINK_ID}, {"_id": 0})
    if not _live(row):
        return {"active": False}
    return {"active": True, "created_at": _iso(row.get("created_at")), "expires_at": _iso(row.get("expires_at")),
            "last_used_at": _iso(row.get("last_used_at")), "period": dict(row.get("period") or {})}


async def issue(db, *, days: int, period: dict, actor_id: str | None) -> dict:
    """Ein neuer Link - ersetzt den alten in einem Schritt. Die Adresse gibt es nur in dieser Antwort."""
    token = secrets.token_urlsafe(TOKEN_BYTES)
    now = now_utc()
    days = max(1, min(int(days), DAYS_MAX))
    row = {"id": LINK_ID, "token_hash": token_hash(token), "created_at": now, "expires_at": now + timedelta(days=days),
           "created_by": actor_id, "last_used_at": None, "period": period}
    await db.settings.replace_one({"id": LINK_ID}, row, upsert=True)
    return {"active": True, "path": f"{PATH}?key={token}", "created_at": _iso(now), "expires_at": _iso(row["expires_at"]),
            "last_used_at": None, "period": dict(period)}


async def revoke(db) -> None:
    await db.settings.delete_many({"id": LINK_ID})


async def period_for(db, token: str) -> dict | None:
    """Der gemerkte Zeitraum zum Schlüssel - oder None (unbekannt, falsch geformt, abgelaufen oder zurückgezogen)."""
    if not _TOKEN_SHAPE.match(str(token or "")):
        return None
    row = await db.settings.find_one({"id": LINK_ID, "token_hash": token_hash(token)}, {"_id": 0})
    if not _live(row):
        return None
    await db.settings.update_one({"id": LINK_ID, "token_hash": row["token_hash"]}, {"$set": {"last_used_at": now_utc()}})
    return dict(row.get("period") or {})
