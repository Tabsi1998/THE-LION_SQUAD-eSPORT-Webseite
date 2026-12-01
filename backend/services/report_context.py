"""Meldungen mit Zusammenhang (#1403): wer gemeldet hat, wen es betrifft, wo es war, die gemeldete Nachricht mit zwei
Zeilen davor und danach aus demselben Chat und die bisherige Geschichte der Person.

Die Liste (``GET /api/moderation/reports``, ``with_names``) trägt Namen, Ort und die gemeldete Nachricht. Den
Zusammenhang - die Nachrichten der anderen rund um die Meldung und die Geschichte der Person - holt die Moderation je
Meldung (``GET /api/moderation/reports/{id}/context``, ``build``); jeder Abruf steht im Protokoll.

Woher eine Meldung kommt:

- **Direktnachricht** (Website und App): ``message_id`` zeigt auf ``direct_messages``.
- **Team- und Turnier-Chat** (App): die App schickt keine ``message_id``, sondern hängt die Nachricht an den Text an
  (``mobile/src/lib/moderation.ts``, ``reportPayload``): „Gemeldete Nachricht (<Kennung>): „…““. Die Kennung ist eine
  Behauptung der meldenden Person. Beim Anlegen (``verified_group_message``) gilt sie nur, wenn es die Nachricht gibt,
  die gemeldete Person sie geschrieben hat und die meldende Person den Chat lesen darf (dieselbe Prüfung wie die Route
  des Chats, ``chat_attachments.can_read_chat``) - erst dann stehen ``message_id`` und ``message_kind`` an der Meldung.
  Altmeldungen mit nur dem Text werden beim Abruf des Zusammenhangs genauso geprüft; die Liste schaut bei ihnen gar
  nicht in die Chats. Was nicht passt, zeigt weder Ort noch Zusammenhang - der Wortlaut steht dann nur als Zitat aus
  der Meldung da („laut Meldung“), nie als Zeile der gemeldeten Person. Der Anhang samt Kennung verschwindet aus dem Text.
- **Profil**: ohne Nachricht.

Gelöschte oder anonymisierte Konten heißen „Gelöschtes Konto“, gelöschte Nachrichten „Nachricht gelöscht“.
"""
from __future__ import annotations


from services.chat_attachments import chat_message_preview
from services.private_fields import private_projection

GONE_ACCOUNT = "Gelöschtes Konto"
CONTEXT_LINES = 2
EXCERPT_MAX = 300
# Was die Datenauskunft beim Löschen in Nachrichten schreibt (routes/dsgvo_routes.py).
ERASED_TEXT = "[Nachricht gelöscht]"
GROUP_COLLECTIONS = {"team": "team_chat_messages", "tournament": "tournament_chat_messages", "match": "match_chat_messages"}
PLACE_LABELS = {"direct": "Direktnachricht", "team": "Team-Chat", "tournament": "Turnier-Chat", "match": "Match-Chat", "profile": "Profil"}
# Der Anhang der App (siehe oben) - mit Text oder nur mit Kennung.
# Ohne regulären Ausdruck gelesen: der Text kommt von außen, ein Muster mit führendem ``\s*`` wäre
# bei vielen Leerzeichen quadratisch langsam (CodeQL py/polynomial-redos).
_QUOTED_PREFIX = "Gemeldete Nachricht ("
_QUOTED_MIDDLE = "): „"
_QUOTED_END = "“"
_BARE_PREFIX = "Gemeldete Nachricht: "
USER_FIELDS = {"_id": 0, "id": 1, "username": 1, "display_name": 1, "anonymized_at": 1, "is_deleted": 1}
# Dazu Rolle und Bereiche - nur, um zu wissen, ob die Person nur der Superadmin verwarnt (#1350); beides geht nicht hinaus.
USER_FIELDS_WITH_ROLE = {"_id": 0, "id": 1, "username": 1, "display_name": 1, "anonymized_at": 1, "is_deleted": 1, "role": 1, "areas": 1}


def split_details(details: str | None) -> tuple[str, str | None, str | None]:
    """Text der Meldung ohne den Anhang der App - dazu die Kennung der gemeldeten Nachricht und ihr zitierter Text."""
    text = str(details or "")
    tail = text.rstrip()
    if tail.endswith(_QUOTED_END):
        start = tail.find(_QUOTED_PREFIX)
        while start != -1:
            rest = tail[start + len(_QUOTED_PREFIX):]
            close = rest.find(")")
            message_id = rest[:close] if close > 0 else ""
            if (message_id and "(" not in message_id and not any(ch.isspace() for ch in message_id)
                    and rest.startswith(_QUOTED_MIDDLE, close)
                    and len(rest) >= close + len(_QUOTED_MIDDLE) + len(_QUOTED_END)):
                quoted = rest[close + len(_QUOTED_MIDDLE):-len(_QUOTED_END)]
                return text[:start].rstrip(), message_id, quoted.strip() or None
            start = tail.find(_QUOTED_PREFIX, start + 1)
    start = tail.rfind(_BARE_PREFIX)
    if start != -1:
        message_id = tail[start + len(_BARE_PREFIX):]
        if message_id and not any(ch.isspace() for ch in message_id):
            return text[:start].rstrip(), message_id, None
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


