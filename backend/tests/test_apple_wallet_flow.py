"""Mitgliedskarte in Apple Wallet (#3243, Stufe 1): ohne Einrichtung kein Knopf; mit Einrichtung eine signierte
``.pkpass``-Datei ohne Foto, E-Mail und Barcode, und nach Austritt oder Sperre gibt es keinen Pass mehr.

Das Pass-Zertifikat ist ein Testzertifikat, ausgestellt von einer Test-Stelle mit dem Namen des Apple-WWDR G4 - kein
echtes Zertifikat, kein Aufruf nach außen."""
import base64
import hashlib
import io
import json
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from cryptography.hazmat.primitives.serialization import pkcs7
from cryptography.x509.oid import NameOID

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import apple_wallet  # noqa: E402

PASS_TYPE = "pass.at.lionsquad.test"
TEAM = "TEST123456"


def _issue(subject_key, subject, issuer_key, issuer, *, ca=False, days=365, start=None):
    start = start or datetime.now(timezone.utc) - timedelta(days=1)
    builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(subject_key.public_key())
               .serial_number(x509.random_serial_number()).not_valid_before(start).not_valid_after(start + timedelta(days=days)))
    if ca:
        builder = builder.add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
    return builder.sign(issuer_key, hashes.SHA256())


@pytest.fixture(scope="module")
def ca():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = apple_wallet._wwdr().subject   # gleicher Name, eigener Schlüssel
    return key, name, _issue(key, name, key, name, ca=True)


def _bundle(ca, uid=PASS_TYPE, *, days=365, start=None, other_key=False, ed=False):
    ca_key, ca_name, _ = ca
    key = ed25519.Ed25519PrivateKey.generate() if ed else rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.USER_ID, uid), x509.NameAttribute(NameOID.COMMON_NAME, f"Pass Type ID: {uid}")])
    cert = _issue(key, subject, ca_key, ca_name, days=days, start=start)
    if other_key:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return base64.b64encode(pem).decode()


@pytest.fixture
def configured(monkeypatch, ca):
    monkeypatch.setenv("APPLE_WALLET_PASS_TYPE_ID", PASS_TYPE)
    monkeypatch.setenv("APPLE_WALLET_TEAM_ID", TEAM)
    monkeypatch.setenv("APPLE_WALLET_CERTIFICATE", _bundle(ca))
    monkeypatch.delenv("OUTBOUND_DISABLED", raising=False)
    monkeypatch.delenv("STAGING_MODE", raising=False)


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def member(flow, name="paula"):
    user = await flow.add_user(role="player", name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"display_name": "Paula B.", "is_active": True,
                                                                  "email": f"{name}@example.test"}})
    user["display_name"] = "Paula B."
    await flow.db.memberships.insert_one({"id": f"m-{name}", "user_id": user["id"], "member_status": "active",
                                          "membership_type": "ordinary", "member_number": f"TLS-{name}",
                                          "member_since": "2024-03-01", "dolibarr": {"paid_until": "2027-03-31"}})
    return user


