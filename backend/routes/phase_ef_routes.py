"""Phase E + F + Discord-Counter — Bundled routes.

Endpoints:
  GET  /api/streams/live                            — public list of live streams
  POST /api/admin/streams/refresh                   — admin force-poll Twitch

  GET  /api/pages/{slug}                            — public CMS page
  GET  /api/admin/pages                             — admin list
  POST /api/admin/pages                             — create
  PATCH /api/admin/pages/{slug}                     — update
  DELETE /api/admin/pages/{slug}                    — delete (only admin-created)

  GET  /api/admin/email-templates                   — list templates
  PATCH /api/admin/email-templates/{key}            — update template

  POST /api/admin/discord/counter/{user_id}         — bump discord_messages_count (+N)
  GET  /api/admin/discord/counters                  — list users with counter
"""
import logging
import re
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field

from database import get_db
from auth import require_area
from models import now_utc, new_id
from services.mail_templates import render_template  # noqa: F401 - umgezogen (#1420), hier weiter erreichbar
from services.permissions import user_has_area
from services.stream_visibility import homepage_visibility, reason_text
from services.log_safe import log_safe

# Bewusster Wiederexport (#1420): diese Namen holen andere Module und Tests weiterhin von hier.
__all__ = ["render_template"]


# ============= Streams (public + admin) =============
streams_router = APIRouter(prefix="/api/streams", tags=["streams"])


@streams_router.get("/live")
async def list_live_streams():
    # Startseiten-Slider: nur aktive Vereinsmitglieder mit verknüpftem
    # Mitgliederprofil. Die Regel steht in services/stream_visibility.py; der
    # Admin zeigt mit derselben Regel, woran ein Kanal scheitert.
    db = get_db()
    streams = await db.live_streams.find({}, {"_id": 0}).sort("viewer_count", -1).to_list(50)
    verdicts = await homepage_visibility(db, [stream.get("user_id") for stream in streams])
    linked_streams = []
    for stream in streams:
        verdict = verdicts.get(stream.get("user_id"))
        if not verdict or not verdict["visible"]:
            continue
        stream["member_profile"] = verdict["member_profile"]
        stream["public_profile_url"] = verdict["public_profile_url"]
        linked_streams.append(stream)
    return linked_streams


@streams_router.get("/clips")
async def list_clips():
    """Clips des Vereinskanals (#579) - nur mit Schalter, nur was der stündliche Abruf abgelegt hat."""
    from services.twitch_clips import clips_for_site
    return await clips_for_site(get_db())


admin_streams_router = APIRouter(prefix="/api/admin/streams", tags=["streams-admin"])


@admin_streams_router.post("/clips/refresh")
async def admin_clips_refresh(me: dict = Depends(require_area("content"))):
    """„Clips jetzt laden“ - auch bei ausgeschaltetem Schalter, damit der Admin sieht, was käme."""
    from services.twitch_clips import fetch_clips
    return await fetch_clips(get_db(), force=True)


@admin_streams_router.post("/refresh")
async def admin_streams_refresh(me: dict = Depends(require_area("content"))):
    from services.twitch_service import fetch_live_streams
    return await fetch_live_streams()


