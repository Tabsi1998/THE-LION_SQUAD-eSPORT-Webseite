"""Phase F.2 + Phase G — Media Browser, Navigation Editor, SEO routes.

Endpoints:
  GET    /api/admin/media                       — list uploaded files
  DELETE /api/admin/media/{filename}            — delete uploaded file

  GET    /api/nav                               — public nav structure
  GET    /api/admin/nav                         — admin (with hidden items)
  PUT    /api/admin/nav                         — replace full nav structure

  GET    /sitemap.xml                           — search-engine sitemap
  GET    /robots.txt                            — search-engine robots
"""
import asyncio
import copy
import hashlib
import logging
import os
import re
from pathlib import Path
from typing import Any
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import Response

from services.mutation_lock import MutationLockBusy
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field

from database import get_db
from auth import get_current_user, get_optional_user, require_area
from models import new_id, now_utc
from services import account_erasure, image_variants, media_audit, reference_originals, shop_access, sponsor_images
from services.media_formats import PUBLIC_IMAGE_EXTS, PUBLIC_MEDIA_EXTS, PUBLIC_ORIGINAL_EXTS, PUBLIC_VIDEO_EXTS, bare_upload_url

logger = logging.getLogger(__name__)

UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", "/app/backend/uploads"))
PUBLIC_UPLOAD_DIR = UPLOAD_DIR / "public"
ADMIN_MEDIA_OWNER_ROLES = {"admin", "moderator", "tournament_admin", "club_admin", "superadmin"}
# Wo eine Datei verwendet wird, weiß ``services.media_audit`` (#1471): dieselbe Liste wie Kontolöschung und
# Bild-Migration, auch verschachtelte Felder, Adressen mit Zusatz und kleinere Fassungen.
MAX_REFERENCES = 20
# Eine Seite der Mediathek (#2122). Aufrufe ohne ``paged`` bekommen weiter eine Liste - eine noch offene ältere Seite, Skripte.
MEDIA_PAGE_DEFAULT = 60
MEDIA_PAGE_MAX = 200
MEDIA_UNPAGED_LIMIT = 500
MEDIA_SEARCH_MAX = 200
USAGE_SCOPES = {"unused", "duplicate"}
# „Ungenutzte löschen“ (#2122): Frisch Hochgeladenes bleibt - das Formular dazu ist vielleicht noch offen.
MEDIA_CLEANUP_DEFAULT_AGE_HOURS = 24
MEDIA_CLEANUP_LOWEST_AGE_HOURS = 1


def _cleanup_min_age_hours(raw: str | None) -> int:
    """Stunden aus der Umgebung. Ein Tippfehler verhindert keinen Start, und 0 schaltet den Schutz nicht ab."""
    if raw in (None, ""):
        return MEDIA_CLEANUP_DEFAULT_AGE_HOURS
    try:
        hours = int(raw)
    except ValueError:
        logger.warning("MEDIA_CLEANUP_MIN_AGE_HOURS ist keine ganze Zahl - es gelten %s Stunden", MEDIA_CLEANUP_DEFAULT_AGE_HOURS)
        return MEDIA_CLEANUP_DEFAULT_AGE_HOURS
    if hours < MEDIA_CLEANUP_LOWEST_AGE_HOURS:
        logger.warning("MEDIA_CLEANUP_MIN_AGE_HOURS ist zu klein - es gelten %s Stunden", MEDIA_CLEANUP_LOWEST_AGE_HOURS)
        return MEDIA_CLEANUP_LOWEST_AGE_HOURS
    return hours


MEDIA_CLEANUP_MIN_AGE_HOURS = _cleanup_min_age_hours(os.environ.get("MEDIA_CLEANUP_MIN_AGE_HOURS"))
MEDIA_CLEANUP_BATCH = 500
MEDIA_CLEANUP_RECHECK_EVERY = 50
UNDECIDED_SCANS = ("pending", "review", "blocked")

# ============= Media Browser =============
media_router = APIRouter(prefix="/api/media", tags=["media"])
admin_media_router = APIRouter(prefix="/api/admin/media", tags=["cms-admin"])


class RotateMediaBody(BaseModel):
    degrees: int = 90


class MediaCleanupBody(BaseModel):
    filenames: list[str] = Field(default_factory=list, max_length=MEDIA_CLEANUP_BATCH)


class DuplicateReplaceBody(BaseModel):
    keep: str = Field(min_length=1, max_length=200)


def _filename_from_media_value(value: Any) -> str | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    if raw.startswith(("http://", "https://")):
        raw = urlparse(raw).path or raw
    if not (
        raw.startswith("/api/static/uploads/")
        or raw.startswith("/static/uploads/")
        or raw.startswith("/uploads/")
        or raw.startswith("api/static/uploads/")
        or raw.startswith("static/uploads/")
        or raw.startswith("uploads/")
    ):
        return None
    name = Path(raw).name
    if not name or name.startswith(".") or Path(name).suffix.lower() not in PUBLIC_MEDIA_EXTS:
        return None
    return name


def _media_type_from_ext(ext: str) -> str:
    suffix = (ext or "").lower()
    if suffix in PUBLIC_VIDEO_EXTS:
        return "video"
    if suffix in PUBLIC_IMAGE_EXTS:
        return "image"
    if suffix in PUBLIC_ORIGINAL_EXTS:
        return "file"
    return "file"


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


async def _collect_media_usage(filenames: set[str]) -> dict[str, list[dict[str, Any]]]:
    """Dateiname → Verwendungen (höchstens ``MAX_REFERENCES`` je Datei) - ein Durchgang für alle Dateien."""
    usage: dict[str, list[dict[str, Any]]] = {name: [] for name in filenames}
    async for collection, doc, field, name, text in media_audit.iter_usages(get_db(), set(filenames)):
        if len(usage[name]) >= MAX_REFERENCES:
            continue
        ref = {
            "collection": collection,
            "field": field,
            "place": media_audit.place_label(collection, field),
            "label": media_audit.usage_label(collection, doc),
        }
        # Wer Medien pflegt, liest keine Chats: Von einer Nachricht erfährt er nur die Stelle, keine Kennung.
        if collection not in media_audit.MESSAGE_COLLECTIONS:
            ref["id"] = doc.get("id") or doc.get("slug")
        if text:
            ref["text_reference"] = True
        usage[name].append(ref)
    return usage


def _media_url(filename: str, meta: dict | None) -> str:
    """Die Adresse einer Datei - ein gedrehtes Bild mit seiner Version, damit es auch frisch gewählt gedreht erscheint."""
    url = f"/api/static/uploads/{filename}"
    version = (meta or {}).get("version")
    return media_audit.versioned_url(url, version) if version else url


