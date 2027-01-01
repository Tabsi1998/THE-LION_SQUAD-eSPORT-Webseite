"""Discord als persönlicher Benachrichtigungskanal (#567).

Wer sein Discord-Konto verknüpft hat und den Kanal „Discord“ in den Benachrichtigungen einschaltet,
bekommt dieselben Benachrichtigungen wie In-App und Push als Direktnachricht vom Vereins-Bot -
Standard aus (Opt-in). Direktnachrichten erreichen nur Personen, die mit dem Bot einen Server
teilen und Direktnachrichten von Servermitgliedern erlauben; lehnt Discord eine ab (Forbidden),
bleibt es bei Push und In-App, die Website merkt sich den Fehlschlag je Person (Hinweis in den
Einstellungen mit Klickweg) und hält ihn im Versand-Log fest.

Nie in einer Direktnachricht: Nachrichtentexte anderer Personen (nur „du hast eine Nachricht“),
Moderation, Zahlungsdaten - was nicht per Push geht, geht auch nicht per Discord.
"""
from __future__ import annotations

from services.brand_colors import BRAND_INT
import logging

from database import get_db
from models import new_id, now_utc
from services.discord_dm_basics import DM_TARGET, discord_link_id
from services.discord_style import brand_wording

logger = logging.getLogger("tls-arena.discord.dm")
# Moderation bleibt in App und Web - nie als Direktnachricht in einem fremden Dienst.
# Rechnungen (#841) nennen Beträge - die gehören nicht in einen fremden Dienst, auch nicht als Direktnachricht. Ebenso
# Getränke (#3328) und Shop-Bestellungen (#1722): Einkäufe bleiben in App, Web und Mail. Neue Turniere (#3298) stehen
# im Discord schon im Ankündigungs-Kanal - eine Direktnachricht dazu wäre doppelt.
EXCLUDED_KINDS = {
    "moderation",
    "invoice_ready",
    "tally_summary",
    "shop_order",
    "shop_payment_reminder",
    "shop_finance",
    "tournament_opening",
}
# Nachrichten anderer Personen: nur der Hinweis, nie der Text.
PRIVATE_BODY_CATEGORIES = {"community_messages"}
PRIVATE_BODY_TEXT = "Öffne die Website oder die App, um sie zu lesen."
COLORS = {"achievement": 0xFFD700, "prize_pending": 0xFFD700, "prize_status": 0xFFD700, "f1_prize": 0xFFD700,
          "f1_prize_reminder": 0xFFD700}
# Der Knopf unter der Direktnachricht (#573) - je Thema ein Wort, sonst „Öffnen“.
BUTTON_LABELS = {"achievement": "Profil", "match_reminder": "Zum Match", "tournament_checkin": "Zum Check-in", "prize_pending": "Zum Gewinn",
                 "prize_status": "Zum Gewinn",
                 "f1_prize": "Zum Gewinn", "f1_prize_reminder": "Zum Gewinn", "membership_update": "Mitgliederbereich",
                 "direct_message": "Nachricht öffnen", "news_member": "Weiterlesen"}


def dm_buttons(kind: str, url: str | None) -> list[dict]:
    return [{"label": BUTTON_LABELS.get(kind, "Öffnen"), "url": url}] if url else []


# Ein Satz je Material (#622) - das Wertvollste eines Pakets bestimmt ihn und die Farbe.
MATERIAL_LINES = {
    "wood": "Ein solider Anfang – Holz hält.",
    "iron": "Eisern drangeblieben.",
    "bronze": "Bronze – du bleibst dran.",
    "silver": "Silber glänzt – Respekt.",
    "gold": "Gold! Das schaffen nicht viele.",
    "platinum": "Platin – da gehören nur wenige im Verein dazu.",
    "diamond": "Diamant. Viel mehr geht nicht.",
    "legendary": "Legendär – so etwas gibt es im Verein ganz selten.",
    "hidden": "Ein Geheimnis gelüftet.",
}


