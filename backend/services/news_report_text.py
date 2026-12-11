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
- ``spotlight``: das Mitglied mit dem besten Ergebnis, wenn es vorne mitfährt - es steht schon im Einstieg und bekommt
  einen eigenen Absatz (#1668, Schritt 1)
- ``club_teams``: ``[{name, rank, of, points}]`` - Vereinsteams in der Teamwertung
- ``awards``: ``[{title, name, href}]`` - von Hand ergänzte Auszeichnungen („Driver of the Season“)
- ``images``: ``{podium, member, table}`` → Adresse der Grafik (``services/news_report_images.py``, Schritt 2) - sie
  steht am Anfang ihres Abschnitts
- ``originals``: ``[{url, caption}]`` - ausgewählte Bilder des Veranstalters (als eigene Uploads), eigener Abschnitt

Mitglieder (``members``, ``podium``, Tabellenzellen) tragen ``href``, wenn sie ein öffentliches Vereinsprofil haben - dann
steht ihr Name als Link darauf (nur Adressen unter ``/members/``). Mitglieder bei Serien zusätzlich: ``points``,
``podiums``, ``wins``, ``rounds_played``/``rounds_total`` mit ``rounds_word``, ``retirements`` (nur Rennserien),
``team_name``, ``previous_season``.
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


def linked_name(value, href=None, *, bold: bool = False) -> str:
    """Ein Name, mit Link auf das Profil, wenn es eines gibt - nur eigene Adressen: Vereinsprofil (``/members/``) oder
    öffentliches Konto (``/u/``, im Editor zugleich eine Erwähnung).

    ``bold``: fett - beim Link in der Beschriftung (``[**Name**](…)``). Sternchen um den Link zeigt markdownLite in einer
    Tabellenzelle als Zeichen an (#1668, TAB-537)."""
    name = plain_name(value)
    if bold:
        name = f"**{name}**"
    href = str(href or "")
    if href.startswith(("/members/", "/u/")) and all(char not in href for char in " ()[]<>\"\'"):
        return f"[{name}]({href})"
    return name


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
    if facts.get("mode"):
        lines.append(f"- **Modus:** {plain_name(facts['mode'])}")
    if facts.get("where"):
        lines.append(f"- **Wo:** {plain_name(facts['where'])}")
    if facts.get("count"):
        lines.append(f"- **Dabei:** {_unit(facts, int(facts['count']))}")
    lines.append("- **Stand:** abgeschlossen")
    return lines


def _image(url, alt: str) -> list[str]:
    """Eine Grafik als eigener Absatz - nur eigene Adressen (Uploads), nie fremde."""
    url = str(url or "")
    if not url.startswith("/api/static/uploads/") or any(char in url for char in " ()[]<>\"'"):
        return []
    return [f"![{plain_name(alt)}]({url})", ""]


def _podium_block(rows: list[dict], heading: str, image=None, alt: str = "") -> list[str]:
    if not rows:
        return []
    lines = [f"## {heading}", "", *_image(image, alt)]
    for row in rows:
        text = f"**{row.get('rank')}. Platz:** {linked_name(row.get('name'), row.get('href'))}"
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
    spotlight = facts.get("spotlight")
    if spotlight:
        opening += " " + _spotlight_sentence(facts, spotlight)
    return opening


def _spotlight_sentence(facts: dict, member: dict) -> str:
    """Der Satz im Einstieg über das beste Mitglied - so steht das Vereinsergebnis nicht erst ganz unten."""
    club = facts.get("club_name") or CLUB_NAME
    name = linked_name(member.get("name"), member.get("href"))
    rank, of = member.get("rank"), member.get("of")
    if rank == 1:
        return f"Ein besonderer Erfolg für {club}: Der Sieg geht an unser Mitglied {name}."
    if rank in (2, 3):
        verb = "fährt" if facts.get("count_unit") == "drivers" else "landet"
        return _pick(facts, [f"Aus Sicht von {club} besonders erfreulich: {name} {verb} auf Platz {rank} und damit aufs Podest.",
                             f"Für {club} steht {name} als {rank}. auf dem Podest."], "spotlight")
    return _pick(facts, [f"Bestes Ergebnis für {club}: Platz {rank} von {of} durch {name}.",
                         f"Für {club} ganz vorne dabei: {name} auf Platz {rank} von {of}."], "spotlight")


def _praise(facts: dict, member: dict, *, place: bool = True) -> str:
    """Ein Satz Lob je Vereinsspieler - nach Platz, dazu Verbesserung und Bestleistungen. Sachlich, nicht überschwänglich.
    ``place=False``: der Platz steht schon in der Zeile davor (Kennzahlen) - der Satz wiederholt ihn nicht."""
    name = plain_name(member.get("name"))
    rank, of = member.get("rank"), member.get("of")
    salt = f"praise:{member.get('name')}"
    if rank == 1:
        sentence = _pick(facts, [f"{name} gewinnt - herzlichen Glückwunsch!", f"{name} holt den Sieg. Gratulation!"], salt)
    elif rank in (2, 3):
        sentence = _pick(facts, [f"{name} steht als {rank}. auf dem Podest. Starke Leistung!",
                                 f"Mit Platz {rank} schafft es {name} aufs Podest - gut gemacht!"], salt)
    elif rank and of and not place:
        sentence = (_pick(facts, [f"Ein starkes Ergebnis für {name}.", f"{name} ist ganz vorne mit dabei."], salt)
                    if rank <= max(3, of // 3) else f"Danke an {name} fürs Mitmachen!")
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
        season = f"der Saison {plain_name(member['previous_season'])}" if member.get("previous_season") else "der letzten Saison"
        sentence += f" Gegenüber {season} (Platz {previous}) ist das {'ein Platz' if gain == 1 else f'{gain} Plätze'} besser."
    played, total = member.get("rounds_played"), member.get("rounds_total")
    word = member.get("rounds_word") or "Rennen"
    if played and total and played >= total and total >= 3:
        sentence += f" Bei allen {total} {word} am Start"
        sentence += " - und ohne einen einzigen Ausfall." if member.get("retirements") == 0 else "."
    elif member.get("retirements") == 0 and played and played >= 3:
        sentence += " Ohne einen einzigen Ausfall."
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
        stats = _stat_line(member)
        lines.append(f"- {linked_name(member.get('name'), member.get('href'))}{f' – {stats}' if stats else ''}. {_praise(facts, member, place=not stats)}")
    teams = facts.get("club_teams") or []
    if teams:
        lines.append("")
        lines.append("Unsere Teams in der Teamwertung:" if len(teams) > 1 else "Unser Team in der Teamwertung:")
        lines.append("")
        for team in teams:
            text = f"**{plain_name(team.get('name'))}** – Platz {team.get('rank')}"
            if team.get("of"):
                text += f" von {team['of']}"
            if team.get("points") is not None:
                text += f", {_count_text(team['points'], 'Punkt', 'Punkte')}"
            lines.append(f"- {text}")
    return lines


def _count_text(value, one: str, many: str) -> str:
    return f"{value} {one if value == 1 else many}"


def _record(member: dict) -> str:
    """Bilanz aus Spielen (Swiss, Liga, Jeder gegen jeden): „3 Siege, 1 Niederlage“."""
    return (f"{_count_text(member.get('wins') or 0, 'Sieg', 'Siege')}, "
            f"{_count_text(member.get('losses') or 0, 'Niederlage', 'Niederlagen')}")


def _stat_line(member: dict) -> str:
    """Die Zahlen eines Mitglieds in einer Zeile - was fehlt, entfällt."""
    parts = []
    if member.get("rank") and member.get("of"):
        parts.append(f"Platz {member['rank']} von {member['of']}")
    if member.get("points") is not None:
        parts.append(_count_text(member["points"], "Punkt", "Punkte"))
    if member.get("losses") is not None:
        parts.append(_record(member))
    if member.get("rounds_played") and member.get("rounds_total"):
        parts.append(f"{member['rounds_played']} von {member['rounds_total']} {member.get('rounds_word') or 'Rennen'}")
    if member.get("retirements") is not None and member.get("rounds_played"):
        parts.append("keine Ausfälle" if member["retirements"] == 0 else _count_text(member["retirements"], "Ausfall", "Ausfälle"))
    return " · ".join(parts)


def _spotlight_block(facts: dict) -> list[str]:
    """Eigener Absatz für das beste Mitglied: der Satz Lob und die Zahlen als Liste."""
    member = facts.get("spotlight")
    if not member:
        return []
    lines = [f"## Im Blick: {plain_name(member.get('name'))}", "",
             *_image((facts.get("images") or {}).get("member"), f"Im Blick: {member.get('name')}"), _praise(facts, member), ""]
    facts_list = [("Platz", f"{member['rank']} von {member['of']}" if member.get("rank") and member.get("of") else None),
                  ("Punkte", str(member["points"]) if member.get("points") is not None else None),
                  ("Bilanz", _record(member) if member.get("losses") is not None else None),
                  ("Siege", str(member["wins"]) if member.get("wins") and member.get("losses") is None else None),
                  ("Podien", str(member["podiums"]) if member.get("podiums") else None)]
    if member.get("rounds_played") and member.get("rounds_total"):
        facts_list.append((member.get("rounds_word") or "Rennen", f"{member['rounds_played']} von {member['rounds_total']}"))
    if member.get("retirements") is not None and member.get("rounds_played"):
        facts_list.append(("Ausfälle", "keine" if member["retirements"] == 0 else str(member["retirements"])))
    if member.get("team_name"):
        facts_list.append(("Team", plain_name(member["team_name"])))
    previous = member.get("previous_rank")
    if previous and member.get("rank") and member.get("previous_season"):
        diff = previous - member["rank"]
        sign = f"+{diff}" if diff > 0 else str(diff)
        facts_list.append(("Vorsaison", f"Platz {previous} in {plain_name(member['previous_season'])} "
                                        f"({sign} {'Platz' if abs(diff) == 1 else 'Plätze'})" if diff else
                                        f"Platz {previous} in {plain_name(member['previous_season'])}"))
    lines += [f"- **{label}:** {value}" for label, value in facts_list if value]
    if member.get("href"):
        lines += ["", f"Zum Profil: {linked_name(member.get('name'), member['href'])}"]
    return lines


def _awards_block(facts: dict) -> list[str]:
    """Von Hand ergänzte Auszeichnungen - ein Titel, ein Name, je Zeile."""
    awards = [item for item in facts.get("awards") or [] if str(item.get("title") or "").strip()]
    if not awards:
        return []
    lines = ["## Auszeichnungen", ""]
    for item in awards:
        name = str(item.get("name") or "").strip()
        lines.append(f"- **{plain_name(item['title'])}:**" + (f" {linked_name(name, item.get('href'))}" if name else ""))
    return lines


def _highlights_block(facts: dict) -> list[str]:
    rows = facts.get("highlights") or []
    if not rows:
        return []
    lines = ["## Besonderheiten", ""]
    for row in rows:
        lines.append(f"- **{plain_name(row.get('label'))}:** {plain_name(row.get('text'))}")
    return lines


def _cell(cell, bold: bool = False) -> str:
    """Eine Tabellenzelle: Text oder ``{text, href}`` (Name mit Profil-Link); leer als Strich. ``bold``: Zeile eines
    Vereinsmitglieds - fett steht beim Link in der Beschriftung, nie um den Link."""
    if isinstance(cell, dict):
        text = cell.get("text")
        return linked_name(text, cell.get("href"), bold=bold) if str(text or "").strip() else "–"
    if not str(cell or "").strip():
        return "–"
    return f"**{plain_name(cell)}**" if bold else plain_name(cell)


def _table_block(table: dict | None, club: str, image=None) -> list[str]:
    if not table or not table.get("rows"):
        return []
    columns = [plain_name(column) for column in table.get("columns") or []]
    lines = [f"## {plain_name(table.get('title') or 'Endstand')}", "", *_image(image, table.get("title") or "Endstand")]
    lines.append("| " + " | ".join(columns) + " |")
    lines.append("| " + " | ".join("---" for _ in columns) + " |")
    for row in table["rows"]:
        cells = [_cell(cell, bool(row.get("member"))) for cell in row["cells"]]
        lines.append("| " + " | ".join(cells) + " |")
    if any(row.get("member") for row in table["rows"]):
        lines.append("")
        lines.append(f"Fett: mit Mitgliedern von {club}.")
    if table.get("more"):
        more = int(table["more"])
        lines.append("")
        lines.append(f"Dazu {more} {'weiterer Platz' if more == 1 else 'weitere Plätze'} - die ganze Tabelle steht auf der Seite."
                     if not table.get("gap") else
                     f"Ausgelassen: {more} {'Platz' if more == 1 else 'Plätze'} ohne Vereinsmitglied - die ganze Tabelle steht auf der Seite.")
    return lines


def _originals_block(facts: dict) -> list[str]:
    """Ausgewählte Bilder des Veranstalters (Schritt 2) - je Bild die Grafik und darunter, woher sie stammt."""
    rows = [item for item in facts.get("originals") or [] if _image(item.get("url"), "")]
    if not rows:
        return []
    lines = ["## Bilder des Veranstalters", ""]
    for item in rows:
        lines += _image(item["url"], item.get("caption") or "Bild des Veranstalters")
        if item.get("caption"):
            lines += [f"*{plain_name(item['caption'])}*", ""]
    return lines[:-1]


def content(facts: dict) -> str:
    words = KIND_WORDS[facts["kind"]]
    images = facts.get("images") or {}
    blocks = [
        [_intro(facts)],
        _facts_block(facts),
        _podium_block(facts.get("podium") or [], "Das Podest", images.get("podium"), f"Podest: {facts.get('name')}"),
        _podium_block(facts.get("team_podium") or [], "Das Podest der Teams"),
        _spotlight_block(facts),
        _highlights_block(facts),
        _awards_block(facts),
        _members_block(facts),
        _table_block(facts.get("table"), facts.get("club_name") or CLUB_NAME, images.get("table")),
        _table_block(facts.get("team_table"), facts.get("club_name") or CLUB_NAME),
        _originals_block(facts),
    ]
    if facts.get("link"):
        blocks.append([f"Alle Ergebnisse gibt es auf der [{words['page']}]({facts['link']})."])
    return "\n\n".join("\n".join(block) for block in blocks if block).strip() + "\n"


def render(facts: dict) -> dict:
    """Titel, Kurztext und Beitrag - das, was im News-Entwurf steht."""
    return {"title": title(facts), "excerpt": excerpt(facts), "content": content(facts)}
