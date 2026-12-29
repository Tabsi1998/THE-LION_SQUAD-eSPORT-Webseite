"""Selbst-Check-in an der Station per QR (#1654) - Option je Turnier (``station_self_checkin``), Standard aus.

- ``GET /tournaments/{tid}/live-queue/station-code?station_id=``: der QR-Weg der Station für den Aushang. Wer die
  Station bedienen darf (wie Aufrufen und Starten).
- ``POST /tournaments/{tid}/live-queue/station-code/renew``: ein neuer Code für die Station - der alte Aushang gilt
  dann nicht mehr (etwa, wenn der Code fotografiert herumgeht). Dieselben Rechte.
- ``GET /tournaments/{tid}/station-checkin/{station_id}?code=``: was an der Station aufgerufen ist und wer schon
  angetreten ist - für die Seite hinter dem QR-Code (angemeldet).
- ``POST /tournaments/{tid}/station-checkin/{station_id}``: „Ich bin da“ - setzt die eigene Anmeldung (bei Teams das
  Team) auf angetreten. Sind alle da, startet das Spiel wie mit „Starten“ der Leitung. Noch einmal scannen ist harmlos.

Ohne die Option bleibt alles wie bisher: die Wege antworten 409, die Leitung ruft auf und startet selbst.
"""
from __future__ import annotations

import logging

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from auth import get_current_user
from database import get_db
from models import new_id, now_utc
from routes.station_routes import _assign_match_to_station, _tournament_lock
from routes.tournament_common import _ensure_tournament_unlocked, _resolve_tid
from routes.tournament_live_routes import _check_open, _check_station, _own_station, _running, _station_context, _station_name
from routes.tournament_router import router
from services import station_checkin
from services.match_calls import CALL_OPEN_STATUSES
from services.log_safe import log_safe

logger = logging.getLogger("tls.stations")

OFF_DETAIL = "Selbst-Check-in ist bei diesem Turnier aus – bitte bei der Turnierleitung melden."
CODE_DETAIL = "Dieser QR-Code gehört nicht zu dieser Station. Bitte den Code an der Station scannen."
NOT_YOURS_DETAIL = "An dieser Station ist gerade nicht dein Spiel aufgerufen."


class StationCheckin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)


def _path(tournament: dict, station_id: str, code: str) -> str:
    return f"/tournaments/{tournament.get('slug') or tournament['id']}/antreten/{station_id}?code={code}"


@router.get("/{tid}/live-queue/station-code")
async def station_checkin_code(tid: str, station_id: str, me: dict = Depends(get_current_user)):
    """Der QR-Weg einer Station - nur für die, die die Station bedienen dürfen."""
    db, tournament, station = await _station_context(tid, station_id, me)
    code = await station_checkin.station_code(db, station)
    return {
        "enabled": station_checkin.enabled(tournament),
        "station_id": station["id"],
        "station_text": _station_name(station),
        "path": _path(tournament, station["id"], code),
    }


class StationCodeRenew(BaseModel):
    model_config = ConfigDict(extra="forbid")

    station_id: str = Field(min_length=1, max_length=120)


@router.post("/{tid}/live-queue/station-code/renew")
async def station_checkin_code_renew(tid: str, body: StationCodeRenew, me: dict = Depends(get_current_user)):
    """Neuer Code für den Aushang: der alte QR-Code (auch ein Foto oder ein weitergeschickter Link) zählt nicht mehr."""
    db, tournament, station = await _station_context(tid, body.station_id, me)
    code = await station_checkin.renew_code(db, station)
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "station.checkin_code.renewed", "target_id": tournament["id"], "actor_id": me["id"],
        "created_at": now_utc().isoformat(), "data": {"station_id": station["id"]},
    })
    return {
        "enabled": station_checkin.enabled(tournament),
        "station_id": station["id"],
        "station_text": _station_name(station),
        "path": _path(tournament, station["id"], code),
    }


