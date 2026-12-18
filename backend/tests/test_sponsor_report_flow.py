"""Sponsoring-Bericht und Verlängerungsangebot je Sponsor (#2723).

Nur der Bereich Inhalte mit Zwei-Faktor; der Leistungsnachweis zählt nur, was im Zeitraum und bis heute war, mit derselben
Regel wie die Event-Seite; eigene Ergänzungen bleiben je Sponsor und lassen sich abwählen; Preise kommen aus den
Dolibarr-Leistungen SPO-… (ohne Dolibarr: eigener Betrag); das PDF enthält Eckdaten, Nachweis, Zahlen und Angebot. Alle
Firmen und Personen sind erfunden.
"""
import pathlib
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pymupdf
import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dolibarr_fake import API_KEY, BASE_URL, FakeDolibarr  # noqa: E402
from flow_harness import make_flow  # noqa: E402
from services import dolibarr_client, pdf_style, sponsor_report  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402

TODAY = date(2026, 9, 25)
# Läuft noch, auch wenn der echte Kalender weiterzieht (Turnier-PDFs fragen nach dem echten Heute).
RUNNING_UNTIL = f"{date.today().year + 2}-12-31"
BENEFITS = [
    {"label": "Logo inkl. Verlinkung auf der Sponsoring-Seite", "group": "Website", "tiers": ["platinum", "gold", "silver", "bronze"]},
    {"label": "Verlinkung in Discord im Sponsoring Bereich", "group": "Social Media", "tiers": ["platinum", "gold", "silver", "bronze"]},
    {"label": "Zusätzliche Platzierung im Sponsorenheader Bereich", "group": "Website", "tiers": ["platinum", "gold", "silver"]},
    {"label": "Hervorgehobene Logo-Platzierung", "group": "Website", "tiers": ["platinum", "gold"]},
    {"label": "Logo auf Rollups (falls vorhanden)", "group": "Print & Merchandise", "tiers": ["platinum", "gold"]},
    {"label": "Prominenteste Logo-Platzierung", "group": "Website", "tiers": ["platinum"]},
]


@pytest_asyncio.fixture
async def flow(monkeypatch):
    # 25.09.2026, 12:00 in Wien - „heute“ und „hat schon begonnen“ für den Bericht.
    monkeypatch.setattr(sponsor_report, "now_moment", lambda: datetime(2026, 9, 25, 10, 0, tzinfo=timezone.utc))
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


@pytest.fixture
def fake(monkeypatch):
    instance = FakeDolibarr()
    monkeypatch.setattr(dolibarr_client, "_transport", instance.transport())
    monkeypatch.setattr(dolibarr_client, "RETRY_PAUSES", (0, 0))
    for product_id, ref, price in ((31, "SPO-BRONZE", "350"), (32, "SPO-SILBER", "650"), (33, "SPO-GOLD", "1000"), (34, "SPO-PLATIN", "1500"),
                                   (35, "SPO-ALT", "99")):
        instance.products[product_id] = {"id": product_id, "ref": ref, "label": f"Sponsoring {ref[4:].title()}", "price": f"{price}.00000000",
                                         "price_ttc": f"{price}.00000000", "tva_tx": "0.000", "fk_product_type": 1, "status": 1}
    return instance


async def connect(flow):
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {
        "id": "dolibarr", "mode": "live", "environment": "production", "base_url": BASE_URL, "api_key": encrypt_secret(API_KEY), "instance": "verein", "entity": 1,
    }}, upsert=True)


async def seed(flow, fake=None):
    """Gold-Sponsor mit Laufzeit 2026, Bronze-Sponsor ohne Laufzeit, Events und Turniere rund um den Zeitraum."""
    await flow.db.sponsors.insert_many([
        {"id": "s-gold", "name": "Musterbau GmbH", "tier": "gold", "is_active": True, "contract_start": "2026-01-01", "contract_end": "2026-12-31",
         "contact_name": "Erika Beispiel", "contact_email": "erika@musterbau.test", "link": "https://musterbau.test", "show_on_home": True,
         "show_on_footer": True, "show_on_events": True, "event_ids": [], "show_on_tv": True, "show_on_pdf": True, "show_in_emails": True,
         "internal_notes": "nur intern", "logo_url": "/api/static/uploads/musterbau-logo.png"},
        {"id": "s-bronze", "name": "Bäckerei Probe", "tier": "bronze", "is_active": True, "show_on_events": False, "show_on_pdf": False},
        {"id": "s-other", "name": "Andere AG", "tier": "silver", "is_active": True, "show_on_events": True},
    ])
    events = [
        ("e1", "Frühjahrs-LAN", "2026-03-14T10:00:00+01:00", {}),
        ("e2", "Herbst-LAN 2025", "2025-11-01T10:00:00+01:00", {}),                      # vor dem Zeitraum
        ("e3", "Vorstandssitzung", "2026-04-01T18:00:00+02:00", {"visibility": "internal"}),
        ("e4", "Fremdes Turnier", "2026-05-01T10:00:00+02:00", {"show_sponsors": False}),
        ("e5", "Partner-Abend", "2026-06-01T18:00:00+02:00", {"sponsor_ids": ["s-other"]}),
        ("e6", "Sommerfest", "2026-07-01T14:00:00+02:00", {"sponsor_ids": ["s-gold"]}),
        ("e7", "Silvester-LAN", "2026-12-31T18:00:00+01:00", {"status": "scheduled"}),   # nach heute
        ("e8", "Entwurf", "2026-02-01T10:00:00+01:00", {"status": "draft"}),
    ]
    await flow.db.events.insert_many([{"id": eid, "slug": eid, "name": name, "start_date": start, "status": "completed", "visibility": "public",
                                       **extra} for eid, name, start, extra in events])
    await flow.db.tournaments.insert_many([
        {"id": "t1", "title": "Mario Kart Cup", "status": "completed", "start_date": "2026-05-02T14:00:00+02:00"},
        {"id": "t2", "title": "Staffel 1", "status": "completed", "start_date": "2026-05-03T14:00:00+02:00", "league_context": {"league_id": "l1"}},
        {"id": "t3", "title": "Herbst-Cup", "status": "registration_open", "start_date": "2026-10-10T14:00:00+02:00"},
        {"id": "t4", "title": "Smash Night", "status": "completed", "start_date": "2026-06-15T19:00:00+02:00",
         "round_sponsors": [{"round": 2, "sponsor_id": "s-gold"}, {"round": 1, "sponsor_id": "s-gold"}, {"round": 3, "sponsor_id": "s-other"}]},
    ])
    await flow.db.memberships.insert_many([{"id": f"m{i}", "user_id": f"u{i}", "member_status": "active"} for i in range(3)])
    await flow.db.settings.insert_one({"id": "sponsoring_offer", "tiers": ["platinum", "gold", "silver", "bronze"], "benefits": BENEFITS,
                                       "auto_numbers": ["members"], "numbers": [{"value": "2.400", "label": "Besuche im Monat"}]})
    organization = (fake or FakeDolibarr()).organization
    await flow.db.dolibarr_public.insert_one({"id": "state", "organization": organization, "board": [], "fetched_at": "2026-09-25T08:00:00+00:00"})


