"""Meldungen mit Zusammenhang (#1403): wer gemeldet hat, wen es betrifft, wo es war, die gemeldete Nachricht mit zwei
Zeilen davor und danach aus demselben Chat und die bisherige Geschichte der Person.

Die Liste (``GET /api/moderation/reports``, ``with_names``) trägt Namen, Ort und die gemeldete Nachricht. Den
Zusammenhang - die Nachrichten der anderen rund um die Meldung und die Geschichte der Person - holt die Moderation je
Meldung (``GET /api/moderation/reports/{id}/context``, ``build``); jeder Abruf steht im Protokoll.

Woher eine Meldung kommt:

- **Direktnachricht** (Website und App): ``message_id`` zeigt auf ``direct_messages``.
- **Team- und Turnier-Chat** (App): die App schickt keine ``message_id``, sondern hängt die Nachricht an den Text an
  (``mobile/src/lib/moderation.ts``, ``reportPayload``): „Gemeldete Nachricht (<Kennung>): „…““. Hier wird die Kennung
  herausgelesen, die Nachricht in den Chats gesucht und der Anhang aus dem Text genommen - die Kennung sieht niemand.
- **Profil**: ohne Nachricht.

Gelöschte oder anonymisierte Konten heißen „Gelöschtes Konto“, gelöschte Nachrichten „Nachricht gelöscht“.
"""
from __future__ import annotations

import re

from services.chat_attachments import chat_message_preview

GONE_ACCOUNT = "Gelöschtes Konto"
CONTEXT_LINES = 2
EXCERPT_MAX = 300
# Was die Datenauskunft beim Löschen in Nachrichten schreibt (routes/dsgvo_routes.py).
ERASED_TEXT = "[Nachricht gelöscht]"
GROUP_COLLECTIONS = {"team": "team_chat_messages", "tournament": "tournament_chat_messages", "match": "match_chat_messages"}
PLACE_LABELS = {"direct": "Direktnachricht", "team": "Team-Chat", "tournament": "Turnier-Chat", "match": "Match-Chat", "profile": "Profil"}
# Der Anhang der App (siehe oben) - mit Text oder nur mit Kennung.
_QUOTED = re.compile(r"\s*Gemeldete Nachricht \(([^()\s]+)\): „(.*)“\s*$", re.S)
_BARE = re.compile(r"\s*Gemeldete Nachricht: (\S+)\s*$")
USER_FIELDS = {"_id": 0, "id": 1, "username": 1, "display_name": 1, "anonymized_at": 1, "is_deleted": 1}
# Dazu Rolle und Bereiche - nur, um zu wissen, ob die Person nur der Superadmin verwarnt (#1350); beides geht nicht hinaus.
USER_FIELDS_WITH_ROLE = {"_id": 0, "id": 1, "username": 1, "display_name": 1, "anonymized_at": 1, "is_deleted": 1, "role": 1, "areas": 1}


def split_details(details: str | None) -> tuple[str, str | None, str | None]:
    """Text der Meldung ohne den Anhang der App - dazu die Kennung der gemeldeten Nachricht und ihr zitierter Text."""
    text = str(details or "")
    match = _QUOTED.search(text)
    if match:
        return text[:match.start()].rstrip(), match.group(1), match.group(2).strip() or None
    match = _BARE.search(text)
    if match:
        return text[:match.start()].rstrip(), match.group(1), None
    return text, None, None


def is_gone(user: dict | None) -> bool:
    return not user or bool(user.get("anonymized_at")) or bool(user.get("is_deleted"))


def person_view(user: dict | None) -> dict:
    """Name statt Kennung; ein gelöschtes oder anonymisiertes Konto ohne Namen und ohne Weg zur Akte."""
    if is_gone(user):
        return {"id": None, "username": None, "display_name": None, "name": GONE_ACCOUNT, "deleted": True}
    return {"id": user["id"], "username": user.get("username"), "display_name": user.get("display_name"),
            "name": user.get("display_name") or user.get("username") or GONE_ACCOUNT, "deleted": False}


def message_text(message: dict | None) -> tuple[str | None, bool]:
    """Der Text einer Nachricht für die Moderation - oder ``(None, True)``, wenn sie gelöscht ist."""
    if not message or message.get("deleted_at"):
        return None, True
    if (message.get("message") or "").strip() == ERASED_TEXT:
        return None, True
    return chat_message_preview(message, EXCERPT_MAX) or None, False


def _author_id(message: dict) -> str | None:
    return message.get("sender_id") or message.get("user_id")


def _author_erased(message: dict) -> bool:
    return bool(message.get("sender_anonymized") or message.get("author_anonymized"))


async def find_group_message(db, message_id: str | None) -> tuple[str | None, dict | None]:
    """Eine Nachricht aus Team-, Turnier- oder Match-Chat - mit der Art des Chats."""
    if not message_id:
        return None, None
    for kind, collection in GROUP_COLLECTIONS.items():
        found = await db[collection].find_one({"id": message_id}, {"_id": 0})
        if found:
            return kind, found
    return None, None


