"""Liga-Staffel in der Turnierverwaltung (#2109): was dort geändert werden darf und was nicht.

Eine Staffel ist ein Turnier mit ``league_context`` (docs/LIGA.md). Viele ihrer Werte kommen aus der Season (und der
Liga N) und werden beim „Übertragen“ überschrieben (``league_service.SYNC_GROUPS``); andere stehen beim Anlegen fest,
weil es sie in der Liga nicht gibt (Anmeldung, Check-in, Discord, Jahreswertung …). Das Formular zeigt sie nur
lesend oder gar nicht - der Server lehnt Änderungen daran trotzdem ab, damit nichts still beim nächsten Übertragen
verschwindet.

Das Übertragen selbst (``league_service.sync_staffel``, ``apply_visibility``) schreibt direkt in die Datenbank und
läuft nicht über ``update_tournament`` - es bleibt davon unberührt.
"""
from __future__ import annotations


from services import league_late, league_participants
from services.league_scope import is_league_staffel
from services.date_text import as_utc
from services import league_division_name

FROM_SEASON = "Kommt aus der Season – dort ändern und übertragen."
NOT_IN_LEAGUE = "Gibt es in einer Liga-Staffel nicht."
FIXED_IN_LEAGUE = "Steht bei einer Liga-Staffel fest."

# Feld → (Bezeichnung im Formular, Grund). Was die Season vorgibt (``league_service.staffel_fields``), was beim Anlegen
# fest ist (``league_service.create_staffel``) und was es in der Liga nicht gibt.
STAFFEL_LOCKED_FIELDS: dict[str, tuple[str, str]] = {
    "game_id": ("Spiel", FROM_SEASON),
    "team_size": ("Spieler pro Team", FROM_SEASON),
    "best_of": ("Best of", FROM_SEASON),
    "max_participants": ("Max Teams", FROM_SEASON),
    "start_date": ("Start", FROM_SEASON),
    "end_date": ("Ende", FROM_SEASON),
    "matchday_days": ("Spieltag dauert (Tage)", FROM_SEASON),
    "default_match_weekday": ("Standardtag", FROM_SEASON),
    "default_match_time": ("Standarduhrzeit", FROM_SEASON),
    "result_confirm_hours_league": ("Ergebnis gilt in der Liga nach", FROM_SEASON),
    # Seit #2106 (Entscheidung F3) ein Season-Wert, je Liga N überschreibbar.
    "match_schedule_response_hours": ("Antwortfrist auf Terminvorschläge", FROM_SEASON),
    "rules": ("Regeln", FROM_SEASON),
    "visibility": ("Sichtbarkeit", FROM_SEASON),
    "is_public": ("Auf Public-Seiten sichtbar", FROM_SEASON),
    "format": ("Turnierstruktur", FIXED_IN_LEAGUE),
    "team_mode": ("Teilnahme", FIXED_IN_LEAGUE),
    "min_participants": ("Min Teams", FIXED_IN_LEAGUE),
    "event_mode": ("Austragung", FIXED_IN_LEAGUE),
    "result_entry_mode": ("Ergebniserfassung", FIXED_IN_LEAGUE),
    "schedule_mode": ("Terminplanung", FIXED_IN_LEAGUE),
    "registration_enabled": ("Öffentliche Anmeldung", NOT_IN_LEAGUE),
    "registration_open_from": ("Anmeldung öffnet", NOT_IN_LEAGUE),
    "registration_open_until": ("Anmeldung endet", NOT_IN_LEAGUE),
    "check_in_from": ("Check-in öffnet", NOT_IN_LEAGUE),
    "check_in_until": ("Check-in endet", NOT_IN_LEAGUE),
    "discord_registration": ("Anmeldung über Discord", NOT_IN_LEAGUE),
    "discord_skip": ("Ohne Discord", FIXED_IN_LEAGUE),
    "discord_link": ("Discord-Verweis", NOT_IN_LEAGUE),
    "season_weight": ("Jahreswertung", NOT_IN_LEAGUE),
    # Im Staffel-Formular ausgeblendet (Review #2109) - die Spieltage lost der Start, Podest und Preise gibt es nicht.
    "seeding_mode": ("Seeding", NOT_IN_LEAGUE),
    "advancement_mode": ("Weiterkommen", NOT_IN_LEAGUE),
    "randomize_advancement_rounds": ("Weiterkommen", NOT_IN_LEAGUE),
    "draw_show_minutes": ("Show-Auslosung", NOT_IN_LEAGUE),
    "bronze_match": ("Spiel um Platz 3", NOT_IN_LEAGUE),
    "substitutes_allowed": ("Ersatzspieler", NOT_IN_LEAGUE),
    "prize_pool": ("Preise", NOT_IN_LEAGUE),
    "prize_places": ("Preise", NOT_IN_LEAGUE),
    "award_images": ("Gewinnerbanner", NOT_IN_LEAGUE),
    "no_show_minutes_on_site": ("Nicht erschienen vor Ort", NOT_IN_LEAGUE),
    "no_show_minutes_online": ("Nicht erschienen online", NOT_IN_LEAGUE),
    "result_confirm_minutes_online": ("Ergebnis gilt online nach", NOT_IN_LEAGUE),
    "is_invite_only": ("Nur Einladung", NOT_IN_LEAGUE),
    "requires_event_registration": ("Anmeldung nur mit Event-Anmeldung", NOT_IN_LEAGUE),
    "site_banner_enabled": ("Turnier-Hinweisbanner", NOT_IN_LEAGUE),
    "auto_start_enabled": ("Automatisch live/beendet", NOT_IN_LEAGUE),
    "station_self_checkin": ("Selbst-Check-in an der Station", NOT_IN_LEAGUE),
}
DATE_FIELDS = frozenset({"start_date", "end_date", "registration_open_from", "registration_open_until",
                         "check_in_from", "check_in_until"})
