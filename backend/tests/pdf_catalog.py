"""Alle PDFs, die die Website selbst baut (#3089) - mit erfundenen Probedaten, ohne Datenbank.

Eine Quelle für zwei Dinge:

- ``test_pdf_style_unit.py`` prüft, dass jedes PDF hier über den gemeinsamen Stil (``services/pdf_style``) läuft und
  dass kein Baustein aus ``pdf_service``/``print_layouts`` hier fehlt.
- ``scripts/pdf_previews.py`` rastert jedes PDF zu einer PNG-Vorschau (Vorher/Nachher im PR, Vorlage für Design).

Nicht hier: Rechnungen, Belege und Statuten kommen fertig aus Dolibarr und werden unverändert durchgereicht; die
Sponsoring-Mappe ist eine hochgeladene Datei.
"""

from __future__ import annotations

from datetime import date
from typing import Callable

from PIL import Image

BRANDING = {
    "domain": "lionsquad.at",
    "logo_url": "/assets/brand/tls-wordmark.png",
    "qr_logo_url": "/assets/brand/tls-mascot.png",
}
SPONSORS = [
    {"name": "Probe-Partner Eins"},
    {"name": "Probe-Partner Zwei"},
    {"name": "Probe-Partner Drei"},
]
TOURNAMENT = {
    "id": "t1",
    "slug": "probe-cup",
    "title": "Probe-Cup • Rocket League • Winter | Sonntag",
    "format": "league",
}
REGISTRATIONS = [
    {
        "id": "r1",
        "display_name": "Probe-Spielerin",
        "discord": "@probe1",
        "status": "checked_in",
        "team": {"name": "Probe-Löwen"},
    },
    {
        "id": "r2",
        "display_name": "Probe-Spieler",
        "discord": "@probe2",
        "status": "registered",
    },
    {"id": "r3", "display_name": "Drittes Probe-Team", "status": "waitlist"},
]
MATCHES = [
    {
        "id": "m1",
        "match_key": "WB1",
        "round": 1,
        "matchday_number": 1,
        "match_type": "duel",
        "status": "completed",
        "scheduled_at": "2026-09-13T19:30:00+00:00",
        "station_label": "Station 1",
        "slots": [
            {"position": 1, "registration_id": "r1"},
            {"position": 2, "registration_id": "r2"},
        ],
        "results": [
            {"registration_id": "r1", "rank": 1, "score": 3},
            {"registration_id": "r2", "rank": 2, "score": 1},
        ],
    }
]
STANDINGS = [
    {
        "registration_id": f"r{i}",
        "display_name": f"Probe-Team {i}",
        "rank": i,
        "played": 3,
        "points": 10 - i,
        "score_diff": 2 - i,
        "won": 3 - i if i < 3 else 0,
        "drawn": 0,
        "lost": i - 1 if i < 4 else 3,
    }
    for i in range(1, 5)
]
CERTIFICATE = {
    "source": TOURNAMENT,
    "row": {"display_name": "Probe-Spielerin", "rank": 1},
    "category": "Gesamtwertung",
    "metrics": [{"label": "Spiele", "value": "6"}, {"label": "Siege", "value": "5"}],
}
RULES = {
    "title": "Regelwerk Probe-Liga",
    "context": "Probe-Liga · Season 1",
    "version": 3,
    "label": "Version 3",
    "valid_from": "2030-03-05",
    "published_at": "2030-03-01T10:00:00+00:00",
    "change_reason": "Neuer Pool",
    "base_label": "Version 2",
    "removed": [],
    "sections": [
        {
            "anchor": "fairplay",
            "title": "§ 1 Fairplay",
            "level": 1,
            "kind": "main",
            "body_md": "Fair spielen. **Immer.**\n\n- Pünktlich sein\n- Ergebnisse melden",
            "mark": None,
        },
        {
            "anchor": "maps",
            "title": "§ 2 Maps",
            "level": 1,
            "kind": "main",
            "mark": "changed",
            "body_md": "| Modus | Maps |\n| --- | --- |\n| Stellung | Hafenkante, Nebelwerk |",
        },
    ],
}
PRINT_DATA = {
    "title": "Probe-Cup #1",
    "kicker": "Mario Kart 8 Deluxe",
    "label": "Turnier",
    "date_line": "So 31.01.2027",
    "time_line": "ab 13:30",
    "place_line": "Probe-Halle, Probedorf",
    "message": "Ein Nachmittag voller Rennen – anmelden, mitfahren, gewinnen.",
    "program": [("13:00", "Check-in"), ("13:30", "Start"), ("16:00", "Finale")],
    "url": "https://lionsquad.at/tournaments/probe-cup",
    "url_label": "lionsquad.at/tournaments/probe-cup",
    "socials": ["Instagram", "Discord"],
    "sponsors": [{"name": "Probe-Partner Eins", "path": None}],
    "facts": [
        ("So 31.01.", "Datum"),
        ("13:30", "Start"),
        ("Probedorf", "Ort"),
        ("32", "Plätze"),
    ],
}


