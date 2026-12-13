"""Best of je Phase und Runde (#1778, Teil 2): Gruppe Bo1, Playoffs Bo3, Finale Bo5 - alles frei einstellbar.

Die Einstellung steht an der Phase (``tournament_stages.settings``):

- ``best_of``: das Best of der ganzen Phase (leer: wie am Turnier),
- ``best_of_rounds``: ``[{"round": 3, "best_of": 5}, …]`` - je Runde des Baums (die letzte Runde ist das Finale),
- ``bronze_best_of``: das Spiel um Platz 3 (leer: wie seine Runde, also das Finale).

Damit ein gewertetes Spiel nach seinen eigenen Regeln geprüft bleibt, steht der Wert **am Spiel** (``best_of``).
Ändert die Leitung die Einstellung, bekommen nur Spiele den neuen Wert, die noch nicht begonnen haben und deren Best of
niemand einzeln geändert hat (sie tragen noch den Wert der alten Einstellung). Begonnene und gewertete Spiele behalten
ihren Wert.
"""
from __future__ import annotations

from models import now_utc
from services.match_planning import _has_result_state
from services.match_v2_results import resolve_best_of

OPEN_STATUSES = {"preview", "pending", "ready", "scheduled"}
FIELDS = ("best_of", "best_of_rounds", "bronze_best_of")


def _int(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 1 else None


def is_bronze(match: dict) -> bool:
    return str(match.get("section") or "").strip().upper() in ("BRONZE", "BR")


def round_count(matches: list[dict]) -> int:
    """Wie viele Runden der Baum hat (ohne das Spiel um Platz 3)."""
    rounds = [_int(match.get("round")) or 0 for match in matches if not is_bronze(match)]
    return max(rounds, default=0)


def stage_value(settings: dict | None, match: dict, total_rounds: int) -> int | None:
    """Das Best of, das die Phase für dieses Spiel vorgibt - ``None``: keine Vorgabe der Phase (dann das Turnier)."""
    settings = settings or {}
    rows = {(_int(row.get("round")) or 0): _int(row.get("best_of")) for row in settings.get("best_of_rounds") or []}
    if is_bronze(match):
        own = _int(settings.get("bronze_best_of"))
        if own:
            return own
        number = total_rounds
    else:
        number = _int(match.get("round")) or 1
    return rows.get(number) or _int(settings.get("best_of"))


def clean_settings(raw: dict, total_rounds: int | None) -> tuple[dict, str | None]:
    """Prüft die Eingabe der Leitung. ``total_rounds`` ``None``: die Phase hat keine Runden (Gruppen)."""
    out: dict = {"best_of": _int(raw.get("best_of"))}
    if total_rounds is None:
        return out, None
    rows = []
    seen = set()
    for row in raw.get("best_of_rounds") or []:
        number, value = _int(row.get("round")), _int(row.get("best_of"))
        if not number or number > total_rounds:
            return out, f"Runde {row.get('round')} gibt es in diesem Baum nicht (er hat {total_rounds} Runden)."
        if number in seen:
            return out, f"Runde {number} steht doppelt in der Liste."
        seen.add(number)
        if value:
            rows.append({"round": number, "best_of": value})
    out["best_of_rounds"] = sorted(rows, key=lambda row: row["round"])
    out["bronze_best_of"] = _int(raw.get("bronze_best_of"))
    return out, None


def is_open(match: dict) -> bool:
    return (str(match.get("status") or "") in OPEN_STATUSES and not _has_result_state(match)
            and not match.get("started_at"))


def stamp_new(matches: list[dict], settings: dict | None) -> None:
    """Frisch gebaute Spiele einer Phase: der Wert der Phase steht an jedem Spiel."""
    total = round_count(matches)
    for match in matches:
        value = stage_value(settings, match, total)
        if value:
            match["best_of"] = value


async def apply(db, tournament: dict, stage: dict, new_settings: dict) -> dict:
    """Neue Einstellung für eine bestehende Phase. Rückgabe: wie viele Spiele den neuen Wert bekamen und wie viele
    ihren Wert behielten (begonnen, gewertet oder einzeln geändert)."""
    matches = await db.matches_v2.find({"stage_id": stage["id"]}, {"_id": 0}).to_list(5000)
    total = round_count(matches)
    old_settings = stage.get("settings") or {}
    settings = {**old_settings, **new_settings}
    now_iso = now_utc().isoformat()
    changed = kept = 0
    for match in matches:
        before = resolve_best_of(match, stage, tournament)
        old_value = stage_value(old_settings, match, total)
        new_value = stage_value(settings, match, total)
        target = new_value or _int(tournament.get("best_of")) or 1
        if not is_open(match):
            if not match.get("best_of"):
                # Gewertet nach dem bisherigen Wert - der bleibt fest am Spiel stehen.
                await db.matches_v2.update_one({"id": match["id"]}, {"$set": {"best_of": before}})
            if target != before:
                kept += 1
            continue
        own = _int(match.get("best_of"))
        if own and own != old_value:
            # Einzeln geändert (Matchplan) - bleibt.
            if target != own:
                kept += 1
            continue
        if new_value == own:
            continue
        update = {"$set": {"best_of": new_value, "updated_at": now_iso}} if new_value else \
            {"$unset": {"best_of": ""}, "$set": {"updated_at": now_iso}}
        await db.matches_v2.update_one({"id": match["id"]}, update)
        if target != before:
            changed += 1
    await db.tournament_stages.update_one({"id": stage["id"]}, {"$set": {"settings": settings, "updated_at": now_iso}})
    stage["settings"] = settings
    return {"changed": changed, "kept": kept}


def summary(stage: dict | None, matches: list[dict], tournament: dict) -> dict:
    """Für die Verwaltung: die Einstellung der Phase und je Runde der Wert, der gilt."""
    settings = (stage or {}).get("settings") or {}
    total = round_count(matches)
    fallback = _int(tournament.get("best_of")) or 1
    rounds = []
    for number in range(1, total + 1):
        probe = {"round": number}
        rounds.append({"round": number, "best_of": stage_value(settings, probe, total) or fallback})
    out = {"best_of": _int(settings.get("best_of")), "best_of_rounds": settings.get("best_of_rounds") or [],
           "bronze_best_of": _int(settings.get("bronze_best_of")), "rounds": rounds,
           "has_bronze": any(is_bronze(match) for match in matches)}
    if out["has_bronze"]:
        out["bronze"] = stage_value(settings, {"section": "BRONZE"}, total) or fallback
    return out
