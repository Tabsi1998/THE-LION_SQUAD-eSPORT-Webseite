"""Den Benutzernamen selbst wählen (#2700, Entscheidung 01.12.): ``services/usernames.py``, ``routes/username_routes.py``.

Der Benutzername ist immer sichtbar - darum darf er nicht ungewollt der Klarname sein. Neue Google-Konten bekommen einen
neutralen Vorschlag („Loewe1234“), ``username_chosen`` False und wählen oder bestätigen beim ersten Anmelden. Ältere
Google-Konten ohne Merker werden zur Laufzeit erkannt (``auth_provider`` google; „hybrid“ mit der Einwilligung aus der
Google-Anlage) und sehen einmal „Benutzername wählen?“. Solange der Name nicht gewählt ist und das Profil privat, steht die
Person öffentlich als „Spieler“ da. Fehlt der Merker sonst, gilt der Name als gewählt.

Alle Namen sind erfunden; Google wird nie gefragt.
"""
import pathlib
import re
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402

from routes import auth_routes  # noqa: E402

CLIENT_ID = "123456789-loewen.apps.googleusercontent.com"
GOOGLE_NAME = "Maxima Klarname"


@pytest_asyncio.fixture
async def flow(monkeypatch):
    async def no_mail(*args, **kwargs):
        return {"ok": True}

    def google_says(credential, client_id):
        # Nie ins Netz: Google bestätigt jede Kennung mit erfundenen Daten.
        return {"id": f"g-{credential}", "email": f"{credential}@example.com", "name": GOOGLE_NAME, "picture": None}

    monkeypatch.setattr(auth_routes, "send_template", no_mail)
    monkeypatch.setattr(auth_routes, "verify_google_credential", google_says)
    monkeypatch.setenv("JWT_SECRET", "username-choice-secret-with-at-least-32-characters")
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def google_on(flow) -> None:
    flow.act_as(await flow.add_user(role="superadmin", name="Probe Root"))
    response = await flow.put("/api/settings/auth", json={"google_client_id": CLIENT_ID, "google_login_enabled": True,
                                                          "google_registration_enabled": True, "registration_enabled": True})
    assert response.status_code == 200, response.text
    flow.act_as(None)


async def google_register(flow, credential: str) -> dict:
    res = await flow.post("/api/auth/google/session", json={"credential": credential, "intent": "register",
                                                            "accept_privacy": True, "accept_terms": True})
    assert res.status_code == 200, res.text
    # Weiter über ``act_as`` wie in allen Abläufen - die Sitzungs-Cookies der Anmeldung verlangten sonst CSRF.
    flow.client.cookies.clear()
    return res.json()


async def shown(flow, user_id: str) -> str:
    from services.profile_avatars import hidden_names

    return (await hidden_names(flow.db, [user_id]))[user_id]


async def stored(flow, user_id: str) -> dict:
    return await flow.db.users.find_one({"id": user_id}, {"_id": 0})


