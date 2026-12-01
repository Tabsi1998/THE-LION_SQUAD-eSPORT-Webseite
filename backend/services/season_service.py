"""Jahreswertung v2 — points calculation and farming protection (Phase 7).

Formula:
    points = base_points × event_weight × participant_factor + bonus_points

Weights (Vereinsplattform spec):
    Major Tournament       3.0
    Normal Tournament      2.0
    Mini Tournament        1.25
    Fast-Lap Challenge     1.0
    Fun Challenge          0.75
    Community Event        0.5
    Custom                 (admin defined per event)

Base points by placement:
    1.    100
    2.     80
    3.     65
    4.     50
    5-8.   35
    9-16.  20
    Teiln. 10

Participant factor:
    1-7    0.75
    8-15   1.0
    16-31  1.15
    32-63  1.3
    64+    1.5

Bonus points (additive, capped per source):
    +5  pünktlicher Check-in
    +5  Match gewonnen (max 3× pro Turnier)
    +5  Fair Play (kein Dispute)
    +10 Schnellste Runde (Fast-Lap)
    +25 Turnier ohne Niederlage
    +10 Team vollständig eingecheckt

Farming protection:
    Per calendar month, Fast-Lap + Fun-Challenge points award full value
    for the first 4 sources, then 50 % thereafter.
    Major / Normal / Mini tournaments are always full value.
    Admin can flag any season point row as `farming_exempt=True`.
"""
from datetime import datetime, timezone
from typing import Literal
from database import get_db
from models import new_id, now_utc

SourceType = Literal["tournament", "challenge", "fastlap", "fun", "event", "custom",
                     "major", "mini"]


# ---------- Configuration ----------
PLACEMENT_BASE = {1: 100, 2: 80, 3: 65, 4: 50}


def base_points_for_rank(rank: int | None, participated: bool = True) -> int:
    if rank is None:
        return 10 if participated else 0
    if rank in PLACEMENT_BASE:
        return PLACEMENT_BASE[rank]
    if 5 <= rank <= 8:
        return 35
    if 9 <= rank <= 16:
        return 20
    if rank > 16:
        return 10
    return 0


def participant_factor(num_participants: int) -> float:
    if num_participants <= 0:
        return 0.75
    if num_participants <= 7:
        return 0.75
    if num_participants <= 15:
        return 1.0
    if num_participants <= 31:
        return 1.15
    if num_participants <= 63:
        return 1.3
    return 1.5


TOURNAMENT_SEASON_WEIGHT_DEFAULT = 2.0   # wie ``Tournament.season_weight`` und das Admin-Formular
CHALLENGE_SEASON_WEIGHT_DEFAULT = 1.0    # Fast-Lap-Challenge: wie ``F1Challenge.season_weight``


def season_weight_of(source: dict | None, default: float = TOURNAMENT_SEASON_WEIGHT_DEFAULT) -> float:
    """Jahreswertungs-Gewicht eines Turniers oder einer Challenge (#2095). Fehlt das Feld oder ist es leer, gilt die
    Vorgabe; ``0`` bleibt ``0`` (= keine Jahreswertung); ungültige oder negative Werte fallen auf die Vorgabe zurück.
    ``value or default`` ist falsch, weil es aus 0 wieder die Vorgabe macht."""
    value = (source or {}).get("season_weight")
    if value is None or isinstance(value, bool):
        return default
    try:
        weight = float(value)
    except (TypeError, ValueError):
        return default
    if weight != weight or weight in (float("inf"), float("-inf")) or weight < 0:
        return default
    return weight


# Default weights by source category — admin can override per object
DEFAULT_WEIGHT = {
    "major": 3.0, "tournament": 2.0, "mini": 1.25,
    "fastlap": 1.0, "fun": 0.75, "event": 0.5, "custom": 1.0,
}

SOURCE_LABELS = {
    "major": "Major-Turniere",
    "tournament": "Turniere",
    "mini": "Mini-Turniere",
    "challenge": "Challenges",
    "fastlap": "Fast Lap",
    "fun": "Fun-Challenges",
    "event": "Events",
    "custom": "Korrekturen",
}

