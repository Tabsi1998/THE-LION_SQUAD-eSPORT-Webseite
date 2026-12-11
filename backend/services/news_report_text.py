"""News-Entwurf aus einem abgeschlossenen Turnier, einer Fast Lap oder einer Serie (#1668) - die Textbausteine.

Blatt-Modul ohne Datenbank: ``render(facts)`` macht aus den gesammelten Daten (``services/news_report_sources.py``)
Titel, Kurztext und den Beitrag in Markdown. Keine KI - feste Vorlagen im Vereinston, sachlich und ohne Übertreibung.
Damit nicht jeder Bericht gleich klingt, gibt es je Baustein mehrere Fassungen; welche, entscheidet die Kennung der
Quelle (``_pick``). So liefert ein zweiter Klick denselben Text, solange sich die Daten nicht ändern.

Die Daten (``facts``):

- ``kind``: ``tournament`` | ``fastlap`` | ``series``; ``source_id``; ``name``; ``game`` (oder ``None``)
- ``start``/``end``: Zeitpunkte (für ``date_text.format_range``); ``where``: Ort oder Veranstalter (oder ``None``)
- ``count`` und ``count_unit``: ``people`` | ``teams`` | ``drivers``
- ``podium`` und ``team_podium``: ``[{rank, name, detail, member}]``
- ``table`` und ``team_table``: ``{title, columns, rows, more}`` - ``rows``: ``{cells, member}``, Zellen als Text;
  Zeilen von Vereinsmitgliedern stehen fett
- ``club_name``: der Vereinsname aus dem Branding
- ``highlights``: ``[{label, text}]``
- ``members``: ``[{name, rank, of, team, previous_rank, feats}]`` - nur Vereinsmitglieder, nur öffentliche Namen
- ``link`` und ``link_label``: Adresse der Seite (beginnt mit „/“)

Namen kommen als Text in Markdown. Zeichen, die dort Fett, Code, Link oder eine Tabellenspalte auslösen würden,
werden durch gleich aussehende ersetzt (``plain_name``) - ein Gamertag wie „*Lion*“ bleibt so lesbar und wird nie
fett oder zur Spalte, „@name“ nie zur Erwähnung eines fremden Kontos.
"""
from __future__ import annotations

from datetime import datetime, timezone

from services.club_name import CLUB_NAME
from services.date_text import format_range

KIND_WORDS = {
    "tournament": {"thing": "Turnier", "article": "das", "page": "Turnierseite"},
    "fastlap": {"thing": "Fast Lap", "article": "die", "page": "Fast-Lap-Seite"},
    "series": {"thing": "Serie", "article": "die", "page": "Serienseite"},
}
UNIT_WORDS = {
    "people": ("Spieler", "Spieler"),
    "teams": ("Team", "Teams"),
    "drivers": ("Fahrer", "Fahrer"),
}
# Zeichen, die in markdownLite etwas auslösen (Fett, Code, Durchgestrichen, Unterstrichen, Link, Tabellenspalte) -
# ersetzt durch Zeichen, die gleich aussehen. Der Unterstrich bleibt: markdownLite kennt ihn nicht als Auszeichnung.
_MARKDOWN_LOOKALIKES = str.maketrans({
    "*": "∗", "`": "ˋ", "~": "∼", "+": "＋", "|": "¦", "[": "⟦", "]": "⟧", "\\": "∖", "#": "＃",
    # Erwähnungen: „@name“ im Text markiert beim Speichern und Veröffentlichen ein Konto (MENTION_RE). Ein Anmelde- oder
    # Teamname wie „@probe“ darf kein unbeteiligtes Konto treffen - verlinkt wird nur über ein echtes Profil (``href``).
    "@": "＠",
})
# Dasselbe für „/u/name“ (PROFILE_LINK_RE) - nur diese Folge, ein Schrägstrich wie in „2025 / 2“ bleibt.
_PROFILE_PATH = ("/u/", "∕u∕")
NEUTRAL = "Spieler"
# Bezugszeitpunkt für ``format_range``: ein Jahr, das nie das laufende ist - so steht das Jahr immer dabei. Ein Bericht
# wird oft erst Tage später gelesen, auch über den Jahreswechsel.
WITH_YEAR = datetime(1900, 1, 1, tzinfo=timezone.utc)


def plain_name(value) -> str:
    """Ein Name als reiner Text im Markdown - eine Zeile, ohne Auszeichnung."""
    text = " ".join(str(value or "").split())
    return text.translate(_MARKDOWN_LOOKALIKES).replace(*_PROFILE_PATH) or NEUTRAL