def _media_candidates(requested_type: str, exclude_svg: bool = False) -> list[tuple[Path, os.stat_result]]:
    """Die Dateien der Mediathek auf der Platte, neueste zuerst."""
    if not UPLOAD_DIR.exists():
        return []
    paths: list[Path] = []
    for base in (PUBLIC_UPLOAD_DIR, UPLOAD_DIR):
        if base.exists():
            paths.extend([p for p in base.iterdir() if p.is_file()])
    paths = [p for p in paths if not p.name.startswith(".") and p.suffix.lower() in PUBLIC_MEDIA_EXTS]
    # Logos als SVG (#1952): die PNG-Fassung daneben gehört zum SVG und steht nicht als eigene Datei in der Mediathek.
    svg_stems = {p.stem for p in paths if p.suffix.lower() == ".svg"}
    paths = [p for p in paths if not (p.suffix.lower() == ".png" and p.stem in svg_stems)]
    if exclude_svg:
        paths = [p for p in paths if p.suffix.lower() != ".svg"]
    if requested_type in {"image", "images"}:
        paths = [p for p in paths if p.suffix.lower() in PUBLIC_IMAGE_EXTS]
    elif requested_type in {"video", "videos"}:
        paths = [p for p in paths if p.suffix.lower() in PUBLIC_VIDEO_EXTS]
    elif requested_type in {"media", "all-media"}:
        paths = [p for p in paths if p.suffix.lower() in (PUBLIC_IMAGE_EXTS | PUBLIC_VIDEO_EXTS)]
    entries = []
    for path in paths:
        try:
            entries.append((path, path.stat()))
        except OSError:
            continue  # in diesem Augenblick gelöscht
    return sorted(entries, key=lambda entry: entry[1].st_mtime, reverse=True)


def _duplicate_lookup(entries: list[tuple[Path, os.stat_result]], wanted: set[str]) -> dict[str, list[str]]:
    """Dateiname → alle Dateien mit demselben Inhalt. Gerechnet wird nur, wo eine gewünschte Datei gleich groß ist wie
    eine andere - die Prüfsumme einer großen Datei ist teuer."""
    by_size: dict[int, list[Path]] = {}
    for path, stat in entries:
        by_size.setdefault(stat.st_size, []).append(path)
    lookup: dict[str, list[str]] = {}
    for same_size_paths in by_size.values():
        if len(same_size_paths) < 2 or not wanted & {path.name for path in same_size_paths}:
            continue
        by_digest: dict[str, list[Path]] = {}
        for path in same_size_paths:
            try:
                by_digest.setdefault(_file_digest(path), []).append(path)
            except OSError:
                continue
        for same_content_paths in by_digest.values():
            if len(same_content_paths) < 2:
                continue
            names = sorted({path.name for path in same_content_paths})
            for name in names:
                lookup[name] = names
    return lookup


async def _media_rows(
    owner_id: str | None = None,
    include_untracked: bool = True,
    exclude_user_scope: bool = False,
    user_scope_only: bool = False,
    media_type_filter: str | None = None,
    search: str = "",
    exclude_svg: bool = False,
) -> tuple[list[dict], list[tuple[Path, os.stat_result]]]:
    """Alle Zeilen, die zur Anfrage passen, noch ohne Verwendung - die kostet und kommt nur für die gezeigte Seite dazu
    (``_add_usage``). Dazu die Dateien, die Duplikat-Prüfung braucht."""
    requested_type = str(media_type_filter or "").strip().lower()
    entries = _media_candidates(requested_type, exclude_svg)
    filenames = [path.name for path, _stat in entries]
    media_meta: dict[str, dict[str, Any]] = {}
    if filenames:
        meta_query: dict[str, Any] = {"filename": {"$in": filenames}}
        if owner_id:
            meta_query["owner_id"] = owner_id
        rows = await get_db().media_uploads.find(meta_query, {"_id": 0}).to_list(len(filenames))
        media_meta = {row["filename"]: row for row in rows if row.get("filename")}
    needle = search.strip().lower()
    items: list[dict] = []
    for p, stat in entries:
        meta = media_meta.get(p.name)
        if owner_id and not meta:
            continue
        if not include_untracked and not meta:
            continue
        media_scope = (meta.get("media_scope") or "legacy") if meta else "legacy"
        is_user_media = media_scope == "user" or (
            media_scope == "legacy" and meta and meta.get("owner_role") not in ADMIN_MEDIA_OWNER_ROLES
        )
        if user_scope_only and not is_user_media:
            continue
        if exclude_user_scope and is_user_media:
            continue
        inferred_media_type = _media_type_from_ext(p.suffix.lower())
        media_type = (meta.get("media_type") if meta else None) or inferred_media_type
        if requested_type in {"image", "images"} and media_type != "image":
            continue
        if requested_type in {"video", "videos"} and media_type != "video":
            continue
        if requested_type in {"media", "all-media"} and media_type not in {"image", "video"}:
            continue
        if requested_type in {"file", "files"} and media_type != "file":
            continue
        original_filename = meta.get("original_filename") if meta else None
        if needle and needle not in f"{p.name} {original_filename or ''}".lower():
            continue
        items.append({
            "filename": p.name,
            "url": _media_url(p.name, meta),
            "size": stat.st_size,
            "mtime": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            "ext": p.suffix.lower().lstrip("."),
            "media_type": media_type,
            "kind": media_type,
            "mime": meta.get("mime") if meta else None,
            "width": meta.get("width") if meta else None,
            "height": meta.get("height") if meta else None,
            "owner_id": meta.get("owner_id") if meta else None,
            "owner_role": meta.get("owner_role") if meta else None,
            "media_scope": media_scope,
            "original_filename": original_filename,
            "original_url": meta.get("original_url") if meta else None,
            "original_mime": meta.get("original_mime") if meta else None,
            "original_file_size": meta.get("original_file_size") if meta else None,
            "derived_from_filename": meta.get("derived_from_filename") if meta else None,
            "created_at": meta.get("created_at") if meta else None,
            "tracked": bool(meta),
            "kept_for_results": bool(meta.get("kept_for_results")) if meta else False,
            "usage_count": None,
            "references": [],
            "is_unused": None,
            "duplicate_count": 0,
            "duplicate_filenames": [],
        })
    return items, entries