async def editor(flow):
    user = await flow.add_user(role="player", name="redaktion")
    user["areas"] = ["content"]
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"areas": ["content"]}})
    flow.act_as(user)
    return user


def pdf_text(data: bytes) -> str:
    return " ".join("\n".join(page.get_text() for page in pymupdf.open(stream=data, filetype="pdf")).split())


@pytest.mark.asyncio
async def test_only_content_editors_with_two_factor(flow):
    await seed(flow)
    for user in (await flow.add_user(role="player"), await flow.add_user(role="tournament_admin")):
        flow.act_as(user)
        assert (await flow.get("/api/sponsoring/reports/s-gold")).status_code == 403
        assert (await flow.put("/api/sponsoring/reports/s-gold", json={})).status_code == 403
        assert (await flow.post("/api/sponsoring/reports/s-gold/pdf", json={})).status_code == 403
        assert (await flow.post("/api/sponsoring/reports/s-gold/items", json={"day": "2026-05-12", "text": "Story"})).status_code == 403
    content = await editor(flow)
    flow.act_as({**content, "auth_mfa_verified": False})
    assert (await flow.get("/api/sponsoring/reports/s-gold")).status_code == 403
    flow.act_as(content)
    assert (await flow.get("/api/sponsoring/reports/s-gold")).status_code == 200
    assert (await flow.get("/api/sponsoring/reports/gibt-es-nicht")).status_code == 404
    flow.act_as(None)
    assert (await flow.get("/api/sponsoring/reports/s-gold")).status_code == 401


@pytest.mark.asyncio
async def test_finance_may_make_the_report_but_not_edit_sponsors(flow):
    """Entscheidung zu #2723: Bericht mit Bereich Inhalte oder Finanzen, je mit Zwei-Faktor. Die Kassa liest die Sponsorenliste,
    um den Bericht zu öffnen - ändern bleibt bei Inhalte."""
    await seed(flow)
    kassa = await flow.add_user(role="player", name="kassa")
    kassa["areas"] = ["finance"]
    await flow.db.users.update_one({"id": kassa["id"]}, {"$set": {"areas": ["finance"]}})
    flow.act_as(kassa)
    view = await flow.get("/api/sponsoring/reports/s-gold")
    assert view.status_code == 200, view.text
    assert (await flow.post("/api/sponsoring/reports/s-gold/items", json={"day": "2026-05-12", "text": "Story"})).status_code == 200
    assert (await flow.post("/api/sponsoring/reports/s-gold/pdf", json=view.json()["draft"])).status_code == 200
    assert (await flow.get("/api/sponsors/admin")).status_code == 200
    assert (await flow.patch("/api/sponsors/s-gold", json={"description": "x"})).status_code == 403
    assert (await flow.put("/api/sponsoring/offer/admin", json={"intro": "x"})).status_code == 403
    flow.act_as({**kassa, "auth_mfa_verified": False})
    assert (await flow.get("/api/sponsoring/reports/s-gold")).status_code == 403
    assert (await flow.get("/api/sponsors/admin")).status_code == 403


