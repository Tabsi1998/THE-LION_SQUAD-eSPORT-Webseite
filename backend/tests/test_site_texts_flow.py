"""Rechtstexte an einem Ort (#545): Datenschutz, Impressum und Nutzungsbedingungen kommen als Abschnitte vom
Backend, die Crawler-Vorschau liefert denselben vollständigen Text, die Startseite erklärt sich ohne
JavaScript - und die Datenschutzerklärung nennt jede eingerichtete Verbindung von selbst, bei Google mit
dem verlangten Hinweis auf die API Services User Data Policy."""
import pathlib
import re
import sys
from urllib.parse import urlparse

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import site_texts  # noqa: E402
from services.secret_store import encrypt_secret  # noqa: E402

BRANDING = {
    "id": "branding", "club_name": "THE LION SQUAD", "legal_name": "Testverein Löwen", "contact_email": "office@lionsquad-test.at",
    "privacy_contact_email": "dsgvo@lionsquad-test.at", "street_address": "Teststraße 1", "postal_code": "6410", "city": "Testdorf", "country": "Österreich",
    "representative_name": "Otto Obmann", "representative_role": "Obmann", "zvr_number": "123456789", "hosting_provider": "Eigenhosting", "hosting_country": "Österreich",
    "privacy_extra": "Extra <script>alert(1)</script> Hinweis", "play_store_url": "https://play.google.com/store/apps/details?id=at.lionsquad",
}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def blocks(doc: dict, section_id: str) -> list[dict]:
    return next(sec for sec in doc["sections"] if sec["id"] == section_id)["blocks"]


def block(doc: dict, testid: str) -> dict:
    return next(b for sec in doc["sections"] for b in sec["blocks"] if b.get("testid") == testid)


@pytest.mark.asyncio
async def test_without_services_the_privacy_page_says_so_and_the_imprint_shows_the_public_values(flow):
    await flow.db.settings.replace_one({"id": "branding"}, BRANDING, upsert=True)
    privacy = (await flow.get("/api/settings/public/legal/privacy")).json()
    ids = [sec["id"] for sec in privacy["sections"]]
    assert "account-deletion" in ids and "google" not in ids and "discord" not in ids and "dolibarr" not in ids
    assert block(privacy, "privacy-no-google-login")
    # Mindestalter (#1698): Konto ab 14 nach österreichischem Recht, Vereinsmitglied ab 18 mit Prüfung beim Antrag.
    age = block(privacy, "privacy-age")["text"]
    assert "ab 14 Jahren" in age and "Art. 8 DSGVO" in age and "ab 18 Jahren" in age and "Geburtsdatum" in age
    assert "keinen Statistik- oder Tracking-Dienst" in block(privacy, "privacy-analytics")["text"]
    # Klicks auf Sponsor-Logos (#1955): nur Tagessummen, ohne IP, Cookie und Kennung, DNT/GPC zählt nicht.
    sponsor_clicks = block(privacy, "privacy-sponsor-clicks")["text"]
    assert "In beiden Zählungen speichern wir keine IP-Adresse, kein Cookie und keine Kennung." in sponsor_clicks
    assert "wie oft ein Sponsor-Logo ins Bild kam" in sponsor_clicks
    # Seit App- und QR-Quelle (#1955) nennt der Text beide Wege.
    assert "in der LionsAPP" in sponsor_clicks and "QR-Codes" in sponsor_clicks
    # Ehrlich (TAB-532): der Abruf läuft über unseren Server - kein Versprechen, es gäbe gar keine Rückschlüsse.
    assert "technischen Server-Protokollen" in sponsor_clicks and "Rückschlüsse" not in sponsor_clicks
    assert "Global Privacy Control" in sponsor_clicks and "Art. 6 Abs. 1 lit. f" in sponsor_clicks
    assert "kein E-Mail-Versand" in block(privacy, "privacy-email")["text"]
    assert "Crashlytics" in block(privacy, "privacy-app")["text"]
    # Zähler hinter den Erfolgen (#678): was gezählt wird, dass es nicht öffentlich ist und mit dem Konto verschwindet.
    counted = block(privacy, "privacy-achievement-counters")["text"]
    assert "Fundstücke der Jahreszeiten" in counted and "nicht öffentlich" in counted and "Datenexport" in counted and "gelöscht" in counted
    assert "Zählerstände hinter den Erfolgen" in blocks(privacy, "account-deletion")[1]["text"]
    # Der Weg nennt den Knopf so, wie er auf der Seite heißt (#1238).
    assert "„Konto löschen“" in blocks(privacy, "account-deletion")[0]["text"]
    assert any("eigener Infrastruktur des Vereins" in item for item in block(privacy, "privacy-recipients")["items"])
    # Steam braucht keine App - es ist die einzige Plattform, die ohne Einrichtung verknüpfbar ist.
    # Steam, Lichess, Mastodon und Bluesky brauchen keine App - die vier sind ohne Einrichtung verknüpfbar.
    assert block(privacy, "privacy-platform-list")["items"] == [
        "Steam: SteamID64 und, falls ein Steam-API-Schlüssel hinterlegt ist, der Anzeigename – Betreiber: Valve Corporation, USA",
        "Lichess: Lichess-Nutzername – Betreiber: lichess.org (Verein, Frankreich)",
        "Mastodon: Mastodon-Kennung, Nutzername und Instanz – Betreiber: die gewählte Instanz (dezentral, Betreiber je Instanz)",
        "Bluesky: DID und Handle – Betreiber: Bluesky Social PBC, USA (oder der eigene PDS)",
    ]
    rows = dict((label, value) for label, value in blocks(privacy, "controller")[0]["rows"])
    assert rows["Verantwortlicher"] == "Testverein Löwen" and rows["Adresse"] == ["Teststraße 1", "6410 Testdorf", "Österreich"]
    assert rows["Datenschutz"] == "[dsgvo@lionsquad-test.at](mailto:dsgvo@lionsquad-test.at)"

    imprint = (await flow.get("/api/settings/public/legal/imprint")).json()
    operator = dict((label, value) for label, value in blocks(imprint, "operator")[0]["rows"])
    assert operator["Verein"] == "Testverein Löwen" and operator["ZVR-Zahl"] == "123456789"
    representation = dict((label, value) for label, value in blocks(imprint, "representation")[0]["rows"])
    assert representation["Vertretungsbefugt"] == "Otto Obmann" and representation["Inhaltlich verantwortlich"] == "Otto Obmann"
    terms = (await flow.get("/api/settings/public/legal/terms")).json()
    assert terms["title"] == "Nutzungsbedingungen" and "Testverein Löwen" in terms["intro"]
    assert (await flow.get("/api/settings/public/legal/nope")).status_code == 404