async def _add_usage(items: list[dict], entries: list[tuple[Path, os.stat_result]], with_duplicates: bool = True) -> None:
    """Wo die Dateien verwendet werden und welche Duplikate sie haben - nur für diese Zeilen. Prüfsummen rechnet ein
    eigener Thread: Bei großen Dateien stünde sonst jede andere Anfrage still."""
    names = {item["filename"] for item in items}
    usage = await _collect_media_usage(names)
    duplicates = await asyncio.to_thread(_duplicate_lookup, entries, names) if with_duplicates else {}
    for item in items:
        refs = usage.get(item["filename"]) or []
        same = duplicates.get(item["filename"]) or []
        item.update({
            "usage_count": len(refs),
            "references": refs[:6],
            "is_unused": len(refs) == 0,
            "duplicate_count": len(same),
            "duplicate_filenames": same[:8],
        })


async def _list_media_items(*, limit: int | None = MEDIA_UNPAGED_LIMIT, include_usage: bool = False, **query) -> list[dict]:
    """Die Zeilen als Liste - für die Prüfung alle (``limit=None``), für Aufrufe ohne ``paged`` höchstens ``limit``."""
    items, entries = await _media_rows(**query)
    items = items if limit is None else items[:limit]
    if include_usage:
        await _add_usage(items, entries)
    return items


def _scope_matches(item: dict, scope: str) -> bool:
    if scope in ("", "all"):
        return True
    if scope == "unused":
        return bool(item.get("is_unused"))
    if scope == "duplicate":
        return (item.get("duplicate_count") or 0) > 1
    if scope == "untracked":
        return not item.get("tracked")
    return item.get("media_scope") == scope


async def _media_page(limit: int, offset: int, scope: str = "", include_usage: bool = False, **query) -> dict:
    """Eine Seite der Mediathek (#2122): Suche und Filter rechnet der Server über alle Dateien, nicht nur die ersten 500.
    Die Verwendung kommt nur für die gezeigte Seite dazu - außer der Filter hängt an ihr („ungenutzt“, „Duplikate“)."""
    items, entries = await _media_rows(**query)
    needs_usage_first = scope in USAGE_SCOPES
    if needs_usage_first:
        await _add_usage(items, entries)
    items = [item for item in items if _scope_matches(item, scope)]
    safe_limit = max(1, min(int(limit or MEDIA_PAGE_DEFAULT), MEDIA_PAGE_MAX))
    safe_offset = max(0, int(offset or 0))
    window = items[safe_offset:safe_offset + safe_limit]
    if include_usage and not needs_usage_first:
        await _add_usage(window, entries)
    return {
        "items": window,
        "total": len(items),
        "total_size": sum(int(item.get("size") or 0) for item in items),
        "limit": safe_limit,
        "offset": safe_offset,
    }


@media_router.get("")
async def list_media(
    type: str = "", q: str = "", paged: bool = False, limit: int = MEDIA_PAGE_DEFAULT, offset: int = 0,
    exclude_svg: bool = False, me: dict = Depends(get_current_user),
):
    """List uploaded media visible in the current user's media picker."""
    query = {"owner_id": me["id"], "include_untracked": False, "user_scope_only": True, "media_type_filter": type,
             "search": q[:MEDIA_SEARCH_MAX], "exclude_svg": exclude_svg}
    if paged:
        return await _media_page(limit, offset, **query)
    return await _list_media_items(**query)


@admin_media_router.get("")
async def admin_list_media(
    include_user_uploads: bool = False, include_usage: bool = False, type: str = "", q: str = "", scope: str = "",
    paged: bool = False, limit: int = MEDIA_PAGE_DEFAULT, offset: int = 0, exclude_svg: bool = False,
    me: dict = Depends(require_area("content")),
):
    """List CMS/admin files in the upload directory with metadata."""
    query = {"exclude_user_scope": not include_user_uploads, "media_type_filter": type, "search": q[:MEDIA_SEARCH_MAX],
             "exclude_svg": exclude_svg}
    if paged:
        return await _media_page(limit, offset, scope=scope, include_usage=include_usage, **query)
    return await _list_media_items(include_usage=include_usage, **query)


async def _unused_for_cleanup() -> list[dict]:
    """Was „Ungenutzte löschen“ anfassen darf (#2122) - frisch vom Server geprüft: Bilder und Videos der Redaktion, die
    nirgends stehen und nicht gerade erst hochgeladen wurden. Nie Uploads von Mitgliedern (sie sind deren Bibliothek),
    nie Dateien ohne Upload-Eintrag (Herkunft unbekannt), nie Kamera-Originale (sie gehören zur Vorschau eines Bilds)."""
    db = get_db()
    items, entries = await _media_rows(exclude_user_scope=True, include_untracked=False)
    newest = now_utc().timestamp() - MEDIA_CLEANUP_MIN_AGE_HOURS * 3600
    modified = {path.name: stat.st_mtime for path, stat in entries}
    items = [item for item in items if item["media_type"] in ("image", "video") and modified[item["filename"]] <= newest]
    await _add_usage(items, entries, with_duplicates=False)
    unused = [item for item in items if item["is_unused"]]
    referenced = await media_audit.still_referenced(db, {item["filename"] for item in unused})
    return [item for item in unused if item["filename"] not in referenced]


@admin_media_router.get("/unused")
async def admin_media_unused(me: dict = Depends(require_area("content"))):
    """Was „Ungenutzte löschen“ gerade löschen würde - die Rückfrage nennt Zahl und Größe."""
    unused = await _unused_for_cleanup()
    batch = unused[:MEDIA_CLEANUP_BATCH]
    return {
        "count": len(unused),
        "total_size": sum(int(item.get("size") or 0) for item in unused),
        # Was dieser Klick löscht: höchstens eine Runde. Zahl und Größe in der Rückfrage gehören zu dieser Liste.
        "filenames": [item["filename"] for item in batch],
        "batch_size": sum(int(item.get("size") or 0) for item in batch),
        "batch": MEDIA_CLEANUP_BATCH,
        "min_age_hours": MEDIA_CLEANUP_MIN_AGE_HOURS,
    }