# Schalter, die fehlend „aus“ heißen: ``False`` und fehlend sind derselbe Wert.
OFF_BY_DEFAULT = frozenset({"bronze_match", "substitutes_allowed", "is_invite_only", "requires_event_registration",
                            "site_banner_enabled", "auto_start_enabled", "randomize_advancement_rounds",
                            "station_self_checkin"})
EMPTY_VALUES = (None, "", {}, [])

# Status einer Staffel (S1): keine Anmeldung, kein Check-in - „Liga starten“ macht den Spielplan fest.
STAFFEL_STATUSES = frozenset({"draft", "live", "paused", "completed", "results_published", "archived", "cancelled"})
STAFFEL_STATUS_REFUSED = ("Eine Liga-Staffel hat keine Anmeldung und keinen Check-in – die Co-Teams werden zugeteilt, "
                          "dann „Liga starten“.")

STAFFEL_CLOSED_REFUSED = ("Diese Staffel ist abgeschlossen – der Endstand steht. Der Stand ändert sich nur in der Season im "
                          "Reiter „Abschluss“ über „Wieder öffnen“.")

# Status nur über den Ablauf (S2, alle Turniere): ``POST /status`` prüft und protokolliert, das Formular nicht.
STATUS_ONLY_THROUGH_FLOW = ("Den Status änderst du oben in der Turnierverwaltung – dort laufen die Prüfungen des "
                            "Ablaufs (Spielplan, Check-in, Protokoll).")

STAFFEL_DELETE_REFUSED = ("Diese Staffel hat schon begonnen oder Spiele – Löschen geht nur vor dem Start. Bitte auf "
                          "„Abgesagt“ oder „Archiviert“ setzen.")
STAFFEL_REBUILD_REFUSED = ("Der Spielplan dieser Staffel steht – zurücksetzen oder neu aufbauen geht nur vor dem "
                           "Start. Einzelne Spiele korrigierst du im Reiter „Spiele“.")
STAFFEL_REGISTRATION_REFUSED = ("In einer Liga-Staffel spielen nur Co-Teams – bitte über „Co-Team zuteilen“ "
                                "eintragen.")
SQUAD_UNREGISTER_REFUSED = ("Ein zugeteiltes Co-Team nimmt nur die Turnierleitung wieder aus der Staffel – bitte "
                            "bei der Turnierleitung melden.")
# Solo-Staffel (#1629): dieselben Sperren mit den Wörtern der Solo-Liga.
# Seit P2 melden sich Spieler selbst an - über die Ligaseite, nie direkt an der Staffel vorbei.
PERSON_REGISTRATION_REFUSED = ("In einer Solo-Staffel meldest du dich auf der Ligaseite als Spieler an. Sonst teilt die Leitung über "
                               "„Spieler zuteilen“ zu.")
PERSON_UNREGISTER_REFUSED = "Eine zugeteilte Person nimmt nur die Leitung aus der Staffel."


def registration_refused(tournament: dict | None) -> str:
    """Der Satz, wenn sich jemand an einer Staffel vorbei anmeldet - je Teilnehmerart."""
    return PERSON_REGISTRATION_REFUSED if league_participants.is_solo_staffel(tournament) else STAFFEL_REGISTRATION_REFUSED


