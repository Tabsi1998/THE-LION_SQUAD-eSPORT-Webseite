"""Liga-Kader: die Spiel-ID je Season und Spieler (docs/LIGA.md, Abschnitt 2 „Liga-Kader“; #2108).

Wer in einer Liga spielt, braucht die Pflicht-IDs des Spiels aus dem Profil, etwa die Activision-ID. Die ID des
Hauptspiels gilt für seine Versionen - genau wie im Profil und bei der Turnieranmeldung
(``tournament_common._enrich_game_identity``, ``_required_game_fields``, ``_profile_player_ids``).

``league_rosters`` hält je Season und Spieler fest, welche ID in der Liga gilt:

- **Zuteilen** eines Co-Teams: ein Eintrag für jedes Mitglied. Mit vollständiger ID wird sie festgehalten, ohne ID
  steht der Eintrag leer - der Spieler ist nicht aufstellbar, bis die ID im Profil steht.
- **Aufnahme** in ein zugeteiltes Co-Team während der Season: ebenso; nach dem Stichtag der Season
  (``league_seasons.roster_deadline``, Vorgabe: keiner) wartet, wer neu in **dieses** Co-Team kommt, auf die
  Freigabe der Liga-Leitung (``late_squad_ids``) - der Stichtag gilt je Co-Team, der Wiedereintritt ins selbe nicht.
- **Erstes Aufstellen**: wer die ID erst später eingetragen hat, bekommt sie nach dem Speichern der Aufstellung
  festgehalten - nur, solange noch keine festgehalten ist.
- **Nachzug** (Migration 17, ``backfill``): Co-Teams, die vor dem Kader zugeteilt wurden.

Danach gilt die festgehaltene ID die ganze Season, auch wenn das Profil sich ändert. Eine neue ID gilt erst nach der
**Freigabe** durch die Liga-Leitung (Grund, Protokoll in ``approvals`` und ``audit_logs``). Spiele ohne Pflicht-IDs
berühren nichts davon - dort ist jeder aufstellbar.

Die IDs sehen nur die Person selbst, die Beteiligten eines Spiels und die Turnierleitung (wie Aufstellungen).
"""

from __future__ import annotations

import contextlib
import logging
import re
from collections import Counter
from dataclasses import dataclass, field

from pymongo.errors import DuplicateKeyError

from models import new_id, now_utc
from services import league_participants
from services.league_scope import context_label
from services.log_safe import log_safe
from services.date_text import format_moment

logger = logging.getLogger("tls.league_roster")

FREE, LOCKED, PENDING, MISSING, LATE, BANNED = "free", "locked", "pending", "missing", "late", "banned"
# Spielberechtigung (#2204): Die ID im Profil passt nicht zum Format des Spiels oder gehört in der Season schon jemand anderem.
FORMAT, TAKEN = "format", "taken"
TAKEN_REASON = ("Diese Spiel-ID ist in dieser Season schon vergeben. Bitte prüfe sie im Profil. Stimmt sie, hilft die "
                "Liga-Leitung weiter.")
TAKEN_ANOTHER = "Diese Spiel-ID ist in dieser Season schon bei einer anderen Person festgehalten."
# Wie ``league_service.CLOSED_SEASON_STATUSES``, mit „abgesagt“ (#2607): Danach hält der Kader nichts mehr fest.
CLOSED_SEASON_STATUSES = {"completed", "archived", "cancelled"}
FINISHED_TOURNAMENT_STATUSES = {"completed", "results_published", "archived", "cancelled"}
ACTIVE_REGISTRATION_STATUSES = ("pending", "approved", "checked_in", "waitlist")
REASON_MIN_LENGTH = 5
LATE_REASON = "Nach dem Stichtag ins Co-Team gekommen – die Liga-Leitung muss die Spiel-ID erst freigeben."
# Kommt auch in Meldungen an die Person und an die eigene Seite - nie an die Gegenseite (``league_games._lobby_ids``).
BANNED_REASON = "Das Konto ist gesperrt."
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PEOPLE_FIELDS = {"_id": 0, "id": 1, "display_name": 1, "username": 1, "game_ids": 1, "is_banned": 1}


class LeagueRosterError(Exception):
    def __init__(self, detail: str, status_code: int = 422):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


@dataclass
class RosterContext:
    """Was die Prüfung einer Season braucht: Spiel, Pflicht-IDs, Einträge und Profile der genannten Personen."""

    season_id: str
    league_id: str | None
    season: dict | None
    game: dict | None
    fields: list[dict]
    entries: dict[str, dict] = field(default_factory=dict)
    people: dict[str, dict] = field(default_factory=dict)
    # Eindeutigkeit (#2204): normalisierte ID → Person, nur mit ``unique_game_ids`` an der Season.
    taken: dict[str, str] = field(default_factory=dict)
    # Solo-Liga (#1629, P3, S8): Der Kader ist die Person selbst - Stichtag und Wartezeit hängen an Co-Teams und gelten hier nicht.
    solo: bool = False

    @property
    def unique_ids(self) -> bool:
        return bool((self.season or {}).get("unique_game_ids"))

    @property
    def tracks_players(self) -> bool:
        """Auch Spiele ohne Pflicht-ID brauchen Einträge, wenn die Season Wartezeit oder „ein Team“ kennt."""
        season = self.season or {}
        return bool(season.get("new_player_wait_days") or season.get("one_team_per_season"))

    @property
    def deadline(self) -> str | None:
        value = str((self.season or {}).get("roster_deadline") or "")
        return value if DAY.match(value) else None

    def deadline_passed(self) -> bool:
        from services.dolibarr_policy import club_today

        return bool(self.deadline) and club_today() > self.deadline


def _positive_int(value) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 1 else None


def is_active_squad(squad: dict | None) -> bool:
    """Spielt das Co-Team? Ältere Co-Teams tragen kein ``status`` - sie zählen als aktiv, wie beim Zuteilen."""
    return ((squad or {}).get("status") or "active") == "active"


def min_squad_size(tournament: dict) -> int:
    """Mindestkader: das Feld ``min_squad_size`` der Staffel (der Liga-Rahmen kopiert es aus Season bzw. Liga N), sonst
    die Teamgröße des Turniers - nie kleiner als sie, außer mit Teilnehmerliste (#2204): Dort ist die Teamgröße nur die
    Sollstärke. Der Turnierkern liest nur das Turnier, nie die Season."""
    team_size = _positive_int(tournament.get("team_size")) or 1
    value = _positive_int(tournament.get("min_squad_size"))
    if tournament.get("lineup_mode") == "series":
        return value or team_size
    return max(value or team_size, team_size)


async def active_league_registrations(db, squad_id: str) -> list[dict]:
    """Alle Anmeldungen dieses Co-Teams in Staffeln, die noch nicht beendet sind - egal mit welchem Status. Ein Co-Team kann in Staffeln
    verschiedener Seasons stehen."""
    regs = await db.tournament_registrations.find(
        {"squad_id": squad_id},
        {"_id": 0, "id": 1, "tournament_id": 1},
    ).to_list(500)
    if not regs:
        return []
    tournaments = {
        row["id"]: row
        for row in await db.tournaments.find(
            {"id": {"$in": sorted({reg["tournament_id"] for reg in regs if reg.get("tournament_id")})}},
            {"_id": 0, "id": 1, "title": 1, "slug": 1, "status": 1, "game_id": 1, "league_context": 1},
        ).to_list(510)
    }
    active = []
    for reg in regs:
        tournament = tournaments.get(reg.get("tournament_id") or "")
        if tournament and tournament.get("status") not in FINISHED_TOURNAMENT_STATUSES:
            active.append({**reg, "tournament_title": tournament.get("title"), "tournament_slug": tournament.get("slug"),
                           "tournament_game_id": tournament.get("game_id"), "league_context": tournament.get("league_context")})
    return active


