"""Den Benutzernamen ändern (#2700, Entscheidung Fabian Runde 4): ``routes/username_routes.py``, ``services/usernames.py``.

In den Grunddaten, höchstens alle 30 Tage. Der alte Profil-Link ``/u/alt`` führt 90 Tage zum neuen Namen, so lange ist der
alte Name für andere gesperrt (``username_history``); danach räumt der tägliche Job den Eintrag weg. Alte Turnier- und
Event-Anmeldungen behalten den damaligen Namen. Das Protokoll trägt nur Kennungen. Datenauskunft und Löschung kennen die
Namensliste. Das erste Wählen eines Google-Kontos zählt nicht als Änderung.

Alle Namen sind erfunden. Listen werden nie nach ihrer Reihenfolge verglichen.
"""
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402

URL = "/api/users/me/username"


@pytest_asyncio.fixture
async def flow(monkeypatch):
    from routes import auth_routes

    async def no_mail(*args, **kwargs):
        return {"ok": True}

    monkeypatch.setattr(auth_routes, "send_template", no_mail)
    monkeypatch.setenv("JWT_SECRET", "username-change-secret-with-at-least-32-characters")
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def ago(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


async def stored(flow, user_id: str) -> dict:
    return await flow.db.users.find_one({"id": user_id}, {"_id": 0})


async def person(flow, name: str, *, public: bool = True, **fields) -> dict:
    user = await flow.add_user(role="player", name=f"Probe {name}")
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {
        "username": f"altname-{name}", "display_name": f"Wechselklarname {name}", "privacy_public_profile": public, **fields}})
    return await stored(flow, user["id"])


async def change(flow, user: dict, name: str):
    flow.act_as(await stored(flow, user["id"]))
    return await flow.put(URL, json={"username": name})


@pytest.mark.asyncio
async def test_aendern_hoechstens_alle_30_tage(flow):
    user = await person(flow, "takt")
    res = await change(flow, user, "Neuname-takt")
    assert res.status_code == 200, res.text
    row = await stored(flow, user["id"])
    assert (row["username"], row["username_lower"]) == ("Neuname-takt", "neuname-takt")
    assert [entry["username"] for entry in row["username_history"]] == ["altname-takt"]
    held = datetime.fromisoformat(row["username_history"][0]["until"]) - datetime.fromisoformat(row["username_changed_at"])
    assert held == timedelta(days=90)

    again = await change(flow, user, "Drittname-takt")
    assert again.status_code == 409, again.text
    assert "höchstens alle 30 Tage" in again.json()["detail"]
    assert (await stored(flow, user["id"]))["username"] == "Neuname-takt"

    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"username_changed_at": ago(31)}})
    later = await change(flow, user, "Drittname-takt")
    assert later.status_code == 200, later.text
    names = sorted(entry["username"] for entry in (await stored(flow, user["id"]))["username_history"])
    assert names == ["Neuname-takt", "altname-takt"]

    audits = await flow.db.audit_logs.find({"action": "user.username.change", "target_id": user["id"]}, {"_id": 0}).to_list(5)
    assert len(audits) == 2 and all(audit["actor_id"] == user["id"] for audit in audits)
    assert "name-takt" not in repr(audits), "das Protokoll trägt nur Kennungen"


@pytest.mark.asyncio
async def test_regeln_wie_bei_der_wahl(flow):
    user = await person(flow, "regeln")
    other = await person(flow, "besetzt")
    cases = {"gleich": "altname-regeln", "ungueltig": "ä ö", "reserviert": "Support", "vergeben": "ALTNAME-BESETZT"}
    codes = {label: (await change(flow, user, name)).status_code for label, name in cases.items()}
    assert codes == {"gleich": 400, "ungueltig": 400, "reserviert": 409, "vergeben": 409}
    assert (await stored(flow, other["id"]))["username"] == "altname-besetzt"
    only_case = await change(flow, user, "AltName-Regeln")
    assert only_case.status_code == 200, "nur die Schreibweise ändern geht"
    row = await stored(flow, user["id"])
    assert row["username"] == "AltName-Regeln" and not row.get("username_history"), "derselbe Name - nichts zu sperren"
    # Runde 5: Nur die Schreibweise zählt nicht für die 30 Tage - weder beim Ändern noch danach.
    assert not row.get("username_changed_at")
    assert (await change(flow, user, "Neuname-regeln")).status_code == 200, "gleich danach ein neuer Name"
    locked_case = await change(flow, user, "NEUNAME-regeln")
    assert locked_case.status_code == 200, "auch in der Sperrfrist darf sich die Schreibweise ändern"
    row = await stored(flow, user["id"])
    assert row["username"] == "NEUNAME-regeln" and [entry["username"] for entry in row["username_history"]] == ["AltName-Regeln"]


