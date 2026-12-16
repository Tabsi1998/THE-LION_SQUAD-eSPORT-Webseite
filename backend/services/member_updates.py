"""„Was ist neu“ für Mitglieder (#3056).

Eine Update-Notiz ist ein kurzer Text in Alltagssprache (2–5 Sätze), optional mit Bild und der Version, zu der sie
gehört. Die Redaktion schreibt sie in der Verwaltung und gibt sie frei; erst dann sehen Mitglieder sie - auf der
Website einmal als Karte und oben auf ``/neu``. Gemerkt wird „gelesen“ im Browser bzw. in der App, nicht am Server.
"""
from __future__ import annotations

import re
from typing import Any

from models import new_id, now_utc
from services.media_formats import UPLOAD_URL_VERSION

COLLECTION = "member_updates"
TITLE_MAX = 80
TEXT_MAX = 700
PUBLIC_LIMIT = 10
STATUSES = ("draft", "published")
VERSION_PATTERN = re.compile(r"^\d{1,4}\.\d{1,4}\.\d{1,4}$")
# Bilder nur aus dem eigenen Upload - eine fremde Adresse würde jedes Mitglied bei Dritten abrufen lassen.
IMAGE_URL = re.compile(r"^/api/static/uploads/[A-Za-z0-9][A-Za-z0-9_-]{0,150}\.(png|webp|jpg|jpeg|avif)" + UPLOAD_URL_VERSION + "$")
PUBLIC_FIELDS = ("id", "title", "text", "image_url", "version", "published_at")


def clean_title(value: Any) -> str:
    title = " ".join(str(value or "").split())
    if not title:
        raise ValueError("Die Überschrift fehlt.")
    if len(title) > TITLE_MAX:
        raise ValueError(f"Die Überschrift hat höchstens {TITLE_MAX} Zeichen.")
    return title


def clean_text(value: Any) -> str:
    # Absätze bleiben, doppelte Leerzeichen und leere Zeilen am Rand nicht.
    lines = [" ".join(line.split()) for line in str(value or "").strip().splitlines()]
    text = "\n".join(lines).strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    if not text:
        raise ValueError("Der Text fehlt.")
    if len(text) > TEXT_MAX:
        raise ValueError(f"Der Text hat höchstens {TEXT_MAX} Zeichen - zwei bis fünf Sätze reichen.")
    return text


def clean_version(value: Any) -> str | None:
    version = str(value or "").strip().removeprefix("v")
    if not version:
        return None
    if not VERSION_PATTERN.match(version):
        raise ValueError("Die Version sieht aus wie 1.140.0.")
    return version


def clean_image(value: Any) -> str | None:
    url = str(value or "").strip()
    if not url:
        return None
    if not IMAGE_URL.match(url):
        raise ValueError("Das Bild muss aus dem eigenen Upload kommen.")
    return url


def admin_view(doc: dict) -> dict:
    return {
        "id": doc["id"],
        "title": doc.get("title", ""),
        "text": doc.get("text", ""),
        "image_url": doc.get("image_url"),
        "version": doc.get("version"),
        "status": doc.get("status", "draft"),
        "created_at": doc.get("created_at"),
        "updated_at": doc.get("updated_at"),
        "published_at": doc.get("published_at"),
    }


def public_view(doc: dict) -> dict:
    return {key: doc.get(key) for key in PUBLIC_FIELDS}


def new_note(fields: dict, actor_id: str | None) -> dict:
    stamp = now_utc().isoformat()
    return {
        "id": new_id(),
        "title": clean_title(fields.get("title")),
        "text": clean_text(fields.get("text")),
        "image_url": clean_image(fields.get("image_url")),
        "version": clean_version(fields.get("version")),
        "status": "draft",
        "created_by": actor_id,
        "created_at": stamp,
        "updated_at": stamp,
        "published_at": None,
    }


def changes(fields: dict) -> dict:
    """Nur die mitgeschickten Felder, geprüft. Der Stand (Entwurf/frei) ändert sich nur über Freigeben/Zurückziehen."""
    cleaners = {"title": clean_title, "text": clean_text, "image_url": clean_image, "version": clean_version}
    update = {key: cleaners[key](value) for key, value in fields.items() if key in cleaners}
    update["updated_at"] = now_utc().isoformat()
    return update


async def audit(db, actor: dict, action: str, note_id: str) -> None:
    await db.audit_logs.insert_one({
        "id": new_id(), "action": f"member_update.{action}", "actor_id": actor.get("id"), "target_id": note_id,
        "data": {}, "created_at": now_utc().isoformat(),
    })


async def published(db, limit: int = PUBLIC_LIMIT) -> list[dict]:
    rows = await db[COLLECTION].find({"status": "published"}, {"_id": 0}).sort("published_at", -1).to_list(limit)
    return [public_view(row) for row in rows]