# ---------------------------------------------------------------- Laden


async def _game(db, game_id: str | None) -> dict | None:
    from routes.tournament_common import _enrich_game_identity

    if not game_id:
        return None
    game = await db.games.find_one({"id": game_id}, {"_id": 0})
    return await _enrich_game_identity(db, game)


def required_fields(game: dict | None) -> list[dict]:
    from routes.tournament_common import _required_game_fields

    return _required_game_fields(game)


async def _context(db, *, season_id: str | None, league_id: str | None, season: dict | None, game_id: str | None,
                   user_ids, solo: bool = False) -> RosterContext | None:
    if not season_id:
        return None
    game = await _game(db, game_id)
    ids = sorted({user_id for user_id in user_ids or [] if user_id})
    ctx = RosterContext(season_id=season_id, league_id=league_id, season=season, game=game,
                        fields=required_fields(game), solo=solo)
    if ids:
        ctx.entries = {
            row["user_id"]: row
            for row in await db.league_rosters.find(
                {"season_id": season_id, "user_id": {"$in": ids}}, {"_id": 0}
            ).to_list(len(ids) + 10)
        }
        ctx.people = {
            row["id"]: row for row in await db.users.find({"id": {"$in": ids}}, PEOPLE_FIELDS).to_list(len(ids) + 10)
        }
    if ctx.unique_ids and ctx.fields:
        for row in await db.league_rosters.find(
            {"season_id": season_id, "locked_at": {"$ne": None}}, {"_id": 0, "user_id": 1, "player_ids": 1}
        ).to_list(5000):
            ctx.taken.update({key: row["user_id"] for key in id_keys(ctx.fields, row.get("player_ids"))})
    return ctx


async def context_for_tournament(db, tournament: dict | None, user_ids) -> RosterContext | None:
    """Für eine Staffel (Turnier mit ``league_context``) - das Spiel der Staffel, der Stichtag aus der Season."""
    context = (tournament or {}).get("league_context") or {}
    season_id = context.get("season_id")
    if not season_id:
        return None
    season = await db.league_seasons.find_one({"id": season_id}, {"_id": 0})
    return await _context(db, season_id=season_id, league_id=context.get("league_id"), season=season,
                          game_id=tournament.get("game_id"), user_ids=user_ids,
                          solo=league_participants.is_solo_staffel(tournament))


async def context_for_season(db, season: dict, user_ids) -> RosterContext | None:
    league = await db.leagues.find_one({"id": season.get("league_id")}, {"_id": 0, "game_id": 1, "participant_kind": 1}) or {}
    return await _context(db, season_id=season.get("id"), league_id=season.get("league_id"), season=season,
                          game_id=league.get("game_id"), user_ids=user_ids, solo=league_participants.is_solo(league))


async def season_is_solo(db, season: dict | None) -> bool:
    """Spielt die Liga dieser Season mit Spielern (#1629)? Ohne Liga oder ohne Feld: nein - wie jede Liga vor #1629."""
    league = await db.leagues.find_one({"id": (season or {}).get("league_id")}, {"_id": 0, "participant_kind": 1}) if season else None
    return league_participants.is_solo(league)


# ---------------------------------------------------------------- Stand je Person


def picked(fields: list[dict], ids: dict | None) -> dict[str, str]:
    """Nur die Pflicht-IDs, als getrimmter Text."""
    return {item["key"]: str((ids or {}).get(item["key"]) or "").strip() for item in fields}


def complete(values: dict[str, str]) -> bool:
    return bool(values) and all(values.values())


def id_text(fields: list[dict], values: dict | None) -> str | None:
    """„Testloewe#1234567“ - bei mehreren Pflicht-IDs „Activision-ID: … · Plattform: …“."""
    rows = [(item.get("label") or item["key"], str((values or {}).get(item["key"]) or "").strip()) for item in fields]
    if len(rows) == 1:
        return rows[0][1] or None
    return " · ".join(f"{label}: {value}" for label, value in rows if value) or None


def labels(fields: list[dict]) -> str:
    return ", ".join(item.get("label") or item["key"] for item in fields)


def person_name(person: dict | None) -> str:
    return (person or {}).get("display_name") or (person or {}).get("username") or "Spieler"


MAX_ID_LENGTH = 200


def _id_field_keys(fields: list | None) -> list[str]:
    return [str(item.get("key") or "").strip() for item in fields or [] if isinstance(item, dict)]


def id_key_problem(fields: list | None, current: list | None = None) -> str | None:
    """Jedes ID-Feld braucht einen eigenen, nicht leeren Schlüssel (#2249) - an ihm hängen die IDs der Spieler. Altbestand
    (``current``) bleibt speicherbar: Was dort schon doppelt oder leer ist, zählt nicht, nur ein weiteres kommt nicht dazu."""
    if fields is None:
        return None
    now = Counter(_id_field_keys(fields))
    before = Counter(_id_field_keys(current))
    if now[""] > before[""]:
        return "Jedes ID-Feld braucht einen Schlüssel aus Buchstaben oder Ziffern."
    for key, count in now.items():
        if key and count > 1 and count > before[key]:
            return f"Der Schlüssel „{key}“ steht doppelt - jedes ID-Feld braucht einen eigenen."
    return None


def id_fields_problem(fields: list | None, current: list | None = None) -> str | None:
    """Passen die Angaben am Spiel (``player_id_fields[]``, #2204)? Ein Satz für die Verwaltung, sonst ``None``.
    ``current``: die gespeicherten Felder, damit Altbestand bei den Schlüsseln speicherbar bleibt (#2249)."""
    keys = id_key_problem(fields, current)
    if keys:
        return keys
    # Plattform-Feld (#2281): höchstens eines je Spiel, und nur ein Feld mit Auswahl taugt dafür.
    marked = [item for item in fields or [] if isinstance(item, dict) and item.get("platform") is True]
    if len(marked) > 1:
        return "Nur ein ID-Feld kann die Plattform sein – bitte bei den anderen den Haken „Plattform“ entfernen."
    for item in marked:
        if not [option for option in item.get("options") or [] if str(option or "").strip()]:
            label = item.get("label") or item.get("key") or "Feld"
            return f"{label}: Als Plattform braucht das Feld Auswahlwerte, etwa „PC, PlayStation, Xbox“."
    for item in fields or []:
        if not isinstance(item, dict):
            continue
        label = item.get("label") or item.get("key") or "Feld"
        pattern = item.get("pattern")
        if pattern:
            if len(str(pattern)) > MAX_ID_LENGTH:
                return f"{label}: Das Format darf höchstens {MAX_ID_LENGTH} Zeichen lang sein."
            try:
                re.compile(str(pattern))
            except re.error:
                return f"{label}: Das Format ist kein gültiger regulärer Ausdruck."
        if len(str(item.get("format_hint") or "")) > 120:
            return f"{label}: Das Beispiel darf höchstens 120 Zeichen lang sein."
        options = item.get("options")
        if options is not None and (not isinstance(options, list) or len(options) > 30):
            return f"{label}: Bitte höchstens 30 Auswahlwerte eintragen."
    return None