# Anlage „Erlaubte Ausrüstung“ (#2305) - Vorlage für docs/assets/liga/regelwerk-erlaubte-ausruestung-pdf.png (#2733).
_GEAR = [
    {"key": "waffen", "label": "Waffen", "role": "weapon", "subcategories": [
        {"key": "sturm", "label": "Sturmgewehr", "icon_url": None},
        {"key": "sniper", "label": "Scharfschützengewehr", "icon_url": None}]},
    {"key": "aufsaetze", "label": "Aufsätze", "role": "attachment", "subcategories": [
        {"key": "muendung", "label": "Mündung", "icon_url": None}, {"key": "lauf", "label": "Lauf", "icon_url": None},
        {"key": "optik", "label": "Optik", "icon_url": None}]},
    {"key": "perks", "label": "Perks", "role": "item", "subcategories": []},
]
_GEAR_MODES = [("stellung", "Stellung"), ("kapern", "Kapern"), ("suchen", "Suchen & Zerstören")]
_GEAR_IMAGE = "/api/static/uploads/probe-waffe.png"


def _gear_item(item_id: str, category: str, name: str, sub: str | None = None, **extra) -> dict:
    return {"id": item_id, "category": category, "subcategory": sub, "name": name, "image_url": None, "status": "active", **extra}


def _gear_ban(kind: str, **extra) -> dict:
    return {"kind": kind, "item_id": None, "name": "", "modes": [], "mode_labels": [], "attachments": [], **extra}


def rules_with_gear() -> dict:
    """Regelwerk mit der Anlage „Erlaubte Ausrüstung“: Tabelle je Kategorie, kleines Bild je Waffe, gesperrt und nur erlaubt."""
    from services import loadout_bans

    items = [
        _gear_item("w1", "waffen", "Blitz 9", "sturm", image_url=_GEAR_IMAGE),
        _gear_item("w2", "waffen", "Donner 4", "sturm", image_url=_GEAR_IMAGE),
        _gear_item("w3", "waffen", "Falke 50 Präzisionsgewehr mit langem Namen", "sniper", image_url=_GEAR_IMAGE),
        _gear_item("w4", "waffen", "Habicht 7", "sniper"),
        _gear_item("k1", "perks", "Leise Sohlen"), _gear_item("k2", "perks", "Kaltblut"),
    ]
    for slot, names in (("muendung", ["Schalldämpfer leicht", "Mündungsbremse"]),
                        ("lauf", ["Präzisionslauf 30 Zoll", "Kurzer Lauf"]),
                        ("optik", ["Zielfernrohr 8x", "Holo-Visier", "Rotpunkt"])):
        items += [_gear_item(f"{slot}-{index}", "aufsaetze", name, slot, weapon_class_ids=["sturm", "sniper"])
                  for index, name in enumerate(names)]
    ids = {row["name"]: row["id"] for row in items}

    def at(weapon: str, *names: str, modes: dict | None = None) -> dict:
        rows = [{"item_id": ids[name], "name": name} for name in names]
        labels = dict(_GEAR_MODES)
        rows += [{"item_id": ids[name], "name": name, "modes": keys, "mode_labels": [labels[key] for key in keys]}
                 for name, keys in (modes or {}).items()]
        return _gear_ban("attachments", item_id=ids[weapon], name=weapon, attachments=rows)

    doc = {"entries": [
        at("Donner 4", "Präzisionslauf 30 Zoll", "Zielfernrohr 8x", modes={"Holo-Visier": ["kapern"]}),
        at("Falke 50 Präzisionsgewehr mit langem Namen", "Mündungsbremse", "Kurzer Lauf", "Holo-Visier", "Rotpunkt"),
        _gear_ban("item", item_id="k2", name="Kaltblut", mode_labels=["Suchen & Zerstören"]),
    ]}
    data = loadout_bans.allowed_block(_GEAR, items, doc, _GEAR_MODES)
    return {
        **RULES,
        "change_reason": "Tabelle je Kategorie",
        "base_label": None,
        "sections": [{"anchor": "anlage-a", "title": "Anlage A: Erlaubte Ausrüstung", "level": 1, "kind": "annex", "mark": None,
                      "body_md": loadout_bans.render_block(data, "pdf")}],
    }


