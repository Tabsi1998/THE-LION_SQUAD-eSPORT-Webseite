"""Saisonabschluss (F.1, #1645, docs/LIGA.md „F.1 Saisonabschluss“; Entscheidungen Nr. 154 bis 157).

Abgeschlossen wird je Staffel; die Season ist abgeschlossen, wenn alle ihre Staffeln abgeschlossen sind. Der Abschluss friert die
Tabelle in ``league_final_tables`` ein - Plätze, Punkte, Maps, Kennzeichen, Entscheide, Meister, Regelstand und Zeitpunkt. Ab dann
lesen Website, TV, PDF und App diesen Endstand (``league_final_read.frozen_rows`` in ``tournament_view_routes._standing_rows``): Eine spätere Regel-,
Punkt- oder Tabellenänderung ändert ihn nicht mehr.

- **Sperrgründe** (Nr. 154, ``blockers``): offenes Spiel, offener Vorfall, offenes Verfahren, vorläufige Strafe oder offener Einspruch,
  laufende Protest- oder Einspruchsfrist, Gleichstand auf dem Meisterplatz ohne Entscheid (Nr. 156). Gerechnet aus denselben
  Bausteinen wie Spiel, Verfahren und Strafen - hier steht keine zweite Regel.
- **Wieder öffnen** (Nr. 155, ``reopen``): mit Pflichtgrund, durch eine zweite Person. Die Fassung bleibt im Verlauf, die nächste
  bekommt die nächste Nummer.
- **Meister** (``champion_of``): Platz 1 jeder Staffel der obersten Liga N. Ein Eintrag in ``tournament_awards`` an Team und
  eingesetzten Spielern - beim Wiederöffnen ausgesetzt, beim neuen Abschluss nachgezogen, nie doppelt.
- **Belohnungen** (F.4, ``league_rewards``): beim Abschluss aus dem Endstand zugeteilt, beim Wiederöffnen ruhend wie der Meister.
- **Auf- und Abstieg** (F.2, #1627, Nr. 158/159): Der Abschluss hält die Zonen der Liga N fest (``zones``) und je Team die Zone
  (``promotion``, an jeder Zeile ``zone``). Ein Gleichstand an einer Zonengrenze sperrt den Abschluss wie der um den Meistertitel.
  Dazu stehen Teams, Co-Teams und eingesetzte Spieler je Anmeldung dabei - daraus liest die Season-Historie an Team und Spieler.
"""
from __future__ import annotations

import logging
from datetime import datetime

from pymongo.errors import DuplicateKeyError

from models import REGISTRATION_LIMIT, new_id, now_utc
from services import league_participants
from services import league_incident_rules as incident_rules
from services import league_procedures as procedures
from services import league_rewards
from services import league_protest_settings as protest_settings
from services import league_cross_zones, league_zones
from services.league_final_read import CLOSED_LOCK, active_final, frozen_rows, is_closed  # noqa: F401 - CLOSED_LOCK für Routen
# ``all_closed`` und die Stände, die nicht zählen, stehen im Blatt-Modul (auch für den Saisonende-Moment, #1639).
from services.league_final_read import IGNORED_STAFFEL_STATUSES, all_closed  # noqa: F401 - Leser greifen über league_final zu
from services.league_finale import FIELD as TV_FINALE
# Gleichstände um Meister und Zonengrenze (#2262): im Blatt-Modul, damit Tabelle und Abschluss dieselbe Rechnung nutzen.
from services.league_ties import (  # noqa: F401 - weiter über league_final erreichbar
    METHODS, champion_ties, classify_ties, division_levels, leaders, tie_context, top_division_id,
)
from services.league_scope import ONLY_LEAGUE, PLAYOFF, RELEGATION, is_league_staffel, staffel_kind, staffel_label
from services.log_safe import log_safe
from services.mutation_lock import MutationLockBusy, league_season_resource, mutation_lock
from services.match_disputes import decided_at, league_window_of

logger = logging.getLogger("tls.league_final")

# Wer abschließt und wieder öffnet (B.1): die Zuständigkeit „Season konfigurieren“ - der Bereich „Ligen“ hat sie immer.
CLOSE_CAPABILITY = "season"
REASON_MIN, REASON_MAX = 5, 500
# Ab dem Start abschließbar; „beendet“ auch, falls jemand den Stand schon von Hand gesetzt hat.
CLOSABLE_STATUSES = frozenset({"live", "paused", "completed", "results_published"})
# Kein Spiel mehr offen: gespielt, kampflos, abgesagt, Freilos, archiviert.
SETTLED_MATCH_STATUSES = frozenset({"completed", "forfeit", "cancelled", "archived", "bye"})
# Staffeln, die für den Abschluss der Season nicht zählen.
ITEM_LIMIT = 50
HISTORY_LIMIT = 50
KIND = "tournament_registration"

ALREADY_CLOSED = "Diese Staffel ist schon abgeschlossen."
NOT_CLOSED = "Diese Staffel ist nicht abgeschlossen."
SECOND_PERSON = "Wieder öffnen muss eine zweite Person: nicht die, die abgeschlossen hat."
SECOND_PERSON_SUPERADMIN = ("Du hast diese Staffel selbst abgeschlossen. Als Superadmin geht das Wiederöffnen nur als "
                            "Notausnahme, mit einem Grund von mindestens fünf Zeichen.")
BUSY = "Der Abschluss wird gerade bearbeitet. Bitte gleich noch einmal."
SEASON_BUSY = ("In dieser Season wird gerade eine andere Staffel abgeschlossen oder eine Liga geändert. Bitte erneut versuchen.")
INCOMPLETE = ("Der Abschluss wurde nicht fertig geschrieben: Die Staffel ist gesperrt, einen Endstand gibt es nicht. „Wieder öffnen“ "
              "gibt sie frei, danach neu abschließen.")