async def _checkin_context(tid: str, station_id: str, code: str | None) -> tuple:
    db = get_db()
    tournament_id = await _resolve_tid(tid)
    tournament = await db.tournaments.find_one({"id": tournament_id}, {"_id": 0, "creation_key": 0, "billing": 0})
    if not tournament:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    station = await db.stations.find_one({"id": station_id}, {"_id": 0})
    if not _own_station(station, tournament):
        raise HTTPException(status_code=404, detail="Station nicht gefunden")
    if not station_checkin.code_matches(station, code):
        raise HTTPException(status_code=403, detail=CODE_DETAIL)
    tournament = await _holding_tournament(db, tournament, station)
    if not station_checkin.enabled(tournament):
        raise HTTPException(status_code=409, detail=OFF_DETAIL)
    return db, tournament, station


async def _holding_tournament(db, tournament: dict, station: dict) -> dict:
    """Das Turnier, dessen Spiel die Station gerade hält. Eine geteilte Event-Station (#1801) trägt nur einen
    Aushang - gedruckt aus dem Cockpit irgendeines Turniers des Events. Ruft dort ein anderes Turnier des Events auf,
    gelten dessen Spiel und dessen Option, nicht das Turnier in der Adresse. Hält die Station nichts, bleibt es beim
    Turnier der Adresse."""
    match = await _held_match(db, station)
    other_id = (match or {}).get("tournament_id")
    if not other_id or other_id == tournament["id"]:
        return tournament
    other = await db.tournaments.find_one({"id": other_id}, {"_id": 0, "creation_key": 0, "billing": 0})
    return other if other and _own_station(station, other) else tournament


async def _names(db, ids: list[str]) -> dict[str, str]:
    rows = await db.tournament_registrations.find(
        {"id": {"$in": ids}}, {"_id": 0, "id": 1, "display_name": 1, "ingame_name": 1, "team_name": 1},
    ).to_list(len(ids) + 5)
    return {row["id"]: row.get("display_name") or row.get("ingame_name") or row.get("team_name") or "Teilnehmer" for row in rows}


async def _view(db, tournament: dict, station: dict, match: dict | None, me: dict) -> dict:
    """Der Stand an der Station aus Sicht dieser Person: wer aufgestellt ist, wer schon da ist, ob es läuft."""
    base = {"tournament": {"id": tournament["id"], "slug": tournament.get("slug"), "title": tournament.get("title")},
            "station_text": _station_name(station), "state": "idle", "match_id": None, "lineup": [], "mine": False}
    if not match or match.get("tournament_id") != tournament["id"]:
        return base
    mine = await station_checkin.own_registration_ids(db, match, me["id"])
    if _running(match):
        state = "running"
    elif match.get("called_at") and str(match.get("status") or "pending") in CALL_OPEN_STATUSES:
        state = "called"
    else:
        return base
    filled = station_checkin.filled_ids(match)
    appeared = set(station_checkin.appeared_ids(match)) if state == "called" else set(filled)
    names = await _names(db, filled)
    return {
        **base,
        "state": state,
        "match_id": match["id"],
        "match_key": match.get("match_key"),
        "mine": bool(mine),
        # Wer schon da ist, steht vorne - so „rückt der Name vor“, wenn jemand scannt.
        "lineup": sorted(
            ({"registration_id": reg_id, "name": names.get(reg_id) or "Teilnehmer", "appeared": reg_id in appeared,
              "own": reg_id in mine} for reg_id in filled),
            key=lambda row: not row["appeared"],
        ),
    }