@pytest.mark.asyncio
async def test_erst_waehlen_dann_aendern(flow):
    """Ein automatisch benanntes Konto wählt zuerst; das erste Wählen zählt nicht als Änderung."""
    user = await person(flow, "google", auth_provider="google", public=False)
    assert (await change(flow, user, "Neuname-google")).status_code == 409
    flow.act_as(user)
    assert (await flow.post(URL, json={"username": "Gewaehlt-google"})).status_code == 200
    assert not (await stored(flow, user["id"])).get("username_changed_at")
    res = await change(flow, user, "Neuname-google")
    assert res.status_code == 200, "gleich nach der ersten Wahl ändern geht"


@pytest.mark.asyncio
async def test_alter_link_leitet_90_tage_weiter(flow):
    from services import profile_record

    user = await person(flow, "link")
    assert (await change(flow, user, "Neuname-link")).status_code == 200
    flow.act_as(None)
    res = await flow.get("/api/users/public/altname-link")
    assert res.status_code == 200, res.text
    assert res.json()["username"] == "Neuname-link"
    assert (await profile_record.owner_by_username(flow.db, "altname-link"))["id"] == user["id"]
    # Link-Vorschau und Suchmaschinen: der alte Pfad nennt den neuen (301 in der Vorschau).
    seo = await flow.get("/api/seo/meta", params={"path": "/u/ALTNAME-LINK"})
    assert seo.json()["redirect"].endswith("/u/Neuname-link"), seo.text

    # Nach 90 Tagen führt der alte Link nirgends mehr hin.
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"username_history.0.until": ago(1)}})
    assert (await flow.get("/api/users/public/altname-link")).status_code == 404
    assert await profile_record.owner_by_username(flow.db, "altname-link") is None


@pytest.mark.asyncio
async def test_weiterleitung_ohne_domain_bleibt_relativ(flow, monkeypatch):
    """Ohne eingestellte Domain nennt die Weiterleitung nur den Pfad - der Host der Anfrage zählt nicht. Mit Domain die
    volle Adresse auf ihr (Runde 5)."""
    for name in ("PUBLIC_URL", "FRONTEND_URL"):
        monkeypatch.delenv(name, raising=False)
    user = await person(flow, "relativ")
    assert (await change(flow, user, "Neuname-relativ")).status_code == 200
    flow.act_as(None)
    seo = await flow.get("/api/seo/meta", params={"path": "/u/altname-relativ"})
    assert seo.json()["redirect"] == "/u/Neuname-relativ", seo.text
    preview = await flow.get("/api/seo/preview", params={"path": "/u/altname-relativ"}, follow_redirects=False)
    assert (preview.status_code, preview.headers["location"]) == (301, "/u/Neuname-relativ")

    await flow.db.settings.update_one({"id": "branding"}, {"$set": {"domain": "verein.example"}}, upsert=True)
    seo = await flow.get("/api/seo/meta", params={"path": "/u/altname-relativ"})
    assert seo.json()["redirect"] == "https://verein.example/u/Neuname-relativ"


@pytest.mark.asyncio
async def test_private_profile_leiten_nicht_weiter(flow):
    user = await person(flow, "privat", public=False)
    assert (await change(flow, user, "Neuname-privat")).status_code == 200
    flow.act_as(None)
    assert (await flow.get("/api/users/public/altname-privat")).status_code == 404
    seo = await flow.get("/api/seo/meta", params={"path": "/u/altname-privat"})
    assert "Neuname-privat" not in seo.text, "dieselbe Regel wie das Profil selbst"