async def reported_message(db, report: dict) -> tuple[str, dict | None, str | None]:
    """Art des Orts, die gemeldete Nachricht (falls noch da) und - aus dem Text der App - ihr zitierter Wortlaut."""
    if report.get("message_id"):
        found = await db.direct_messages.find_one({"id": report["message_id"]}, {"_id": 0})
        return "direct", found, None
    _details, group_id, quoted = split_details(report.get("details"))
    if group_id:
        kind, found = await find_group_message(db, group_id)
        # Nicht mehr zu finden: der Ort bleibt ein Chat, der Wortlaut aus der Meldung steht trotzdem da.
        return kind or "chat", found, quoted
    return "profile", None, None


async def place_name(db, kind: str, message: dict | None) -> str | None:
    """Teamname, Turniername oder „Lions Rocket gegen Die Flipper“ - nie eine Kennung."""
    if not message:
        return None
    if kind == "team" and message.get("team_id"):
        team = await db.teams.find_one({"id": message["team_id"]}, {"_id": 0, "name": 1}) \
            or await db.dissolved_teams.find_one({"id": message["team_id"]}, {"_id": 0, "name": 1})
        return (team or {}).get("name") or None
    if kind == "tournament" and message.get("tournament_id"):
        tournament = await db.tournaments.find_one({"id": message["tournament_id"]}, {"_id": 0, "title": 1, "name": 1}) or {}
        return tournament.get("title") or tournament.get("name") or None
    if kind == "match" and message.get("match_id"):
        from services.competition_read import find_match_source
        from services.match_audience import registrations_for_match
        from services.match_notifications import match_title

        source = await find_match_source(db, message["match_id"])
        if not source:
            return None
        registrations = await registrations_for_match(db, source.match)
        return match_title(source.match, {reg["id"]: reg for reg in registrations if reg.get("id")})
    return None


def place_view(kind: str, name: str | None) -> dict:
    label = PLACE_LABELS.get(kind, "Chat")
    return {"kind": kind if kind in PLACE_LABELS else "chat", "label": label, "name": name}


def _chat_filter(kind: str, message: dict) -> dict | None:
    """Dieselbe Unterhaltung: bei Direktnachrichten dieselben zwei Personen, sonst derselbe Chat."""
    if kind == "direct":
        a, b = message.get("sender_id"), message.get("recipient_id")
        if not a or not b:
            return None
        return {"$or": [{"sender_id": a, "recipient_id": b}, {"sender_id": b, "recipient_id": a}]}
    field = {"team": "team_id", "tournament": "tournament_id", "match": "match_id"}.get(kind)
    if not field or not message.get(field):
        return None
    return {field: message[field]}


async def surrounding(db, kind: str, message: dict, lines: int = CONTEXT_LINES) -> tuple[list[dict], list[dict]]:
    """Genau ``lines`` Nachrichten davor und danach aus demselben Chat - nach Zeit, bei gleicher Zeit nach Kennung."""
    chat = _chat_filter(kind, message)
    collection = "direct_messages" if kind == "direct" else GROUP_COLLECTIONS.get(kind)
    if chat is None or not collection:
        return [], []
    moment, own_id = message.get("created_at") or "", message.get("id") or ""
    earlier = {"$and": [chat, {"$or": [{"created_at": {"$lt": moment}}, {"created_at": moment, "id": {"$lt": own_id}}]}]}
    later = {"$and": [chat, {"$or": [{"created_at": {"$gt": moment}}, {"created_at": moment, "id": {"$gt": own_id}}]}]}
    before = await db[collection].find(earlier, {"_id": 0}).sort([("created_at", -1), ("id", -1)]).to_list(lines)
    after = await db[collection].find(later, {"_id": 0}).sort([("created_at", 1), ("id", 1)]).to_list(lines)
    return list(reversed(before)), after


def line_view(message: dict, users: dict[str, dict], target_id: str | None, *, reported: bool = False) -> dict:
    author_id = _author_id(message)
    author = None if _author_erased(message) else users.get(author_id)
    text, deleted = message_text(message)
    return {
        "author": person_view(author)["name"], "author_deleted": is_gone(author),
        "is_target": bool(author_id and author_id == target_id), "text": text, "deleted": deleted,
        "created_at": message.get("created_at"), "reported": reported,
    }