@admin_streams_router.get("/status")
async def admin_streams_status(me: dict = Depends(require_area("content"))):
    db = get_db()
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    token = await db.settings.find_one({"id": "twitch_app_token"}, {"_id": 0}) or {}
    twitch_user_query = {
        "$or": [
            {"twitch_handle": {"$nin": [None, ""]}},
            {"twitch_channel": {"$nin": [None, ""]}},
        ]
    }
    checked_users = await db.users.count_documents(twitch_user_query)
    live_streams = await db.live_streams.find({}, {"_id": 0}).sort("viewer_count", -1).limit(10).to_list(10)

    # Je Kanal: käme er auf die Startseite, und wenn nein, warum nicht (#310).
    # Mitgliedschaft und Kontostatus sind Vereinsdaten - den genauen Grund
    # sieht nur, wer die Vereinsverwaltung hat.
    from services.secret_store import decrypt_secret
    from services.twitch_clips import clips_status
    from services.twitch_service import poll_state

    detailed = await user_has_area(me, "club")
    twitch_users = await db.users.find(
        twitch_user_query,
        {"_id": 0, "id": 1, "username": 1, "display_name": 1, "twitch_handle": 1, "twitch_channel": 1},
    ).sort("username", 1).to_list(200)
    verdicts = await homepage_visibility(db, [user["id"] for user in twitch_users])
    live_user_ids = {
        stream.get("user_id")
        for stream in await db.live_streams.find({}, {"_id": 0, "user_id": 1}).to_list(500)
    }
    channels = []
    for user in twitch_users:
        verdict = verdicts.get(user["id"]) or {"visible": False, "reason": "account_inactive"}
        channels.append({
            "user_id": user["id"],
            "username": user.get("username"),
            "display_name": user.get("display_name"),
            "twitch_login": (user.get("twitch_handle") or user.get("twitch_channel") or "").strip().lstrip("@").lower(),
            "is_live": user["id"] in live_user_ids,
            "homepage_visible": verdict["visible"],
            "reason": verdict["reason"] if detailed or verdict["visible"] else "restricted",
            "reason_text": reason_text(verdict["reason"], detailed=detailed),
        })
    try:
        decrypt_secret(branding.get("twitch_client_secret"))
        secret_readable = True
    except RuntimeError:
        secret_readable = False
    latest_session = await db.twitch_stream_sessions.find_one(
        {},
        {"_id": 0, "last_seen_at": 1, "started_at": 1, "ended_at": 1, "twitch_login": 1},
        sort=[("last_seen_at", -1)],
    )
    return {
        "configured": bool(branding.get("twitch_client_id") and branding.get("twitch_client_secret")),
        "enabled": bool(branding.get("twitch_live_detection", True)),
        "client_id_configured": bool(branding.get("twitch_client_id")),
        "client_secret_configured": bool(branding.get("twitch_client_secret")),
        "client_secret_masked": "********" if branding.get("twitch_client_secret") else "",
        "client_secret_readable": secret_readable,
        "poll": await poll_state(),
        "channels": channels,
        "channels_visible": sum(1 for channel in channels if channel["homepage_visible"]),
        "channels_detailed": detailed,
        "channel": branding.get("twitch_channel"),
        "checked_users": checked_users,
        "live_count": len(live_streams),
        "live_streams": live_streams,
        "latest_session": latest_session,
        "token_expires_at": token.get("expires_at"),
        "clips": await clips_status(db),
    }


# ============= Pages CMS =============
# ============= Email Templates =============
admin_emailt_router = APIRouter(prefix="/api/admin/email-templates", tags=["cms-admin"])