@pytest.mark.asyncio
async def test_proof_counts_only_what_happened_in_the_period(flow, fake):
    await connect(flow)
    await seed(flow, fake)
    await editor(flow)
    view = (await flow.get("/api/sponsoring/reports/s-gold")).json()
    assert view["saved"] is False
    draft = view["draft"]
    # Vorgabe: Zeitraum = Laufzeit, nächste Laufzeit = Ende + 1 Tag bis Ende + 1 Jahr, gleiche Stufe, Upgrade an.
    assert (draft["period_start"], draft["period_end"], draft["offer_start"], draft["offer_end"]) == ("2026-01-01", "2026-12-31", "2027-01-01", "2027-12-31")
    assert draft["offer_tier"] == "gold" and draft["upgrade"] is True and draft["auto_numbers"] == ["members"]
    assert draft["numbers"] == [{"value": "2.400", "label": "Besuche im Monat"}]

    proof = view["proof"]
    assert proof["until"] == "2026-09-25"
    # Events: dieselbe Regel wie die Event-Seite - eigene Auswahl am Event, kein internes, kein „Sponsoren aus“, nichts nach heute.
    assert [row["key"] for row in proof["events"]] == ["event:e1", "event:e6"]
    # Turniere über ihre PDFs: ohne Liga-Staffel und ohne kommende.
    assert [row["key"] for row in proof["tournaments"]] == ["tournament:t1", "tournament:t4"]
    assert [row["text"] for row in proof["rounds"]] == ["Smash Night: Runden 1 und 2 „präsentiert von“ auf TV und Beamer"]
    keys = [row["key"] for row in proof["placements"]]
    assert keys == ["web:sponsors", "web:home", "web:footer", "web:emails", "pdf", "tv:moment"]
    assert proof["placements"][0]["text"] == "Sponsorenseite der Website mit Logo und Link und in der LionsAPP unter „Sponsoren“"

    # Ein anderer Zeitraum (Vorschau, ohne zu speichern): nur noch das Sommerfest.
    preview = await flow.post("/api/sponsoring/reports/s-gold/preview", json={**draft, "period_start": "2026-06-20"})
    assert preview.status_code == 200, preview.text
    assert [row["key"] for row in preview.json()["proof"]["events"]] == ["event:e6"]
    assert (await flow.get("/api/sponsoring/reports/s-gold")).json()["saved"] is False

    # Preise aus den Dolibarr-Leistungen, „beinhaltet alle Leistungen aus …“ aus „Sponsor werden“, Platin als nächste Stufe.
    assert view["prices"]["connected"] is True and view["prices"]["by_tier"]["gold"]["amount"] == 1000
    assert "SPO-ALT" not in str(view["prices"])
    document = view["document"]
    assert {"label": "Betrag", "value": "1.000 €"} in document["facts"]
    assert {"label": "Ansprechperson", "value": "Erika Beispiel\nerika@musterbau.test"} in document["facts"]
    package, upgrade = document["offer"]["package"], document["offer"]["upgrade"]
    assert package["includes"] == "beinhaltet alle Leistungen aus Bronze & Silber"
    assert package["groups"] == [{"group": "Website", "items": ["Hervorgehobene Logo-Platzierung"]},
                                 {"group": "Print & Merchandise", "items": ["Logo auf Rollups (falls vorhanden)"]}]
    assert (upgrade["label"], upgrade["amount_text"]) == ("Platin", "1.500 €")
    assert upgrade["includes"] == "beinhaltet alle Leistungen aus Bronze, Silber & Gold"
    assert document["filename"] == "Sponsoring-Musterbau-GmbH-2027.pdf"
    assert document["club"]["name"] == "Testverein Löwen" and document["club"]["zvr"] == "123456789"
    assert document["numbers"] == [{"value": "3", "label": "Mitglieder"}, {"value": "2.400", "label": "Besuche im Monat"}]

    # Abwählen: ein Event, der PDF-Platz (nimmt die Turniere mit) und der Upgrade-Vorschlag.
    chosen = await flow.post("/api/sponsoring/reports/s-gold/preview", json={**draft, "excluded": ["event:e1", "pdf"], "upgrade": False})
    proof_doc = chosen.json()["document"]["proof"]
    assert [row["name"] for row in proof_doc["events"]] == ["Sommerfest"]
    assert proof_doc["pdf"] == [] and proof_doc["tournaments"] == []
    assert chosen.json()["document"]["offer"]["upgrade"] is None