def _rules_with_gear_pdf() -> bytes:
    """Das Bild der Waffen liegt nur für diesen Aufruf in einem eigenen Upload-Ordner."""
    import tempfile
    from pathlib import Path

    import pdf_service as p

    with tempfile.TemporaryDirectory() as folder:
        image = Image.new("RGB", (1600, 900), (35, 170, 225))
        image.paste((26, 26, 30), (960, 0, 1600, 900))
        image.save(Path(folder) / _GEAR_IMAGE.rsplit("/", 1)[-1])
        before = p.PUBLIC_UPLOAD_DIR
        p.PUBLIC_UPLOAD_DIR = Path(folder)
        try:
            return p.pdf_league_rules(rules_with_gear(), pdf_branding=BRANDING)
        finally:
            p.PUBLIC_UPLOAD_DIR = before


def _photo() -> Image.Image:
    image = Image.new("RGB", (2400, 1600), (40, 90, 120))
    for x in range(0, 2400, 200):
        image.paste((200, 160, 60), (x, 0, x + 80, 1600))
    return image


def _sponsor_report(info_only: bool = False) -> dict:
    from services import sponsor_report

    today = date(2026, 9, 25)
    sponsor = {
        "id": "s1",
        "name": "Probe-Partner GmbH",
        "tier": "gold",
        "contract_start": "2026-01-01",
        "contract_end": "2026-12-31",
        "contact_name": "Erika Beispiel",
    }
    draft = sponsor_report.default_draft(
        sponsor,
        {"numbers": [{"value": "1.200", "label": "Besucher am Probe-Turnier"}]},
        today,
    )
    draft["info_only"] = info_only
    proof = {
        "start": "2026-01-01",
        "end": "2026-12-31",
        "until": "2026-09-25",
        "placements": [],
        "rounds": [],
        "tournaments": [],
        "events": [
            {"key": f"event:{i}", "name": f"Probe-LAN {i}", "day": "2026-03-14"}
            for i in range(4)
        ],
    }
    club = {
        "name": "Probeverein",
        "address": ["Probestraße 1", "1234 Probedorf"],
        "zvr": "000000000",
    }
    benefits = [
        {
            "label": "Logo auf der Sponsoring-Seite",
            "group": "Website",
            "tiers": ["gold", "silver", "bronze"],
        },
        {
            "label": "Logo auf Rollups",
            "group": "Print & Merchandise",
            "tiers": ["gold"],
        },
    ]
    return sponsor_report.document(
        sponsor=sponsor,
        draft=draft,
        proof_data=proof,
        items=[],
        counted={"members": 42},
        labels={"members": "Mitglieder"},
        benefits=benefits,
        price_state={"by_tier": {}},
        club=club,
        now=today,
        club_reach=[
            "Unsere Website erschien 12.400-mal in den Google-Suchergebnissen, 830 Besuche kamen von dort.",
            "6 Turniere des Vereins mit zusammen 140 Anmeldungen.",
        ],
    )


