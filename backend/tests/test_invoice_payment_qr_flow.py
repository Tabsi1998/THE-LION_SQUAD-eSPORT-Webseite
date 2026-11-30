"""Zahlungs-QR-Code bei Rechnungen (#1244): Die Website nennt zu jeder eigenen, offenen Rechnung die Angaben für eine
Überweisung - Kontoinhaber, IBAN und BIC des gewählten Vereinskontos (aus Dolibarr gelesen, nie geschrieben), offener
Betrag und Rechnungsnummer. Den Code baut der Browser daraus. Ohne Einstellung oder ohne lesbares Konto gibt es nur
„Online bezahlen“, und die Verwaltung sieht bei den Rechnungskonditionen den Grund. Keine IBAN in Logs oder im Zwischenstand
der Rechnungsliste in der Datenbank."""
import logging
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from dolibarr_fake import FakeDolibarr, invoice, member  # noqa: E402
from flow_harness import make_flow  # noqa: E402
from services import dolibarr_client, payment_qr  # noqa: E402
from test_invoices_flow import connect, linked_person  # noqa: E402
from test_invoices_sources_flow import core_invoice, order  # noqa: E402

IBAN = "AT611904300234573201"
ACCOUNT = {"name": "THE LION SQUAD Test", "iban": IBAN, "bic": "TESTAT21XXX"}


@pytest_asyncio.fixture
async def flow():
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
    payment_qr.forget()
    yield instance
    payment_qr.forget()


async def with_account(flow, account_id=1, **extra):
    await connect(flow)
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {"invoice_bank_account_id": account_id, **extra}})


async def treasurer(flow):
    user = await flow.add_user(role="player", name="kassier")
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"areas": ["finance"]}})
    user["areas"] = ["finance"]
    return user


# ---------------------------------------------------------------- Bausteine

def test_iban_is_normalized_and_checked():
    assert payment_qr.normalize_iban(" at61 1904 3002 3457 3201 ") == IBAN
    assert payment_qr.iban_valid(IBAN) is True
    assert payment_qr.iban_valid("AT611904300234573202") is False, "falsche Prüfziffer"
    assert payment_qr.iban_valid("AT61") is False and payment_qr.iban_valid("") is False
    assert payment_qr.mask_iban(IBAN) == "AT61 •••• •••• •••• 3201"


def test_bic_only_when_well_formed():
    assert payment_qr.clean_bic(" testat21xxx ") == "TESTAT21XXX"
    assert payment_qr.clean_bic("TESTAT21") == "TESTAT21"
    assert payment_qr.clean_bic("TEST-AT") == "", "ungültige BIC fällt weg - bei EPC 002 ist sie freiwillig"


def test_transfer_only_for_open_euro_claims():
    row = {"key": "d-7", "ref": "FA2609-0007", "type": "standard", "status": "open", "remaining": 12.5, "currency": "EUR"}
    assert payment_qr.transfer_for(row, ACCOUNT) == {**ACCOUNT, "amount": 12.5, "currency": "EUR", "reference": "FA2609-0007"}
    assert payment_qr.transfer_for({**row, "status": "overdue"}, ACCOUNT)["amount"] == 12.5
    assert payment_qr.transfer_for({**row, "status": "paid"}, ACCOUNT) is None
    assert payment_qr.transfer_for({**row, "status": "abandoned"}, ACCOUNT) is None
    assert payment_qr.transfer_for({**row, "type": "credit_note"}, ACCOUNT) is None
    assert payment_qr.transfer_for({**row, "remaining": 0}, ACCOUNT) is None
    assert payment_qr.transfer_for({**row, "remaining": 0.004}, ACCOUNT) is None, "unter einem Cent gibt es nichts zu überweisen"
    assert payment_qr.transfer_for({**row, "remaining": 1_000_000_000}, ACCOUNT) is None, "über dem EPC-Höchstbetrag"
    assert payment_qr.transfer_for({**row, "remaining": None}, ACCOUNT) is None
    assert payment_qr.transfer_for({**row, "currency": "CHF"}, ACCOUNT) is None, "nur Euro"
    assert payment_qr.transfer_for({**row, "ref": ""}, ACCOUNT) is None, "ohne Rechnungsnummer keine Referenz"
    assert payment_qr.transfer_for({**row, "remaining": 12.345}, ACCOUNT)["amount"] == 12.35