@pytest.mark.asyncio
async def test_own_additions_stay_with_the_sponsor_and_can_be_left_out(flow):
    await seed(flow)
    await editor(flow)
    base = "/api/sponsoring/reports/s-gold/items"
    rollup = await flow.post(base, json={"day": "2026-03-14", "event_id": "e1", "text": "Rollup am Eingang"})
    assert rollup.status_code == 200, rollup.text
    story = (await flow.post(base, json={"day": "2026-05-12", "text": "Story am 12.05."})).json()["item_id"]
    old = (await flow.post(base, json={"day": "2025-10-01", "text": "Messe im Vorjahr"})).json()["item_id"]
    assert (await flow.post(base, json={"day": "2026-05-12", "event_id": "gibt-es-nicht", "text": "x"})).status_code == 400
    assert (await flow.post(base, json={"day": "12.05.2026", "text": "x"})).status_code == 422
    assert (await flow.post(base, json={"day": "2026-05-12", "text": "   "})).status_code == 400
    # Fremde Kennung: gehört nicht zu diesem Sponsor.
    assert (await flow.patch(f"/api/sponsoring/reports/s-bronze/items/{story}", json={"day": "2026-05-12", "text": "x"})).status_code == 404

    changed = await flow.patch(f"{base}/{story}", json={"day": "2026-05-13", "text": "Instagram-Story am 13.05."})
    assert changed.status_code == 200
    view = (await flow.get("/api/sponsoring/reports/s-gold")).json()
    assert [(row["day"], row["event_name"], row["text"], row["in_period"]) for row in view["items"]] == [
        ("2025-10-01", "", "Messe im Vorjahr", False),
        ("2026-03-14", "Frühjahrs-LAN", "Rollup am Eingang", True),
        ("2026-05-13", "", "Instagram-Story am 13.05.", True),
    ]
    assert [row["text"] for row in view["document"]["proof"]["items"]] == ["Rollup am Eingang", "Instagram-Story am 13.05."]
    assert view["document"]["proof"]["items"][0] == {"day": "14.03.2026", "event": "Frühjahrs-LAN", "text": "Rollup am Eingang"}

    # Abgewählt (im Entwurf gespeichert) fehlt sie im Bericht, bleibt aber für den nächsten.
    saved = await flow.put("/api/sponsoring/reports/s-gold", json={**view["draft"], "excluded": [f"item:{story}"]})
    assert saved.status_code == 200 and saved.json()["saved"] is True
    assert [row["text"] for row in saved.json()["document"]["proof"]["items"]] == ["Rollup am Eingang"]
    assert len(saved.json()["items"]) == 3

    # Auswahl für den Event-Bezug: alle Events außer Entwürfen und Abgesagtem, neueste zuerst - nicht nur die letzten 48.
    await flow.db.events.insert_many([{"id": f"old{i}", "slug": f"old{i}", "name": f"Vereinsabend {i}", "status": "completed", "visibility": "members",
                                       "start_date": f"2024-{1 + i % 12:02d}-{1 + i % 27:02d}T19:00:00+01:00"} for i in range(60)])
    choices = (await flow.get("/api/sponsoring/reports/s-gold")).json()["event_choices"]
    ids = [row["id"] for row in choices]
    assert len(ids) == 66 and "e8" not in ids and ids[0] == "e7" and {"old0", "old59", "e2"} <= set(ids)
    assert choices[0] == {"id": "e7", "name": "Silvester-LAN", "day": "2026-12-31"}

    removed = await flow.delete(f"{base}/{old}")
    assert removed.status_code == 200 and len(removed.json()["items"]) == 2
    gone = await flow.delete(f"{base}/{old}")
    assert gone.status_code == 404
    logs = [row async for row in flow.db.audit_logs.find({"action": {"$regex": "^sponsor_report"}}, {"_id": 0})]
    assert {row["action"] for row in logs} == {"sponsor_report.item_create", "sponsor_report.item_update", "sponsor_report.item_delete", "sponsor_report.save"}
    # Protokoll nur mit Kennungen: kein Text, kein Name.
    assert all(set(row["data"]) <= {"item_id"} for row in logs)
    assert "Rollup" not in str(logs) and "Musterbau" not in str(logs)


@pytest.mark.asyncio
async def test_offer_without_dolibarr_uses_the_last_prices_or_an_own_amount(flow, fake):
    await seed(flow, fake)
    await editor(flow)
    # Dolibarr aus und nie gelesen: kein Preis - „Preis nach Vereinbarung“, bis ein eigener Betrag eingetragen ist.
    view = (await flow.get("/api/sponsoring/reports/s-gold")).json()
    assert view["prices"] == {"connected": False, "fetched_at": None, "error": None, "by_tier": {}}
    assert view["document"]["offer"]["package"]["amount_text"] == "Preis nach Vereinbarung"
    assert not any(row["label"] == "Betrag" for row in view["document"]["facts"])
    own = await flow.post("/api/sponsoring/reports/s-gold/preview", json={**view["draft"], "offer_amount": 1100, "current_amount": 950.5})
    assert own.json()["document"]["offer"]["package"]["amount_text"] == "1.100 €"
    assert {"label": "Betrag", "value": "950,50 €"} in own.json()["document"]["facts"]

    # Einmal gelesen, dann fällt Dolibarr aus: der letzte Stand bleibt, der Fehler steht daneben.
    await connect(flow)
    fresh = (await flow.get("/api/sponsoring/reports/s-gold", params={"refresh_prices": True})).json()
    assert fresh["prices"]["by_tier"]["platinum"]["amount"] == 1500 and fresh["prices"]["error"] is None
    fake.unreachable = True
    stale = (await flow.get("/api/sponsoring/reports/s-gold", params={"refresh_prices": True})).json()
    assert stale["prices"]["by_tier"]["gold"]["amount"] == 1000 and stale["prices"]["error"]
    assert stale["document"]["offer"]["package"]["amount_text"] == "1.000 €"
    # Ohne „refresh“ liest die Website höchstens stündlich nach.
    calls = len(fake.calls)
    await flow.get("/api/sponsoring/reports/s-gold")
    assert len(fake.calls) == calls


