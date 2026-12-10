"""Sicherung der Team-Liga vor dem Ausbau (#2025, Teil 1).

Die Art Team-Liga (``team_league``) wird ausgebaut; alte Saisons bleiben als einfacher Referenz-Eintrag (Entscheidung
Obmann 07.12.2026). Bevor irgendetwas umgewandelt oder entfernt wird, liegt jedes betroffene Dokument unverändert in
``team_league_backups`` (bestätigt 08.12.2026: „vorher sichern“):

- jede Spur der Art Team-Liga und jede ihrer Saisons,
- alles, was an einer dieser Saisons hängt (Termine, Ergebnisblätter samt Revisionen, Originale, Teilnehmer, Stände,
  Saison-Team),
- die Referenzen, die zu einer dieser Saisons gehören (``series_id``) oder ihre Saison-Referenz sind (``reference_id``),
- die Bündelungen, die eine dieser Spuren angelegt oder befüllt haben,
- die Map-Pools dieser Saisons in allen Fassungen (``map_pools``, ``scope = reference_series``).
- die Namens-Zuordnungen (``reference_aliases``), auf die ein Teilnehmer dieser Saisons zeigt (Teil 2).

Gesichert werden Dokumente, keine Dateien: Logos und Ergebnis-Bilder bleiben, wo sie sind. Ein späterer Teil, der
Originale entfernt, muss darum ihre Dateien behalten (die Prüfung der Mediathek sieht nur die lebenden Sammlungen).

Je Quelldokument gibt es genau einen Eintrag (Schlüssel: Sammlung + Kennung). Nichts darin wird je überschrieben
(``backup_team_league``): ``doc`` ist der erste Stand, ``before_conversion`` der Stand direkt vor der Umwandlung
(Teil 2), ``restore_point`` liefert den Rückweg. Nichts an
den Quelldaten wird verändert oder gelöscht. Jeder Lauf steht mit seinen Zahlen im Adminprotokoll.

Datenschutz (``services/personal_data.py``): Die Kopien von Saison-Team und Teilnehmern folgen bei einer Kontolöschung
ihrem Original (``scrub_person``) - der Captain-Eintrag geht, die Teilnahme über ein eigenes Profil wird gelöst und der
Name ausgeblendet. Die Sicherung bringt so nichts zurück, was die Löschung entfernt hat.
"""
from __future__ import annotations

from models import new_id, now_utc

BACKUP_COLLECTION = "team_league_backups"
KIND = "team_league"
# Sammlungen, deren Dokumente über ``series_id`` an einer Saison hängen.
SERIES_CHILDREN = ("reference_rounds", "reference_round_results", "reference_round_result_revisions",
                   "reference_round_originals", "reference_participants", "reference_standings",
                   "reference_series_staff")


def _key(doc: dict) -> str:
    return str(doc.get("id") or doc.get("_id"))


async def _documents(db) -> list[tuple[str, dict, str | None, str | None]]:
    """Alle zu sichernden Dokumente als (Sammlung, Dokument, Spur, Saison)."""
    out: list[tuple[str, dict, str | None, str | None]] = []
    lineages = await db.reference_lineages.find({"kind": KIND}).to_list(None)
    lineage_ids = [row["id"] for row in lineages]
    out += [("reference_lineages", row, row["id"], None) for row in lineages]
    if not lineage_ids:
        return out
    series = await db.reference_series.find({"lineage_id": {"$in": lineage_ids}}).to_list(None)
    series_ids = [row["id"] for row in series]
    out += [("reference_series", row, row.get("lineage_id"), row["id"]) for row in series]
    lineage_of = {row["id"]: row.get("lineage_id") for row in series}
    if series_ids:
        for name in SERIES_CHILDREN:
            async for row in db[name].find({"series_id": {"$in": series_ids}}):
                out.append((name, row, lineage_of.get(row.get("series_id")), row.get("series_id")))
    owners = {row["reference_id"]: row["id"] for row in series if row.get("reference_id")}
    async for row in db.references.find({"$or": [{"series_id": {"$in": series_ids}}, {"id": {"$in": list(owners)}}]}):
        sid = row.get("series_id") if row.get("series_id") in lineage_of else owners.get(row.get("id"))
        out.append(("references", row, lineage_of.get(sid), sid))
    async for row in db.reference_bundles.find({"lineage_id": {"$in": lineage_ids}}):
        out.append(("reference_bundles", row, row.get("lineage_id"), None))
    # Namens-Zuordnungen (#2025, Teil 2), auf die Teilnehmer der Saisons zeigen (``alias_id``) - gelten über alle
    # Serien hinweg, werden hier nur kopiert.
    alias_ids = sorted({row.get("alias_id") for name, row, _l, _s in out
                        if name == "reference_participants" and row.get("alias_id")})
    if alias_ids:
        async for row in db.reference_aliases.find({"id": {"$in": alias_ids}}):
            out.append(("reference_aliases", row, None, None))
    # Map-Pools der Saisons (alle Fassungen): gespeicherte Ergebnisse zeigen über ihre Fassung darauf.
    if series_ids:
        async for row in db.map_pools.find({"scope": "reference_series", "scope_id": {"$in": series_ids}}):
            out.append(("map_pools", row, lineage_of.get(row.get("scope_id")), row.get("scope_id")))
    return out