# Sources that count toward the 4-per-month farming cap
FARMABLE_SOURCES = {"fastlap", "fun"}


def _source_label(source_type: str | None) -> str:
    if not source_type:
        return "Unbekannt"
    return SOURCE_LABELS.get(source_type, source_type.replace("_", " ").title())


def is_correction(entry: dict) -> bool:
    """Korrektur von Hand (#2123, ER10): zählt immer, wird nie gestrichen und ist keine Teilnahme (Wertung)."""
    return entry.get("source_type") == "custom"


def _round_points(value) -> float:
    return round(float(value or 0), 1)


def _summarise_point_entries(entries: list[dict], drop_worst: int = 0) -> dict:
    """Build an explainable per-source summary for already fetched rows. Korrekturen (``custom``, #2123) zählen immer
    und nie als Streichresultat - ein Abzug von -15 ließe sich sonst einfach streichen."""
    corrections = [item for item in entries if is_correction(item)]
    sorted_entries = sorted((item for item in entries if not is_correction(item)),
                            key=lambda item: float(item.get("total_points") or 0), reverse=True)
    if drop_worst and len(sorted_entries) > drop_worst:
        kept = sorted_entries[: len(sorted_entries) - drop_worst]
        dropped = sorted_entries[len(sorted_entries) - drop_worst:]
    else:
        kept = sorted_entries
        dropped = []
    kept = kept + corrections

    by_source: dict[str, dict] = {}
    for item in kept:
        source_type = item.get("source_type") or "custom"
        summary = by_source.setdefault(source_type, {
            "source_type": source_type,
            "label": _source_label(source_type),
            "entries": 0,
            "wins": 0,
            "total_points": 0.0,
            "raw_points": 0.0,
            "bonus_points": 0.0,
            "farming_capped_entries": 0,
        })
        summary["entries"] += 1
        if item.get("rank") == 1:
            summary["wins"] += 1
        summary["total_points"] += float(item.get("total_points") or 0)
        summary["raw_points"] += float(item.get("raw_points") or 0)
        summary["bonus_points"] += float(item.get("bonus_points") or 0)
        if item.get("farming_capped"):
            summary["farming_capped_entries"] += 1

    breakdown = []
    for summary in by_source.values():
        summary["total_points"] = _round_points(summary["total_points"])
        summary["raw_points"] = _round_points(summary["raw_points"])
        summary["bonus_points"] = _round_points(summary["bonus_points"])
        breakdown.append(summary)
    breakdown.sort(key=lambda item: item["total_points"], reverse=True)

    return {
        "source_breakdown": breakdown,
        "dropped_events": len(dropped),
        "dropped_points": _round_points(sum(float(item.get("total_points") or 0) for item in dropped)),
    }


async def _leaderboard_breakdowns(
    db,
    *,
    season_id: str,
    ids: list[str],
    teams: bool,
    source_type: str | None,
    drop_worst: int,
    source_ids: list[str] | None = None,
) -> dict[str, dict]:
    if not ids:
        return {}
    id_field = "team_id" if teams else "user_id"
    match: dict = {
        "season_id": season_id,
        id_field: {"$in": ids},
    }
    if source_type:
        match["source_type"] = source_type
    if source_ids is not None:
        match["source_id"] = {"$in": list(source_ids)}
    projection = {
        "_id": 0,
        "id": 1,
        id_field: 1,
        "source_type": 1,
        "rank": 1,
        "raw_points": 1,
        "total_points": 1,
        "bonus_points": 1,
        "farming_capped": 1,
    }
    entries = await db.season_points.find(match, projection).to_list(50000)
    grouped: dict[str, list[dict]] = {item_id: [] for item_id in ids}
    for entry in entries:
        item_id = entry.get(id_field)
        if item_id in grouped:
            grouped[item_id].append(entry)
    return {item_id: _summarise_point_entries(rows, drop_worst) for item_id, rows in grouped.items()}