DEFAULT_EMAIL_TEMPLATES = [
    {"key": "membership_approve", "name": "Mitgliedschaft akzeptiert",
     "subject": "Willkommen im Rudel 🦁",
     "html": "<p>Hallo {{display_name}},</p><p>Deine Bewerbung wurde <strong>angenommen</strong>. Willkommen im Rudel!</p><p>{{note}}</p>",
     "vars": ["display_name", "note"]},
    {"key": "membership_reject", "name": "Mitgliedschaft abgelehnt",
     "subject": "Mitgliedsbewerbung abgelehnt",
     "html": "<p>Hallo {{display_name}},</p><p>Deine Bewerbung wurde derzeit nicht angenommen.</p><p>{{note}}</p>",
     "vars": ["display_name", "note"]},
    {"key": "contact_auto_reply", "name": "Kontakt-Auto-Reply",
     "subject": "Wir haben deine Nachricht erhalten",
     "html": "<p>Hallo {{name}},</p><p>Vielen Dank für deine Nachricht zum Thema <strong>{{topic}}</strong>. Wir melden uns zeitnah.</p>",
     # Das Kontaktformular setzt auch Betreff und Nachricht ein (#2119 ML7).
     "vars": ["name", "topic", "subject", "message"]},
    # Antwort aus der Kontakt-Inbox (#2131): {{reply}} ist der Wortlaut der Verwaltung.
    {"key": "contact_reply", "name": "Kontakt-Antwort",
     "subject": "Antwort auf deine Nachricht: {{subject}}",
     "html": "<p>Hallo {{name}},</p><div>{{reply}}</div><hr/><p>Deine Nachricht:</p><blockquote>{{message}}</blockquote>",
     "vars": ["name", "reply", "subject", "message"]},
    {"key": "membership_application_admin", "name": "Neue Bewerbung (Admin-Notify)",
     "subject": "Neue Mitgliedsbewerbung",
     "html": "<p>{{applicant}} hat eine Mitgliedsbewerbung eingereicht. Bitte im Admin-Bereich prüfen.</p>",
     "vars": ["applicant"]},
    # Austritt ohne Dolibarr (#2125): die Erklärung geht an alle mit der Vereinsverwaltung, beendet wird im Admin.
    {"key": "membership_exit_admin", "name": "Austritt erklärt (Admin-Notify)",
     "subject": "Austritt erklärt",
     "html": "<p>{{member}} hat den Austritt aus dem Verein erklärt. Beende die Mitgliedschaft unter Admin → Mitglieder, wenn es so weit ist.</p>",
     "vars": ["member"]},
    {"key": "membership_exit_withdrawn_admin", "name": "Austritt zurückgenommen (Admin-Notify)",
     "subject": "Austritt zurückgenommen",
     "html": "<p>{{member}} hat den Austritt zurückgenommen und bleibt Mitglied.</p>",
     "vars": ["member"]},
    # Einladung zum Mitgliedsantrag (#507): bisher nur als Ersatztext im Code - ohne Standard fehlte sie in der Liste
    # der E-Mail-Vorlagen (#2119 ML6). Gleicher Text wie der Ersatz in services/membership_invitations.
    {"key": "membership_invited", "name": "Einladung zum Mitgliedsantrag",
     "subject": "Einladung: Werde Mitglied bei uns",
     "html": "<p>Hallo {{name}},</p><p>der Vorstand lädt dich ein, Mitglied zu werden. Melde dich auf der Website an und fülle den Mitgliedsantrag aus – er ist für dich freigeschaltet.</p><p><em>{{note}}</em></p>",
     "vars": ["name", "note"]},
    # Wunschnummer (#2034): ein Mitglied möchte eine andere Nummer - die Nummer selbst steht nicht in der Mail.
    {"key": "jersey_number_request_admin", "name": "Antrag auf eine andere Nummer (Admin-Notify)",
     "subject": "Antrag auf eine andere Nummer",
     "html": "<p>{{member}} möchte eine andere Nummer. Du findest den Antrag im Admin unter Mitglieder → Nummern.</p>",
     "vars": ["member"]},
    # Verwarnungen mit Stufen (#416): was gilt, warum, und der Weg zum Einspruch.
    {"key": "moderation_notice", "name": "Moderation: Hinweis",
     "subject": "Hinweis der Moderation",
     "html": "<p>Hallo {{display_name}},</p><p>die Moderation hat einen Vorfall festgehalten: <strong>{{reason}}</strong>.</p><p>Das ist ein Hinweis – es gilt keine Einschränkung. Beim nächsten Vorfall folgt die nächste Stufe (Verwarnung mit Chat-Sperre).</p><p>Einspruch: unter „Meine Strafen“ auf der Website ({{appeal_url}}).</p>",
     "vars": ["display_name", "reason", "appeal_url"]},
    {"key": "moderation_warning", "name": "Moderation: Verwarnung mit Chat-Sperre",
     "subject": "Verwarnung – Chat vorübergehend gesperrt",
     "html": "<p>Hallo {{display_name}},</p><p>du bist verwarnt: <strong>{{reason}}</strong>.</p><p>Dein Chat (Direktnachrichten, Team-, Turnier- und Match-Chat, Anhänge) ist gesperrt bis <strong>{{until}}</strong>.</p><p>Einspruch: unter „Meine Strafen“ auf der Website ({{appeal_url}}).</p>",
     "vars": ["display_name", "reason", "until", "appeal_url"]},
    {"key": "moderation_suspension", "name": "Moderation: Sperre bis zur Entscheidung",
     "subject": "Konto gesperrt – bis zur Entscheidung der Moderation",
     "html": "<p>Hallo {{display_name}},</p><p>dein Konto ist gesperrt: <strong>{{reason}}</strong>.</p><p>Schreiben ist nicht möglich, bis die Moderation entschieden hat. Du kannst dich weiter anmelden und unter „Meine Strafen“ Einspruch einlegen ({{appeal_url}}).</p>",
     "vars": ["display_name", "reason", "appeal_url"]},
    {"key": "moderation_lifted", "name": "Moderation: Maßnahme aufgehoben",
     "subject": "Maßnahme der Moderation aufgehoben",
     "html": "<p>Hallo {{display_name}},</p><p>die Maßnahme ({{reason}}) ist aufgehoben. {{note}}</p>",
     "vars": ["display_name", "reason", "note"]},
]