def field_problem(item: dict, value) -> str | None:
    """Passt der Wert zu Format und Auswahl des Spiels (``player_id_fields[]``, #2204)? Felder ohne beides prüfen nichts.
    Liefert einen Satz, der sagt, was zu tun ist - sonst ``None``. Ein kaputtes Muster sperrt niemanden aus."""
    text = str(value or "").strip()
    label = item.get("label") or item.get("key") or "Spiel-ID"
    options = [str(option) for option in item.get("options") or []]
    if options and text not in options:
        return f"{label}: Bitte eine dieser Angaben wählen: {', '.join(options)}."
    pattern = item.get("pattern")
    if not pattern or not text:
        return None
    try:
        ok = len(text) <= MAX_ID_LENGTH and re.fullmatch(str(pattern), text) is not None
    except re.error:
        logger.warning("[liga] Ungültiges Format am Feld %s", log_safe(item.get("key")))
        return None
    if ok:
        return None
    hint = str(item.get("format_hint") or "").strip()
    return f"{label}: Das Format passt nicht{f' – so soll es aussehen: {hint}' if hint else ''}. Bitte im Profil ändern."


def format_problem(fields: list[dict], values: dict | None) -> str | None:
    for item in fields:
        problem = field_problem(item, (values or {}).get(item["key"]))
        if problem:
            return problem
    return None


def id_keys(fields: list[dict], values: dict | None) -> list[str]:
    """Die normalisierten IDs für die Eindeutigkeit: Felder mit Auswahl (etwa die Plattform) und ``unique_in_season: false``
    zählen nicht, Groß- und Kleinschreibung auch nicht."""
    keys = []
    for item in fields:
        text = str((values or {}).get(item["key"]) or "").strip().casefold()
        wanted = item.get("unique_in_season")
        if text and wanted is not False and (wanted is True or not item.get("options")):
            keys.append(f"{item['key']}:{text}")
    return keys


def _id_taken(ctx: RosterContext, user_id: str, values: dict) -> bool:
    return ctx.unique_ids and any(ctx.taken.get(key) not in (None, user_id) for key in id_keys(ctx.fields, values))


def _lockable(ctx: RosterContext, user_id: str, values: dict) -> bool:
    """Darf diese ID festgehalten werden: vollständig, im Format und in der Season noch frei."""
    return complete(values) and not format_problem(ctx.fields, values) and not _id_taken(ctx, user_id, values)


def _moment(value):
    """Ein gespeicherter Zeitpunkt als Datum (ältere Einträge tragen ``Z``, neue ``+00:00``) - ``None``: nicht lesbar."""
    from datetime import datetime

    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=now_utc().tzinfo)


def _waiver_covers(row: dict, squad_id: str, start) -> bool:
    """Eine Aufhebung gilt für die Wartezeit, die zu ihr lief: Ein späterer Transfer ins selbe Co-Team wartet neu.
    Ohne lesbares Datum zählt sie: Die Aufhebung ist belegt, sie soll nicht von selbst wieder sperren."""
    if row.get("squad_id") != squad_id:
        return False
    waived = _moment(row.get("at"))
    return waived is None or waived >= start


def wait_until(ctx: RosterContext | None, user_id: str, squad_id: str | None):
    """Bis wann eine Person in diesem Co-Team wartet (#2204) - ``None``: gar nicht. Volle Tage in Wiener Zeit ab der Aufnahme."""
    from datetime import timedelta

    from services.matchday_schedule import LOCAL_TZ

    days = (ctx.season or {}).get("new_player_wait_days") if ctx and not getattr(ctx, "solo", False) else None
    entry = ctx.entries.get(user_id) if ctx else None
    start = _moment(((entry or {}).get("wait_from") or {}).get(squad_id)) if squad_id else None
    if not days or not start or any(_waiver_covers(row, squad_id, start) for row in entry.get("wait_waivers") or []):
        return None
    return (start.astimezone(LOCAL_TZ) + timedelta(days=int(days))).astimezone(now_utc().tzinfo)


def first_matchday_over(tournament: dict | None) -> bool:
    """Ist Spieltag 1 dieser Staffel vorbei? Bis dahin zählen neue Spieler sofort (#2204). Ohne Start: noch nicht."""
    from services.matchday_schedule import MatchdayScheduleError, tournament_matchday_window

    if not (tournament or {}).get("start_date"):
        return False
    try:
        return now_utc() > tournament_matchday_window(tournament, 1).end
    except (MatchdayScheduleError, TypeError, ValueError):
        return False


def status(ctx: RosterContext | None, user_id: str, squad_id: str | None = None) -> dict:
    """Der Stand einer Person in der Season - mit ``squad_id`` für dieses Co-Team (der Stichtag gilt je Co-Team).

    ``state``: ``free`` (Spiel ohne Pflicht-ID), ``locked`` (ID festgehalten), ``pending`` (ID im Profil, wird beim
    ersten Aufstellen festgehalten), ``missing`` (ID fehlt im Profil), ``late`` (nach dem Stichtag in dieses Co-Team
    gekommen, wartet auf Freigabe; ohne ``squad_id``: in irgendeines), ``banned`` (Konto gesperrt - geht jedem anderen
    Stand vor, auch in Spielen ohne Pflicht-ID; die Spiel-ID bleibt, was sie ist). ``ok``: aufstellbar. ``text``: die
    ID, die in der Liga gilt bzw. gelten wird - auch bei ``late`` bleibt die festgehaltene dieselbe. ``changed``: das
    Profil nennt inzwischen eine andere ID als die festgehaltene."""
    row = _id_status(ctx, user_id, squad_id)
    if ctx and (ctx.people.get(user_id) or {}).get("is_banned") is True:
        return {**row, "state": BANNED, "ok": False, "reason": BANNED_REASON}
    return row


def _id_status(ctx: RosterContext | None, user_id: str, squad_id: str | None = None) -> dict:
    """Nur der Stand der Spiel-ID, ohne die Kontosperre - für Festhalten und Freigabe, die an der ID hängen."""
    person = (ctx.people.get(user_id) if ctx else None) or {}
    base = {"id": user_id, "name": person_name(person), "state": FREE, "ok": True, "text": None,
            "profile_text": None, "changed": False, "reason": None, "locked_at": None}
    if not ctx or not ctx.fields:
        return base
    from routes.tournament_common import _profile_player_ids

    profile = picked(ctx.fields, _profile_player_ids(person, ctx.game))
    base["profile_text"] = id_text(ctx.fields, profile) if complete(profile) else None
    entry = ctx.entries.get(user_id)
    # Der Stichtag gilt je Co-Team - in der Solo-Liga (S8) gibt es keines, ein alter Eintrag aus einem Co-Team zählt dort nicht.
    late_squads = set() if getattr(ctx, "solo", False) else set((entry or {}).get("late_squad_ids") or [])
    late = (squad_id in late_squads) if squad_id else bool(late_squads)
    locked = picked(ctx.fields, (entry or {}).get("player_ids"))
    if entry and complete(locked):
        row = {**base, "state": LOCKED, "text": id_text(ctx.fields, locked), "changed": locked != profile,
               "locked_at": entry.get("locked_at")}
        return {**row, "state": LATE, "ok": False, "reason": LATE_REASON} if late else row
    # Ohne Eintrag (etwa zugeteilt, bevor es den Kader gab) zählt wie beim Zuteilen das Profil - „nach dem Stichtag“
    # weiß nur ein Eintrag aus der Aufnahme ins Co-Team.
    if late:
        return {**base, "state": LATE, "ok": False, "reason": LATE_REASON}
    if complete(profile):
        problem = format_problem(ctx.fields, profile)
        if problem:
            return {**base, "state": FORMAT, "ok": False, "reason": problem}
        if _id_taken(ctx, user_id, profile):
            return {**base, "state": TAKEN, "ok": False, "reason": TAKEN_REASON}
        return {**base, "state": PENDING, "text": base["profile_text"]}
    return {**base, "state": MISSING, "ok": False, "reason": f"{labels(ctx.fields)} fehlt im Profil."}


