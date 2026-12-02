"""Die Jahreszahl auf dem Band eines Wappens (#2741) - ein Blatt-Modul, damit Profil (badges.py) und Teilen-Bild
(achievement_share, #2743) dieselbe Zahl schreiben, ohne sich gegenseitig zu importieren."""
from __future__ import annotations

import re

BAND_YEAR_GROUPS = ("year_champion", "season_mvp")


def season_year(season: dict | None) -> str | None:
    """Die Jahreszahl einer Jahreswertung (#2741, Band von Jahressieger und Saison-MVP): aus dem Namen („Jahreswertung
    2026“), sonst aus dem Beginn bzw. Ende."""
    if not season:
        return None
    hit = re.search(r"\b(20\d\d)\b", str(season.get("name") or ""))
    if hit:
        return hit.group(1)
    for key in ("start_date", "end_date"):
        hit = re.match(r"(\d{4})-", str(season.get(key) or ""))
        if hit:
            return hit.group(1)
    return None


async def band_year(db, user_id: str, award: dict | None, group_code: str | None) -> str | None:
    """Die Jahreszahl der Saison auf dem Band (#2741) - nicht das Jahr der Vergabe. Steht die Jahreswertung im Grund der
    Vergabe, gilt sie; beim Jahressieger sonst die früheste gewonnene. Ohne Saison keine Zahl (das Band zeigt dann einen
    Stern)."""
    if group_code not in BAND_YEAR_GROUPS or not award:
        return None
    ref = ((award.get("context") or {}).get("reason") or {}).get("ref") or {}
    season = None
    if ref.get("type") == "season" and ref.get("id"):
        season = await db.seasons.find_one({"id": ref["id"]}, {"_id": 0, "name": 1, "start_date": 1, "end_date": 1})
    if season is None and group_code == "year_champion":
        won = [row["season_id"] async for row in db.season_standings.find({"user_id": user_id, "rank": 1}, {"_id": 0, "season_id": 1}) if row.get("season_id")]
        seasons = [s async for s in db.seasons.find({"id": {"$in": won}}, {"_id": 0, "name": 1, "start_date": 1, "end_date": 1})] if won else []
        seasons.sort(key=lambda s: str(s.get("start_date") or s.get("end_date") or ""))
        season = seasons[0] if seasons else None
    return season_year(season)