async def _achievement_summaries(db, user_ids: list[str]) -> dict[str, dict]:
    """Return non-negative profile achievement counts/points per user.

    These are intentionally separate from Jahreswertung points so the UI can
    explain the difference instead of mixing two scoring systems silently.
    """
    if not user_ids:
        return {}
    # „Erfolge öffentlich“ aus (#2126): in der Jahreswertung bleibt der Rang, Zahl und Punkte der Erfolge stehen auf 0.
    hidden = {row["id"] async for row in db.users.find({"id": {"$in": user_ids}, "privacy_achievements_public": False}, {"_id": 0, "id": 1})}
    awards = await db.user_achievements.find(
        {"user_id": {"$in": [user_id for user_id in user_ids if user_id not in hidden]}},
        {"_id": 0, "user_id": 1, "tier_code": 1, "group_code": 1},
    ).to_list(50000)
    tier_codes = list({a.get("tier_code") for a in awards if a.get("tier_code")})
    tiers = {}
    if tier_codes:
        tiers = {t["code"]: t for t in await db.achievements.find(
            {"code": {"$in": tier_codes}},
            {"_id": 0, "code": 1, "group_code": 1, "points": 1},
        ).to_list(50000)}
    group_codes = list({
        (tiers.get(a.get("tier_code")) or {}).get("group_code") or a.get("group_code")
        for a in awards
        if a.get("tier_code") or a.get("group_code")
    })
    groups = {}
    if group_codes:
        groups = {g["code"]: g for g in await db.achievement_groups.find(
            {"code": {"$in": group_codes}},
            {"_id": 0, "code": 1, "is_negative": 1},
        ).to_list(1000)}

    summaries: dict[str, dict] = {
        user_id: {"achievement_count": 0, "achievement_points": 0}
        for user_id in user_ids
    }
    for award in awards:
        tier = tiers.get(award.get("tier_code")) or {}
        group_code = tier.get("group_code") or award.get("group_code")
        group = groups.get(group_code) or {}
        if group.get("is_negative"):
            continue
        summary = summaries.setdefault(award.get("user_id"), {"achievement_count": 0, "achievement_points": 0})
        summary["achievement_count"] += 1
        if group_code not in ("level_progression", "level_milestones"):
            summary["achievement_points"] += int(tier.get("points") or 0)
    return summaries


# ---------- Award helpers ----------
async def _active_season(db) -> dict | None:
    """Die aktive Jahreswertung. Aktiv ist höchstens eine (#2123, ER7: das Aktivieren einer zweiten lehnt der Server
    ab). Stehen aus der Zeit davor noch mehrere auf „Aktiv“, bleibt die Auswahl bewusst wie bisher (die erste, die die
    Datenbank liefert) - sonst wanderten neue Punkte nach dem Update in eine andere Saison. Die Verwaltung warnt dann
    („mehrere aktive Wertungen“), bis eine abgeschlossen ist."""
    return await db.seasons.find_one({"status": "active"}, {"_id": 0})


async def _farming_count_this_month(db, user_id: str, source_type: str, season_id: str) -> int:
    """Count how many farmable awards this user already collected this month in
    the active season."""
    if source_type not in FARMABLE_SOURCES:
        return 0
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
    return await db.season_points.count_documents({
        "season_id": season_id,
        "user_id": user_id,
        "source_type": {"$in": list(FARMABLE_SOURCES)},
        "created_at": {"$gte": month_start},
        "farming_exempt": {"$ne": True},
    })