def statuses(ctx: RosterContext | None, user_ids, squad_id: str | None = None) -> dict[str, dict]:
    return {user_id: status(ctx, user_id, squad_id) for user_id in user_ids or [] if user_id}


def waiting_for_id(rows) -> list[dict]:
    """Wer etwas an der Spiel-ID tun oder abwarten muss. Gesperrte zählen nicht: Eine Nachricht hilft ihnen nicht weiter,
    und „ID fehlt“ wäre falsch."""
    return [row for row in rows if not row["ok"] and row["state"] != BANNED]


# ---------------------------------------------------------------- Festhalten


def _new_entry(ctx: RosterContext, user_id: str, *, via: str, actor_id: str | None, now: str) -> dict:
    return {
        "id": new_id(),
        "season_id": ctx.season_id,
        "league_id": ctx.league_id,
        "user_id": user_id,
        "game_id": (ctx.game or {}).get("id"),
        "added_at": now,
        "added_via": via,
        "added_by": actor_id,
        "created_at": now,
    }


def _lock_fields(ctx: RosterContext, values: dict[str, str], *, via: str, actor_id: str | None, now: str) -> dict:
    keys = id_keys(ctx.fields, values) if ctx.unique_ids else []
    return {"player_ids": values, "id_text": id_text(ctx.fields, values), "locked_at": now, "locked_via": via,
            "locked_by": actor_id, "updated_at": now, **({"id_keys": keys} if keys else {})}


async def _lock(db, ctx: RosterContext, user_id: str, values: dict[str, str], *, via: str, actor_id: str | None,
                approval: dict | None = None) -> bool:
    """ID festhalten. Ohne Freigabe nur, solange noch keine festgehalten ist (Filter ``locked_at: None``) - zwei
    gleichzeitige Meldungen überschreiben sich so nicht. Die Freigabe ersetzt die ID und hebt jedes „spät“ auf.
    Liefert, ob geschrieben wurde. Wirft ``DuplicateKeyError`` nur bei der Freigabe: Der Teilindex auf ``id_keys`` hat eine
    ID abgelehnt, die jemand anderem gehört (#2204); sonst steht die Person dann einfach ohne festgehaltene ID da."""
    now = now_utc().isoformat()
    key = {"season_id": ctx.season_id, "user_id": user_id}
    fields = _lock_fields(ctx, values, via=via, actor_id=actor_id, now=now)
    if approval:
        update = {"$set": {**fields, "late_squad_ids": []}, "$push": {"approvals": approval},
                  "$setOnInsert": {**_new_entry(ctx, user_id, via=via, actor_id=actor_id, now=now), "squad_ids": []}}
        if "id_keys" not in fields:
            update["$unset"] = {"id_keys": ""}
        if await db.league_rosters.find_one(key, {"_id": 0, "id": 1}):
            update.pop("$setOnInsert")
            await db.league_rosters.update_one(key, update)
            return True
        try:
            await db.league_rosters.update_one(key, update, upsert=True)
        except DuplicateKeyError:
            update.pop("$setOnInsert")
            await db.league_rosters.update_one(key, update)
        return True
    if await db.league_rosters.find_one(key, {"_id": 0, "id": 1}):
        return await _lock_if_open(db, key, fields)
    doc = {**_new_entry(ctx, user_id, via=via, actor_id=actor_id, now=now), **fields, "squad_ids": [],
           "late_squad_ids": []}
    try:
        await db.league_rosters.insert_one(doc)
    except DuplicateKeyError:
        return await _lock_if_open(db, key, fields)
    return True


async def _lock_if_open(db, key: dict, fields: dict) -> bool:
    try:
        stored = await db.league_rosters.update_one({**key, "locked_at": None}, {"$set": fields})
    except DuplicateKeyError:
        return False
    return bool(stored.modified_count)


async def record_members(db, ctx: RosterContext | None, user_ids, *, via: str, actor_id: str | None,
                         squad_id: str | None = None, late: bool = False, wait: bool = False) -> dict[str, dict]:
    """Mitglieder eines Co-Teams in den Kader der Season aufnehmen (Zuteilen, Aufnahme ins Co-Team, Nachzug). Der
    Eintrag merkt sich die Co-Teams (``squad_ids``); kommt jemand mit ``late`` in ein Co-Team, in dem er noch nicht
    stand, wartet er dort auf Freigabe (``late_squad_ids``) - der Wiedereintritt ins selbe Co-Team ist nicht „spät“,
    das Zuteilen durch die Leitung hebt es für dieses Co-Team auf. Fehlt die festgehaltene ID und steht sie im Profil,
    wird sie festgehalten (nicht, solange die Person hier wartet). ``wait``: Die Wartezeit der Season beginnt, ebenfalls nur
    beim ersten Eintritt in dieses Co-Team; ein genehmigter Transfer (``via="transfer"``) startet sie immer neu (#2204). Liefert den Stand danach
    je Person."""
    if not ctx:
        return {}
    if not ctx.fields and not ctx.tracks_players:
        return statuses(ctx, user_ids, squad_id)
    from routes.tournament_common import _profile_player_ids

    wanted = sorted({uid for uid in user_ids or [] if uid})
    now = now_utc().isoformat()
    joined = {f"squad_joined_at.{squad_id}": now} if squad_id else {}
    wait_set = {f"wait_from.{squad_id}": now} if squad_id and wait else {}
    for user_id in wanted:
        entry = ctx.entries.get(user_id)
        values = picked(ctx.fields, _profile_player_ids(ctx.people.get(user_id), ctx.game))
        if not entry:
            doc = {**_new_entry(ctx, user_id, via=via, actor_id=actor_id, now=now),
                   "squad_ids": [squad_id] if squad_id else [],
                   "late_squad_ids": [squad_id] if squad_id and late else [],
                   **({"squad_joined_at": {squad_id: now}} if squad_id else {}),
                   **({"wait_from": {squad_id: now}} if wait_set else {}),
                   "player_ids": {}, "id_text": None, "locked_at": None, "updated_at": now}
            unlocked = dict(doc)
            if not (squad_id and late) and _lockable(ctx, user_id, values):
                doc.update(_lock_fields(ctx, values, via=via, actor_id=actor_id, now=now))
            try:
                await db.league_rosters.insert_one(doc)
                continue
            except DuplicateKeyError:
                # Eine gleichzeitige Aufnahme war schneller (#2202): Ihr Eintrag gilt, dieses Co-Team kommt per $addToSet dazu.
                entry = await db.league_rosters.find_one({"season_id": ctx.season_id, "user_id": user_id}, {"_id": 0})
                if not entry:
                    # Kein Eintrag der Person: Der Teilindex hat die ID abgelehnt, die gerade jemand anderes bekam (#2204).
                    with contextlib.suppress(DuplicateKeyError):
                        await db.league_rosters.insert_one(unlocked)
                    continue
        known = set(entry.get("squad_ids") or [])
        waiting = set(entry.get("late_squad_ids") or [])
        change: dict = {}
        if squad_id and squad_id not in known:
            change.setdefault("$addToSet", {})["squad_ids"] = squad_id
            change["$set"] = {**joined, **wait_set}
            if late:
                change["$addToSet"]["late_squad_ids"] = squad_id
                waiting.add(squad_id)
        elif squad_id and via == "assign" and squad_id in waiting:
            change["$pull"] = {"late_squad_ids": squad_id}
            waiting.discard(squad_id)
        if squad_id and via == "assign" and squad_id in (entry.get("wait_from") or {}):
            change["$unset"] = {f"wait_from.{squad_id}": ""}
        if via == "transfer" and wait_set:
            change.setdefault("$set", {}).update(wait_set)
        if change:
            change["$set"] = {**change.get("$set", {}), "updated_at": now}
            await db.league_rosters.update_one({"season_id": ctx.season_id, "user_id": user_id}, change)
        if not complete(picked(ctx.fields, entry.get("player_ids"))) and _lockable(ctx, user_id, values) and not (
                squad_id in waiting if squad_id else waiting):
            await _lock(db, ctx, user_id, values, via=via, actor_id=actor_id)
    ctx.entries.update({
        row["user_id"]: row
        for row in await db.league_rosters.find(
            {"season_id": ctx.season_id, "user_id": {"$in": wanted}}, {"_id": 0}
        ).to_list(len(wanted) + 10)
    })
    return statuses(ctx, wanted, squad_id)