@admin_media_router.post("/cleanup-unused")
async def admin_media_cleanup_unused(body: MediaCleanupBody, me: dict = Depends(require_area("content"))):
    """Löscht nur, was in der Rückfrage stand und auch jetzt noch ungenutzt ist: Der Server prüft erneut. Was inzwischen
    verwendet wird, bleibt und steht als ausgelassen in der Antwort. Die Sammelaktion steht im Protokoll."""
    db = get_db()
    still_unused = {item["filename"] for item in await _unused_for_cleanup()}
    deleted: list[str] = []
    skipped: list[str] = [name for name in dict.fromkeys(body.filenames) if name not in still_unused]
    pending = 0
    wanted = [name for name in dict.fromkeys(body.filenames) if name in still_unused]
    # Löschen dauert: Während eines großen Laufs kann jemand eine Datei einbauen. Darum vor jedem Stapel noch einmal fragen.
    for start in range(0, len(wanted), MEDIA_CLEANUP_RECHECK_EVERY):
        batch = wanted[start:start + MEDIA_CLEANUP_RECHECK_EVERY]
        shown = await media_audit.still_referenced(db, set(batch))
        for filename in batch:
            if filename in shown:
                skipped.append(filename)
                continue
            if await account_erasure.remove_upload(db, filename):
                pending += 1
            deleted.append(filename)
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "media.cleanup_unused", "actor_id": me.get("id"), "target_id": None,
        "data": {"deleted": deleted, "skipped": skipped, "file_pending": pending},
        "created_at": now_utc().isoformat(),
    })
    return {"ok": True, "deleted": len(deleted), "skipped": len(skipped), "file_pending": pending}


@admin_media_router.post("/duplicates/replace")
async def admin_media_replace_duplicates(body: DuplicateReplaceBody, me: dict = Depends(require_area("content"))):
    """Duplikat ersetzen (#2122): ``keep`` bleibt, jede Stelle, die eine inhaltsgleiche Kopie zeigt, zeigt danach auf
    ``keep``, die Kopie verschwindet. Ob die Dateien gleich sind, prüft der Server jetzt - nicht die Liste von vorhin.
    Kopien von Mitgliedern bleiben unangetastet: Das ist deren Bibliothek."""
    _media_file_path(body.keep)
    db = get_db()
    # Nur Uploads der Redaktion: Dateien ohne Upload-Eintrag haben unbekannte Herkunft, eine Datei aus der
    # Mitgliederverwaltung löscht deren Abgleich, und ein Mitglied kann seine Datei jederzeit selbst entfernen.
    items, entries = await _media_rows(exclude_user_scope=True, include_untracked=False)
    editable = {item["filename"] for item in items if not item["filename"].startswith(sponsor_images.PREFIX)}
    if body.keep not in editable:
        raise HTTPException(409, "Diese Datei lässt sich nicht behalten: Sie gehört einem Mitglied, kommt aus der Mitgliederverwaltung oder hat keinen Upload-Eintrag.")
    # Auch eine Prüfung, deren Adresse eine Version trägt, zählt.
    scan_url = rf"^{re.escape(bare_upload_url(f'/api/static/uploads/{body.keep}'))}(\?|#|$)"
    if await db.media_scans.find_one({"url": {"$regex": scan_url}, "state": {"$in": list(UNDECIDED_SCANS)}}, {"_id": 1}):
        raise HTTPException(409, "Diese Datei ist noch in der Bildprüfung. Bitte die Entscheidung abwarten.")
    same_content = await asyncio.to_thread(_duplicate_lookup, entries, {body.keep})
    copies = [name for name in same_content.get(body.keep, []) if name != body.keep and name in editable]
    if not copies:
        raise HTTPException(409, "Zu dieser Datei gibt es keine Kopien mehr.")
    meta = await db.media_uploads.find_one({"filename": body.keep}, {"_id": 0, "version": 1})
    target = _media_url(body.keep, meta)
    stamp = {"updated_at": now_utc().isoformat()}
    repointed = pending = 0
    for name in copies:
        repointed += await media_audit.repoint_usages(db, name, target, stamp)
        # Die Vorschau eines Kamera-Originals merkt sich ihre Quelle: Sie soll auf die bleibende Datei zeigen.
        await db.media_uploads.update_many(
            {"original_url": f"/api/static/uploads/{name}"},
            {"$set": {"original_url": f"/api/static/uploads/{body.keep}", "derived_from_filename": body.keep, **stamp}},
        )
    # Was nicht in den Verwendungsstellen steht, bleibt wie es ist - etwa die Map in einem gespeicherten Ergebnisblatt
    # (Snapshot). Solange so eine Stelle die Kopie zeigt, bleibt ihre Datei.
    kept = sorted(await media_audit.still_referenced(db, set(copies)))
    removed = [name for name in copies if name not in kept]
    # Für den Hinweis in der Mediathek: Ihn zu berechnen hieße, bei jedem Blättern alle Sammlungen zu lesen.
    await db.media_uploads.update_many({"filename": {"$in": kept}}, {"$set": {"kept_for_results": True, **stamp}})
    for name in removed:
        if await account_erasure.remove_upload(db, name):
            pending += 1
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "media.replace_duplicates", "actor_id": me.get("id"), "target_id": body.keep,
        "data": {"keep": body.keep, "removed": removed, "kept": kept, "references": repointed, "file_pending": pending},
        "created_at": stamp["updated_at"],
    })
    return {"ok": True, "removed": len(removed), "kept": kept, "references": repointed, "file_pending": pending}


@admin_media_router.get("/audit")
async def admin_media_audit(me: dict = Depends(require_area("content"))):
    """Return media-library health information for the admin media dashboard."""
    items = await _list_media_items(limit=None, exclude_user_scope=False, include_usage=True)
    db = get_db()
    by_scope: dict[str, int] = {}
    total_size = 0
    for item in items:
        by_scope[item.get("media_scope") or "legacy"] = by_scope.get(item.get("media_scope") or "legacy", 0) + 1
        total_size += int(item.get("size") or 0)
    duplicate_groups: dict[str, list[str]] = {}
    for item in items:
        names = item.get("duplicate_filenames") or []
        if len(names) > 1:
            duplicate_groups["|".join(names)] = names

    missing_meta_count = 0
    missing_meta: list[dict[str, Any]] = []
    async for row in db.media_uploads.find({}, {"_id": 0, "filename": 1, "url": 1, "media_scope": 1, "owner_id": 1, "created_at": 1}).sort("created_at", -1).limit(5000):
        filename = row.get("filename") or _filename_from_media_value(row.get("url"))
        if not filename:
            continue
        if not (PUBLIC_UPLOAD_DIR / filename).is_file() and not (UPLOAD_DIR / filename).is_file():
            missing_meta_count += 1
            if len(missing_meta) < 20:
                missing_meta.append(row)

    from services.media_audit import audit_image_references
    reference_audit = await audit_image_references(repair=False)
    return {
        "ok": True,
        "total": len(items),
        "total_size": total_size,
        "by_scope": by_scope,
        "unused": sum(1 for item in items if item.get("is_unused")),
        "untracked": sum(1 for item in items if not item.get("tracked")),
        "duplicate_files": sum(len(names) for names in duplicate_groups.values()),
        "duplicate_groups": len(duplicate_groups),
        "duplicate_examples": list(duplicate_groups.values())[:10],
        "metadata_missing_files": missing_meta_count,
        "metadata_missing_examples": missing_meta,
        "reference_summary": reference_audit.get("summary") or {},
        "reference_examples": reference_audit.get("examples") or {},
        "recent_uploads": sorted(items, key=lambda item: item.get("created_at") or item.get("mtime") or "", reverse=True)[:10],
        # Original-Bilder der Serien (#1933): privat abgelegt, gezählt aus der Datenbank - ohne Vollscan der Platte.
        "reference_originals": await reference_originals.media_summary(db),
    }