async def backup_team_league(db, reason: str, actor_id: str | None = None, *, before_conversion: bool = False) -> dict:
    """Sichert alle Team-Liga-Daten nach ``team_league_backups`` und liefert die Zahlen je Sammlung.

    **Nie überschreiben** (QA TAB-310): ``doc`` ist der Stand beim ersten Sichern und bleibt es. Mit
    ``before_conversion`` (Teil 2, unmittelbar vor der Umwandlung) kommt einmalig ``before_conversion`` dazu - der
    Rückweg. Ein späterer Lauf, etwa nach einem Teilfehler, ändert beides nicht mehr; er legt nur Einträge für
    Dokumente an, die noch fehlen, und vermerkt ``last_seen_at``."""
    now = now_utc().isoformat()
    counts: dict[str, int] = {}
    # Je Quelldokument genau ein Eintrag - auch wenn zwei Läufe gleichzeitig sichern.
    await db.team_league_backups.create_index([("collection", 1), ("source_id", 1)], unique=True)
    documents = await _documents(db)
    for collection, doc, lineage_id, series_id in documents:
        source = {key: value for key, value in doc.items() if key != "_id"}
        key = {"collection": collection, "source_id": _key(doc)}
        await db.team_league_backups.update_one(
            key,
            {"$set": {"last_seen_at": now},
             "$setOnInsert": {"id": new_id(), **key, "doc": source, "lineage_id": lineage_id, "series_id": series_id,
                              "reason": reason, "backed_up_at": now, "first_backed_up_at": now}},
            upsert=True)
        if before_conversion:
            await db.team_league_backups.update_one(
                {**key, "before_conversion": {"$exists": False}},
                {"$set": {"before_conversion": source, "before_conversion_at": now}})
        counts[collection] = counts.get(collection, 0) + 1
    summary = {"reason": reason, "documents": len(documents), "collections": counts,
               "lineages": counts.get("reference_lineages", 0), "seasons": counts.get("reference_series", 0)}
    await db.audit_logs.insert_one({"id": new_id(), "action": "team_league.backup", "actor_id": actor_id,
                                    "target_id": None, "data": summary, "created_at": now})
    return summary


def restore_point(entry: dict) -> dict | None:
    """Der Stand eines gesicherten Dokuments vor der Umwandlung: ``before_conversion``, sonst ``doc``. ``None`` für
    eine Referenz, die erst die Umwandlung angelegt hat (``team_league_converted_from``) - beim Rückweg zu löschen."""
    state = entry.get("before_conversion") or entry.get("doc")
    if entry.get("collection") == "references" and (state or {}).get("team_league_converted_from"):
        return None
    return state


async def scrub_staff(db, user_id: str) -> None:
    """Kontolöschung: gesicherte Captain-Einträge der Person gehen wie das Original (``reference_series_staff``)."""
    await db.team_league_backups.delete_many({"collection": "reference_series_staff", "$or": [
        {"doc.user_id": user_id}, {"before_conversion.user_id": user_id}]})


async def scrub_profiles(db, profile_ids: list[str], participant_ids: list[str] | None = None) -> None:
    """Kontolöschung: gesicherte Teilnahmen über ein selbst angelegtes Profil werden wie das Original extern und ohne
    Namen (``account_erasure._series_links``). Gefunden über das Profil in der Kopie oder über die Kennung des
    Originals (``participant_ids``) - so auch eine Teilnahme, die erst nach der Sicherung mit dem Profil verknüpft
    wurde."""
    if not profile_ids and not participant_ids:
        return
    hidden = {"profile_id": None, "link": "external", "is_club_member": False, "name_hidden": True, "read_aliases": []}
    for field in ("doc", "before_conversion"):  # jede gesicherte Fassung
        await db.team_league_backups.update_many(
            {"collection": "reference_participants", field: {"$exists": True},
             "$or": [{f"{field}.profile_id": {"$in": profile_ids or []}},
                     {"source_id": {"$in": participant_ids or []}}]},
            {"$set": {f"{field}.{key}": value for key, value in hidden.items()}})
    # Gesicherte Namens-Zuordnungen auf das Profil gehen wie das Original (``reference_aliases``).
    if profile_ids:
        await db.team_league_backups.delete_many({"collection": "reference_aliases", "$or": [
            {"doc.profile_id": {"$in": profile_ids}}, {"before_conversion.profile_id": {"$in": profile_ids}}]})