def solo_fixed_plan_problem(tournament: dict | None) -> str | None:
    """Ein fester Spielplan in einer Solo-Staffel (#1629, P1): gibt es erst mit dem Spielbetrieb (P3) - sonst hinge die Staffel im Entwurf
    mit festen Spielen fest. Die Vorschau bleibt erlaubt."""
    return league_participants.OPERATIONS_FOLLOW if league_participants.is_solo_staffel(tournament) else None

# Vor dem Start einer Staffel (wie ``league_service.PRE_START_STATUSES``).
PRE_START_STATUSES = frozenset({"draft", "scheduled", "registration_open", "registration_closed", "check_in"})


def _instant(value):
    if value in (None, ""):
        return None
    # Ohne Zone die Wiener Uhr (#1568); Unlesbares bleibt als Text stehen.
    return as_utc(value) or str(value)


def same_value(key: str, new, old) -> bool:
    """Ändert ``new`` den gespeicherten Wert? Zeiten zählen als Zeitpunkt, leer und fehlend sind gleich."""
    if key in DATE_FIELDS:
        return _instant(new) == _instant(old)
    if key in OFF_BY_DEFAULT and new in (None, False) and old in (None, False):
        return True
    if new in EMPTY_VALUES and old in EMPTY_VALUES:
        return True
    return new == old


def status_problem(updates: dict, existing: dict) -> str | None:
    """Ein anderer Status über das Formular (PATCH) - für alle Turniere abgelehnt. Derselbe Status stört nicht."""
    if "status" not in updates or updates["status"] is None:
        return None
    return None if updates["status"] == existing.get("status") else STATUS_ONLY_THROUGH_FLOW


def staffel_update_problem(updates: dict, existing: dict) -> str | None:
    """Die erste gesperrte Änderung an einer Staffel als deutsche Meldung - oder ``None``."""
    if not is_league_staffel(existing):
        return None
    for key, (label, reason) in STAFFEL_LOCKED_FIELDS.items():
        if key in updates and not same_value(key, updates[key], existing.get(key)):
            return f"{label}: {reason}"
    return None


def staffel_status_problem(tournament: dict, status: str | None) -> str | None:
    """Status, die es für eine Staffel nicht gibt (Anmeldung, Check-in, Angekündigt)."""
    if not is_league_staffel(tournament):
        return None
    # Abgeschlossen (F.1, #1645): Der Endstand steht - jeder andere Stand (auch „Archiviert“, „Abgesagt“, „Ergebnisse
    # veröffentlicht“) geht nur über „Wieder öffnen“. Der Aufrufer fragt nur bei einem Wechsel.
    if isinstance(tournament.get("final_table"), dict):
        return STAFFEL_CLOSED_REFUSED
    if league_participants.is_solo_staffel(tournament) and status in league_participants.OPERATING_STATUSES:
        # Solo-Liga (#1629, P1): Check-in, Veto und Melden rechnen noch mit Co-Teams (P3) - bis dahin startet die Staffel nicht.
        return league_participants.OPERATIONS_FOLLOW
    if status in STAFFEL_STATUSES:
        return None
    return STAFFEL_STATUS_REFUSED


SEASON_CANCELLED_REFUSED = ("Die Season ist abgesagt – ihre Staffeln bleiben „Abgesagt“. Soll sie doch stattfinden, nimmst du die Absage "
                            "auf der Season-Seite mit „Absage zurücknehmen“ zurück; dann bekommen die Staffeln ihren Stand von vorher.")


async def season_cancelled_problem(db, tournament: dict) -> str | None:
    """Ein Statuswechsel einer Staffel, deren Season abgesagt ist (#2607): keiner - weder starten noch zurück in den Entwurf. Zurück kommen
    die Staffeln nur mit der Season („Absage zurücknehmen“, #2745); danach gilt diese Sperre nicht mehr."""
    if not is_league_staffel(tournament):
        return None
    season_id = (tournament.get("league_context") or {}).get("season_id")
    season = await db.league_seasons.find_one({"id": season_id}, {"_id": 0, "status": 1}) if season_id else None
    return SEASON_CANCELLED_REFUSED if (season or {}).get("status") == "cancelled" else None


STAFFEL_CANCELLED_REFUSED = ("Diese Staffel ist abgesagt. Zurück holst du sie im Überblick mit „Absage zurücknehmen“ – dann bekommt sie "
                             "ihren Stand von vorher, und alle Betroffenen hören davon.")