@pytest.mark.asyncio
async def test_neues_google_konto_waehlt_seinen_namen_bevor_es_weitergeht(flow):
    from services.profile_avatars import HIDDEN_PERSON_NAME

    await google_on(flow)
    data = await google_register(flow, "neu1")
    assert re.fullmatch(r"Loewe\d{4}", data["username"]), data["username"]
    assert "maxima" not in data["username"].lower() and "klarname" not in data["username"].lower(), "nie aus dem Klarnamen"
    assert data["display_name"] == GOOGLE_NAME, "der Name von Google wird der Anzeigename"
    assert (data["username_choice_required"], data["username_chosen"], data["username_hint"]) == (True, False, False)
    user = await stored(flow, data["id"])
    assert user["username_chosen"] is False and user["privacy_public_profile"] is False
    assert await shown(flow, user["id"]) == HIDDEN_PERSON_NAME, "bis zur Wahl öffentlich „Spieler“"

    flow.act_as(user)
    me = (await flow.get("/api/auth/me")).json()
    assert me["username_choice_required"] is True
    assert (await flow.post("/api/users/me/username", json={"username": "ä ö"})).status_code == 400
    await flow.add_user(role="player", name="Besetzt")
    assert (await flow.post("/api/users/me/username", json={"username": "besetzt"})).status_code == 409, "vergeben, ohne Groß/klein"
    chosen = await flow.post("/api/users/me/username", json={"username": "Nachtfalke"})
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["username_chosen"] is True
    user = await stored(flow, user["id"])
    assert (user["username"], user["username_chosen"]) == ("Nachtfalke", True)
    assert await shown(flow, user["id"]) == "Nachtfalke"
    flow.act_as(user)
    assert (await flow.post("/api/users/me/username", json={"username": "Anderer"})).status_code == 409, "danach steht er fest"
    audit = await flow.db.audit_logs.find_one({"action": "user.username.choose", "target_id": user["id"]}, {"_id": 0})
    assert audit and audit["data"] == {"changed": True} and "Loewe" not in repr(audit)


@pytest.mark.asyncio
async def test_den_vorschlag_bestaetigen_setzt_den_merker(flow):
    await google_on(flow)
    data = await google_register(flow, "neu2")
    flow.act_as(await stored(flow, data["id"]))
    confirmed = await flow.post("/api/users/me/username", json={"username": data["username"].lower()})
    assert confirmed.status_code == 200, confirmed.text
    user = await stored(flow, data["id"])
    assert user["username_chosen"] is True and user["username"] == data["username"].lower()
    assert await shown(flow, user["id"]) == user["username"]


async def legacy(flow, name: str, **fields) -> dict:
    """Ein älteres Konto ohne Merker ``username_chosen``."""
    user = await flow.add_user(role="player", name=f"Probe {name}")
    fields = {"username": f"Altname_{name}", "display_name": f"Altklarname {name}", "privacy_public_profile": False, **fields}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    return await stored(flow, user["id"])


@pytest.mark.asyncio
async def test_aeltere_konten_werden_zur_laufzeit_erkannt(flow):
    from services.profile_avatars import HIDDEN_PERSON_NAME

    google = await legacy(flow, "google", auth_provider="google", google_id="g-alt1")
    google_later_password = await legacy(flow, "spaeterpasswort", auth_provider="hybrid", google_id="g-alt2")
    invited = await legacy(flow, "eingeladen", auth_provider="hybrid")
    await flow.db.consent_records.insert_one({"id": new_id(), "user_id": google_later_password["id"], "consent_type": "privacy",
                                              "source": "google_registration"})
    linked = await legacy(flow, "verknuepft", auth_provider="hybrid", google_id="g-alt3")
    await flow.db.consent_records.insert_one({"id": new_id(), "user_id": linked["id"], "consent_type": "privacy", "source": "web_registration"})
    password = await legacy(flow, "passwort")
    public_google = await legacy(flow, "offen", auth_provider="google", google_id="g-alt4", privacy_public_profile=True)

    assert await shown(flow, google["id"]) == HIDDEN_PERSON_NAME, "Google-Anlage ohne Merker: automatisch benannt"
    assert await shown(flow, google_later_password["id"]) == HIDDEN_PERSON_NAME, "später ein Passwort - die Einwilligung verrät die Anlage"
    assert await shown(flow, linked["id"]) == linked["username"], "Passwort-Konto mit Google verknüpft: selbst gewählt"
    assert await shown(flow, invited["id"]) == invited["username"], "Einladung mit gesetztem Passwort: keine Google-Anlage"
    assert await shown(flow, password["id"]) == password["username"], "ohne Merker gilt er als gewählt"

    # Ein gelistetes Profil steht mit Anzeigename wie bisher - der Merker ändert daran nichts.
    from services.profile_avatars import listed_accounts
    assert public_google["id"] in await listed_accounts(flow.db, [public_google["id"]])

    for user, hint in ((google, True), (google_later_password, True), (linked, False), (password, False)):
        flow.act_as(user)
        me = (await flow.get("/api/auth/me")).json()
        assert (me["username_hint"], me["username_choice_required"], me["username_chosen"]) == (hint, False, not hint), user["username"]


