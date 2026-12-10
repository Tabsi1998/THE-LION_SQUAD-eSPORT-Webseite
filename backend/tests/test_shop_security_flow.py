"""Shop-Sicherheitsprüfung (#1729): Bedrohungsmodell und Missbrauchsschutz.

Das Bedrohungsmodell steht in ``docs/SHOP.md`` (Abschnitt „Bedrohungsmodell“). Jede Bedrohung nennt dort ihre
Nachweise als ``datei.py::test_name``. Der erste Test hier hält die Liste ehrlich: Jeder genannte Test muss es geben,
und jede Bedrohung braucht mindestens einen. Die übrigen Tests decken ab, was vorher noch fehlte: die Drosselung der
Vorschauen, der Testdateien und des Webhooks, unpassende Zeichen im Gamertag und CSRF auf Shop-Routen.

Alle Namen sind erfunden.
"""
import ast
import pathlib
import re
import sys
from types import SimpleNamespace

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from test_shop_admin_flow import people  # noqa: E402

TESTS = pathlib.Path(__file__).resolve().parent
SHOP_DOC = TESTS.parents[1] / "docs" / "SHOP.md"
SECTION = "## Bedrohungsmodell (#1729)"
THREATS = ("Preismanipulation", "Rollenanhebung", "Fremde Bestellungen", "Gamertag-Missbrauch", "Webhook-Fälschung",
           "Doppelbestellung", "Abfluss von Adressen", "Formeln im CSV-Export", "Statusmissbrauch", "Druckdateien", "Überlastung", "Geheimnisse", "CSRF")
EVIDENCE = re.compile(r"`(test_[a-z0-9_]+\.py)::(test_[a-z0-9_]+)`")


@pytest_asyncio.fixture
async def flow():
    from services import shop_schema

    instance, shutdown = make_flow()
    try:
        await shop_schema.apply(instance.db)
        yield instance
    finally:
        await shutdown()


# ---------------------------------------------------------------- Bedrohungsmodell


def threat_rows() -> dict[str, list[tuple[str, str]]]:
    text = SHOP_DOC.read_text(encoding="utf-8")
    assert SECTION in text, "docs/SHOP.md braucht den Abschnitt zum Bedrohungsmodell"
    section = text.split(SECTION, 1)[1].split("\n## ", 1)[0]
    rows: dict[str, list[tuple[str, str]]] = {}
    for line in section.splitlines():
        if not line.startswith("| **"):
            continue
        name = line.split("**")[1]
        rows[name] = EVIDENCE.findall(line)
    return rows


