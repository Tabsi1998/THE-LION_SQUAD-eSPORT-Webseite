"""Bilder und Videos in Chats, die nur Chat-Teilnehmer sehen.

Uploads für Galerie, Banner und News liegen öffentlich unter
/api/static/uploads - ohne Anmeldung abrufbar. Für private Chats passt das
nicht. Chat-Anhänge liegen deshalb in einem eigenen Verzeichnis und werden nur
über /api/chat-attachments ausgeliefert, nach derselben Rechteprüfung wie der
Chat, zu dem sie gehören.

Ablauf:
  1. hochladen      -> Status "pending", sichtbar nur für den Absender
  2. mit Nachricht  -> Status "attached", Kontext des Chats wird gespeichert
  3. nie gesendet   -> der Scheduler räumt nach PENDING_TTL auf
"""
from __future__ import annotations

import logging
import os
import pathlib
import uuid
from datetime import timedelta
from io import BytesIO
from typing import Any, Awaitable, Callable

from fastapi import HTTPException, UploadFile
from PIL import Image

from database import get_db
from models import new_id, now_utc
from services import wiring
from services.permissions import holds_area
from storage import PRIVATE_CHAT_DIR, ensure_directory

logger = logging.getLogger("tls-arena.chat-attachments")
# Bildprüfung (#415): ein noch ungeprüftes Bild sehen außer dem Absender nur, wer den Bereich Moderation hat.
SCAN_AREA = "moderation"