async def real_target(db, target_id: str, details: str | None) -> str:
    """Die gemeldete Person, wenn die App mit einer Ersatzkennung aus dem Turnier-Chat meldet (#2700, Runde 5): Steht die
    gemeldete Nachricht im Text und hat diese Person sie geschrieben, gilt ihre Kennung - ob die meldende Person den Chat
    lesen darf, prüft danach ``verified_group_message``. Sonst bleibt es bei ``target_id``."""
    from services.profile_avatars import STAND_IN_PREFIX, stand_in_id

    if not str(target_id or "").startswith(STAND_IN_PREFIX):
        return target_id
    _details, message_id, _quoted = split_details(details)
    message = await db.tournament_chat_messages.find_one({"id": message_id}, {"_id": 0, "tournament_id": 1, "user_id": 1}) \
        if message_id else None
    author_id = (message or {}).get("user_id")
    if author_id and stand_in_id(f"tournament:{message.get('tournament_id')}", author_id) == target_id:
        return author_id
    return target_id


async def verified_group_message(db, message_id: str | None, *, target_id: str | None, reporter: dict | None, kind: str | None = None,
                                 check_reader: bool = True) -> tuple[str | None, dict | None]:
    """Die gemeldete Nachricht aus Team-, Turnier- oder Match-Chat - nur, wenn sie von der gemeldeten Person ist und (mit
    ``check_reader``) die meldende Person diesen Chat lesen darf. Sonst ``(None, None)``."""
    from services.chat_attachments import can_read_chat

    if kind in GROUP_COLLECTIONS:
        found = await db[GROUP_COLLECTIONS[kind]].find_one({"id": message_id}, {"_id": 0}) if message_id else None
    else:
        kind, found = await find_group_message(db, message_id)
    if not found or not target_id or _author_id(found) != target_id:
        return None, None
    if check_reader and not await can_read_chat(db, kind, found, reporter):
        return None, None
    return kind, found


async def reported_message(db, report: dict) -> tuple[str, dict | None, str | None]:
    """Art des Orts, die gemeldete Nachricht (falls noch da und geprüft) und - aus dem Text der App - ihr Wortlaut."""
    _details, parsed_id, quoted = split_details(report.get("details"))
    stored_kind = report.get("message_kind")
    if report.get("message_id") and stored_kind in (None, "direct"):
        # Direktnachricht: das Gespräch der beiden hat der Server beim Anlegen geprüft.
        found = await db.direct_messages.find_one({"id": report["message_id"]}, {"_id": 0})
        return "direct", found, None
    target_id = report.get("target_user_id")
    if report.get("message_id") and stored_kind in GROUP_COLLECTIONS:
        # Beim Anlegen geprüft (auch, dass die meldende Person den Chat lesen durfte). Ein späterer Austritt aus dem Team
        # nimmt der Moderation den Zusammenhang nicht - geprüft wird hier nur noch der Verfasser.
        _kind, found = await verified_group_message(db, report["message_id"], target_id=target_id, reporter=None, kind=stored_kind, check_reader=False)
        return stored_kind, found, None if found else quoted
    if parsed_id:
        # Altmeldung mit nur dem Text: alles prüfen, wie beim Anlegen.
        reporter = await db.users.find_one({"id": report["reporter_id"]}, private_projection()) if report.get("reporter_id") else None
        kind, found = await verified_group_message(db, parsed_id, target_id=target_id, reporter=reporter)
        return (kind if found else "chat"), found, None if found else quoted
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


async def _chat_names(db, messages: list[tuple[str, dict]]) -> dict[tuple[str, str], str | None]:
    """Teamnamen und Turniernamen für die Liste - gebündelt, je Art ihr eigenes Feld; beim Match-Chat das Turnier (das
    Spiel „A gegen B“ steht erst im Zusammenhang, ``place_name``)."""
    team_ids = sorted({m["team_id"] for kind, m in messages if kind == "team" and m.get("team_id")})
    tournament_ids = sorted({m["tournament_id"] for kind, m in messages if kind in ("tournament", "match") and m.get("tournament_id")})
    names: dict[tuple[str, str], str | None] = {}
    if team_ids:
        for row in await db.teams.find({"id": {"$in": team_ids}}, {"_id": 0, "id": 1, "name": 1}).to_list(len(team_ids)):
            names[("team_id", row["id"])] = row.get("name") or None
        missing = [team_id for team_id in team_ids if ("team_id", team_id) not in names]
        if missing:
            for row in await db.dissolved_teams.find({"id": {"$in": missing}}, {"_id": 0, "id": 1, "name": 1}).to_list(len(missing)):
                names[("team_id", row["id"])] = row.get("name") or None
    if tournament_ids:
        for row in await db.tournaments.find({"id": {"$in": tournament_ids}}, {"_id": 0, "id": 1, "title": 1, "name": 1}).to_list(len(tournament_ids)):
            names[("tournament_id", row["id"])] = row.get("title") or row.get("name") or None
    return names