async def _clear_media_references(filename: str) -> tuple[int, int]:
    """Leert jedes Feld, das auf die Datei zeigt, auch verschachtelt. Bilder in Texten bleiben stehen und werden nur
    gezählt - einen Text schreibt die Mediathek nicht um."""
    db = get_db()
    candidates = {Path(filename).stem: filename}
    stamp = {"updated_at": now_utc().isoformat()}

    def change(value: Any) -> Any:
        return None if media_audit.canonical_name(value, candidates) == filename else value

    cleared = in_text = 0
    hits = [hit async for hit in media_audit.iter_usages(db, {filename})]
    for collection, doc, field, _name, text in hits:
        if text:
            in_text += 1
        elif await media_audit.rewrite_field(getattr(db, collection), doc["_id"], field, change, media_audit.stamp_for(collection, stamp)):
            cleared += 1
    return cleared, in_text


RULES_BUSY = "Ein Regelwerk mit dieser Datei wird gerade veröffentlicht. Bitte gleich noch einmal versuchen."


def _media_file_path(filename: str) -> Path:
    safe_name = Path(filename).name
    if safe_name != filename or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,180}", safe_name):
        raise HTTPException(400, "Ungültiger Dateiname.")
    if Path(safe_name).suffix.lower() not in PUBLIC_MEDIA_EXTS:
        raise HTTPException(404, "Datei nicht gefunden.")
    for base_dir in (PUBLIC_UPLOAD_DIR, UPLOAD_DIR):
        base = base_dir.resolve(strict=False)
        candidate = (base / safe_name).resolve(strict=False)
        try:
            candidate.relative_to(base)
        except ValueError:
            continue
        if candidate.exists() and candidate.is_file():
            return candidate
    raise HTTPException(404, "Datei nicht gefunden.")


def _rotate_file(path: Path, degrees: int) -> tuple[int, int]:
    """Dreht die Datei an Ort und Stelle und baut die kleineren Fassungen neu (#2122) - sonst zeigt jedes ``srcset`` weiter
    das alte Bild. Liefert die neuen Maße. Die Datei wird erst ersetzt, wenn das Speichern geklappt hat."""
    ext = path.suffix.lower()
    with Image.open(path) as source:
        if getattr(source, "is_animated", False):
            # Ein animierter Sticker wäre danach ein Standbild.
            raise HTTPException(400, "Animierte Bilder lassen sich hier nicht drehen.")
        rotated = ImageOps.exif_transpose(source).rotate(-degrees, expand=True)
    save_kwargs: dict[str, Any] = {}
    if ext in {".jpg", ".jpeg"}:
        rotated = rotated.convert("RGB")
        image_format = "JPEG"
        save_kwargs = {"quality": 88, "optimize": True}
    elif ext == ".png":
        rotated = rotated.convert("RGBA" if rotated.mode in ("RGBA", "LA", "P") else "RGB")
        image_format = "PNG"
        save_kwargs = {"optimize": True}
    else:
        if rotated.mode not in ("RGB", "RGBA"):
            rotated = rotated.convert("RGBA" if "A" in rotated.getbands() else "RGB")
        image_format = "WEBP"
        save_kwargs = {"quality": 88, "method": 6}
    temporary = path.with_name(f".{path.stem}-gedreht{path.suffix}")
    try:
        rotated.save(temporary, format=image_format, **save_kwargs)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    for width in image_variants.VARIANT_WIDTHS:
        image_variants.variant_path(path, width).unlink(missing_ok=True)
    image_variants.build_all_variants(path)
    return rotated.size


@admin_media_router.post("/{filename}/rotate")
async def admin_rotate_media(filename: str, body: RotateMediaBody, me: dict = Depends(require_area("content"))):
    """Dreht ein Bild an Ort und Stelle. Der Name bleibt - ein Link aus Newsletter oder Discord funktioniert weiter -, jede
    Stelle, die das Bild zeigt, bekommt die Version an die Adresse (#2122) und zeigt es sofort gedreht."""
    p = _media_file_path(filename)
    ext = p.suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(400, "Dieses Bildformat kann hier nicht gedreht werden.")
    if filename.startswith(sponsor_images.PREFIX):
        # Der nächste Abgleich holte das Bild unverändert zurück.
        raise HTTPException(409, "Dieses Bild kommt aus der Mitgliederverwaltung. Bitte dort ändern.")
    degrees = int(round((body.degrees or 0) / 90) * 90)
    if degrees % 360 == 0:
        stat = p.stat()
        return {"ok": True, "filename": filename, "url": f"/api/static/uploads/{filename}", "size": stat.st_size}
    # Drehen ändert die Datei selbst - eine veröffentlichte Regelversion zeigt aber, was damals galt (#1646). Unter der Sperre der Entwürfe,
    # die die Datei zeigen: Sonst würde einer davon genau jetzt veröffentlicht.
    try:
        async with media_audit.rule_draft_locks(get_db(), filename):
            frozen = await media_audit.frozen_usages(get_db(), filename)
            if frozen:
                raise HTTPException(409, media_audit.frozen_message(frozen, "drehen"))
            return await _rotate_and_stamp(filename, p, degrees, me)
    except MutationLockBusy:
        raise HTTPException(409, RULES_BUSY) from None


