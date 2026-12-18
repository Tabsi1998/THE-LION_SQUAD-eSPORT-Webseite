"""Liga-Abzeichen (#1638): was das Wappen braucht - ein Blatt-Modul ohne Abhängigkeiten.

Profil, Teamseite, Historie (``league_current``, ``league_history``, ``team_page``) und das Saisonfinale am TV bzw. die
Discord-Meldungen (``league_finale``, #2561) nehmen es von hier. ``league_current.badge`` bleibt als Name erhalten.
"""
from __future__ import annotations


def badge(division: dict | None, *, champion: bool = False) -> dict | None:
    """Was das Liga-Abzeichen braucht: ``{level, nickname, champion}`` - ``None`` ohne Liga N. Dazu ``name``, wenn die
    Liga N einen freien Namen trägt (#2405) - sonst zeigt das Wappen „Liga N“."""
    level = (division or {}).get("level")
    if not isinstance(level, int) or level < 1:
        return None
    nickname = " ".join(str((division or {}).get("nickname") or "").split()) or None
    name = " ".join(str((division or {}).get("display_name") or "").split()) or None
    out = {"level": level, "nickname": nickname, "champion": bool(champion)}
    if name:
        out["name"] = name
    return out