async def seed_email_templates():
    db = get_db()
    for t in DEFAULT_EMAIL_TEMPLATES:
        # Die Variablen bestimmt der Code, der die Mail verschickt - sie gehen bei jedem Start mit (#2119 ML7), Betreff
        # und Text des Admins bleiben.
        await db.email_templates.update_one(
            {"key": t["key"]},
            {"$set": {"vars": t["vars"]},
             "$setOnInsert": {**{k: v for k, v in t.items() if k != "vars"}, "id": t["key"], "created_at": now_utc().isoformat(),
                              "updated_at": now_utc().isoformat()}},
            upsert=True,
        )


class TemplatePatch(BaseModel):
    subject: Optional[str] = None
    html: Optional[str] = None
    name: Optional[str] = None
    # Beispielwerte der Vorschau im Text (#2119 ML1): nur mit ausdrücklichem Ja speichern.
    allow_samples: Optional[bool] = None


class TemplateDraft(BaseModel):
    subject: Optional[str] = None
    html: Optional[str] = None


@admin_emailt_router.get("")
async def admin_list_templates(me: dict = Depends(require_area("system"))):
    """Alle Mails der Website (#437 A): Zweck, Empfänger, Variablen, Standard oder angepasst."""
    from services.mail_catalog import list_templates
    return await list_templates(get_db(), DEFAULT_EMAIL_TEMPLATES)


@admin_emailt_router.get("/{key}")
async def admin_template_source(key: str, me: dict = Depends(require_area("system"))):
    """Was der Editor lädt (#2119 ML1): Betreff und Text mit `{{variable}}`, dazu gespeicherte Beispielwerte."""
    from services.mail_catalog import editor_source
    try:
        return await editor_source(get_db(), key, DEFAULT_EMAIL_TEMPLATES)
    except ValueError as exc:
        raise HTTPException(404, str(exc))


@admin_emailt_router.put("/{key}")
@admin_emailt_router.patch("/{key}")
async def admin_patch_template(key: str, body: TemplatePatch, me: dict = Depends(require_area("system"))):
    from services.mail_catalog import CATALOG, check_samples, save_override
    raw = body.model_dump(exclude_unset=True)
    allow_samples = bool(raw.pop("allow_samples", False))
    if not raw:
        raise HTTPException(400, "Keine Änderungen.")
    if key in CATALOG and not allow_samples:
        leaks = await check_samples(get_db(), key, DEFAULT_EMAIL_TEMPLATES, subject=raw.get("subject"), html=raw.get("html"))
        if leaks:
            quoted = ", ".join(f"„{value}“" for value in leaks[:5])
            raise HTTPException(409, {
                "code": "sample_values", "sample_leaks": leaks,
                "message": f"Im Text stehen Beispielwerte aus der Vorschau: {quoted}. So bekäme sie jede Person. "
                           "Setz stattdessen die passende Variable ein, etwa {{display_name}}.",
            })
    try:
        return await save_override(get_db(), key, DEFAULT_EMAIL_TEMPLATES, subject=raw.get("subject"), html=raw.get("html"), name=raw.get("name"), actor_id=me.get("id"))
    except ValueError as exc:
        raise HTTPException(404, str(exc))


@admin_emailt_router.post("/{key}/preview")
async def admin_preview_template(key: str, body: TemplateDraft, me: dict = Depends(require_area("system"))):
    """Vorschau mit Beispieldaten - eines ungespeicherten Entwurfs oder des geltenden Stands."""
    from services.mail_catalog import CATALOG, render
    if key not in CATALOG:
        raise HTTPException(404, "Diese Vorlage gibt es nicht.")
    return await render(get_db(), key, subject=body.subject, html=body.html)


@admin_emailt_router.post("/{key}/test")
async def admin_test_template(key: str, body: TemplateDraft, me: dict = Depends(require_area("system"))):
    """Testmail mit Beispieldaten an die eigene Adresse - über die Mail-Warteschlange wie jede andere Mail."""
    from services.mail_catalog import CATALOG, render
    from services.mail_queue import enqueue_mail
    if key not in CATALOG:
        raise HTTPException(404, "Diese Vorlage gibt es nicht.")
    if not me.get("email"):
        raise HTTPException(400, "Dein Konto hat keine E-Mail-Adresse.")
    rendered = await render(get_db(), key, subject=body.subject, html=body.html)
    await enqueue_mail(me["email"], rendered["subject"] or f"Test: {key}", rendered["html"], template_key=key, meta={"test": True, "actor_id": me.get("id")})
    return {"ok": True, "to": me["email"]}


