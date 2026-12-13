"""Turnierbaum, Tabelle und Spielwochen lesen; Planungsprüfung und Spielplan-Export.
"""
import csv
import io
from fastapi import HTTPException, Depends
from fastapi.responses import StreamingResponse
from database import get_db
from models import REGISTRATION_LIMIT, GROUP_LIMIT, now_utc
from auth import get_current_user, get_optional_user
from services import onsite_access
from services.access_links import touch_access_link, validate_access_link
from services.visibility import hide_unseen_event_links
from services.tv_display import (
    DISPLAY_GRANT, KEY_EXPIRED, KEY_INVALID, display_bracket_payload, display_standings, key_expired, seat_summary,
)
from services.public_phase import derive_public_phase
from services.station_labels import attach_station_info
from services.round_labels import TABLE_FORMATS, attach_round_labels
from services.match_public_view import public_match_view, public_stage_view, public_tournament_view
from services.league_permissions import READ
from services.tournament_permissions import READ_STAFF_ROLES, require_tournament_staff_permission
from services.matchday_schedule import build_matchday_plan, current_matchday_number
from services.competition_read import load_competition_read_model, observe_structure_read
from services.competition_standings import public_standings
from services.private_fields import private_projection
from services.match_pause import with_clock_pause
from services.match_duration import load_duration_game, with_effective_durations
from services.bracket_tree import has_bracket_tree
from services.fast_json import FastJSONResponse
from routes.tournament_common import (
    _collect_plan_matches,
    _get_visible_tournament,
    _is_tournament_staff,
    _plan_duration,
    _plan_match_label,
    _plan_station_label,
    _planning_report,
    _public_registration,
    _resolve_tid,
    attach_registration_avatars,
)
from routes.tournament_router import router


@router.get("/{tid}/planning-check")
async def planning_check(tid: str, me: dict = Depends(get_current_user)):
    db = get_db()
    tid = await _resolve_tid(tid)
    await require_tournament_staff_permission(me, tid, READ_STAFF_ROLES, capability=READ)
    matches, tournament = await _collect_plan_matches(db, tid)
    participant_count = await db.tournament_registrations.count_documents({
        "tournament_id": tid,
        "status": {"$in": ["approved", "checked_in"]},
    })
    return _planning_report(matches, tournament, participant_count=participant_count)


@router.get("/{tid}/match-plan.csv")
async def export_match_plan_csv(tid: str, me: dict = Depends(get_current_user)):
    db = get_db()
    tid = await _resolve_tid(tid)
    await require_tournament_staff_permission(me, tid, READ_STAFF_ROLES, capability=READ)
    matches, tournament = await _collect_plan_matches(db, tid)
    reg_ids = set()
    for match in matches:
        if match.get("slots"):
            reg_ids.update(slot.get("registration_id") for slot in match.get("slots") or [] if slot.get("registration_id"))
        else:
            reg_ids.update([match.get("participant_a_id"), match.get("participant_b_id")])
    regs = await db.tournament_registrations.find({"id": {"$in": list(reg_ids)}}, {"_id": 0}).to_list(len(reg_ids)) if reg_ids else []
    reg_map = {reg["id"]: reg for reg in regs}

    def _participants(match: dict) -> str:
        if match.get("slots"):
            labels = []
            for slot in match.get("slots") or []:
                reg = reg_map.get(slot.get("registration_id"))
                labels.append(reg.get("display_name") or reg.get("ingame_name") if reg else (slot.get("source") or {}).get("raw") or f"Slot {slot.get('slot')}")
            return " vs ".join([label for label in labels if label])
        labels = []
        for reg_id in [match.get("participant_a_id"), match.get("participant_b_id")]:
            reg = reg_map.get(reg_id)
            labels.append(reg.get("display_name") or reg.get("ingame_name") if reg else (reg_id or "Offen"))
        return " vs ".join(labels)

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Turnier", "Match", "Bereich", "Runde", "Start", "Dauer", "Station", "Status", "Teilnehmer"])
    for match in matches:
        writer.writerow([
            tournament.get("title") or tid,
            _plan_match_label(match),
            match.get("section") or match.get("bracket") or "",
            match.get("round_name") or match.get("round") or "",
            match.get("scheduled_at") or "",
            _plan_duration(match, tournament),
            _plan_station_label(match),
            match.get("status") or "",
            _participants(match),
        ])
    filename = f"matchplan_{tournament.get('slug') or tid}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