def test_account_view_from_dolibarr_fields():
    view = payment_qr.account_view({"id": 1, "label": "Giro", "owner_name": "  Verein\nTest ", "iban": "at61 1904 3002 3457 3201", "bic": "TESTAT21", "currency_code": "EUR", "clos": "0"})
    assert view == {"ok": True, "id": 1, "name": "Verein Test", "iban": IBAN, "bic": "TESTAT21", "label": "Giro"}
    assert payment_qr.account_view({"id": 1, "proprio": "Alt", "iban_prefix": IBAN})["name"] == "Alt", "ältere Dolibarr-Felder"
    assert payment_qr.account_view({"id": 1, "owner_name": "x" * 90, "iban": IBAN})["name"] == "x" * 70, "Empfänger höchstens 70 Zeichen"
    assert payment_qr.account_view({"id": 1, "owner_name": "V", "iban": IBAN, "clos": "1"})["reason"] == "closed"
    assert payment_qr.account_view({"id": 1, "owner_name": "V", "iban": ""})["reason"] == "no_iban"
    assert payment_qr.account_view({"id": 1, "owner_name": "V", "iban": "AT611904300234573202"})["reason"] == "bad_iban"
    assert payment_qr.account_view({"id": 1, "owner_name": "", "iban": IBAN})["reason"] == "no_owner"
    assert payment_qr.account_view({"id": 1, "owner_name": "V", "iban": IBAN, "currency_code": "USD"})["reason"] == "currency"


# ---------------------------------------------------------------- Mitglied: eigene, offene Rechnungen

@pytest.mark.asyncio
async def test_each_own_open_invoice_carries_the_transfer_details(flow, fake, caplog):
    caplog.set_level(logging.DEBUG)
    await with_account(flow)
    await linked_person(flow, fake, "paula", 12)
    fake.add_invoice(12, invoice(42, ref="FA2609-0042", status="open", total=60))
    fake.add_invoice(12, invoice(43, ref="FA2609-0043", status="overdue", total=40, remaining=15))
    fake.add_invoice(12, invoice(41, ref="FA2609-0041", status="paid", date="2025-01-10"))
    fake.add_invoice(12, invoice(44, ref="GS2609-0044", kind="credit_note", status="open", total=-20, remaining=-20))
    fake.add(member(13))
    fake.add_invoice(13, invoice(900, ref="FA2609-0900", status="open", total=999))

    data = (await flow.get("/api/account/invoices")).json()
    rows = {row["key"]: row for row in data["invoices"]}
    assert data["payment_qr"] is True
    assert rows["d-42"]["transfer"] == {**ACCOUNT, "amount": 60.0, "currency": "EUR", "reference": "FA2609-0042"}
    assert rows["d-43"]["transfer"]["amount"] == 15.0, "der offene Rest, nicht die Summe"
    assert "transfer" not in rows["d-41"], "bezahlte Belege haben keine Überweisungsangaben"
    assert "transfer" not in rows["d-44"], "Gutschriften auch nicht"
    assert "d-900" not in rows, "fremde Belege tauchen nie auf"

    # Bankdaten kurz zwischengespeichert: nicht bei jedem Laden neu aus Dolibarr - und nie dauerhaft in der Datenbank.
    await flow.get("/api/account/invoices")
    assert sum(1 for path, _ in fake.calls if path == "/bankaccounts/1") == 1
    cached = await flow.db.dolibarr_invoice_cache.find_one({}, {"_id": 0})
    assert IBAN not in str(cached) and "transfer" not in str(cached)
    assert IBAN not in caplog.text and "1904" not in caplog.text, "keine IBAN in Logs"


@pytest.mark.asyncio
async def test_non_member_gets_transfer_details_for_own_booking_only(flow, fake):
    await with_account(flow)
    max_ = await flow.add_user(role="player", name="max")
    other = await flow.add_user(role="player", name="other")
    soc = fake.add_thirdparty("Familie Muster", "muster@lionsquad-test.at")
    core_invoice(fake, 501, soc["id"], ref="FA2609-0501", total=40.0)
    core_invoice(fake, 502, soc["id"], ref="FA2609-0502", total=15.0)
    await flow.db.billing_orders.insert_many([order("o1", max_["id"], 501), order("o3", other["id"], 502, registration_id="reg-o")])
    flow.act_as(max_)
    data = (await flow.get("/api/account/invoices")).json()
    assert [row["key"] for row in data["invoices"]] == ["d-501"]
    assert data["invoices"][0]["transfer"]["reference"] == "FA2609-0501" and data["invoices"][0]["transfer"]["amount"] == 40.0