async def lock_lineup(db, ctx: RosterContext | None, user_ids, actor_id: str | None) -> None:
    """Nach einer gespeicherten Aufstellung: wer die ID erst nach dem Zuteilen eingetragen hat, bekommt sie jetzt
    festgehalten - nur, wenn noch keine festgehalten ist."""
    if not ctx or not ctx.fields:
        return
    from routes.tournament_common import _profile_player_ids

    for user_id in sorted({uid for uid in user_ids or [] if uid}):
        if _id_status(ctx, user_id)["state"] != PENDING:
            continue
        values = picked(ctx.fields, _profile_player_ids(ctx.people.get(user_id), ctx.game))
        if await _lock(db, ctx, user_id, values, via="lineup", actor_id=actor_id):
            ctx.entries[user_id] = {**(ctx.entries.get(user_id) or {}), "player_ids": values,
                                    "locked_at": now_utc().isoformat()}


async def after_assign(db, tournament: dict, registration: dict, squad: dict, actor_id: str | None) -> dict[str, dict]:
    """Nach dem Zuteilen eines Co-Teams: alle Mitglieder in den Kader der Season; wem die ID fehlt, der und die
    Verantwortlichen des Co-Teams bekommen einen Hinweis."""
    members = [uid for uid in squad.get("member_ids") or [] if uid]
    ctx = await context_for_tournament(db, tournament, members)
    found = await record_members(db, ctx, members, via="assign", actor_id=actor_id, squad_id=squad.get("id"))
    missing = waiting_for_id(found.values())
    if missing and ctx:
        await _tell_missing(db, ctx, tournament, registration, missing)
    return found


async def _tell_player_id_missing(ctx: RosterContext, tournament: dict, user_id: str) -> None:
    from services.user_notifications import create_user_notification

    await create_user_notification(
        user_id,
        "Spiel-ID für die Liga fehlt",
        f"{tournament.get('title') or 'Liga'}: Trag deine {labels(ctx.fields)} im Profil ein – ohne sie kannst du in der "
        "Liga nicht aufgestellt werden.",
        url="/profile?tab=gaming",
        kind="tournament_registration",
        meta={"tournament_id": tournament.get("id"), "reason": "league_id_missing",
              "dedupe_key": f"league-id-missing:{ctx.season_id}:{user_id}"},
    )


async def _reachable_responsibles(db, registration: dict) -> list[str]:
    """Die Verantwortlichen eines Co-Teams ohne gesperrte Konten - sortiert, damit Nachrichten stets gleich ausgehen."""
    from services.match_audience import responsible_user_ids, users_for

    people = await users_for(db, await responsible_user_ids(db, [registration]), {"_id": 0, "id": 1})
    return sorted(row["id"] for row in people)


async def _tell_id_problem(db, tournament: dict, registration: dict, row: dict) -> None:
    """Die ID steht im Profil, passt aber nicht (Format, schon vergeben, #2204): Die Person und die Verantwortlichen erfahren, was zu tun
    ist. Der Grund nennt nie, wem eine ID gehört."""
    from services.user_notifications import create_user_notification

    name = registration.get("display_name") or tournament.get("title") or "Liga"
    url = f"/tournaments/{tournament.get('slug') or tournament.get('id')}"
    meta = {"tournament_id": tournament.get("id"), "reason": "league_id_problem"}
    await create_user_notification(row["id"], "Spiel-ID prüfen", f"{tournament.get('title') or 'Liga'}: {row['reason']}", url="/profile?tab=gaming",
                                   kind="tournament_registration", meta={**meta, "dedupe_key": f"league-id-problem:{tournament.get('id')}:{row['id']}"})
    for user_id in await _reachable_responsibles(db, registration):
        await create_user_notification(user_id, "Spiel-ID im Co-Team prüfen", f"{name}: {row['name']} – {row['reason']}", url=url,
                                       kind="tournament_registration", meta={**meta, "dedupe_key": f"league-id-problem-team:{registration.get('id')}:{row['id']}:{user_id}"})


async def _tell_missing(db, ctx: RosterContext, tournament: dict, registration: dict, missing: list[dict]) -> None:
    from services.user_notifications import create_user_notification

    title = tournament.get("title") or "Liga"
    what = labels(ctx.fields)
    for row in [row for row in missing if row["state"] in (FORMAT, TAKEN)]:
        await _tell_id_problem(db, tournament, registration, row)
    missing = [row for row in missing if row["state"] not in (FORMAT, TAKEN)]
    if not missing:
        return
    for row in missing:
        await _tell_player_id_missing(ctx, tournament, row["id"])
    names = ", ".join(row["name"] for row in missing)
    verb = "fehlt" if len(missing) == 1 else "fehlen"
    for user_id in await _reachable_responsibles(db, registration):
        await create_user_notification(
            user_id,
            "Spiel-IDs im Co-Team fehlen",
            f"{registration.get('display_name') or title}: {names} {verb} die {what} – aufgestellt werden kann erst, "
            "wer sie im Profil eingetragen hat.",
            url=f"/tournaments/{tournament.get('slug') or tournament.get('id')}",
            kind="tournament_registration",
            meta={"tournament_id": tournament.get("id"), "reason": "league_id_missing_team",
                  "dedupe_key": f"league-id-missing-team:{registration.get('id')}:{user_id}"},
        )


async def _tell_added(db, ctx: RosterContext, tournament: dict, registration: dict, rows: list[dict],
                      squad_id: str) -> None:
    """Hinweis bei späterer Aufnahme (#2202): an die Person und an die Verantwortlichen, je Person einmal - auch wenn sie
    geht und wiederkommt. Der Schlüssel nennt die Person: Beim Zuteilen fasst eine Nachricht alle zusammen, hier kommt
    jemand später dazu, und das soll trotz dieser ersten Nachricht ankommen."""
    from services.user_notifications import create_user_notification

    name = registration.get("display_name") or tournament.get("title") or "Liga"
    what = labels(ctx.fields)
    for row in [row for row in rows if row["state"] in (FORMAT, TAKEN)]:
        await _tell_id_problem(db, tournament, registration, row)
    rows = [row for row in rows if row["state"] not in (FORMAT, TAKEN)]
    for row in rows:
        if row["state"] == MISSING:
            await _tell_player_id_missing(ctx, tournament, row["id"])
        else:
            await create_user_notification(
                row["id"],
                "Freigabe für die Liga nötig",
                f"{tournament.get('title') or 'Liga'}: Du bist nach dem Stichtag ins Co-Team gekommen – die Liga-Leitung muss "
                f"deine {what} erst freigeben. Bis dahin kannst du dort nicht aufgestellt werden.",
                url=f"/tournaments/{tournament.get('slug') or tournament.get('id')}",
                kind="tournament_registration",
                meta={"tournament_id": tournament.get("id"), "reason": "league_late",
                      "dedupe_key": f"league-late:{ctx.season_id}:{squad_id}:{row['id']}"},
            )
    for user_id in await _reachable_responsibles(db, registration):
        for row in rows:
            missing = row["state"] == MISSING
            await create_user_notification(
                user_id,
                "Spiel-ID im Co-Team fehlt" if missing else "Neuer Spieler wartet auf Freigabe",
                f"{name}: {row['name']} fehlt die {what} – aufgestellt werden kann erst, wer sie im Profil eingetragen hat."
                if missing else
                f"{name}: {row['name']} kam nach dem Stichtag ins Co-Team und wartet auf die Freigabe der Liga-Leitung – bis "
                "dahin nicht aufstellbar.",
                url=f"/tournaments/{tournament.get('slug') or tournament.get('id')}",
                kind="tournament_registration",
                meta={"tournament_id": tournament.get("id"),
                      "reason": "league_id_missing_team" if missing else "league_late_team",
                      "dedupe_key": f"league-added-{row['state']}:{registration.get('id')}:{row['id']}:{user_id}"},
            )