async def _own_registration_ids(db, regs: list[dict], user: dict | None) -> set[str]:
    """Die eigene Anmeldung des Schauenden (#1562): als Spieler oder als Mitglied des angemeldeten Teams."""
    if not user or not user.get("id"):
        return set()
    team_ids = {
        row.get("team_id")
        for row in await db.team_members.find({"user_id": user["id"]}, {"_id": 0, "team_id": 1}).to_list(100)
        if row.get("team_id")
    }
    return {
        reg["id"]
        for reg in regs
        if reg.get("id") and (reg.get("user_id") == user["id"] or (reg.get("team_id") and reg.get("team_id") in team_ids))
    }


def _mark_own_rows(rows: list[dict], own_ids: set[str]) -> None:
    """Die eigene Zeile markieren - auch in jeder Gruppentabelle (`[{group, standings}]`)."""
    for row in rows:
        if isinstance(row.get("standings"), list):
            _mark_own_rows(row["standings"], own_ids)
        elif row.get("registration_id") in own_ids:
            row["is_mine"] = True


async def _build_bracket_payload(db, t: dict, user: dict | None, is_staff: bool, *, with_table: bool = False) -> dict:
    """Die Baum-Antwort. `with_table` (nur der Turnierbaum-TV, #2121): bei Tabellenformaten dazu die Rangliste - aus
    demselben Lesestand und denselben Anmeldungen, ohne zweites Laden."""
    t["public_phase"] = derive_public_phase(t, "tournament")
    read_model = await load_competition_read_model(db, t["id"])
    # Der klassische Speicher wird nicht mehr gelesen (#231); `matches` bleibt leer, damit Web und App
    # ihre Antwortform behalten.
    matches: list[dict] = []
    stages = read_model.stages
    matches_v2 = read_model.stage_matches
    await attach_station_info(db, matches_v2)
    # Runden in Alltagsworten (#1259, #1561): eine Regel im Server für Website, App und TV.
    attach_round_labels(matches_v2, stages, t)
    if not is_staff:
        # Wer das Turnier nicht leitet, sieht im Baum dieselben Felder wie auf der Spielseite.
        viewer_id = (user or {}).get("id")
        matches_v2 = [public_match_view(match, viewer_id) for match in matches_v2]
        stages = [public_stage_view(stage) for stage in stages]
    elif isinstance(t.get("league_context"), dict) and any(match.get("disputes") for match in matches_v2):
        # Verfahren (E.2, #1619): im eigenen Spiel sieht auch die Leitung nur, was ihre Seite sehen darf.
        from services.league_permissions import involved_match_ids
        from services.league_procedures import for_viewer_list

        matches_v2 = await for_viewer_list(db, user, matches_v2, await involved_match_ids(db, user, t, matches_v2))
    regs = await db.tournament_registrations.find({"tournament_id": t["id"]}, {"_id": 0}).to_list(REGISTRATION_LIMIT)
    raw_regs = regs
    own_ids = await _own_registration_ids(db, regs, user)
    regs = [_public_registration(r, user, is_staff) for r in regs]
    # Dein Weg und „Nur meine Spiele“ (#1562): die eigene Anmeldung ist markiert, auch im Team.
    for r in regs:
        if r.get("id") in own_ids:
            r["is_mine"] = True
    user_ids = list({r["user_id"] for r in regs if r.get("user_id")})
    users = {u["id"]: u for u in await db.users.find(
        {"id": {"$in": user_ids}}, private_projection()).to_list(len(user_ids) or 1)}
    for r in regs:
        if r.get("user_id"):
            u = users.get(r["user_id"]) or {}
            r["user"] = {"id": u.get("id"), "username": u.get("username"), "display_name": u.get("display_name")}
    # Profilbilder nach der gemeinsamen Regel (#2676) - Baum, TV-Momente und Raster lesen dasselbe Feld.
    await attach_registration_avatars(db, raw_regs, regs, user)
    # Dauer je Spiel für App und TV (#1554); die Website rechnet selbst mit duration_game.
    duration_game = await load_duration_game(db, t)
    with_effective_durations(matches_v2, stages=read_model.stages, tournament=t, game=duration_game)
    # Spielzeit-Uhr (#1167): in der Turnierpause steht sie, frühere Pausen zählen nicht mit.
    with_clock_pause(matches_v2, t)
    t["can_view_display"] = bool(is_staff)
    # Turnierbaum je Format (#2124): auch eine K.-o.-Phase nach Liga oder Gruppen zählt.
    t["has_bracket_tree"] = has_bracket_tree(t, read_model.stages)
    if not is_staff:
        # Das Event am Turnier nur, wenn die Person es sehen darf (#1473) - auch Teilnehmende ohne Mitgliedschaft (#1592).
        await hide_unseen_event_links(db, user, [t])
    structure = read_model.structure_snapshot()
    observe_structure_read(structure, surface="bracket")
    table = None
    if with_table and t.get("format") in TABLE_FORMATS:
        table = await _standing_rows(db, t, user, is_staff, read_model=read_model, regs=raw_regs, own_ids=own_ids)
    payload = {
        # Die Abrechnung (`billing`) braucht der Baum nie; die Turnierseite zeigt sie nur dem Bereich Finanzen.
        "tournament": public_tournament_view(t),
        "matches": matches,
        "registrations": regs,
        "stages": stages,
        "matches_v2": matches_v2,
        "engine": "stage",
        "structure": structure,
        # Die Spiel-Daten für die Dauer-Kette der Website (#1554, lib/matchDuration.js): Modi und Aufbauzeit des Games.
        "duration_game": duration_game,
    }
    if table is not None:
        payload["standings"] = table
    if t.get("format") == "swiss":
        # Stand des Schweizer Systems (#1559): Runde X von Y, abgeschlossen, automatisch - für Verwaltung und TV, nur Zahlen.
        from services.swiss_rounds import overview as swiss_overview

        payload["swiss"] = swiss_overview(t, raw_regs, read_model.stage_matches)
    return payload