def achievement_content(notification: dict, name: str = "") -> dict:
    """Die Gratulation (#568): persönlich, kurz, mit Erfolgsnamen, Punkten, einem Satz und der Farbe des wertvollsten
    Materials (#622) und Weg zum Profil; bei „Legendär“ die Teilen-Karte als Bild, wenn sie geteilt werden darf."""
    from services.achievement_core import LEVEL_COLORS, MATERIAL_COLORS

    meta = notification.get("meta") or {}
    awards = [award for award in (meta.get("awards") or []) if award.get("name")]
    count = len(awards) or 1
    what = "Erfolg freigeschaltet" if count == 1 else f"{count} Erfolge freigeschaltet"
    title = f"🏆 Stark, {name}! {what}" if name else f"🏆 {what}"
    lines = [f"• **{award['name']}**" + (f" ({brand_wording(award['group'])})" if award.get("group") else "") + f" · +{int(award.get('points') or 0)} Punkte" for award in awards]
    if not lines:
        lines = [str(notification.get("body") or "")]
    if count > 1 and meta.get("points"):
        lines.append(f"\nInsgesamt **+{int(meta['points'])} Punkte**.")
    top_material = (meta.get("top") or {}).get("material")
    if MATERIAL_LINES.get(top_material):
        lines.append(f"\n{MATERIAL_LINES[top_material]}")
    lines.append("Alle deine Erfolge stehen im Profil unter „Erfolge“.")
    color = MATERIAL_COLORS.get(top_material) or LEVEL_COLORS.get(int(meta.get("level") or 1), 0xFFD700)
    content = {"title": title[:256], "description": "\n".join(lines)[:1000], "url": str(notification.get("url") or "/profile?tab=achievements"), "color": color}
    if meta.get("share_award_id"):
        content["image_path"] = f"/api/achievements/share/{meta['share_award_id']}.png"
    elif meta.get("share_secret_award_id"):
        # Geheim gefunden (#2743): die Karte mit der Szene nur als Anhang an die Person selbst - es gibt keine Adresse dafür.
        content["secret_award_id"] = str(meta["share_secret_award_id"])
    return content


async def secret_card(user_id: str, award_id: str) -> bytes | None:
    """Die Teilen-Karte eines gefundenen geheimen Erfolgs für die Direktnachricht an die Person selbst - None, wenn sie ihn
    (nicht mehr) sehen darf."""
    import asyncio

    from services.achievement_share import render_card, share_payload
    from services.share_image_cache import draw_slots

    # Bewusst vorsichtig (#2743): Auch die eigene Karte gibt es nur mit öffentlichem Profil und öffentlichen Erfolgen
    # (dieselbe Prüfung wie beim Teilen) - wer privat ist, bekommt die Gratulation ohne Bild.
    payload = await share_payload(get_db(), award_id, {"id": user_id})
    if not payload or payload["user"]["id"] != user_id:
        return None
    async with draw_slots():
        return await asyncio.to_thread(render_card, payload)


def dm_content(notification: dict, category: str | None, name: str = "") -> dict:
    """Titel, Text und Link der Direktnachricht - ohne fremde Nachrichtentexte."""
    kind = str(notification.get("kind") or "")
    if kind == "achievement":
        return achievement_content(notification, name)
    body = str((notification.get("meta") or {}).get("push_body") or notification.get("body") or "")
    if category in PRIVATE_BODY_CATEGORIES:
        body = PRIVATE_BODY_TEXT
    return {"title": str(notification.get("title") or "LION")[:256], "description": body[:1000],
            "url": str(notification.get("url") or ""), "color": COLORS.get(kind, BRAND_INT)}