def _may_start(station: dict, match: dict) -> bool:
    """Die Spiel- und Stationsregeln von „Starten“ der Leitung (``_check_open`` und ``_check_station``) - verletzt,
    bleibt es beim Aufruf. So startet zum Beispiel kein Spiel, in dem nach dem Aufruf ein Platz wieder frei geworden
    ist. Die übrigen Prüfungen von „Starten“ sind hier schon erfüllt: Vor Ort gilt, weil nur ein Vor-Ort-Spiel
    aufgerufen werden kann und ``station_checkin.enabled`` nur vor Ort an ist; eine andere Station kann das Spiel
    nicht halten (``_held_elsewhere``), weil der Scan nur das Spiel zählt, das genau diese Station hält."""
    try:
        _check_open(match)
        _check_station(station, match)
    except HTTPException:
        return False
    return True


async def _held_match(db, station: dict) -> dict | None:
    held = station.get("current_match_id")
    return await db.matches_v2.find_one({"id": held}, {"_id": 0}) if held else None


@router.get("/{tid}/station-checkin/{station_id}")
async def station_checkin_view(tid: str, station_id: str, code: str | None = None, me: dict = Depends(get_current_user)):
    db, tournament, station = await _checkin_context(tid, station_id, code)
    return await _view(db, tournament, station, await _held_match(db, station), me)


@router.post("/{tid}/station-checkin/{station_id}")
async def station_checkin_scan(tid: str, station_id: str, body: StationCheckin, me: dict = Depends(get_current_user)):
    """Angetreten: die eigene Anmeldung zum laufenden Aufruf - sind alle da, startet das Spiel."""
    db, tournament, _station = await _checkin_context(tid, station_id, body.code)
    await _ensure_tournament_unlocked(db, tournament["id"])
    started = False
    replay = False
    async with _tournament_lock(db, tournament["id"]):
        station = await db.stations.find_one({"id": station_id}, {"_id": 0}) or {}
        match = await _held_match(db, station)
        if not match or match.get("tournament_id") != tournament["id"]:
            raise HTTPException(status_code=409, detail=NOT_YOURS_DETAIL)
        mine = await station_checkin.own_registration_ids(db, match, me["id"])
        if not mine:
            raise HTTPException(status_code=403, detail=NOT_YOURS_DETAIL)
        if _running(match):
            replay = True
        elif not match.get("called_at") or str(match.get("status") or "pending") not in CALL_OPEN_STATUSES:
            raise HTTPException(status_code=409, detail=NOT_YOURS_DETAIL)
        else:
            before = station_checkin.appeared_ids(match)
            appeared = sorted(set(before) | set(mine))
            replay = set(mine) <= set(before)
            if not replay:
                written = await db.matches_v2.update_one(
                    {"id": match["id"], "called_at": match["called_at"]},
                    {"$set": {"self_checkin": {"called_at": match["called_at"], "registration_ids": appeared,
                                               "updated_at": now_utc().isoformat()}}},
                )
                if not written.matched_count:
                    # Der Aufruf hat sich inzwischen geändert - nichts zählen, nichts starten.
                    raise HTTPException(status_code=409, detail=NOT_YOURS_DETAIL)
                match = {**match, "self_checkin": {"called_at": match["called_at"], "registration_ids": appeared}}
            if station_checkin.all_appeared(match, appeared) and _may_start(station, match):
                await _assign_match_to_station(db, station, match, "matches_v2", start_now=True)
                started = True
    if started or not replay:
        await db.audit_logs.insert_one({
            "id": new_id(), "action": "match.started" if started else "match.self_checkin",
            "target_id": tournament["id"], "actor_id": me["id"], "created_at": now_utc().isoformat(),
            "data": {"match_id": match.get("id"), "match_key": match.get("match_key"), "station_id": station_id,
                     "registration_ids": mine, "self_checkin": True},
        })
    if started:
        logger.info("Selbst-Check-in: Spiel %s an Station %s gestartet", log_safe(match.get("id")), log_safe(station_id))
    stored = await db.matches_v2.find_one({"id": match["id"]}, {"_id": 0}) or match
    return {"ok": True, "idempotent_replay": replay, "started": started,
            **await _view(db, tournament, station, stored, me)}