class FinalProblem(Exception):
    """Eine Anfrage, die nicht passt - mit deutscher Meldung und HTTP-Status."""

    def __init__(self, message: str, status: int = 422, *, blockers: list[dict] | None = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.blockers = blockers or []


def reason_text(value, what: str = "einen Grund") -> str:
    text = " ".join(str(value or "").split())
    if len(text) < REASON_MIN:
        raise FinalProblem(f"Bitte {what} mit mindestens {REASON_MIN} Zeichen angeben.")
    return text[:REASON_MAX]


def public_final(final: dict | None) -> dict | None:
    """Was die Ligaseite über den Endstand sagt: Fassung, Zeitpunkt, Meister und Entscheide - nie, wer abgeschlossen hat."""
    if not final:
        return None
    champion = final.get("champion") or None
    return {
        "version": final.get("version"), "closed_at": final.get("closed_at"),
        "champion": ({"registration_id": champion.get("registration_id"), "display_name": champion.get("display_name"),
                      "team_id": champion.get("team_id")} if champion else None),
        "decisions": [{"names": list(row.get("names") or []), "reason": row.get("reason"), "method": row.get("method"),
                       "method_label": METHODS.get(row.get("method") or "")} for row in final.get("decisions") or []],
        "rules_label": ((final.get("rules") or {}).get("version") or {}).get("label"),
    }


async def public_final_of(db, tournament: dict | None) -> dict | None:
    if not is_league_staffel(tournament):
        return None
    return public_final(await active_final(db, tournament["id"]))


# ---------------------------------------------------------------- Sperrgründe (Nr. 154)

def _label(match: dict, names: dict[str, str]) -> str:
    day = match.get("matchday_label") or match.get("round_name") or (
        f"Spieltag {match.get('matchday_number') or match.get('round')}" if match.get("matchday_number") or match.get("round") else "Spiel")
    sides = [names.get(side) or "Team" for side in procedures.side_ids(match)]
    return f"{day}: {' – '.join(sides)}" if len(sides) == 2 else day


def _running(until: datetime | None, now: datetime) -> bool:
    return bool(until and now < until)


def running_deadlines(match: dict, tournament: dict, settings: dict, now: datetime) -> list[dict]:
    """Fristen, die an diesem Spiel noch laufen: Protestfrist nach der Bestätigung, Einspruchsfrist gegen Kampflos-Wertung,
    Korrektur oder Protestentscheid - dieselbe Rechnung wie beim Einlegen (``league_procedures``)."""
    out: list[dict] = []
    status = str(match.get("status") or "")
    rows = procedures.rows(match)

    def appealed(kind: str, ref_id: str) -> bool:
        return any(row["kind"] == procedures.APPEAL and (row.get("against") or {}).get("type") == kind
                   and (row.get("against") or {}).get("ref_id") == ref_id for row in rows)

    if status in ("completed", "forfeit"):
        window = league_window_of(match, tournament, settings["protest_hours"], now)
        if window.get("open") and window.get("kind") == "protest" and window.get("until"):
            out.append({"kind": "protest", "until": window["until"]})
        decided = decided_at(match)
        meta = match.get("result_meta") or {}
        for kind, fits in (("forfeit", status == "forfeit"), ("correction", bool(meta.get("correction_reason")))):
            # Dieselbe Rechnung wie beim Einlegen und auf der Matchseite (Review #2766).
            until = procedures.appeal_deadline(tournament, decided, settings["appeal_hours"]) if fits and decided else None
            if _running(until, now) and not appealed(kind, match["id"]):
                out.append({"kind": "appeal", "until": until.isoformat()})
    for row in rows:
        if row["kind"] == procedures.APPEAL or procedures.state_of(row) != procedures.DECIDED:
            continue
        until = procedures.refs.parse(row.get("appeal_until"))
        if _running(until, now) and not appealed("protest_decision", row["id"]):
            out.append({"kind": "appeal", "until": until.isoformat()})
    return out


METHOD_REQUIRED = "Für den Meisterplatz bitte angeben, wie entschieden wurde: Entscheidungsspiel, Los oder Entscheid der Leitung."


async def decides_champion(db, tournament: dict, registration_ids: list[str]) -> bool:
    """Geht dieser Entscheid um den Meistertitel - die Teams, die in der obersten Liga N als beste Aktive gleich stehen (Nr. 156)?
    Dann ist die Art der Entscheidung Pflicht (N4). Ein früherer Entscheid für dieselben Teams zählt beim Prüfen nicht."""
    context = tournament.get("league_context") or {}
    if not context.get("division_id") or context.get("division_id") != await top_division_id(db, context.get("season_id")):
        return False
    wanted = {str(item) for item in registration_ids or []}
    others = [decision for decision in tournament.get("table_decisions") or []
              if isinstance(decision, dict) and set(decision.get("registration_ids") or []) != wanted]
    ties = champion_ties(await live_rows(db, {**tournament, "table_decisions": others}))
    return bool(ties) and set(ties[0]["registration_ids"]) == wanted


def _blocker(code: str, label: str, text: str, items: list[dict]) -> dict:
    return {"code": code, "label": label, "text": text, "count": len(items), "items": items[:ITEM_LIMIT]}


async def blockers(db, tournament: dict, season: dict | None, *, rows: list[dict] | None = None, decisive: bool = False,
                   zones: dict | None = None, now: datetime | None = None, playoff_places: int = 0) -> list[dict]:
    """Was dem Abschluss dieser Staffel entgegensteht - leer heißt: Es kann abgeschlossen werden. ``rows``: die Tabelle wie
    öffentlich; ``decisive``: Platz 1 ist ein entscheidender Platz (oberste Liga N); ``zones``: die Zonen der Liga N (F.2);
    ``playoff_places``: so viele Teams dieser Staffel kommen in die Playoffs (F.6, #2404) - ein Gleichstand an dieser Grenze sperrt
    wie an einer Zonengrenze. Eine Playoff- oder Relegations-Staffel reicht keine Tabelle herein (``rows=None``)."""
    from services import league_sanctions as sanctions

    now = now or now_utc()
    tid = tournament["id"]
    season_id = (tournament.get("league_context") or {}).get("season_id")
    settings = protest_settings.effective(tournament, season)
    out: list[dict] = []
    if tournament.get("status") not in CLOSABLE_STATUSES:
        return [_blocker("not_started", "Staffel läuft nicht", "Abschließen geht erst, wenn die Staffel gestartet ist.", [])]
    matches = await db.matches_v2.find({"tournament_id": tid, "is_preview": {"$ne": True}}, {"_id": 0}).to_list(2000)
    registrations = await db.tournament_registrations.find(
        {"tournament_id": tid}, {"_id": 0, "id": 1, "display_name": 1, "team_name": 1, "squad_name": 1}).to_list(REGISTRATION_LIMIT)
    names = {row["id"]: row.get("display_name") or row.get("team_name") or row.get("squad_name") or "Team" for row in registrations}
    duels = [match for match in matches if len(procedures.side_ids(match)) == 2]
    # Playoffs und Relegation (#2404, Nr. 217): Schieden beide nach dem zweiten Nichtantritt aus, ist das Spiel entschieden - ohne Sieger.
    if (not any(str(match.get("status") or "") in ("completed", "forfeit") for match in duels)
            and not any(match.get("double_forfeit_sides") for match in matches)):
        out.append(_blocker("no_matches", "Kein gewertetes Spiel", "In dieser Staffel ist noch kein Spiel gewertet.", []))

    open_matches = [match for match in duels if str(match.get("status") or "pending") not in SETTLED_MATCH_STATUSES]
    if open_matches:
        out.append(_blocker(
            "open_matches", "Offene Spiele",
            "Jedes Spiel braucht ein Ergebnis oder eine Entscheidung der Leitung (Ergebnis eintragen, kampflos werten, absagen).",
            [{"text": _label(match, names), "url": f"/matches/{match['id']}"}
             for match in sorted(open_matches, key=lambda match: (match.get("round") or 0, match.get("order") or 0))]))

    # Ein Ergebnis liegt für „Rückgängig“ bereit (services/result_hold) und geht gleich hinaus - es würde den Endstand ändern (M2).
    held = [match for match in matches if isinstance(match.get("pending_result"), dict)]
    if held:
        out.append(_blocker("pending_results", "Ergebnis wartet auf Veröffentlichung",
                            "Ein eingetragenes Ergebnis liegt noch bereit. Kurz warten, bis es veröffentlicht ist, oder „Rückgängig“ wählen.",
                            [{"text": _label(match, names), "url": f"/matches/{match['id']}"} for match in held]))

    incident_items = []
    for match in matches:
        if incident_rules.open_incidents(match) or incident_rules.lead_task(match):
            incident_items.append({"text": _label(match, names), "url": f"/matches/{match['id']}"})
    if incident_items:
        out.append(_blocker("incidents", "Offene Vorfälle", "Ein Vorfall wartet auf Antwort, Entscheidung oder die Feststellung der Serie.",
                            incident_items))

    procedure_items = [
        {"text": f"{procedures.KIND_LABELS[row['kind']]} · {_label(match, names)}", "url": f"/matches/{match['id']}#verfahren-{row['id']}"}
        for match in matches for row in procedures.open_rows(match)]
    if procedure_items:
        out.append(_blocker("procedures", "Offene Verfahren", "Beanstandung, Protest oder Einspruch sind noch nicht entschieden.",
                            procedure_items))

    sanction_url = f"/admin/leagues/seasons/{season_id}#strafen"
    docs = await db.competition_sanctions.find({"tournament_id": tid, "revoked_at": None}, {"_id": 0}).to_list(2000)
    sanction_items = []
    deadline_items = []
    for doc in docs:
        if (doc.get("appeal") or {}).get("state") == sanctions.OPEN:
            sanction_items.append({"text": "Einspruch gegen eine Strafe ist offen.", "url": sanction_url})
        elif doc.get("state") == sanctions.PROVISIONAL:
            sanction_items.append({"text": "Eine vorläufige Sperre wartet auf Bestätigung oder Widerruf.", "url": sanction_url})
        elif sanctions.appeal_refusal(doc, now) is None:
            deadline_items.append({"text": "Einspruchsfrist gegen eine Strafe", "url": sanction_url, "until": doc.get("appeal_until")})
    if sanction_items:
        out.append(_blocker("sanctions", "Strafen und Einsprüche", "Vorläufige Sperren und Einsprüche gegen Strafen müssen entschieden sein.",
                            sanction_items))

    for match in matches:
        for entry in running_deadlines(match, tournament, settings, now):
            what = "Protestfrist" if entry["kind"] == "protest" else "Einspruchsfrist"
            deadline_items.append({"text": f"{what} · {_label(match, names)}", "url": f"/matches/{match['id']}", "until": entry["until"]})
    if deadline_items:
        deadline_items.sort(key=lambda item: str(item.get("until") or ""))
        out.append(_blocker("deadlines", "Laufende Fristen",
                            "Solange eine Protest- oder Einspruchsfrist läuft, kann sich das Ergebnis noch ändern.", deadline_items))

    # Ohne gewertetes Spiel stehen alle gleich - das ist kein Gleichstand, den jemand entscheiden soll.
    # Begriffe je Teilnehmerart (#2815): in der Solo-Staffel „Spieler“ statt „Team“.
    words = league_participants.terms(tournament)
    if decisive and rows is not None and not any(row["code"] == "no_matches" for row in out):
        ties = champion_ties(rows)
        if not ties and not champion_of(rows):
            out.append(_blocker("no_champion", "Kein Meister",
                                f"In der obersten Liga steht kein {words['side_one']} mehr in der Wertung - ohne Meister "
                                "gibt es keinen Abschluss. Bitte die Anmeldungen prüfen.", []))
        if ties:
            out.append(_blocker(
                "champion_tie", "Gleichstand auf Platz 1" if ties[0]["rank"] == 1 else "Gleichstand um den Meistertitel",
                "Der Meister steht nicht fest: Vor dem Abschluss braucht es einen begründeten Entscheid (Entscheidungsspiel, Los oder Leitung).",
                [{"text": " – ".join(tie["names"]), "url": f"/admin/leagues/seasons/{season_id}#abschluss"} for tie in ties]))
    if rows is not None and zones and not any(row["code"] == "no_matches" for row in out):
        # Gleichstand an einer Zonengrenze (Nr. 156 „später Auf-/Abstieg“, F.2): Wer auf- oder absteigt, steht vor dem Abschluss fest.
        champion_ranks = {tie["rank"] for tie in champion_ties(rows)} if decisive else set()
        zone_ties = [tie for tie in league_zones.boundary_ties(rows, zones) if tie["rank"] not in champion_ranks]
        if zone_ties:
            out.append(_blocker(
                "zone_tie", "Gleichstand an der Grenze zu Auf- oder Abstieg",
                f"{words['side_many']} stehen gleich, aber nur ein Teil kommt in die Zone. Vor dem Abschluss braucht es einen "
                "begründeten Entscheid (Entscheidungsspiel, Los oder Leitung).",
                [{"text": " – ".join(tie["names"]), "url": f"/admin/leagues/seasons/{season_id}#abschluss"} for tie in zone_ties]))
    if rows is not None and zones is not None and not any(row["code"] == "no_matches" for row in out):
        # Plätze über Staffeln hinweg (#1627): Ist das die letzte offene Staffel der Liga N, steht mit ihr fest, wer über den Vergleich
        # auf- oder absteigt - ein Gleichstand an der Grenze braucht vorher den Entscheid der Leitung (kein Los).
        cross = await league_cross_zones.resolve(db, (tournament.get("league_context") or {}).get("division_id"), live={tournament["id"]: rows})
        if cross and cross["complete"] and cross["ties"]:
            out.append(_blocker("zone_cross_tie", league_cross_zones.TIE_LABEL, league_cross_zones.TIE_TEXT,
                                [{"text": " – ".join(tie["names"]), "url": f"/admin/leagues/seasons/{season_id}#abschluss"} for tie in cross["ties"]]))
    if rows is not None and playoff_places and not any(row["code"] == "no_matches" for row in out):
        # Gleichstand an der Playoff-Grenze (Nr. 203): Wer in die Playoffs kommt, steht vor dem Abschluss fest.
        playoff_ties = playoff_boundary_ties(rows, playoff_places, decisive=decisive, zones=zones)
        if playoff_ties:
            out.append(_blocker(
                "playoff_tie", "Gleichstand an der Playoff-Grenze",
                f"{words['side_many']} stehen gleich, aber nur ein Teil kommt in die Playoffs. Vor dem Abschluss braucht es einen "
                "begründeten Entscheid (Entscheidungsspiel, Los oder Leitung).",
                [{"text": " – ".join(tie["names"]), "url": f"/admin/leagues/seasons/{season_id}#abschluss"} for tie in playoff_ties]))
    return out


def playoff_boundary_ties(rows: list[dict], playoff_places: int, *, decisive: bool, zones: dict | None) -> list[dict]:
    """Gleichstände an der Playoff-Grenze, die nicht schon als Meister- oder Zonen-Gleichstand zu entscheiden sind."""
    from services import postseason_seeding

    if not playoff_places:
        return []
    taken = {tie["rank"] for tie in classify_ties(rows, decisive=decisive, zones=zones)}
    return [tie for tie in postseason_seeding.boundary_ties(rows, playoff_places) if tie["rank"] not in taken]


# ---------------------------------------------------------------- Tabelle und Meister

async def live_rows(db, tournament: dict) -> list[dict]:
    """Die gerechnete Tabelle, wie sie öffentlich steht - auch bei einer abgeschlossenen Staffel (für die Vorschau nach dem Öffnen)."""
    from routes.tournament_view_routes import _standing_rows

    return await _standing_rows(db, tournament, None, False, live=True)


def champion_of(rows: list[dict]) -> dict | None:
    """Der Meister aus der Tabelle: das beste Team, das noch in der Wertung steht - nur wenn es dort allein steht."""
    first = leaders(rows)
    if len(first) != 1:
        return None
    row = first[0]
    return {"registration_id": row["registration_id"], "display_name": row.get("display_name") or "Team", "team_id": row.get("team_id")}


def applied_decisions(tournament: dict, rows: list[dict]) -> list[dict]:
    """Die Entscheide der Leitung, die in dieser Tabelle gelten - mit Grund und Art, ohne die Person."""
    applied = {(row.get("lead_decision") or {}).get("id") for row in rows if row.get("lead_decision")}
    names = {row["registration_id"]: row.get("display_name") or "Team" for row in rows}
    return [{"id": decision.get("id"), "registration_ids": list(decision.get("registration_ids") or []),
             "names": [names.get(item) or "Team" for item in decision.get("registration_ids") or []],
             "reason": decision.get("reason"), "method": decision.get("method"), "decided_at": decision.get("decided_at")}
            for decision in tournament.get("table_decisions") or []
            if isinstance(decision, dict) and decision.get("id") in applied]


async def _frame(db, tournament: dict) -> dict:
    context = tournament.get("league_context") or {}
    league = await db.leagues.find_one({"id": context.get("league_id")}, {"_id": 0}) or {}
    season = await db.league_seasons.find_one({"id": context.get("season_id")}, {"_id": 0}) or {}
    division = await db.league_divisions.find_one({"id": context.get("division_id")}, {"_id": 0}) or {}
    from services.league_service import division_label

    from services import league_postseason

    # Staffel-Art (F.6, #2404): Eine Playoff- oder Relegations-Staffel hat keine Zonen. Meister wird, je nach „Meister aus“, der Erste
    # jeder regulären Staffel der obersten Liga N (Vorgabe) oder der Sieger ihrer Playoffs - nie beides.
    kind = staffel_kind(tournament)
    top = bool(division.get("id")) and division.get("id") == await top_division_id(db, season.get("id"))
    # Mit weniger als zwei Playoff-Teams in der obersten Liga N bleibt es beim Meister aus der Tabelle (``champion_from_playoffs``).
    from_playoffs = await league_postseason.champion_from_playoffs(db, season, division) if top else False
    snapshot = await league_postseason.close_snapshot(db, season, division) if division.get("id") and not kind else None
    return {"league": league, "season": season, "division": division, "kind": kind,
            "division_label": division_label(division) if division.get("level") is not None else None,
            "decisive": top and ((kind == PLAYOFF) if from_playoffs else kind is None),
            "postseason": snapshot, "playoff_places": int((snapshot or {}).get("per_staffel") or 0),
            "zones": (league_zones.effective(division, await league_zones.season_levels(db, season.get("id")))
                      if division.get("id") and not kind else None)}


def playoff_champion(rows: list[dict]) -> dict | None:
    """Der Sieger der Playoffs: die eine Zeile auf Platz 1 - nach „beide nicht erschienen“ im Finale bleibt der Titel unvergeben."""
    first = [row for row in rows if int(row.get("rank") or 0) == 1 and not row.get("exit")]
    if len(first) != 1:
        return None
    return {"registration_id": first[0]["registration_id"], "display_name": first[0].get("display_name") or "Team", "team_id": first[0].get("team_id")}


async def current_rows(db, tournament: dict) -> list[dict]:
    """Die Zeilen von jetzt: die gerechnete Tabelle einer regulären Staffel bzw. die Plätze aus dem Baum (Playoffs) oder die
    Paarungen (Relegation)."""
    if not staffel_kind(tournament):
        return await live_rows(db, tournament)
    from services import league_postseason_final

    return (await league_postseason_final.rows_of(db, tournament))["rows"]


async def _rules_snapshot(db, tournament: dict, frame: dict) -> dict:
    from services.league_table import public_rules

    version = None
    try:
        from services.league_rules import _label as version_label, current_version

        current = await current_version(db, frame["league"], frame["season"]) if frame["league"] and frame["season"] else None
        if current:
            version = {"id": current.get("id"), "version": current.get("version"), "label": version_label(current)}
    except Exception:  # noqa: BLE001 - der Abschluss hängt nicht am Regelwerk
        logger.warning("[league_final] Regelstand für Staffel %s nicht gelesen", log_safe(tournament.get("id")), exc_info=True)
    return {"table": public_rules(tournament), "version": version}


# ---------------------------------------------------------------- Befangenheit und zweite Person

async def own_registration_ids(db, user: dict | None, tournament_id: str) -> set[str]:
    """Die Anmeldungen dieser Staffel, zu denen die Person gehört (Befangenheit wie im Spiel, B.1)."""
    from services import league_permissions

    registrations = await db.tournament_registrations.find({"tournament_id": tournament_id}, {"_id": 0}).to_list(REGISTRATION_LIMIT)
    teams = await league_permissions.teams_by_id(db, registrations)
    return {row["id"] for row in registrations
            if row.get("id") and league_permissions.belongs_to_side(user, row, teams.get(row.get("team_id") or ""))}


async def own_team_in(db, user: dict | None, tournament_id: str) -> bool:
    """Gehört die Person zu einem Team dieser Staffel? Dann schließt und öffnet eine andere Person."""
    return bool(await own_registration_ids(db, user, tournament_id))


async def _conflict_override(db, user: dict, tournament_id: str, conflict_reason) -> str | None:
    """403, wenn die Person zu einem Team der Staffel gehört - der Superadmin nur als Notausnahme mit Grund (wird zurückgegeben)."""
    from services import league_permissions

    conflict = ({"kind": league_permissions.CONFLICT_INVOLVED, "override": league_permissions.is_superadmin(user)}
                if await own_team_in(db, user, tournament_id) else None)
    return league_permissions.override_reason(conflict, conflict_reason, detail=league_permissions.SIDE_CONFLICT_DETAIL,
                                              superadmin_detail=league_permissions.SIDE_CONFLICT_SUPERADMIN_DETAIL)


# ---------------------------------------------------------------- Meister-Eintrag

def _fielded(matches: list[dict], registration_id: str) -> set[str]:
    people: set[str] = set()
    for match in matches:
        for game in match.get("games") or []:
            people.update(((game or {}).get("lineups") or {}).get(registration_id) or [])
        people.update((match.get("lineups") or {}).get(registration_id) or [])
    return {person for person in people if person}


async def champion_players(db, tournament_id: str, registration: dict) -> list[str]:
    """Die Spieler des Meisters: wer in der Staffel mindestens einmal aufgestellt war - ohne Aufstellungen der Kader."""
    from services.match_audience import teams_by_id

    matches = await db.matches_v2.find({"tournament_id": tournament_id, "is_preview": {"$ne": True}},
                                       {"_id": 0, "games.lineups": 1, "lineups": 1}).to_list(2000)
    fielded = _fielded(matches, registration["id"])
    if fielded:
        return sorted(fielded)
    team = (await teams_by_id(db, [registration])).get(registration.get("team_id") or "") or {}
    if registration.get("squad_id"):
        squad = (team.get("squads") or {}).get(registration["squad_id"]) or {}
        return sorted({person for person in squad.get("member_ids") or [] if person})
    return sorted({person for person in [registration.get("user_id"), *(team.get("member_ids") or [])] if person})


async def _people(db, tournament: dict, rows: list[dict]) -> dict:
    """Wer zu welcher Zeile des Endstands gehört (F.2, Season-Historie): Hauptteam und Co-Team je Anmeldung und die Spieler - wer in der
    Staffel mindestens einmal aufgestellt war, ohne Einsatz das Co-Team (wie beim Meister-Eintrag). Flach dazu ``team_ids`` und
    ``player_ids`` für die Suche im Profil."""
    from services.match_audience import teams_by_id

    tid = tournament["id"]
    ids = [row["registration_id"] for row in rows if row.get("registration_id")]
    registrations = await db.tournament_registrations.find({"tournament_id": tid, "id": {"$in": ids}}, {"_id": 0}).to_list(REGISTRATION_LIMIT)
    matches = await db.matches_v2.find({"tournament_id": tid, "is_preview": {"$ne": True}},
                                       {"_id": 0, "games.lineups": 1, "lineups": 1}).to_list(2000)
    teams = await teams_by_id(db, registrations)
    sides: dict[str, dict] = {}
    for registration in registrations:
        people = _fielded(matches, registration["id"])
        if not people:
            team = teams.get(registration.get("team_id") or "") or {}
            squad = (team.get("squads") or {}).get(registration.get("squad_id") or "") or {}
            people = set(squad.get("member_ids") or []) if registration.get("squad_id") else {registration.get("user_id")}
        sides[registration["id"]] = {"team_id": registration.get("team_id"), "squad_id": registration.get("squad_id"),
                                     "player_ids": sorted(person for person in people if person)}
    return {"sides": sides,
            "team_ids": sorted({side["team_id"] for side in sides.values() if side.get("team_id")}),
            "player_ids": sorted({person for side in sides.values() for person in side["player_ids"]})}


async def record_champion(db, tournament: dict, final: dict, frame: dict) -> int:
    """Der Meister-Eintrag in ``tournament_awards``: genau einer je Staffel, am Team und an den Spielern. Ein Eintrag für ein anderes
    Team (frühere Fassung) verschwindet - nie zwei Meister."""
    from services.awards import forget_outcome
    from services.competition_standings import registration_match_summary

    tid = tournament["id"]
    forget_outcome(db, tid)
    # Nur der Meister-Eintrag (ohne ``reward_key``) - die Belohnungen (F.4) teilt ``league_rewards.grant`` zu.
    own = {"tournament_id": tid, "reward_key": None}
    champion = final.get("champion")
    if not champion:
        await db.tournament_awards.delete_many(own)
        return 0
    registration = await db.tournament_registrations.find_one({"id": champion["registration_id"], "tournament_id": tid}, {"_id": 0})
    if not registration:
        await db.tournament_awards.delete_many(own)
        return 0
    matches = await db.matches_v2.find({"tournament_id": tid, "is_preview": {"$ne": True}}, {"_id": 0}).to_list(2000)
    summary = registration_match_summary(matches, {registration["id"]})
    team = await db.teams.find_one({"id": registration.get("team_id")}, {"_id": 0, "id": 1, "name": 1, "tag": 1, "logo_url": 1}) \
        if registration.get("team_id") else None
    game = await db.games.find_one({"id": tournament.get("game_id")}, {"_id": 0, "id": 1, "name": 1, "logo_url": 1, "cover_url": 1}) \
        if tournament.get("game_id") else None
    league, season = frame["league"], frame["season"]
    title = " · ".join(part for part in (league.get("name"), season.get("name")) if part) or tournament.get("title")
    now = now_utc().isoformat()
    doc = {
        "tournament_id": tid, "registration_id": registration["id"], "user_id": registration.get("user_id"),
        "team_id": registration.get("team_id"), "rank": 1, "kind": "trophy", "participants": int(final.get("participants") or 0),
        "finalist": False, "final_match_id": final.get("final_match_id"),
        "matches": {"played": summary["matches_played"], "won": summary["matches_won"]},
        "tournament": {**{key: tournament.get(key) for key in ("id", "slug", "start_date", "visibility", "is_public")},
                       "title": title, "status": "completed"},
        "game": game, "season": {"id": season.get("id"), "name": season.get("name") or "Season"} if season.get("id") else None,
        "team": {"id": team["id"], "name": team.get("name"), "tag": team.get("tag"), "logo_url": team.get("logo_url")} if team else None,
        # Liga-Titel: Meister der Staffel, an den eingesetzten Spielern - kein Turnier-Pokal, keine Jahreswertung.
        "league": {"title": "Meister", "league_id": league.get("id"), "season_id": season.get("id"),
                   "division_label": frame.get("division_label"),
                   # Der Meister aus den Playoffs (#2404) gehört zu keiner Staffel - ``staffel`` bleibt leer.
                   "staffel": None if staffel_kind(tournament) else (tournament.get("league_context") or {}).get("staffel"),
                   "display_name": champion.get("display_name"), "final_table_id": final["id"], "version": final["version"]},
        "player_ids": await champion_players(db, tid, registration),
        "suspended": False, "updated_at": now,
    }
    existing = await db.tournament_awards.find_one({**own, "registration_id": registration["id"]}, {"_id": 0, "id": 1})
    award_id = existing["id"] if existing else new_id()
    await db.tournament_awards.update_one({**own, "registration_id": registration["id"]},
                                          {"$set": doc, "$setOnInsert": {"id": award_id, "created_at": now}}, upsert=True)
    await db.tournament_awards.delete_many({**own, "id": {"$ne": award_id}})
    return 1


async def suspend_champion(db, tournament_id: str) -> None:
    """Wieder geöffnet: Der Meister-Eintrag ruht (unsichtbar), bis neu abgeschlossen ist - bleibt es dasselbe Team, bleibt der Eintrag.
    Die Belohnungen der Staffel (F.4, Nr. 166) ruhen mit."""
    from services.awards import forget_outcome

    forget_outcome(db, tournament_id)
    await db.tournament_awards.update_many({"tournament_id": tournament_id}, {"$set": {"suspended": True, "updated_at": now_utc().isoformat()}})


# ---------------------------------------------------------------- Season folgt den Staffeln

async def season_staffeln(db, season_id: str) -> list[dict]:
    return await db.tournaments.find({"league_context.season_id": season_id, **ONLY_LEAGUE},
                                     {"_id": 0, "id": 1, "status": 1, "final_table": 1, "league_context.kind": 1}).to_list(500)


async def _season_done(db, season_id: str) -> bool:
    """Alle Staffeln aller Arten abgeschlossen - und nichts Eingeschaltetes fehlt noch."""
    if not all_closed(await season_staffeln(db, season_id)):
        return False
    # Playoffs oder Relegation eingeschaltet, aber noch nicht angelegt (F.6, #2404): Die Season läuft weiter.
    from services import league_postseason

    return not await league_postseason.missing(db, season_id)


async def champion_without_playoffs(db, season_id: str | None) -> dict | None:
    """Meister ohne Playoffs (Nr. 251): Spielt die oberste Liga N keine Playoffs, obwohl der Meister aus ihnen kommen sollte, ist
    Meister das beste verbliebene Team der Tabelle - sobald die Season fertig ist. Der Eintrag steht am Endstand der Staffel dieses
    Teams (``champion`` mit ``champion_fallback``) und in ``tournament_awards``. Läuft die Season wieder (Wiederöffnen) oder gibt es
    doch Playoffs, verschwindet er - nie ein Meister aus der Tabelle neben einem aus den Playoffs. Antwort: der Meister
    (``{tournament_id, registration_id, display_name, team_id}``) oder ``None``."""
    if not season_id:
        return None
    from services import league_postseason
    from services.awards import forget_outcome

    # Ohne „Meister aus Playoffs“ gibt es hier nichts zu tun - eine Season ohne Einstellungen kostet eine Abfrage, mehr nicht.
    season = await db.league_seasons.find_one({"id": season_id}, {"_id": 0, "postseason": 1})
    if (((season or {}).get("postseason") or {}).get("champion_source") if isinstance((season or {}).get("postseason"), dict) else None) != "playoffs":
        return None

    wanted = await league_postseason.table_champion(db, season_id) if await _season_done(db, season_id) else None
    marked = await db.league_final_tables.find({"season_id": season_id, "active": True, "kind": None, "champion_fallback": True},
                                               {"_id": 0, "id": 1, "tournament_id": 1, "champion": 1}).to_list(ITEM_LIMIT)
    for final in marked:
        if (wanted and final["tournament_id"] == wanted["tournament_id"]
                and (final.get("champion") or {}).get("registration_id") == wanted["registration_id"]):
            continue
        await db.league_final_tables.update_one({"id": final["id"]}, {"$set": {"champion": None}, "$unset": {"champion_fallback": ""}})
        forget_outcome(db, final["tournament_id"])
        await db.tournament_awards.delete_many({"tournament_id": final["tournament_id"], "reward_key": None})
    if not wanted:
        return None
    tournament = await db.tournaments.find_one({"id": wanted["tournament_id"]}, {"_id": 0})
    final = await active_final(db, wanted["tournament_id"])
    if not tournament or not final:
        return None
    champion = {key: wanted.get(key) for key in ("registration_id", "display_name", "team_id")}
    await db.league_final_tables.update_one({"id": final["id"], "active": True}, {"$set": {"champion": champion, "champion_fallback": True}})
    await record_champion(db, tournament, {**final, "champion": champion}, await _frame(db, tournament))
    return wanted


async def _season_follows(db, season_id: str | None, actor_id: str | None, tournament_id: str) -> str | None:
    """Sind alle Staffeln abgeschlossen, ist die Season „beendet“ (mit Protokoll); wird eine wieder geöffnet, läuft sie wieder -
    aber nur, wenn der Abschluss sie beendet hat (``final_closed_at``), nie gegen eine Schaltung von Hand."""
    if not season_id:
        return None
    now = now_utc().isoformat()
    closed = await _season_done(db, season_id)
    if closed:
        changed = await db.league_seasons.update_one({"id": season_id, "status": "active"},
                                                     {"$set": {"status": "completed", "final_closed_at": now, "updated_at": now}})
        change = ("active", "completed")
    else:
        changed = await db.league_seasons.update_one({"id": season_id, "status": "completed", "final_closed_at": {"$nin": [None, ""]}},
                                                     {"$set": {"status": "active", "final_closed_at": None, "updated_at": now}})
        change = ("completed", "active")
    if not changed.modified_count:
        return None
    await db.audit_logs.insert_one({"id": new_id(), "action": "league.season.status", "target_id": season_id, "actor_id": actor_id,
                                    "data": {"from": change[0], "to": change[1], "trigger": "final_table", "tournament_id": tournament_id},
                                    "created_at": now})
    return change[1]


# ---------------------------------------------------------------- Nachrichten an die Captains

async def notify_captains(db, tournament: dict, final: dict, frame: dict, event: str, *, only: set[str] | None = None) -> int:
    """Captains und Vertreter jeder Seite der Staffel: „abgeschlossen“ bzw. „wieder geöffnet“ - je Fassung und Person einmal.
    ``only``: nur diese Personen (der Saisonende-Moment holt Zurückgestelltes nach, #1639)."""
    from services.match_audience import responsible_ids, teams_by_id
    from services.user_notifications import create_user_notification

    try:
        registrations = await db.tournament_registrations.find(
            {"tournament_id": tournament["id"], "status": {"$in": ["approved", "checked_in"]}}, {"_id": 0}).to_list(REGISTRATION_LIMIT)
        teams = await teams_by_id(db, registrations)
        people: set[str] = set()
        # Der Meister (#1639, Fabian 26.11., A): Er erfährt es mit dem Saisonende-Moment - eine Nachricht, nicht zwei. Zurückgestellt am
        # Meister-Eintrag (M3): Erreicht ihn der Moment nicht, schickt der Abgleich diese Nachricht wie bisher.
        champion = (final.get("champion") or {}).get("registration_id") if event == "closed" and only is None else None
        owed: set[str] = set()
        for registration in registrations:
            persons = responsible_ids(registration, teams.get(registration.get("team_id") or ""))
            if registration["id"] == champion:
                owed |= persons
            else:
                people |= persons
        if only is not None:
            people = people & only
        if owed:
            from services.league_rewards import owe_to_moment

            await owe_to_moment(db, tournament["id"], champion, final["id"], {"close": sorted(owed)})
        league, season = frame["league"], frame["season"]
        url = (f"/liga/{league.get('slug')}/{season.get('slug')}" if league.get("slug") and season.get("slug")
               else f"/tournaments/{tournament.get('slug') or tournament['id']}")
        name = tournament.get("title") or "Die Staffel"
        if event == "closed":
            champion = (final.get("champion") or {}).get("display_name")
            title = "Staffel abgeschlossen"
            text = f"{name}: Der Endstand steht fest." + (f" Meister: {champion}." if champion else "")
        else:
            title = "Staffel wieder geöffnet"
            text = f"{name}: Die Liga-Leitung hat den Abschluss wieder geöffnet. Der Endstand wird geprüft und danach neu festgestellt."
        sent = 0
        for user_id in sorted(people):
            if await create_user_notification(user_id, title, text, url=url, kind=KIND,
                                              meta={"reason": "league_final", "dedupe_key": f"league-final:{final['id']}:{event}:{user_id}",
                                                    # Eindeutig je Person und Schlüssel (#1639, Prüfung 3) - auch beim Nachholen.
                                                    "unique_dedupe": True}):
                sent += 1
        return sent
    except Exception:  # noqa: BLE001 - der Abschluss steht, die Nachricht hält ihn nicht auf
        logger.warning("[league_final] Nachricht zu Staffel %s nicht verschickt", log_safe(tournament.get("id")), exc_info=True)
        return 0


# ---------------------------------------------------------------- Abschließen

async def _join_tv_finale(db, season_id: str | None, tournament_id: str) -> None:
    """Abschluss während eines laufenden Saisonfinales (#1641, Nr. 241): Der TV dieser Staffel geht sofort mit."""
    from services.league_finale import join_running

    await join_running(db, season_id, tournament_id)


async def _forget_tv_finale(db, season_id: str | None) -> None:
    """Wiederöffnen (#1641): Die Auf- und Absteiger der Season stehen nicht mehr fest - der TV-Schritt fällt an allen Staffeln weg."""
    from services.league_finale import forget

    await forget(db, season_id)


async def _follow_up(what: str, tournament_id: str, step):
    """Ein Schritt nach dem Abschluss bzw. dem Wiederöffnen: Sein Fehler wird geloggt und hält nichts auf."""
    try:
        return await step()
    except Exception:  # noqa: BLE001 - der Endstand steht schon
        logger.exception("[league_final] %s für Staffel %s fehlgeschlagen", what, log_safe(tournament_id))
        return None

async def close(db, tournament: dict, actor: dict, *, conflict_reason: str | None = None, now: datetime | None = None) -> dict:
    """Schließt die Staffel ab. Der Aufrufer hält die Schreibsperre des Turniers und hat das Recht geprüft. Atomar: Den Abschluss
    gewinnt, wer das Turnier zuerst markiert - jeder zweite bekommt 409.

    **Season-Sperre** (Nr. 232): Der Abschluss hält ``league_season_resource`` - dieselbe Sperre wie Änderungen an einer Liga N
    (``league_service.update_division``, Anlegen, Löschen) und der Entscheid über Staffeln hinweg. Abschlüsse einer Season laufen so
    nacheinander: Der zweite sieht den ersten schon abgeschlossen (Sperrgrund ``zone_cross_tie``), und die Zonen, die der Endstand
    festhält, ändern sich nicht mitten im Abschluss. Reihenfolge wie überall: erst Turnier, dann Season. Wer nicht drankommt: 409."""
    season_id = ((tournament or {}).get("league_context") or {}).get("season_id")
    if not season_id:
        return await _close(db, tournament, actor, conflict_reason=conflict_reason, now=now)
    try:
        async with mutation_lock(db, league_season_resource(season_id)):
            return await _close(db, tournament, actor, conflict_reason=conflict_reason, now=now)
    except MutationLockBusy:
        raise FinalProblem(SEASON_BUSY, 409) from None


async def _close(db, tournament: dict, actor: dict, *, conflict_reason: str | None = None, now: datetime | None = None) -> dict:
    if not is_league_staffel(tournament):
        raise FinalProblem("Das gibt es nur in einer Liga-Staffel.", 404)
    if is_closed(tournament):
        raise FinalProblem(ALREADY_CLOSED, 409)
    now = now or now_utc()
    tid = tournament["id"]
    override = await _conflict_override(db, actor, tid, conflict_reason)
    frame = await _frame(db, tournament)
    kind = frame["kind"]
    extra = {}
    if kind:
        # Playoffs und Relegation (F.6, #2404): statt der Tabelle die Plätze aus dem Baum bzw. die Paarungen mit Ergebnis.
        from services import league_postseason_final

        extra = await league_postseason_final.rows_of(db, tournament)
        rows = extra["rows"]
    else:
        rows = await live_rows(db, tournament)
    found = await blockers(db, tournament, frame["season"], rows=None if kind else rows, decisive=False if kind else frame["decisive"],
                           zones=frame["zones"], now=now, playoff_places=frame["playoff_places"])
    if found:
        raise FinalProblem("Abschließen geht noch nicht: " + ", ".join(row["label"] for row in found) + ".", 409, blockers=found)
    last = await db.league_final_tables.find({"tournament_id": tid}, {"_id": 0, "version": 1}).sort("version", -1).to_list(1)
    context = tournament.get("league_context") or {}
    final = {
        "id": new_id(), "tournament_id": tid, "league_id": context.get("league_id"), "season_id": context.get("season_id"),
        "division_id": context.get("division_id"), "staffel": context.get("staffel"),
        "version": int((last[0] if last else {}).get("version") or 0) + 1, "active": True,
        "closed_at": now.isoformat(), "closed_by": actor.get("id"),
        "title": {"league": frame["league"].get("name"), "season": frame["season"].get("name"),
                  "division": frame.get("division_label"), "tournament": tournament.get("title")},
        "rows": rows, "participants": len([row for row in rows if not row.get("exit")]),
        "champion_place": frame["decisive"],
        "champion": (playoff_champion(rows) if kind else champion_of(rows)) if frame["decisive"] else None,
        # Staffel-Art (F.6): nur an Playoff- und Relegations-Fassungen - eine Fassung ohne ``kind`` ist ein Tabellen-Endstand.
        **({"kind": kind} if kind else {}),
        **({"winner": playoff_champion(rows), "final_match_id": extra.get("final_match_id")} if kind == PLAYOFF else {}),
        **({"outcome": extra.get("outcome") or {}} if kind == RELEGATION else {}),
        # Was für die Playoffs dieser Liga N beim Abschluss galt (Nr. 228): Plätze je Staffel und „Meister aus“.
        **({"postseason": frame["postseason"]} if frame.get("postseason") else {}),
        "decisions": applied_decisions(tournament, rows), "rules": await _rules_snapshot(db, tournament, frame),
        # Auf- und Abstieg (F.2, Nr. 158/159): die Zonen der Liga N von jetzt und je Team die Zone - daraus entsteht die neue Season.
        "zones": frame["zones"] or {},
        "promotion": {row["registration_id"]: row.get("zone") for row in rows if row.get("registration_id") and row.get("zone")},
        # Season-Historie (F.2): Teams, Co-Teams und eingesetzte Spieler je Anmeldung.
        **await _people(db, tournament, rows),
        "status_before": tournament.get("status"),
        "reopened_at": None, "reopened_by": None, "reopen_reason": None, "created_at": now.isoformat(),
    }
    mark = {"id": final["id"], "version": final["version"], "closed_at": final["closed_at"]}
    claimed = await db.tournaments.update_one(
        {"id": tid, "final_table": None},
        {"$set": {"final_table": mark, "status": "completed", "status_before_final": tournament.get("status"), "updated_at": final["closed_at"]},
         # Ein übrig gebliebener TV-Schritt (#1641) gilt nicht für den neuen Endstand - erst „Weiter“ zeigt ihn wieder.
         "$unset": {TV_FINALE: ""}})
    if not claimed.modified_count:
        raise FinalProblem(ALREADY_CLOSED, 409)
    # Scheitert das Schreiben der Fassung - aus welchem Grund auch immer -, fällt die Marke wieder weg: Die Staffel bleibt offen und
    # lässt sich erneut abschließen, statt ohne Endstand gesperrt festzuhängen (N3).
    try:
        await db.league_final_tables.insert_one(dict(final))
    except BaseException as failure:
        await db.tournaments.update_one({"id": tid, "final_table.id": final["id"]},
                                        {"$set": {"final_table": None, "status": tournament.get("status")}, "$unset": {"status_before_final": ""}})
        if isinstance(failure, DuplicateKeyError):
            raise FinalProblem(ALREADY_CLOSED, 409) from None
        raise

    # Ab hier steht der Abschluss. Was folgt, darf ihn nicht mehr kippen - ein Fehler steht im Log, der Endstand bleibt.
    async def record_override() -> None:
        if override:
            from services import league_permissions

            await league_permissions.record_override(db, actor, action="final_close", target_id=tid, reason=override, final_table_id=final["id"])

    async def audit() -> None:
        await db.audit_logs.insert_one({
            "id": new_id(), "action": "league.final.close", "actor_id": actor.get("id"), "target_id": tid,
            "data": {"final_table_id": final["id"], "version": final["version"], "season_id": context.get("season_id"),
                     "champion_registration_id": (final["champion"] or {}).get("registration_id"), "teams": final["participants"]},
            "created_at": final["closed_at"]})

    await _follow_up("Protokoll der Notausnahme", tid, record_override)
    await _follow_up("Meister-Eintrag", tid, lambda: record_champion(db, {**tournament, "status": "completed"}, final, frame))
    # Belohnungen (F.4, Nr. 165): sofort mit dem Abschluss, aus dem Endstand - mit Nachricht an alle, die etwas gewinnen oder verlieren.
    if not kind:
        # Die Zusammenstellung der Season gilt dem Tabellenplatz (Nr. 214) - eine Playoff- oder Relegations-Fassung vergibt sie nicht.
        await _follow_up("Belohnungen", tid, lambda: league_rewards.grant_and_notify(db, {**tournament, "status": "completed"}, final, frame))
    # Meister ohne Playoffs (Nr. 251) **vor** dem Stand der Season: Was auf „beendet“ wartet (Discord-Saisonende) und die Nachricht an
    # die Captains kennen den Meister dann schon.
    kept = await _follow_up("Meister ohne Playoffs", tid, lambda: champion_without_playoffs(db, context.get("season_id")))
    if kept and kept.get("tournament_id") == tid:
        final = {**final, "champion": {key: kept.get(key) for key in ("registration_id", "display_name", "team_id")}, "champion_fallback": True}
    season_status = await _follow_up("Stand der Season", tid, lambda: _season_follows(db, context.get("season_id"), actor.get("id"), tid))
    await _follow_up("TV-Saisonfinale", tid, lambda: _join_tv_finale(db, context.get("season_id"), tid))
    await _follow_up("Protokoll", tid, audit)
    await _follow_up("Nachricht an die Captains", tid, lambda: notify_captains(db, tournament, final, frame, "closed"))
    return {"final": final, "season_status": season_status}


# ---------------------------------------------------------------- Wieder öffnen (Nr. 155)

def second_person_override(final: dict, actor: dict, emergency_reason) -> str | None:
    """Wieder öffnet eine zweite Person. ``None``: Sie ist es. Der Superadmin, der selbst abgeschlossen hat, nur als Notausnahme
    mit Grund (wird zurückgegeben)."""
    from services.league_permissions import is_superadmin

    if final.get("closed_by") != actor.get("id"):
        return None
    if not is_superadmin(actor):
        raise FinalProblem(SECOND_PERSON, 403)
    reason = " ".join(str(emergency_reason or "").split())
    if len(reason) < REASON_MIN:
        raise FinalProblem(SECOND_PERSON_SUPERADMIN, 403)
    return reason[:REASON_MAX]


async def reopen(db, tournament: dict, actor: dict, reason, *, conflict_reason: str | None = None, emergency_reason: str | None = None,
                 now: datetime | None = None) -> dict:
    """Öffnet die abgeschlossene Staffel wieder. Der Aufrufer hält die Schreibsperre des Turniers und hat das Recht geprüft.

    **Season-Sperre** (Nr. 232): wie der Abschluss - Wiederöffnen, Abschließen, Anlegen der Playoffs und „Setzliste neu berechnen“
    einer Season laufen nacheinander. Reihenfolge wie überall: erst Turnier, dann Season. Wer nicht drankommt: 409."""
    season_id = ((tournament or {}).get("league_context") or {}).get("season_id")
    if not season_id:
        return await _reopen(db, tournament, actor, reason, conflict_reason=conflict_reason, emergency_reason=emergency_reason, now=now)
    try:
        async with mutation_lock(db, league_season_resource(season_id)):
            return await _reopen(db, tournament, actor, reason, conflict_reason=conflict_reason, emergency_reason=emergency_reason, now=now)
    except MutationLockBusy:
        raise FinalProblem(SEASON_BUSY, 409) from None


async def _reopen(db, tournament: dict, actor: dict, reason, *, conflict_reason: str | None = None, emergency_reason: str | None = None,
                  now: datetime | None = None) -> dict:
    """Die Fassung bleibt im Verlauf, die Tabelle wird wieder gerechnet, der Meister-Eintrag ruht."""
    from services import league_permissions

    if not is_league_staffel(tournament):
        raise FinalProblem("Das gibt es nur in einer Liga-Staffel.", 404)
    tid = tournament["id"]
    final = await active_final(db, tid)
    if not is_closed(tournament):
        raise FinalProblem(NOT_CLOSED, 409)
    if not final:
        # Abgebrochener Abschluss (N-b): Marke ohne Fassung - freigeben statt festhängen.
        return await _free_incomplete(db, tournament, actor, reason, conflict_reason=conflict_reason, now=now)
    text = reason_text(reason, "einen Grund für das Wiederöffnen")
    emergency = second_person_override(final, actor, emergency_reason)
    override = await _conflict_override(db, actor, tid, conflict_reason)
    # Playoffs oder Relegation laufen schon (F.6, #2404): Ob das Wiederöffnen dann gesperrt ist, sagt die Einstellung der Season.
    from services import league_postseason

    refusal = await league_postseason.reopen_refusal(db, tournament)
    if refusal:
        raise FinalProblem(refusal, 409)
    now = now or now_utc()
    claimed = await db.league_final_tables.update_one(
        {"id": final["id"], "active": True},
        {"$set": {"active": False, "reopened_at": now.isoformat(), "reopened_by": actor.get("id"), "reopen_reason": text}})
    if not claimed.modified_count:
        raise FinalProblem(NOT_CLOSED, 409)
    status = tournament.get("status_before_final") or final.get("status_before") or "live"
    # Scheitert das Entsperren der Staffel, gilt die Fassung wieder - sonst wäre die Staffel gesperrt, ohne Endstand (N3).
    try:
        await db.tournaments.update_one({"id": tid}, {"$set": {"final_table": None, "status": status, "updated_at": now.isoformat()},
                                                      "$unset": {"status_before_final": "", TV_FINALE: ""}})
    except BaseException:
        await db.league_final_tables.update_one(
            {"id": final["id"]}, {"$set": {"active": True, "reopened_at": None, "reopened_by": None, "reopen_reason": None}})
        raise
    context = tournament.get("league_context") or {}

    async def record_overrides() -> None:
        for kind, why in (("final_reopen_own", emergency), ("final_reopen", override)):
            if why:
                await league_permissions.record_override(db, actor, action=kind, target_id=tid, reason=why, final_table_id=final["id"])

    async def audit() -> None:
        await db.audit_logs.insert_one({
            "id": new_id(), "action": "league.final.reopen", "actor_id": actor.get("id"), "target_id": tid,
            "data": {"final_table_id": final["id"], "version": final["version"], "season_id": context.get("season_id"), "reason": text},
            "created_at": now.isoformat()})

    async def tell() -> None:
        await notify_captains(db, tournament, final, await _frame(db, tournament), "reopened")

    await _follow_up("Protokoll der Notausnahme", tid, record_overrides)
    await _follow_up("Ruhen des Meister-Eintrags", tid, lambda: suspend_champion(db, tid))
    await _follow_up("TV-Saisonfinale", tid, lambda: _forget_tv_finale(db, context.get("season_id")))
    season_status = await _follow_up("Stand der Season", tid, lambda: _season_follows(db, context.get("season_id"), actor.get("id"), tid))
    await _follow_up("Meister ohne Playoffs", tid, lambda: champion_without_playoffs(db, context.get("season_id")))
    await _follow_up("Protokoll", tid, audit)
    await _follow_up("Nachricht an die Captains", tid, tell)
    return {"final": {**final, "active": False, "reopened_at": now.isoformat(), "reopened_by": actor.get("id"), "reopen_reason": text},
            "season_status": season_status}


async def _free_incomplete(db, tournament: dict, actor: dict, reason, *, conflict_reason: str | None, now: datetime | None) -> dict:
    """Ein Abschluss, der nach der Marke am Turnier und vor der Fassung abbrach (Prozessende, Absturz): Die Staffel ist gesperrt, einen
    Endstand gibt es nicht. Wieder öffnen nimmt die Marke zurück - mit Grund und Protokoll, ohne zweite Person (es gibt keine Fassung
    und niemanden, der sie abgeschlossen hat) und ohne Nachricht (die Captains haben vom Abschluss nie erfahren)."""
    from services import league_permissions

    tid = tournament["id"]
    mark = tournament.get("final_table") or {}
    text = reason_text(reason, "einen Grund für das Wiederöffnen")
    override = await _conflict_override(db, actor, tid, conflict_reason)
    now = now or now_utc()
    status = tournament.get("status_before_final") or "live"
    freed = await db.tournaments.update_one({"id": tid, "final_table.id": mark.get("id")},
                                            {"$set": {"final_table": None, "status": status, "updated_at": now.isoformat()},
                                             "$unset": {"status_before_final": "", TV_FINALE: ""}})
    if not freed.modified_count:
        raise FinalProblem(NOT_CLOSED, 409)

    async def record_override() -> None:
        if override:
            await league_permissions.record_override(db, actor, action="final_reopen", target_id=tid, reason=override, final_table_id=mark.get("id"))

    async def audit() -> None:
        await db.audit_logs.insert_one({
            "id": new_id(), "action": "league.final.repair", "actor_id": actor.get("id"), "target_id": tid,
            "data": {"final_table_id": mark.get("id"), "version": mark.get("version"),
                     "season_id": (tournament.get("league_context") or {}).get("season_id"), "reason": text},
            "created_at": now.isoformat()})

    await _follow_up("Protokoll der Notausnahme", tid, record_override)
    await _follow_up("Protokoll", tid, audit)
    return {"final": {"id": mark.get("id"), "version": mark.get("version"), "active": False, "incomplete": True}, "season_status": None}


# ---------------------------------------------------------------- Cockpit

def _history_row(final: dict, names: dict[str, str]) -> dict:
    return {"id": final["id"], "version": final.get("version"), "active": bool(final.get("active")),
            "closed_at": final.get("closed_at"), "closed_by_name": names.get(final.get("closed_by") or "") or "Liga-Leitung",
            "reopened_at": final.get("reopened_at"),
            "reopened_by_name": (names.get(final.get("reopened_by") or "") or "Liga-Leitung") if final.get("reopened_at") else None,
            "reopen_reason": final.get("reopen_reason"),
            "champion": (final.get("champion") or {}).get("display_name"), "teams": final.get("participants"),
            "rules_label": ((final.get("rules") or {}).get("version") or {}).get("label")}


async def _names(db, user_ids: set[str]) -> dict[str, str]:
    ids = sorted(user_id for user_id in user_ids if user_id)
    if not ids:
        return {}
    rows = await db.users.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "display_name": 1, "username": 1}).to_list(len(ids) + 1)
    return {row["id"]: row.get("display_name") or row.get("username") or "Liga-Leitung" for row in rows}