def mediadaten_sheet(kind: str = "voll") -> dict:
    """Mediadaten-Blatt (#1956) mit erfundenen Zahlen: ``voll``, ``wenig`` oder ``uebervoll`` (alles, lange Namen)."""
    from datetime import date

    from services import mediadaten

    data = {"start": "2026-01-01", "end": "2026-12-16", "members": 138, "discord": 1284, "events": 36, "onsite": 1215,
            "search": {"impressions": 212_400, "measured_since": "2025-06-01"}, "sponsor_views": 96_300, "tv_minutes": 18_900,
            "app_devices": 214,
            "years": [{"year": 2023, "count": 9, "onsite": 260}, {"year": 2024, "count": 17, "onsite": 540},
                      {"year": 2025, "count": 28, "onsite": 910}, {"year": 2026, "count": 36, "onsite": 1215}],
            "games": ["EA SPORTS FC 26", "Rocket League", "Mario Kart", "F1 25", "Valorant", "Tekken 8"],
            "honours": ["12 Podestplätze bei externen Turnieren", "3 Siege", "über 50 Teilnahmen an externen Turnieren"]}
    settings = {"intro": "Gemeinnütziger eSports-Verein mit Turnieren vor Ort und online, eigener Liga und einer offenen Community.",
                "hidden": [], "contact_role": "Sponsoring im Vorstand", "contact_email": "sponsoring@beispiel.at",
                "social": [{"channel": "Stream", "followers": 2310, "day": "2026-12-01"},
                           {"channel": "Instagram", "followers": 1160, "day": "2026-12-01"}]}
    if kind == "wenig":
        data.update(discord=0, search=None, sponsor_views=0, tv_minutes=0, app_devices=0, honours=[],
                    years=[{"year": 2026, "count": 6, "onsite": 118}], games=["EA SPORTS FC 26", "Mario Kart"], members=42, events=6, onsite=118)
        settings.update(social=[], intro="")
    elif kind == "uebervoll":
        data["games"] = [f"Sehr langer Spielname mit Untertitel Nummer {i}" for i in range(10)]
        settings["social"] = [{"channel": f"Kanal mit sehr langem Namen {i}", "followers": 1000 + i, "day": "2026-12-01"} for i in range(8)]
        settings["intro"] = "Langer Text " * 40
    club = {"name": "THE LION SQUAD - eSPORTS", "address": ["Beispielgasse 1", "1234 Musterort"], "zvr": "000000000",
            "email": "kontakt@beispiel.at", "web": "lionsquad.at"}
    return mediadaten.document(data, mediadaten.clean_settings(settings), club, now=date(2026, 12, 16))


def club_year_doc(kind: str = "voll") -> dict:
    """Vereinsjahr (#1959) mit erfundenen Zahlen: ``voll`` (alle Abschnitte, lange Namen) oder ``leer``."""
    from datetime import date

    from services import club_year

    data = {"year": 2026, "start": "2026-01-01", "end": "2026-12-16",
            "members": {"active": 138, "honorary": 3, "new": 24},
            "events": {"events": 14, "tournaments": 22, "onsite": 615, "registrations": 480,
                       "biggest": [{"label": f"Probe-LAN mit sehr langem Namen Nummer {i}", "day": date(2026, 3, i + 1), "value": 90 - i,
                                    "unit": "vor Ort"} for i in range(6)]},
            "fastlap": {"laps": 812, "drivers": 96, "tracks": 3,
                        "best": [{"label": "Probe-Ring", "value": 81234, "text": "1:21.234"},
                                 {"label": "Musterkurs", "value": 92001, "text": "1:32.001"}]},
            "honours": {"podiums": 12, "wins": 3, "entries": 57},
            "gallery": {"albums": 9, "photos": 640, "highlights": [{"label": "Probe-Cup Finale", "value": 180}]},
            "sponsors": {"views": 96300, "clicks": 410, "partners": 5, "names": ["Probe GmbH", "Muster & Co", "Beispiel AG"]},
            "helpers": {"shifts": 120, "people": 31, "events": 8}}
    settings = {"intro": "Ein Jahr mit vielen Turnieren.\nDanke an alle.", "hidden": [], "public": False}
    if kind == "leer":
        data = {**data, **{key: {k: ([] if isinstance(v, list) else 0) for k, v in data[key].items()}
                           for key in ("members", "events", "fastlap", "honours", "gallery", "sponsors", "helpers")}}
        settings["intro"] = ""
    return club_year.document(data, club_year.clean_settings(settings), now=date(2026, 12, 16))


