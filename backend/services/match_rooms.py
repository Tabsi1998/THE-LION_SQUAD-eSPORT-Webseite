"""Matchräume im Discord (#1672): je Liga- oder Online-Spiel ein privater Text- und Sprachkanal für beide Teams und die Leitung.

- **Einstellung** ``discord_match_rooms`` - für eine Liga an der Season (gilt für alle Staffeln), für ein Online-Turnier ohne Liga am
  Turnier: ``enabled`` (an/aus), ``category_id`` (die Kategorie im Hauptserver), ``lead_role_id`` (leer: die Bot-Rolle
  „Turnierleitung“), ``lead_hours`` (wie lange vor dem Termin der Raum entsteht) und ``keep_hours`` (wie lange der archivierte Raum
  stehen bleibt). **Ohne Einstellung ist alles aus.** Lesen jede Zuständigkeit, ändern „Season konfigurieren“ bzw. Bereich Turniere.
- **Wann:** Beide Seiten stehen fest, das Spiel ist offen und sein Termin liegt höchstens ``lead_hours`` voraus (ein laufendes oder
  strittiges Spiel auch ohne Termin). Ohne Termin entsteht kein Raum - sonst läge eine ganze Season auf einmal im Discord.
- **Nur mit verknüpftem Discord-Konto:** Beide Seiten müssen Teams sein, und in jedem Team braucht mindestens ein Spieler (laut
  ``match_audience.player_ids``, ohne gesperrte Konten) ein verknüpftes Discord-Konto - sonst kein Raum. Wer nicht verknüpft ist,
  kommt nicht hinein und spielt wie bisher über die Website.
- **Im Raum** steht eine kurze Nachricht mit Termin und zwei Links: Matchseite (Check-in und Map-Veto) und Ergebnis melden.
- **Aufstellung ändert sich:** Solange das Spiel offen ist, gleicht der Job die Spieler im Raum ab: Wer sein Konto erst später
  verknüpft oder neu ins Team bzw. auf einen Platz kommt, kommt hinein; wen der Job selbst hineingeholt hat und wer nicht mehr dazugehört
  (Team weg, Konto getrennt, gesperrt), fliegt heraus. Wen die Leitung von Hand dazugenommen hat, lässt der Job in Ruhe.
- **Nach dem Ergebnis** (gewertet, kampflos, abgesagt oder gelöscht) oder wenn das Turnier bzw. die Staffel vorbei ist, wird der Raum
  archiviert: Sprachkanal weg, Textkanal nur noch lesbar und „archiv-…“. Nach ``keep_hours`` löscht der Job den Textkanal.
- **Nie doppelt:** ``discord_match_rooms`` hat einen eindeutigen Eintrag je Spiel - nur wer ihn anlegt, baut den Raum. Scheitert
  Discord sicher (Rechte, Kategorie unbekannt ...), versucht es der Job höchstens ``MAX_ATTEMPTS``-mal, frühestens nach
  ``RETRY_MINUTES``. Bot offline und volle Kategorie verbrauchen keinen Versuch (``FREE_REASONS``). **Speichern der Einstellung setzt
  alle gescheiterten Spiele der Season bzw. des Turniers zurück** - wer den Grund behoben hat, speichert einmal. Je Lauf fragt der Job
  höchstens ``MAX_TRIES_PER_RUN``-mal bei Discord an. Bleibt ein Eintrag nach einem Absturz auf „creating“ liegen, darf ihn der Job
  nach ``STALE_MINUTES`` neu belegen (zählt als Versuch) - hatte Discord den Raum schon angelegt, steht er dann einmal doppelt da und
  muss von Hand weg.
- **Ergebnis zurückgenommen:** Ein schon archivierter Raum geht nicht wieder auf - die Leitung klärt das Spiel auf der Website.
- Der Job ``match_rooms`` läuft alle 5 Minuten auf genau einem Server (``scheduler``).
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta

from pymongo.errors import DuplicateKeyError

from models import new_id, now_utc
from services.brand_colors import BRAND_INT
from services.log_safe import log_safe

logger = logging.getLogger("tls.match_rooms")

FIELD = "discord_match_rooms"
COLLECTION = "discord_match_rooms"
DEFAULTS = {"enabled": False, "category_id": "", "lead_role_id": "", "lead_hours": 72, "keep_hours": 24}
RANGES = {"lead_hours": (1, 336), "keep_hours": (0, 336)}
OPEN = ("pending", "ready", "scheduled", "in_progress", "waiting_result", "disputed")
# Ein laufendes oder strittiges Spiel bekommt seinen Raum auch ohne Termin.
RUNNING = ("in_progress", "waiting_result", "disputed")
SETTLED = frozenset({"completed", "forfeit", "cancelled", "archived", "bye"})
MAX_ATTEMPTS = 3
RETRY_MINUTES = 30
# Ein Eintrag, der so lange auf „creating“ steht, ist liegen geblieben (Absturz mitten im Anlegen) und darf neu belegt werden.
STALE_MINUTES = 15
MAX_CREATE_PER_RUN = 10
# Bei einer Störung nicht für jedes fällige Spiel bei Discord anfragen.
MAX_TRIES_PER_RUN = 20
MAX_CLOSE_PER_RUN = 25
TOURNAMENT_LIMIT = 200
MATCH_LIMIT = 500
# Sicher nichts angelegt - ein späterer Lauf darf es noch einmal versuchen.
RETRY_REASONS = frozenset({"bot_offline", "unknown_guild", "unknown_category", "unknown_role", "forbidden", "category_full",
                           "not_in_guild", "http", "error"})
# Liegt nicht am Spiel und behebt sich von selbst (Bot wieder da, Platz frei) - verbraucht keinen Versuch.
FREE_REASONS = frozenset({"bot_offline", "category_full"})
# Ein Turnier in diesem Stand ist vorbei - seine offenen Räume werden archiviert.
ENDED = frozenset({"completed", "results_published", "archived", "cancelled"})
REASON_TEXTS = {
    "bot_offline": "Der Discord-Bot ist nicht verbunden.",
    "unknown_guild": "Der Bot ist nicht auf dem eingetragenen Discord-Server.",
    "unknown_category": "Die Kategorie gibt es auf dem Server nicht.",
    "unknown_role": "Die Rolle der Leitung gibt es auf dem Server nicht.",
    "forbidden": "Dem Bot fehlen in der Kategorie Rechte (Kanäle verwalten, Berechtigungen verwalten).",
    "category_full": "Die Kategorie ist voll (Discord erlaubt 50 Kanäle).",
    "not_in_guild": "Keiner der verknüpften Spieler ist auf dem Discord-Server.",
    "stale": "Das Anlegen ist mehrmals mittendrin abgebrochen (Server neu gestartet?).",
}


class RoomProblem(ValueError):
    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.detail = message
        self.status_code = status_code


# ---------------------------------------------------------------- Einstellung

def _snowflake(value) -> str:
    text = str(value or "").strip()
    return text if text.isdigit() else ""


def _number(value, key: str) -> int:
    low, high = RANGES[key]
    if value is None or value == "" or isinstance(value, bool):
        return DEFAULTS[key]
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise RoomProblem(f"Bitte eine ganze Zahl von {low} bis {high} eintragen.") from None
    if not low <= number <= high:
        raise RoomProblem(f"Bitte eine ganze Zahl von {low} bis {high} eintragen.")
    return number


def settings_of(doc: dict | None) -> dict:
    """Die geltende Einstellung einer Season bzw. eines Turniers - fehlt sie oder ein Wert, gilt die Vorgabe (aus)."""
    raw = (doc or {}).get(FIELD)
    raw = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULTS)
    out["enabled"] = raw.get("enabled") is True
    out["category_id"] = _snowflake(raw.get("category_id"))
    out["lead_role_id"] = _snowflake(raw.get("lead_role_id"))
    for key in RANGES:
        try:
            out[key] = _number(raw.get(key), key)
        except RoomProblem:
            out[key] = DEFAULTS[key]
    return out


def normalize(body: dict, before: dict | None) -> dict:
    """Die Eingabe der Leitung geprüft: Wer einschaltet, braucht eine Kategorie."""
    out = settings_of({FIELD: before or {}})
    if body.get("enabled") is not None:
        out["enabled"] = bool(body["enabled"])
    for key in ("category_id", "lead_role_id"):
        if key in body and body[key] is not None:
            raw = str(body[key]).strip()
            if raw and not raw.isdigit():
                raise RoomProblem("Eine Discord-ID besteht nur aus Ziffern (in Discord: Rechtsklick → ID kopieren).")
            out[key] = raw
    for key in RANGES:
        if key in body:
            out[key] = _number(body[key], key)
    if out["enabled"] and not out["category_id"]:
        raise RoomProblem("Bitte eine Kategorie eintragen - dort entstehen die Matchräume.")
    return out


def is_online_tournament(tournament: dict | None) -> bool:
    """Ein Online-Turnier ohne Liga - die Liga-Staffeln stellt die Season ein."""
    tournament = tournament or {}
    return tournament.get("event_mode") == "online" and not (tournament.get("league_context") or {}).get("season_id")


# ---------------------------------------------------------------- Texte

def _slug(text: str) -> str:
    replaced = str(text or "").lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return re.sub(r"[^a-z0-9]+", "-", replaced).strip("-")[:30] or "team"


def room_name(names: list[str]) -> str:
    return "-vs-".join(_slug(name) for name in names[:2])[:90]


def archived_name(name: str) -> str:
    return f"archiv-{name}"[:100]


def _when(value) -> str:
    from services.date_text import format_moment

    return format_moment(value, fallback="noch offen") if _parse(value) else "noch offen"


def opening_message(match: dict, names: list[str], base_url: str, *, missing: int = 0) -> tuple[dict, list[dict]]:
    """Die erste Nachricht im Raum - kurz und sachlich, mit den Links zur Website."""
    url = f"{base_url}/matches/{match['id']}"
    lines = [f"Termin: {_when(match.get('scheduled_at'))}",
             "Check-in und Map-Veto laufen auf der Matchseite, dort meldet ihr auch das Ergebnis.",
             "Nach dem Ergebnis wird dieser Raum archiviert."]
    if missing:
        lines.append(f"{missing} verknüpfte Person{'en' if missing != 1 else ''} ist nicht auf dem Server und fehlt hier.")
    embed = {"title": f"{names[0]} gegen {names[1]}", "description": "\n".join(lines), "color": BRAND_INT, "url": url}
    buttons = [{"label": "Matchseite und Map-Veto", "url": url}, {"label": "Ergebnis melden", "url": f"{url}#ergebnis"}]
    return embed, buttons


def closing_message(match: dict) -> dict:
    status = match.get("status") if match else None
    text = {"completed": "Das Ergebnis steht.", "forfeit": "Das Spiel ist kampflos gewertet.",
            "cancelled": "Das Spiel ist abgesagt."}.get(status or "", "Das Spiel ist beendet.")
    return {"title": "Raum archiviert", "description": f"{text} Hier wird nicht mehr geschrieben.", "color": BRAND_INT}


# ---------------------------------------------------------------- Hilfen

def _parse(value) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=now_utc().tzinfo)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=now_utc().tzinfo)


def due(match: dict, settings: dict, now: datetime) -> bool:
    if match.get("status") in RUNNING:
        return True
    when = _parse(match.get("scheduled_at"))
    return bool(when) and when <= now + timedelta(hours=settings["lead_hours"])


async def _discord(db) -> dict | None:
    """Die Bot-Einstellung, wenn Discord an ist - sonst ``None``."""
    from services.discord_runtime import bot_settings

    settings = await db.settings.find_one({"id": "discord"}, {"_id": 0}) or {}
    view = bot_settings(settings)
    if not settings.get("enabled", True) or not view["enabled"] or not view["guild_id"]:
        return None
    return view


async def discord_ids(db, user_ids) -> dict[str, str]:
    """Konto → Discord-ID, nur für verknüpfte Konten."""
    ids = sorted({user_id for user_id in user_ids if user_id})
    if not ids:
        return {}
    rows = await db.platform_links.find({"platform": "discord", "user_id": {"$in": ids}}, {"_id": 0, "user_id": 1, "external_id": 1}
                                        ).to_list(len(ids) + 10)
    return {row["user_id"]: _snowflake(row.get("external_id")) for row in rows if row.get("user_id") and _snowflake(row.get("external_id"))}


async def sides(db, match: dict) -> list[dict] | None:
    """Die zwei Teams des Spiels mit Namen und den Discord-IDs ihrer Spieler - ``None``, wenn es nicht genau zwei Teams sind."""
    from services import match_audience

    registrations = await match_audience.registrations_for_match(db, match)
    if len(registrations) != 2 or not all(reg.get("team_id") for reg in registrations):
        return None
    teams = await match_audience.teams_by_id(db, registrations)
    out = []
    for reg in registrations:
        players = match_audience.player_ids(reg, teams.get(reg["team_id"]))
        allowed = {row["id"] for row in await match_audience.users_for(db, players, {"_id": 0, "id": 1})}
        linked = await discord_ids(db, allowed)
        name = reg.get("display_name") or reg.get("team_name") or reg.get("squad_name") or "Team"
        out.append({"registration_id": reg["id"], "name": str(name), "discord_ids": sorted(set(linked.values()))})
    order = {slot.get("registration_id"): index for index, slot in enumerate(match.get("slots") or [])}
    out.sort(key=lambda side: order.get(side["registration_id"], 99))
    return out


# ---------------------------------------------------------------- Anlegen

async def _claim(db, match: dict, tournament: dict, now: datetime) -> dict | None:
    """Den Eintrag des Spiels belegen - oder den gescheiterten wieder aufnehmen, wenn er noch darf."""
    row = await db[COLLECTION].find_one({"match_id": match["id"]}, {"_id": 0})
    if row is None:
        doc = {"id": new_id(), "match_id": match["id"], "tournament_id": tournament["id"],
               "season_id": (tournament.get("league_context") or {}).get("season_id"), "state": "creating", "attempts": 1,
               "created_at": now.isoformat(), "updated_at": now.isoformat()}
        try:
            await db[COLLECTION].insert_one(dict(doc))
        except DuplicateKeyError:
            return None
        return doc
    state = row.get("state")
    if state == "creating":
        # Liegen geblieben (Absturz zwischen Belegen und Speichern): nach ``STALE_MINUTES`` gilt er als gescheitert.
        touched = _parse(row.get("updated_at"))
        if touched and touched > now - timedelta(minutes=STALE_MINUTES):
            return None
    elif state != "failed":
        return None
    if int(row.get("attempts") or 0) >= MAX_ATTEMPTS:
        if state == "creating":
            await db[COLLECTION].update_one({"id": row["id"], "state": "creating", "updated_at": row.get("updated_at")},
                                            {"$set": {"state": "given_up", "reason": "stale", "updated_at": now.isoformat()}})
        return None
    retry_at = _parse(row.get("retry_at"))
    if state == "failed" and retry_at and retry_at > now:
        return None
    claimed = await db[COLLECTION].update_one(
        {"id": row["id"], "state": state, "attempts": row.get("attempts"), "updated_at": row.get("updated_at")},
        {"$set": {"state": "creating", "updated_at": now.isoformat()}, "$inc": {"attempts": 1}})
    if not claimed.modified_count:
        return None
    return {**row, "state": "creating", "attempts": int(row.get("attempts") or 0) + 1}


async def open_room(db, match: dict, tournament: dict, settings: dict, discord_view: dict, now: datetime) -> str | None:
    """Den Raum eines Spiels anlegen - ``"opened"``, ``"failed"`` (Discord gefragt, nichts entstanden) oder ``None`` (nicht gefragt)."""
    from services import discord_match_rooms as rooms
    from services.discord_runtime import bot
    from services.platform_links import frontend_url

    teams = await sides(db, match)
    if not teams or not all(side["discord_ids"] for side in teams):
        return None
    row = await _claim(db, match, tournament, now)
    if row is None:
        return None
    names = [side["name"] for side in teams]
    result = await rooms.create_room(guild_id=discord_view["guild_id"], category_id=settings["category_id"], name=room_name(names),
                                     discord_user_ids=[uid for side in teams for uid in side["discord_ids"]],
                                     role_id=settings["lead_role_id"], role_name=discord_view["roles"].get("tournament", ""))
    if not result.get("ok"):
        reason = str(result.get("reason") or "error")
        attempts = int(row.get("attempts") or 1)
        if reason in FREE_REASONS:
            attempts -= 1
        state = "failed" if reason in RETRY_REASONS and attempts < MAX_ATTEMPTS else "given_up"
        await db[COLLECTION].update_one({"id": row["id"]}, {"$set": {
            "state": state, "reason": reason, "attempts": max(attempts, 0),
            "retry_at": (now + timedelta(minutes=RETRY_MINUTES)).isoformat(), "updated_at": now.isoformat()}})
        logger.info("[match_rooms] Raum für Spiel %s nicht angelegt: %s", log_safe(match.get("id")), log_safe(reason))
        return "failed"
    granted = sorted({uid for side in teams for uid in side["discord_ids"]})
    await db[COLLECTION].update_one({"id": row["id"]}, {"$set": {
        "state": "open", "reason": None, "guild_id": result["guild_id"], "text_channel_id": result["text_channel_id"],
        "voice_channel_id": result.get("voice_channel_id") or "", "role_id": result.get("role_id") or "", "name": room_name(names),
        "members": len(granted) - len(result.get("missing") or []), "discord_user_ids": granted,
        "opened_at": now.isoformat(), "updated_at": now.isoformat()}})
    embed, buttons = opening_message(match, names, frontend_url(), missing=len(result.get("missing") or []))
    try:
        await bot.send_embed(result["text_channel_id"], embed, buttons)
    except Exception:  # noqa: BLE001 - ohne Nachricht steht der Raum trotzdem
        logger.info("[match_rooms] Erste Nachricht in Spiel %s nicht gesendet", log_safe(match.get("id")))
    return "opened"


async def reset_failures(db, *, season_id: str | None = None, tournament_id: str | None = None) -> int:
    """Gescheiterte und aufgegebene Spiele wieder freigeben - nach dem Speichern der Einstellung versucht der Job es sofort neu."""
    scope = {"season_id": season_id} if season_id else {"tournament_id": tournament_id}
    result = await db[COLLECTION].update_many({**scope, "state": {"$in": ["failed", "given_up"]}}, {"$set": {
        "state": "failed", "attempts": 0, "retry_at": None, "reason": None, "updated_at": now_utc().isoformat()}})
    return int(result.modified_count)


# ---------------------------------------------------------------- Spieler abgleichen

async def add_late_members(db, discord_view: dict | None) -> int:
    """Offene Räume laufender Spiele abgleichen: wer inzwischen verknüpft oder neu im Spiel ist, kommt hinein; wen der Job hineingeholt
    hat und wer nicht mehr dazugehört, fliegt heraus. Gibt zurück, wie viele dazukamen."""
    from services import discord_match_rooms as rooms

    if discord_view is None:
        return 0
    open_rows = await db[COLLECTION].find({"state": "open"}, {"_id": 0}).to_list(MATCH_LIMIT)
    if not open_rows:
        return 0
    matches = {row["id"]: row for row in await db.matches_v2.find(
        {"id": {"$in": [row["match_id"] for row in open_rows]}, "status": {"$in": list(OPEN)}}, {"_id": 0}).to_list(MATCH_LIMIT + 10)}
    added = 0
    for row in open_rows:
        match = matches.get(row["match_id"])
        if match is None:
            continue
        try:
            teams = await sides(db, match)
            if not teams:
                continue
            wanted = sorted({uid for side in teams for uid in side["discord_ids"]})
            # Nur wen der Job selbst hineingeholt hat - von Hand Dazugenommene bleiben.
            remove = sorted(set(row.get("discord_user_ids") or []) - set(wanted))
            result = await rooms.add_members(text_channel_id=row["text_channel_id"], voice_channel_id=row.get("voice_channel_id") or "",
                                             guild_id=row.get("guild_id") or discord_view["guild_id"], discord_user_ids=wanted,
                                             remove_ids=remove)
        except Exception:  # noqa: BLE001 - ein Raum hält die anderen nicht auf
            logger.warning("[match_rooms] Spieler für Spiel %s nicht abgeglichen", log_safe(row.get("match_id")), exc_info=True)
            continue
        if not result.get("ok"):
            continue
        changed = int(result.get("added") or 0) - int(result.get("removed") or 0)
        added += int(result.get("added") or 0)
        if changed or wanted != sorted(row.get("discord_user_ids") or []):
            await db[COLLECTION].update_one({"id": row["id"]}, {"$set": {"discord_user_ids": wanted}, "$inc": {"members": changed}})
    return added


# ---------------------------------------------------------------- Archivieren und Löschen

async def close_rooms(db, now: datetime, discord_view: dict | None) -> dict:
    """Offene Räume fertiger Spiele archivieren, archivierte nach der Frist löschen."""
    from services import discord_match_rooms as rooms
    from services.discord_runtime import bot

    counts = {"archived": 0, "deleted": 0}
    if discord_view is None:
        return counts
    open_rows = await db[COLLECTION].find({"state": "open"}, {"_id": 0}).to_list(MATCH_LIMIT)
    matches = {row["id"]: row for row in await db.matches_v2.find(
        {"id": {"$in": [row["match_id"] for row in open_rows]}}, {"_id": 0, "id": 1, "status": 1, "tournament_id": 1}).to_list(MATCH_LIMIT + 10)}
    tournaments = {row["id"]: row for row in await db.tournaments.find(
        {"id": {"$in": sorted({row.get("tournament_id") for row in open_rows if row.get("tournament_id")})}},
        {"_id": 0, "id": 1, "status": 1}).to_list(MATCH_LIMIT + 10)}
    for row in open_rows:
        if counts["archived"] >= MAX_CLOSE_PER_RUN:
            break
        match = matches.get(row["match_id"])
        tournament = tournaments.get(row.get("tournament_id"))
        # Ein Spiel, das nie gespielt wurde, belegt den Raum nicht über das Ende des Turniers bzw. der Staffel hinaus.
        ended = tournament is None or tournament.get("status") in ENDED
        if match is not None and match.get("status") not in SETTLED and not ended:
            continue
        result = await rooms.archive_room(text_channel_id=row["text_channel_id"], voice_channel_id=row.get("voice_channel_id") or "",
                                          name=archived_name(row.get("name") or "spiel"), role_id=row.get("role_id") or "")
        if not result.get("ok"):
            logger.info("[match_rooms] Raum zu Spiel %s nicht archiviert: %s", log_safe(row.get("match_id")), log_safe(result.get("reason")))
            continue
        try:
            # Erst nach dem Archivieren - sonst käme die Nachricht bei jedem gescheiterten Lauf noch einmal.
            await bot.send_embed(row["text_channel_id"], closing_message(match))
        except Exception:  # noqa: BLE001
            pass
        keep = settings_of(await _settings_owner(db, row)).get("keep_hours", DEFAULTS["keep_hours"])
        await db[COLLECTION].update_one({"id": row["id"], "state": "open"}, {"$set": {
            "state": "archived", "archived_at": now.isoformat(), "delete_at": (now + timedelta(hours=keep)).isoformat(),
            "updated_at": now.isoformat()}})
        counts["archived"] += 1
    due_rows = await db[COLLECTION].find({"state": "archived", "delete_at": {"$lte": now.isoformat()}}, {"_id": 0}).to_list(MAX_CLOSE_PER_RUN)
    for row in due_rows:
        result = await rooms.delete_room(row["text_channel_id"], row.get("voice_channel_id") or "")
        if not result.get("ok"):
            continue
        await db[COLLECTION].update_one({"id": row["id"], "state": "archived"}, {"$set": {
            "state": "deleted", "deleted_at": now.isoformat(), "updated_at": now.isoformat(), "discord_user_ids": []}})
        counts["deleted"] += 1
    return counts


async def _settings_owner(db, row: dict) -> dict | None:
    if row.get("season_id"):
        return await db.league_seasons.find_one({"id": row["season_id"]}, {"_id": 0, FIELD: 1})
    return await db.tournaments.find_one({"id": row.get("tournament_id")}, {"_id": 0, FIELD: 1})


# ---------------------------------------------------------------- Der Job

async def _tournaments(db) -> list[tuple[dict, dict]]:
    """Laufende Staffeln der eingeschalteten Seasons und eingeschaltete Online-Turniere - je mit ihrer Einstellung."""
    out: list[tuple[dict, dict]] = []
    projection = {"_id": 0, "id": 1, "event_mode": 1, "league_context": 1, "status": 1, FIELD: 1}
    seasons = await db.league_seasons.find({f"{FIELD}.enabled": True, "status": "active"}, {"_id": 0, "id": 1, FIELD: 1}).to_list(TOURNAMENT_LIMIT)
    by_season = {row["id"]: settings_of(row) for row in seasons if row.get("id")}
    if by_season:
        staffeln = await db.tournaments.find({"league_context.season_id": {"$in": sorted(by_season)}, "status": "live", "locked_at": None},
                                             projection).to_list(TOURNAMENT_LIMIT)
        out += [(row, by_season[row["league_context"]["season_id"]]) for row in staffeln]
    online = await db.tournaments.find({f"{FIELD}.enabled": True, "event_mode": "online", "status": "live"}, projection).to_list(TOURNAMENT_LIMIT)
    out += [(row, settings_of(row)) for row in online if is_online_tournament(row)]
    return [(row, settings) for row, settings in out if settings["enabled"] and settings["category_id"]]


async def sweep(db, *, now: datetime | None = None) -> dict:
    """Der Job (Scheduler „match_rooms“, alle 5 Minuten auf genau einem Server): Räume anlegen, archivieren und löschen."""
    current = now or now_utc()
    counts = {"opened": 0, "joined": 0, "archived": 0, "deleted": 0}
    discord_view = await _discord(db)
    if discord_view is None:
        return counts
    tries = 0
    for tournament, settings in await _tournaments(db):
        if counts["opened"] >= MAX_CREATE_PER_RUN or tries >= MAX_TRIES_PER_RUN:
            break
        matches = await db.matches_v2.find({"tournament_id": tournament["id"], "status": {"$in": list(OPEN)}, "is_preview": {"$ne": True}},
                                           {"_id": 0}).to_list(MATCH_LIMIT)
        known = {row["match_id"]: row for row in await db[COLLECTION].find(
            {"tournament_id": tournament["id"]}, {"_id": 0, "match_id": 1, "state": 1}).to_list(MATCH_LIMIT + 10)}
        for match in matches:
            if counts["opened"] >= MAX_CREATE_PER_RUN or tries >= MAX_TRIES_PER_RUN:
                break
            if (known.get(match["id"]) or {}).get("state") not in (None, "failed", "creating") or not due(match, settings, current):
                continue
            try:
                outcome = await open_room(db, match, tournament, settings, discord_view, current)
            except Exception:  # noqa: BLE001 - ein Spiel hält die anderen nicht auf
                logger.warning("[match_rooms] Spiel %s ohne Raum", log_safe(match.get("id")), exc_info=True)
                tries += 1
                continue
            tries += 1 if outcome else 0
            counts["opened"] += 1 if outcome == "opened" else 0
    counts["joined"] = await add_late_members(db, discord_view)
    closed = await close_rooms(db, current, discord_view)
    counts.update(closed)
    return counts


# ---------------------------------------------------------------- Für die Verwaltung

async def overview(db, *, season_id: str | None = None, tournament_id: str | None = None) -> dict:
    """Wie viele Räume offen, archiviert oder gescheitert sind - und warum zuletzt einer scheiterte."""
    query = {"season_id": season_id} if season_id else {"tournament_id": tournament_id}
    rows = await db[COLLECTION].find(query, {"_id": 0, "state": 1, "reason": 1, "updated_at": 1, "opened_at": 1}).to_list(2000)
    counts = {state: 0 for state in ("open", "archived", "deleted", "failed", "given_up")}
    for row in rows:
        if row.get("state") in counts:
            counts[row["state"]] += 1
    # Nur ein Fehler, der jünger ist als der letzte gelungene Raum - sonst läuft es längst wieder.
    last_open = max((str(row.get("opened_at") or "") for row in rows), default="")
    failed = sorted((row for row in rows if row.get("state") in ("failed", "given_up") and row.get("reason")
                     and str(row.get("updated_at") or "") > last_open), key=lambda row: str(row.get("updated_at") or ""))
    reason = failed[-1].get("reason") if failed else None
    return {"counts": counts, "problem": REASON_TEXTS.get(reason or "", "Discord hat den Raum abgelehnt.") if reason else None}
