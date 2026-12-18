"""Prüfung vor der Veröffentlichung einer Season (``season_readiness``, #2207, Paket C.2 - Vertrag in docs/LIGA.md).

Eine Liste im Klartext: **Probleme** halten das Veröffentlichen auf (von „aus“ oder der Vorschau „Nur Liga-Leitung“ auf Mitglieder oder
Öffentlich, 409), **Warnungen** nicht. Geprüft wird
immer der Stand, der gespeichert werden soll (``season`` darf ungespeicherte Änderungen tragen). Notausnahme: der Superadmin mit Grund
(``override``). Kein Wert eines Titels steht hier.
"""
from __future__ import annotations

from datetime import datetime, timezone

from services import game_maps, game_modes, league_late, league_participants, league_pool_check, league_veto_fit, league_veto_rules, map_pools
from services.league_scope import ONLY_LEAGUE
from services.log_safe import log_safe
from services.permissions import is_superadmin
from services.date_text import as_utc
from services import league_division_name

OVERRIDE_MIN = 5
OVERRIDE_MAX = 500
# „Nur Liga-Leitung“ (admins) ist Vorschau und wird nicht geprüft (Entscheidung zu #2207). Veröffentlicht ist erst, was Mitglieder
# oder alle sehen.
PUBLISHED = ("members", "public")
BLOCKED_HEAD = "Veröffentlichen geht noch nicht: "
OVERRIDE_MISSING = ("Für die Notausnahme bitte einen Grund angeben (mindestens 5 Zeichen) – er steht im Protokoll.")
OVERRIDE_ONLY_SUPERADMIN = " Nur der Superadmin kann mit Grund trotzdem veröffentlichen."


def _item(code: str, text: str) -> dict:
    return {"code": code, "text": text}


def _moment(value) -> datetime | None:
    """Ein gespeicherter Zeitpunkt in UTC - ohne Zone gilt die Wiener Uhr (#1568, ``date_text.as_utc``)."""
    return as_utc(value)


def publishing(before: str | None, after: str | None) -> bool:
    """Wird die Season gerade veröffentlicht? Von „aus“, der Vorschau „Nur Liga-Leitung“ oder neu auf Mitglieder oder Öffentlich."""
    return (before or "off") not in PUBLISHED and after in PUBLISHED


async def _rules_items(db, league: dict, season: dict) -> list[tuple[str, dict]]:
    from services import league_rules

    state = await league_rules.rules_state(db, league, season)
    if state["current"]:
        return []
    if state["upcoming"]:
        return [("warning", _item("rules_upcoming", f"Das Regelwerk gilt erst ab {state['upcoming'].get('valid_from')} – "
                                                     "bis dahin gibt es keine gültige Fassung."))]
    return [("problem", _item("rules_missing", "Es gibt kein veröffentlichtes Regelwerk für die Season oder die Liga. Ein Regeltext "
                                               "allein reicht nicht – ohne Regelwerk geht auch keine Selbstanmeldung."))]


def after_start_text(closes: datetime) -> str:
    """„Anmeldung läuft nach Season-Start weiter (bis Sa 20. März 2027 · 18:00).“ - Ende in Wiener Zeit, wie im Frontend."""
    from services.date_text import format_moment

    return f"Anmeldung läuft nach Season-Start weiter (bis {format_moment(closes)})."