async def award_points(
    *,
    user_id: str | None = None,
    team_id: str | None = None,
    source_type: SourceType,
    source_id: str | None,
    source_name: str | None = None,
    rank: int | None = None,
    num_participants: int = 1,
    weight: float | None = None,
    bonus: int = 0,
    bonus_reason: str | None = None,
    farming_exempt: bool = False,
) -> dict | None:
    """Persist a season points entry and return it (or None if no active season)."""
    db = get_db()
    season = await _active_season(db)
    if not season:
        return None
    season_id = season["id"]
    if weight is None:
        weight = DEFAULT_WEIGHT.get(source_type, 1.0)
    if source_id:
        existing = await db.season_points.find_one(
            {
                "season_id": season_id,
                "source_type": source_type,
                "source_id": source_id,
                "user_id": user_id,
                "team_id": team_id,
            },
            {"_id": 0},
        )
        if existing:
            return existing
    doc = await _points_doc(db, season_id=season_id, user_id=user_id, team_id=team_id, source_type=source_type,
                            source_id=source_id, source_name=source_name, rank=rank, num_participants=num_participants,
                            weight=weight, bonus=bonus, bonus_reason=bonus_reason, farming_exempt=farming_exempt)
    if source_id:
        # Einmal je Saison, Quelle und Person (#1584): Upsert statt Lesen-dann-Schreiben.
        key = {"season_id": season_id, "source_type": source_type, "source_id": source_id, "user_id": user_id, "team_id": team_id}
        written = await db.season_points.update_one(key, {"$setOnInsert": doc}, upsert=True)
        if getattr(written, "upserted_id", None) is None:
            return await db.season_points.find_one(key, {"_id": 0})
    else:
        await db.season_points.insert_one(doc)
    # Live-Einbettung „Rangliste“ (#569): neue Punkte = Nachricht im Discord aktualisieren.
    from services.discord_embed_queue import request_refresh
    request_refresh("ranking")
    doc.pop("_id", None)
    return doc


def _points_values(rank: int | None, num_participants: int, weight: float, bonus: int, farming_multiplier: float) -> dict:
    """Die Punkte-Formel an einer Stelle: Basis nach Platz × Gewicht × Teilnehmerfaktor + Bonus, dann Farming-Faktor."""
    base = base_points_for_rank(rank, participated=True)
    factor = participant_factor(num_participants)
    raw = round(base * weight * factor + bonus, 1)
    return {"base_points": base, "participant_factor": factor, "raw_points": raw,
            "total_points": round(raw * farming_multiplier, 1)}


async def _points_doc(db, *, season_id: str, user_id: str | None, team_id: str | None, source_type: str, source_id: str | None,
                      source_name: str | None, rank: int | None, num_participants: int, weight: float, bonus: int,
                      bonus_reason: str | None, farming_exempt: bool) -> dict:
    farming_multiplier = 1.0
    farming_capped = False
    if user_id and not farming_exempt and source_type in FARMABLE_SOURCES:
        prior = await _farming_count_this_month(db, user_id, source_type, season_id)
        if prior >= 4:
            farming_multiplier = 0.5
            farming_capped = True
    values = _points_values(rank, num_participants, weight, bonus, farming_multiplier)
    return {
        "id": new_id(),
        "season_id": season_id,
        "user_id": user_id,
        "team_id": team_id,
        "source_type": source_type,
        "source_id": source_id,
        "source_name": source_name,
        "rank": rank,
        "num_participants": num_participants,
        "base_points": values["base_points"],
        "weight": weight,
        "participant_factor": values["participant_factor"],
        "bonus_points": bonus,
        "bonus_reason": bonus_reason,
        "farming_multiplier": farming_multiplier,
        "farming_capped": farming_capped,
        "farming_exempt": farming_exempt,
        "raw_points": values["raw_points"],
        "total_points": values["total_points"],
        "created_at": now_utc().isoformat(),
    }


async def resync_source_points(*, season_id: str, source_type: SourceType, source_id: str, source_name: str | None,
                               ranking: list[tuple[str, int]], weight: float) -> dict:
    """Saisonpunkte einer Quelle an eine neue Rangfolge angleichen (#1584) - nach einer Korrektur veröffentlichter
    Ergebnisse. Gerechnet wird in der Saison, in der die Punkte vergeben wurden, mit dem Gewicht der Quelle; Bonus und
    Farming-Faktor bestehender Einträge bleiben. Wer nicht mehr in der Rangfolge steht, verliert die Punkte dieser Quelle.
    ``ranking``: (Person, Platz), Platz 1 zuerst. Gibt die Zahl der geänderten, neuen und entfernten Einträge zurück."""
    counts = await _resync_rows(get_db(), season_id=season_id, source_type=source_type, source_id=source_id,
                                source_name=source_name, wanted=[(user_id, None, rank) for user_id, rank in ranking],
                                num_participants=max(len(ranking), 1), weight=weight)
    if any(counts.values()):
        from services.discord_embed_queue import request_refresh
        request_refresh("ranking")
    return counts