@pytest.mark.asyncio
async def test_core_invoice_in_other_currency_gets_no_transfer(flow, fake):
    await with_account(flow)
    max_ = await flow.add_user(role="player", name="max")
    soc = fake.add_thirdparty("Max", "max@lionsquad-test.at")
    core_invoice(fake, 601, soc["id"], ref="FA2609-0601", total=40.0)["multicurrency_code"] = "CHF"
    await flow.db.billing_orders.insert_one(order("o1", max_["id"], 601))
    flow.act_as(max_)
    data = (await flow.get("/api/account/invoices")).json()
    assert data["invoices"][0]["currency"] == "CHF" and "transfer" not in data["invoices"][0]


# ---------------------------------------------------------------- aus oder nicht lesbar: nur „Online bezahlen“

@pytest.mark.asyncio
async def test_setting_off_means_only_online_payment(flow, fake):
    await with_account(flow, invoice_payment_qr=False)
    await linked_person(flow, fake, "paula", 12)
    fake.add_invoice(12, invoice(42, status="open", total=60))
    data = (await flow.get("/api/account/invoices")).json()
    assert data["payment_qr"] is False and "transfer" not in data["invoices"][0]
    assert not any(path.startswith("/bankaccounts") for path, _ in fake.calls), "aus heißt: Dolibarr nicht einmal fragen"


@pytest.mark.asyncio
async def test_without_bank_right_no_qr_and_the_list_still_works(flow, fake):
    await with_account(flow)
    fake.bank_readable = False
    await linked_person(flow, fake, "paula", 12)
    fake.add_invoice(12, invoice(42, status="open", total=60))
    data = (await flow.get("/api/account/invoices")).json()
    assert data["available"] is True and data["payment_qr"] is False
    assert [row["key"] for row in data["invoices"]] == ["d-42"] and "transfer" not in data["invoices"][0]


@pytest.mark.asyncio
async def test_without_chosen_account_no_qr(flow, fake):
    await with_account(flow, account_id=None)
    await linked_person(flow, fake, "paula", 12)
    fake.add_invoice(12, invoice(42, status="open", total=60))
    data = (await flow.get("/api/account/invoices")).json()
    assert data["payment_qr"] is False and "transfer" not in data["invoices"][0]


@pytest.mark.asyncio
async def test_outage_shows_the_last_state_without_transfer_details(flow, fake):
    await with_account(flow)
    await linked_person(flow, fake, "paula", 12)
    fake.add_invoice(12, invoice(42, status="open", total=60))
    assert "transfer" in (await flow.get("/api/account/invoices")).json()["invoices"][0]
    fake.fail_with = 503
    outage = (await flow.get("/api/account/invoices")).json()
    assert outage["available"] is False and outage["payment_qr"] is False and "transfer" not in outage["invoices"][0]


# ---------------------------------------------------------------- Verwaltung: Einstellung und Grund

@pytest.mark.asyncio
async def test_treasurer_sees_the_state_and_switches_it(flow, fake):
    await with_account(flow)
    flow.act_as(await treasurer(flow))
    details = (await flow.get("/api/admin/finance/invoice-details")).json()
    assert details["terms"]["payment_qr"] is True, "Vorgabe: an"
    options = (await flow.get("/api/admin/finance/invoice-options")).json()
    assert options["payment_qr"] == {"enabled": True, "ready": True, "reason": None, "reason_text": "",
                                     "account": {"name": "THE LION SQUAD Test", "iban": "AT61 •••• •••• •••• 3201", "bic": "TESTAT21XXX", "label": "Girokonto"}}

    saved = await flow.put("/api/admin/finance/invoice-details", json={"invoice_payment_qr": False})
    assert saved.status_code == 200, saved.text
    assert saved.json()["terms"]["payment_qr"] is False and saved.json()["changed"] == ["invoice_payment_qr"]
    off = (await flow.get("/api/admin/finance/invoice-options")).json()["payment_qr"]
    assert off["enabled"] is False and off["ready"] is False and off["reason"] == "off"
    audit = await flow.db.audit_logs.find_one({"action": "finance.invoice_details"}, {"_id": 0})
    assert audit["data"]["changed"] == ["invoice_payment_qr"]


