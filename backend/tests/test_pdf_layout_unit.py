"""Lesbare Ausdrucke: Listenwerte auf Deutsch, keine Textkaesten uebereinander, die Urkunde im Premium-Layout (#3089).

Die Urkunde setzt ihre Elemente an feste Lagen aus ``docs/entwicklung/pdf-stil.md``; lange Namen und Titel werden
verkleinert und erst dann gekuerzt. Die Gegenprobe am fertigen PDF prueft, dass sich dabei nichts ueberlappt.
"""
import re

import pytest
from reportlab.lib.pagesizes import A4

import pdf_service
from pdf_service import (
    REGISTRATION_STATUS_LABELS,
    _registration_status_label,
    _team_label,
)


PAGE_W, PAGE_H = A4

LANGER_NAME = "Maximilian Gruber-Hinterlechner-Aschenwald"
LANGER_TITEL = "Gamers Heaven • Rocket League • Winter Cup Championship Finale | Sonntag"


# ---------------------------------------------------------------- Listenwerte

def test_the_team_column_reads_the_name_not_a_field_teams_do_not_have():
    """Die Spalte blieb leer, weil sie 'tag' las - Teams fuehren 'name'."""
    assert _team_label({"name": "Lions Alpha"}) == "Lions Alpha"
    assert _team_label({"tag": "LNS"}) == "LNS"
    assert _team_label({"name": "Lions Alpha", "tag": "LNS"}) == "Lions Alpha"
    assert _team_label(None) == "—"
    assert _team_label({}) == "—"


def test_a_printed_list_says_eingecheckt_not_checked_in():
    assert _registration_status_label("checked_in") == "Eingecheckt"
    assert _registration_status_label("no_show") == "Nicht erschienen"
    assert _registration_status_label("approved") == "Bestätigt"
    assert _registration_status_label(None) == "—"


def test_an_unknown_status_stays_readable_instead_of_raw():
    assert _registration_status_label("irgend_ein_status") == "Irgend ein status"


def test_every_known_status_has_a_german_label():
    assert all(label and label[0].isupper() for label in REGISTRATION_STATUS_LABELS.values())


# ---------------------------------------------------------------- Gegenprobe am Ergebnis

pymupdf = pytest.importorskip("pymupdf", reason="pymupdf zeigt die Textkaesten der erzeugten Seiten")


def _overlapping_spans(data: bytes) -> list[tuple[str, str]]:
    """Textkaesten, die sich auf derselben Seite deutlich ueberschneiden.

    Dieser Test prueft das Erzeugnis. Genau so
    sind acht Ueberlappungen im Matchplan aufgefallen, die beim Ansehen der
    Seite niemandem auffielen: der rohe Zeitstempel lief in die Stationsspalte.
    """
    findings = []
    document = pymupdf.open(stream=data, filetype="pdf")
    try:
        for page in document:
            spans = []
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        text = span["text"].strip()
                        if text:
                            rect = pymupdf.Rect(span["bbox"])
                            if text.isdigit():
                                # Ziffern haben keine Unterlaenge; der Kasten der Schrift reicht trotzdem um den
                                # Abstrich darunter (bei Rajdhani gut ein Drittel der Groesse). Die grosse Ziffer der
                                # Urkunde (74 pt) ragte so rechnerisch in das „PLATZ“ darunter.
                                rect.y1 = min(rect.y1, span["origin"][1])
                            spans.append((rect, text))
            for index, (rect_a, text_a) in enumerate(spans):
                for rect_b, text_b in spans[index + 1:]:
                    overlap = rect_a & rect_b
                    smaller = min(rect_a.get_area(), rect_b.get_area())
                    if overlap.is_valid and smaller and overlap.get_area() > 0.35 * smaller:
                        findings.append((text_a, text_b))
    finally:
        document.close()
    return findings


LANGE_NAMEN = [
    {"id": "r1", "display_name": LANGER_NAME, "discord": "max#1001",
     "status": "checked_in", "team": {"name": "Lions Alpha"}},
    {"id": "r2", "display_name": "Lea", "discord": "lea#1002", "status": "approved", "team": None},
]

SPIELE = [{
    "id": "m1", "match_key": "WB1", "round": 1, "matchday_number": 1, "match_type": "duel",
    "status": "completed", "scheduled_at": "2026-09-13T19:30:00+00:00",
    "station_label": "Station 1",
    "slots": [{"position": 1, "registration_id": "r1"}, {"position": 2, "registration_id": "r2"}],
    "results": [{"registration_id": "r1", "rank": 1, "score": 3},
                {"registration_id": "r2", "rank": 2, "score": 1}],
}]