async def on_squad_members_added(db, squad: dict, user_ids, actor_id: str | None) -> None:
    """Neue Mitglieder eines Co-Teams, das in einer laufenden Staffel spielt: in den Kader der Season. Nach dem
    Stichtag wartet, wer neu in **dieses** Co-Team kommt, auf Freigabe - auch mit schon festgehaltener ID aus einem
    anderen Co-Team (sie bleibt dieselbe); der Wiedereintritt ins selbe Co-Team ist nicht „spät“. Wer nicht aufstellbar
    ist, und die Verantwortlichen bekommen einen Hinweis (#2202)."""
    added = [uid for uid in user_ids or [] if uid]
    if not added or not squad.get("id"):
        return
    regs = await db.tournament_registrations.find(
        {"squad_id": squad["id"], "status": {"$in": list(ACTIVE_REGISTRATION_STATUSES)}},
        {"_id": 0, "id": 1, "tournament_id": 1, "team_id": 1, "squad_id": 1, "user_id": 1, "display_name": 1},
    ).to_list(50)
    registration_of = {reg["tournament_id"]: reg for reg in regs if reg.get("tournament_id")}
    tournament_ids = sorted(registration_of)
    if not tournament_ids:
        return
    seen: set[str] = set()
    for tournament in await db.tournaments.find(
        {"id": {"$in": tournament_ids}, "league_context": {"$type": "object"}}, {"_id": 0}
    ).to_list(len(tournament_ids) + 5):
        season_id = (tournament.get("league_context") or {}).get("season_id")
        if not season_id or season_id in seen or tournament.get("status") in FINISHED_TOURNAMENT_STATUSES:
            continue
        seen.add(season_id)
        ctx = await context_for_tournament(db, tournament, added)
        if not ctx or (ctx.season or {}).get("status") in CLOSED_SEASON_STATUSES:
            continue
        known = {uid for uid, entry in ctx.entries.items() if squad["id"] in (entry.get("squad_ids") or [])}
        wait = bool((ctx.season or {}).get("new_player_wait_days")) and first_matchday_over(tournament)
        found = await record_members(db, ctx, added, via="squad_join", actor_id=actor_id, squad_id=squad["id"],
                                     late=ctx.deadline_passed(), wait=wait)
        waiting = waiting_for_id(found.values())
        if not is_active_squad(squad):
            continue
        try:
            if waiting:
                await _tell_added(db, ctx, tournament, registration_of[tournament["id"]], waiting, squad["id"])
            if wait:
                new = [uid for uid in added if uid not in known]
                await tell_waiting(db, ctx, tournament, registration_of[tournament["id"]], new, squad["id"])
        except Exception:  # noqa: BLE001 - der Kader ist schon gespeichert; eine Nachricht hält das nicht auf
            logger.warning("[liga] Hinweis zur Kaderaufnahme nicht verschickt: %s", log_safe(squad["id"]), exc_info=True)


async def tell_waiting(db, ctx: RosterContext, tournament: dict, registration: dict, user_ids: list[str], squad_id: str) -> None:
    """Neu im Kader nach dem ersten Spieltag (#2204): Die Person und die Verantwortlichen erfahren, ab wann sie spielen darf."""
    from services.league_mail import send_league_mail
    from services.matchday_schedule import LOCAL_TZ
    from services.user_notifications import create_user_notification

    name = registration.get("display_name") or tournament.get("title") or "Liga"
    title = tournament.get("title") or "Liga"
    responsible = await _reachable_responsibles(db, registration)
    for user_id in user_ids:
        until = wait_until(ctx, user_id, squad_id)
        if not until:
            continue
        when = format_moment(until.astimezone(LOCAL_TZ))
        person = person_name(ctx.people.get(user_id))
        await create_user_notification(
            user_id, "Wartezeit in der Liga",
            f"{title}: Du bist neu im Kader und darfst ab {when} spielen.",
            url=f"/tournaments/{tournament.get('slug') or tournament.get('id')}",
            kind="tournament_registration",
            meta={"tournament_id": tournament.get("id"), "reason": "league_wait",
                  "dedupe_key": f"league-wait:{ctx.season_id}:{squad_id}:{user_id}"},
        )
        await send_league_mail(db, user_id, "Wartezeit in der Liga", f"{title}: Du bist neu im Kader und darfst ab {when} spielen.",
                               f"/tournaments/{tournament.get('slug') or tournament.get('id')}", f"league-wait:{ctx.season_id}:{squad_id}:{user_id}:mail")
        for lead_id in responsible:
            await create_user_notification(
                lead_id, "Neuer Spieler wartet",
                f"{name}: {person} ist neu im Kader und darf ab {when} spielen.",
                url=f"/tournaments/{tournament.get('slug') or tournament.get('id')}",
                kind="tournament_registration",
                meta={"tournament_id": tournament.get("id"), "reason": "league_wait_team",
                      "dedupe_key": f"league-wait-team:{registration.get('id')}:{user_id}:{lead_id}"},
            )


async def backfill(db) -> int:
    """Nachzug (Migration 17): Co-Teams, die zugeteilt wurden, bevor es den Liga-Kader gab, bekommen ihre Einträge -
    mit Co-Team und, wo die ID im Profil steht, festgehalten. Idempotent; wer schon einen Eintrag hat, behält ihn
    (das Co-Team kommt dazu). So gilt ein Aus- und Wiedereintritt nach dem Stichtag nicht als „spät“."""
    count = 0
    tournaments = await db.tournaments.find(
        {"league_context": {"$type": "object"}, "status": {"$nin": sorted(FINISHED_TOURNAMENT_STATUSES)}},
        {"_id": 0},
    ).to_list(1000)
    for tournament in tournaments:
        season_id = (tournament.get("league_context") or {}).get("season_id")
        if not season_id:
            continue
        regs = await db.tournament_registrations.find(
            {"tournament_id": tournament["id"], "squad_id": {"$exists": True},
             "status": {"$in": list(ACTIVE_REGISTRATION_STATUSES)}},
            {"_id": 0, "squad_id": 1},
        ).to_list(500)
        for reg in regs:
            squad = await db.team_squads.find_one({"id": reg["squad_id"]}, {"_id": 0, "id": 1, "member_ids": 1})
            members = [uid for uid in (squad or {}).get("member_ids") or [] if uid]
            ctx = await context_for_tournament(db, tournament, members)
            if not ctx or not ctx.fields or (ctx.season or {}).get("status") in CLOSED_SEASON_STATUSES:
                continue
            count += len(await record_members(db, ctx, members, via="backfill", actor_id=None, squad_id=squad["id"]))
    return count


# ---------------------------------------------------------------- Liga-Leitung