@pytest.mark.asyncio
async def test_hinweis_schliessen_und_spaeter_waehlen(flow):
    from services.profile_avatars import HIDDEN_PERSON_NAME

    google = await legacy(flow, "google", auth_provider="google", google_id="g-alt5")
    flow.act_as(google)
    closed = await flow.post("/api/users/me/username/hint/close")
    assert closed.status_code == 200, closed.text
    assert closed.json() == {"username_chosen": False, "username_choice_required": False, "username_hint": False}
    flow.act_as(await stored(flow, google["id"]))
    assert (await flow.get("/api/auth/me")).json()["username_hint"] is False, "einmal - geschlossen bleibt geschlossen"
    assert await shown(flow, google["id"]) == HIDDEN_PERSON_NAME, "geschlossen heißt nicht gewählt"
    chosen = await flow.post("/api/users/me/username", json={"username": google["username"]})
    assert chosen.status_code == 200, chosen.text
    assert await shown(flow, google["id"]) == google["username"], "bestätigt - ab jetzt mit dem Benutzernamen"

    password = await legacy(flow, "passwort2")
    flow.act_as(password)
    assert (await flow.post("/api/users/me/username", json={"username": "Neuwahl"})).status_code == 409, "selbst gewählt steht fest"


# ------------------------------------------------------------------ Reservierte Namen (Runde 4)

RESERVED = ["admin", "Administrator", "LEITUNG", "turnierleitung", "Support", "moderator", "mod", "staff", "System", "spieler",
            "Teilnehmer", "LionSquad", "tls", "orga", "organizer", "referee", "Schiri", "scorekeeper", "Loewe1234", "loewe7"]


@pytest.mark.asyncio
async def test_reservierte_namen_gibt_es_weder_bei_registrierung_noch_bei_wahl(flow):
    refused = {}
    for i, name in enumerate(RESERVED):
        await flow.db.rate_limits.delete_many({})  # die Grenze je Netz gilt hier nicht
        res = await flow.post("/api/auth/mobile/register", json={
            "username": name, "email": f"reserviert{i}@example.com", "password": "Probe-Passwort-2026!", "accept_privacy": True,
            "accept_terms": True})
        refused[name] = (res.status_code, res.json().get("detail"))
    assert refused == {name: (409, "Benutzername ist reserviert") for name in RESERVED}
    assert not await flow.db.users.find_one({"email": {"$regex": "^reserviert"}})

    await flow.db.rate_limits.delete_many({})
    free = await flow.post("/api/auth/mobile/register", json={
        "username": "Loewenherz", "email": "frei@example.com", "password": "Probe-Passwort-2026!", "accept_privacy": True,
        "accept_terms": True})
    assert free.status_code == 200, "nur „Loewe“ mit Ziffern ist dem Server vorbehalten"

    await google_on(flow)
    data = await google_register(flow, "reserviert")
    flow.act_as(await stored(flow, data["id"]))
    chosen = {name: (await flow.post("/api/users/me/username", json={"username": name})).status_code for name in ("Admin", "loewe99")}
    assert chosen == {"Admin": 409, "loewe99": 409}
    confirmed = await flow.post("/api/users/me/username", json={"username": data["username"]})
    assert confirmed.status_code == 200, "den eigenen Vorschlag „Loewe…“ übernehmen geht"