TURNIER = {"id": "t1", "title": "Gamers Heaven • Rocket League • Winter Cup | Sonntag"}


@pytest.mark.parametrize("name,build", [
    ("Teilnehmerliste", lambda: __import__("pdf_service").pdf_participants(TURNIER, LANGE_NAMEN)),
    ("Check-in", lambda: __import__("pdf_service").pdf_checkin(TURNIER, LANGE_NAMEN)),
    ("Matchplan", lambda: __import__("pdf_service").pdf_matches(
        TURNIER, SPIELE, {r["id"]: r for r in LANGE_NAMEN})),
    ("Stationen", lambda: __import__("pdf_service").pdf_station_signs(
        TURNIER, [{"name": "Station 1", "device_type": "PC • RTX 4070", "notes": "Discord offen"}])),
    ("Urkunde", lambda: __import__("pdf_service").pdf_certificates([
        {"source": TURNIER, "row": {"display_name": LANGER_NAME, "rank": 1},
         "category": "Gesamtwertung",
         "metrics": [{"label": "Spiele", "value": "6"}, {"label": "Siege", "value": "5"}]}])),
])
def test_no_text_overlaps_another_on_the_finished_page(name, build):
    findings = _overlapping_spans(build())

    assert findings == [], f"{name}: " + "; ".join(f"'{a[:30]}' auf '{b[:30]}'" for a, b in findings[:3])


def test_a_printed_match_plan_shows_a_readable_time_not_an_iso_stamp():
    from pdf_service import _match_status_label, _pdf_datetime_label

    assert _pdf_datetime_label("2026-09-13T19:30:00+00:00") == "13.09.2026 21:30"
    assert _pdf_datetime_label(None) == "—"
    assert _pdf_datetime_label("kein datum") == "kein datum"
    assert _match_status_label("completed") == "Beendet"
    assert _match_status_label("waiting_result") == "Wartet auf Ergebnis"


# ---------------------------------------------------------------- Wasserzeichen

def test_a_long_metric_value_shrinks_instead_of_being_cut_off():
    """Auf der echten Urkunde stand "Spielberg | Red B..." statt der Strecke."""
    import pdf_service

    data = pdf_service.pdf_certificates([{
        "source": TURNIER,
        "row": {"display_name": "buma_70", "rank": 1},
        "category": "Streckenwertung",
        "metrics": [
            {"label": "Strecke", "value": "Spielberg | Red Bull Ring"},
            {"label": "Beste Zeit", "value": "1:06.258"},
        ],
    }])

    document = pymupdf.open(stream=data, filetype="pdf")
    try:
        text = document[0].get_text()
    finally:
        document.close()
    assert "Spielberg | Red Bull Ring" in text
    assert "Red B..." not in text


def test_a_certificate_carries_no_tiled_mascot_and_no_banner():
    """#3089: kein gekacheltes Maskottchen, kein Banner - nur Wortmarke und das Maskottchen im Siegel, je einmal."""
    import pdf_service

    data = pdf_service.pdf_certificates([{
        "source": {**TURNIER, "banner_url": "/assets/brand/og-default.png"},
        "row": {"display_name": "buma_70", "rank": 1},
        "category": "Gesamtwertung",
        "metrics": [],
    }])

    document = pymupdf.open(stream=data, filetype="pdf")
    try:
        page = document[0]
        placements = [rect for image in page.get_images(full=True) for rect in page.get_image_rects(image[0])]
    finally:
        document.close()
    assert len(placements) == 2, placements
    biggest = max(rect.width * rect.height for rect in placements)
    assert biggest < 0.05 * PAGE_W * PAGE_H, "kein Bild ueber die Seite"


def test_the_paper_wordmark_turns_white_into_ink():
    """Die Wortmarke ist weiss auf transparent; auf Papier wird Weiss zu Tinte, Tuerkis bleibt."""
    import io as _io
    from PIL import Image, ImageColor
    import pdf_service
    from services import pdf_style

    paper = Image.open(_io.BytesIO(pdf_service._paper_png(pdf_service.CERT_WORDMARK))).convert("RGBA")
    colours = {pixel[:3] for pixel in paper.getdata() if pixel[3] == 255}
    ink = ImageColor.getrgb(pdf_style.INK_HEX)
    assert ink in colours
    assert not any(min(c) > 200 for c in colours), "kein reines Weiss mehr"
    assert any(b > 150 and r < 120 for r, _g, b in colours), "das Tuerkis bleibt"


# ---------------------------------------------------------------- QR-Schild