def defined_tests(path: pathlib.Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    return {node.name for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")}


def test_every_threat_names_tests_that_exist():
    rows = threat_rows()
    assert set(rows) == set(THREATS), f"Bedrohungen im Modell: {sorted(rows)}"
    missing = []
    for threat, evidence in rows.items():
        assert evidence, f"{threat}: kein Nachweis genannt"
        for filename, test in evidence:
            path = TESTS / filename
            if not path.exists() or test not in defined_tests(path):
                missing.append(f"{threat}: {filename}::{test}")
    assert not missing, "Nachweise ohne Test: " + ", ".join(missing)


# ---------------------------------------------------------------- Überlastung


@pytest.mark.asyncio
async def test_the_print_preview_is_rate_limited_per_account(flow, monkeypatch, still_rate_limit_clock):
    """Die PNG-Vorschau einer Fläche rechnet Bilder - je Konto gedrosselt wie die Vorschau des Aufbaus."""
    monkeypatch.setenv("SHOP_LAYOUT_PREVIEW_LIMIT", "3")
    who = await people(flow)
    flow.act_as(who["finanzen"])
    params = {"placement": "front", "color": "Black"}
    for _ in range(3):
        answer = await flow.get("/api/admin/shop/products/gibt-es-nicht/preview", params=params)
        assert answer.status_code == 404, answer.text
    limited = await flow.get("/api/admin/shop/products/gibt-es-nicht/preview", params=params)
    assert limited.status_code == 429 and "Zu viele Vorschau-Anfragen" in limited.json()["detail"]
    flow.act_as(who["club-admin"])
    assert (await flow.get("/api/admin/shop/products/gibt-es-nicht/preview", params=params)).status_code == 404


@pytest.mark.asyncio
async def test_the_gamertag_preview_and_test_files_are_rate_limited_per_account(
        flow, monkeypatch, still_rate_limit_clock):
    """Vorschau und Testdatei rendern den Namen - je Konto gedrosselt, jede mit eigenem Zähler."""
    from routes import shop_gamertag_routes

    monkeypatch.setenv("SHOP_LAYOUT_PREVIEW_LIMIT", "2")
    monkeypatch.setattr(shop_gamertag_routes, "TEST_FILE_LIMIT", 2)
    who = await people(flow)
    flow.act_as(who["finanzen"])
    body = {"text": "!"}  # ungültig: die Absage kostet nichts, gezählt wird trotzdem
    for _ in range(2):
        assert (await flow.post("/api/admin/shop/gamertag/preview", json=body)).status_code == 400
    assert (await flow.post("/api/admin/shop/gamertag/preview", json=body)).status_code == 429
    for _ in range(2):
        assert (await flow.post("/api/admin/shop/gamertag/test-files", json=body)).status_code == 400
    limited = await flow.post("/api/admin/shop/gamertag/test-files", json=body)
    assert limited.status_code == 429 and "Zu viele Testdateien" in limited.json()["detail"]
    flow.act_as(who["club-admin"])
    assert (await flow.post("/api/admin/shop/gamertag/preview", json=body)).status_code == 400, "je Konto"


@pytest.mark.asyncio
async def test_the_price_estimate_is_rate_limited_per_account(flow, still_rate_limit_clock):
    """Jede Schätzung sind mehrere Aufrufe bei Printful - je Konto höchstens 10 in der Minute, das 11. Mal 429."""
    who = await people(flow)
    flow.act_as(who["finanzen"])
    for _ in range(10):
        answer = await flow.post("/api/admin/shop/products/gibt-es-nicht/prices/estimate", json={})
        assert answer.status_code != 429, answer.text
    limited = await flow.post("/api/admin/shop/products/gibt-es-nicht/prices/estimate", json={})
    assert limited.status_code == 429 and "Zu viele Schätzungen" in limited.json()["detail"]
    flow.act_as(who["club-admin"])
    other = await flow.post("/api/admin/shop/products/gibt-es-nicht/prices/estimate", json={})
    assert other.status_code != 429, "je Konto"


@pytest.mark.asyncio
async def test_the_webhook_is_rate_limited_per_address_before_anything_is_read(
        flow, monkeypatch, still_rate_limit_clock):
    """Auch ohne Geheimnis und ohne Signatur zählt jede Zustellung - eine Flut erreicht die Prüfung nicht."""
    from routes import shop_webhook_routes

    monkeypatch.setattr(shop_webhook_routes, "RATE_LIMIT", 2)
    flow.act_as(None)
    for _ in range(2):
        closed = await flow.post("/api/shop/printful/webhook", content=b"{}",
                                 headers={"content-type": "application/json"})
        assert closed.status_code == 503
    limited = await flow.post("/api/shop/printful/webhook", content=b"{}", headers={"content-type": "application/json"})
    assert limited.status_code == 429


# ---------------------------------------------------------------- Gamertag-Missbrauch


@pytest.mark.parametrize("gamertag", ["<b>x</b>", "a\x00b", "a\u200bb", "a\u202eb", "x" * 25, "a", "Name;--", "{{x}}",
                                      "https://x"])
def test_a_gamertag_with_markup_control_characters_or_wrong_length_is_refused(gamertag):
    from services.shop_common import ShopError
    from services.shop_orders import _lines

    with pytest.raises(ShopError):
        _lines([{"variant_id": "v1", "quantity": 1, "gamertag": gamertag}])


def test_line_breaks_in_a_gamertag_become_one_space():
    from services.shop_orders import _lines

    assert _lines([{"variant_id": "v1", "quantity": 1, "gamertag": " Leo\n\tWolf "}])[0]["gamertag"] == "Leo Wolf"


# ---------------------------------------------------------------- CSRF


def fake_request(method: str, path: str, *, cookies: dict, headers: dict | None = None):
    return SimpleNamespace(method=method, url=SimpleNamespace(path=path), cookies=cookies, headers=headers or {})


def test_shop_writes_from_a_browser_session_need_the_csrf_token():
    """Keine Shop-Route ist von CSRF ausgenommen; mit Sitzungs-Cookie, aber ohne Token lehnt die Prüfung ab."""
    from services.csrf import CSRF_EXEMPT_PATHS, csrf_rejection_detail

    assert not [path for path in CSRF_EXEMPT_PATHS if "shop" in path]
    session = {"access_token": "t", "csrf_token": "c"}
    for path in ("/api/admin/shop/config", "/api/admin/shop/gamertag/test-files"):
        assert csrf_rejection_detail(fake_request("POST", path, cookies=session), [], CSRF_EXEMPT_PATHS)
        assert csrf_rejection_detail(fake_request("POST", path, cookies=session, headers={"x-csrf-token": "c"}),
                                     [], CSRF_EXEMPT_PATHS) is None
    cross = fake_request("POST", "/api/shop/printful/webhook", cookies={}, headers={"sec-fetch-site": "cross-site"})
    assert csrf_rejection_detail(cross, [], CSRF_EXEMPT_PATHS), "ein Browser von fremder Seite kommt nicht durch"