async def _rotate_and_stamp(filename: str, p: Path, degrees: int, me: dict) -> dict:
    try:
        width, height = await asyncio.to_thread(_rotate_file, p, degrees)
    except UnidentifiedImageError:
        raise HTTPException(400, "Ungültige Bilddatei.")
    except OSError:
        logger.warning("media rotate failed", exc_info=True)
        raise HTTPException(500, "Drehen fehlgeschlagen.")

    db = get_db()
    stat = p.stat()
    now = now_utc()
    updated_at = now.isoformat()
    version = int(now.timestamp())
    await db.media_uploads.update_many(
        {"filename": filename},
        {"$set": {"size": stat.st_size, "width": width, "height": height, "version": version, "updated_at": updated_at}},
    )
    references = await media_audit.stamp_version(db, filename, version, (width, height), {"updated_at": updated_at})
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "media.rotate", "actor_id": me.get("id"), "target_id": filename,
        "data": {"filename": filename, "degrees": degrees, "references": references},
        "created_at": updated_at,
    })
    return {
        "ok": True,
        "filename": filename,
        "url": media_audit.versioned_url(f"/api/static/uploads/{filename}", version),
        "size": stat.st_size,
        "width": width,
        "height": height,
        "version": version,
        "references": references,
        "updated_at": updated_at,
    }


@admin_media_router.delete("/{filename}")
async def admin_delete_media(filename: str, force: bool = False, me: dict = Depends(require_area("content"))):
    """Delete a file from upload dir. Path-traversal protected.

    Eine verwendete Datei nur mit ``force`` (#1471): Die Mediathek fragt vorher nach. Das gilt auch für Stellen außerhalb
    der Verwendungsstellen, etwa die Map in einem gespeicherten Ergebnisblatt (#2122) - dafür liest dieser Klick alle
    Sammlungen, außer eine bekannte Stelle hat die Frage schon beantwortet. Erst werden die Bildfelder geleert, die auf
    sie zeigen, dann die Datei gelöscht - scheitert das, holt der Aufräum-Job es nach. Jede Löschung steht im Protokoll."""
    _media_file_path(filename)
    db = get_db()
    # Auch mit Bestätigung nicht: eine veröffentlichte Regelversion zeigt die Datei weiter (#1646). Unter der Sperre der Entwürfe, die sie zeigen.
    try:
        async with media_audit.rule_draft_locks(db, filename):
            frozen = await media_audit.frozen_usages(db, filename)
            if frozen:
                raise HTTPException(409, media_audit.frozen_message(frozen, "löschen"))
            return await _delete_checked(db, filename, force, me)
    except MutationLockBusy:
        raise HTTPException(409, RULES_BUSY) from None


async def _delete_checked(db, filename: str, force: bool, me: dict) -> dict:
    if not force:
        usage = (await _collect_media_usage({filename}))[filename]
        if usage:
            places = ", ".join(sorted({ref["place"] for ref in usage}))
            raise HTTPException(409, f"Die Datei wird noch verwendet ({places}). Zum Löschen bitte bestätigen.")
        elsewhere = (await media_audit.referenced_in(db, {filename})).get(filename)
        if elsewhere:
            places = ", ".join(sorted({media_audit.other_place_label(collection) for collection in elsewhere}))
            raise HTTPException(409, f"Die Datei wird noch gezeigt ({places}). Zum Löschen bitte bestätigen.")
    cleared_refs, text_refs = await _clear_media_references(filename)
    error = await account_erasure.remove_upload(db, filename)
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "media.delete", "actor_id": me.get("id"), "target_id": filename,
        "data": {"filename": filename, "force": force, "cleared_references": cleared_refs,
                 "text_references": text_refs, "file_pending": bool(error)},
        "created_at": now_utc().isoformat(),
    })
    return {
        "ok": True, "cleared_references": cleared_refs, "text_references": text_refs, "file_pending": bool(error),
    }


# ============= Navigation Editor =============
NAV_DOC_ID = "main_nav"
SHOP_NAV_KEY = "shop"

DEFAULT_NAV = {
    "id": NAV_DOC_ID,
    "items": [
        {"key": "home", "to": "/", "label": "Start", "visible": True, "order": 0},
        {"key": "news", "to": "/news", "label": "News", "visible": True, "order": 1},
        {"key": "events", "to": "/events", "label": "Events", "visible": True, "order": 2},
        {"key": "club", "to": "/about", "label": "Verein", "visible": True, "order": 3, "children": [
            {"key": "about", "to": "/about", "label": "Über uns", "visible": True},
            {"key": "board", "to": "/board", "label": "Vorstand", "visible": True},
            {"key": "partners", "to": "/partners", "label": "Partner", "visible": True},
            {"key": "sponsors", "to": "/sponsors", "label": "Sponsoren", "visible": True},
            {"key": "members", "to": "/members", "label": "Vereinsmitglieder", "visible": True},
            {"key": "join", "to": "/membership/join", "label": "Mitglied werden", "visible": True},
            {"key": "gallery", "to": "/galerie", "label": "Galerie", "visible": True},
            {"key": "references", "to": "/references", "label": "Referenzen", "visible": True},
            # Vereinsinhalte wohnen seit #2059 in „Mein Bereich“ - unter Verein steht für Mitglieder nur der Weg dorthin.
            {"key": "my-club", "to": "/mein-bereich/verein", "label": "Mein Bereich", "visible": True, "member_only": True},
        ]},
        {"key": "esports", "to": "/esports", "label": "eSports", "visible": True, "order": 4, "children": [
            {"key": "esports_overview", "to": "/esports", "label": "Übersicht", "visible": True},
            {"key": "tournaments", "to": "/tournaments", "label": "Turniere", "visible": True},
            # Liga (#2122 NW7): im Editor aus- und umbenennbar; auf der Website nur, solange eine Season sichtbar ist.
            {"key": "league", "to": "/liga", "label": "Liga", "visible": True},
            {"key": "fastlap", "to": "/fastlap", "label": "Fast Lap", "visible": True},
        ]},
        # Community (#1143): dieselbe Gruppe wie der Tab in der App - Chats (nur mit Konto), Teams, Spieler und die
        # Bestenlisten Jahreswertung und Erfolge. Ein Name: „Erfolge“. Ohne „Übersicht“ (#1270): /community öffnet den
        # ersten Reiter der gemeinsamen Reiterleiste.
        {"key": "community", "label": "Community", "visible": True, "order": 5, "children": [
            {"key": "chats", "to": "/messages", "label": "Chats", "visible": True, "auth_only": True},
            {"key": "servers", "to": "/servers", "label": "Server", "visible": True},
            {"key": "players", "to": "/players", "label": "Community-Spieler", "visible": True},
            {"key": "community_teams", "to": "/teams", "label": "Teams", "visible": True},
            {"key": "season", "to": "/seasons/current", "label": "Jahreswertung", "visible": True},
            {"key": "achievements", "to": "/achievements", "label": "Erfolge", "visible": True},
        ]},
        {"key": "contact", "to": "/contact", "label": "Kontakt", "visible": True, "order": 6},
        # Shop (#1712): steht nur im Menü, wenn der Shop für die Person sichtbar ist (Stufe, ``shop_access``) - der
        # Server lässt ihn sonst weg. Im Editor aus- und umbenennbar wie jeder Eintrag.
        {"key": SHOP_NAV_KEY, "to": "/shop", "label": "Shop", "visible": True, "order": 7},
        # FAQ (#2448, Fabian 16.11.): letzter Eintrag rechts in der Hauptleiste, am Handy im Menü. Ersetzt „Hilfe“ unter
        # „Community“ (#2295); gespeicherte Menüs bekommen den Punkt von selbst dazu.
        {"key": "faq", "to": "/faq", "label": "FAQ", "visible": True, "order": 8},
    ],
}