@pytest.mark.asyncio
async def test_after_a_dolibarr_failure_the_site_pauses_but_the_button_always_asks(flow, fake):
    """Nach einem Fehler fragt die Website zehn Minuten nicht nach - sonst wartete jeder Abruf (und jede Vorschau) auf die
    Zeitüberschreitung. Es gilt der letzte Stand; „Preise neu lesen“ fragt immer."""
    await connect(flow)
    await seed(flow, fake)
    await editor(flow)
    assert (await flow.get("/api/sponsoring/reports/s-gold", params={"refresh_prices": True})).status_code == 200
    fake.unreachable = True
    await flow.db.dolibarr_public.update_one({"id": "sponsor_prices"}, {"$set": {"fetched_at": "2020-01-01T00:00:00+00:00"}})
    before = len(fake.calls)
    first = (await flow.get("/api/sponsoring/reports/s-gold")).json()
    assert len(fake.calls) > before and first["prices"]["error"] and first["prices"]["by_tier"]["gold"]["amount"] == 1000
    before = len(fake.calls)
    again = await flow.get("/api/sponsoring/reports/s-gold")
    await flow.post("/api/sponsoring/reports/s-gold/preview", json=first["draft"])
    assert again.json()["prices"]["error"] and len(fake.calls) == before
    pressed = (await flow.get("/api/sponsoring/reports/s-gold", params={"refresh_prices": True})).json()
    assert len(fake.calls) > before and pressed["prices"]["error"]
    # Nach der Pause fragt sie wieder.
    await flow.db.dolibarr_public.update_one({"id": "sponsor_prices"}, {"$set": {"error_at": "2020-01-01T00:00:00+00:00"}})
    fake.unreachable = False
    before = len(fake.calls)
    back = (await flow.get("/api/sponsoring/reports/s-gold")).json()
    assert len(fake.calls) > before and back["prices"]["error"] is None


@pytest.mark.asyncio
async def test_pdf_holds_the_key_facts_and_saves_the_draft(flow, fake):
    await connect(flow)
    await seed(flow, fake)
    me = await editor(flow)
    await flow.post("/api/sponsoring/reports/s-gold/items", json={"day": "2026-05-12", "text": "Rollup bei der Frühjahrsmesse"})
    draft = (await flow.get("/api/sponsoring/reports/s-gold")).json()["draft"]
    reply = await flow.post("/api/sponsoring/reports/s-gold/pdf", json={**draft, "personal_text": "Liebe Erika,\n\ndanke für ein starkes Jahr!"})
    assert reply.status_code == 200, reply.text
    assert reply.headers["content-type"] == "application/pdf" and reply.content.startswith(b"%PDF")
    assert reply.headers["content-disposition"] == 'attachment; filename="Sponsoring-Musterbau-GmbH-2027.pdf"'
    text = pdf_text(reply.content)
    # Der Kicker „SPONSORING-BERICHT“ ist gesperrt gesetzt; der Titel steht auch im Fuß.
    for expected in ("Sponsoring-Bericht 2026", "Musterbau GmbH", "Zeitraum 01.01.2026 – 31.12.2026", "Stufe Gold", "Betrag 1.000 €", "Erika Beispiel",
                     "Testverein Löwen", "ZVR 123456789", "Leistungsnachweis", "Frühjahrs-LAN", "Sommerfest", "Mario Kart Cup",
                     "Smash Night: Runden 1 und 2", "Rollup bei der Frühjahrsmesse", "Der Verein in Zahlen", "Besuche im Monat",
                     "Verlängerungsangebot", "Nächste Laufzeit: 01.01.2027 – 31.12.2027", "danke für ein starkes Jahr!",
                     "beinhaltet alle Leistungen aus Bronze & Silber", "Hervorgehobene Logo-Platzierung", "1.500 €", "Oder eine Stufe höher"):
        assert expected in text, expected
    # Nichts Internes und nichts außerhalb des Zeitraums.
    for unexpected in ("nur intern", "Herbst-LAN 2025", "Vorstandssitzung", "Partner-Abend", "Silvester-LAN", "Staffel 1", "Herbst-Cup"):
        assert unexpected not in text, unexpected

    stored = await flow.db.sponsor_reports.find_one({"sponsor_id": "s-gold"}, {"_id": 0})
    assert stored["personal_text"].startswith("Liebe Erika") and stored["last_pdf_at"] and stored["updated_by"] == me["id"]
    log = await flow.db.audit_logs.find_one({"action": "sponsor_report.pdf"}, {"_id": 0})
    assert log["target_id"] == "s-gold" and log["actor_id"] == me["id"] and log["data"] == {}


@pytest.mark.asyncio
async def test_long_package_breaks_over_pages_and_last_pdf_only_after_success(flow, fake, monkeypatch):
    """40 zweizeilige Leistungen in einem Paket: der Kasten bricht über Seiten um, statt das PDF abstürzen zu lassen (Review
    #2723, LayoutError). Scheitert das PDF trotzdem, steht kein „letztes PDF“ im Entwurf."""
    import pdf_service

    await connect(flow)
    await seed(flow, fake)
    await editor(flow)
    long_benefits = [{"label": f"Leistung {i:02d} mit einer langen Beschreibung, die sicher in zwei Zeilen umbricht, weil sie Logo, Link und Rollup nennt",
                      "group": f"Bereich {i // 3}", "tiers": ["platinum"]} for i in range(40)]
    await flow.db.settings.update_one({"id": "sponsoring_offer"}, {"$set": {"benefits": long_benefits}})
    draft = (await flow.get("/api/sponsoring/reports/s-gold")).json()["draft"]
    reply = await flow.post("/api/sponsoring/reports/s-gold/pdf", json={**draft, "offer_tier": "platinum"})
    assert reply.status_code == 200, reply.text[:300]
    text = pdf_text(reply.content)
    assert all(f"Leistung {i:02d} mit einer langen" in text for i in range(40))
    assert text.count("PLATIN") >= 2  # der Balken steht auf der Folgeseite noch einmal

    def broken(*args, **kwargs):
        raise RuntimeError("Layout kaputt")

    await flow.db.sponsor_reports.delete_many({})
    await flow.db.audit_logs.delete_many({})
    monkeypatch.setattr(pdf_service, "pdf_sponsor_report", broken)
    failed = await flow.post("/api/sponsoring/reports/s-gold/pdf", json=draft)
    assert failed.status_code == 500 and "PDF" in failed.json()["detail"]
    stored = await flow.db.sponsor_reports.find_one({"sponsor_id": "s-gold"}, {"_id": 0})
    assert stored and not stored.get("last_pdf_at")
    assert not await flow.db.audit_logs.find_one({"action": "sponsor_report.pdf"})