@pytest.mark.asyncio
async def test_configured_services_appear_with_googles_limited_use_notice_and_the_crawler_gets_the_full_text(flow):
    await flow.db.settings.replace_one({"id": "branding"}, {
        **BRANDING, "youtube_client_id": "yt-id", "youtube_client_secret": encrypt_secret("yt-secret"),
        "discord_client_id": "d-id", "discord_client_secret": encrypt_secret("d-secret"),
    }, upsert=True)
    await flow.db.settings.update_one({"id": "auth"}, {"$set": {"google_login_enabled": True, "google_client_id": "abc.apps.googleusercontent.com"}}, upsert=True)
    await flow.db.settings.update_one({"id": "email"}, {"$set": {"provider": "resend", "resend_api_key": encrypt_secret("re_x")}}, upsert=True)
    await flow.db.settings.update_one({"id": "discord"}, {"$set": {"channels": {"community": "100000000000000001"}, "bot_enabled": True}}, upsert=True)

    privacy = (await flow.get("/api/settings/public/legal/privacy")).json()
    assert "Mit Google anmelden" in block(privacy, "privacy-google-login")["text"]
    assert "youtube.readonly" in block(privacy, "privacy-youtube")["text"]
    limited = block(privacy, "privacy-google-limited-use")["text"]
    assert "Limited-Use" in limited and site_texts.GOOGLE_USER_DATA_POLICY in limited and "Testverein Löwen" in limited
    platforms = block(privacy, "privacy-platform-list")["items"]
    assert any(item.startswith("Discord:") and "Discord Inc." in item for item in platforms)
    assert any(item.startswith("YouTube:") and "Google Ireland" in item for item in platforms)
    assert "Discord, Steam, YouTube, Lichess, Mastodon, Bluesky" in block(privacy, "privacy-platform-links")["text"]
    recipients = block(privacy, "privacy-recipients")["items"]
    assert any("Resend, Inc." in item for item in recipients) and any("Verknüpfung YouTube: Google Ireland Ltd." in item for item in recipients)
    assert block(privacy, "privacy-discord-bot") and block(privacy, "privacy-discord-channels")
    assert blocks(privacy, "extra")[0] == {"type": "text", "text": "Extra <script>alert(1)</script> Hinweis"}

    # Die Crawler-Vorschau: derselbe Text als HTML, Vereinstext escaped, Anker für Google Play bleibt.
    html = (await flow.get("/api/seo/preview", params={"path": "/privacy"})).text
    assert "<h2>Google-Nutzerdaten</h2>" in html and "Limited-Use-Anforderungen" in html
    assert '<section id="account-deletion">' in html and '<a href="/mein-bereich/datenschutz?tab=loeschung">' in html
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<strong>Passkey</strong>" in html
    assert html.count("<h2>") >= 20

    home = (await flow.get("/api/seo/preview", params={"path": "/"})).text
    assert "ohne Konto und ohne Anmeldung erreichbar" in home and "<h1>THE LION SQUAD</h1>" in home
    assert '<a href="/privacy">Datenschutzerklärung</a>' in home and '<a href="/terms">Nutzungsbedingungen</a>' in home
    # Ein Link, dessen Adresse wirklich zu Google Play führt - nicht nur irgendwo der Name im Text (#1408).
    assert any(urlparse(href).hostname == "play.google.com" for href in re.findall(r'href="([^"]*)"', home))

    imprint_html = (await flow.get("/api/seo/preview", params={"path": "/imprint"})).text
    assert "<dt>ZVR-Zahl</dt><dd>123456789</dd>" in imprint_html and "Teststraße 1<br />6410 Testdorf" in imprint_html