async def dm_state(db, user: dict) -> dict:
    """Für die Einstellungen: verknüpft? Und steht nach einer abgelehnten Direktnachricht der Klickweg an?"""
    from discord_service import REASON_TEXTS

    blocked_at = user.get("discord_dm_blocked_at")
    return {"linked": bool(await discord_link_id(db, user["id"])), "blocked_at": blocked_at,
            "hint": REASON_TEXTS["dm_forbidden"] if blocked_at else None}


async def send_discord_dm_for_notification(notification: dict, category: str | None = None) -> int:
    """Eine Benachrichtigung als Direktnachricht: 1, wenn zugestellt, sonst 0 - mit Log und Merker."""
    from discord_service import REASON_TEXTS, build_embed, resolve_buttons
    from services.discord_runtime import DM_IMAGE_NAME, bot, bot_settings

    user_id = notification.get("user_id")
    kind = str(notification.get("kind") or "")
    if not user_id or kind in EXCLUDED_KINDS:
        return 0
    from services.outbound_guard import outbound_disabled

    if outbound_disabled():
        return 0  # Abnahme-Stand (#1609): keine Direktnachricht nach außen
    db = get_db()
    discord_id = await discord_link_id(db, user_id)
    if not discord_id:
        return 0
    person = await db.users.find_one({"id": user_id}, {"_id": 0, "display_name": 1, "username": 1}) or {}
    content = dm_content(notification, category, name=str(person.get("display_name") or person.get("username") or "").strip())
    log = {"id": new_id(), "channel": "discord", "target": DM_TARGET, "user_id": user_id, "event_key": f"notify.{kind}",
           "title": content["title"], "status": "skipped", "error": None, "reason": None,
           "notification_id": notification.get("id"), "created_at": now_utc().isoformat()}
    settings = await db.settings.find_one({"id": "discord"}, {"_id": 0, "bot_enabled": 1, "bot_token": 1}) or {}
    if not bot_settings(settings)["enabled"]:
        log["reason"], log["error"] = "bot_off", REASON_TEXTS["bot_off"]
        await db.email_logs.insert_one(log)
        return 0
    image_url = None
    if content.get("image_path"):
        from discord_service import _public_base_url
        image_base = await _public_base_url()
        image_url = f"{image_base}{content['image_path']}" if image_base else None
    embed = await build_embed(content["title"], content["description"], color=content["color"], url=content["url"] or None, image_url=image_url)
    extra = {}
    if content.get("secret_award_id"):
        try:
            card = await secret_card(user_id, content["secret_award_id"])
        except Exception as exc:  # noqa: BLE001 - ohne Bild geht die Gratulation trotzdem raus
            logger.warning("[discord-dm] Karte nicht gezeichnet: %s", type(exc).__name__)
            card = None
        if card:
            embed["image"] = {"url": f"attachment://{DM_IMAGE_NAME}"}
            extra["image"] = card
    buttons = await resolve_buttons(dm_buttons(kind, content["url"]))
    try:
        result = await bot.send_dm(discord_id, embed, buttons=buttons, **extra)
    except Exception as exc:  # noqa: BLE001 - ein Discord-Fehler darf die Benachrichtigung nicht aufhalten
        logger.warning("[discord-dm] %s", type(exc).__name__)
        result = {"ok": False, "reason": "error", "error": type(exc).__name__}
    if result.get("ok"):
        log["status"], log["message_id"] = "sent", result.get("message_id")
        await db.users.update_one({"id": user_id, "discord_dm_blocked_at": {"$exists": True}}, {"$unset": {"discord_dm_blocked_at": ""}})
    else:
        reason = result.get("reason") or "error"
        log["status"] = "skipped" if reason == "bot_offline" else "failed"
        log["reason"] = "dm_forbidden" if reason == "forbidden" else reason
        log["error"] = result.get("error") or REASON_TEXTS.get(log["reason"]) or reason
        if reason == "forbidden":
            await db.users.update_one({"id": user_id}, {"$set": {"discord_dm_blocked_at": now_utc().isoformat()}})
    await db.email_logs.insert_one(log)
    return 1 if result.get("ok") else 0