def _pick(facts: dict, options: list[str], salt: str) -> str:
    """Eine Fassung je Baustein - fest je Quelle, damit derselbe Bericht beim zweiten Klick gleich lautet."""
    key = f"{facts.get('kind')}:{facts.get('source_id')}:{salt}"
    return options[sum(ord(char) for char in key) % len(options)]


def _names(items: list[str]) -> str:
    items = [item for item in items if item]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " und " + items[-1]


def _unit(facts: dict, count: int) -> str:
    one, many = UNIT_WORDS.get(facts.get("count_unit") or "people", UNIT_WORDS["people"])
    return f"{count} {one if count == 1 else many}"


def _winner(facts: dict) -> dict | None:
    podium = facts.get("podium") or []
    return podium[0] if podium and podium[0].get("rank") == 1 else None


# ---------------------------------------------------------------- Titel und Kurztext

def title(facts: dict) -> str:
    name = plain_name(facts.get("name"))
    winner = _winner(facts)
    if not winner:
        return f"Rückblick: {name}"
    who = plain_name(winner.get("name"))
    return _pick(facts, [
        f"{name}: {who} gewinnt",
        f"{who} gewinnt {name}",
        f"Rückblick {name}: Sieg für {who}",
    ], "title")


def excerpt(facts: dict) -> str:
    words = KIND_WORDS[facts["kind"]]
    name = plain_name(facts.get("name"))
    podium = facts.get("podium") or []
    head = f"{words['article'].capitalize()} {words['thing']} „{name}“ ist abgeschlossen."
    winner = _winner(facts)
    if not winner:
        return head
    rest = [plain_name(row.get("name")) for row in podium[1:3]]
    tail = f" {plain_name(winner.get('name'))} holt den Sieg"
    tail += f" vor {_names(rest)}." if rest else "."
    return head + tail


# ---------------------------------------------------------------- Beitrag

def _facts_block(facts: dict) -> list[str]:
    words = KIND_WORDS[facts["kind"]]
    lines = ["## Kurz zusammengefasst", ""]
    what = f"{words['thing']} „{plain_name(facts.get('name'))}“"
    if facts.get("game"):
        what += f" ({plain_name(facts['game'])})"
    lines.append(f"- **Was:** {what}")
    when = format_range(facts.get("start"), facts.get("end"), now=WITH_YEAR)
    if when:
        lines.append(f"- **Wann:** {when}")
    if facts.get("where"):
        lines.append(f"- **Wo:** {plain_name(facts['where'])}")
    if facts.get("count"):
        lines.append(f"- **Dabei:** {_unit(facts, int(facts['count']))}")
    lines.append("- **Stand:** abgeschlossen")
    return lines


def _podium_block(rows: list[dict], heading: str) -> list[str]:
    if not rows:
        return []
    lines = [f"## {heading}", ""]
    for row in rows:
        text = f"**{row.get('rank')}. Platz:** {plain_name(row.get('name'))}"
        if row.get("detail"):
            text += f" – {plain_name(row['detail'])}"
        if row.get("member"):
            text += " (mit Vereinsmitgliedern)" if row.get("team") else " (Vereinsmitglied)"
        lines.append(f"- {text}")
    return lines


def _intro(facts: dict) -> str:
    words = KIND_WORDS[facts["kind"]]
    name = plain_name(facts.get("name"))
    winner = _winner(facts)
    opening = _pick(facts, [
        f"{words['article'].capitalize()} {words['thing']} „{name}“ ist vorbei - hier ist der Rückblick.",
        f"„{name}“ ist abgeschlossen. Zeit für einen Blick auf die Ergebnisse.",
        f"Mit „{name}“ ist {words['article']} {words['thing']} zu Ende gegangen. Das sind die Ergebnisse.",
    ], "intro")
    if facts.get("count"):
        opening += f" Dabei waren {_unit(facts, int(facts['count']))}."
    if winner:
        who = plain_name(winner.get("name"))
        opening += " " + _pick(facts, [
            f"Den Sieg holt {who}.",
            f"Ganz vorne steht am Ende {who}.",
            f"Gewonnen hat {who}.",
        ], "winner")
    return opening