@pytest.mark.asyncio
async def test_privacy_explains_google_wallet_only_when_it_is_set_up(flow, monkeypatch):
    """Google Wallet (#2692): der Abschnitt und der Empfänger stehen nur drin, wenn der Server es eingerichtet hat."""
    from services import google_wallet

    await flow.db.settings.replace_one({"id": "branding"}, BRANDING, upsert=True)
    monkeypatch.setattr(google_wallet, "enabled", lambda: False)
    privacy = (await flow.get("/api/settings/public/legal/privacy")).json()
    assert "google-wallet" not in [sec["id"] for sec in privacy["sections"]]
    assert not any("Google Wallet" in item for item in block(privacy, "privacy-recipients")["items"])

    monkeypatch.setattr(google_wallet, "enabled", lambda: True)
    privacy = (await flow.get("/api/settings/public/legal/privacy")).json()
    text = block(privacy, "privacy-google-wallet")["text"]
    assert "Zu Google Wallet hinzufügen" in text and "Nur dann" in text and "Google Ireland Ltd." in text
    for field in ("Vereinsname", "Anzeigenamen", "Mitgliedsnummer", "Mitgliedsart", "„Gültig bis“"):
        assert field in text
    assert "kein Foto, keine E-Mail-Adresse und keinen Prüfcode" in text
    assert "ungültig" in text and "Art. 6 Abs. 1 lit. b DSGVO" in text
    assert any(item.startswith("Mitgliedskarte in Google Wallet: Google Ireland Ltd.") for item in block(privacy, "privacy-recipients")["items"])


@pytest.mark.asyncio
async def test_privacy_names_who_sees_club_internal_results(flow):
    """#2516: der von Fabian freigegebene Satz steht wörtlich im Abschnitt „Öffentliche Profile“ - direkt nach dem Satz zur
    Sichtbarkeit des Profils."""
    await flow.db.settings.replace_one({"id": "branding"}, BRANDING, upsert=True)
    privacy = (await flow.get("/api/settings/public/legal/privacy")).json()
    text = blocks(privacy, "public-profiles")[0]["text"]
    approved = ("Ergebnisse aus vereinsinternen Turnieren und Fast-Lap-Wertungen (Referenzen, Trophäen) sind nie öffentlich. Sie sehen nur die "
                "Person selbst und angemeldete Vereinsmitglieder; unter Privatsphäre („Vereinsinterne Erfolge zeigen“) lässt sich das auch "
                "für Mitglieder ausschalten.")
    assert approved in text
    assert text.index("im Profilbereich einschränken. ") + len("im Profilbereich einschränken. ") == text.index(approved)


@pytest.mark.asyncio
async def test_privacy_explains_the_feedback_after_tournaments_and_events(flow):
    """#3057: die Rückmeldung nach Turnier oder Event (#1196) steht in der Erklärung - freiwillig, getrennt von der Person,
    Auswertung erst ab drei Antworten, und ehrlich, was nach dem Absenden nicht mehr geht."""
    await flow.db.settings.replace_one({"id": "branding"}, BRANDING, upsert=True)
    privacy = (await flow.get("/api/settings/public/legal/privacy")).json()
    text = block(privacy, "privacy-feedback")["text"]
    assert "freiwillig" in text and "„Lieber nicht“" in text
    assert "getrennt" in text and "ohne Uhrzeit" in text
    assert "ab drei Rückmeldungen" in text
    assert "Art. 6 Abs. 1 lit. a DSGVO" in text and "Art. 6 Abs. 1 lit. f DSGVO" in text
    assert "nicht mehr dir zuordnen" in text


def test_inline_markup_allows_bold_and_safe_links_only():
    assert site_texts.inline_html("**fett** & [Kontakt](/contact) [Mail](mailto:a@b.c) [Web](https://x.y/) [böse](javascript:alert(1)) <b>") == (
        '<strong>fett</strong> &amp; <a href="/contact">Kontakt</a> <a href="mailto:a@b.c">Mail</a> <a href="https://x.y/">Web</a> '
        "[böse](javascript:alert(1)) &lt;b&gt;")
    assert site_texts.inline_html('[x](/a" onclick="y)') == '<a href="/a&quot; onclick=&quot;y">x</a>'
