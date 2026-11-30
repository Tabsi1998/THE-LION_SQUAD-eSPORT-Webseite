"""Begleitpersonen mit Namen (#2615): wer bei einer Event-Anmeldung mitkommt, steht mit Namen in der Anmeldung.

**Daten**

Die Liste ``companions`` liegt in der Anmeldung selbst (``event_registrations``) - keine eigene Sammlung. So geht sie mit
der Anmeldung: beim Löschen des Events, in der Auskunft der anmeldenden Person und bei ihrer Kontolöschung. Je Eintrag:
``id``, ``name`` (Pflicht), ``email`` (freiwillig), ``user_id`` (nur, wenn die Begleitung selbst ihr Konto verknüpft hat),
``link_id`` (der aktuelle persönliche Link) und ``invited_at`` (wann die anmeldende Person die Mail ausgelöst hat).

Die Zahl ``companion_count`` bleibt: Plätze, Preis, Warteliste und die Mindestzahl (#2614) zählen weiter über sie. Steht
eine Liste in der Anmeldung, ist die Zahl immer ihre Länge - jeder Weg, der die Liste ändert, setzt beide in einem Zug.
Ohne Liste (Altbestand, Discord, App) gilt die Zahl allein wie bisher.

**Zugang**

Kein zweiter Mechanismus: Der persönliche Link ist ein Zugangslink (``access_links``) mit ``purpose: "companion"``, nur
``view``, nur für dieses Event. Er gilt, solange die Anmeldung läuft (angemeldet, eingecheckt oder Warteliste) und die
Begleitung mit genau diesem Link in der Liste steht - das prüft ``access_links.validate_access_link`` bei jedem Abruf.
Ein neuer Link oder das Entfernen der Begleitung beenden ihn ohne eigenen Schritt. Abmelden, Stornieren durch die Leitung
und die Absage des Events beenden ihn endgültig (``end_registration``): Kommt die Anmeldung zurück, braucht es einen neuen
Link. Der Link läuft außerdem sieben Tage nach dem Event ab. Hat die Begleitung ihr Konto verknüpft, gilt der Link nur
noch mit diesem Konto, und das Konto allein öffnet das Event auch ohne Link; die anmeldende Person und die Leitung können
die Verknüpfung lösen (``unlink``). Die Verwaltung sieht diese Links nicht unter den Speziallinks - sie stehen an der
Anmeldung.

**Abstimmen**

Je Abstimmung einstellbar (``voters``): nur Angemeldete oder auch Begleitpersonen - die aber nur mit eigenem, verknüpftem
Konto (Entscheidung Fabian, 29.11.2026). Über den Link allein sieht die Begleitung das Event, stimmt aber nicht ab: So
gibt es keine erfundenen Namen mit Stimmen und keine zweite Stimme eines Mitglieds über einen fremden Link. Ein Konto
stimmt je Event genau einmal (``event_polls``).

**Datenschutz**

Die Angaben sieht nur die Verwaltung und die anmeldende Person ihre eigenen - nie die öffentliche Teilnehmerliste, nie
die Begleitung selbst die der anderen. Im Protokoll stehen nur Kennungen und Zahlen, nie Name oder Mail-Adresse.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from models import new_id, now_utc
from services.access_links import COMPANION_PURPOSE, access_path, hash_access_token, new_access_token

logger = logging.getLogger("tls.events.companions")

NAME_MAX = 80
EMAIL_MAX = 320
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
VOTER_KIND = "companion"
# Solange die Anmeldung in einem dieser Stände ist, gilt der Link der Begleitung.
LIVE_STATUSES = ("registered", "checked_in", "waitlist")
ANONYMOUS_NAME = "Begleitung"
INVITE_COOLDOWN = timedelta(minutes=10)
# Höchstens so viele Mails an dieselbe Begleitung - auch mit wechselnden Adressen (#2615, Review 1).
INVITE_MAX = 5
# Der Link läuft so lange nach dem Event ab.
LINK_GRACE = timedelta(days=7)
LINK_CLOSED_EVENT_STATUSES = ("cancelled", "archived", "completed", "results_published")

NAMED_ONLY = ("Deine Begleitpersonen stehen mit Namen in der Anmeldung – ändere sie bitte dort, "
              "die Zahl allein lässt sich nicht mehr ändern.")
NAMED_ONLY_LEAD = "Diese Anmeldung führt die Begleitpersonen mit Namen – entferne sie bitte einzeln."
COUNT_MISMATCH = "Die Zahl der Begleitpersonen passt nicht zu den Namen."


class CompanionError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


# ---------------------------------------------------------------- Lesen

def is_named(registration: dict | None) -> bool:
    """Führt die Anmeldung Begleitpersonen mit Namen? Ohne Liste ist es Altbestand: nur die Zahl."""
    return isinstance((registration or {}).get("companions"), list)


def companions_of(registration: dict | None) -> list[dict]:
    raw = (registration or {}).get("companions")
    return [item for item in raw if isinstance(item, dict) and item.get("id")] if isinstance(raw, list) else []


def voter_key(companion_id: str) -> str:
    return f"{VOTER_KIND}:{companion_id}"


def owner_view(companion: dict) -> dict:
    """Wie die anmeldende Person ihre Begleitung sieht: Name, Mail, ob ein Link besteht und ob das Konto verknüpft ist."""
    return {
        "id": companion.get("id"), "name": companion.get("name") or ANONYMOUS_NAME, "email": companion.get("email"),
        "has_link": bool(companion.get("link_id")), "account_linked": bool(companion.get("user_id")),
        "invited_at": companion.get("invited_at"),
    }


def staff_view(companion: dict) -> dict:
    """Für die Verwaltung: dazu die Kennung des verknüpften Kontos."""
    return {**owner_view(companion), "user_id": companion.get("user_id")}


def names(registration: dict) -> list[dict]:
    """Für Einlass und Teilnehmerliste der Leitung: nur Kennung und Name."""
    return [{"id": item["id"], "name": item.get("name") or ANONYMOUS_NAME, "account_linked": bool(item.get("user_id"))}
            for item in companions_of(registration)]


# ---------------------------------------------------------------- Prüfen

def normalize(raw: list | None, existing: list[dict] | None = None, *, now: str | None = None) -> list[dict]:
    """Die neue Liste aus der Eingabe. Bekannte Begleitungen (``id``) behalten Link, Konto und Einladung; eine ``id``,
    die es in der Anmeldung nicht gibt, ist ein Fehler - niemand schreibt sich so in eine fremde Begleitung hinein."""
    stamp = now or now_utc().isoformat()
    known = {item["id"]: item for item in existing or [] if isinstance(item, dict) and item.get("id")}
    out: list[dict] = []
    seen: set[str] = set()
    for index, item in enumerate(raw or [], start=1):
        item = item if isinstance(item, dict) else {}
        name = " ".join(str(item.get("name") or "").split())
        if not name:
            raise CompanionError(400, f"Begleitperson {index}: Bitte einen Namen eingeben.")
        if len(name) > NAME_MAX:
            raise CompanionError(400, f"Begleitperson {index}: höchstens {NAME_MAX} Zeichen beim Namen.")
        email = str(item.get("email") or "").strip().lower() or None
        if email and (len(email) > EMAIL_MAX or not EMAIL_RE.match(email)):
            raise CompanionError(400, f"Begleitperson {index}: Diese E-Mail-Adresse stimmt nicht.")
        companion_id = str(item.get("id") or "").strip() or None
        if companion_id:
            if companion_id not in known:
                raise CompanionError(400, "Diese Begleitperson gibt es in deiner Anmeldung nicht.")
            if companion_id in seen:
                raise CompanionError(400, "Eine Begleitperson steht doppelt in der Liste.")
            seen.add(companion_id)
            old = known[companion_id]
            # Wartezeit und Zahl der Mails hängen an der Begleitung, nicht an der Adresse: eine neue Adresse setzt nichts
            # zurück (sonst wäre die Einladung ein Spam-Kanal an beliebige Adressen).
            out.append({**old, "name": name, "email": email})
            continue
        out.append({"id": new_id(), "name": name, "email": email, "user_id": None, "link_id": None, "invited_at": None,
                    "invite_count": 0, "created_at": stamp})
    return out


def removed_ids(before: list[dict] | None, after: list[dict] | None) -> list[str]:
    kept = {item.get("id") for item in after or []}
    return [item["id"] for item in before or [] if isinstance(item, dict) and item.get("id") and item["id"] not in kept]


# ---------------------------------------------------------------- Zugang

async def forget(db, registration_id: str, companion_ids: list[str] | None = None, *, mails: bool = False) -> None:
    """Links der genannten (ohne Angabe: aller) Begleitpersonen einer Anmeldung beenden, ihre Stimmen löschen; mit
    ``mails`` auch die Kopien ihrer Einladungen in Warteschlange und Versandlog (Adresse und Name stehen darin)."""
    query: dict = {"purpose": COMPANION_PURPOSE, "registration_id": registration_id}
    if companion_ids is not None:
        if not companion_ids:
            return
        query["companion_id"] = {"$in": list(companion_ids)}
    now = now_utc().isoformat()
    ids = [row["companion_id"] async for row in db.access_links.find(query, {"_id": 0, "companion_id": 1}) if row.get("companion_id")]
    await db.access_links.update_many(query, {"$set": {"is_active": False, "user_id": None, "revoked_at": now, "updated_at": now}})
    every = set(ids) | set(companion_ids or [])
    keys = [voter_key(cid) for cid in every]
    if keys:
        # Abstimmungen (#2627): Was abgelaufen ist, friert mit diesen Stimmen ein, bevor sie gehen (auch bei Kontolöschung und
        # gelöster Verknüpfung). Die Wege der Leitung und der anmeldenden Person frieren schon vorher ein.
        from services.event_polls import freeze_ended

        for event_id in sorted(await db.event_poll_votes.distinct("event_id", {"voter_key": {"$in": keys}})):
            if event_id:
                await freeze_ended(db, event_id, strict=False)
        await db.event_poll_votes.delete_many({"voter_key": {"$in": keys}})
    if mails:
        await forget_mail_copies(db, sorted(every))


async def forget_mail_copies(db, companion_ids: list[str]) -> None:
    """Die Einladungen an diese Begleitungen, über ihre Kennung - wie bei den Kontaktanfragen (``contact_retention``)."""
    if not companion_ids:
        return
    await db.mail_jobs.delete_many({"meta.companion_id": {"$in": list(companion_ids)}})
    await db.email_logs.delete_many({"companion_id": {"$in": list(companion_ids)}})


async def end_registration(db, registration_id: str) -> None:
    """Abmelden, Stornieren durch die Leitung, Absage des Events: die Links aller Begleitungen enden endgültig, Konten
    werden gelöst, Stimmen gehen. Kommt die Anmeldung zurück, gibt es neue Links - die alten bleiben tot."""
    registration = await db.event_registrations.find_one({"id": registration_id}, {"_id": 0, "id": 1, "companions": 1})
    items = companions_of(registration)
    if not items:
        return
    await forget(db, registration_id)
    await db.event_registrations.update_one({"id": registration_id}, {"$set": {
        "companions": [{**item, "link_id": None, "user_id": None} for item in items]}})


async def unlink(db, event: dict, registration: dict, companion_id: str, actor: dict) -> dict:
    """Die Verknüpfung mit einem Konto lösen (anmeldende Person oder Leitung): Das Konto sieht das Event danach nicht mehr,
    seine Links enden, seine Stimme als Begleitung geht. Die Begleitung bekommt einen neuen Link."""
    items = companions_of(registration)
    companion = next((item for item in items if item["id"] == companion_id), None)
    if not companion:
        raise CompanionError(404, "Diese Begleitperson gibt es in der Anmeldung nicht.")
    if not companion.get("user_id"):
        return companion
    await forget(db, registration["id"], [companion_id])
    now = now_utc().isoformat()
    changed = [{**item, "user_id": None, "link_id": None} if item["id"] == companion_id else item for item in items]
    await db.event_registrations.update_one({"id": registration["id"]}, {"$set": {"companions": changed, "updated_at": now}})
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "event.companion.unlink", "target_id": event["id"], "actor_id": actor.get("id"),
        "data": {"registration_id": registration["id"], "companion_id": companion_id}, "created_at": now,
    })
    return {**companion, "user_id": None, "link_id": None}


async def context(db, link: dict | None) -> dict | None:
    """Die Anmeldung und die Begleitung hinter einem gültigen Begleit-Link - sonst ``None``."""
    if not link or link.get("purpose") != COMPANION_PURPOSE:
        return None
    registration = await db.event_registrations.find_one(
        {"id": link.get("registration_id"), "event_id": link.get("target_id")}, {"_id": 0})
    companion = next((item for item in companions_of(registration) if item["id"] == link.get("companion_id")), None)
    if not registration or not companion or companion.get("link_id") != link.get("id"):
        return None
    return {"registration": registration, "companion": companion, "link": link}


def access_view(ctx: dict, user: dict | None) -> dict:
    """Was die Begleitung auf der Event-Seite über sich liest - nur ihr eigener Eintrag, nie die anderen Begleitungen."""
    registration, companion = ctx["registration"], ctx["companion"]
    linked = companion.get("user_id")
    return {
        "name": companion.get("name") or ANONYMOUS_NAME,
        "registrant_name": registration.get("display_name") or "",
        "status": registration.get("status"),
        "account_linked": bool(linked),
        "is_you": bool(user and linked and user.get("id") == linked),
        # Abstimmen nur mit eigenem, verknüpftem Konto (Entscheidung 29.11.2026).
        "can_vote": bool(user and linked and user.get("id") == linked),
        "can_link_account": bool(user and user.get("id") and not linked and user.get("id") != registration.get("user_id")),
    }


def link_expiry(event: dict) -> str | None:
    """Sieben Tage nach dem Event (Ende, sonst Beginn) - in UTC, wie jeder Zugangslink."""
    from services.public_phase import parse_dt

    end = parse_dt(event.get("end_date") or event.get("start_date"))
    return (end.astimezone(timezone.utc) + LINK_GRACE).isoformat() if end else None


async def issue_link(db, event: dict, registration: dict, companion_id: str, actor: dict, *,
                     unlink_account: bool = False) -> tuple[str, dict]:
    """Einen neuen persönlichen Link erzeugen - der alte gilt ab jetzt nicht mehr. Der Link wird nur einmal gezeigt; im
    Speicher steht wie bei jedem Zugangslink nur sein Prüfwert. Ist die Begleitung mit einem Konto verknüpft, gilt der neue
    Link nur mit diesem Konto - außer ``unlink_account`` löst die Verknüpfung vorher."""
    if event.get("status") in LINK_CLOSED_EVENT_STATUSES:
        raise CompanionError(409, "Das Event ist vorbei oder abgesagt – einen neuen Link gibt es nicht mehr.")
    if registration.get("status") not in LIVE_STATUSES:
        raise CompanionError(409, "Die Anmeldung ist storniert – Begleitpersonen bekommen keinen Link.")
    companion = next((item for item in companions_of(registration) if item["id"] == companion_id), None)
    if not companion:
        raise CompanionError(404, "Diese Begleitperson gibt es in der Anmeldung nicht.")
    if unlink_account and companion.get("user_id"):
        companion = await unlink(db, event, registration, companion_id, actor)
    token = new_access_token()
    now = now_utc().isoformat()
    link = {
        "id": new_id(), "target_type": "event", "target_id": event["id"], "grants": ["view"],
        "token_hash": hash_access_token(token), "expires_at": link_expiry(event), "max_uses": None, "use_count": 0,
        "user_id": companion.get("user_id") or None, "email": None, "note": None, "is_active": True,
        "purpose": COMPANION_PURPOSE, "registration_id": registration["id"], "companion_id": companion_id,
        "created_by": actor.get("id"), "created_at": now, "updated_at": now,
    }
    await db.access_links.update_many(
        {"purpose": COMPANION_PURPOSE, "registration_id": registration["id"], "companion_id": companion_id, "is_active": {"$ne": False}},
        {"$set": {"is_active": False, "revoked_at": now, "updated_at": now}})
    await db.access_links.insert_one(dict(link))
    await db.event_registrations.update_one({"id": registration["id"], "companions.id": companion_id},
                                            {"$set": {"companions.$.link_id": link["id"], "updated_at": now}})
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "event.companion.link", "target_id": event["id"], "actor_id": actor.get("id"),
        "data": {"registration_id": registration["id"], "companion_id": companion_id, "access_link_id": link["id"]},
        "created_at": now,
    })
    return token, link


def link_path(event: dict, token: str) -> str:
    return access_path("event", event, token)


def invite_used_up(companion: dict) -> bool:
    return int(companion.get("invite_count") or 0) >= INVITE_MAX


def invite_wait(companion: dict) -> bool:
    """Ging die Mail an diese Begleitung gerade erst hinaus? Dann wartet eine weitere ein paar Minuten."""
    invited = companion.get("invited_at")
    try:
        invited_at = datetime.fromisoformat(str(invited)) if invited else None
    except ValueError:
        return False
    if invited_at and invited_at.tzinfo is None:
        invited_at = invited_at.replace(tzinfo=timezone.utc)
    return bool(invited_at and now_utc() - invited_at < INVITE_COOLDOWN)


async def mark_invited(db, event: dict, registration: dict, companion: dict, queued: bool) -> str:
    """Die Mail ist eingereiht: Zeitpunkt an der Begleitung, im Protokoll nur, dass sie hinausging - nie die Adresse."""
    now = now_utc().isoformat()
    await db.event_registrations.update_one({"id": registration["id"], "companions.id": companion["id"]},
                                            {"$set": {"companions.$.invited_at": now}, "$inc": {"companions.$.invite_count": 1}})
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "event.companion.invite", "target_id": event["id"], "actor_id": registration.get("user_id"),
        "data": {"registration_id": registration["id"], "companion_id": companion["id"], "queued": bool(queued)},
        "created_at": now,
    })
    return now


async def companion_of(db, event_id: str, user_id: str) -> dict | None:
    """Ist das Konto schon Begleitung einer laufenden Anmeldung dieses Events?"""
    return await db.event_registrations.find_one(
        {"event_id": event_id, "status": {"$in": list(LIVE_STATUSES)}, "companions.user_id": user_id}, {"_id": 0, "id": 1})


async def claim(db, event: dict, link: dict | None, user: dict) -> dict:
    """Die Begleitung verknüpft ihr Konto: danach gilt der Link nur noch mit diesem Konto, und sie stimmt darüber ab."""
    ctx = await context(db, link)
    if not ctx:
        raise CompanionError(404, "Dieser Link gehört zu keiner Begleitung dieses Events.")
    registration, companion = ctx["registration"], ctx["companion"]
    if companion.get("user_id"):
        if companion["user_id"] == user["id"]:
            return access_view(ctx, user)
        raise CompanionError(409, "Diese Begleitung ist schon mit einem anderen Konto verknüpft.")
    if registration.get("user_id") == user["id"]:
        raise CompanionError(409, "Das ist deine eigene Anmeldung – deine Begleitung verknüpft ihr Konto selbst.")
    own = await db.event_registrations.find_one(
        {"event_id": event["id"], "user_id": user["id"], "status": {"$in": list(LIVE_STATUSES)}}, {"_id": 0, "id": 1})
    if own:
        raise CompanionError(409, "Du bist für dieses Event selbst angemeldet – als Begleitung brauchst du kein Konto zu verknüpfen.")
    # Ein Konto ist je Event höchstens einmal Begleitung - egal, in welchem Stand die andere Anmeldung ist.
    if await db.event_registrations.find_one({"event_id": event["id"], "companions.user_id": user["id"]}, {"_id": 1}):
        raise CompanionError(409, "Dein Konto ist bei diesem Event schon als Begleitung verknüpft.")
    now = now_utc().isoformat()
    updated = await db.event_registrations.update_one(
        {"id": registration["id"], "companions": {"$elemMatch": {"id": companion["id"], "user_id": None}}},
        {"$set": {"companions.$.user_id": user["id"], "updated_at": now}})
    if not updated.modified_count:
        raise CompanionError(409, "Diese Begleitung ist schon mit einem anderen Konto verknüpft.")
    await db.access_links.update_one({"id": link["id"]}, {"$set": {"user_id": user["id"], "updated_at": now}})
    # Was die Begleitung über den Link schon abgestimmt hat, gehört ab jetzt zu ihrem Konto (Auskunft, Löschung).
    await db.event_poll_votes.update_many({"voter_key": voter_key(companion["id"])}, {"$set": {"user_id": user["id"]}})
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "event.companion.claim", "target_id": event["id"], "actor_id": user["id"],
        "data": {"registration_id": registration["id"], "companion_id": companion["id"]}, "created_at": now,
    })
    return access_view({**ctx, "companion": {**companion, "user_id": user["id"]}}, user)


# ---------------------------------------------------------------- Abstimmen

async def eligible_companions(db, event_id: str, statuses) -> dict[str, str]:
    """Die Begleitpersonen mit verknüpftem Konto der Anmeldungen in ``statuses``: Kennung → Konto. Ohne Konto stimmt
    eine Begleitung nicht ab (Entscheidung 29.11.2026)."""
    out: dict[str, str] = {}
    async for row in db.event_registrations.find({"event_id": event_id, "status": {"$in": list(statuses)}, "companions.0": {"$exists": True}},
                                                 {"_id": 0, "companions": 1}):
        for item in companions_of(row):
            if item.get("user_id"):
                out[item["id"]] = item["user_id"]
    return out


# ---------------------------------------------------------------- Löschen und Auskunft

def _anonymized(items: list[dict]) -> list[dict]:
    return [{**item, "name": ANONYMOUS_NAME, "email": None, "user_id": None, "link_id": None, "invited_at": None} for item in items]


def export_registration(row: dict) -> dict:
    """Die eigene Anmeldung in der Auskunft: Begleitungen nur so, wie die anmeldende Person sie sieht - ohne das Konto
    der Begleitung und ohne Link-Kennung (Review 8)."""
    if not is_named(row):
        return row
    return {**row, "companions": [owner_view(item) for item in companions_of(row)]}


async def anonymize_registration(db, registration: dict, now: str) -> None:
    """Die Begleitungen einer Anmeldung ohne Namen, Mail und Konto - die Zahl bleibt, die Links enden, Stimmen gehen."""
    items = companions_of(registration)
    if not items:
        return
    await forget(db, registration["id"], [item["id"] for item in items], mails=True)
    await db.event_registrations.update_one({"id": registration["id"]},
                                            {"$set": {"companions": _anonymized(items), "companions_anonymized_at": now}})


async def erase_for_registrant(db, user_id: str, now: str) -> int:
    """Kontolöschung der anmeldenden Person: ihre Begleitungen gehen mit."""
    count = 0
    async for registration in db.event_registrations.find({"user_id": user_id, "companions.0": {"$exists": True}}, {"_id": 0}):
        await anonymize_registration(db, registration, now)
        count += 1
    return count


async def detach_account(db, user_id: str, now: str) -> int:
    """Kontolöschung einer Begleitung mit Konto: Name und Konto verschwinden aus der fremden Anmeldung, der Platz bleibt."""
    count = 0
    async for registration in db.event_registrations.find({"companions.user_id": user_id}, {"_id": 0, "id": 1, "companions": 1}):
        items = companions_of(registration)
        gone = [item["id"] for item in items if item.get("user_id") == user_id]
        await forget(db, registration["id"], gone, mails=True)
        changed = [{**item, "name": ANONYMOUS_NAME, "email": None, "user_id": None, "link_id": None, "invited_at": None}
                   if item.get("user_id") == user_id else item for item in items]
        await db.event_registrations.update_one({"id": registration["id"]}, {"$set": {"companions": changed, "updated_at": now}})
        count += 1
    return count


async def export_for_account(db, user_id: str) -> list[dict]:
    """Auskunft einer Begleitung mit Konto: bei welchem Event sie mit welchem Namen eingetragen ist - nicht die übrigen
    Angaben der fremden Anmeldung."""
    out = []
    rows = await db.event_registrations.find({"companions.user_id": user_id},
                                             {"_id": 0, "id": 1, "event_id": 1, "status": 1, "companions": 1}).to_list(2000)
    for registration in rows:
        for item in companions_of(registration):
            if item.get("user_id") == user_id:
                out.append({"event_id": registration.get("event_id"), "registration_id": registration.get("id"),
                            "status": registration.get("status"), "name": item.get("name"), "email": item.get("email"),
                            "created_at": item.get("created_at")})
    return out


async def forget_event(db, event_id: str) -> None:
    """Mit dem Event gehen die Links seiner Begleitpersonen und die Kopien ihrer Einladungen (die Anmeldungen samt Liste
    löscht das Event selbst)."""
    await db.access_links.delete_many({"purpose": COMPANION_PURPOSE, "target_type": "event", "target_id": event_id})
    await db.mail_jobs.delete_many({"meta.companion_event_id": event_id})
    await db.email_logs.delete_many({"companion_event_id": event_id})


async def purge_expired(db, cutoff: str, now: str) -> int:
    """Aufbewahrung wie bei den an der Tür Eingetragenen (#2127): Begleitpersonen haben kein Konto, über das sich ihre
    Angaben löschen ließen. Nach der Frist des Adminprotokolls - gezählt ab der Anmeldung und erst, wenn das Event vorbei
    ist - bleibt nur die Zahl."""
    from services.public_phase import parse_dt

    limit = parse_dt(cutoff)
    count = 0
    events: dict[str, bool] = {}
    query = {"companions.0": {"$exists": True}, "companions_anonymized_at": None, "created_at": {"$lt": cutoff}}
    async for registration in db.event_registrations.find(query, {"_id": 0}):
        event_id = registration.get("event_id")
        if event_id not in events:
            event = await db.events.find_one({"id": event_id}, {"_id": 0, "start_date": 1, "end_date": 1}) or {}
            ends = parse_dt(event.get("end_date") or event.get("start_date"))
            events[event_id] = bool(not event or (ends and limit and ends < limit))
        if events[event_id]:
            await anonymize_registration(db, registration, now)
            count += 1
    return count