def _praise(facts: dict, member: dict) -> str:
    """Ein Satz Lob je Vereinsspieler - nach Platz, dazu Verbesserung und Bestleistungen. Sachlich, nicht überschwänglich."""
    name = plain_name(member.get("name"))
    rank, of = member.get("rank"), member.get("of")
    salt = f"praise:{member.get('name')}"
    if rank == 1:
        sentence = _pick(facts, [f"{name} gewinnt - herzlichen Glückwunsch!", f"{name} holt den Sieg. Gratulation!"], salt)
    elif rank in (2, 3):
        sentence = _pick(facts, [f"{name} steht als {rank}. auf dem Podest. Starke Leistung!",
                                 f"Mit Platz {rank} schafft es {name} aufs Podest - gut gemacht!"], salt)
    elif rank and of and rank <= max(3, of // 3):
        sentence = _pick(facts, [f"{name} landet auf Platz {rank} von {of} - ein starkes Ergebnis.",
                                 f"Platz {rank} von {of} für {name}: ganz vorne mit dabei."], salt)
    elif rank and of:
        sentence = _pick(facts, [f"{name} beendet {KIND_WORDS[facts['kind']]['article']} "
                                 f"{KIND_WORDS[facts['kind']]['thing']} auf Platz {rank} von {of}. Danke fürs Mitmachen!",
                                 f"{name} kommt auf Platz {rank} von {of} - danke fürs Mitmachen!"], salt)
    else:
        sentence = f"{name} war mit dabei - danke fürs Mitmachen!"
    previous = member.get("previous_rank")
    if rank and previous and previous > rank:
        gain = previous - rank
        sentence += f" Gegenüber der letzten Saison (Platz {previous}) ist das {'ein Platz' if gain == 1 else f'{gain} Plätze'} besser."
    feats = [plain_name(item) for item in member.get("feats") or [] if item]
    if feats:
        sentence += f" Außerdem: {_names(feats)}."
    return sentence


def _members_block(facts: dict) -> list[str]:
    members = facts.get("members") or []
    if not members:
        return []
    club = facts.get("club_name") or CLUB_NAME
    lines = ["## Unsere Spieler", ""]
    lines.append(_pick(facts, [
        f"Von {club} waren dabei:" if len(members) > 1 else f"Von {club} war dabei:",
        "So lief es für unsere Mitglieder:" if len(members) > 1 else "So lief es für unser Mitglied:",
    ], "members"))
    lines.append("")
    for member in members:
        lines.append(f"- {_praise(facts, member)}")
    return lines


def _highlights_block(facts: dict) -> list[str]:
    rows = facts.get("highlights") or []
    if not rows:
        return []
    lines = ["## Besonderheiten", ""]
    for row in rows:
        lines.append(f"- **{plain_name(row.get('label'))}:** {plain_name(row.get('text'))}")
    return lines


def _table_block(table: dict | None, club: str) -> list[str]:
    if not table or not table.get("rows"):
        return []
    columns = [plain_name(column) for column in table.get("columns") or []]
    lines = [f"## {plain_name(table.get('title') or 'Endstand')}", ""]
    lines.append("| " + " | ".join(columns) + " |")
    lines.append("| " + " | ".join("---" for _ in columns) + " |")
    for row in table["rows"]:
        cells = [plain_name(cell) if str(cell or "").strip() else "–" for cell in row["cells"]]
        if row.get("member"):
            cells = [f"**{cell}**" for cell in cells]
        lines.append("| " + " | ".join(cells) + " |")
    if any(row.get("member") for row in table["rows"]):
        lines.append("")
        lines.append(f"Fett: mit Mitgliedern von {club}.")
    if table.get("more"):
        more = int(table["more"])
        lines.append("")
        lines.append(f"Dazu {more} {'weiterer Platz' if more == 1 else 'weitere Plätze'} - die ganze Tabelle steht auf der Seite.")
    return lines


def content(facts: dict) -> str:
    words = KIND_WORDS[facts["kind"]]
    blocks = [
        [_intro(facts)],
        _facts_block(facts),
        _podium_block(facts.get("podium") or [], "Das Podest"),
        _podium_block(facts.get("team_podium") or [], "Das Podest der Teams"),
        _highlights_block(facts),
        _members_block(facts),
        _table_block(facts.get("table"), facts.get("club_name") or CLUB_NAME),
        _table_block(facts.get("team_table"), facts.get("club_name") or CLUB_NAME),
    ]
    if facts.get("link"):
        blocks.append([f"Alle Ergebnisse gibt es auf der [{words['page']}]({facts['link']})."])
    return "\n\n".join("\n".join(block) for block in blocks if block).strip() + "\n"


def render(facts: dict) -> dict:
    """Titel, Kurztext und Beitrag - das, was im News-Entwurf steht."""
    return {"title": title(facts), "excerpt": excerpt(facts), "content": content(facts)}