async def approve(db, season: dict, user_id: str, reason: str | None, actor: dict) -> dict:
    """Die Liga-Leitung gibt die aktuelle ID aus dem Profil frei - mit Grund; danach gilt sie in der Season."""
    text = (reason or "").strip()
    if len(text) < REASON_MIN_LENGTH:
        raise LeagueRosterError(f"Bitte einen Grund angeben (mindestens {REASON_MIN_LENGTH} Zeichen).")
    if user_id not in await season_member_ids(db, season["id"]) and not await db.league_rosters.find_one(
        {"season_id": season["id"], "user_id": user_id}, {"_id": 0, "id": 1}
    ):
        raise LeagueRosterError(league_participants.NOT_IN_SEASON_SOLO if await season_is_solo(db, season)
                                else "Diese Person spielt in keinem Co-Team dieser Season.", 404)
    ctx = await context_for_season(db, season, [user_id])
    if not ctx or not ctx.fields:
        raise LeagueRosterError("Für das Spiel dieser Liga gibt es keine Pflicht-ID.", 409)
    from routes.tournament_common import _profile_player_ids

    before = _id_status(ctx, user_id)
    values = picked(ctx.fields, _profile_player_ids(ctx.people.get(user_id), ctx.game))
    if not complete(values):
        raise LeagueRosterError(f"Im Profil fehlt noch: {labels(ctx.fields)} – erst eintragen, dann freigeben.")
    if before["state"] == LOCKED and not before["changed"]:
        raise LeagueRosterError("Diese ID gilt in der Season schon.", 409)
    problem = format_problem(ctx.fields, values)
    if problem:
        raise LeagueRosterError(problem)
    if _id_taken(ctx, user_id, values):
        raise LeagueRosterError(TAKEN_ANOTHER, 409)
    now = now_utc().isoformat()
    locked_before = before["state"] == LOCKED or (before["state"] == LATE and before["locked_at"])
    approval = {"at": now, "by": actor.get("id"), "reason": text, "old_text": before["text"] if locked_before else None,
                "new_text": id_text(ctx.fields, values), "was": before["state"]}
    try:
        await _lock(db, ctx, user_id, values, via="approval", actor_id=actor.get("id"), approval=approval)
    except DuplicateKeyError:
        raise LeagueRosterError(TAKEN_ANOTHER, 409) from None
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": "league.roster.approve",
        "target_id": season["id"],
        "actor_id": actor.get("id"),
        "data": {"season_id": season["id"], "user_id": user_id, "reason": text, "was": before["state"]},
        "created_at": now,
    })
    fresh = await context_for_season(db, season, [user_id])
    return status(fresh, user_id)


async def set_deadline(db, season: dict, value: str | None, actor: dict) -> dict:
    """Stichtag für neue Spieler (Wiener Kalendertag) setzen oder entfernen. In der Solo-Liga (S8) gibt es ihn nicht - entfernen geht."""
    day = str(value or "").strip() or None
    if day and not DAY.match(day):
        raise LeagueRosterError("Bitte den Stichtag als Datum angeben.")
    if day and await season_is_solo(db, season):
        raise LeagueRosterError(league_participants.DEADLINE_SOLO, 409)
    if day == season.get("roster_deadline"):
        return {"roster_deadline": day, "changed": False}
    now = now_utc().isoformat()
    change = {"$set": {"roster_deadline": day, "updated_at": now}} if day else {
        "$unset": {"roster_deadline": ""}, "$set": {"updated_at": now}}
    await db.league_seasons.update_one({"id": season["id"]}, change)
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": "league.season.roster_deadline",
        "target_id": season["id"],
        "actor_id": actor.get("id"),
        "data": {"season_id": season["id"], "roster_deadline": day, "before": season.get("roster_deadline")},
        "created_at": now,
    })
    return {"roster_deadline": day, "changed": True}


def is_person_registration(registration: dict | None) -> bool:
    """Die Einzel-Anmeldung einer Person in einer Solo-Staffel (#1629) - ihr Kader ist die Person selbst."""
    registration = registration or {}
    return not registration.get("squad_id") and isinstance(registration.get("user_id"), str) and bool(registration["user_id"])


async def _season_registrations(db, season_id: str) -> tuple[list[dict], list[dict]]:
    """Die aktiven Anmeldungen der Staffeln einer Season: Co-Teams und - nur in Solo-Staffeln (#1629, P3) - die Einzel-Anmeldungen der
    Personen. Ohne Solo-Staffel ist die Abfrage dieselbe wie vorher."""
    tournaments = await db.tournaments.find(
        {"league_context.season_id": season_id},
        {"_id": 0, "id": 1, "title": 1, "slug": 1, "status": 1, "league_context": 1, "team_size": 1, "min_squad_size": 1, "lineup_mode": 1,
         "team_mode": 1},
    ).to_list(200)
    ids = [row["id"] for row in tournaments if row.get("id")]
    solo_ids = [row["id"] for row in tournaments if row.get("id") and league_participants.is_solo_staffel(row)]
    query: dict = {"tournament_id": {"$in": ids}, "squad_id": {"$exists": True}, "status": {"$in": list(ACTIVE_REGISTRATION_STATUSES)}}
    if solo_ids:
        query = {"tournament_id": {"$in": ids}, "status": {"$in": list(ACTIVE_REGISTRATION_STATUSES)},
                 "$or": [{"squad_id": {"$exists": True}},
                         {"tournament_id": {"$in": solo_ids}, "registration_type": "solo", "user_id": {"$type": "string"}}]}
    regs = await db.tournament_registrations.find(
        query, {"_id": 0, "id": 1, "tournament_id": 1, "team_id": 1, "squad_id": 1, "user_id": 1, "display_name": 1, "status": 1},
    ).to_list(2000) if ids else []
    for reg in regs:
        # Merker nur für diese Rechnung: eine Person in einer Solo-Staffel - nie eine alte Einzel-Anmeldung in einer Team-Staffel.
        reg["person"] = reg.get("tournament_id") in solo_ids and is_person_registration(reg)
    return tournaments, regs


async def season_member_ids(db, season_id: str) -> set[str]:
    """Wer in der Season spielt: die Mitglieder der Co-Teams, in der Solo-Liga die Personen selbst."""
    _tournaments, regs = await _season_registrations(db, season_id)
    people = {reg["user_id"] for reg in regs if reg["person"]}
    squad_ids = sorted({reg["squad_id"] for reg in regs if reg.get("squad_id")})
    if not squad_ids:
        return people
    return people | {
        uid
        for squad in await db.team_squads.find({"id": {"$in": squad_ids}}, {"_id": 0, "member_ids": 1}).to_list(500)
        for uid in squad.get("member_ids") or []
        if uid
    }


def _approvals_view(entry: dict | None, names: dict[str, str]) -> list[dict]:
    return [
        {"at": row.get("at"), "by": names.get(row.get("by") or "", "Gelöschter User"), "reason": row.get("reason"),
         "old_text": row.get("old_text"), "new_text": row.get("new_text")}
        for row in (entry or {}).get("approvals") or []
    ]


