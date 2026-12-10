"""Externe Serien (#1741): Spur und Serie anlegen, bearbeiten und archivieren - Bereich Redaktion („content“).

Eine **Spur** ist die Klammer (etwa eine Rennliga mit ihrer Bezeichnung „F1“), eine **Serie** eine Saison dieser Spur
in einer Stufe. Gelöscht wird nichts: Spur und Serie werden archiviert und lassen sich zurückholen. Regeln kommen als
Kopie einer Punkteschema-Vorlage (``services/reference_series.py``); ändert sich eine Regel, steigt ``rules_version``,
das Adminprotokoll hält Alt- und Neu-Stand fest, der abgelöste Stand bleibt je Version in ``rules_history``, und die
gespeicherten Stände werden neu gerechnet (Entscheidung 4).

Öffentliche Seiten (``/references/series/<spur>/<saison>``) und Termine, Teilnehmer, Ergebnisse und Captains kommen in
eigenen Paketen dazu (#1742 ff.); sie hängen ihre Routen an diesen Router.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from auth import require_area
from database import get_db
from models import (
    ReferenceLineageCreate,
    ReferenceLineageUpdate,
    ReferenceSeriesCreate,
    ReferenceSeriesUpdate,
    new_id,
    now_utc,
)
from services import (
    game_usage, read_spellings, reference_running_cache, reference_series, season_close, series_kinds, series_logo,
    series_partners,
)
from services.dolibarr_policy import club_today
from services.own_teams import clean_teams, own_teams, team_conflicts
from services.series_identity import normalize_name
from services.reference_series_access import SeriesAccess, require_series_editor
from services.scoring_rules import normalize_rules
from services.slug_utils import apply_slug_history, slug_source_for_update, slugify, unique_slug

# Jeder schreibende Aufruf leert den Cache der laufenden Saisons (#1753, Startseite).
router = APIRouter(prefix="/api/reference-series", tags=["reference-series"],
                   dependencies=[Depends(reference_running_cache.reset_after_write)])

LINEAGE_NULLABLE = {"organizer", "label", "game_id", "game_name", "external_url", "description", "tier_order",
                    "result_image_template", "logo_url"}
SERIES_NULLABLE = {"tier", "title", "default_weekday", "default_time", "team_name", "official_table_url",
                   "external_url", "description", "reference_id", "season_result", "result_image_template",
                   "weekend", "cancelled_on", "cancel_reason", "successor_id", "logo_url", "planned_rounds"}
SLUG_FALLBACK = "serie"


def _rules(raw: dict) -> dict:
    try:
        return normalize_rules(raw)
    except ValueError as exc:
        raise HTTPException(422, f"Regeln: {exc}") from exc


def _completed(stored) -> dict | None:
    """Gespeicherte Regeln mit den Standards neuer Felder - ``None``, wenn sie sich nicht mehr anwenden lassen."""
    try:
        return normalize_rules(stored or {})
    except ValueError:
        return None


async def _check_game(db, game_id: str | None, current: str | None = None) -> None:
    if game_id and not await db.games.find_one({"id": game_id}, {"_id": 1}):
        raise HTTPException(404, "Spiel nicht gefunden.")
    if await game_usage.chosen_is_archived(db, game_id, current):
        raise HTTPException(422, game_usage.ARCHIVED_DETAIL)


async def _check_reference(db, reference_id: str | None) -> None:
    if reference_id and not await db.references.find_one({"id": reference_id}, {"_id": 1}):
        raise HTTPException(404, "Referenz nicht gefunden.")


async def _lineage(db, lineage_id: str) -> dict:
    found = await db.reference_lineages.find_one({"id": lineage_id}, {"_id": 0})
    if not found:
        raise HTTPException(404, "Spur nicht gefunden.")
    return found


async def _series(db, series_id: str) -> dict:
    found = await db.reference_series.find_one({"id": series_id}, {"_id": 0})
    if not found:
        raise HTTPException(404, "Serie nicht gefunden.")
    return found


async def _season_slug(db, lineage_id: str, season: str, tier: str | None, current_id: str | None = None) -> str:
    """Adresse der Saison innerhalb der Spur: aus Saison und Stufe, bei Gleichheit mit Zähler (2026, 2026-2 …)."""
    base = slugify(" ".join(part for part in (season, tier) if part), fallback="saison", max_length=60)
    candidate, suffix = base, 2
    while True:
        query = {"lineage_id": lineage_id, "season_slug": candidate}
        if current_id:
            query["id"] = {"$ne": current_id}
        if not await db.reference_series.find_one(query, {"_id": 1}):
            return candidate
        candidate, suffix = f"{base}-{suffix}", suffix + 1


def _stamp(me: dict) -> dict:
    return {"updated_at": now_utc().isoformat(), "updated_by": me["id"]}


# ---------------------------------------------------------------- Übersicht und Vorlagen
@router.get("/admin")
async def admin_overview(me: dict = Depends(require_area("content"))):
    """Alle Spuren mit ihren Serien (auch archivierte), die Punkteschema-Vorlagen und die Standard-Regeln - eine Abfrage
    für die Seite."""
    db = get_db()
    lineages = await db.reference_lineages.find({}, {"_id": 0}).to_list(None)
    series = await db.reference_series.find({}, {"_id": 0}).to_list(None)
    by_lineage: dict[str, list[dict]] = {}
    for item in sorted(series, key=lambda row: (row.get("season_slug") or ""), reverse=True):
        by_lineage.setdefault(item.get("lineage_id"), []).append(item)
    for lineage in lineages:
        lineage["series"] = sorted(by_lineage.get(lineage["id"], []), key=lambda row: row.get("status") == "archived")
    lineages.sort(key=lambda row: (bool(row.get("is_archived")), row.get("order_index") or 0,
                                   str(row.get("title") or "").casefold()))
    # #2024: dazu das Art-Profil je Art (Felder, Begriffe, Standardregeln, Vorlagen) - ``default_rules`` bleibt für
    # ältere Leser die allgemeine Vorgabe.
    return {"lineages": lineages, "points_schemes": await reference_series.complete_schemes(db),
            "default_rules": normalize_rules({}), "kind_profiles": series_kinds.all_profiles()}


@router.get("/admin/points-schemes")
async def admin_points_schemes(me: dict = Depends(require_area("content"))):
    return {"schemes": await reference_series.complete_schemes(get_db())}


# ---------------------------------------------------------------- Spur
@router.post("/admin/lineages")
async def create_lineage(body: ReferenceLineageCreate, me: dict = Depends(require_area("content"))):
    db = get_db()
    doc = body.model_dump()
    series_kinds.check_new_kind(doc.get("kind"))  # #2025: keine neue Team-Liga
    await _check_game(db, doc.get("game_id"))
    await series_logo.check(db, doc.get("logo_url"))  # #2014: nur aus der Mediathek
    await series_partners.clean(db, doc)  # #1934: Partner mit Rolle
    doc["slug"] = await unique_slug(db.reference_lineages, doc.get("slug") or doc["title"], fallback=SLUG_FALLBACK)
    now = now_utc().isoformat()
    doc.update({"id": new_id(), "slug_history": [], "is_archived": False, "archived_at": None,
                "created_at": now, "created_by": me["id"], **_stamp(me)})
    await db.reference_lineages.insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.patch("/admin/lineages/{lineage_id}")
async def update_lineage(lineage_id: str, body: ReferenceLineageUpdate, me: dict = Depends(require_area("content"))):
    db = get_db()
    existing = await _lineage(db, lineage_id)
    raw = body.model_dump(exclude_unset=True)
    updates = {key: value for key, value in raw.items() if value is not None or key in LINEAGE_NULLABLE}
    if "kind" in updates:
        series_kinds.check_new_kind(updates["kind"], existing.get("kind"))  # #2025: keine Spur wird zur Team-Liga
    await _check_game(db, updates.get("game_id"), existing.get("game_id"))
    if updates.get("logo_url") != existing.get("logo_url"):  # ein gespeichertes Logo bleibt, auch wenn es alt ist
        await series_logo.check(db, updates.get("logo_url"))
    await series_partners.clean(db, updates, existing)
    updates.pop("slug", None)
    source = slug_source_for_update(raw, existing, "title", fallback=SLUG_FALLBACK)
    if source is not None:
        updates["slug"] = await unique_slug(db.reference_lineages, source, current_id=lineage_id,
                                            fallback=SLUG_FALLBACK)
        apply_slug_history(existing, updates)
    if "visibility" not in updates:
        await db.reference_lineages.update_one({"id": lineage_id}, {"$set": {**updates, **_stamp(me)}})
        return await _lineage(db, lineage_id)
    # Sichtbarkeit der Spur (#1970): erst die Sperren aller ihrer Saisons (feste Reihenfolge), dann Spur und Referenzen
    # zusammen ändern - ist eine Saison besetzt, kommt 409, bevor irgendetwas geändert ist. Die Referenzen aller Saisons
    # folgen einer strengeren Spur sofort; Lockern öffnet keine.
    series_ids = [item["id"] async for item in db.reference_series.find({"lineage_id": lineage_id}, {"_id": 0, "id": 1})]
    tightened: list[str] = []
    async with reference_series.series_write_all(db, series_ids):
        await db.reference_lineages.update_one({"id": lineage_id}, {"$set": {**updates, **_stamp(me)}})
        for series_id in series_ids:
            _, ids = await season_close.tighten_references(db, series_id)
            tightened += [rid for rid in ids if rid not in tightened]
    await _log_tightened(db, "reference_lineage.references_tightened", lineage_id, me, updates["visibility"],
                         tightened)
    return await _lineage(db, lineage_id)


async def _log_tightened(db, action: str, target_id: str, me: dict, visibility: str | None,
                         reference_ids: list[str]) -> None:
    """Adminprotokoll (#1970): wie viele Referenzen wegen einer strengeren Saison bzw. Spur angepasst wurden. Danach
    gilt die neue Sichtbarkeit auch in der gemerkten Antwort der Startseite."""
    if not reference_ids:
        return
    await db.audit_logs.insert_one({
        "id": new_id(), "action": action, "actor_id": me["id"], "target_id": target_id,
        "data": {"count": len(reference_ids), "reference_ids": reference_ids, "visibility": visibility},
        "created_at": now_utc().isoformat(),
    })
    reference_running_cache.reset()


async def _set_lineage_archived(lineage_id: str, archived: bool, me: dict) -> dict:
    db = get_db()
    await _lineage(db, lineage_id)
    await db.reference_lineages.update_one({"id": lineage_id}, {"$set": {
        "is_archived": archived, "archived_at": now_utc().isoformat() if archived else None, **_stamp(me)}})
    return await _lineage(db, lineage_id)


@router.post("/admin/lineages/{lineage_id}/archive")
async def archive_lineage(lineage_id: str, me: dict = Depends(require_area("content"))):
    return await _set_lineage_archived(lineage_id, True, me)


@router.post("/admin/lineages/{lineage_id}/restore")
async def restore_lineage(lineage_id: str, me: dict = Depends(require_area("content"))):
    return await _set_lineage_archived(lineage_id, False, me)


# ---------------------------------------------------------------- Serie
@router.post("/admin/series")
async def create_series(body: ReferenceSeriesCreate, me: dict = Depends(require_area("content"))):
    db = get_db()
    lineage = await _lineage(db, body.lineage_id)
    if lineage.get("kind") in series_kinds.RETIRED_KINDS:  # #2025: keine neue Saison einer Team-Liga
        raise HTTPException(422, series_kinds.RETIRED_MESSAGE)
    doc = body.model_dump()
    template: dict = {}
    if doc.get("points_scheme_id"):
        template = next((scheme for scheme in await reference_series.points_schemes(db)
                         if scheme["id"] == doc["points_scheme_id"]), None)
        if template is None:
            raise HTTPException(404, "Punkteschema-Vorlage nicht gefunden.")
        # #2024: die Vorlage muss zur Art der Spur passen (ihre ``kinds``; ohne Angabe passt sie zu allen). Geprüft
        # wird nur hier: eine Vorlage wird allein beim Anlegen kopiert - bestehende Saisons, die früher aus einer heute
        # unpassenden Vorlage entstanden sind, bleiben so bearbeitbar wie bisher.
        kinds = template.get("kinds") or []
        if kinds and lineage.get("kind") not in kinds:
            label = series_kinds.profile(lineage.get("kind"))["label"]
            raise HTTPException(422, f"Die Vorlage „{template.get('name') or template['id']}“ passt nicht zur Art "
                                     f"„{label}“ dieser Spur - bitte eine passende Vorlage wählen.")
    # Ohne Vorlage gelten die Standardregeln der Art (#2024) - eine Turnierserie startet als TFT-Turniertag.
    base = template.get("rules") if template else series_kinds.default_rules(lineage.get("kind"))
    doc["rules"] = _rules({**(base or {}), **(doc.get("rules") or {})})
    doc.update(_teams(doc.get("own_teams"), doc.get("team_name")))
    await series_partners.clean(db, doc)  # #1934: eigene Partner der Saison
    await series_logo.check(db, doc.get("logo_url"))  # #2014: eigenes Saison-Logo
    await _check_reference(db, doc.get("reference_id"))
    now = now_utc().isoformat()
    doc.update({
        "id": new_id(), "lineage_id": lineage["id"],
        "season_slug": await _season_slug(db, lineage["id"], doc["season"], doc.get("tier")), "season_slug_history": [],
        "rules_version": 1, "rules_note": None, "rules_changed_at": None, "rules_changed_by": None, "rules_history": [],
        "archived_at": None, "archived_from": None,
        "created_at": now, "created_by": me["id"], **_stamp(me),
    })
    await db.reference_series.insert_one(doc)
    doc.pop("_id", None)
    if doc.get("reference_id"):
        # Gleich mit einer Referenz verknüpft (#1970): sie wird mindestens so streng wie Saison und Spur.
        async with reference_series.series_write(db, doc["id"]):
            required, tightened = await season_close.tighten_references(db, doc["id"])
        await _log_tightened(db, "reference_series.references_tightened", doc["id"], me, required, tightened)
    return doc


def _teams(teams, team_name, existing: dict | None = None) -> dict:
    """Eigene Teams (#1926) und - für ältere Leser - ``team_name`` als das erste davon. Schickt ein älterer Aufruf nur
    ``team_name``, wird es das einzige eigene Team; die Schreibweisen eines gleichnamigen Teams bleiben."""
    if teams is None:
        name = " ".join(str(team_name or "").split())
        same = [team for team in own_teams(existing) if normalize_name(team["name"]) == normalize_name(name)]
        teams = (same or [{"name": name}]) if name else []
    conflicts = team_conflicts(teams)
    if conflicts:
        raise HTTPException(422, " ".join(conflicts))
    cleaned = clean_teams(teams)
    return {"own_teams": cleaned, "team_name": cleaned[0]["name"] if cleaned else None}


@router.get("/admin/series/{series_id}")
async def get_series(series_id: str, access: SeriesAccess = Depends(require_series_editor)):
    """Vorstand und gültige Captains dieser Serie (#1749); ``access`` sagt der Seite, was die Person hier darf. Captains
    bekommen nur die Felder zum Eintragen (``SeriesAccess.series_view``)."""
    lineage = await get_db().reference_lineages.find_one({"id": access.series["lineage_id"]}, {"_id": 0})
    return access.series_view(lineage)


@router.patch("/admin/series/{series_id}")
@reference_series.series_locked(frozen_ok=True)  # Stammdaten - auch eine alte Team-Liga-Saison (#2025)
async def update_series(series_id: str, body: ReferenceSeriesUpdate, me: dict = Depends(require_area("content"))):
    db = get_db()
    existing = await _series(db, series_id)
    raw = body.model_dump(exclude_unset=True)
    note = raw.pop("rules_note", None)
    updates = {key: value for key, value in raw.items() if value is not None or key in SERIES_NULLABLE}
    await _check_reference(db, updates.get("reference_id"))
    if updates.get("logo_url") != existing.get("logo_url"):
        await series_logo.check(db, updates.get("logo_url"))
    await series_partners.clean(db, updates, existing)
    if "read_team_aliases" in updates:
        # Gelernte Team-Schreibweisen aus Bildern (#2012): nur entfernen - es bleiben die genannten.
        updates["read_team_aliases"] = read_spellings.keep(existing.get("read_team_aliases"),
                                                           updates["read_team_aliases"], "read")
        if updates["read_team_aliases"] == (existing.get("read_team_aliases") or []):
            updates.pop("read_team_aliases")
    teams_changed = False
    if "own_teams" in updates or "team_name" in updates:
        updates.update(_teams(updates.get("own_teams"), updates.get("team_name"), existing))
        teams_changed = updates["own_teams"] != own_teams(existing)
    rules_changed = False
    if "rules" in updates:
        rules = _rules(updates["rules"])
        # Verglichen wird mit dem vervollständigten alten Stand: neue Regeln mit Standard (etwa #1961) sind keine Änderung.
        if rules in (existing.get("rules"), _completed(existing.get("rules"))):
            updates.pop("rules")
        else:
            rules_changed = True
            version = int(existing.get("rules_version") or 1)
            changed_at = now_utc().isoformat()
            # Regel-Historie je Version: der abgelöste Stand bleibt vollständig, damit ein früher gerechneter Stand
            # (``reference_standings.rules_version``) nachvollziehbar bleibt.
            replaced = {"version": version, "rules": existing.get("rules"), "note": existing.get("rules_note"),
                        "replaced_at": changed_at, "replaced_by": me["id"]}
            updates.update({"rules": rules, "rules_version": version + 1,
                            "rules_note": (note or "").strip() or None, "rules_changed_at": changed_at,
                            "rules_changed_by": me["id"],
                            "rules_history": [*(existing.get("rules_history") or []), replaced]})
    # Ablauf je Runde (#1930): Punkte und Startplatz je Lauf ändern die Stände - neu rechnen und im Protokoll festhalten.
    weekend_changed = "weekend" in updates and updates["weekend"] != existing.get("weekend")
    if "weekend" in updates and not weekend_changed:
        updates.pop("weekend")
    # Geplante Termine (#2015): Streichergebnisse rechnen damit - eine neue Zahl rechnet die Stände neu.
    planned_changed = "planned_rounds" in updates and updates["planned_rounds"] != existing.get("planned_rounds")
    if "season" in updates or "tier" in updates:
        season = updates.get("season", existing.get("season"))
        tier = updates.get("tier", existing.get("tier"))
        slug = await _season_slug(db, existing["lineage_id"], season, tier, current_id=series_id)
        if slug != existing.get("season_slug"):
            history = [existing.get("season_slug"), *(existing.get("season_slug_history") or [])]
            kept = [item for item in dict.fromkeys(history) if item and item != slug][:25]
            updates.update({"season_slug": slug, "season_slug_history": kept})
    status = updates.get("status")
    if status == "archived" and existing.get("status") != "archived":
        updates.update({"archived_at": now_utc().isoformat(), "archived_from": existing.get("status")})
    elif status and status != "archived":
        updates.update({"archived_at": None, "archived_from": None})
    updates.update(await _cancellation(db, existing, updates, series_id))
    await db.reference_series.update_one({"id": series_id}, {"$set": {**updates, **_stamp(me)}})
    saved = await _series(db, series_id)
    if rules_changed:
        await db.audit_logs.insert_one({
            "id": new_id(), "action": "reference_series.rules_change", "actor_id": me["id"], "target_id": series_id,
            "data": {"version": saved["rules_version"], "note": saved.get("rules_note"),
                     "previous_version": existing.get("rules_version") or 1, "previous_rules": existing.get("rules"),
                     "rules": saved["rules"]},
            "created_at": now_utc().isoformat(),
        })
    if weekend_changed:
        await db.audit_logs.insert_one({
            "id": new_id(), "action": "reference_series.weekend_change", "actor_id": me["id"], "target_id": series_id,
            "data": {"previous": existing.get("weekend"), "weekend": saved.get("weekend")},
            "created_at": now_utc().isoformat(),
        })
    if "read_team_aliases" in updates:
        await db.audit_logs.insert_one({
            "id": new_id(), "action": "reference_series.read_team_aliases", "actor_id": me["id"],
            "target_id": series_id, "created_at": now_utc().isoformat(),
            "data": {"previous": existing.get("read_team_aliases") or [], "kept": updates["read_team_aliases"]}})
    await _log_cancellation(db, me, series_id, existing, saved)
    # Strenger gestellt oder neu verknüpft (#1970): die Referenzen der Saison folgen sofort - Lockern öffnet nichts.
    required, tightened = await season_close.tighten_references(db, series_id)
    await _log_tightened(db, "reference_series.references_tightened", series_id, me, required, tightened)
    if rules_changed or teams_changed or weekend_changed or planned_changed:
        # Andere Schreibweisen eines eigenen Teams zählen erst nach dem Neurechnen als dieses Team (#1926).
        await reference_series.recompute_standings(db, saved)
    return saved


async def _cancellation(db, existing: dict, updates: dict, series_id: str) -> dict:
    """Saison abgebrochen (#1960): mit Tag (leer heißt heute, Wiener Tag) und Grund; wer den Status wieder ändert, nimmt
    beides zurück. Der Nachfolger muss eine andere, vorhandene Saison sein (meist der Neustart derselben Spur)."""
    out: dict = {}
    status = updates.get("status", existing.get("status"))
    if status == "cancelled":
        if not (updates.get("cancelled_on") if "cancelled_on" in updates else existing.get("cancelled_on")):
            out["cancelled_on"] = club_today()
        if "cancel_reason" in updates:
            out["cancel_reason"] = " ".join(str(updates["cancel_reason"] or "").split()) or None
    elif "status" in updates and status != "archived":
        out.update({"cancelled_on": None, "cancel_reason": None})
    successor = updates.get("successor_id")
    if successor:
        await _check_successor(db, existing, successor)
    return out


SUCCESSOR_SELF = "Eine Saison kann nicht ihr eigener Nachfolger sein."
SUCCESSOR_OTHER_LINEAGE = "Der Nachfolger muss eine Saison derselben Spur sein."
SUCCESSOR_LOOP = "Dieser Nachfolger führt über seine Nachfolger zurück zu dieser Saison."
SUCCESSOR_MAX_STEPS = 200


async def _check_successor(db, existing: dict, successor_id: str) -> None:
    """Nachfolger (#1960): eine andere Saison derselben Spur, und die Kette ihrer Nachfolger führt nie zurück zu dieser
    Saison - sonst 422."""
    if successor_id == existing["id"]:
        raise HTTPException(422, SUCCESSOR_SELF)
    target = await _series(db, successor_id)
    if target.get("lineage_id") != existing.get("lineage_id"):
        raise HTTPException(422, SUCCESSOR_OTHER_LINEAGE)
    seen = {existing["id"]}
    step = target
    for _ in range(SUCCESSOR_MAX_STEPS):
        if step["id"] in seen:
            raise HTTPException(422, SUCCESSOR_LOOP)
        seen.add(step["id"])
        following = step.get("successor_id")
        if not following:
            return
        step = await db.reference_series.find_one({"id": following}, {"_id": 0, "id": 1, "successor_id": 1})
        if not step:
            return
    raise HTTPException(422, SUCCESSOR_LOOP)


async def _log_cancellation(db, me: dict, series_id: str, existing: dict, saved: dict) -> None:
    """Protokoll (#1960): Abbruch und Zurücknehmen der Saison mit Tag, Grund und Nachfolger; ein anderer Nachfolger
    ebenso."""
    was, now = existing.get("status") == "cancelled", saved.get("status") == "cancelled"
    data = {"cancelled_on": saved.get("cancelled_on"), "reason": saved.get("cancel_reason"),
            "successor_id": saved.get("successor_id")}
    if now and (not was or any(existing.get(key) != saved.get(key)
                               for key in ("cancelled_on", "cancel_reason", "successor_id"))):
        action = "reference_series.cancel"
    elif was and not now and saved.get("status") != "archived":
        action = "reference_series.cancel_undo"
        data = {"status": saved.get("status"), "previous_cancelled_on": existing.get("cancelled_on"),
                "previous_reason": existing.get("cancel_reason"), "successor_id": saved.get("successor_id")}
    elif existing.get("successor_id") != saved.get("successor_id"):
        action = "reference_series.successor"
        data = {"previous_successor_id": existing.get("successor_id"), "successor_id": saved.get("successor_id")}
    else:
        return
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "actor_id": me["id"], "target_id": series_id,
                                    "data": data, "created_at": now_utc().isoformat()})


@router.post("/admin/series/{series_id}/archive")
@reference_series.series_locked(frozen_ok=True)  # Stammdaten - auch eine alte Team-Liga-Saison (#2025)
async def archive_series(series_id: str, me: dict = Depends(require_area("content"))):
    db = get_db()
    existing = await _series(db, series_id)
    if existing.get("status") != "archived":
        await db.reference_series.update_one({"id": series_id}, {"$set": {
            "status": "archived", "archived_at": now_utc().isoformat(), "archived_from": existing.get("status"),
            **_stamp(me)}})
    return await _series(db, series_id)


@router.post("/admin/series/{series_id}/restore")
@reference_series.series_locked(frozen_ok=True)  # Stammdaten - auch eine alte Team-Liga-Saison (#2025)
async def restore_series(series_id: str, me: dict = Depends(require_area("content"))):
    db = get_db()
    existing = await _series(db, series_id)
    if existing.get("status") == "archived":
        await db.reference_series.update_one({"id": series_id}, {"$set": {
            "status": existing.get("archived_from") or "completed", "archived_at": None, "archived_from": None,
            **_stamp(me)}})
    return await _series(db, series_id)
