"""Team-Liga ausbauen, Teil 2 (#2025): jede Team-Liga-Saison wird ein einfacher Referenz-Eintrag.

Entscheidung Obmann 07.12.2026: alte Team-Liga-Saisons bleiben als einfacher Eintrag; bestätigt 08.12.2026: vorher
sichern und alte Links weiterleiten. Startmigration 27 (``convert_team_leagues``):

1. **Sichern** - noch einmal unmittelbar davor (``team_league_backup``): ``before_conversion`` hält je Dokument einmalig
   den Stand vor der Umwandlung, ein weiterer Lauf überschreibt nichts. Neue Referenzen der Umwandlung tragen
   ``team_league_converted_from`` - der Rückweg löscht sie (``team_league_backup.restore_point``).
2. **Je Saison genau eine Referenz** - wie beim Saisonabschluss (``season_close``), nie eine zweite daneben:
   - Hat die Saison schon ihre Referenz (``reference_id``), bleibt diese, wie sie ist - von Hand gepflegt.
   - Sonst eine Referenz, die schon zur Saison gehört (``series_id``, die neueste): sie wird die Referenz der Saison;
     eine abgeschlossene bzw. abgebrochene Saison mit Tabelle trägt Platz und Feldgröße nach (``season_close.close``).
   - Sonst entsteht eine neue: abgeschlossen bzw. abgebrochen mit Tabelle wie beim Saisonabschluss, sonst mit den
     eigenen Teams ohne Platz - eine laufende oder geplante Saison behält ihren Status, das Ergebnis trägt der Vorstand
     später in der Referenz ein.
   Die Referenz ist nie offener als Saison und Spur (``season_close.proposed_reference``, für übernommene
   ``tighten_references``). War die Spur schon von Hand archiviert oder die Saison archiviert, entsteht eine neue
   Referenz ausgeblendet (``is_active``) und die Adresse bleibt 404 - was verborgen war, bleibt verborgen.
3. **Weiterleiten** - die Saison merkt sich ihre Referenz (``converted_reference_id``), die Spur wird archiviert. Die
   alten Adressen der Saison (auch alte Slugs und Rundenseiten) leiten auf die Referenz weiter
   (``reference_round_routes.visible_series``).

Gelöscht wird nichts: Termine, Blätter, Teilnehmer und Stände bleiben in ihren Sammlungen (und in der Sicherung), bis
ein späterer Teil sie ausbaut. Jede umgewandelte Saison steht im Adminprotokoll (``team_league.converted``). Ein zweiter
Lauf überspringt umgewandelte Saisons.
"""
from __future__ import annotations

import logging

from models import ReferenceCreate, new_id, now_utc
from services import season_close
from services.log_safe import log_safe
from services.own_teams import own_teams
from services.series_identity import normalize_name
from services.visibility import filter_visible
from services.team_league_backup import KIND, backup_team_league

logger = logging.getLogger("tls.team_league_convert")
SYSTEM = {"id": "system:team_league_2025"}
# Status einer Saison, die ihr Ergebnis schon hat - nur dann kommt der Platz aus der Tabelle.
FINISHED = ("completed", "cancelled")
REFERENCE_STATUS = {"planned": "planned", "active": "active"}


async def _bare_reference(db, series: dict, lineage: dict, hidden: bool, freeze) -> str:
    """Eine neue Referenz ohne Platz: die eigenen Teams der Saison, Status wie die Saison. Mit Herkunft wie beim
    Saisonabschluss (``season_close_origin``), damit ein späterer Abschluss diese Einträge fortschreibt statt sie zu
    verdoppeln."""
    fields = await season_close.proposed_reference(db, series, lineage)
    cancelled = series.get("status") in season_close.NO_PLACEMENT_STATUSES
    label = season_close.CANCELLED_LABEL if cancelled else None
    proposed = [season_close._entry("team", key=f"team:{normalize_name(team['name'])}", team_name=team["name"],
                                    label=label, source="table")
                for team in own_teams(series)]
    entries, origin = season_close.new_entries(proposed)
    doc = ReferenceCreate(**fields, status=REFERENCE_STATUS.get(series.get("status"), "completed"),
                          series_id=series["id"], entries=entries, is_active=not hidden).model_dump()
    await freeze(db, doc)
    now = now_utc().isoformat()
    doc.update({"id": new_id(), "created_at": now, "updated_at": now, "season_close_origin": origin,
                "team_league_converted_from": series["id"]})
    await db.references.insert_one(doc)
    return doc["id"]