@router.get("/{tid}/bracket")
async def get_bracket(tid: str, access: str | None = None, user=Depends(get_optional_user)):
    db = get_db()
    tid = await _resolve_tid(tid)
    access_link = await validate_access_link(db, access, "tournament", tid, user, "view")
    if access_link:
        t = await db.tournaments.find_one({"id": tid}, {"_id": 0})
        if not t:
            raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    else:
        t = await _get_visible_tournament(tid, user)
    is_staff = await _is_tournament_staff(tid, user)
    # Ohne den Umweg über jsonable_encoder (#1804) - der Baum ist groß und wird bei jedem Seitenaufruf gelesen.
    return FastJSONResponse(await _build_bracket_payload(db, t, user, is_staff))


@router.get("/{tid}/bracket/display")
async def get_bracket_display(tid: str, key: str | None = None, table: bool = False,
                              me: dict | None = Depends(get_optional_user)):
    """Der Turnierbaum-TV: mit Anzeige-Schlüssel (#1110) ohne Anmeldung, sonst für die Turnierleitung.

    Ein Schlüssel öffnet nur die TV-Daten genau dieses Turniers. Steht einer im Link, zählt nur er - auch für
    Angemeldete; so sieht der Admin am TV dasselbe wie die Halle, auch nach dem Widerrufen. `table=1` (nur der
    Turnierbaum-TV, #2121): bei Liga, Jeder gegen jeden, Schweizer System und Gruppen dazu die Tabelle - Stations- und
    Hallen-TV fragen ohne und rechnen sie nicht mit.
    """
    db = get_db()
    tid = await _resolve_tid(tid)
    if key:
        link = await validate_access_link(db, key, "tournament", tid, None, DISPLAY_GRANT)
        if not link:
            raise HTTPException(status_code=403, detail=KEY_INVALID)
        t = await db.tournaments.find_one({"id": tid}, {"_id": 0})
        if not t:
            raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
        if key_expired(t, now_utc()):
            raise HTTPException(status_code=403, detail=KEY_EXPIRED)
        await touch_access_link(db, link)
        full = await _build_bracket_payload(db, t, None, False, with_table=table)
        await _guest_marks_for_tv(db, t, full)
        return await _with_league_podium(db, t, await _with_onsite_path(db, t, _with_table(display_bracket_payload(full), full)))
    if not me:
        raise HTTPException(status_code=401, detail="Nicht angemeldet")
    await require_tournament_staff_permission(me, tid, READ_STAFF_ROLES, capability=READ)
    t = await db.tournaments.find_one({"id": tid}, {"_id": 0})
    if not t:
        raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    payload = await _build_bracket_payload(db, t, me, True, with_table=table)
    await _guest_marks_for_tv(db, t, payload)
    # Wie mit Schlüssel: die belegten Plätze für den Anmelde-Bildschirm (#1123).
    payload["seats"] = seat_summary(t, payload.get("registrations"))
    return await _with_league_podium(db, t, await _with_onsite_path(db, t, _with_table(payload, payload)))


