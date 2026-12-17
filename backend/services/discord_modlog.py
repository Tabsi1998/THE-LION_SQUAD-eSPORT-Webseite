"""Moderations-Protokoll je Server (#2254): der Webseiten-Bot meldet, was auf einem Server passiert - statt MEE6.

**Wohin:** je Server ein eigener Kanal (``modlog.channel_id`` im Server-Verzeichnis, Hauptserver wie Unterserver).
Ohne Kanal schreibt der Bot nichts. Jede Art lässt sich einzeln abschalten (``modlog.off``); neue Arten sind an.

**Was:** Beitritt (mit Kontoalter, Hinweis bei neuen Konten) und Austritt, Bann, Entbann, Kick, Timeout, Rollen
vergeben und entfernen, Nickname, Kanäle und Rollen angelegt, geändert oder gelöscht, Einladungen, gelöschte und
bearbeitete Nachrichten. Der Bot hat kein Message-Content-Intent: bei Nachrichten stehen nur Autor (wenn bekannt),
Kanal und Zeit da, **nie der Inhalt**. Kompakte Einbettungen mit einer Farbe je Art; niemand wird gepingt.

**Wer:** kommt aus dem Discord-Audit-Log (Ereignis ``on_audit_log_entry_create``). Dafür braucht der Bot das Recht
„Audit-Log anzeigen“ - ohne kommen Bann, Kick, Timeout, Rollen, Kanäle und Einladungen gar nicht an; die
Gesundheitsprüfung des Servers nennt das. Beitritt, Austritt und Nachrichten kommen aus den Gateway-Ereignissen.

**Personen-Akte:** Bann, Entbann, Kick und Timeout (``MEASURES``) eines verknüpften Kontos stehen zusätzlich in
``discord_moderation_log`` und erscheinen in der Moderation unter Personen - unabhängig davon, ob der Kanal oder die Art
eingeschaltet ist. Gespeichert wird nur das Nötige: Konto, Server, Art, Grund, Ende eines Timeouts, wer es war (Name am
Server, Konto nur wenn verknüpft), Zeitpunkt. **Frist:** zwei Jahre nach der Maßnahme (Entscheidung des Obmanns vom
07.12.2026), auch nach einer Kontolöschung; dann löscht MongoDB den Eintrag selbst (TTL auf ``expires_at``).

Die reine Logik (Arten, Einstellungen, Einbettungen, Übersetzen der Discord-Objekte) kommt ohne Discord-Bibliothek
aus; die Discord-Objekte werden nur über ``getattr`` gelesen und lassen sich im Test nachbauen.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from models import new_id, now_utc

logger = logging.getLogger("tls.discord.modlog")

COLLECTION = "discord_moderation_log"
RETENTION_DAYS = 730          # zwei Jahre (Entscheidung 07.12.2026)
NEW_ACCOUNT_DAYS = 7          # jünger als eine Woche: Hinweis „neues Konto“
FIELD = "modlog"

# Art → Bezeichnung im Admin, Farbe der Einbettung. Reihenfolge = Reihenfolge der Schalter.
EVENTS: tuple[tuple[str, str, int], ...] = (
    ("member_join", "Beitritt", 0x3BA55D),
    ("member_leave", "Austritt", 0x747F8D),
    ("ban", "Bann", 0xED4245),
    ("unban", "Entbann", 0x1ABC9C),
    ("kick", "Kick", 0xE67E22),
    ("timeout", "Timeout", 0xF1C40F),
    ("member_roles", "Rollen vergeben und entfernt", 0x5865F2),
    ("nick", "Nickname", 0x9B59B6),
    ("channels", "Kanäle angelegt, geändert, gelöscht", 0x607D8B),
    ("server_roles", "Rollen angelegt, geändert, gelöscht", 0x34495E),
    ("invites", "Einladungen", 0x00B0F4),
    ("message_delete", "Gelöschte Nachrichten", 0xC0392B),
    ("message_edit", "Bearbeitete Nachrichten", 0xD4AC0D),
)
KEYS = tuple(key for key, _, _ in EVENTS)
LABELS = {key: label for key, label, _ in EVENTS}
COLORS = {key: color for key, _, color in EVENTS}
# Was in die Personen-Akte kommt.
MEASURES = {"ban", "unban", "kick", "timeout"}
MEASURE_LABELS = {"ban": "Bann", "unban": "Entbann", "kick": "Kick", "timeout": "Timeout",
                  "timeout_lifted": "Timeout aufgehoben"}


class ModlogError(ValueError):
    """Eine Einstellung, die so nicht geht - der Text geht an den Admin."""


# ------------------------------------------------------------------ Einstellungen je Server


def config(row: dict | None) -> dict:
    """Kanal und abgeschaltete Arten eines Servers - für Admin und Bot in derselben Form."""
    raw = (row or {}).get(FIELD) if isinstance((row or {}).get(FIELD), dict) else {}
    off = [key for key in raw.get("off") or [] if key in KEYS]
    return {"channel_id": str(raw.get("channel_id") or "") or None, "off": off,
            "events": [{"key": key, "label": label, "on": key not in off} for key, label, _ in EVENTS]}


def wants(row: dict | None, kind: str) -> str | None:
    """Der Kanal, in den diese Art auf diesem Server soll - oder None (kein Kanal, Art aus, Server aus/verlassen)."""
    if not row or not row.get("enabled") or row.get("left_at"):
        return None
    cfg = config(row)
    return cfg["channel_id"] if cfg["channel_id"] and kind in KEYS and kind not in cfg["off"] else None


def checked_patch(row: dict, incoming) -> dict:
    """``{"channel_id": "…", "events": {"ban": false}}`` prüfen - zurück kommt das neue ``modlog`` des Servers."""
    from discord_service import channel_id_valid

    if not isinstance(incoming, dict) or set(incoming) - {"channel_id", "events"}:
        raise ModlogError("Das Protokoll kommt als Kanal und Arten (an/aus).")
    current = config(row)
    channel_id = current["channel_id"] or ""
    if "channel_id" in incoming:
        channel_id = str(incoming.get("channel_id") or "").strip()
        if channel_id and not channel_id_valid(channel_id):
            raise ModlogError("Eine Kanal-ID ist eine Zahl mit 17 bis 20 Stellen "
                              "(Rechtsklick auf den Kanal → „Kanal-ID kopieren“).")
    off = set(current["off"])
    events = incoming.get("events", {})
    if not isinstance(events, dict):
        raise ModlogError("Die Arten kommen als Art → an/aus.")
    for key, on in events.items():
        if key not in KEYS:
            raise ModlogError(f"Diese Art kennt das Protokoll nicht: {key}")
        (off.discard if bool(on) else off.add)(key)
    return {"channel_id": channel_id or None, "off": [key for key in KEYS if key in off]}


# ------------------------------------------------------------------ Discord-Objekte → Ereignis


def _id(obj) -> str:
    value = getattr(obj, "id", None)
    return str(value) if value else ""


def _name(obj) -> str:
    return str(getattr(obj, "display_name", None) or getattr(obj, "name", None) or "")[:100]


def _person(obj) -> dict | None:
    if obj is None or not _id(obj):
        return None
    return {"id": _id(obj), "name": _name(obj), "bot": bool(getattr(obj, "bot", False))}


def _aware(moment) -> datetime | None:
    if not isinstance(moment, datetime):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def from_join(member, *, now: datetime | None = None) -> dict:
    """Beitritt mit Kontoalter in Tagen; ``new_account`` bei Konten jünger als eine Woche."""
    now = now or now_utc()
    created = _aware(getattr(member, "created_at", None))
    age_days = max(0, (now - created).days) if created else None
    return {"kind": "member_join", "target": _person(member),
            "account_created_at": created.isoformat() if created else None,
            "account_age_days": age_days, "new_account": age_days is not None and age_days < NEW_ACCOUNT_DAYS}


def from_leave(member) -> dict:
    return {"kind": "member_leave", "target": _person(member)}


def _action(entry) -> str:
    action = getattr(entry, "action", None)
    return str(getattr(action, "name", None) or action or "")


def _diff(entry, side: str, attr: str):
    changes = getattr(entry, "changes", None)
    return getattr(getattr(changes, side, None), attr, None) if changes is not None else None


def _role_names(roles) -> list[str]:
    return [str(getattr(role, "name", None) or getattr(role, "id", "")) for role in roles or []][:20]


def from_audit(entry) -> dict | None:
    """Ein Eintrag im Audit-Log → Ereignis fürs Protokoll, oder None, wenn das Protokoll ihn nicht führt."""
    action = _action(entry)
    reason = str(getattr(entry, "reason", None) or "")[:300] or None
    actor = _person(getattr(entry, "user", None))
    if actor is None and getattr(entry, "user_id", None):
        actor = {"id": str(entry.user_id), "name": "", "bot": False}   # nicht im Speicher des Bots: nur die Kennung
    base = {"actor": actor, "reason": reason}
    target = getattr(entry, "target", None)
    if action in ("ban", "unban", "kick"):
        return {**base, "kind": action, "target": _person(target)}
    if action == "member_update":
        before_until, after_until = _diff(entry, "before", "timed_out_until"), _diff(entry, "after", "timed_out_until")
        if before_until != after_until and (before_until is not None or after_until is not None):
            until = _aware(after_until)
            return {**base, "kind": "timeout", "target": _person(target),
                    "until": until.isoformat() if until else None, "lifted": until is None}
        before_nick, after_nick = _diff(entry, "before", "nick"), _diff(entry, "after", "nick")
        if before_nick != after_nick:
            return {**base, "kind": "nick", "target": _person(target),
                    "before": before_nick or None, "after": after_nick or None}
        return None
    if action == "member_role_update":
        removed, added = _role_names(_diff(entry, "before", "roles")), _role_names(_diff(entry, "after", "roles"))
        if not removed and not added:
            return None
        return {**base, "kind": "member_roles", "target": _person(target), "added": added, "removed": removed}
    for prefix, kind in (("channel_", "channels"), ("role_", "server_roles"), ("invite_", "invites")):
        if action in (f"{prefix}create", f"{prefix}update", f"{prefix}delete"):
            step = action[len(prefix):]
            if kind == "invites":
                code = _diff(entry, "after", "code") or _diff(entry, "before", "code") or getattr(target, "code", None)
                return {**base, "kind": kind, "step": step, "name": str(code or "")[:50] or None}
            name = getattr(target, "name", None) or _diff(entry, "after", "name") or _diff(entry, "before", "name")
            return {**base, "kind": kind, "step": step, "name": str(name or "")[:100] or None,
                    "object_id": _id(target) or None}
    return None


def _message_author(cached, data: dict | None) -> dict | None:
    author = getattr(cached, "author", None) if cached is not None else None
    if author is not None:
        return _person(author)
    raw = (data or {}).get("author") if isinstance(data, dict) else None
    if isinstance(raw, dict) and raw.get("id"):
        name = str(raw.get("global_name") or raw.get("username") or "")[:100]
        return {"id": str(raw["id"]), "name": name, "bot": bool(raw.get("bot"))}
    return None


def from_raw_delete(payload) -> dict:
    """Gelöschte Nachricht: Kanal, Zeit und - wenn der Bot sie noch im Speicher hat - der Autor. Nie der Inhalt."""
    return {"kind": "message_delete", "channel_id": str(getattr(payload, "channel_id", "") or "") or None,
            "message_id": str(getattr(payload, "message_id", "") or "") or None,
            "target": _message_author(getattr(payload, "cached_message", None), None)}


def from_raw_edit(payload) -> dict | None:
    """Bearbeitete Nachricht - nur echte Bearbeitungen (Discord meldet auch nachgeladene Link-Vorschauen)."""
    data = getattr(payload, "data", None) or {}
    if isinstance(data, dict) and not data.get("edited_timestamp"):
        return None
    return {"kind": "message_edit", "channel_id": str(getattr(payload, "channel_id", "") or "") or None,
            "message_id": str(getattr(payload, "message_id", "") or "") or None,
            "target": _message_author(getattr(payload, "cached_message", None), data)}


# ------------------------------------------------------------------ Einbettung


STEP_WORDS = {"create": "angelegt", "update": "geändert", "delete": "gelöscht"}


def _who(person: dict | None) -> str:
    if not person:
        return "unbekannt"
    name = person.get("name") or "ohne Namen"
    return f"<@{person['id']}> ({name})"


def _stamp(iso: str | None) -> str:
    moment = _aware(datetime.fromisoformat(iso)) if iso else None
    return f"<t:{int(moment.timestamp())}:f>" if moment else "–"


def embed(event: dict) -> dict:
    """Kompakte Einbettung: Titel = Art, Zeilen = wer, durch wen, Grund. Erwähnungen pingen nicht (``send_embed``)."""
    kind = event["kind"]
    title = LABELS.get(kind, kind)
    lines: list[str] = []
    target = event.get("target")
    if kind == "member_join":
        age = event.get("account_age_days")
        lines.append(f"**Mitglied:** {_who(target)}")
        if age is not None:
            days = f"{age} Tag{'' if age == 1 else 'en'}"
            lines.append(f"**Konto erstellt:** {_stamp(event.get('account_created_at'))} (vor {days})")
        if event.get("new_account"):
            lines.append("⚠️ **Neues Konto** – jünger als eine Woche.")
    elif kind in ("member_leave", "ban", "unban", "kick"):
        lines.append(f"**Mitglied:** {_who(target)}")
    elif kind == "timeout":
        title = "Timeout aufgehoben" if event.get("lifted") else "Timeout"
        lines.append(f"**Mitglied:** {_who(target)}")
        if not event.get("lifted"):
            lines.append(f"**Bis:** {_stamp(event.get('until'))}")
    elif kind == "member_roles":
        lines.append(f"**Mitglied:** {_who(target)}")
        if event.get("added"):
            lines.append("**Vergeben:** " + ", ".join(event["added"]))
        if event.get("removed"):
            lines.append("**Entfernt:** " + ", ".join(event["removed"]))
    elif kind == "nick":
        lines.append(f"**Mitglied:** {_who(target)}")
        lines.append(f"**Vorher:** {event.get('before') or '–'} · **Nachher:** {event.get('after') or '–'}")
    elif kind in ("channels", "server_roles", "invites"):
        noun = {"channels": "Kanal", "server_roles": "Rolle", "invites": "Einladung"}[kind]
        title = f"{noun} {STEP_WORDS.get(event.get('step'), '')}".strip()
        if kind == "channels" and event.get("object_id") and event.get("step") != "delete":
            lines.append(f"**Kanal:** <#{event['object_id']}> ({event.get('name') or '–'})")
        else:
            lines.append(f"**Name:** {event.get('name') or '–'}")
    elif kind in ("message_delete", "message_edit"):
        lines.append(f"**Autor:** {_who(target)}")
        if event.get("channel_id"):
            lines.append(f"**Kanal:** <#{event['channel_id']}>")
        lines.append("Inhalt wird nicht gelesen.")
    if event.get("actor"):
        lines.append(f"**Durch:** {_who(event['actor'])}")
    if event.get("reason"):
        lines.append(f"**Grund:** {event['reason']}")
    return {"title": title, "description": "\n".join(lines)[:4000], "color": COLORS.get(kind, 0x747F8D),
            "timestamp": now_utc().isoformat(), "compact": True}


# ------------------------------------------------------------------ Melden und in die Akte


def _skip(event: dict) -> bool:
    """Bots im Beitritt/Austritt und bei Nachrichten lassen wir weg - sonst füllt sich der Kanal mit Bot-Rauschen."""
    target = event.get("target") or {}
    quiet = ("member_join", "member_leave", "message_delete", "message_edit")
    return event["kind"] in quiet and bool(target.get("bot"))


async def record_measure(db, guild_id: str, event: dict, *, now: datetime | None = None) -> str | None:
    """Bann, Entbann, Kick oder Timeout eines verknüpften Kontos in die Akte (zwei Jahre). Zurück: die Konto-Kennung."""
    if event.get("kind") not in MEASURES or not (event.get("target") or {}).get("id"):
        return None
    from services.discord_runtime import linked_discord_ids

    links = await linked_discord_ids(db)
    user_id = links.get(event["target"]["id"])
    if not user_id:
        return None
    guild = await db.discord_guilds.find_one({"guild_id": str(guild_id)}, {"_id": 0, "name": 1}) or {}
    actor = event.get("actor") or {}
    moment = now or now_utc()
    kind = "timeout_lifted" if event["kind"] == "timeout" and event.get("lifted") else event["kind"]
    await db[COLLECTION].insert_one({
        "id": new_id(), "user_id": user_id, "guild_id": str(guild_id), "guild_name": str(guild.get("name") or "")[:100],
        "kind": kind, "reason": event.get("reason"), "until": event.get("until"),
        "actor_name": actor.get("name") or None, "actor_user_id": links.get(actor.get("id") or "") or None,
        "created_at": moment.isoformat(), "expires_at": moment + timedelta(days=RETENTION_DAYS),
    })
    return user_id


async def handle(db, guild_id: str, event: dict | None, send) -> dict:
    """Ein Ereignis eines Servers: in die Akte (Maßnahmen), dann - wenn eingestellt - in den Protokoll-Kanal.
    ``send(channel_id, embed)`` ist ``bot.send_embed``; ein Fehler hier hält den Bot nie auf."""
    if not event or _skip(event):
        return {"ok": False, "reason": "skipped"}
    fields = {"_id": 0, "enabled": 1, "left_at": 1, FIELD: 1}
    row = await db.discord_guilds.find_one({"guild_id": str(guild_id)}, fields)
    out: dict = {"ok": True}
    if row and row.get("enabled") and not row.get("left_at"):
        try:
            out["user_id"] = await record_measure(db, guild_id, event)
        except Exception as exc:  # noqa: BLE001 - die Meldung im Kanal soll trotzdem kommen
            logger.warning("[modlog] Akte nicht geschrieben type=%s", type(exc).__name__)
    channel_id = wants(row, event["kind"])
    if not channel_id:
        return {**out, "sent": False}
    result = await send(channel_id, embed(event))
    if not result.get("ok"):
        logger.info("[modlog] Meldung nicht gesendet reason=%s", result.get("reason"))
    return {**out, "sent": bool(result.get("ok"))}


def _entry_view(row: dict) -> dict:
    return {"id": row["id"], "kind": row["kind"], "label": MEASURE_LABELS.get(row["kind"], row["kind"]),
            "guild_name": row.get("guild_name") or "", "reason": row.get("reason"), "until": row.get("until"),
            "actor_name": row.get("actor_name"), "created_at": row.get("created_at")}


async def person_entries(db, user_id: str) -> list[dict]:
    """Für die Personen-Ansicht der Moderation: die Discord-Maßnahmen der letzten zwei Jahre, neueste zuerst."""
    rows = await db[COLLECTION].find({"user_id": user_id}, {"_id": 0}).sort("created_at", -1).to_list(200)
    return [_entry_view(row) for row in rows]


def export_row(row: dict) -> dict:
    """Für die Auskunft: was gegen die Person verhängt wurde - ohne wer es war (wie bei den Treffern der Website)."""
    return {key: row.get(key) for key in ("id", "kind", "guild_name", "reason", "until", "created_at")}