LATE_ENTRY_HINT = ("Für ein nach dem Start zugeteiltes Team ist noch nicht entschieden, welche Spiele es bekommt. Kein Sperrgrund - "
                   "entscheide es unter „Nachmeldungen“, solange noch Wochen offen sind.")


async def _late_entry_hints(db, tournament: dict, season: dict | None) -> list[dict]:
    from services.league_late_entry import OPEN, _name, is_active

    rows = await db.tournament_registrations.find({"tournament_id": tournament["id"], "late_entry.state": OPEN},
                                                  {"_id": 0, "id": 1, "display_name": 1, "team_name": 1, "squad_name": 1, "status": 1,
                                                   "removal": 1}).to_list(REGISTRATION_LIMIT)
    items = [{"text": _name(row), "url": f"/admin/leagues/seasons/{(season or {}).get('id')}#nachmeldungen"} for row in rows if is_active(row)]
    return [_blocker("late_entry_open", "Nachmeldung nicht entschieden", LATE_ENTRY_HINT, items)] if items else []


async def staffel_overview(db, tournament: dict, season: dict, user: dict, *, decisive: bool, division_label: str | None,
                           can_act: bool, zones: dict | None = None, now: datetime | None = None, playoff_places: int = 0) -> dict:
    """Eine Staffel im Cockpit: Stand, Sperrgründe mit Link, Vorschau bzw. Endstand, Gleichstand auf Platz 1, Verlauf."""
    from services import league_permissions
    from services.league_table import can_decide, public_rules

    tid = tournament["id"]
    kind = staffel_kind(tournament)
    history = await db.league_final_tables.find({"tournament_id": tid}, {"_id": 0, "rows": 0}).sort("version", -1).to_list(HISTORY_LIMIT)
    active = next((row for row in history if row.get("active")), None) if is_closed(tournament) else None
    names = await _names(db, {value for row in history for value in (row.get("closed_by"), row.get("reopened_by"))})
    own_ids = await own_registration_ids(db, user, tid)
    own_team = bool(own_ids)
    superadmin = league_permissions.is_superadmin(user)
    base = {
        "tournament_id": tid, "title": tournament.get("title"), "slug": tournament.get("slug"),
        "staffel": (tournament.get("league_context") or {}).get("staffel"), "division_label": division_label,
        # Staffel-Art (F.6, #2404): ``kind`` und das fertige Wort („Staffel A“, „Playoffs“, „Relegation“).
        **({"kind": kind, "label": staffel_label(tournament)} if kind else {}),
        "status": tournament.get("status"), "champion_place": decisive, "own_team": own_team,
        "history": [_history_row(row, names) for row in history],
        # Zonen der Liga N (F.2): was gilt bzw. beim Abschluss galt - für den Satz unter der Tabelle.
        "zones": zones, "zones_label": league_zones.summary(zones),
        # Belohnungen (F.4): wie viele gerade gelten - beim Wiederöffnen ruhen sie und zählen nicht.
        "rewards": await db.tournament_awards.count_documents({"tournament_id": tid, "reward_key": {"$type": "string"},
                                                               "suspended": {"$ne": True}}),
        # Nr. 167: Teams, deren Spieler-Belohnung mangels Aufstellung an den Kader ging (Hinweis im Cockpit).
        "rewards_roster_fallback": sorted({(row.get("league") or {}).get("display_name") or "Team" async for row in db.tournament_awards.find(
            {"tournament_id": tid, "reward_key": {"$type": "string"}, "suspended": {"$ne": True}, "roster_fallback": True},
            {"_id": 0, "league.display_name": 1})}),
    }
    if not is_closed(tournament):
        # Nachmeldung (#2422): Hinweis, kein Sperrgrund - die Leitung hat noch nicht entschieden, welche Spiele das Team bekommt.
        base["hints"] = await _late_entry_hints(db, tournament, season)
    if is_closed(tournament) and not active:
        # Abgebrochener Abschluss (N-b): ehrlich als solcher - gesperrt, ohne Endstand, mit „Wieder öffnen“ als Ausweg.
        return {**base, "closed": False, "incomplete": True, "final": None, "standings": await current_rows(db, tournament),
                "table_rules": public_rules(tournament), "blockers": [_blocker("incomplete_close", "Abschluss unvollständig", INCOMPLETE, [])],
                "ties": [], "can_decide": False, "champion": None, "can_close": False, "closed_by_me": False,
                "can_reopen": can_act and (not own_team or superadmin)}
    if active:
        rows = (await frozen_rows(db, tournament)) or []
        closed_by_me = active.get("closed_by") == user.get("id")
        return {**base, "closed": True, "final": {**public_final(active), "id": active["id"],
                                                  "closed_by_name": names.get(active.get("closed_by") or "") or "Liga-Leitung"},
                "standings": rows, "table_rules": (active.get("rules") or {}).get("table"),
                "zones": active.get("zones") or zones, "zones_label": league_zones.summary(active.get("zones") or zones),
                "blockers": [], "ties": [], "can_decide": False, "can_close": False,
                "closed_by_me": closed_by_me,
                # Wieder öffnen: zweite Person; wer selbst abgeschlossen hat, nur als Superadmin mit Notausnahme.
                "can_reopen": can_act and (not closed_by_me or superadmin) and (not own_team or superadmin)}
    rows = await current_rows(db, tournament)
    if kind:
        found = await blockers(db, tournament, season, rows=None, now=now)
        return {**base, "closed": False, "final": None, "standings": rows, "table_rules": None, "blockers": found, "ties": [],
                "can_decide": False, "champion": playoff_champion(rows) if decisive else None,
                "can_close": can_act and not found and (not own_team or superadmin), "closed_by_me": False, "can_reopen": False}
    found = await blockers(db, tournament, season, rows=rows, decisive=decisive, zones=zones, now=now, playoff_places=playoff_places)
    # Je Gleichstand: Gehört die Person zu einer der Seiten? Dann entscheidet eine andere (wie im Reiter „Tabelle“). Dazu die
    # Gleichstände an einer Zonengrenze (F.2) - nur die, die noch nicht im Meister-Gleichstand stehen - und an der Playoff-Grenze (F.6).
    ties = [{**tie, "own_team": bool(own_ids & set(tie["registration_ids"]))}
            for tie in [*classify_ties(rows, decisive=decisive, zones=zones),
                        *playoff_boundary_ties(rows, playoff_places, decisive=decisive, zones=zones)]]
    return {**base, "closed": False, "final": None, "standings": rows, "table_rules": public_rules(tournament), "blockers": found,
            "ties": ties, "can_decide": can_decide(tournament),
            "champion": champion_of(rows) if decisive else None,
            "can_close": can_act and not found and (not own_team or superadmin), "closed_by_me": False, "can_reopen": False}


