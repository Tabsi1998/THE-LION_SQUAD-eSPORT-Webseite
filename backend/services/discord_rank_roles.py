"""Löwenrang als Discord-Rolle (#2233): zwölf Rollen „Löwenrang · Jungtier“ … „Löwenrang · Löwenkönig“.

Der Bot gleicht sie im Rollenabgleich (``BotRunner.sync_roles``, alle zehn Minuten) mit ab - wie die Vereinsrollen (#629):
nur verknüpfte Konten, nur diese zwölf Rollen. Genau eine Rang-Rolle je Person; steigt jemand auf, geht die alte weg.
Wer die Verknüpfung trennt oder gesperrt ist, verliert die Rang-Rolle beim nächsten Lauf - die Rang-Rollen gehören
nur dem Bot, darum räumt er sie auch bei Personen ab, die er nicht (mehr) kennt.

- **Schalter:** ``settings.discord.rank_roles`` („Löwenrang als Rolle“, Vorgabe aus). Er gilt für den Hauptserver;
  ein Unterserver macht nur mit, wenn er im Server-Verzeichnis (#624) zusätzlich ``rank_roles`` an hat.
- **Anlegen:** fehlende Rang-Rollen legt der Bot selbst an - ohne den Schalter „Fehlende Rollen anlegen“, denn es gibt
  sie nur für diese Funktion. Farbe wie ``loewenRang.js``: Cyan bis Rang 5, Gold ab Rang 6.
- **Icon:** der Löwenrang-Rahmen (``assets/loewen_rang``, Kopie der 160-px-Fassung aus ``frontend/public``). Rollen-Icons
  gibt es nur auf Servern mit Boost-Stufe 2 (Discord-Funktion ``ROLE_ICONS``); sonst lässt der Bot das Icon weg.
- **Sofort:** nach einem Aufstieg, einem Prestige oder dem Trennen (``discord_rank_refresh.refresh_soon``) - der Lauf alle zehn Minuten fängt
  alles auf, was dabei nicht geklappt hat.

MEE6-Level-Rollen fasst der Bot nicht an; sie entfernt der Betreiber von Hand.
"""
from __future__ import annotations

import io
import logging
from functools import lru_cache
from pathlib import Path

from services.levels import RANK_NAMES, rank_for_level

logger = logging.getLogger(__name__)

PREFIX = "Löwenrang · "
CYAN = 0x23AAE1
GOLD = 0xFFD700
GOLD_FROM = 6
ICON_DIR = Path(__file__).resolve().parents[1] / "assets" / "loewen_rang"
ICON_FEATURE = "ROLE_ICONS"
RANKS = tuple(range(1, len(RANK_NAMES) + 1))


def role_name(rank: int) -> str:
    return f"{PREFIX}{RANK_NAMES[rank - 1]}"


def role_color(rank: int) -> int:
    return GOLD if rank >= GOLD_FROM else CYAN


def role_names() -> dict[tuple[str, int], str]:
    """Die zwölf Rang-Rollen als verwaltete Rollen: ``("rank", 1)`` … ``("rank", 12)``."""
    return {("rank", rank): role_name(rank) for rank in RANKS}


def enabled(settings: dict | None) -> bool:
    return bool((settings or {}).get("rank_roles"))


def applies(settings: dict | None, row: dict | None) -> bool:
    """Gilt der Abgleich auf diesem Server? Hauptserver (oder noch kein Verzeichnis) mit dem Schalter, ein Unterserver
    nur mit seinem eigenen Schalter dazu."""
    if not enabled(settings):
        return False
    return row is None or row.get("role") == "main" or bool(row.get("rank_roles"))


def icons_possible(guild) -> bool:
    return ICON_FEATURE in set(getattr(guild, "features", None) or [])


@lru_cache(maxsize=len(RANK_NAMES))
def icon_png(rank: int) -> bytes | None:
    """Der Rahmen als PNG (Discord nimmt für Rollen-Icons PNG oder JPEG, höchstens 256 KB)."""
    path = ICON_DIR / f"rang-{rank:02d}-160.webp"
    try:
        from PIL import Image

        with Image.open(path) as image:
            out = io.BytesIO()
            image.convert("RGBA").save(out, format="PNG", optimize=True)
            return out.getvalue()
    except Exception:  # noqa: BLE001 - ohne Bild eben ohne Icon
        logger.warning("[discord] Löwenrang-Icon %s fehlt", rank, exc_info=True)
        return None


async def ranks_of(db, user_ids: list[str]) -> dict[str, int]:
    """Rang je verknüpfter Person - ohne gesperrte Konten (sie verlieren die Rolle)."""
    from services.discord_emojis import levels_of

    if not user_ids:
        return {}
    active = {user["id"] for user in await db.users.find({"id": {"$in": user_ids}, "is_active": {"$ne": False}}, {"_id": 0, "id": 1})
              .to_list(len(user_ids) + 1)}
    return {user_id: rank_for_level(level) for user_id, level in (await levels_of(db, sorted(active))).items()}


def preview(icons: bool | None = None) -> list[dict]:
    """Für den Admin: welche Rollen der Bot anlegt."""
    return [{"rank": rank, "name": role_name(rank), "color": f"#{role_color(rank):06X}", "icon": f"/assets/loewen-rang/rang-{rank:02d}-160.webp",
             "with_icon": icons} for rank in RANKS]
