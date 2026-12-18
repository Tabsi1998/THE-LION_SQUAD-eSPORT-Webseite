"""Der Name einer Liga N (#2405, F.3 S2): „Liga 1“, ein freier Name wie „Premier Division“, dazu der Beiname.

Ohne Abhängigkeiten, damit jede Stelle ihn nutzen kann (kein Import-Kreis). Alle Flächen - Ligaseite, TV, PDF, Profile,
App - lesen den Namen von hier statt selbst „Liga {level}“ zu bauen. Die Stufe bleibt ``level``.
"""

# Was eine Abfrage auf ``league_divisions`` mindestens holen muss, damit der Name stimmt.
NAME_FIELDS = {"level": 1, "nickname": 1, "display_name": 1}


def _text(value) -> str | None:
    return " ".join(str(value or "").split()) or None


def division_name(division: dict | None) -> str:
    """Der freie Name, sonst „Liga N“ - ohne Beiname. ``"Liga"`` ohne Stufe."""
    division = division or {}
    own = _text(division.get("display_name"))
    if own:
        return own
    level = division.get("level")
    return f"Liga {level}" if isinstance(level, int) else "Liga"


def division_label(division: dict | None) -> str:
    """„Liga 1“, „Liga 1 · Elite“, „Premier Division“ bzw. „Premier Division · Elite“."""
    nickname = _text((division or {}).get("nickname"))
    base = division_name(division)
    return f"{base} · {nickname}" if nickname else base