async def season_overview(db, season: dict, user: dict, *, now: datetime | None = None) -> dict:
    """Das Cockpit der Season: je Staffel der Stand, dazu ob die Season abgeschlossen ist."""
    from services import league_permissions
    from services.league_service import division_label

    capabilities = await league_permissions.capabilities_of(db, user, season.get("league_id"))
    can_act = CLOSE_CAPABILITY in capabilities
    divisions = {row["id"]: row for row in await db.league_divisions.find({"season_id": season["id"]}, {"_id": 0}).to_list(50)}
    top = await top_division_id(db, season["id"])
    levels = division_levels(divisions.values())
    tournaments = await db.tournaments.find({"league_context.season_id": season["id"], **ONLY_LEAGUE},
                                            {"_id": 0, "creation_key": 0, "billing": 0}).to_list(500)
    tournaments = [row for row in tournaments if is_closed(row) or row.get("status") not in IGNORED_STAFFEL_STATUSES]
    # Reguläre Staffeln nach Buchstabe, dahinter die Playoffs und die Relegation der Liga N (F.6, #2404).
    tournaments.sort(key=lambda row: ((divisions.get(row["league_context"].get("division_id")) or {}).get("level") or 99,
                                      bool(staffel_kind(row)), str(row["league_context"].get("staffel") or "")))
    from services import league_postseason

    from_playoffs = await league_postseason.champion_from_playoffs(db, season, divisions.get(top))
    staffeln = []
    for tournament in tournaments:
        division = divisions.get(tournament["league_context"].get("division_id")) or {}
        kind = staffel_kind(tournament)
        is_top = bool(division) and division.get("id") == top
        snapshot = await league_postseason.close_snapshot(db, season, division) if division and not kind else None
        staffeln.append(await staffel_overview(
            db, tournament, season, user, decisive=is_top and ((kind == PLAYOFF) if from_playoffs else kind is None),
            division_label=division_label(division) if division.get("level") is not None else None, can_act=can_act,
            zones=league_zones.effective(division, levels) if division and not kind else None, now=now,
            playoff_places=int((snapshot or {}).get("per_staffel") or 0)))
    # Plätze über Staffeln hinweg (#1627): je Liga N mit der Regel die Kandidaten, der offene Gleichstand und der Entscheid - mit dem
    # Stand von jetzt, solange nicht alle Staffeln abgeschlossen sind.
    cross = []
    for division in sorted(divisions.values(), key=lambda row: row.get("level") if isinstance(row.get("level"), int) else 99):
        mine = [row for row in tournaments if row["league_context"].get("division_id") == division["id"] and not staffel_kind(row)]
        if not mine:
            continue
        tables = {row["tournament_id"]: row["standings"] for row in staffeln if not row["closed"]}
        found = await league_cross_zones.resolve(db, division["id"], live={row["id"]: tables.get(row["id"]) or [] for row in mine if not is_closed(row)})
        if found:
            own: set[str] = set()
            for row in mine:
                own |= await own_registration_ids(db, user, row["id"])
            cross.append(league_cross_zones.view(found, division_label(division), own))
    # Eingeschaltet, aber noch nicht angelegt (F.6): Solange ist die Season nicht abgeschlossen - das Cockpit nennt, was fehlt.
    postseason_missing = await league_postseason.missing(db, season["id"])
    return {
        "cross": cross, "cross_methods": league_cross_zones.METHODS,
        "season": {"id": season["id"], "name": season.get("name"), "status": season.get("status"),
                   "closed": bool(staffeln) and all(row["closed"] for row in staffeln) and not postseason_missing},
        **({"postseason_missing": postseason_missing} if postseason_missing else {}),
        "can_act": can_act, "superadmin": league_permissions.is_superadmin(user), "methods": METHODS,
        # Gibt es schon eine neue Season aus dieser (F.2, Nr. 162)? Dann sagt „Wieder öffnen“, dass die Übernahme dort neu zu berechnen ist.
        "successor": await db.league_seasons.find_one({"predecessor_id": season["id"]}, {"_id": 0, "id": 1, "name": 1}),
        "responsible": f"„{league_permissions.CAPABILITY_LABELS[CLOSE_CAPABILITY]}“",
        "staffeln": staffeln,
    }


async def version_view(db, tournament_id: str, version: int) -> dict:
    """Eine Fassung aus dem Verlauf mit ihrer Tabelle - für die Leitung."""
    final = await db.league_final_tables.find_one({"tournament_id": tournament_id, "version": version}, {"_id": 0})
    if not final:
        raise FinalProblem("Diese Fassung gibt es nicht.", 404)
    names = await _names(db, {final.get("closed_by"), final.get("reopened_by")})
    return {**_history_row(final, names), "standings": final.get("rows") or [], "decisions": public_final(final)["decisions"],
            "table_rules": (final.get("rules") or {}).get("table")}