async def _resync_rows(db, *, season_id: str, source_type: str, source_id: str, source_name: str | None,
                       wanted: list[tuple[str | None, str | None, int | None]], num_participants: int, weight: float) -> dict:
    """Die Einträge einer Quelle in einer Saison auf ``wanted`` (Person, Team, Platz) bringen: fehlende anlegen,
    abweichende neu rechnen, übrige entfernen. Bonus und Farming-Faktor bestehender Einträge bleiben."""
    existing = {(row.get("user_id"), row.get("team_id")): row for row in await db.season_points.find(
        {"season_id": season_id, "source_type": source_type, "source_id": source_id}, {"_id": 0}).to_list(None)}
    counts = {"updated": 0, "added": 0, "removed": 0}
    stamp = now_utc().isoformat()
    seen: set[tuple] = set()
    for user_id, team_id, rank in wanted:
        if (user_id, team_id) in seen:
            continue  # je Person bzw. Team nur ein Eintrag je Quelle - der erste (beste) Platz zählt
        seen.add((user_id, team_id))
        row = existing.pop((user_id, team_id), None)
        if row is None:
            doc = await _points_doc(db, season_id=season_id, user_id=user_id, team_id=team_id, source_type=source_type,
                                    source_id=source_id, source_name=source_name, rank=rank, num_participants=num_participants,
                                    weight=weight, bonus=0, bonus_reason=None, farming_exempt=False)
            key = {"season_id": season_id, "source_type": source_type, "source_id": source_id, "user_id": user_id, "team_id": team_id}
            written = await db.season_points.update_one(key, {"$setOnInsert": doc}, upsert=True)
            if getattr(written, "upserted_id", None) is not None:
                counts["added"] += 1
            continue
        # Das Gewicht kommt aus der Quelle (Wertungsgewicht der Challenge) - es kann sich mit Begründung ändern.
        values = _points_values(rank, num_participants, weight, int(row.get("bonus_points") or 0), float(row.get("farming_multiplier") or 1.0))
        if (row.get("rank") != rank or row.get("num_participants") != num_participants or row.get("total_points") != values["total_points"]
                or row.get("weight") != weight or (source_name is not None and row.get("source_name") != source_name)):
            change = {"rank": rank, "num_participants": num_participants, "weight": weight, **values, "updated_at": stamp}
            if source_name is not None:
                change["source_name"] = source_name
            await db.season_points.update_one({"id": row["id"]}, {"$set": change})
            counts["updated"] += 1
    for row in existing.values():
        await db.season_points.delete_one({"id": row["id"]})
        counts["removed"] += 1
    return counts


# Turniere zählen je nach Gewicht als Mini, Normal oder Major (#2123): dieselbe Quelle, drei mögliche Typen.
TOURNAMENT_SOURCE_TYPES = ("mini", "tournament", "major")
# Nur in diesen Wertungen ändert ein Abgleich noch etwas - abgeschlossene und archivierte bleiben (#2123).
OPEN_SEASON_STATUSES = ("draft", "active")


def tournament_source_type(weight: float) -> str:
    """Typ eines Turniers in der Jahreswertung nach seinem Gewicht: unter 1,5 Mini, ab 2,5 Major, sonst Normal."""
    return "mini" if weight < 1.5 else ("major" if weight >= 2.5 else "tournament")