# Welches Feld der Nachricht den Namen in der Liste trägt - je Art (Review #1403: nie über die Arten hinweg).
LIST_NAME_FIELD = {"team": "team_id", "tournament": "tournament_id", "match": "tournament_id"}


async def with_names(db, reports: list[dict]) -> list[dict]:
    """Für die Liste: Namen statt Kennungen (#2122), Ort, die gemeldete Nachricht und ob die Person nur der Superadmin
    verwarnt (#1350). Der Text der Meldung steht ohne den Anhang der App da; Kennungen der Nachrichten gehen nicht hinaus."""
    from services.permissions import ban_protected_ids

    user_ids = {report.get(key) for report in reports for key in ("target_user_id", "reporter_id")} - {None}
    found = await db.users.find({"id": {"$in": sorted(user_ids)}}, USER_FIELDS_WITH_ROLE).to_list(len(user_ids) or 1)
    protected = await ban_protected_ids([user for user in found if not is_gone(user)], db)
    users = {user["id"]: user for user in found}
    direct_ids = sorted({report["message_id"] for report in reports if report.get("message_id") and report.get("message_kind") in (None, "direct")})
    direct = {row["id"]: row for row in await db.direct_messages.find({"id": {"$in": direct_ids}}, {"_id": 0}).to_list(len(direct_ids) or 1)}
    # Nur beim Anlegen geprüfte Chat-Nachrichten (``message_kind``); Altmeldungen prüft erst der Zusammenhang.
    groups: dict[str, dict[str, dict]] = {}
    for kind, collection in GROUP_COLLECTIONS.items():
        ids = sorted({report["message_id"] for report in reports if report.get("message_id") and report.get("message_kind") == kind})
        if ids:
            groups[kind] = {row["id"]: row for row in await db[collection].find({"id": {"$in": ids}}, {"_id": 0}).to_list(len(ids))}
    resolved: dict[str, tuple[str, dict | None, str | None]] = {}
    for report in reports:
        details, parsed_id, quoted = split_details(report.get("details"))
        report["details"] = details
        stored_kind = report.get("message_kind")
        if report.get("message_id") and stored_kind in (None, "direct"):
            kind, message = "direct", direct.get(report["message_id"])
        elif report.get("message_id") and stored_kind in GROUP_COLLECTIONS:
            kind, message = stored_kind, groups.get(stored_kind, {}).get(report["message_id"])
            if message and _author_id(message) != report.get("target_user_id"):
                message = None
        elif parsed_id:
            kind, message = "chat", None
        else:
            kind, message = "profile", None
        resolved[report["id"]] = (kind, message, quoted)
    names = await _chat_names(db, [(kind, message) for kind, message, _quoted in resolved.values() if message and kind in GROUP_COLLECTIONS])
    for report in reports:
        kind, message, quoted = resolved[report["id"]]
        if message:
            text, deleted = message_text(message)
        else:
            # Eine geprüfte Nachricht, die es nicht mehr gibt, ist gelöscht; ein ungeprüfter Wortlaut bleibt ein Zitat.
            text, deleted = None, kind not in ("profile", "chat") and not quoted
        field = LIST_NAME_FIELD.get(kind)
        report["place"] = place_view(kind, names.get((field, message.get(field))) if message and field else None)
        report["message_excerpt"] = text
        report["message_deleted"] = deleted
        report["quoted_text"] = None if message else quoted
        report["target_user"] = person_view(users.get(report.get("target_user_id")))
        report["reporter"] = person_view(users.get(report.get("reporter_id")))
        report["target_protected"] = report.get("target_user_id") in protected
        report.pop("message_id", None)
        report.pop("message_kind", None)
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
    lines.extend(line_view(row, users, target_id) for row in after)
    target = users.get(target_id)
    return {
        "report_id": report["id"],
        "place": place_view(kind, await place_name(db, kind, message)),
        "lines": lines,
        # Ohne geprüfte Nachricht: der Wortlaut aus der Meldung - nur als Zitat, nie als Zeile der gemeldeten Person.
        "quoted_text": None if message else quoted,
        "message_missing": kind not in ("profile", "chat") and not message,
        "history": await history_view(db, None if is_gone(target) else target_id, report["id"]),
    }