@pytest.mark.asyncio
async def test_treasurer_sees_why_without_bank_right(flow, fake):
    await with_account(flow)
    fake.bank_readable = False
    flow.act_as(await treasurer(flow))
    state = (await flow.get("/api/admin/finance/invoice-options")).json()["payment_qr"]
    assert state["ready"] is False and state["reason"] == "forbidden" and "Bankkonten einsehen" in state["reason_text"]
    assert state["account"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("change, reason", [
    ({"iban": ""}, "no_iban"), ({"iban": "AT611904300234573202"}, "bad_iban"), ({"owner_name": ""}, "no_owner"), ({"clos": "1"}, "closed"),
])
async def test_treasurer_sees_what_is_missing_at_the_account(flow, fake, change, reason):
    await with_account(flow)
    fake.bank_accounts[0].update(change)
    flow.act_as(await treasurer(flow))
    state = (await flow.get("/api/admin/finance/invoice-options")).json()["payment_qr"]
    assert state["ready"] is False and state["reason"] == reason and state["reason_text"]


@pytest.mark.asyncio
async def test_treasurer_sees_unknown_or_missing_account(flow, fake):
    await with_account(flow, account_id=7)
    flow.act_as(await treasurer(flow))
    assert (await flow.get("/api/admin/finance/invoice-options")).json()["payment_qr"]["reason"] == "not_found"
    await flow.db.settings.update_one({"id": "dolibarr"}, {"$set": {"invoice_bank_account_id": None}})
    assert (await flow.get("/api/admin/finance/invoice-options")).json()["payment_qr"]["reason"] == "no_account"


@pytest.mark.asyncio
async def test_admin_check_reads_fresh_and_refreshes_the_short_cache(flow, fake):
    await with_account(flow)
    await linked_person(flow, fake, "paula", 12)
    fake.add_invoice(12, invoice(42, status="open", total=60))
    paula_view = (await flow.get("/api/account/invoices")).json()
    assert "transfer" in paula_view["invoices"][0]
    paula = flow.user
    fake.bank_readable = False   # Recht in Dolibarr entzogen
    flow.act_as(await treasurer(flow))
    assert (await flow.get("/api/admin/finance/invoice-options")).json()["payment_qr"]["reason"] == "forbidden", "die Verwaltung liest frisch"
    flow.act_as(paula)
    assert "transfer" not in (await flow.get("/api/account/invoices")).json()["invoices"][0], "und der kurze Zwischenstand gleich mit"


# ---------------------------------------------------------------- Korrekturrunde (Review)

def test_transfer_only_when_the_invoice_names_the_chosen_account():
    row = {"key": "d-7", "ref": "FA2609-0007", "type": "standard", "status": "open", "remaining": 12.5, "currency": "EUR"}
    account = {**ACCOUNT, "id": 1}
    assert payment_qr.transfer_for(row, account, invoice_account=2) is None, "anderes Konto am Beleg: kein QR, der dem PDF widerspricht"
    assert payment_qr.transfer_for(row, account, invoice_account=1)["iban"] == IBAN
    assert payment_qr.transfer_for(row, account, invoice_account=None)["iban"] == IBAN, "ohne Konto am Beleg gilt das gewählte"


def test_amount_rounds_half_up_like_the_invoice():
    row = {"key": "d-7", "ref": "FA-7", "type": "standard", "status": "open", "remaining": 2.675, "currency": "EUR"}
    assert payment_qr.transfer_for(row, ACCOUNT)["amount"] == 2.68, "kaufmännisch gerundet, nicht binär (round(2.675, 2) == 2.67)"
    assert payment_qr.transfer_for({**row, "remaining": 0.005}, ACCOUNT)["amount"] == 0.01


async def own_core_invoice(flow, fake, invoice_id, **fields):
    max_ = await flow.add_user(role="player", name=f"max{invoice_id}")
    soc = fake.add_thirdparty(f"Max {invoice_id}", f"max{invoice_id}@lionsquad-test.at")
    row = core_invoice(fake, invoice_id, soc["id"], ref=f"FA2611-{invoice_id:04d}", **{k: v for k, v in fields.items() if k in ("total", "remaining")})
    row.update({k: v for k, v in fields.items() if k not in ("total", "remaining")})
    await flow.db.billing_orders.insert_one(order(f"o{invoice_id}", max_["id"], invoice_id, registration_id=f"r{invoice_id}"))
    flow.act_as(max_)
    return (await flow.get("/api/account/invoices")).json()["invoices"][0]


@pytest.mark.asyncio
@pytest.mark.parametrize("fk_account, expected", [(2, False), ("2", False), (1, True), ("1", True), (None, True), ("", True), (0, True)])
async def test_core_invoice_with_its_own_account(flow, fake, fk_account, expected):
    await with_account(flow)
    row = await own_core_invoice(flow, fake, 701, total=40.0, fk_account=fk_account)
    assert ("transfer" in row) is expected
    assert "bank_account_id" not in row and "fk_account" not in row, "die Kontonummer des Belegs bleibt am Server"


@pytest.mark.asyncio
async def test_core_invoice_partly_paid_transfers_the_rest(flow, fake):
    await with_account(flow)
    row = await own_core_invoice(flow, fake, 702, total=40.0, remaining=15.0)
    assert row["total"] == 40.0 and row["transfer"]["amount"] == 15.0


@pytest.mark.asyncio
async def test_unauthorized_account_read_counts_as_missing_right_and_is_cached(flow, fake):
    await with_account(flow)
    fake.bank_unauthorized = True
    await linked_person(flow, fake, "paula", 12)
    fake.add_invoice(12, invoice(42, status="open", total=60))
    data = (await flow.get("/api/account/invoices")).json()
    assert data["available"] is True and data["payment_qr"] is False
    await flow.get("/api/account/invoices")
    assert sum(1 for path, _ in fake.calls if path == "/bankaccounts/1") == 1, "zwischengespeichert wie „kein Recht“"
    flow.act_as(await treasurer(flow))
    state = (await flow.get("/api/admin/finance/invoice-options")).json()["payment_qr"]
    assert state["reason"] == "forbidden" and "Bankkonten einsehen" in state["reason_text"]


@pytest.mark.asyncio
async def test_account_read_does_not_retry_and_a_failure_is_cached_briefly(flow, fake, monkeypatch):
    await with_account(flow)
    await linked_person(flow, fake, "paula", 12)
    fake.add_invoice(12, invoice(42, status="open", total=60))
    fake.fail_with, fake.fail_paths = 503, {"/bankaccounts/1"}
    first = (await flow.get("/api/account/invoices")).json()
    assert first["available"] is True and first["payment_qr"] is False, "die Liste steht trotzdem"
    assert sum(1 for path, _ in fake.calls if path == "/bankaccounts/1") == 1, "keine Wiederholung"
    await flow.get("/api/account/invoices")
    assert sum(1 for path, _ in fake.calls if path == "/bankaccounts/1") == 1, "Fehler kurz zwischengespeichert"
    now = payment_qr.time.monotonic()
    monkeypatch.setattr(payment_qr.time, "monotonic", lambda: now + payment_qr.FAILURE_CACHE_SECONDS + 1)
    fake.fail_with = None
    assert (await flow.get("/api/account/invoices")).json()["payment_qr"] is True, "danach wird neu gefragt"


@pytest.mark.asyncio
async def test_account_read_uses_a_short_timeout_without_retries(monkeypatch):
    seen = {}

    async def fake_request(self, method, path, **kwargs):
        seen.update(path=path, **kwargs)
        return {"id": 1}

    monkeypatch.setattr(dolibarr_client.DolibarrClient, "_request", fake_request)
    client = dolibarr_client.DolibarrClient.__new__(dolibarr_client.DolibarrClient)
    await client.bank_account(1)
    assert seen["path"] == "/bankaccounts/1" and seen["retries"] == 0 and seen["timeout"] <= 5


@pytest.mark.asyncio
async def test_new_account_applies_at_once(flow, fake):
    await with_account(flow)
    fake.bank_accounts.append({"id": 2, "ref": "SPAR", "label": "Sparkonto", "owner_name": "THE LION SQUAD Test", "iban": "DE89370400440532013000",
                               "bic": "", "currency_code": "EUR", "clos": "0"})
    paula = await linked_person(flow, fake, "paula", 12)
    fake.add_invoice(12, invoice(42, status="open", total=60))
    assert (await flow.get("/api/account/invoices")).json()["invoices"][0]["transfer"]["iban"] == IBAN
    flow.act_as(await treasurer(flow))
    assert (await flow.put("/api/admin/finance/invoice-details", json={"invoice_bank_account_id": 2})).status_code == 200
    flow.act_as(paula)
    assert (await flow.get("/api/account/invoices")).json()["invoices"][0]["transfer"]["iban"] == "DE89370400440532013000", "nicht erst nach zehn Minuten"