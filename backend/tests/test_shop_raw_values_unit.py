"""Keine Rohwerte aus dem Shop in der Verwaltung (#1377, Teil 4): kennt eine Wort-Tabelle einen Wert nicht, steht
„unbekannt“ da - nie die Kennung aus der Datenbank. Nur der Stand bei Printful bleibt bewusst, wie Printful ihn
liefert (#2105): das ist ein fremder Dienst, sein neuer Stand hilft beim Nachsehen im Dashboard mehr als „unbekannt“."""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from services import shop_test_drafts  # noqa: E402
from services.shop_common import word_for  # noqa: E402

SERVICES = pathlib.Path(__file__).resolve().parents[1] / "services"
# „LABELS.get(x, x)“: ein unbekannter Wert ginge roh an die Verwaltung.
RAW_FALLBACK = re.compile(r"\b([A-Za-z_][\w.]*LABELS)\.get\(([^,()]+(?:\([^()]*\))?), \2\)")


def test_word_for_gives_the_word_or_unbekannt_never_the_key():
    labels = {"draft": "Entwurf", "active": "veröffentlicht"}
    assert word_for(labels, "draft") == "Entwurf"
    assert word_for(labels, "brandneu") == "unbekannt"
    assert word_for(labels, None) == "unbekannt"
    assert word_for(labels, "brandneu", "Fläche") == "Fläche"
    assert word_for(labels, "__class__") == "unbekannt"


def test_an_unknown_draft_state_is_a_word():
    shown = shop_test_drafts.view({"id": "d1", "state": "brandneu"})
    assert shown["state_label"] == "unbekannt"
    assert shop_test_drafts.view({"id": "d1", "state": "preview"})["state_label"] == "Vorschau"


def test_shop_test_drafts_and_designs_send_no_raw_value():
    for name in ("shop_test_drafts.py", "shop_designs.py"):
        source = (SERVICES / name).read_text(encoding="utf-8")
        hits = [match.group(0) for match in RAW_FALLBACK.finditer(source)]
        assert [hit for hit in hits if not hit.startswith("PRINTFUL_STATUS_LABELS.")] == [], name