@pytest.mark.asyncio
async def test_period_starts_when_the_sponsor_started(flow):
    """Der Zeitraum beginnt frühestens mit dem Sponsor: Laufzeit-Beginn, sonst der Tag, an dem er angelegt wurde - kein Event
    aus der Zeit davor (Review #2723). Im PDF heißt es ehrlich „Event-Seiten mit Logo“: gezählt wird die Seite, nicht die
    Veranstaltung vor Ort."""
    await seed(flow)
    await editor(flow)
    await flow.db.sponsors.insert_one({"id": "s-new", "name": "Neu GmbH", "tier": "silver", "is_active": True, "show_on_events": True,
                                       "event_ids": [], "created_at": "2026-03-01T10:00:00+00:00", "logo_url": "/api/static/uploads/neu.png"})
    fresh = (await flow.get("/api/sponsoring/reports/s-new")).json()
    assert (fresh["draft"]["period_start"], fresh["draft"]["period_end"]) == ("2026-03-01", "2026-09-25")
    # Die Herbst-LAN 2025 lag vor dem Sponsor - bisher stand sie im Bericht.
    assert [row["key"] for row in fresh["proof"]["events"]] == ["event:e1"]
    assert fresh["proof"]["since"] == "2026-03-01"

    # Früher gewählt: gezählt wird trotzdem erst ab dem Laufzeit-Beginn, und so steht es auch im PDF.
    draft = (await flow.get("/api/sponsoring/reports/s-gold")).json()["draft"]
    early = (await flow.post("/api/sponsoring/reports/s-gold/preview", json={**draft, "period_start": "2025-01-01"})).json()
    assert early["proof"]["start"] == "2026-01-01" and "event:e2" not in [row["key"] for row in early["proof"]["events"]]
    assert early["document"]["period"] == "01.01.2026 – 31.12.2026"
    # Ein leerer Entwurf nimmt die Vorgabe - das PDF hat immer einen Zeitraum.
    empty = (await flow.post("/api/sponsoring/reports/s-gold/preview", json={})).json()
    assert empty["document"]["period"] == "01.01.2026 – 31.12.2026"

    pdf = await flow.post("/api/sponsoring/reports/s-gold/pdf", json=draft)
    text = pdf_text(pdf.content)
    assert "Event-Seiten mit Logo (2)" in text and "Events mit Logo" not in text


@pytest.mark.asyncio
async def test_sponsor_from_dolibarr_without_flags_uses_tier_defaults_everywhere(flow):
    """Der Dolibarr-Abgleich legt Sponsoren ohne die Haken an. Website, TV, Turnier-PDFs und Bericht lesen dann dieselbe Vorgabe
    der Stufe (``sponsor_utils``) - vorher sah der Bericht nur die Sponsorenseite, die Turnier-PDFs ließen den Hauptsponsor weg."""
    from routes.export_routes import _pdf_sponsors

    await seed(flow)
    await editor(flow)
    stub = {"is_active": True, "order_index": 0, "event_ids": [], "source": "dolibarr", "contract_start": "2026-01-01", "contract_end": RUNNING_UNTIL}
    await flow.db.sponsors.insert_many([
        {"id": "s-doli", "name": "Doli Platin GmbH", "tier": "platinum", "dolibarr_id": 77, "logo_url": "/api/static/uploads/doli-platin.png", **stub},
        {"id": "s-main", "name": "Doli Haupt AG", "tier": "main", "dolibarr_id": 78, "logo_url": "/api/static/uploads/doli-haupt.png", **stub}])
    keys = [row["key"] for row in (await flow.get("/api/sponsoring/reports/s-doli")).json()["proof"]["placements"]]
    assert keys == ["web:sponsors", "web:footer", "tv:moment"]
    flow.act_as(None)
    assert "Doli Platin GmbH" in [row["name"] for row in (await flow.get("/api/sponsors", params={"placement": "footer"})).json()]
    assert "Doli Platin GmbH" in [row["name"] for row in (await flow.get("/api/sponsors", params={"placement": "tv"})).json()]
    # Turnier-PDFs: der Hauptsponsor ohne Haken steht drin (Vorgabe der Stufe), Platin nicht.
    names = [row["name"] for row in await _pdf_sponsors(flow.db)]
    assert "Doli Haupt AG" in names and "Doli Platin GmbH" not in names