RETIRED_NAV_CHILD_KEYS = {
    # Jahreswertung und Erfolge stehen seit #1143 unter Community - gespeicherte Menüs verlieren sie hier.
    "esports": {"teams", "references", "achievements", "season"},
    # „Werte & Ziele“ ist seit #1253 ein Abschnitt von „Über uns“ (/values leitet auf /about#werte weiter).
    "club": {"values"},
    # „Hilfe“ (#2295) steht seit #2448 als „FAQ“ in der Hauptleiste. Die Verteilerseite „Übersicht“ gibt es seit #1270
    # nicht mehr - die Community-Seiten tragen eine Reiterleiste.
    "community": {"members", "join", "help", "community_overview"},
}

# Alte Beschriftungen, die es nicht mehr gibt: ein Name für die Erfolge (#1143).
NAV_RENAMED_LABELS = {"achievements": {"Achievements": "Erfolge"}, "home": {"Home": "Start"}}

NAV_LABEL_REPLACEMENTS = {
    "Ue" + "bersicht": "Übersicht",
    "ue" + "bersicht": "Übersicht",
    "Ue" + "ber uns": "Über uns",
    "ue" + "ber uns": "Über uns",
}


def _normalize_nav_label(label: Any) -> Any:
    if not isinstance(label, str):
        return label
    return NAV_LABEL_REPLACEMENTS.get(label, label)


def _normalize_nav_item_labels(item: dict) -> dict:
    copy = dict(item)
    if "label" in copy:
        copy["label"] = _normalize_nav_label(copy.get("label"))
    if copy.get("children"):
        copy["children"] = [_normalize_nav_item_labels(child) for child in copy["children"]]
    return copy


async def seed_default_nav():
    db = get_db()
    existing = await db.cms_nav.find_one({"id": NAV_DOC_ID})
    if not existing:
        await db.cms_nav.insert_one({**DEFAULT_NAV, "updated_at": now_utc().isoformat()})
    else:
        normalized = _normalize_nav_doc(existing)
        if normalized.get("items") != existing.get("items"):
            await db.cms_nav.update_one(
                {"id": NAV_DOC_ID},
                {"$set": {"items": normalized["items"], "updated_at": now_utc().isoformat()}},
            )


nav_router = APIRouter(prefix="/api/nav", tags=["cms"])


def _filter_visible(items: list[dict]) -> list[dict]:
    out = []
    for it in items:
        if it.get("visible") is False:
            continue
        copy = {k: v for k, v in it.items() if k != "children"}
        if it.get("children"):
            copy["children"] = _filter_visible(it["children"])
        out.append(copy)
    return out


def _sorted_children(children: list[dict]) -> list[dict]:
    """Die gespeicherte Reihenfolge der Unterpunkte (#2122 NW6): je Kind ``order``. Ein Unterpunkt ohne gespeicherte
    Stelle (neu dazugekommen) steht an seiner Stelle aus der Vorgabe."""
    def key(pair):
        index, child = pair
        order = child.get("order")
        return (order if isinstance(order, (int, float)) and not isinstance(order, bool) else index, index)
    return [child for _, child in sorted(enumerate(children), key=key)]


def _merge_nav_item(current: dict, default: dict) -> dict:
    merged = {**default, **current}
    if "label" in merged:
        merged["label"] = _normalize_nav_label(merged.get("label"))
        key = default.get("key") or current.get("key")
        merged["label"] = NAV_RENAMED_LABELS.get(key, {}).get(merged["label"], merged["label"])
        # Ein Menüpunkt braucht einen Namen (#2122 NW7): leer heißt der Name aus der Vorgabe.
        if not str(merged["label"] or "").strip() and default.get("label"):
            merged["label"] = default["label"]
    parent_key = default.get("key") or default.get("to") or default.get("label")
    default_children = default.get("children") or []
    current_children = current.get("children") or []
    if default_children:
        current_by_key = {c.get("key") or c.get("to") or c.get("label"): c for c in current_children}
        merged_children = []
        for child_default in default_children:
            key = child_default.get("key") or child_default.get("to") or child_default.get("label")
            merged_children.append(_merge_nav_item(current_by_key.pop(key, {}), child_default))
        retired = RETIRED_NAV_CHILD_KEYS.get(parent_key, set())
        merged_children.extend(
            _normalize_nav_item_labels(child) for key, child in current_by_key.items()
            if key not in retired
        )
        merged["children"] = _sorted_children(merged_children)
    else:
        merged.pop("children", None)
    return merged


def _normalize_nav_doc(doc: dict) -> dict:
    current_items = doc.get("items") or []
    current_by_key = {it.get("key") or it.get("to") or it.get("label"): it for it in current_items}
    normalized = []
    for default_item in DEFAULT_NAV["items"]:
        key = default_item.get("key") or default_item.get("to") or default_item.get("label")
        normalized.append(_merge_nav_item(current_by_key.pop(key, {}), default_item))
    normalized.extend(_normalize_nav_item_labels(item) for item in current_by_key.values())
    return {**doc, "id": NAV_DOC_ID, "items": normalized}


@nav_router.get("")
async def public_nav(user: dict | None = Depends(get_optional_user)):
    db = get_db()
    doc = await db.cms_nav.find_one({"id": NAV_DOC_ID}, {"_id": 0}) or DEFAULT_NAV
    doc = _normalize_nav_doc(doc)
    items = sorted(doc.get("items", []), key=lambda x: x.get("order", 0))
    shop = await shop_access.can_view_shop(db, user)
    if not shop:
        # Der Shop verrät nicht, dass es ihn gibt (#1706): ohne Zugang kein Eintrag - entschieden je Anfrage.
        items = [item for item in items if item.get("key") != SHOP_NAV_KEY]
    # `shop` sagt dem Warenkorb im Kopf, ob er fragen darf (#3134) - auch wenn der Eintrag im Menü ausgeblendet ist.
    # Ohne Zugang fragt er nicht und es gibt keine 404 auf jeder Seite.
    return {"items": _filter_visible(items), "shop": shop}