async def sync_tournament_points(*, tournament_id: str, source_name: str | None, weight: float,
                                 wanted: list[tuple[str | None, str | None, int | None]], num_participants: int) -> dict:
    """Jahrespunkte eines Turniers beim (erneuten) Veröffentlichen an die aktuelle Rangfolge angleichen (#2123, TA22).

    Bisher legte das Veröffentlichen nur neu an: nach einer Korrektur blieben die alten Plätze stehen, und wer zwischen
    zwei Veröffentlichungen das Gewicht (Mini/Normal/Major) änderte, bekam einen zweiten Eintrag unter dem anderen Typ.
    Jetzt gilt je Turnier genau ein Satz Einträge: in der Saison, in der seine Punkte schon stehen (sonst der aktiven),
    unter dem Typ des aktuellen Gewichts. Einträge desselben Turniers mit anderem Typ oder in einer anderen Saison fallen
    weg. ``wanted``: (Person, Team, Platz) - Platz ``None`` heißt Teilnahme. Leer (Gewicht 0, Liga-Staffel) entfernt alle
    Einträge des Turniers. Gibt die Zahlen und die Saison zurück.

    Abgeschlossene Wertungen bleiben, wie sie sind: steht ein Eintrag des Turniers in einer Saison, die weder Entwurf
    noch aktiv ist, ändert der Abgleich nichts und meldet ``skipped`` (Protokoll und Hinweis im Admin)."""
    db = get_db()
    previous = await db.season_points.find(
        {"source_id": tournament_id, "source_type": {"$in": list(TOURNAMENT_SOURCE_TYPES)}},
        {"_id": 0, "id": 1, "season_id": 1, "source_type": 1, "created_at": 1}).to_list(None)
    if previous:
        # Die ursprüngliche Saison: die des ältesten Eintrags.
        season_id = min(previous, key=lambda row: str(row.get("created_at") or "")).get("season_id")
    else:
        season = await _active_season(db)
        season_id = season["id"] if season else None
    counts = {"updated": 0, "added": 0, "removed": 0, "season_id": season_id, "republished": bool(previous),
              "skipped": False}
    if not season_id:
        return counts
    touched = {season_id} | {row.get("season_id") for row in previous}
    closed = [s["id"] for s in await db.seasons.find(
        {"id": {"$in": sorted(t for t in touched if t)}, "status": {"$nin": list(OPEN_SEASON_STATUSES)}},
        {"_id": 0, "id": 1}).to_list(None)]
    if closed:
        counts.update(skipped=True, closed_seasons=sorted(closed))
        return counts
    source_type = tournament_source_type(weight)
    for row in previous:
        if row.get("season_id") != season_id or row.get("source_type") != source_type:
            await db.season_points.delete_one({"id": row["id"]})
            counts["removed"] += 1
    changed = await _resync_rows(db, season_id=season_id, source_type=source_type, source_id=tournament_id,
                                 source_name=source_name, wanted=list(wanted), num_participants=num_participants,
                                 weight=weight)
    for key in ("updated", "added", "removed"):
        counts[key] += changed[key]
    if counts["updated"] or counts["added"] or counts["removed"]:
        from services.discord_embed_queue import request_refresh
        request_refresh("ranking")
    return counts


async def revoke_source_points(*, source_type: SourceType, source_id: str, user_id: str) -> dict:
    """Die Punkte einer Person aus einer Quelle zurücknehmen (#2127, EV12) - etwa einen zurückgenommenen Check-in.

    Abgeschlossene Wertungen bleiben, wie sie sind (wie ``sync_tournament_points``): solche Einträge bleiben stehen und
    werden nur gezählt. Mehrfach aufgerufen ändert sich nichts mehr."""
    db = get_db()
    rows = await db.season_points.find(
        {"source_type": source_type, "source_id": source_id, "user_id": user_id}, {"_id": 0, "id": 1, "season_id": 1}).to_list(None)
    if not rows:
        return {"removed": 0, "kept_closed": 0}
    closed = {s["id"] for s in await db.seasons.find(
        {"id": {"$in": sorted({row.get("season_id") for row in rows if row.get("season_id")})}, "status": {"$nin": list(OPEN_SEASON_STATUSES)}},
        {"_id": 0, "id": 1}).to_list(None)}
    removed = 0
    for row in rows:
        if row.get("season_id") in closed:
            continue
        written = await db.season_points.delete_one({"id": row["id"]})
        removed += int(written.deleted_count)
    if removed:
        from services.discord_embed_queue import request_refresh
        request_refresh("ranking")
    return {"removed": removed, "kept_closed": len(rows) - removed}