@pytest.mark.asyncio
async def test_counting_matches_the_club_numbers_and_logo_wording_is_honest(flow):
    """Nachweis und Vereinszahlen zählen gleich: öffentliche Events (eine Seite nur für Mitglieder sieht kein Kunde des
    Sponsors, und „Events im letzten Jahr“ steht öffentlich unter „Sponsor werden“), und erst, wenn das Event begonnen hat -
    als Zeitpunkt, nicht als Text verglichen. Ohne Logo steht nirgends „Logo“: Startseite, Fußzeile, Event-Seiten und TV
    zeigen einen Sponsor nur mit Logo, die Sponsorenseite und die PDFs dann den Namen."""
    from routes.sponsoring_routes import counted_numbers

    await seed(flow)
    await editor(flow)
    await flow.db.events.insert_many([
        {"id": "m1", "slug": "m1", "name": "Mitglieder-Abend", "start_date": "2026-02-01T18:00:00+01:00", "status": "completed", "visibility": "members"},
        {"id": "m2", "slug": "m2", "name": "Heute Abend", "start_date": "2026-09-25T20:00:00+02:00", "status": "scheduled", "visibility": "public"},
        {"id": "m3", "slug": "m3", "name": "Heute früh", "start_date": "2026-09-25T11:30:00+02:00", "status": "live", "visibility": "public"},
    ])
    keys = [row["key"] for row in (await flow.get("/api/sponsoring/reports/s-gold")).json()["proof"]["events"]]
    assert keys == ["event:e1", "event:e6", "event:m3"]

    # Vereinszahlen: ein Event, das vor einer halben Stunde begonnen hat, zählt - auch mit Wiener Zeitzone im Text.
    before = (await counted_numbers(flow.db))["events_year"]
    started = (datetime.now(timezone.utc) - timedelta(minutes=30)).astimezone(ZoneInfo("Europe/Vienna")).isoformat()
    later = (datetime.now(timezone.utc) + timedelta(hours=2)).astimezone(ZoneInfo("Europe/Vienna")).isoformat()
    await flow.db.events.insert_many([{"id": "n1", "slug": "n1", "name": "Läuft", "start_date": started, "status": "live", "visibility": "public"},
                                      {"id": "n2", "slug": "n2", "name": "Kommt", "start_date": later, "status": "scheduled", "visibility": "public"}])
    assert (await counted_numbers(flow.db))["events_year"] == before + 1

    # Ohne Logo: nur die Sponsorenseite (mit Namen) und die Turnier-PDFs (Name im Fuß).
    await flow.db.sponsors.update_one({"id": "s-gold"}, {"$set": {"logo_url": None}})
    view = (await flow.get("/api/sponsoring/reports/s-gold")).json()
    assert [(row["key"], row["text"].split(":")[0]) for row in view["proof"]["placements"]] == [
        ("web:sponsors", "Sponsorenseite der Website mit Namen und Link und in der LionsAPP unter „Sponsoren“"),
        ("pdf", "Name im Fuß der Turnier-PDFs"),
    ]
    assert view["proof"]["events"] == [] and view["proof"]["rounds"] == []


@pytest.mark.asyncio
async def test_sponsor_without_term_and_bad_periods(flow):
    await seed(flow)
    await editor(flow)
    view = (await flow.get("/api/sponsoring/reports/s-bronze")).json()
    # Ohne Laufzeit: das letzte Jahr bis heute; die nächste Laufzeit bleibt offen.
    assert (view["draft"]["period_start"], view["draft"]["period_end"]) == ("2025-09-26", "2026-09-25")
    assert view["draft"]["offer_start"] is None and view["document"]["offer"]["term"] == ""
    assert not any(row["label"] == "Laufzeit" for row in view["document"]["facts"])
    pdf = await flow.post("/api/sponsoring/reports/s-bronze/pdf", json=view["draft"])
    assert pdf.status_code == 200
    text = pdf_text(pdf.content)
    assert "Nächste Laufzeit: nach Vereinbarung" in text and "Stufe Bronze" in text
    assert pdf.headers["content-disposition"] == 'attachment; filename="Sponsoring-Baeckerei-Probe-2026.pdf"'

    wrong = await flow.put("/api/sponsoring/reports/s-bronze", json={**view["draft"], "period_start": "2026-10-01", "period_end": "2026-01-01"})
    assert wrong.status_code == 400 and "Zeitraum" in wrong.json()["detail"]
    wrong = await flow.put("/api/sponsoring/reports/s-bronze", json={**view["draft"], "offer_start": "2027-10-01", "offer_end": "2027-01-01"})
    assert wrong.status_code == 400

    # Löschen nimmt Entwurf und Ergänzungen mit.
    await flow.post("/api/sponsoring/reports/s-bronze/items", json={"day": "2026-05-12", "text": "Flyer"})
    await flow.put("/api/sponsoring/reports/s-bronze", json=view["draft"])
    flow.act_as(await flow.add_user(role="club_admin"))
    removed = await flow.delete("/api/sponsors/s-bronze")
    assert removed.status_code == 200, removed.text
    assert await flow.db.sponsor_reports.count_documents({"sponsor_id": "s-bronze"}) == 0
    assert await flow.db.sponsor_report_items.count_documents({"sponsor_id": "s-bronze"}) == 0