async def season_overview(db, season: dict) -> dict:
    """Kaderübersicht je Co-Team mit ID-Stand - für die Season-Seite der Liga-Leitung. In der Solo-Liga (#1629, P3, S8) eine Zeile je
    Person: ihr Kader ist sie selbst, ohne Mindestkader, Stichtag und „Kader bearbeiten“ (``kind: "solo"``)."""
    tournaments, regs = await _season_registrations(db, season["id"])
    squad_ids = sorted({reg["squad_id"] for reg in regs if reg.get("squad_id")})
    squads = {
        row["id"]: row
        for row in await db.team_squads.find(
            {"id": {"$in": squad_ids}},
            {"_id": 0, "id": 1, "member_ids": 1, "name": 1, "status": 1, "captain_id": 1, "vice_captain_id": 1}
        ).to_list(500)
    } if squad_ids else {}
    members = {uid for squad in squads.values() for uid in squad.get("member_ids") or [] if uid}
    members |= {reg["user_id"] for reg in regs if reg["person"]}
    # Für „Kader bearbeiten“ (#2203): wen das Hauptteam überhaupt hat - nur Kennung und Name.
    from services.match_audience import teams_by_id

    teams = await teams_by_id(db, regs)
    team_people = sorted({uid for team in teams.values() for uid in team.get("member_ids") or [] if uid})
    team_names = {
        row["id"]: person_name(row)
        for row in await db.users.find({"id": {"$in": team_people}}, {"_id": 0, "id": 1, "display_name": 1, "username": 1}).to_list(len(team_people) + 1)
    } if team_people else {}
    ctx = await context_for_season(db, season, members)
    divisions = {
        row["id"]: row
        for row in await db.league_divisions.find(
            {"season_id": season["id"]}, {"_id": 0, "id": 1, "level": 1, "nickname": 1}
        ).to_list(100)
    }
    by_tournament = {row["id"]: row for row in tournaments}
    approver_ids = {row.get("by") for entry in (ctx.entries.values() if ctx else []) for row in entry.get("approvals") or []}
    names = {
        row["id"]: person_name(row)
        for row in await db.users.find({"id": {"$in": sorted(uid for uid in approver_ids if uid)}},
                                       {"_id": 0, "id": 1, "display_name": 1, "username": 1}).to_list(200)
    } if approver_ids else {}
    rows = []
    for reg in regs:
        tournament = by_tournament.get(reg.get("tournament_id")) or {}
        context = tournament.get("league_context") or {}
        division = divisions.get(context.get("division_id")) or {}
        level = division.get("level")
        label = " · ".join(part for part in (
            f"Liga {level}" if level else None, division.get("nickname"),
            context_label(context)) if part)
        if reg["person"]:
            rows.append(_person_row(ctx, reg, label or tournament.get("title"), names,
                                    (level or 0, context.get("staffel") or "", str(reg.get("display_name") or "").lower())))
            continue
        squad = squads.get(reg.get("squad_id")) or {}
        players = [
            {**status(ctx, uid, reg.get("squad_id")), "approvals": _approvals_view((ctx.entries if ctx else {}).get(uid), names)}
            for uid in squad.get("member_ids") or [] if uid
        ]
        players.sort(key=lambda row: row["name"].lower())
        minimum = min_squad_size(tournament)
        rows.append({
            "registration_id": reg.get("id"),
            "tournament_id": reg.get("tournament_id"),
            "staffel_label": label or tournament.get("title"),
            "display_name": reg.get("display_name"),
            "players": players,
            "team_id": reg.get("team_id"),
            "squad_id": reg.get("squad_id"),
            "squad_status": squad.get("status") or "active",
            "captain_id": squad.get("captain_id"),
            "vice_captain_id": squad.get("vice_captain_id"),
            "member_ids": [uid for uid in squad.get("member_ids") or [] if uid],
            "team_members": sorted(
                ({"id": uid, "name": team_names[uid]} for uid in (teams.get(reg.get("team_id") or "") or {}).get("member_ids") or [] if uid in team_names),
                key=lambda row: row["name"].lower()),
            # Kader unter Mindestgröße (#2202): gilt nur für aktive Co-Teams, solange die Staffel läuft.
            "member_count": len(players),
            "min_squad_size": minimum,
            "short": len(players) < minimum and is_active_squad(squad) and tournament.get("status") not in FINISHED_TOURNAMENT_STATUSES,
            "_sort": (level or 0, context.get("staffel") or "", str(reg.get("display_name") or "").lower()),
        })
    rows.sort(key=lambda row: row.pop("_sort"))
    counts = {state: 0 for state in (MISSING, LATE, BANNED)}
    changed = 0
    for row in rows:
        for player in row["players"]:
            if player["state"] in counts:
                counts[player["state"]] += 1
            changed += 1 if player["changed"] else 0
    solo = bool(ctx and ctx.solo)
    return {
        **({"kind": league_participants.SOLO} if solo else {}),
        "season": {"id": season["id"], "name": season.get("name"), "status": season.get("status"),
                   # Der Stichtag gilt je Co-Team - eine Solo-Liga hat keinen (S8), auch wenn die Season noch einen trägt.
                   "roster_deadline": None if solo else (ctx.deadline if ctx else None) or season.get("roster_deadline")},
        "game": {"name": ((ctx.game if ctx else None) or {}).get("display_name")},
        "fields": [{"key": item["key"], "label": item.get("label") or item["key"]} for item in (ctx.fields if ctx else [])],
        "squads": rows,
        "counts": {**counts, "changed": changed, "short": sum(1 for row in rows if row["short"])},
    }


def _person_row(ctx: RosterContext | None, reg: dict, label: str | None, names: dict[str, str], sort_key: tuple) -> dict:
    """Eine Zeile der Kaderübersicht für eine Person in der Solo-Staffel: dieselben Felder wie beim Co-Team, der Kader ist sie selbst."""
    user_id = reg["user_id"]
    player = {**status(ctx, user_id), "approvals": _approvals_view((ctx.entries if ctx else {}).get(user_id), names)}
    return {
        "registration_id": reg.get("id"), "tournament_id": reg.get("tournament_id"), "staffel_label": label,
        "display_name": reg.get("display_name") or player["name"], "players": [player], "team_id": None, "squad_id": None,
        "squad_status": "active", "captain_id": None, "vice_captain_id": None, "member_ids": [user_id], "team_members": [],
        "member_count": 1, "min_squad_size": 1, "short": False, "_sort": sort_key,
    }


# ---------------------------------------------------------------- Profil


async def my_league_ids(db, user: dict) -> list[dict]:
    """Für das eigene Profil: je laufender Season die festgehaltene ID und ihr Stand - daraus der Hinweis „In der
    laufenden Liga gilt weiter …“."""
    entries = await db.league_rosters.find({"user_id": user["id"]}, {"_id": 0}).to_list(200)
    if not entries:
        return []
    seasons = {
        row["id"]: row
        for row in await db.league_seasons.find(
            {"id": {"$in": sorted({row["season_id"] for row in entries})},
             "status": {"$nin": sorted(CLOSED_SEASON_STATUSES)}},
            {"_id": 0},
        ).to_list(200)
    }
    leagues = {
        row["id"]: row
        for row in await db.leagues.find(
            {"id": {"$in": sorted({row.get("league_id") for row in seasons.values() if row.get("league_id")})}},
            {"_id": 0, "id": 1, "name": 1},
        ).to_list(200)
    } if seasons else {}
    out = []
    for entry in entries:
        season = seasons.get(entry["season_id"])
        # Nur Seasons, in denen die Person gerade in einem zugeteilten Co-Team steht.
        if not season or user["id"] not in await season_member_ids(db, season["id"]):
            continue
        ctx = await context_for_season(db, season, [user["id"]])
        if not ctx or not ctx.fields:
            continue
        row = status(ctx, user["id"])
        out.append({
            "season_id": season["id"],
            "title": " · ".join(part for part in ((leagues.get(season.get("league_id")) or {}).get("name"),
                                                  season.get("name")) if part),
            "state": row["state"],
            "ok": row["ok"],
            "text": row["text"],
            "changed": row["changed"],
            "reason": row["reason"],
            "locked": picked(ctx.fields, entry.get("player_ids")) if row["state"] == LOCKED else {},
            "fields": [{"key": item["key"], "label": item.get("label") or item["key"]} for item in ctx.fields],
            "identity_slug": (ctx.game or {}).get("identity_game_slug"),
            "game_slug": (ctx.game or {}).get("slug"),
        })
    return out
