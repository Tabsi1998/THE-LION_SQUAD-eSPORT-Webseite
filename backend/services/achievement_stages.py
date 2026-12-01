"""Stufen-Gruppen im Fortschritt: „App-Nutzer“ und „Überall dabei“ zählen die erreichte Stufe (1, 2, 3) - ihr Ziel je
Stufe ist die Stufen-Nummer. Als Fortschritt stand deshalb „0/2“ bei „30 Tage mit der App“ und „0/3“ bei „mit Push“.
Hier steht je Stufe, was wirklich zählt:

- App-Nutzer I: ein Tag mit der App (x/1), II: 30 Tage (x/30), III: 30 Tage und Push - die Tage bis 29, der letzte
  Schritt kommt erst mit eingeschaltetem Push (ohne Push höchstens 29/30).
- Überall dabei: Server des Vereins, auf denen die Person ist, gegen das Ziel der Stufe (einer, die Hälfte, alle -
  ``achievement_counters.servers_for_stage``).

Vergeben wird weiter über die Stufe selbst (``app_user_stage``, ``discord_servers_stage``); hier geht es nur um die
Anzeige - Website und App lesen ``current``/``target`` aus derselben Antwort.
"""
from __future__ import annotations

APP_STAGE_KEY = "app_user_stage"
SERVER_STAGE_KEY = "discord_servers_stage"
STAGE_KEYS = frozenset({APP_STAGE_KEY, SERVER_STAGE_KEY})
APP_DAYS_FOR_STAGE = {1: 1, 2: 30, 3: 30}
# App-Nutzer III mit allen Tagen, aber ohne Push: Ein weiterer Tag hilft nicht - statt „29/30, Noch 1“ steht das da.
PUSH_HINT = "Push einschalten"


async def servers_enabled(db) -> int:
    """Eingeschaltete Discord-Server des Vereins - wie ``Context.club_servers`` sie zählt."""
    return len([row async for row in db.discord_guilds.find({"enabled": True}, {"_id": 0, "guild_id": 1, "left_at": 1}) if not row.get("left_at")])


def tier_progress(tier: dict, values: dict, *, enabled_servers: int = 0) -> tuple[int, int] | None:
    """(aktuell, Ziel) für eine Stufe einer Stufen-Gruppe - ``None`` für alle anderen Stufen."""
    key = tier.get("condition_key")
    stage = int(tier.get("progress_target") or 0)
    if key == APP_STAGE_KEY and stage in APP_DAYS_FOR_STAGE:
        need = APP_DAYS_FOR_STAGE[stage]
        days = min(int(values.get("app_days") or 0), need)
        if stage == 3 and not int(values.get("push_enabled") or 0):
            days = min(days, need - 1)
        return days, need
    if key == SERVER_STAGE_KEY and stage in (1, 2, 3):
        from services.achievement_counters import servers_for_stage
        need = servers_for_stage(stage, enabled_servers)
        return min(int(values.get("discord_guilds_joined") or 0), need), need
    return None


def tier_hint(tier: dict, values: dict) -> str | None:
    """Was statt „aktuell/Ziel“ und „Noch n“ dasteht, wenn Zählen allein nicht mehr hilft - sonst ``None``."""
    if tier.get("condition_key") == APP_STAGE_KEY and int(tier.get("progress_target") or 0) == 3:
        if int(values.get("app_days") or 0) >= APP_DAYS_FOR_STAGE[3] and not int(values.get("push_enabled") or 0):
            return PUSH_HINT
    return None