@pytest.mark.asyncio
async def test_sponsor_werden_keeps_its_benefits_and_learns_areas(flow):
    """Die Leistungen je Stufe bleiben eine Quelle: „Sponsor werden“ speichert den Bereich mit, die öffentliche Liste bleibt
    ohne Bereich so, wie sie war."""
    await editor(flow)
    saved = await flow.put("/api/sponsoring/offer/admin", json={
        "tiers": ["gold", "silver", "bronze"],
        "benefits": [{"label": "Logo im Laufband", "tiers": ["gold"], "group": " Website "}, {"label": "Ohne Bereich", "tiers": ["bronze"]}],
    })
    assert saved.status_code == 200, saved.text
    flow.act_as(None)
    offer = (await flow.get("/api/sponsoring/offer")).json()
    assert offer["benefits"] == [{"label": "Logo im Laufband", "tiers": ["gold"], "group": "Website"}, {"label": "Ohne Bereich", "tiers": ["bronze"]}]


LONG_NAME = "Österreichische Großbäckerei & Konditorei Müller-Lüdenscheidt Gesellschaft mit beschränkter Haftung und Co. KG Zweigniederlassung Wien"


def stress_pdf() -> bytes:
    """Langer Firmenname, 150 Event-Seiten, lange Zahlen - direkt über document() und das PDF, ohne Datenbank."""
    from pdf_service import pdf_sponsor_report

    sponsor = {"id": "s1", "name": LONG_NAME, "tier": "gold", "contract_start": "2026-01-01", "contract_end": "2026-12-31", "contact_name": "Erika Beispiel"}
    draft = sponsor_report.default_draft(sponsor, {"numbers": [{"value": "100.000.000+", "label": "Besucher auf der Frühjahrsmesse in Wien"}] * 3}, TODAY)
    proof = {"start": "2026-01-01", "end": "2026-12-31", "until": "2026-09-25", "placements": [], "rounds": [], "tournaments": [],
             "events": [{"key": f"event:{i}", "name": f"LAN-Party Nummer {i} mit langem Namen", "day": "2026-03-14"} for i in range(150)]}
    club = {"name": "Testverein Löwen", "address": ["Teststraße 1", "6410 Testdorf"], "zvr": "123456789"}
    document = sponsor_report.document(sponsor=sponsor, draft=draft, proof_data=proof, items=[], counted={"members": 42}, labels={"members": "Mitglieder"},
                                       benefits=BENEFITS, price_state={"by_tier": {}}, club=club, now=TODAY)
    return pdf_sponsor_report(document)


def test_pdf_layout_footer_widths_headings_and_numbers():
    """Review #2723: Der Fuß bricht einen langen Namen auf zwei Zeilen um, ohne „Seite N“ zu überdecken; Kästen stehen in der
    Breite des Textes; eine Überschrift hält nur mit der ersten Tabellenzeile zusammen (keine halbe Seite Lücke); lange Zahlen
    in den Kacheln bleiben ganz."""
    doc = pymupdf.open(stream=stress_pdf(), filetype="pdf")
    for page in doc:
        lines = [(line["bbox"], "".join(span["text"] for span in line["spans"])) for block in page.get_text("dict")["blocks"]
                 for line in block.get("lines", [])]
        number = next(box for box, text in lines if text.startswith("Seite "))
        for box, text in lines:
            assert box[2] <= page.rect.width - 50, (page.number, text)  # nichts über den rechten Rand
            if not text.startswith("Seite ") and box[1] < number[3] and box[3] > number[1]:
                assert box[2] < number[0], (page.number, text)  # nichts unter „Seite N“
        footer = " ".join(text for box, text in lines if box[1] > page.rect.height - 60)
        assert "Zweigniederlassung Wien" in footer
    first = doc[0].get_text()
    assert "Event-Seiten mit Logo (150)" in " ".join(first.split()) and "LAN-Party Nummer 0 " in first
    tint = [drawing["rect"] for page in doc for drawing in page.get_drawings()
            if drawing.get("fill") and all(abs(a - b) < 0.01 for a, b in zip(drawing["fill"], (0.953, 0.965, 0.976)))]
    # Kästen stehen bündig mit Kopf und Fuß am Rand (Stil 2), nie davor.
    assert tint and min(rect.x0 for rect in tint) >= pdf_style.MARGIN - 0.5
    text = " ".join("\n".join(page.get_text() for page in doc).split())
    assert text.count("100.000.000+") == 3


def test_benefits_and_terms_without_database():
    rows = [{"label": "A", "tiers": ["bronze", "silver"]}, {"label": "B", "tiers": ["bronze"]}, {"label": "C", "tiers": ["silver"], "group": "Web"}]
    # Silber hat nicht alles aus Bronze (B fehlt): kein „beinhaltet“, alle Leistungen einzeln.
    assert sponsor_report.benefits_for(rows, "silver") == {"includes": [], "groups": [{"group": "", "items": ["A"]}, {"group": "Web", "items": ["C"]}], "count": 2}
    assert sponsor_report.upgrade_tier("silver", rows, {}) is None
    assert sponsor_report.upgrade_tier("silver", rows, {"platinum": {"amount": 1500}}) == "platinum"
    assert sponsor_report.next_term({"contract_end": "2028-02-29"}) == (date(2028, 3, 1), date(2029, 2, 28))
    assert sponsor_report.euro(1500) == "1.500 €" and sponsor_report.euro(350.5) == "350,50 €" and sponsor_report.euro(None) == ""
    assert sponsor_report.filename("Größe & Co. KG", 2027) == "Sponsoring-Groesse-Co-KG-2027.pdf"
    assert sponsor_report.filename("", 2027) == "Sponsoring-Sponsor-2027.pdf"