async def aggregate_leaderboard(
    *,
    season_id: str | None = None,
    only_members: bool = False,
    only_community: bool = False,
    rookie_only: bool = False,
    teams: bool = False,
    source_type: str | None = None,
    source_ids: list[str] | None = None,
    limit: int = 100,
) -> list[dict]:
    """Aggregate season points into a ranked leaderboard.

    ``source_ids`` (#628): only points from these tournaments/challenges - the ranking of one Discord server's games."""
    db = get_db()
    if not season_id:
        season = await _active_season(db)
        if not season:
            return []
        season_id = season["id"]
    else:
        season = await db.seasons.find_one({"id": season_id}, {"_id": 0})

    try:
        drop_worst = max(int((season or {}).get("drop_worst") or 0), 0)
    except (TypeError, ValueError):
        drop_worst = 0

    match: dict = {"season_id": season_id}
    if source_type:
        match["source_type"] = source_type
    if source_ids is not None:
        match["source_id"] = {"$in": list(source_ids)}
    if teams:
        match["team_id"] = {"$ne": None}
    else:
        match["user_id"] = {"$ne": None}

    group_field = "$team_id" if teams else "$user_id"
    group_stage = {
        "_id": group_field,
        "total": {"$sum": "$total_points"},
        "raw": {"$sum": "$raw_points"},
        # Korrekturen von Hand (#2123) sind keine Wertung - sie zählen bei den Punkten, nicht bei den Teilnahmen.
        "events": {"$sum": {"$cond": [{"$eq": ["$source_type", "custom"]}, 0, 1]}},
        "wins": {"$sum": {"$cond": [{"$eq": ["$rank", 1]}, 1, 0]}},
    }
    if drop_worst:
        group_stage["entries"] = {
            "$push": {
                "total": "$total_points",
                "raw": "$raw_points",
                "source_type": "$source_type",
            },
        }

    pipeline = [
        {"$match": match},
        {"$group": group_stage},
    ]
    if not drop_worst:
        pipeline.extend([
            {"$sort": {"total": -1}},
            {"$limit": limit * 2 if (only_members or only_community or rookie_only) else limit},
        ])
    rows_limit = max(limit * 5, 20000) if drop_worst else limit * 5
    rows = await db.season_points.aggregate(pipeline).to_list(rows_limit)

    if drop_worst:
        for r in rows:
            # Gestrichen wird nur unter echten Wertungen - Korrekturen zählen immer (#2123).
            entries = [item for item in r.get("entries") or [] if not is_correction(item)]
            corrections = [item for item in r.get("entries") or [] if is_correction(item)]
            if len(entries) > drop_worst:
                kept = sorted(entries, key=lambda item: float(item.get("total") or 0), reverse=True)[: len(entries) - drop_worst]
            else:
                kept = entries
            kept = kept + corrections
            r["total"] = sum(float(item.get("total") or 0) for item in kept)
            r["raw"] = sum(float(item.get("raw") or 0) for item in kept)
        rows.sort(key=lambda item: item.get("total", 0), reverse=True)

    if teams:
        team_ids = [r["_id"] for r in rows]
        # Aufgelöste Teams (#2128, TM8) behalten ihren Platz und Namen in der Wertung.
        from services.team_history import teams_by_id
        team_map = await teams_by_id(db, team_ids, {"_id": 0, "id": 1, "name": 1, "logo_url": 1, "slug": 1})
        breakdowns = await _leaderboard_breakdowns(
            db,
            season_id=season_id,
            ids=team_ids,
            teams=True,
            source_type=source_type,
            source_ids=source_ids,
            drop_worst=drop_worst,
        )
        out = []
        for r in rows:
            team = team_map.get(r["_id"])
            if not team:
                continue
            breakdown = breakdowns.get(r["_id"], {})
            out.append({**team, "total_points": round(r["total"], 1),
                        "season_points": round(r["total"], 1),
                        "raw_points": round(r["raw"], 1), "events": r["events"],
                        "wins": r.get("wins", 0),
                        "source_breakdown": breakdown.get("source_breakdown", []),
                        "dropped_events": breakdown.get("dropped_events", 0),
                        "dropped_points": breakdown.get("dropped_points", 0.0)})
        return out[:limit]

    user_ids = [r["_id"] for r in rows]
    users = {u["id"]: u for u in await db.users.find(
        {"id": {"$in": user_ids}, "is_banned": {"$ne": True}},
        {"_id": 0, "id": 1, "username": 1, "display_name": 1, "avatar_url": 1,
         "is_club_member": 1, "user_type": 1, "created_at": 1},
    ).to_list(500)}
    breakdowns = await _leaderboard_breakdowns(
        db,
        season_id=season_id,
        ids=user_ids,
        teams=False,
        source_type=source_type,
        source_ids=source_ids,
        drop_worst=drop_worst,
    )
    achievement_summaries = await _achievement_summaries(db, user_ids)
    out = []
    for r in rows:
        u = users.get(r["_id"])
        if not u:
            continue
        if only_members and not u.get("is_club_member"):
            continue
        if only_community and u.get("is_club_member"):
            continue
        if rookie_only:
            try:
                created = datetime.fromisoformat((u.get("created_at") or "").replace("Z", "+00:00"))
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                age_days = (datetime.now(timezone.utc) - created).days
                if age_days > 365:
                    continue
            except (ValueError, TypeError):
                continue
        breakdown = breakdowns.get(r["_id"], {})
        achievements = achievement_summaries.get(r["_id"], {})
        out.append({**u, "total_points": round(r["total"], 1),
                    "season_points": round(r["total"], 1),
                    "raw_points": round(r["raw"], 1), "events": r["events"],
                    "wins": r.get("wins", 0),
                    "achievement_count": achievements.get("achievement_count", 0),
                    "achievement_points": achievements.get("achievement_points", 0),
                    "profile_points": achievements.get("achievement_points", 0),
                    "source_breakdown": breakdown.get("source_breakdown", []),
                    "dropped_events": breakdown.get("dropped_events", 0),
                    "dropped_points": breakdown.get("dropped_points", 0.0)})
        if len(out) >= limit:
            break
    return out