STAFFEL_CANCELLED_WITH_SEASON = ("Diese Staffel wurde mit der Season abgesagt – sie kommt mit der Season zurück: auf der Season-Seite "
                                 "„Absage zurücknehmen“ bzw. „Zurücknehmen fortsetzen“.")


def staffel_cancelled_problem(tournament: dict, status: str | None) -> str | None:
    """Ein Statuswechsel weg von „Abgesagt“ (#2766): nur über „Absage zurücknehmen“ - sonst hörte niemand davon, und der festgehaltene
    Stand bliebe liegen. Archivieren bleibt (Abschluss der Season)."""
    if not is_league_staffel(tournament) or tournament.get("status") != "cancelled" or status in ("cancelled", "archived"):
        return None
    return STAFFEL_CANCELLED_WITH_SEASON if tournament.get("cancelled_with_season") else STAFFEL_CANCELLED_REFUSED


async def _staffel_started(db, tournament: dict) -> bool:
    """Hat die Staffel begonnen - Status nach dem Start oder schon ein fester (nicht Vorschau-)Spielplan?"""
    if tournament.get("status") not in PRE_START_STATUSES:
        return True
    return bool(await db.matches_v2.count_documents({"tournament_id": tournament["id"], "is_preview": {"$ne": True}}))


async def staffel_delete_problem(db, tournament: dict) -> str | None:
    """Löschen einer Staffel nur vor dem Start und ohne festen Spielplan (S26, L-D3)."""
    if not is_league_staffel(tournament):
        return None
    return STAFFEL_DELETE_REFUSED if await _staffel_started(db, tournament) else None


STAFFEL_NOT_EMPTY = "hat schon Co-Teams zugeteilt"
STAFFEL_STARTED = "hat schon begonnen oder Spiele"


async def staffel_cascade_problem(db, tournament: dict) -> str | None:
    """Darf die Staffel mit ihrer Liga, Season oder Liga N gelöscht werden (#2106)? Nur eine leere Entwurfs-Staffel:
    dieselbe Löschsperre wie oben (vor dem Start, ohne festen Spielplan) und dazu noch kein zugeteiltes Co-Team - wer
    eine Liga löscht, soll keine Teilnehmer still mitnehmen. Der Grund kommt als Satzteil („Staffel A …“)."""
    if await staffel_delete_problem(db, tournament):
        return STAFFEL_STARTED
    if await db.tournament_registrations.count_documents({"tournament_id": tournament["id"]}):
        return STAFFEL_NOT_EMPTY
    return None


async def staffel_rebuild_problem(db, tournament: dict) -> str | None:
    """Spielplan zurücksetzen oder neu aufbauen (auch mit ``force``) nur vor dem Start - sonst gingen Spiele samt
    Ergebnissen verloren, und eine zurückgesetzte Staffel ließe sich danach sogar löschen (Review #2109)."""
    if not is_league_staffel(tournament):
        return None
    return STAFFEL_REBUILD_REFUSED if await _staffel_started(db, tournament) else None


# Liga-Stand in der Verwaltung (#2453): Eine Staffel steht bis „Liga starten“ im Status ``draft``. Die Verwaltung zeigt darum den Stand
# der Season - abgeleitet an genau einer Stelle, der Ablaufleiste im Web (``lib/seasonTabs.js``, ``seasonPhases``). Der Server liefert nur,
# woraus sie rechnet, und ob der Spielplan fest ist. Dazu das wirksame Ende der Anmeldung (Nachmeldefrist #2422,
# ``application_effective_closes_at``) - es kann vor dem Fensterende liegen.
SEASON_STAND_FIELDS = ("id", "status", "visibility", "application_opens_at", "application_closes_at", "start_date")
# Was ``league_late.effective_closes`` dafür liest - gelesen, nicht mitgeschickt.
LATE_FIELDS = (league_late.FIELD, league_late.EXTENSION)