admin_nav_router = APIRouter(prefix="/api/admin/nav", tags=["cms-admin"])


@admin_nav_router.get("")
async def admin_get_nav(me: dict = Depends(require_area("content"))):
    db = get_db()
    doc = await db.cms_nav.find_one({"id": NAV_DOC_ID}, {"_id": 0}) or DEFAULT_NAV
    return _normalize_nav_doc(doc)


class NavBody(BaseModel):
    items: list[Any]


@admin_nav_router.put("")
async def admin_put_nav(body: NavBody, me: dict = Depends(require_area("content"))):
    db = get_db()
    normalized = _normalize_nav_doc({"id": NAV_DOC_ID, "items": body.items})
    await db.cms_nav.update_one(
        {"id": NAV_DOC_ID},
        {"$set": {"id": NAV_DOC_ID, "items": normalized["items"], "updated_at": now_utc().isoformat()}},
        upsert=True,
    )
    doc = await db.cms_nav.find_one({"id": NAV_DOC_ID}, {"_id": 0})
    return _normalize_nav_doc(doc or DEFAULT_NAV)


@admin_nav_router.post("/reset")
async def admin_reset_nav(me: dict = Depends(require_area("content"))):
    """Zurücksetzen (#2122 NW7): Reihenfolge, Namen und Sichtbarkeit wie in der Vorgabe."""
    db = get_db()
    stamp = now_utc().isoformat()
    await db.cms_nav.update_one(
        {"id": NAV_DOC_ID},
        {"$set": {"id": NAV_DOC_ID, "items": copy.deepcopy(DEFAULT_NAV["items"]), "updated_at": stamp}},
        upsert=True,
    )
    await db.audit_logs.insert_one({"id": new_id(), "action": "nav.reset", "actor_id": me.get("id"), "target_id": NAV_DOC_ID,
                                    "data": {}, "created_at": stamp})
    return _normalize_nav_doc(await db.cms_nav.find_one({"id": NAV_DOC_ID}, {"_id": 0}) or DEFAULT_NAV)


# ============= SEO — robots.txt =============
seo_router = APIRouter(tags=["seo"])


@seo_router.get("/api/robots.txt")
@seo_router.get("/robots.txt")
async def robots():
    from services.outbound_guard import staging_mode

    if staging_mode():
        # Staging (#1684): für Suchmaschinen und KI-Crawler komplett gesperrt.
        return Response(content="User-agent: *\nDisallow: /\n", media_type="text/plain",
                        headers={"X-Robots-Tag": "noindex, nofollow"})
    db = get_db()
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    base = (branding.get("domain") or "").rstrip("/") or os.environ.get("PUBLIC_URL", "").rstrip("/")
    if base and not base.startswith(("http://", "https://")):
        base = "https://" + base
    private_rules = [
        "Allow: /",
        "Allow: /api/static/uploads/",
        "Allow: /api/manifest.webmanifest",
        "Allow: /api/seo/preview",
        "Allow: /api/seo/meta",
        "Disallow: /admin/",
        "Disallow: /dashboard",
        "Disallow: /display/",
        "Disallow: /members/area",
        "Disallow: /members/benefits",
        "Disallow: /members/documents",
        "Disallow: /members/membership",
        "Disallow: /members/news",
        "Disallow: /einstellungen",
        "Disallow: /mein-bereich",
        "Disallow: /my/",
        "Disallow: /privacy-account",
        "Disallow: /profile",
        "Disallow: /setup",
        "Disallow: /api/",
        "Disallow: /login",
        "Disallow: /register",
        "Disallow: /forgot-password",
        "Disallow: /reset-password",
        "Disallow: /membership/apply",
        "Disallow: /matches/",
        "Disallow: /players",
    ]
    search_agents = [
        "Googlebot",
        "Google-InspectionTool",
        "GoogleOther",
        "Bingbot",
        "DuckDuckBot",
        "Applebot",
        "OAI-SearchBot",
        "ChatGPT-User",
        "Claude-SearchBot",
        "Claude-User",
        "PerplexityBot",
        "Perplexity-User",
    ]
    training_agents = [
        "GPTBot",
        "Google-Extended",
        "ClaudeBot",
        "anthropic-ai",
        "CCBot",
    ]
    body = [
        "User-agent: *",
        *private_rules,
        "",
    ]
    for agent in search_agents:
        body.extend([f"User-agent: {agent}", *private_rules, ""])
    for agent in training_agents:
        body.extend([f"User-agent: {agent}", "Disallow: /", ""])
    body.extend([
        f"Sitemap: {base}/sitemap.xml" if base else "Sitemap: /sitemap.xml",
        f"Sitemap: {base}/sitemap-news.xml" if base else "Sitemap: /sitemap-news.xml",
    ])
    return Response(content="\n".join(body).strip() + "\n", media_type="text/plain")


# ============= JSON-LD endpoint per CMS page =============
seo_meta_router = APIRouter(prefix="/api/seo", tags=["seo"])


async def page_meta(slug: str):
    """Return SEO JSON-LD + meta-tags hint for a public page (used by frontend)."""
    db = get_db()
    page = await db.cms_pages.find_one({"slug": slug, "is_published": {"$ne": False}}, {"_id": 0})
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    if not page:
        raise HTTPException(404, "Seite nicht gefunden.")
    org_name = branding.get("club_name") or "THE LION SQUAD - eSPORTS"
    base = (branding.get("domain") or os.environ.get("PUBLIC_URL", "")).strip().rstrip("/")
    if base and not base.startswith(("http://", "https://")):
        base = "https://" + base
    canonical = f"{base}/{slug}".rstrip("/") if base else f"/{slug}"
    image = (
        branding.get("share_banner_url")
        or branding.get("logo_url")
        or branding.get("logo_light_url")
        or branding.get("logo_dark_url")
        or branding.get("mascot_url")
        or "/assets/brand/og-default.png"
    )
    if image and not image.startswith(("http://", "https://")) and base:
        image = f"{base}{image if image.startswith('/') else '/' + image}"
    json_ld = {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": page["title"],
        "description": page.get("meta_description") or page.get("title"),
        "url": canonical,
        "image": image,
        "isPartOf": {
            "@type": "WebSite",
            "name": org_name,
            "url": base,
        },
    }
    return {
        "title": f"{page['title']} · {org_name}",
        "description": page.get("meta_description") or page["title"],
        "canonical": canonical,
        "image": image,
        "site_name": org_name,
        "type": "website",
        "json_ld": json_ld,
    }