@pytest.mark.asyncio
async def test_bestehende_konten_mit_reserviertem_namen_bleiben(flow):
    old = await legacy(flow, "reserviert", auth_provider="google", google_id="g-alt-res", username="Support")
    flow.act_as(old)
    confirmed = await flow.post("/api/users/me/username", json={"username": "support"})
    assert confirmed.status_code == 200, confirmed.text
    assert (await stored(flow, old["id"]))["username"] == "support"


@pytest.mark.asyncio
async def test_anlage_durch_den_admin_sperrt_spieler_teilnehmer_und_loewe(flow):
    """Runde 5: Auch der Superadmin legt kein Konto „Spieler“, „Teilnehmer“ oder „Loewe“ mit Ziffern an - so heißen
    verborgene Personen und Vorschläge des Servers. Namen der Leitung (etwa „admin“) darf er bewusst vergeben."""
    flow.act_as(await flow.add_user(role="superadmin", name="Probe Root"))
    codes = {}
    for name in ("Spieler", "TEILNEHMER", "loewe4321", "admin", "Support"):
        res = await flow.post("/api/users", json={"username": name, "email": f"anlage-{name.lower()}@example.com", "send_invite": True})
        codes[name] = res.status_code
    assert codes == {"Spieler": 409, "TEILNEHMER": 409, "loewe4321": 409, "admin": 200, "Support": 200}


@pytest.mark.asyncio
async def test_altkonten_max_und_max_haengen_nicht_fest(flow):
    """Runde 5: Zwei ältere Google-Konten aus der Zeit vor dem eindeutigen Schlüssel heißen „Gleichname“ und „gleichname“.
    Wer zuerst bestätigt, behält ihn; die andere Person bekommt 409 und wählt einfach einen anderen Namen."""
    from database import ensure_username_indexes

    await ensure_username_indexes(flow.db)
    first = await legacy(flow, "gleich1", auth_provider="google", google_id="g-gleich1", username="Gleichname")
    second = await legacy(flow, "gleich2", auth_provider="google", google_id="g-gleich2", username="gleichname")
    flow.act_as(first)
    assert (await flow.post("/api/users/me/username", json={"username": "Gleichname"})).status_code == 200
    flow.act_as(second)
    own = await flow.post("/api/users/me/username", json={"username": "gleichname"})
    assert (own.status_code, own.json()["detail"]) == (409, "Benutzername bereits vergeben")
    assert (await flow.get("/api/auth/me")).json()["username_chosen"] is False, "die Wahl ist weiter offen"
    other = await flow.post("/api/users/me/username", json={"username": "Gleichname-Zwei"})
    assert other.status_code == 200, other.text
    assert (await stored(flow, second["id"]))["username"] == "Gleichname-Zwei"


# ------------------------------------------------------------------ Gleichzeitig wählen (Runde 4)

async def unchosen(flow, name: str) -> dict:
    user = await flow.add_user(role="player", name=f"Probe {name}")
    fields = {"auth_provider": "google", "username_chosen": False, "username": f"Loewe{abs(hash(name)) % 9000 + 1000}x"}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    return await stored(flow, user["id"])


async def owners(flow, name: str) -> list[str]:
    from services.usernames import any_case

    return sorted(row["id"] for row in await flow.db.users.find(any_case(name), {"_id": 0, "id": 1}).to_list(20))


def between_check_and_write(monkeypatch, action):
    """Läuft zwischen der Prüfung „frei?“ und dem Schreiben - dort, wo eine gleichzeitige Anfrage dazwischenkommt."""
    from services import word_filter

    original = word_filter.screen_field

    async def screen(db, text, **kwargs):
        await action(db)
        return await original(db, text, **kwargs)

    monkeypatch.setattr(word_filter, "screen_field", screen)


