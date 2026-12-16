"""Premium-Urkunde (#3089): Farbsatz je Rang, Reihenfolge im Satz, Ort aus den Vereinsdaten statt fest im Code.

Vorgabe: ``docs/entwicklung/pdf-stil.md`` („Premium-Urkunde“, „Mehrfach-Urkunden“).
"""
import asyncio
import pathlib
import re

import pytest

import pdf_service
from services import pdf_style

pymupdf = pytest.importorskip("pymupdf", reason="pymupdf liest die erzeugten PDFs")

SOURCE = {"id": "t1", "title": "Probe Cup", "subtitle": "Turnier", "game": "Probe-Spiel"}


def _cert(name, rank):
    return {"source": SOURCE, "row": {"display_name": name, "rank": rank}, "category": "Gesamtwertung", "metrics": []}


def _pages(data: bytes) -> list[str]:
    document = pymupdf.open(stream=data, filetype="pdf")
    try:
        # Gesperrte Versalien kommen Buchstabe für Buchstabe heraus („S I E G E R …“) - verglichen wird ohne Leerraum.
        return [re.sub(r"\s+", "", page.get_text()) for page in document]
    finally:
        document.close()


def _has(page: str, text: str) -> bool:
    return re.sub(r"\s+", "", text) in page


# ---------------------------------------------------------------- Ort


def test_der_ort_kommt_aus_dem_vereinssitz_sonst_aus_der_adresse():
    assert pdf_service.issue_place({"registered_seat": "Sitzstadt", "city": "Adressstadt"}) == "Sitzstadt"
    assert pdf_service.issue_place({"registered_seat": "", "city": "Adressstadt"}) == "Adressstadt"
    assert pdf_service.issue_place({}) == ""
    assert pdf_service.issue_place(None) == ""


def test_ohne_ort_steht_nur_das_datum():
    assert pdf_service.issue_line("Musterstadt", "20.12.2026") == "Musterstadt, 20.12.2026"
    assert pdf_service.issue_line("", "20.12.2026") == "20.12.2026"
    assert pdf_service.issue_line("Musterstadt", "20.12.2026", "TLS-1") == "Musterstadt, 20.12.2026 · Urkunden-Nr. TLS-1"


def test_kein_fester_ort_im_code():
    """Vorher stand der Ort nirgends - er darf jetzt nicht als fester Wert hineinrutschen."""
    source = pathlib.Path(pdf_service.__file__).read_text(encoding="utf-8")
    assert not re.search(r"[\"']Wien[\"',]", source)


def test_die_urkunde_zeigt_ort_und_datum_aus_dem_aufruf():
    with_place = _pages(pdf_service.pdf_certificates([_cert("Lea", 1)], issue_place="Musterstadt",
                                                     issued_label="20.12.2026"))[0]
    without = _pages(pdf_service.pdf_certificates([_cert("Lea", 1)], issued_label="20.12.2026"))[0]
    assert _has(with_place, "Musterstadt, 20.12.2026")
    assert _has(without, "20.12.2026") and not _has(without, ", 20.12.2026")


def test_die_urkunden_route_liest_den_ort_aus_den_vereinsdaten():
    from routes import export_routes

    class _Settings:
        def __init__(self, doc):
            self.doc = doc

        async def find_one(self, *_args, **_kwargs):
            return dict(self.doc)

    class _Db:
        def __init__(self, doc):
            self.settings = _Settings(doc)

    def issue(doc):
        return asyncio.run(export_routes._certificate_issue(_Db(doc)))

    assert issue({"registered_seat": "Sitzstadt", "city": "Adressstadt", "representative_name": "Probe Obfrau"}) == {
        "issue_place": "Sitzstadt", "signers": {"board": "Probe Obfrau"}}
    assert issue({"city": "Adressstadt"})["issue_place"] == "Adressstadt"
    assert issue({})["issue_place"] == ""


# ---------------------------------------------------------------- Rang und Reihenfolge


def test_jeder_rang_hat_seinen_farbsatz():
    gold, silver, bronze, entry = (pdf_style.rank_palette(rank) for rank in (1, 2, 3, 0))
    assert len({gold, silver, bronze, entry}) == 4
    assert pdf_style.rank_palette(4) == entry
    assert pdf_style.rank_palette(17) == entry


@pytest.mark.parametrize("rank,headline,lead", [
    (1, "SIEGERURKUNDE", "für den Sieg beim"),
    (2, "URKUNDE", "für den zweiten Platz beim"),
    (3, "URKUNDE", "für den dritten Platz beim"),
    (4, "URKUNDE", "für den vierten Platz beim"),
    (0, "TEILNAHMEURKUNDE", "für die erfolgreiche Teilnahme am"),
])
def test_titel_und_anlass_je_rang(rank, headline, lead):
    texts = pdf_service.certificate_texts(rank)
    assert texts["headline"] == headline
    assert texts["lead"] == lead


def test_der_satz_liegt_in_uebergabe_reihenfolge():
    order = pdf_service.certificate_order([
        _cert("Vier", 4), _cert("Zeta", None), _cert("Eins", 1), _cert("Alpha", None), _cert("Drei", 3), _cert("Zwei", 2),
    ])
    assert [item["row"]["display_name"] for item in order] == ["Eins", "Zwei", "Drei", "Vier", "Alpha", "Zeta"]


def test_der_fertige_satz_ist_nach_platz_sortiert_und_ohne_seitenzahl():
    data = pdf_service.pdf_certificates([_cert("Vierter", 4), _cert("Erste", 1), _cert("Dritter", 3), _cert("Zweite", 2)])
    pages = _pages(data)
    names = [next(name for name in ("Erste", "Zweite", "Dritter", "Vierter") if name in page) for page in pages]
    assert names == ["Erste", "Zweite", "Dritter", "Vierter"]
    for page in pages:
        assert "Seite" not in page and "Erstellt am" not in page
    document = pymupdf.open(stream=data, filetype="pdf")
    try:
        assert document.metadata["title"] == "Urkunden – Probe Cup"
    finally:
        document.close()


def test_unterschriften_ohne_namen_bleiben_leer_zum_unterschreiben():
    page = _pages(pdf_service.pdf_certificates([_cert("Lea", 1)], signers={"board": "Probe Vorstand"}))[0]
    assert _has(page, "Probe Vorstand")
    assert _has(page, "TURNIERLEITUNG") and _has(page, "VORSTAND")