def _application_items(season: dict) -> list[tuple[str, dict]]:
    opens, closes = _moment(season.get("application_opens_at")), _moment(season.get("application_closes_at"))
    if not opens or not closes:
        return [("warning", _item("application_none", "Kein Anmeldefenster: Co-Teams können sich nicht selbst anmelden, die Leitung "
                                                      "teilt sie zu."))]
    out = []
    start = _moment(season.get("start_date"))
    # Nachmeldefrist (#2422, Nr. 184): wirksam ist min(Fenster, Start + Frist), außer die Leitung hat mit Grund verlängert.
    closes = league_late.effective_closes(season) or closes
    if start and closes > start:
        # Nachmeldung (Entscheidung Nr. 180, #1632): erlaubt, etwa für nachrückende Teams - ein Hinweis, keine Sperre.
        out.append(("warning", _item("application_after_start", f"{after_start_text(closes)} Nachgemeldete Co-Teams teilt die "
                                                                "Leitung einer Staffel zu; ihre Spiele trägt sie nach Vorschau nach.")))
    if league_late.capped(season):
        days = league_late.late_days(season)
        out.append(("warning", _item("application_late_cap", f"Das Anmeldefenster reicht über die Nachmeldefrist hinaus ({days} Tage nach dem "
                                                             "Start). Die Anmeldung schließt darum schon früher, das Fenster bleibt gespeichert.")))
    if closes <= datetime.now(timezone.utc):
        out.append(("warning", _item("application_closed", "Das Anmeldefenster ist schon vorbei.")))
    return out


def _pool_state_items(pool: dict | None, game: dict | None, order: list, maps: dict) -> list[tuple[str, dict]]:
    out = []
    modes = {mode["mode"]: mode for mode in (game or {}).get("match_modes") or [] if isinstance(mode, dict) and mode.get("mode")}
    flagged: list[str] = []
    for key in [*[group.get("mode") for group in (pool or {}).get("modes") or []], *order]:
        mode = modes.get(key)
        if mode and game_modes.status_of(mode) != game_modes.ACTIVE and key not in flagged:
            flagged.append(key)
            out.append(("warning", _item("inactive_mode", f"Der Modus „{mode.get('label') or key}“ ist "
                                                          f"{game_modes.STATUS_WORDS[game_modes.status_of(mode)]}.")))
    seen: set = set()
    for group in (pool or {}).get("modes") or []:
        for item in group.get("maps") or []:
            map_id = item.get("map_id")
            if map_id in seen:
                continue
            seen.add(map_id)
            row = maps.get(map_id)
            if not row:
                out.append(("warning", _item("inactive_map", f"Die Map „{item.get('name')}“ gibt es in der Bibliothek nicht mehr.")))
            elif game_maps.status_of(row) != game_maps.ACTIVE:
                out.append(("warning", _item("inactive_map", f"Die Map „{item.get('name')}“ ist "
                                                             f"{game_maps.STATUS_WORDS[game_maps.status_of(row)]}.")))
    return out


def _veto_items(season: dict, gaps: list[str], pool: dict | None, game: dict | None) -> list[tuple[str, dict]]:
    """Veto (D.3, #1618): die gespeicherte Vorlage gegen den geltenden Pool, Best of und Modusfolge - nur, wenn sie an ist."""
    raw = season.get("veto_rules")
    if not isinstance(raw, dict) or not raw.get("enabled"):
        return []
    try:
        rules = league_veto_rules.normalize(raw)
    except league_veto_rules.VetoProblem as problem:
        return [("problem", _item("veto_invalid", f"Veto: {problem.detail}"))]
    labels = {mode["mode"]: mode["label"] for mode in game_maps.game_modes(game)}
    best_of = int(season.get("best_of") or 1)
    out: list[tuple[str, dict]] = [
        ("problem", _item("veto_invalid", f"Veto: {text}"))
        for text in league_veto_rules.template_problems(rules, pool=pool, best_of=best_of, order=season.get("game_mode_order"),
                                                        repeat=season.get("map_repeat") or "other_mode", labels=labels)]
    if not isinstance(season.get("checkin_rules"), dict):
        out.append(("problem", _item("veto_without_checkin", "Das Veto braucht den Check-in – bitte den Kasten „Check-in vor dem Spiel“ "
                                                            "einmal speichern.")))
    # Liga N mit eigenem Best of (Nr. 106 mit Nr. 200): nur, wo die Vorlage der Staffel nicht passt (``league_veto_fit.division_veto_gaps``).
    out.extend(("warning", _item("veto_division_mismatch", text)) for text in gaps)
    return out