async def history_view(db, user_id: str | None, report_id: str) -> dict | None:
    """Die bisherige Geschichte der Person in Kürze: Treffer, laufende Maßnahme, frühere Maßnahmen und Meldungen."""
    if not user_id:
        return None
    from services import moderation_standing

    settings = await moderation_standing.load_settings(db)
    strikes = await moderation_standing.active_strikes(db, user_id, settings)
    active = await moderation_standing.active_sanction(db, user_id)
    sanctions = await db.moderation_sanctions.find({"user_id": user_id}, {"_id": 0}).sort("created_at", -1).to_list(5)
    reports = await db.user_reports.find(
        {"target_user_id": user_id, "id": {"$ne": report_id}},
        {"_id": 0, "id": 1, "category": 1, "status": 1, "created_at": 1},
    ).sort("created_at", -1).to_list(5)
    return {
        "active_strike_count": len(strikes), "strike_ttl_months": settings["strike_ttl_months"],
        "active": {"label": moderation_standing.ACTION_LABELS.get(active["action"], ""), "chat_blocked_until": active.get("chat_blocked_until"),
                   "open_until_decision": bool(active.get("open_until_decision"))} if active else None,
        "sanctions": [{"id": row["id"], "label": moderation_standing.ACTION_LABELS.get(row.get("action"), ""), "status": row.get("status"),
                       "automatic": bool(row.get("automatic")), "reason": row.get("reason"), "created_at": row.get("created_at")} for row in sanctions],
        "sanction_count": await db.moderation_sanctions.count_documents({"user_id": user_id}),
        "reports": reports,
        "report_count": await db.user_reports.count_documents({"target_user_id": user_id, "id": {"$ne": report_id}}),
    }


async def with_names(db, reports: list[dict]) -> list[dict]:
    """Für die Liste: Namen statt Kennungen (#2122), Ort, die gemeldete Nachricht und ob die Person nur der Superadmin
    verwarnt (#1350). Der Text der Meldung steht ohne den Anhang der App da."""
    from services.permissions import ban_protected_ids

    user_ids = {report.get(key) for report in reports for key in ("target_user_id", "reporter_id")} - {None}
    found = await db.users.find({"id": {"$in": sorted(user_ids)}}, USER_FIELDS_WITH_ROLE).to_list(len(user_ids) or 1)
    protected = await ban_protected_ids([user for user in found if not is_gone(user)], db)
    users = {user["id"]: user for user in found}
    direct_ids = sorted({report["message_id"] for report in reports if report.get("message_id")})
    direct = {row["id"]: row for row in await db.direct_messages.find({"id": {"$in": direct_ids}}, {"_id": 0}).to_list(len(direct_ids) or 1)}
    parsed = {report["id"]: split_details(report.get("details")) for report in reports}
    group_ids = sorted({group_id for _details, group_id, _quoted in parsed.values() if group_id})
    groups: dict[str, tuple[str, dict]] = {}
    for kind, collection in GROUP_COLLECTIONS.items():
        for row in await db[collection].find({"id": {"$in": group_ids}}, {"_id": 0}).to_list(len(group_ids) or 1):
            groups[row["id"]] = (kind, row)
    names: dict[tuple, str | None] = {}
    for report in reports:
        details, group_id, quoted = parsed[report["id"]]
        report["details"] = details
        if report.get("message_id"):
            kind, message = "direct", direct.get(report["message_id"])
        elif group_id:
            kind, message = groups.get(group_id, ("chat", None))
        else:
            kind, message = "profile", None
        if message:
            text, deleted = message_text(message)
        else:
            text, deleted = quoted, kind != "profile" and not quoted
        chat_key = (kind, message.get("team_id") or message.get("tournament_id") or message.get("match_id")) if message and kind != "direct" else None
        if chat_key and chat_key not in names:
            names[chat_key] = await place_name(db, kind, message)
        report["place"] = place_view(kind, names.get(chat_key) if chat_key else None)
        report["message_excerpt"] = text
        report["message_deleted"] = deleted
        report["target_user"] = person_view(users.get(report.get("target_user_id")))
        report["reporter"] = person_view(users.get(report.get("reporter_id")))
        report["target_protected"] = report.get("target_user_id") in protected
    return reports


async def build(db, report: dict) -> dict:
    """Alles für die Entscheidung über eine Meldung - nur für die Moderation."""
    kind, message, quoted = await reported_message(db, report)
    target_id = report.get("target_user_id")
    before, after = await surrounding(db, kind, message) if message else ([], [])
    author_ids = {_author_id(row) for row in [*before, *([message] if message else []), *after]} | {target_id}
    author_ids.discard(None)
    users = {row["id"]: row for row in await db.users.find({"id": {"$in": sorted(author_ids)}}, USER_FIELDS).to_list(len(author_ids) or 1)}
    lines = [line_view(row, users, target_id) for row in before]
    if message:
        lines.append(line_view(message, users, target_id, reported=True))
    elif kind != "profile":
        # Die Nachricht ist nicht mehr da: der Wortlaut aus der Meldung, sonst „gelöscht“.
        target = users.get(target_id)
        lines.append({"author": person_view(target)["name"], "author_deleted": is_gone(target), "is_target": True,
                      "text": quoted, "deleted": not quoted, "created_at": None, "reported": True})
    lines.extend(line_view(row, users, target_id) for row in after)
    target = users.get(target_id)
    return {
        "report_id": report["id"],
        "place": place_view(kind, await place_name(db, kind, message)),
        "lines": lines,
        "history": await history_view(db, None if is_gone(target) else target_id, report["id"]),
    }