async def _guest_marks_for_tv(db, t: dict, payload: dict) -> None:
    """Gastteams am TV (#1665, Nr. 286): nur „Gast“, nie Verein oder Schule - die Tabelle ist öffentlich und dauerhaft zu sehen."""
    if t.get("league_context") and payload.get("standings"):
        from services import league_guests

        await league_guests.mark(db, payload["standings"], short=True)


def _with_table(payload: dict, full: dict) -> dict:
    """Die Tabelle für die Folie „Tabelle“ am TV (#2121), nur mit den Feldern, die der TV zeigt."""
    if "standings" in full:
        payload["standings"] = display_standings(full["standings"])
    return payload


async def _with_league_podium(db, t: dict, payload: dict) -> dict:
    """Saisonabschluss einer Liga-Staffel (#2410): das Podest mit den öffentlichen Belohnungen für den Sieger-Moment - sonst ``None``."""
    from services.league_finale import tv_payload
    from services.league_rewards import tv_podium
    from services.league_scope import is_league_staffel

    payload["league_podium"] = await tv_podium(db, t)
    # Saisonfinale (#1641): nach dem Sieger-Moment Auf- und Absteiger je Liga N, solange die Leitung den Schritt zeigt - sonst ``None``.
    payload["league_finale"] = await tv_payload(db, t)
    # Liga-Wörter am TV (Paket D, #2262): „Staffel entschieden“ statt „Turnier entschieden“ - nur wahr oder falsch, keine Kennungen.
    payload["staffel"] = is_league_staffel(t)
    return payload


async def _with_onsite_path(db, t: dict, payload: dict) -> dict:
    """Der Anmelde-Bildschirm zeigt im QR-Code den Vor-Ort-Zugang (#1592) - nur solange er gilt. Dazu die Hinweise der
    Turnierleitung für den TV (#1166)."""
    payload["onsite_path"] = (
        onsite_access.onsite_path(await onsite_access.ensure_token(db, t["id"])) if onsite_access.is_open(t) else None
    )
    # Hinweis der Turnierleitung (#1166): nur die mit „auch am TV zeigen“ - Text und Zeit, nie die Person.
    from services.tournament_notices import for_tournament

    payload["notices"] = await for_tournament(db, t, tv_only=True)
    return payload