@pytest.mark.asyncio
async def test_alter_name_ist_90_tage_fuer_andere_gesperrt(flow):
    user = await person(flow, "sperre")
    assert (await change(flow, user, "Neuname-sperre")).status_code == 200
    other = await person(flow, "andere")
    await flow.db.users.update_one({"id": other["id"]}, {"$set": {"username_changed_at": ago(40)}})
    blocked = await change(flow, other, "ALTNAME-SPERRE")
    assert (blocked.status_code, blocked.json()["detail"]) == (409, "Benutzername bereits vergeben")
    await flow.db.rate_limits.delete_many({})
    registered = await flow.post("/api/auth/mobile/register", json={
        "username": "altname-sperre", "email": "sperre@example.com", "password": "Probe-Passwort-2026!", "accept_privacy": True,
        "accept_terms": True})
    assert registered.status_code == 409, registered.text

    # Die Person selbst holt ihren alten Namen zurück (nach 30 Tagen) - dann ist er wieder ihrer, ohne Sperreintrag.
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"username_changed_at": ago(31)}})
    back = await change(flow, user, "altname-sperre")
    assert back.status_code == 200, back.text
    assert [entry["username"] for entry in (await stored(flow, user["id"]))["username_history"]] == ["Neuname-sperre"]

    # Nach 90 Tagen ist ein abgelegter Name wieder frei.
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"username_history.0.until": ago(1)}})
    freed = await change(flow, other, "NEUNAME-SPERRE")
    assert freed.status_code == 200, freed.text


@pytest.mark.asyncio
async def test_alte_anmeldungen_behalten_den_damaligen_namen(flow):
    user = await person(flow, "turnier")
    tournament = await flow.create_tournament(status="registration_open")
    await flow.register(tournament, user)
    before = await flow.db.tournament_registrations.find_one({"tournament_id": tournament["id"], "user_id": user["id"]}, {"_id": 0})
    assert (await change(flow, user, "Neuname-turnier")).status_code == 200
    after = await flow.db.tournament_registrations.find_one({"tournament_id": tournament["id"], "user_id": user["id"]}, {"_id": 0})
    assert (after.get("display_name"), after.get("ingame_name")) == (before.get("display_name"), before.get("ingame_name"))


@pytest.mark.asyncio
async def test_aufraeumen_auskunft_und_loeschung(flow):
    from routes import dsgvo_routes
    from services.usernames import purge_username_history

    user = await person(flow, "daten")
    assert (await change(flow, user, "Neuname-daten")).status_code == 200
    export = await dsgvo_routes._user_data_export(flow.db, user["id"])
    assert [entry["username"] for entry in export["user"]["username_history"]] == ["altname-daten"]

    assert await purge_username_history(flow.db) == 0, "nichts abgelaufen"
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"username_history.0.until": ago(1)}})
    assert await purge_username_history(flow.db) == 1
    assert (await stored(flow, user["id"]))["username_history"] == []

    other = await person(flow, "loeschen")
    assert (await change(flow, other, "Neuname-loeschen")).status_code == 200
    await dsgvo_routes._anonymize_user_data(flow.db, other["id"], other["id"], "user.self_anonymize")
    row = await stored(flow, other["id"])
    assert "username_history" not in row and "username_changed_at" not in row
    assert "username_lower" not in row and row["username"].startswith("deleted_"), "kein Schlüssel des alten Namens bleibt"


@pytest.mark.asyncio
async def test_nach_der_loeschung_sind_die_namen_frei(flow):
    """Konto löschen (Runde 5): Der aktuelle Name und die abgelegten sind danach sofort für andere frei - auch gegen den
    eindeutigen Index auf ``username_lower``."""
    from database import ensure_username_indexes
    from routes import dsgvo_routes

    await ensure_username_indexes(flow.db)
    gone = await person(flow, "geht")
    assert (await change(flow, gone, "Neuname-geht")).status_code == 200
    await dsgvo_routes._anonymize_user_data(flow.db, gone["id"], gone["id"], "user.self_anonymize")
    first, second = await person(flow, "nimmt1"), await person(flow, "nimmt2")
    taken = {"aktuell": (await change(flow, first, "NEUNAME-GEHT")).status_code,
             "abgelegt": (await change(flow, second, "Altname-Geht")).status_code}
    assert taken == {"aktuell": 200, "abgelegt": 200}