def _open(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


@pytest.mark.asyncio
async def test_without_setup_there_is_no_button_and_no_pass(flow, monkeypatch):
    for name in ("APPLE_WALLET_PASS_TYPE_ID", "APPLE_WALLET_TEAM_ID", "APPLE_WALLET_CERTIFICATE"):
        monkeypatch.delenv(name, raising=False)
    paula = await member(flow)
    flow.act_as(paula)
    card = (await flow.get("/api/account/member-card")).json()
    assert card["status"] == "valid" and card["apple_wallet"] is False
    assert (await flow.get("/api/account/member-card/apple-wallet")).status_code == 404


def test_setup_needs_a_matching_valid_certificate(monkeypatch, ca, configured):
    assert apple_wallet.enabled()
    monkeypatch.setenv("OUTBOUND_DISABLED", "true")
    assert not apple_wallet.enabled(), "im Abnahme-Stand bleibt Apple Wallet aus"
    monkeypatch.delenv("OUTBOUND_DISABLED")
    for name, value in (("APPLE_WALLET_PASS_TYPE_ID", "at.lionsquad.test"), ("APPLE_WALLET_TEAM_ID", "kurz")):
        monkeypatch.setenv(name, value)
        assert not apple_wallet.enabled(), name
        monkeypatch.setenv(name, PASS_TYPE if "PASS" in name else TEAM)
    assert apple_wallet.enabled()
    bad = {
        "fremde Pass Type ID": _bundle(ca, uid="pass.at.anderer.test"),
        "abgelaufen": _bundle(ca, days=30, start=datetime.now(timezone.utc) - timedelta(days=400)),
        "Schlüssel passt nicht": _bundle(ca, other_key=True),
        "kein PEM": base64.b64encode(b"kein zertifikat").decode(),
        "kein base64": "%%%",
        "Ed25519 statt RSA oder EC": _bundle(ca, ed=True),
    }
    for reason, value in bad.items():
        monkeypatch.setenv("APPLE_WALLET_CERTIFICATE", value)
        assert not apple_wallet.enabled(), reason
    other_ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Fremde Stelle")])
    monkeypatch.setenv("APPLE_WALLET_CERTIFICATE", _bundle((other_ca_key, other_name, None)))
    assert not apple_wallet.enabled(), "nicht vom WWDR ausgestellt"
    monkeypatch.setenv("APPLE_WALLET_CERTIFICATE", base64.b64decode(_bundle(ca)).decode())
    assert apple_wallet.enabled(), "PEM direkt geht auch"


def test_a_broken_setup_is_logged_once_not_on_every_call(monkeypatch, configured, caplog):
    apple_wallet._warn_once.cache_clear()
    monkeypatch.setenv("APPLE_WALLET_CERTIFICATE", "%%%")
    with caplog.at_level("WARNING", logger="services.apple_wallet"):
        for _ in range(5):
            assert not apple_wallet.enabled()
    assert [r.getMessage() for r in caplog.records].count(
        "[apple_wallet] APPLE_WALLET_CERTIFICATE ist weder PEM noch base64. Apple Wallet bleibt aus.") == 1


def test_the_pass_shows_the_card_without_photo_email_or_code():
    card = {"status": "valid", "club_name": "THE LION SQUAD - eSPORTS", "base_url": "https://lionsquad.example", "name": "Paula B.",
            "member_number": "TLS-7", "type_label": "Ordentliches Mitglied", "valid_until": "2027-03-31", "accent_color": "#FFD700"}
    body = apple_wallet.pass_json(PASS_TYPE, TEAM, "m-abc", card)
    assert body["passTypeIdentifier"] == PASS_TYPE and body["teamIdentifier"] == TEAM and body["serialNumber"] == "m-abc"
    fields = {f["label"]: f["value"] for group in ("headerFields", "secondaryFields", "auxiliaryFields") for f in body["storeCard"][group]}
    assert fields == {"Nummer": "TLS-7", "Mitglied": "Paula B.", "Gültig bis": "31.03.2027", "Art": "Ordentliches Mitglied"}
    assert body["storeCard"]["backFields"][0]["value"] == "https://lionsquad.example/einstellungen/mitgliedschaft#mitgliedskarte"
    for absent in ("barcode", "barcodes", "webServiceURL", "authenticationToken", "nfc"):
        assert absent not in body, absent
    assert "expirationDate" not in body, "„bezahlt bis“ ist kein Austritt - der Pass läuft damit nicht ab"
    assert body["backgroundColor"] == "rgb(10, 10, 10)" and body["labelColor"] == "rgb(255, 215, 0)"
    assert body["sharingProhibited"] is True
    leaving = apple_wallet.pass_json(PASS_TYPE, TEAM, "u-1", {**card, "membership_ends": "2027-03-31"})
    assert leaving["expirationDate"] == "2027-03-31T23:59:59+02:00", "Ende des Wiener Austrittstages"
    open_ended = apple_wallet.pass_json(PASS_TYPE, TEAM, "u-1", {**card, "valid_until": None})
    assert "expirationDate" not in open_ended and open_ended["storeCard"]["secondaryFields"][1]["value"] == "unbefristet"
    winter = apple_wallet.pass_json(PASS_TYPE, TEAM, "u-1", {**card, "membership_ends": "2027-01-15"})
    assert winter["expirationDate"].endswith("+01:00")


@pytest.mark.asyncio
async def test_a_due_fee_keeps_the_pass_valid_and_only_leaving_sets_an_end(flow, configured):
    """Bezahlt bis gestern, Beitrag noch offen: die Karte gilt, also läuft auch der Pass nicht ab (wie Google Wallet)."""
    from services.member_card import card_details

    paula = await member(flow)
    await flow.db.memberships.update_one({"user_id": paula["id"]}, {"$set": {"dolibarr": {"paid_until": "2026-01-01"}}})
    assert (await card_details(paula, flow.db))["status"] == "valid"
    result = await apple_wallet.pkpass_for(paula, flow.db)
    assert result["status"] == "ok"
    body = json.loads(_open(result["data"])["pass.json"])
    assert "expirationDate" not in body, "ein fälliger Beitrag macht den Pass nicht abgelaufen"

    await flow.db.memberships.update_one({"user_id": paula["id"]}, {"$set": {
        "dolibarr": {"paid_until": "2026-01-01", "membership_ends": "2099-06-30"}}})
    body = json.loads(_open((await apple_wallet.pkpass_for(paula, flow.db))["data"])["pass.json"])
    assert body["expirationDate"] == "2099-06-30T23:59:59+02:00", "ein eingetragener Austritt endet den Pass"


@pytest.mark.asyncio
async def test_the_route_delivers_a_signed_pass_and_none_after_leaving(flow, configured, tmp_path):
    paula = await member(flow)
    flow.act_as(paula)
    assert (await flow.get("/api/account/member-card")).json()["apple_wallet"] is True
    response = await flow.get("/api/account/member-card/apple-wallet")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/vnd.apple.pkpass"
    assert response.headers["cache-control"] == "no-store"
    assert "mitgliedskarte.pkpass" in response.headers["content-disposition"]

    files = _open(response.content)
    assert set(files) == {"pass.json", "manifest.json", "signature", *apple_wallet.IMAGES}
    manifest = json.loads(files["manifest.json"])
    assert set(manifest) == set(files) - {"manifest.json", "signature"}
    for name, digest in manifest.items():
        assert hashlib.sha1(files[name]).hexdigest() == digest, name  # nosec B324 - PassKit verlangt SHA-1
    body = json.loads(files["pass.json"])
    assert body["storeCard"]["headerFields"][0]["value"] == "TLS-paula"
    assert "paula@example.test" not in files["pass.json"].decode()
    assert paula["id"] not in files["pass.json"].decode(), "die Kennung des Kontos steht nicht im Pass"
    stored = await flow.db.users.find_one({"id": paula["id"]}, {"_id": 0, "apple_wallet_serial": 1})
    assert body["serialNumber"] == stored["apple_wallet_serial"]
    assert re.fullmatch(r"m-[0-9a-f]{32}", body["serialNumber"]), "zufällig, ohne Bezug zum Konto"
    reloaded = await flow.get("/api/account/member-card/apple-wallet")
    reloaded_serial = json.loads(_open(reloaded.content)["pass.json"])["serialNumber"]
    assert reloaded_serial == body["serialNumber"], "ein neu geladener Pass ersetzt den alten"

    certs = pkcs7.load_der_pkcs7_certificates(files["signature"])
    assert apple_wallet._wwdr() in certs, "das Zwischenzertifikat steckt in der Signatur"
    assert any(apple_wallet._uid(cert) == PASS_TYPE for cert in certs)
    if shutil.which("openssl"):
        (tmp_path / "manifest.json").write_bytes(files["manifest.json"])
        (tmp_path / "signature").write_bytes(files["signature"])
        check = subprocess.run(["openssl", "smime", "-verify", "-binary", "-inform", "DER", "-noverify",  # nosec B603 B607
                                "-in", str(tmp_path / "signature"), "-content", str(tmp_path / "manifest.json"),
                                "-out", "/dev/null"], capture_output=True, text=True, check=False)
        assert check.returncode == 0, check.stderr
        tampered = tmp_path / "manifest.json"
        tampered.write_bytes(files["manifest.json"].replace(b"pass.json", b"pass.jsox"))
        again = subprocess.run(["openssl", "smime", "-verify", "-binary", "-inform", "DER", "-noverify",  # nosec B603 B607
                                "-in", str(tmp_path / "signature"), "-content", str(tampered), "-out", "/dev/null"],
                               capture_output=True, text=True, check=False)
        assert again.returncode != 0, "eine geänderte Datei bricht die Signatur"

    await flow.db.memberships.update_one({"user_id": paula["id"]}, {"$set": {"member_status": "former"}})
    assert (await flow.get("/api/account/member-card/apple-wallet")).status_code == 409, "nach Austritt kein Pass mehr"


@pytest.mark.asyncio
async def test_banned_guests_and_strangers_get_no_pass(flow, configured):
    paula = await member(flow)
    await flow.db.users.update_one({"id": paula["id"]}, {"$set": {"is_banned": True}})
    # Die Anmeldung lehnt beide Konten schon ab; der Dienst prüft es trotzdem selbst - hier direkt aufgerufen.
    assert (await apple_wallet.pkpass_for(paula, flow.db)) == {"status": "none"}, "gesperrt: kein Pass"
    await flow.db.users.update_one({"id": paula["id"]}, {"$set": {"is_banned": False, "is_active": False}})
    assert (await apple_wallet.pkpass_for(paula, flow.db)) == {"status": "none"}, "deaktiviert: kein Pass"
    await flow.db.users.update_one({"id": paula["id"]}, {"$set": {"is_active": True}})
    assert (await apple_wallet.pkpass_for(paula, flow.db))["status"] == "ok", "wieder frei: Pass"
    gast = await flow.add_user(role="player", name="gast")
    flow.act_as(gast)
    assert (await flow.get("/api/account/member-card/apple-wallet")).status_code == 409
    flow.act_as(None)
    assert (await flow.get("/api/account/member-card/apple-wallet")).status_code == 401


def test_the_wallet_images_are_in_apples_sizes():
    from PIL import Image

    sizes = {"icon": (29, 29), "logo": (50, 50), "strip": (375, 123)}
    for name in apple_wallet.IMAGES:
        base, _, rest = name.partition("@")
        scale = int(rest[0]) if rest else 1
        width, height = sizes[base.removesuffix(".png")]
        with Image.open(apple_wallet.ASSETS / name) as image:
            assert image.size == (width * scale, height * scale), name