@router.get("/{tid}/matchdays")
async def matchdays(tid: str, access: str | None = None, user=Depends(get_optional_user)):
    """Die Spieltage als Wochen, mit dem Termin, der je Partie gilt.

    Wer eine Liga spielt, denkt in Spielwochen: Spieltag 3 ist eine Woche, nicht
    ein Zeitpunkt. Diese Antwort liefert das Fenster je Spieltag und dazu, welcher
    Termin je Partie gilt und warum - vereinbart, per Heimrecht oder als
    eingestellte Standardzeit. Formate mit Runden statt Wochen bekommen
    "applies": false und behalten ihre bisherige Gruppierung.
    """
    db = get_db()
    tid = await _resolve_tid(tid)
    access_link = await validate_access_link(db, access, "tournament", tid, user, "view")
    if access_link:
        t = await db.tournaments.find_one({"id": tid}, {"_id": 0})
        if not t:
            raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    else:
        t = await _get_visible_tournament(tid, user)

    matches = await db.matches_v2.find(
        {"tournament_id": tid, "is_preview": {"$ne": True}}, {"_id": 0}).to_list(3000)
    proposals = await db.match_schedule_proposals.find(
        {"tournament_id": tid}, {"_id": 0, "match_collection": 0}).to_list(3000)
    plan = build_matchday_plan(t, matches, proposals)
    plan["current"] = current_matchday_number(plan)
    return plan


@router.get("/{tid}/standings")
async def standings(tid: str, access: str | None = None, user=Depends(get_optional_user)):
    db = get_db()
    tid = await _resolve_tid(tid)
    access_link = await validate_access_link(db, access, "tournament", tid, user, "view")
    if access_link:
        t = await db.tournaments.find_one({"id": tid}, {"_id": 0})
        if not t:
            raise HTTPException(status_code=404, detail="Turnier nicht gefunden")
    else:
        t = await _get_visible_tournament(tid, user)
    is_staff = await _is_tournament_staff(tid, user)
    rows = await _standing_rows(db, t, user, is_staff)
    if t.get("league_context"):
        # Gastteams (#1665): die Plakette je Zeile - erst hier, damit kein Endstand sie mit einfriert.
        from services import league_guests

        await league_guests.mark(db, rows)
    return rows


# Ohne vorgeladene Zonen fragt ``_standing_rows`` sie selbst ab (#1630).
NO_ZONES = object()