def _weeks_text(weeks: list[int]) -> str:
    names = [str(week) for week in weeks]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} und {names[-1]}"


async def _veto_preset_items(db, season: dict, divisions: list[dict], pool: dict | None, game: dict | None) -> list[tuple[str, dict]]:
    """Vorgabe der Woche (#2326): Wochen, in denen sie fehlt oder nicht mehr zum Pool passt - eine Warnung, kein Hindernis: Die Leitung
    darf sie Woche für Woche eintragen, nur beginnt das Veto in einer Woche ohne Vorgabe nicht."""
    from services import league_veto

    raw = season.get("veto_rules")
    if not isinstance(raw, dict) or not raw.get("enabled"):
        return []
    try:
        rules = league_veto_rules.normalize(raw)
    except league_veto_rules.VetoProblem:
        return []
    if not league_veto_rules.preset_steps(rules["steps"]):
        return []
    active = [row for row in divisions if (row.get("status") or "active") == "active"]
    labels = {mode["mode"]: mode["label"] for mode in game_maps.game_modes(game)}
    rows = league_veto.presets_overview(rules, league_veto_rules.presets_of(season.get("veto_presets")),
                                        await league_veto.preset_weeks(db, season, active), pool=pool,
                                        repeat=season.get("map_repeat") or "other_mode", labels=labels)
    if not rows:
        return []
    weeks = [row["week"] for row in rows]
    return [("warning", _item("veto_preset_missing", f"Veto: Für Spielwoche {_weeks_text(weeks)} steht die Vorgabe der Woche noch nicht – "
                                                     "dort beginnt das Veto erst, wenn sie eingetragen ist."))]


