"""Shop-Rechtstexte als Entwurf (#1702): Vorschau nur für Finanzen, deutlich als Entwurf gekennzeichnet, mit den
Abschnitten und Ankern, auf die der Checkout (#1714) verlinkt. Die Datenschutzerklärung nennt den Shop erst, wenn
Mitglieder oder alle bestellen können. Erfundene Vereinsdaten, keine Personen."""
import pathlib
import re
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import shop_legal  # noqa: E402

LEGAL = "/api/admin/shop/legal"
BRANDING = {
    "id": "branding", "club_name": "THE LION SQUAD", "legal_name": "Testverein Löwen", "contact_email": "office@lionsquad-test.at",
    "street_address": "Teststraße 1", "postal_code": "6410", "city": "Testdorf", "country": "Österreich",
}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def text_of(doc: dict) -> str:
    parts = []
    for sec in doc["sections"]:
        parts.append(sec["title"])
        for block in sec["blocks"]:
            parts.extend([block.get("text") or ""] + list(block.get("items") or []))
            parts.extend(str(value) for row in block.get("rows") or [] for value in row)
    return "\n".join(parts)


def section_ids(doc: dict) -> list[str]:
    return [sec["id"] for sec in doc["sections"]]


@pytest.mark.asyncio
async def test_only_finance_sees_the_draft_preview(flow):
    await flow.db.settings.replace_one({"id": "branding"}, BRANDING, upsert=True)
    player = await flow.add_user(role="player", name="spieler")
    finance = await flow.add_user(role="player", name="kassier")
    await flow.db.users.update_one({"id": finance["id"]}, {"$set": {"areas": ["finance"]}})
    finance["areas"] = ["finance"]

    flow.act_as(player)
    refused = await flow.get(LEGAL)
    assert refused.status_code in (401, 403, 404)

    flow.act_as(finance)
    answer = await flow.get(LEGAL)
    assert answer.status_code == 200, answer.text
    assert answer.headers["cache-control"] == "no-store"
    doc = answer.json()
    assert doc["page"] == "shop"
    assert doc["draft"] is True and doc["version"] == shop_legal.VERSION
    assert "Entwurf" in doc["title"]
    assert section_ids(doc)[0] == "entwurf"
    # Jeder Anker, auf den der Checkout verlinkt, ist ein Abschnitt.
    assert set(shop_legal.ANCHORS.values()) <= set(section_ids(doc))


@pytest.mark.asyncio
async def test_the_draft_covers_payment_shipping_withdrawal_warranty_and_privacy(flow):
    await flow.db.settings.replace_one({"id": "branding"}, BRANDING, upsert=True)
    finance = await flow.add_user(role="player", name="kassier")
    await flow.db.users.update_one({"id": finance["id"]}, {"$set": {"areas": ["finance"]}})
    finance["areas"] = ["finance"]
    flow.act_as(finance)
    doc = (await flow.get(LEGAL)).json()
    text = text_of(doc)

    # Verkäufer aus den öffentlichen Vereinsdaten
    assert "Testverein Löwen" in text and "Teststraße 1" in text
    # Zahlung: Überweisung vorab, Ziel 14 Tage, Erinnerung nach 10 und 17 Tagen, Storno nur von Hand
    assert "Überweisung" in text and "14 Tage ab dem Rechnungsdatum" in text
    assert "nach 10 Tagen" in text and "nach 17 Tagen" in text and "nicht automatisch" in text
    # Versand nur nach Österreich, über Printful
    assert "nur Österreich" in text and "Printful" in text
    # Widerruf: personalisierte Ware ausgenommen, mit Muster-Formular
    withdrawal = next(b for sec in doc["sections"] for b in sec["blocks"] if b.get("testid") == "shop-withdrawal-personalized")
    assert "vom Widerruf ausgenommen" in withdrawal["text"] and "§ 18 Abs. 1 Z 3 FAGG" in withdrawal["text"]
    assert any(b.get("testid") == "shop-withdrawal-form" for sec in doc["sections"] for b in sec["blocks"])
    # Gewährleistung zwei Jahre
    assert "zwei Jahre" in text
    # Datenschutz: Printful bekommt die Lieferanschrift, Gamertag auf dem Shirt, nicht auf der Rechnung, 90 Tage
    assert "Lieferanschrift" in text and "Gamertag" in text and "nicht auf der Rechnung" in text and "90 Tage" in text
    # Speicherdauer je Angabe: Anschriften, Gamertag und Nummer bis zur Kontolöschung, Abschluss auch „abgelaufen“, Warenkorb
    assert text.count("bis du dein Konto löschst") >= 3 and "abgelaufen" in text and "Warenkorb" in text
    # Die Bestellung leert den Warenkorb nicht (place_order), der Verfall leert ihn beim Öffnen (shop_cart.view).
    assert "bis du bestellst" not in text and "leeren wir ihn beim nächsten Öffnen" in text
    # Offene Stellen sind markiert, nichts ist als gültig ausgegeben
    assert "[offen:" in text
    assert not re.search(r"\b(fuer|ueber|weiss)\b", text)


@pytest.mark.asyncio
@pytest.mark.parametrize("stage, shown", [("off", False), ("admins", False), ("members", True)])
async def test_privacy_page_names_the_shop_only_when_people_can_order(flow, stage, shown):
    await flow.db.settings.replace_one({"id": "branding"}, BRANDING, upsert=True)
    await flow.db.settings.replace_one({"id": "shop"}, {"id": "shop", "stage": stage}, upsert=True)
    privacy = (await flow.get("/api/settings/public/legal/privacy")).json()
    assert ("datenschutz-shop" in section_ids(privacy)) is shown
    recipients = text_of({"sections": [sec for sec in privacy["sections"] if sec["id"] == "recipients"]})
    assert ("Printful" in recipients) is shown


@pytest.mark.asyncio
async def test_public_without_tax_clearance_counts_as_off_for_the_privacy_page(flow):
    await flow.db.settings.replace_one({"id": "branding"}, BRANDING, upsert=True)
    await flow.db.settings.replace_one({"id": "shop"}, {"id": "shop", "stage": "public"}, upsert=True)
    privacy = (await flow.get("/api/settings/public/legal/privacy")).json()
    assert "datenschutz-shop" not in section_ids(privacy)