def builders() -> dict[str, Callable[[], bytes]]:
    """Name der Vorschau -> baut das PDF. Neue PDFs gehören hier hinein; der Stil-Test vermisst sonst den Baustein."""
    import pdf_service as p
    from services import print_layouts as pl

    reg_map = {r["id"]: r for r in REGISTRATIONS}
    kw = {"pdf_sponsors": SPONSORS, "pdf_branding": BRANDING}
    return {
        "turnier-teilnehmer": lambda: p.pdf_participants(
            TOURNAMENT, REGISTRATIONS, **kw
        ),
        "turnier-checkin": lambda: p.pdf_checkin(TOURNAMENT, REGISTRATIONS, **kw),
        "turnier-matchplan": lambda: p.pdf_matches(TOURNAMENT, MATCHES, reg_map, **kw),
        "turnier-tabelle": lambda: p.pdf_standings(TOURNAMENT, STANDINGS, **kw),
        "liga-gesamtwertung": lambda: p.pdf_league_overall(
            "Probe-Liga",
            [
                {
                    "title": "Teams",
                    "headers": ["Platz", "Name", "S1", "S2", "Summe"],
                    "rows": [
                        [1, "Probe-Team 1", 10, 12, 22],
                        [2, "Probe-Team 2", 8, "(3)", 8],
                    ],
                }
            ],
            **kw,
        ),
        "fastlap-rangliste": lambda: p.pdf_f1_leaderboard(
            {"title": "Probe Fast Lap"},
            {"name": "Probe-Strecke"},
            [
                {
                    "rank": 1,
                    "display_name": "Probe-Fahrerin",
                    "time_str": "1:31.204",
                    "attempts": 4,
                },
                {
                    "rank": 2,
                    "display_name": "Probe-Fahrer",
                    "time_str": "1:31.877",
                    "gap_str": "+0.673",
                    "attempts": 6,
                },
            ],
            **kw,
        ),
        "schild-station-hoch": lambda: p.pdf_station_signs(
            TOURNAMENT,
            [{"name": "Station 1", "device_type": "PC", "game": "Probe-Spiel", "notes": "Discord offen"}],
            qr_url="https://lionsquad.at/tournaments/probe-cup",
            **kw,
        ),
        "schild-station-quer": lambda: p.pdf_station_signs(
            TOURNAMENT,
            [{"name": "Station 1", "device_type": "PC", "notes": "Discord offen"}],
            orientation="landscape",
            qr_url="https://lionsquad.at/tournaments/probe-cup",
            **kw,
        ),
        "urkunde": lambda: p.pdf_certificates([CERTIFICATE], **kw),
        # Ein Satz mit allen Farbsätzen (Gold, Silber, Bronze, Teilnahme) und Ort aus den Vereinsdaten.
        "urkunden-satz": lambda: p.pdf_certificates(
            [
                {**CERTIFICATE, "row": {"display_name": f"Probe {rank}", "rank": rank}}
                for rank in (4, 2, None, 1, 3)
            ],
            issue_place="Musterstadt",
            signers={"board": "Probe Vorstand"},
            **kw,
        ),
        "schild-qr": lambda: p.pdf_qr_sign(
            TOURNAMENT["title"],
            "https://lionsquad.at/tournaments/probe-cup",
            subtitle="Anmeldung",
            eyebrow="Turnier-Anmeldung",
            call="Scannen und anmelden",
            **kw,
        ),
        "liga-regelwerk": lambda: p.pdf_league_rules(RULES, pdf_branding=BRANDING),
        "liga-regelwerk-ausruestung": _rules_with_gear_pdf,
        "sponsor-bericht-auskunft": lambda: p.pdf_sponsor_report(
            _sponsor_report(info_only=True), pdf_branding=BRANDING
        ),
        "mediadaten": lambda: p.pdf_mediadaten(mediadaten_sheet("voll"), pdf_branding=BRANDING),
        "mediadaten-wenig": lambda: p.pdf_mediadaten(mediadaten_sheet("wenig"), pdf_branding=BRANDING),
        "vereinsjahr": lambda: p.pdf_club_year(club_year_doc("voll"), pdf_branding=BRANDING),
        "vereinsjahr-leer": lambda: p.pdf_club_year(club_year_doc("leer"), pdf_branding=BRANDING),
        "sponsor-bericht": lambda: p.pdf_sponsor_report(
            _sponsor_report(), pdf_branding=BRANDING
        ),
        "druck-flyer-a6": lambda: pl.event_flyer(
            {**PRINT_DATA, "photo": _photo()}, "a6"
        )[0],
        "druck-plakat-a3": lambda: pl.poster({**PRINT_DATA, "photo": _photo()}, "a3")[
            0
        ],
        "druck-aufsteller": lambda: pl.station_stands(
            {**PRINT_DATA, "photo": None},
            [{"name": "1", "notes": "Controller zurücklegen"}],
        )[0],
    }


# Bausteine, die eine Abkürzung eines anderen sind und deshalb keinen eigenen Eintrag brauchen.
COVERED_ELSEWHERE = {
    "pdf_certificate": "pdf_certificates",
    "pdf_rules_inline": "kein PDF, nur Textauszeichnung",
}