async def season_readiness(db, league: dict, season: dict, user: dict | None = None) -> dict:
    """Die Prüfung für ``season`` (auch mit ungespeicherten Änderungen). Siehe Modulkopf und docs/LIGA.md."""
    items: list[tuple[str, dict]] = []
    if league_participants.is_solo(league):
        # Solo-Liga (#1629, Nr. 297): ganz oben, damit niemand eine Liga veröffentlicht, ohne zu wissen, dass sie noch nicht spielt.
        items.append(("warning", _item("solo_operations_follow", league_participants.READINESS_FOLLOWS)))
    game = await db.games.find_one({"id": league.get("game_id")}, {"_id": 0}) if league.get("game_id") else None
    divisions = await league_pool_check.divisions_of(db, season["id"])
    raw = await map_pools.current(db, "league_season", season["id"])
    pool = map_pools.valid_for(raw, league.get("game_id"))
    order = [mode for mode in season.get("game_mode_order") or [] if mode]
    need = league_pool_check.requirements(season, divisions, pool, game)
    if not raw:
        items.append(("problem", _item("pool_missing", "Die Season hat keinen Map-Pool – ohne ihn kann niemand mit Maps melden.")))
    elif not pool:
        items.append(("problem", _item("pool_stale", "Der Map-Pool gehört zu einem anderen Spiel – bitte neu wählen.")))
    else:
        items += [("problem", _item("pool_too_small", text)) for text in league_pool_check.pool_problems(season, divisions, pool, game)]
        missing = [mode for mode in dict.fromkeys(order) if mode not in {group.get("mode") for group in pool.get("modes") or []}]
        labels = {mode["mode"]: mode["label"] for mode in game_maps.game_modes(game)}
        for mode in missing:
            items.append(("problem", _item("mode_order_missing", f"Der Modus „{labels.get(mode) or mode}“ aus „Modus je Map“ fehlt im "
                                                                 "Map-Pool.")))
    problem = league_pool_check.order_length_problem(order, need["max_maps"])
    if problem:
        items.append(("problem", _item("mode_order_length", problem)))
    items += await _rules_items(db, league, season)
    active = [row for row in divisions if (row.get("status") or "active") == "active"]
    if not active:
        items.append(("problem", _item("divisions_missing", "Die Season hat noch keine Liga N – darin entstehen die Staffeln.")))
    else:
        with_staffel = set(await db.tournaments.distinct("league_context.division_id",
                                                         {"league_context.season_id": season["id"], "league_context.kind": None, **ONLY_LEAGUE}))
        for division in sorted(active, key=lambda row: int(row.get("level") or 0)):
            if division["id"] not in with_staffel:
                items.append(("problem", _item("staffel_missing", f"{league_division_name.division_name(division)} hat noch keine Staffel.")))
    items += _application_items(season)
    # Zu wenige für den Spielplan (#2607, Nr. 302): nur eine Warnung, sobald die Anmeldung zu ist - keine Mindestzahl, nie automatisch abgesagt.
    from services import league_season_cancel

    if season.get("id"):
        items += [("warning", _item("entries_short", row["text"])) for row in await league_season_cancel.entry_shortfall(db, season)]
        # Absage zurückgenommen (#2745): Solange die alten Termine in der Vergangenheit liegen, erinnert die Prüfung an neue.
        old_dates = await league_season_cancel.restored_dates_warning(db, season)
        if old_dates:
            items.append(("warning", _item("restored_dates", old_dates)))
        # Brach das Zurücknehmen ab (Review #2745), steht hier der Weg zum Fortsetzen.
        if await league_season_cancel.rest_open(db, season):
            items.append(("warning", _item("restore_unfinished", league_season_cancel.RESUME_WARNING)))
    map_ids = sorted({item.get("map_id") for group in (pool or {}).get("modes") or [] for item in group.get("maps") or []})
    maps = {row["id"]: row for row in await db.game_maps.find({"id": {"$in": map_ids}}, {"_id": 0, "id": 1, "status": 1}).to_list(None)}
    items += _pool_state_items(pool, game, order, maps)
    items += _veto_items(season, await league_veto_fit.division_veto_gaps(db, season, divisions), pool, game)
    items += await _veto_preset_items(db, season, divisions, pool, game)
    problems = [item for kind, item in items if kind == "problem"]
    return {"ok": not problems, "problems": problems, "warnings": [item for kind, item in items if kind == "warning"],
            "requirements": need["rows"], "total": need["total"], "max_maps": need["max_maps"],
            "superadmin": bool(user and is_superadmin(user))}


class ReadinessBlocked(ValueError):
    """Veröffentlichen geht nicht - 409 mit deutschem Satz."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message
        self.status = 409


def blocked_text(result: dict, superadmin: bool) -> str:
    text = BLOCKED_HEAD + " ".join(item["text"] for item in result["problems"])
    return text + ("" if superadmin else OVERRIDE_ONLY_SUPERADMIN)


async def gate(db, league: dict, before: dict | None, after: dict, user: dict, override_reason) -> dict | None:
    """Vor dem Speichern: Wird veröffentlicht und gibt es Probleme, ``ReadinessBlocked`` - außer der Superadmin gibt einen Grund an.
    Gibt dann ``{reason, codes}`` für das Protokoll zurück, sonst ``None``."""
    if not publishing((before or {}).get("visibility"), after.get("visibility")):
        return None
    result = await season_readiness(db, league, after, user)
    if result["ok"]:
        return None
    superadmin = is_superadmin(user)
    reason = " ".join(str(override_reason or "").split())
    if not superadmin:
        raise ReadinessBlocked(blocked_text(result, False))
    if len(reason) < OVERRIDE_MIN:
        raise ReadinessBlocked(blocked_text(result, True) + " " + OVERRIDE_MISSING)
    return {"reason": log_safe(reason, OVERRIDE_MAX), "codes": [item["code"] for item in result["problems"]]}