# Konto-Felder, die keine öffentliche Antwort der Jahreswertung trägt (#2700) - sie stehen nur in der internen Fassung.
INTERNAL_STANDING_FIELDS = ("created_at", "user_type", "is_club_member")


async def shown_standings(db, season_id: str, rows: list[dict], viewer: dict | None, *, public: bool = False) -> list[dict]:
    """Die Jahreswertung, wie ``viewer`` sie sehen darf (#2700, Regel aus ``services/profile_avatars.py``) - aus der
    ungefilterten Fassung (``aggregate_leaderboard`` oder die Ersatzrechnung der Saisonseite), als neue Zeilen.

    Ohne gelistetes Profil: der Benutzername im angezeigten Namen (``hidden_person_name``); kein Bild, kein Anzeigename,
    kein ``username`` (also kein Profil-Link) und statt der Kennung (``id``, ``user_id``) eine Ersatzkennung je Saison
    (``season:<id>``). Die eigene Zeile bleibt echt und trägt ``own``. Die Leitung mit bestätigter Zwei-Faktor-Anmeldung
    (Bereich Turnierleitung, der die Saisons verwaltet) behält Namen und Kennungen; Bilder sieht auch sie nur bei
    gelistetem Profil (#2676). ``public`` (Discord): immer die Fassung für Fremde. Konto-Felder aus
    ``INTERNAL_STANDING_FIELDS`` fallen für alle weg. Interne Aufrufer (Abschluss, Gewinne, ``season_ranks``,
    Jahresrückblick) nehmen die ungefilterte Fassung."""
    from services.permissions import is_confirmed_tournament_lead
    from services.profile_avatars import hidden_names, hidden_person_name, listed_accounts, stand_in_id

    lead = not public and is_confirmed_tournament_lead(viewer)
    viewer_id = (viewer or {}).get("id")
    ids = [row.get("user_id") or row.get("id") for row in rows]
    listed = await listed_accounts(db, ids)
    names = {} if lead else await hidden_names(db, ids)
    shown = []
    for source in rows:
        row = {key: value for key, value in source.items() if key not in INTERNAL_STANDING_FIELDS}
        uid = row.get("user_id") or row.get("id")
        row["own"] = bool(uid and uid == viewer_id)
        if uid and not row["own"] and uid not in listed:
            row["avatar_url"] = None
            if not lead:
                stand_in = stand_in_id(f"season:{season_id}", uid)
                row.update({key: stand_in for key in ("id", "user_id") if key in row})
                row["username"] = None
                row["display_name"] = names.get(uid) or hidden_person_name(None)
        shown.append(row)
    return shown
