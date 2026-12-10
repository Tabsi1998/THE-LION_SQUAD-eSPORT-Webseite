"""Team-Liga ausbauen, Teil 2 (#2025): jede Team-Liga-Saison wird ein einfacher Referenz-Eintrag.

Entscheidung Obmann 07.12.2026: alte Team-Liga-Saisons bleiben als einfacher Eintrag; bestätigt 08.12.2026: vorher
sichern und alte Links weiterleiten. Startmigration 27 (``convert_team_leagues``):

1. **Sichern** - noch einmal unmittelbar davor (``team_league_backup``), damit die Sicherung den letzten Stand hält.
2. **Je Saison genau eine Referenz** - wie beim Saisonabschluss (``season_close``), nie eine zweite daneben:
   - Hat die Saison schon ihre Referenz (``reference_id``), bleibt diese, wie sie ist - von Hand gepflegt.
   - Sonst eine Referenz, die schon zur Saison gehört (``series_id``, die neueste): sie wird die Referenz der Saison;
     eine abgeschlossene bzw. abgebrochene Saison mit Tabelle trägt Platz und Feldgröße nach (``season_close.close``).
   - Sonst entsteht eine neue: abgeschlossen bzw. abgebrochen mit Tabelle wie beim Saisonabschluss, sonst mit den
     eigenen Teams ohne Platz - eine laufende oder geplante Saison behält ihren Status, das Ergebnis trägt der Vorstand
     später in der Referenz ein.
   Die Referenz ist nie offener als Saison und Spur (``season_close.proposed_reference``).
3. **Weiterleiten** - die Saison merkt sich ihre Referenz (``converted_reference_id``), die Spur wird archiviert. Die
   alten Adressen der Saison (auch alte Slugs und Rundenseiten) leiten auf die Referenz weiter
   (``reference_round_routes.visible_series``).

Gelöscht wird nichts: Termine, Blätter, Teilnehmer und Stände bleiben in ihren Sammlungen (und in der Sicherung), bis
ein späterer Teil sie ausbaut. Jede umgewandelte Saison steht im Adminprotokoll (``team_league.converted``). Ein zweiter
Lauf überspringt umgewandelte Saisons.
"""
from __future__ import annotations

from models import ReferenceCreate, new_id, now_utc
from services import season_close
from services.own_teams import own_teams
from services.team_league_backup import KIND, backup_team_league

SYSTEM = {"id": "system:team_league_2025"}
# Status einer Saison, die ihr Ergebnis schon hat - nur dann kommt der Platz aus der Tabelle.
FINISHED = ("completed", "cancelled")
REFERENCE_STATUS = {"planned": "planned", "active": "active"}


async def _freeze(db, doc: dict, existing: dict | None = None) -> None:
    from routes.news_routes import _freeze_reference_members

    await _freeze_reference_members(db, doc, existing)


async def _bare_reference(db, series: dict, lineage: dict) -> str:
    """Eine neue Referenz ohne Platz: die eigenen Teams der Saison, Status wie die Saison."""
    fields = await season_close.proposed_reference(db, series, lineage)
    cancelled = series.get("status") in season_close.NO_PLACEMENT_STATUSES
    entries = [{"kind": "team", "team_name": team["name"], "member_profile_ids": [], "placement": None,
                "placement_label": season_close.CANCELLED_LABEL if cancelled else None}
               for team in own_teams(series)]
    doc = ReferenceCreate(**fields, status=REFERENCE_STATUS.get(series.get("status"), "completed"),
                          series_id=series["id"], entries=entries).model_dump()
    await _freeze(db, doc)
    now = now_utc().isoformat()
    doc.update({"id": new_id(), "created_at": now, "updated_at": now})
    await db.references.insert_one(doc)
    return doc["id"]


async def _reference_for(db, series: dict, lineage: dict) -> tuple[str, str]:
    """Die Referenz der Saison und wie sie entstand: ``kept``, ``closed`` (Abschluss), ``linked`` oder ``created``."""
    current, rows = await season_close.candidates(db, series)
    if current:
        return current["id"], "kept"
    target = rows[0]["id"] if rows else None
    if series.get("status") in FINISHED and await season_close.proposed_entries(db, series, lineage):
        result = await season_close.close(db, series, lineage, target, SYSTEM, _freeze)
        return result["reference_id"], "closed"
    if target:
        return target, "linked"
    return await _bare_reference(db, series, lineage), "created"


async def convert_team_leagues(db) -> dict:
    """Startmigration 27: sichern, je Saison eine Referenz, Saisons merken sie sich, Spuren archiviert."""
    backup = await backup_team_league(db, reason="migration_2025_teil2")
    counts = {"kept": 0, "closed": 0, "linked": 0, "created": 0, "skipped": 0}
    lineages = await db.reference_lineages.find({"kind": KIND}, {"_id": 0}).to_list(None)
    for lineage in lineages:
        async for series in db.reference_series.find({"lineage_id": lineage["id"]}, {"_id": 0}):
            if series.get("converted_reference_id"):
                counts["skipped"] += 1
                continue
            reference_id, how = await _reference_for(db, series, lineage)
            now = now_utc().isoformat()
            await db.reference_series.update_one({"id": series["id"]}, {"$set": {
                "reference_id": reference_id, "converted_reference_id": reference_id, "converted_at": now}})
            await db.audit_logs.insert_one({
                "id": new_id(), "action": "team_league.converted", "actor_id": SYSTEM["id"],
                "target_id": series["id"], "created_at": now,
                "data": {"lineage_id": lineage["id"], "reference_id": reference_id, "how": how,
                         "status": series.get("status")}})
            counts[how] += 1
        if not lineage.get("is_archived"):
            now = now_utc().isoformat()
            await db.reference_lineages.update_one({"id": lineage["id"]}, {"$set": {
                "is_archived": True, "archived_at": now, "converted_at": now}})
    return {"backup": backup["documents"], "lineages": len(lineages), **counts}


async def moved_reference(db, user: dict | None, series: dict | None) -> str | None:
    """Wohin eine umgewandelte Saison weiterleitet: die Kennung ihrer Referenz, wenn ``user`` sie sehen darf."""
    reference_id = (series or {}).get("converted_reference_id")
    if not reference_id:
        return None
    from routes.news_routes import _filter_visible

    ref = await db.references.find_one({"id": reference_id, "is_active": {"$ne": False}}, {"_id": 0})
    return reference_id if ref and await _filter_visible([ref], user) else None