async def _standing_rows(db, t: dict, user: dict | None, is_staff: bool, *, read_model=None,
                        regs: list[dict] | None = None, own_ids: set[str] | None = None, live: bool = False,
                        users: dict | None = None, zones=NO_ZONES) -> list[dict]:
    """Die Rangliste eines Turniers (#2121: nur wer dazugehört, Plätze erst mit dem ersten Ergebnis) - für die Seite,
    das Ergebnis-PDF und den TV. Der TV reicht Lesestand und Anmeldungen der Baum-Antwort weiter. Eine abgeschlossene
    Liga-Staffel (F.1, #1645) liefert ihren Endstand statt einer Rechnung; ``live`` rechnet trotzdem (Verwaltung).

    Laufende Ligen an Profil und Teamseite (#1630) rechnen viele Staffeln auf einmal: Sie reichen ``users`` (Personen je Kennung) und
    ``zones`` (die geltenden Zonen der Liga N, ``None`` für keine) vorgeladen herein - dann fragt die Rechnung die Datenbank nicht."""
    tid = t["id"]
    if not live:
        from services.league_final_read import frozen_rows

        frozen = await frozen_rows(db, t)
        if frozen is not None:
            if frozen and any("zone" not in row for row in frozen):
                # Endstand von vor F.2 (#1627): Zonen nach der heutigen Einstellung der Liga N - die Plätze selbst bleiben eingefroren.
                from services.league_zones import mark_rows

                await mark_rows(db, t, frozen)
            if own_ids is None and user:
                if regs is None:
                    regs = await db.tournament_registrations.find({"tournament_id": tid}, {"_id": 0}).to_list(REGISTRATION_LIMIT)
                own_ids = await _own_registration_ids(db, regs, user)
            _mark_own_rows(frozen, own_ids or set())
            return frozen
    if read_model is None:
        read_model = await load_competition_read_model(db, tid)
    if regs is None:
        regs = await db.tournament_registrations.find({"tournament_id": tid}, {"_id": 0}).to_list(REGISTRATION_LIMIT)
    if own_ids is None:
        own_ids = await _own_registration_ids(db, regs, user)
    # Austritt/Disqualifikation mit annullierten Spielen (#1553, 50-Prozent-Regel): raus aus der Tabelle. Wer mit
    # kampflosen Niederlagen ausgeschieden ist, bleibt mit ihnen drin.
    regs = [r for r in regs if (r.get("removal") or {}).get("mode") != "annulled"]
    # Tabellenende der Liga-Staffel (E.1, Nr. 43): wann jemand ausschied - die Projektion gibt ``removal`` nicht mit.
    removed_at = {r.get("id"): (r.get("removal") or {}).get("at") for r in regs if r.get("removal")}
    # Nachmeldung (#2422, Nr. 183): „Nachgemeldet ab Woche X“ - Website, TV, PDF und App lesen dasselbe Feld.
    late_from = {r.get("id"): (r.get("late_entry") or {}).get("from_week") for r in regs if r.get("late_entry")}
    regs = [_public_registration(r, user, is_staff) for r in regs]
    for r in regs:
        if removed_at.get(r.get("id")):
            r["removal_at"] = removed_at[r["id"]]
    if users is None:
        user_ids = list({r["user_id"] for r in regs if r.get("user_id")})
        users = {u["id"]: u for u in await db.users.find(
            {"id": {"$in": user_ids}}, private_projection()).to_list(len(user_ids) or 1)}
    for r in regs:
        u = users.get(r.get("user_id") or "", {})
        r["display_name"] = r.get("display_name") or u.get("display_name") or u.get("username")
        # Nur für den Namen in der Rechnung - die Rangliste gibt kein Bild heraus (#2676: Bilder nach der gemeinsamen Regel
        # stehen an Anmeldungen und Baum).
        r["user"] = {"id": u.get("id"), "username": u.get("username"), "display_name": u.get("display_name")}
    groups = []
    if t.get("format") == "groups":
        groups = await db.tournament_groups.find({"tournament_id": tid}, {"_id": 0}).to_list(GROUP_LIMIT)
    structure = read_model.structure_snapshot()
    observe_structure_read(structure, surface="standings")
    rows = public_standings(
        t,
        structure,
        regs,
        groups=groups,
        stages=read_model.stages,
    )
    if t.get("league_context"):
        # Zonen für Auf- und Abstieg (F.2, #1627): je Zeile ``zone`` - Website, TV, PDF und App lesen dieselbe Rechnung.
        from services.league_zones import mark, mark_rows

        if (t.get("league_context") or {}).get("kind"):
            # Playoffs und Relegation (F.6, #2404): ein K.-o.-Baum hat keine Zonen.
            pass
        elif zones is NO_ZONES:
            await mark_rows(db, t, rows)
            # Kennzeichen „Playoff-Platz“ (F.6): wie die Zone live gerechnet - ohne Playoffs bleibt die Zeile, wie sie ist.
            from services import league_postseason

            await league_postseason.mark_rows(db, t, rows)
        elif zones is not None:
            mark(rows, zones)
        for row in rows:
            if row.get("registration_id") in late_from:
                row["late_entry"] = True
                if late_from[row["registration_id"]]:
                    row["late_from_week"] = late_from[row["registration_id"]]
    # Die eigene Zeile ist markiert (#1179) - nur für den, der schaut.
    _mark_own_rows(rows, own_ids)
    return rows
