"""Selbst-Check-in an der Station per QR (#1654) - eine Option je Turnier, Standard aus.

An jeder Station hängt ein QR-Code mit dem Code der Station (``checkin_code``). Wer zu einem aufgerufenen Spiel dort
scannt, meldet seine Anmeldung (bei Teams das ganze Team) als „angetreten“. Sind alle Anmeldungen des Spiels
angetreten, startet das Spiel von selbst - sonst bleibt es beim Aufruf mit Frist („nicht erschienen“ wie bisher).
Die Leitung sieht den Stand in der Warteschlange und kann jederzeit selbst starten, freigeben oder umlegen.

Der Stand hängt am Aufruf: ``match.self_checkin = {"called_at": …, "registration_ids": […]}``. Gilt ein neuer Aufruf
(anderes ``called_at``) oder ist das Spiel gestartet, zählt der alte Stand nicht mehr - nichts muss zurückgesetzt werden.
"""
from __future__ import annotations

import secrets

from services.match_audience import playing_ids, registrations_for_match, teams_by_id
from services.tournament_rules import tournament_event_mode

CODE_BYTES = 9
# Stationen nach außen immer ohne Code: mit ihm ließe sich aus der Ferne „angetreten“ setzen. Den Code bekommt nur, wer
# die Station bedient (``live-queue/station-code``).
WITHOUT_CODE = {"_id": 0, "checkin_code": 0}
DESPITE_QR_DETAIL = (
    "Diese Seite ist per QR angetreten. Ist sie trotzdem nicht da, bestätige „nicht erschienen“ noch einmal."
)


def enabled(tournament: dict | None) -> bool:
    """Ist der Selbst-Check-in an? Nur vor Ort und nur, wenn die Leitung ihn eingeschaltet hat."""
    return bool(tournament and tournament.get("station_self_checkin")) and tournament_event_mode(tournament) == "local"


def appeared_ids(match: dict | None) -> list[str]:
    """Die Anmeldungen, die zum laufenden Aufruf angetreten sind - leer ohne Aufruf oder bei einem älteren Aufruf."""
    record = (match or {}).get("self_checkin") or {}
    called_at = (match or {}).get("called_at")
    if not called_at or record.get("called_at") != called_at:
        return []
    return [reg_id for reg_id in record.get("registration_ids") or [] if reg_id]


def filled_ids(match: dict) -> list[str]:
    """Die besetzten Plätze des Spiels (Duell oder Lauf)."""
    if match.get("slots"):
        return [slot["registration_id"] for slot in match["slots"] if slot.get("registration_id")]
    return [reg_id for reg_id in (match.get("participant_a_id"), match.get("participant_b_id")) if reg_id]


def all_appeared(match: dict, appeared: list[str]) -> bool:
    filled = filled_ids(match)
    return bool(filled) and set(filled) <= set(appeared)


async def station_code(db, station: dict) -> str:
    """Der Code der Station für den QR-Code - einmal erzeugt, danach immer derselbe (der Aushang bleibt gültig)."""
    if station.get("checkin_code"):
        return station["checkin_code"]
    await db.stations.update_one(
        {"id": station["id"], "checkin_code": {"$exists": False}},
        {"$set": {"checkin_code": secrets.token_urlsafe(CODE_BYTES)}},
    )
    stored = await db.stations.find_one({"id": station["id"]}, {"_id": 0, "checkin_code": 1}) or {}
    return stored.get("checkin_code") or ""


async def renew_code(db, station: dict) -> str:
    """Ein neuer Code für die Station - der alte Aushang (oder ein Foto davon) gilt danach nicht mehr."""
    code = secrets.token_urlsafe(CODE_BYTES)
    await db.stations.update_one({"id": station["id"]}, {"$set": {"checkin_code": code}})
    return code


def code_matches(station: dict, code: str | None) -> bool:
    expected = station.get("checkin_code") or ""
    # Als Bytes vergleichen: ein Code mit Umlauten aus der Adresszeile ist einfach falsch, kein Absturz.
    return bool(expected and code) and secrets.compare_digest(str(expected).encode(), str(code).encode())


async def own_registration_ids(db, match: dict, user_id: str) -> list[str]:
    """Für welche Anmeldungen dieses Spiels die Person antritt - bei Teams mit Aufstellung nur die Aufgestellten."""
    registrations = await registrations_for_match(db, match)
    teams = await teams_by_id(db, registrations)
    filled = set(filled_ids(match))
    return sorted(
        reg["id"] for reg in registrations
        if reg.get("id") in filled and user_id in playing_ids(reg, teams.get(reg.get("team_id") or ""))
    )