@admin_emailt_router.post("/{key}/reset")
async def admin_reset_template(key: str, me: dict = Depends(require_area("system"))):
    from services.mail_catalog import reset_template
    try:
        return await reset_template(get_db(), key, DEFAULT_EMAIL_TEMPLATES)
    except ValueError as exc:
        raise HTTPException(404, str(exc))


# ============= Discord Counter (manual mods +1) =============
admin_discord_router = APIRouter(prefix="/api/admin/discord", tags=["discord"])


class CounterBody(BaseModel):
    delta: int = Field(default=1, ge=-1000, le=10000)


class CounterSetBody(BaseModel):
    total: int = Field(default=0, ge=0, le=1000000)


async def _evaluate_discord_counter(user_id: str):
    try:
        from badges import evaluate_user_progress
        # Im stillen Modus (#2340) melden sich die Discord-Stufen laut, Altansprüche still.
        await evaluate_user_progress(user_id, announce={"discord", "community"})
    except Exception:
        logging.getLogger("tls.discord").warning("[achievements] Discord-Zähler von %s nicht ausgewertet", log_safe(user_id), exc_info=True)


async def _discord_counter_projection(db, user_id: str):
    return await db.users.find_one(
        {"id": user_id},
        {
            "_id": 0,
            "id": 1,
            "username": 1,
            "display_name": 1,
            "email": 1,
            "avatar_url": 1,
            "discord_name": 1,
            "discord_messages_count": 1,
        },
    )


@admin_discord_router.post("/counter/{user_id}")
async def admin_bump_counter(user_id: str, body: CounterBody, me: dict = Depends(require_area("club"))):
    db = get_db()
    if not await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1}):
        raise HTTPException(404, "Nutzer nicht gefunden.")
    res = await db.users.find_one_and_update(
        {"id": user_id},
        {"$inc": {"discord_messages_count": body.delta}},
        return_document=True,
        projection={"_id": 0, "id": 1, "discord_messages_count": 1, "username": 1},
    )
    if int(res.get("discord_messages_count") or 0) < 0:
        await db.users.update_one({"id": user_id}, {"$set": {"discord_messages_count": 0}})
        res["discord_messages_count"] = 0
    await _evaluate_discord_counter(user_id)
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": "discord.counter_bump",
        "actor_id": me["id"], "target_id": user_id,
        "data": {"delta": body.delta, "new_total": res.get("discord_messages_count")},
        "created_at": now_utc().isoformat(),
    })
    return await _discord_counter_projection(db, user_id) or res


@admin_discord_router.put("/counter/{user_id}")
async def admin_set_counter(user_id: str, body: CounterSetBody, me: dict = Depends(require_area("club"))):
    db = get_db()
    if not await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1}):
        raise HTTPException(404, "Nutzer nicht gefunden.")
    await db.users.update_one(
        {"id": user_id},
        {"$set": {"discord_messages_count": body.total, "updated_at": now_utc().isoformat()}},
    )
    await _evaluate_discord_counter(user_id)
    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": "discord.counter_set",
        "actor_id": me["id"], "target_id": user_id,
        "data": {"total": body.total},
        "created_at": now_utc().isoformat(),
    })
    return await _discord_counter_projection(db, user_id)


@admin_discord_router.get("/counters")
async def admin_list_counters(q: str = "", limit: int = 100, me: dict = Depends(require_area("club"))):
    db = get_db()
    safe_limit = max(1, min(limit, 500))
    query: dict = {"discord_messages_count": {"$gt": 0}}
    if q.strip():
        rx = {"$regex": re.escape(q.strip()[:80]), "$options": "i"}
        query = {"$or": [{"username": rx}, {"display_name": rx}, {"email": rx}, {"discord_name": rx}]}
    users = await db.users.find(
        query,
        {
            "_id": 0,
            "id": 1,
            "username": 1,
            "display_name": 1,
            "email": 1,
            "avatar_url": 1,
            "discord_name": 1,
            "discord_messages_count": 1,
        },
    ).sort("discord_messages_count", -1).to_list(safe_limit)
    return users