def _int_from_env(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


MAX_ATTACHMENTS_PER_MESSAGE = 4
MAX_CHAT_IMAGE_MB = _int_from_env("MAX_CHAT_IMAGE_UPLOAD_MB", 25)
MAX_CHAT_VIDEO_MB = _int_from_env("MAX_CHAT_VIDEO_UPLOAD_MB", 100)
MAX_CHAT_POSTER_MB = 5
CHAT_UPLOAD_RATE_LIMIT = _int_from_env("CHAT_UPLOAD_RATE_LIMIT", 60)
PENDING_TTL = timedelta(hours=24)
MESSAGE_COLLECTIONS = {
    "direct_messages": "sender_id",
    "team_chat_messages": "user_id",
    "tournament_chat_messages": "user_id",
    "match_chat_messages": "user_id",
}


def attachment_path(key: str | None) -> pathlib.Path | None:
    if not key or "/" in key or "\\" in key or ".." in key or key.startswith("."):
        return None
    return PRIVATE_CHAT_DIR / key


def public_attachment(doc: dict) -> dict:
    return {
        "id": doc["id"],
        "kind": doc.get("kind"),
        "mime": doc.get("mime"),
        "size": doc.get("size"),
        "width": doc.get("width"),
        "height": doc.get("height"),
        "url": f"/api/chat-attachments/{doc['id']}",
        "poster_url": f"/api/chat-attachments/{doc['id']}/poster" if doc.get("poster_key") else None,
        # Bildprüfung (#415): pending/review sieht nur der Absender, blocked niemand mehr.
        "scan_state": doc.get("scan_state") or "safe",
    }


def attachment_preview_text(attachments: list[dict] | None) -> str:
    """Kurztext für Benachrichtigungen, wenn eine Nachricht nur Anhänge hat."""
    items = attachments or []
    if not items:
        return ""
    if len(items) > 1:
        return f"[{len(items)} Anhänge]"
    return "[Video]" if items[0].get("kind") == "video" else "[Bild]"


def chat_message_preview(message: dict, limit: int) -> str:
    text = (message.get("message") or "")[:limit] or attachment_preview_text(message.get("attachments"))
    return text or ("[Sticker]" if message.get("sticker") else "")


def _write_private(filename: str, data: bytes) -> None:
    path = PRIVATE_CHAT_DIR / filename
    try:
        ensure_directory(PRIVATE_CHAT_DIR)
        path.write_bytes(data)
    except OSError as exc:
        logger.error("[chat-attachments] failed to write %s: %s", path, exc)
        raise HTTPException(status_code=500, detail="Upload-Speicher ist nicht beschreibbar.")


# Sticker und GIFs der Tastatur (#239): GIF und animiertes WebP bleiben, wie sie sind - ein Neukodieren
# würde die Animation wegwerfen. Geprüft wird trotzdem, dass es ein Bild ist und wie groß es ist.
ANIMATED_IMAGE_FORMATS = {"GIF": ("image/gif", ".gif"), "WEBP": ("image/webp", ".webp")}


def _keep_animated_image(data: bytes) -> dict | None:
    """Das Bild unverändert, wenn es ein GIF oder ein animiertes WebP ist; sonst None."""
    from services.image_upload import MAX_IMAGE_PIXELS

    try:
        with Image.open(BytesIO(data)) as img:
            img.verify()
        with Image.open(BytesIO(data)) as img:
            detected = (img.format or "").upper()
            if detected != "GIF" and not (detected == "WEBP" and getattr(img, "is_animated", False)):
                return None
            if img.width * img.height > MAX_IMAGE_PIXELS:
                raise HTTPException(status_code=413, detail="Bildauflösung ist zu groß")
            content_type, ext = ANIMATED_IMAGE_FORMATS[detected]
            return {"data": data, "content_type": content_type, "ext": ext, "width": img.width, "height": img.height}
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - kein Bild: der normale Weg nennt den Grund
        return None


async def _encode_uploaded_image(file: UploadFile, max_mb: int, *, keep_animated: bool = False) -> dict:
    from services.image_upload import _encode_image_bytes, _read_upload_limited

    data = await _read_upload_limited(file, max_mb * 1024 * 1024, max_mb)
    if keep_animated:
        kept = _keep_animated_image(data)
        if kept is not None:
            return kept
    suffix = pathlib.Path(file.filename or "").suffix.lower()
    return _encode_image_bytes(data, file.content_type or "", suffix, file.filename or "upload")


def _upload_kind(file: UploadFile) -> str:
    from services.image_upload import ALLOWED_IMAGE, ALLOWED_VIDEO, IMAGE_MIME_BY_EXT, VIDEO_MIME_ALIASES, VIDEO_MIME_BY_EXT

    declared = (file.content_type or "").split(";")[0].strip().lower()
    declared_video = VIDEO_MIME_ALIASES.get(declared, declared)
    suffix = pathlib.Path(file.filename or "").suffix.lower()
    if suffix in VIDEO_MIME_BY_EXT or declared_video in ALLOWED_VIDEO:
        return "video"
    if declared in ALLOWED_IMAGE or declared == "image/gif" or suffix in IMAGE_MIME_BY_EXT or suffix == ".gif":
        return "image"
    raise HTTPException(status_code=400, detail="Im Chat sind Bilder (PNG, JPG, WebP, GIF) und Videos (MP4, WebM, MOV) erlaubt.")


async def store_chat_upload(file: UploadFile, owner: dict, poster: UploadFile | None = None) -> dict:
    """Speichert einen Anhang als "pending". Erst eine Nachricht ordnet ihn einem Chat zu."""
    from services.image_upload import VIDEO_SNIFF_BYTES, _detect_video_upload, _write_upload_stream_limited

    kind = _upload_kind(file)
    stem = uuid.uuid4().hex
    poster_key = None
    if kind == "image":
        encoded = await _encode_uploaded_image(file, MAX_CHAT_IMAGE_MB, keep_animated=True)
        storage_key = f"{stem}{encoded['ext']}"
        _write_private(storage_key, encoded["data"])
        mime, size = encoded["content_type"], len(encoded["data"])
        width, height = encoded["width"], encoded["height"]
    else:
        head = await file.read(VIDEO_SNIFF_BYTES)
        if not head:
            raise HTTPException(status_code=400, detail="Leere Videodatei")
        suffix = pathlib.Path(file.filename or "").suffix.lower()
        mime, ext = _detect_video_upload(head, file.content_type or "", suffix)
        storage_key = f"{stem}{ext}"
        size = await _write_upload_stream_limited(
            file, PRIVATE_CHAT_DIR / storage_key, head,
            MAX_CHAT_VIDEO_MB * 1024 * 1024, MAX_CHAT_VIDEO_MB,
        )
        width = height = None
        if poster is not None and (poster.filename or poster.content_type):
            # Das Standbild erzeugt der Browser oder die App; im Container gibt es kein ffmpeg.
            encoded_poster = await _encode_uploaded_image(poster, MAX_CHAT_POSTER_MB)
            poster_key = f"{stem}-poster{encoded_poster['ext']}"
            _write_private(poster_key, encoded_poster["data"])
            width, height = encoded_poster["width"], encoded_poster["height"]

    now = now_utc().isoformat()
    doc = {
        "id": new_id(),
        "owner_id": owner["id"],
        "kind": kind,
        "mime": mime,
        "size": size,
        "width": width,
        "height": height,
        "storage_key": storage_key,
        "poster_key": poster_key,
        "original_filename": (file.filename or "")[:200],
        "status": "pending",
        "context": None,
        "created_at": now,
        "updated_at": now,
    }
    await get_db().chat_attachments.insert_one(dict(doc))
    if kind == "image":
        # Bildprüfung (#415): bis zum Ergebnis sieht nur der Absender das Bild.
        from services import media_scan

        try:
            scan = await media_scan.enqueue(get_db(), kind="chat", ref_id=doc["id"], owner_id=owner["id"], path=PRIVATE_CHAT_DIR / storage_key, context={"type": "chat"})
            doc["scan_state"] = "safe" if scan.get("state") == "failed" else (scan.get("state") or "pending")
        except Exception as exc:  # noqa: BLE001 - der Upload gilt; der Sammler holt die Prüfung nach
            logger.warning("[chat-attachments] Bildprüfung für %s nicht angestoßen: %s", doc["id"], exc)
    return public_attachment(doc)


async def claim_attachments(db, owner_id: str, attachment_ids: list[str] | None, context: dict) -> list[dict]:
    """Ordnet eigene, noch nicht gesendete Anhänge einer Nachricht zu.

    Fremde oder bereits gesendete Anhänge werden abgelehnt: sonst könnte man
    ein Bild aus einem Chat, den man sehen darf, in einen anderen weiterreichen.
    """
    ids = list(dict.fromkeys(item for item in (attachment_ids or []) if isinstance(item, str) and item))
    if not ids:
        return []
    if len(ids) > MAX_ATTACHMENTS_PER_MESSAGE:
        raise HTTPException(status_code=400, detail=f"Höchstens {MAX_ATTACHMENTS_PER_MESSAGE} Anhänge pro Nachricht.")
    query = {"id": {"$in": ids}, "owner_id": owner_id, "status": "pending"}
    rows = await db.chat_attachments.find(query, {"_id": 0}).to_list(len(ids))
    if len(rows) != len(ids):
        raise HTTPException(status_code=400, detail="Anhang nicht gefunden oder bereits gesendet.")
    result = await db.chat_attachments.update_many(
        query,
        {"$set": {"status": "attached", "context": context, "updated_at": now_utc().isoformat()}},
    )
    if result.modified_count != len(ids):
        raise HTTPException(status_code=409, detail="Anhang wurde gleichzeitig verwendet.")
    by_id = {row["id"]: row for row in rows}
    return [public_attachment({**by_id[item], "status": "attached"}) for item in ids]


# Wer den Team-, Turnier- oder Match-Chat lesen darf, wissen die Routen dieser Chats. Sie melden ihre Prüfung beim
# Import hier an (#1420) - so importiert dieser Dienst keine Route. Ohne Anmeldung sieht niemand den Anhang.
ChatAccess = Callable[[Any, dict, "dict | None"], Awaitable[bool]]
_CHAT_ACCESS: dict[str, ChatAccess] = {}
CHAT_KINDS = ("team", "tournament", "match")


def register_chat_access(kind: str, check: ChatAccess) -> None:
    _CHAT_ACCESS[kind] = check


def _chat_check(kind: str | None) -> ChatAccess | None:
    """Die Prüfung der Route; fehlt sie für einen Chat, einmal nachladen (services/wiring.py)."""
    if kind in CHAT_KINDS and kind not in _CHAT_ACCESS:
        wiring.ensure()
    return _CHAT_ACCESS.get(kind) if kind else None


async def can_read_chat(db, kind: str | None, context: dict, user: dict | None) -> bool:
    """Darf ``user`` den Team-, Turnier- oder Match-Chat lesen? Dieselbe Prüfung wie die Route des Chats - ``context``
    trägt ``team_id``, ``tournament_id`` bzw. ``match_id`` (eine Nachricht des Chats genügt). Meldungen (#1403) fragen
    hier, ob die meldende Person die gemeldete Nachricht überhaupt sehen konnte."""
    check = _chat_check(kind)
    return bool(user and check and await check(db, context, user))


async def can_access(attachment: dict, user: dict | None) -> bool:
    """Wer den Chat lesen darf, darf auch seine Anhänge sehen - niemand sonst."""
    # Bildprüfung (#415): bis zum Ergebnis nur Absender und Moderation; entfernt sieht hier niemand.
    scan_state = attachment.get("scan_state") or "safe"
    if scan_state == "blocked":
        return False
    if scan_state in ("pending", "review") and not (user and (user.get("id") == attachment.get("owner_id") or holds_area(user, SCAN_AREA))):
        return False
    if attachment.get("status") != "attached":
        return bool(user and user.get("id") == attachment.get("owner_id"))

    context = attachment.get("context") or {}
    kind = context.get("type")
    db = get_db()
    if kind == "direct":
        return bool(user and user.get("id") in (context.get("user_ids") or []))
    # Team-, Turnier- und Match-Chat: die Route des Chats entscheidet (``register_chat_access``).
    check = _chat_check(kind)
    return bool(check and await check(db, context, user))


def _remove_files(doc: dict) -> None:
    from services.image_variants import VARIANT_WIDTHS, variant_path

    for key in (doc.get("storage_key"), doc.get("poster_key")):
        path = attachment_path(key)
        if path is None:
            continue
        path.unlink(missing_ok=True)
        for width in VARIANT_WIDTHS:
            variant_path(path, width).unlink(missing_ok=True)


async def purge_stale_attachments(now=None) -> int:
    """Entfernt hochgeladene, aber nie gesendete Anhänge."""
    cutoff = ((now or now_utc()) - PENDING_TTL).isoformat()
    db = get_db()
    rows = await db.chat_attachments.find(
        {"status": "pending", "created_at": {"$lt": cutoff}}, {"_id": 0},
    ).to_list(500)
    for row in rows:
        _remove_files(row)
    if rows:
        await db.chat_attachments.delete_many({"id": {"$in": [row["id"] for row in rows]}})
    return len(rows)


async def delete_tournament_attachments(db, tournament_id: str, match_ids: list[str]) -> int:
    """Turnier löschen (#2111): Dateien und Einträge aus Turnier- und Match-Chat - die Nachrichten löscht der Aufrufer."""
    query = {"$or": [
        {"context.type": "tournament", "context.tournament_id": tournament_id},
        {"context.type": "match", "context.match_id": {"$in": match_ids}},
    ]}
    rows = await db.chat_attachments.find(query, {"_id": 0}).to_list(None)
    for row in rows:
        _remove_files(row)
    if rows:
        await db.chat_attachments.delete_many({"id": {"$in": [row["id"] for row in rows]}})
    return len(rows)


async def delete_team_attachments(db, team_id: str) -> int:
    """Aufgelöstes Team nach der Frist (#2128): Dateien und Einträge aus dem Team-Chat - die Nachrichten löscht der Aufrufer.
    Eine gesperrte Datei hält die übrigen nicht auf: ihr Eintrag bleibt, und der Fehler am Ende sagt dem Aufrufer, dass der
    nächste Lauf nötig ist."""
    query = {"context.type": "team", "context.team_id": team_id}
    rows = await db.chat_attachments.find(query, {"_id": 0}).to_list(None)
    done, failed = [], None
    for row in rows:
        try:
            _remove_files(row)
            done.append(row["id"])
        except OSError as exc:
            failed = exc
    if done:
        await db.chat_attachments.delete_many({"id": {"$in": done}})
    if failed:
        raise failed
    return len(done)


async def delete_user_attachments(db, user_id: str) -> int:
    """Kontolöschung: Dateien und Einträge weg, Nachrichten verlieren ihre Anhänge."""
    rows = await db.chat_attachments.find({"owner_id": user_id}, {"_id": 0}).to_list(None)
    for row in rows:
        _remove_files(row)
    await db.chat_attachments.delete_many({"owner_id": user_id})
    for collection, author_field in MESSAGE_COLLECTIONS.items():
        await db[collection].update_many({author_field: user_id}, {"$set": {"attachments": []}})
    return len(rows)
