"""Ein geprüftes Bild als öffentlichen Upload ablegen (#2634): derselbe Weg für den Bild-Upload und für Bilder, die der
Server selbst holt (Getränke der Strichliste aus Dolibarr).

Eigener Baustein neben ``services.image_upload``: der bleibt ein Blatt ohne Rückweg in die Funktionen (Wächter
``test_import_cycles_unit``), das Ablegen braucht aber Medienverwaltung und Bildprüfung.
"""
from __future__ import annotations

import logging
import pathlib
import uuid

from fastapi import HTTPException

from models import new_id, now_utc
from services.image_variants import schedule_variants
from storage import ensure_directory

logger = logging.getLogger("tls-arena.uploads")


async def store_public_image(db, encoded: dict, *, owner: dict, media_scope: str, filename_hint: str, directory: pathlib.Path) -> dict:
    """Ein neu kodiertes Bild (``image_upload._encode_image_bytes``) ablegen: eigener Dateiname, die kleineren Fassungen
    gleich mitbauen (#232), Eintrag in der Medienverwaltung und die Bildprüfung (#415).

    Gibt Adresse, Dateiname und Pfad zurück. Ist der Speicher nicht beschreibbar: 500. Scheitert nur der Eintrag in der
    Medienverwaltung oder das Anstoßen der Bildprüfung, gilt der Upload trotzdem (der Sammler holt die Prüfung nach)."""
    data = encoded["data"]
    filename = f"{uuid.uuid4().hex}{encoded['ext']}"
    path = directory / filename
    try:
        ensure_directory(directory)
        path.write_bytes(data)
    except OSError as exc:
        logger.error("[uploads] failed to write %s: %s", path, exc)
        raise HTTPException(status_code=500, detail="Upload-Speicher ist nicht beschreibbar. Bitte Docker-Volume/UPLOAD_DIR prüfen.")
    # Die kleineren Fassungen gleich mitbauen, damit nginx sie ab dem ersten Abruf von der Platte liefert (#232).
    schedule_variants(path)
    url = f"/api/static/uploads/{filename}"
    upload_id = new_id()
    try:
        await db.media_uploads.insert_one({
            "id": upload_id,
            "filename": filename,
            "url": url,
            "size": len(data),
            "original_size": encoded["original_size"],
            "width": encoded["width"],
            "height": encoded["height"],
            "original_width": encoded["original_width"],
            "original_height": encoded["original_height"],
            "original_filename": filename_hint,
            "mime": encoded["content_type"],
            "ext": encoded["ext"].lstrip("."),
            "media_type": "image",
            "owner_id": owner.get("id"),
            "owner_role": owner.get("role"),
            "media_scope": media_scope,
            "cutout": bool(encoded.get("cutout")),
            "created_at": now_utc().isoformat(),
            "updated_at": now_utc().isoformat(),
        })
    except Exception as exc:
        logger.warning("[uploads] media metadata write failed for %s: %s", filename, exc)
    await enqueue_upload_scan(db, upload_id, owner, path, url, media_scope, filename)
    return {"url": url, "filename": filename, "path": path, "upload_id": upload_id}


async def enqueue_upload_scan(db, upload_id: str, owner: dict, path: pathlib.Path, url: str, media_scope: str, filename: str) -> None:
    """Bildprüfung (#415): im Hintergrund; ein entferntes Bild verliert Avatar-, Banner- und Teamlogo-Verweise."""
    try:
        from services import media_scan

        await media_scan.enqueue(db, kind="upload", ref_id=upload_id, owner_id=owner.get("id"), path=path, url=url, context={"media_scope": media_scope})
    except Exception as exc:  # noqa: BLE001 - der Upload gilt; der Sammler holt die Prüfung nach
        logger.warning("[uploads] Bildprüfung für %s nicht angestoßen: %s", filename, exc)