def test_the_qr_on_a_sign_stays_free_in_the_middle():
    """Vorgabe #3089: QR immer Tinte auf Weiss, nie mit Logo in der Mitte. Einziges Bild ist die Wortmarke oben."""
    data = pdf_service.pdf_qr_sign("Winter Cup", "https://lionsquad.example/t/cup")
    document = pymupdf.open(stream=data, filetype="pdf")
    try:
        page = document[0]
        images = [page.get_image_bbox(item) for item in page.get_images(full=True)]
    finally:
        document.close()
    assert len(images) == 1
    assert images[0].y1 < PAGE_H * 0.2, "die Wortmarke steht oben, nicht im QR"


def test_a_long_title_on_a_sign_is_shortened_visibly_not_silently():
    from pdf_service import SIGN_BOLD, _sign_fit

    pdf_service.pdf_style.register_fonts()
    lines, size = _sign_fit(LANGER_TITEL + " mit Zusatzrunde und noch mehr Text", 160 * 2.8346, SIGN_BOLD, 44, 24)
    assert len(lines) == 2 and size == 24
    assert lines[-1].endswith("...")
    lines, size = _sign_fit("Probe-Cup Winter Sonntag", 160 * 2.8346, SIGN_BOLD, 44, 24)
    assert " ".join(lines) == "Probe-Cup Winter Sonntag"


def test_auf_dem_papier_steht_die_zeit_in_wien_nicht_die_des_servers():
    """Der Server läuft in UTC; „Erstellt am …“ und das Datum der Urkunde zeigen die Zeit am Ort des Vereins."""
    from datetime import datetime, timedelta, timezone

    now = pdf_service.club_now()
    assert now.tzinfo is not None and str(now.tzinfo) == "Europe/Vienna"
    assert now.utcoffset() in (timedelta(hours=1), timedelta(hours=2))
    assert abs(now - datetime.now(timezone.utc)) < timedelta(seconds=5)
    summer = datetime(2026, 7, 14, 22, 30, tzinfo=timezone.utc).astimezone(pdf_service.CLUB_TZ)
    assert summer.strftime("%d.%m.%Y %H:%M") == "15.07.2026 00:30"


def test_die_ausdrucke_tragen_keine_englischen_reste():
    """#2907: Fußzeile, Seitenzahl, Urkunden-Rand und Sponsorenzeile sind deutsch. Schilder (#3089) haben keinen
    Fuß, aber ein deutsches Sponsorenband und einen deutschen Zähler."""
    sponsors = [{"name": "OmniFM"}]
    lists = [
        pdf_service.pdf_participants(TURNIER, [{"id": "r1", "display_name": "buma_70", "status": "registered"}], sponsors),
        pdf_service.pdf_certificates([{"source": TURNIER, "row": {"display_name": "buma_70", "rank": 1},
                                       "category": "Gesamtwertung", "metrics": []}], sponsors),
    ]
    signs = [
        pdf_service.pdf_station_signs(TURNIER, [{"name": "Station A"}], sponsors),
        pdf_service.pdf_qr_sign("Winter Cup", "https://lionsquad.example/t/cup", pdf_sponsors=sponsors),
    ]

    def text_of(data):
        document = pymupdf.open(stream=data, filetype="pdf")
        try:
            return " ".join(page.get_text() for page in document)
        finally:
            document.close()

    list_texts = [text_of(data) for data in lists]
    sign_texts = [text_of(data) for data in signs]
    # Gesperrte Versalien kommen Buchstabe für Buchstabe heraus („S I E G E R …“) - verglichen wird ohne Leerraum.
    certificate = re.sub(r"\s+", "", list_texts.pop(1))
    for text in list_texts:
        assert re.search(r"Erstellt am \d{2}\.\d{2}\.\d{4}, \d{2}:\d{2}", text)
        # Listen: „UNTERSTÜTZT VON“ (gesperrt gesetzt, darum ohne Leerzeichen verglichen).
        assert "UNTERSTÜTZTVON" in re.sub(r"\s", "", text)
    # Die Urkunde hat keinen Fuss und keine Seitenzahl (#3089), die Sponsoren stehen in einer Zeile im Rahmen.
    assert "MITUNTERSTÜTZUNGVON" in certificate and "OMNIFM" in certificate
    assert "Erstelltam" not in certificate and "Seite" not in certificate
    list_texts.insert(1, certificate)
    for text in sign_texts:
        assert "UNTERSTÜTZTVON" in re.sub(r"\s", "", text)
        assert "OmniFM" in text
    for text in list_texts + sign_texts:
        for rest in ("Generated", "Page ", "CERTIFICATE", "PRESENTED", "SUPPORTED"):
            assert rest not in text
    assert "Seite 1" in list_texts[0]
    assert "URKUNDE" in list_texts[1]
    assert "Station 1 von 1" in sign_texts[0]