async def _reference_for(db, series: dict, lineage: dict, hidden: bool, freeze) -> tuple[str, str]:
    """Die Referenz der Saison und wie sie entstand: ``kept``, ``closed`` (Abschluss), ``linked`` oder ``created``.
    ``hidden``: Spur oder Saison waren schon archiviert - eine neue Referenz entsteht ausgeblendet (``is_active``)."""
    current, rows = await season_close.candidates(db, series)
    if current:
        return current["id"], "kept"
    target = rows[0]["id"] if rows else None
    if not hidden and series.get("status") in FINISHED and await season_close.proposed_entries(db, series, lineage):
        result = await season_close.close(db, series, lineage, target, SYSTEM, freeze)
        if result["created"]:  # neu durch die Umwandlung - der Rückweg erkennt sie daran
            await db.references.update_one({"id": result["reference_id"]},
                                           {"$set": {"team_league_converted_from": series["id"]}})
        return result["reference_id"], "closed"
    if target:
        return target, "linked"
    return await _bare_reference(db, series, lineage, hidden, freeze), "created"


async def _convert(db, series: dict, lineage: dict, was_archived: bool, freeze) -> str:
    hidden = was_archived or series.get("status") == "archived"
    reference_id, how = await _reference_for(db, series, lineage, hidden, freeze)
    now = now_utc().isoformat()
    # Reihenfolge (QA TAB-310): erst die Referenz an der Saison, dann verschärfen und protokollieren - als Letztes
    # ``converted_reference_id``. Bricht es dazwischen ab, holt der nächste Lauf die Saison nach (dann „kept“).
    await db.reference_series.update_one({"id": series["id"]}, {"$set": {"reference_id": reference_id}})
    # Nie offener als Saison und Spur (#1970) - auch eine übernommene ältere Referenz.
    _, tightened = await season_close.tighten_references(db, series["id"])
    await db.audit_logs.insert_one({
        "id": new_id(), "action": "team_league.converted", "actor_id": SYSTEM["id"], "target_id": series["id"],
        "created_at": now,
        "data": {"lineage_id": lineage["id"], "reference_id": reference_id, "how": how, "hidden": hidden,
                 "status": series.get("status"), "tightened": tightened}})
    await db.reference_series.update_one({"id": series["id"]}, {"$set": {
        "converted_reference_id": reference_id, "converted_at": now}})
    return how


async def convert_team_leagues(db, freeze) -> dict:
    """Startmigration 27: sichern, je Saison eine Referenz, Saisons merken sie sich, Spuren archiviert. Scheitert eine
    Saison, bleiben die übrigen umgewandelt, ihre Spur bleibt offen, und ``failed`` nennt die Zahl - der nächste Lauf
    holt sie nach. ``freeze`` normalisiert die Einträge wie das Referenz-Formular
    (``news_routes._freeze_reference_members``, von der Migration übergeben - ein Dienst importiert keine Route)."""
    backup = await backup_team_league(db, reason="migration_2025_teil2", before_conversion=True)
    counts = {"kept": 0, "closed": 0, "linked": 0, "created": 0, "skipped": 0, "failed": 0}
    lineages = await db.reference_lineages.find({"kind": KIND}, {"_id": 0}).to_list(None)
    for lineage in lineages:
        # Von Hand archiviert, bevor es die Umwandlung gab: neue Referenzen bleiben ausgeblendet.
        was_archived = bool(lineage.get("is_archived")) and not lineage.get("converted_at")
        failed = 0
        async for series in db.reference_series.find({"lineage_id": lineage["id"]}, {"_id": 0}):
            if series.get("converted_reference_id"):
                counts["skipped"] += 1
                continue
            try:
                counts[await _convert(db, series, lineage, was_archived, freeze)] += 1
            except Exception:
                logger.exception("Team-Liga-Saison ließ sich nicht umwandeln: %s", log_safe(series["id"], 80))
                failed += 1
        counts["failed"] += failed
        if not failed and not lineage.get("converted_at"):
            now = now_utc().isoformat()
            await db.reference_lineages.update_one({"id": lineage["id"]}, {"$set": {
                "is_archived": True, "archived_at": lineage.get("archived_at") or now, "converted_at": now,
                # Schon vorher von Hand archiviert: ihre Einsätze bleiben im Profil verborgen (series_appearances).
                "converted_from_archived": was_archived}})
    return {"backup": backup["documents"], "lineages": len(lineages), **counts}


async def moved_reference(db, user: dict | None, series: dict | None) -> str | None:
    """Wohin eine umgewandelte Saison weiterleitet: die Kennung ihrer Referenz, wenn ``user`` sie sehen darf."""
    reference_id = (series or {}).get("converted_reference_id")
    if not reference_id:
        return None
    ref = await db.references.find_one({"id": reference_id, "is_active": {"$ne": False}}, {"_id": 0})
    return reference_id if ref and await filter_visible([ref], user) else None