@pytest.mark.asyncio
async def test_ein_gleichzeitig_vergebener_name_ergibt_409(flow, monkeypatch):
    """Der Name wird zwischen Prüfung und Schreiben vergeben (andere Schreibweise): 409, nie 500, und nur ein Konto hat ihn."""
    from database import ensure_username_indexes

    await ensure_username_indexes(flow.db)
    first, second = await unchosen(flow, "rennen-a"), await unchosen(flow, "rennen-b")

    async def second_wins(db):
        await db.users.update_one({"id": second["id"]}, {"$set": {"username": "Rennname", "username_lower": "rennname", "username_chosen": True}})

    between_check_and_write(monkeypatch, second_wins)
    flow.act_as(first)
    res = await flow.post("/api/users/me/username", json={"username": "RENNNAME"})
    assert res.status_code == 409, res.text
    assert res.json()["detail"] == "Benutzername bereits vergeben"
    assert await owners(flow, "rennname") == [second["id"]]
    assert (await stored(flow, first["id"]))["username_chosen"] is False, "die Wahl ist nicht geschehen"


@pytest.mark.asyncio
async def test_registrieren_mit_gleichzeitig_vergebenem_namen_ergibt_409(flow, monkeypatch):
    """Auch die Registrierung schreibt ``username_lower``: Ein Name, den ein anderes Konto zwischen Prüfung und Anlegen
    bekommt, ergibt 409 statt eines zweiten Kontos oder eines 500."""
    from database import ensure_username_indexes

    await ensure_username_indexes(flow.db)
    other = await unchosen(flow, "registrieren")

    async def other_wins(db):
        await db.users.update_one({"id": other["id"]}, {"$set": {"username": "Neuling", "username_lower": "neuling", "username_chosen": True}})

    between_check_and_write(monkeypatch, other_wins)
    res = await flow.post("/api/auth/mobile/register", json={
        "username": "NEULING", "email": "neuling@example.com", "password": "Probe-Passwort-2026!", "accept_privacy": True,
        "accept_terms": True})
    assert res.status_code == 409, res.text
    assert res.json()["detail"] == "Benutzername bereits vergeben"
    assert await owners(flow, "neuling") == [other["id"]]


@pytest.mark.asyncio
async def test_doppelt_abgeschickt_waehlt_nur_einmal(flow, monkeypatch):
    """Zwei Anfragen derselben Person: die zweite ändert nichts mehr, sondern meldet 409."""
    first = await unchosen(flow, "doppelt")

    async def other_request_done(db):
        await db.users.update_one({"id": first["id"]}, {"$set": {"username": "Erstwahl", "username_lower": "erstwahl", "username_chosen": True}})

    between_check_and_write(monkeypatch, other_request_done)
    flow.act_as(first)
    res = await flow.post("/api/users/me/username", json={"username": "Zweitwahl"})
    assert res.status_code == 409, res.text
    assert (await stored(flow, first["id"]))["username"] == "Erstwahl"


@pytest.mark.asyncio
async def test_gleichzeitig_waehlen_genau_einer_bekommt_den_namen(flow):
    """Echte Gleichzeitigkeit (im CI-Lauf gegen MongoDB): sechs Konten wollen denselben Namen in zwei Schreibweisen."""
    import asyncio

    from fastapi import HTTPException
    from starlette.requests import Request

    from database import ensure_username_indexes
    from routes.username_routes import UsernameChoice, choose_username

    await ensure_username_indexes(flow.db)
    users = [await unchosen(flow, f"gleichzeitig-{i}") for i in range(6)]

    def request():
        return Request({"type": "http", "method": "POST", "path": "/api/users/me/username", "headers": [],
                        "client": ("127.0.0.1", 1), "query_string": b""})

    results = await asyncio.gather(*[choose_username(UsernameChoice(username="Rennname" if i % 2 else "RENNNAME"), request(), user)
                                     for i, user in enumerate(users)], return_exceptions=True)
    won = [result for result in results if isinstance(result, dict)]
    lost = sorted(result.status_code for result in results if isinstance(result, HTTPException))
    assert len(won) == 1 and lost == [409] * 5, results
    assert len(await owners(flow, "rennname")) == 1