async def attach_season_stand(db, tournaments: list[dict]) -> None:
    """Setzt an jede Staffel ``league_season`` (die Felder oben, ``None`` ohne Season) und ``league_plan: {fixed_matches}`` (Spiele
    außer der Vorschau). Zwei Abfragen für die ganze Liste. Nur für die Verwaltung - eine Season auf „aus“ ist sonst nirgends lesbar."""
    staffeln = [row for row in tournaments if is_league_staffel(row) and row.get("id")]
    if not staffeln:
        return
    season_ids = sorted({row["league_context"].get("season_id") for row in staffeln if row["league_context"].get("season_id")})
    seasons = {row["id"]: row async for row in db.league_seasons.find(
        {"id": {"$in": season_ids}}, {"_id": 0, **{field: 1 for field in (*SEASON_STAND_FIELDS, *LATE_FIELDS)}})} if season_ids else {}
    fixed = {row["_id"]: row["count"] async for row in db.matches_v2.aggregate([
        {"$match": {"tournament_id": {"$in": [row["id"] for row in staffeln]}, "is_preview": {"$ne": True}}},
        {"$group": {"_id": "$tournament_id", "count": {"$sum": 1}}},
    ])}
    for row in staffeln:
        season = seasons.get(row["league_context"].get("season_id"))
        row["league_season"] = {**{field: season.get(field) for field in SEASON_STAND_FIELDS},
                                "application_effective_closes_at": league_late.effective_closes_iso(season)} if season else None
        row["league_plan"] = {"fixed_matches": int(fixed.get(row["id"], 0))}


# Staffel-Seite der Liga-Verwaltung (#2262): dieselbe Form wie die API ``/api/admin/leagues/staffeln/{tid}``. Jeder Link des Servers
# auf die Verwaltung einer Staffel nimmt diesen Pfad - die Adresse steht nur hier.
STAFFEL_ADMIN_BASE = "/admin/leagues/staffeln"


def staffel_admin_path(tournament: dict | None, anchor: str = "") -> str | None:
    """Der Weg zur Staffel-Seite der Liga-Verwaltung, auf Wunsch mit Reiter oder Abschnitt (``#teilnehmer``). ``None`` für ein
    gewöhnliches Turnier oder ohne Kennung - dort bleibt die Turnierverwaltung zuständig."""
    if not is_league_staffel(tournament) or not (tournament or {}).get("id"):
        return None
    path = f"{STAFFEL_ADMIN_BASE}/{tournament['id']}"
    return f"{path}#{anchor}" if anchor else path


def tournament_admin_path(tournament: dict | None, *, anchor: str = "", tab: str = "") -> str | None:
    """Der Weg in die Verwaltung eines Turniers (Paket D, #2262): eine Staffel auf ihre Staffel-Seite (``anchor``), ein gewöhnliches
    Turnier in die Turnierverwaltung (``tab``). ``None`` ohne Kennung. Jeder Link des Servers in die Verwaltung nimmt diesen Weg."""
    staffel = staffel_admin_path(tournament, anchor)
    if staffel:
        return staffel
    tournament_id = (tournament or {}).get("id")
    if not tournament_id:
        return None
    path = f"/admin/tournaments/{tournament_id}"
    return f"{path}?tab={tab}" if tab else path


async def staffel_links(db, tournament: dict, *, with_admin_path: bool = True) -> dict | None:
    """Für den Kopf der Staffel-Verwaltung (S24, L-C1): „Liga 1 · Staffel A – Season öffnen · Ligaseite“."""
    if not is_league_staffel(tournament):
        return None
    context = tournament["league_context"]
    league = await db.leagues.find_one({"id": context.get("league_id")}, {"_id": 0, "name": 1, "slug": 1}) or {}
    season = await db.league_seasons.find_one({"id": context.get("season_id")},
                                              {"_id": 0, "name": 1, "slug": 1}) or {}
    division = await db.league_divisions.find_one({"id": context.get("division_id")},
                                                  {"_id": 0, **league_division_name.NAME_FIELDS}) or {}
    division_label = None
    if division.get("level") is not None:
        division_label = league_division_name.division_label(division)
    public_path = f"/liga/{league['slug']}/{season['slug']}" if league.get("slug") and season.get("slug") else None
    links = {
        "league_name": league.get("name"),
        "season_name": season.get("name"),
        "division_label": division_label,
        "staffel": context.get("staffel"),
        "public_path": public_path,
    }
    # Der Weg in die Verwaltung der Season nur für die, die verwalten (Review #2109); Namen und Ligaseite sind
    # öffentlich.
    # Die Kennung der Liga für die Brotkrumen der Staffel-Seite (Paket D, #2262) - wie die Wege in die Verwaltung nur für sie.
    if with_admin_path and context.get("league_id"):
        links["league_id"] = context["league_id"]
    if with_admin_path and context.get("season_id"):
        links["season_admin_path"] = f"/admin/leagues/seasons/{context['season_id']}"
    if with_admin_path and tournament.get("id"):
        links["staffel_admin_path"] = staffel_admin_path(tournament)
    return links
