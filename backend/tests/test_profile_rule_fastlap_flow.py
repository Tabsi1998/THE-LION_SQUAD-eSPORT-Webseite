"""Die Profilregel (#2676, #2697) bei Fast Lap (#2700): ``services/profile_avatars.py``, ``routes/f1_routes._shown_driver``.

Bestenliste, Vereins-Referenz, Gesamtwertung (auch je Strecke) und die Warteliste „Am Start / Als Nächstes“: Wer die Fast
Lap nicht leitet (anonym, fremd, Speziallink, Admin ohne Zwei-Faktor), sieht Konten ohne gelistetes Profil ohne Bild,
Anzeigename und Kennung unter ``hidden_person_name`` - dem Benutzernamen (#2700, Entscheidung 01.12.), gesperrte Konten
als „Spieler“; statt der Kennung (``user_id``, ``participant_id``) steht eine
Ersatzkennung je Challenge - stabil in der Challenge, über Strecken und Gesamtwertung gleich, verschieden zwischen
Challenges. Die eigene Zeile trägt die echte Kennung und ``own``. Gäste ohne Konto stehen mit ihrem eingetragenen Namen
wie bisher. Die Leitung (Turnierleitung mit Zwei-Faktor, Zuteilung mit Zeit-Recht) sieht alles wie bisher - außer mit
``public=1`` (TV). Interne Aufrufer (CSV, Urkunden, Gewinne) rechnen mit echten Kennungen.

Listen werden nie nach ihrer Reihenfolge verglichen, wo sie keine Rangfolge sind (auch echtes MongoDB). Alle Namen sind
erfunden, Bilder nur Pfade.
"""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def face(name: str) -> str:
    return f"/uploads/probe-fahrer-{name}.webp"


async def person(flow, name: str, *, public: bool = True, **fields) -> dict:
    user = await flow.add_user(role="player", name=f"Probe {name}")
    fields = {"privacy_public_profile": public, "avatar_url": face(name), "username": f"probefahrer-{name}",
              "display_name": f"Probefahrer {name}", **fields}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    return user


def leaks(text: str, user: dict) -> list[str]:
    """Was von ``user`` in einer Antwort steht: Kennung, Benutzername, Anzeigename, Bild."""
    return [label for label, value in (("id", user["id"]), ("username", user["username"]), ("display_name", user["display_name"]),
                                       ("avatar", user["avatar_url"])) if value in text]


GUEST_NAME = "Probe Gastfahrerin"


async def challenge(flow, *, status: str = "live", championship: bool = True, title: str = "Probe Hotlap") -> dict:
    cid = new_id()
    doc = {"id": cid, "slug": f"probe-{cid[:8]}", "title": title, "status": status, "visibility": "public",
           "is_championship": championship, "points_per_position": [25, 18, 15, 12, 10, 8],
           "allow_club_reference_times": True, "show_club_reference_times": True}
    await flow.db.f1_challenges.insert_one(dict(doc))
    tracks = [{"id": new_id(), "challenge_id": cid, "name": name, "order_index": index}
              for index, name in enumerate(("Probe Ring", "Probe Kurs"))]
    await flow.db.f1_tracks.insert_many([dict(track) for track in tracks])
    return {**doc, "tracks": tracks}


async def lap(flow, c: dict, track: dict, ms: int, *, user: dict | None = None, guest_id: str | None = None,
              scope: str = "official", hour: int = 10) -> None:
    await flow.db.f1_lap_times.insert_one({
        "id": new_id(), "challenge_id": c["id"], "track_id": track["id"], "user_id": user["id"] if user else None,
        "guest_id": guest_id, "time_ms": ms, "penalty_seconds": 0, "is_invalid": False, "score_scope": scope,
        "created_at": f"2026-11-20T{hour:02d}:00:00+00:00",
    })


async def world(flow, **challenge_fields) -> dict:
    """``offen`` (gelistet), ``verborgen`` (privat), ``gesperrt`` (öffentlich, aber gesperrt), ein Gast und ``referenz``
    (privat, Vereins-Referenzzeit) - auf beiden Strecken, damit die Gesamtwertung je Strecke rechnet."""
    people = {
        "offen": await person(flow, "offen"),
        "verborgen": await person(flow, "verborgen", public=False),
        "gesperrt": await person(flow, "gesperrt", is_banned=True),
        "referenz": await person(flow, "referenz", public=False),
    }
    c = await challenge(flow, **challenge_fields)
    guest_id = new_id()
    await flow.db.f1_guests.insert_one({"id": guest_id, "challenge_id": c["id"], "display_name": GUEST_NAME, "number": 1})
    for offset, track in enumerate(c["tracks"]):
        await lap(flow, c, track, 80000 + offset, user=people["verborgen"], hour=9)
        await lap(flow, c, track, 81000 + offset, user=people["offen"], hour=10)
        await lap(flow, c, track, 82000 + offset, user=people["gesperrt"], hour=11)
        await lap(flow, c, track, 83000 + offset, guest_id=guest_id, hour=12)
        await lap(flow, c, track, 70000 + offset, user=people["referenz"], scope="club_reference", hour=13)
    return {"challenge": c, "people": people, "guest_id": guest_id}


HIDDEN = ("verborgen", "gesperrt", "referenz")
# Was Fremde von ihnen lesen (#2700): den Benutzernamen - beim gesperrten Konto gar nichts, es heißt „Spieler“.
SEEN = {"verborgen": ["username"], "referenz": ["username"], "gesperrt": []}


def shown_name(people: dict, key: str) -> str:
    from services.profile_avatars import HIDDEN_PERSON_NAME

    return HIDDEN_PERSON_NAME if key == "gesperrt" else people[key]["username"]


async def strangers(flow) -> dict:
    admin = await flow.add_user(role="superadmin", name="Probe Admin ohne 2FA")
    return {"anonym": None, "fremd": await person(flow, "zaungast"), "admin_ohne_2fa": {**admin, "auth_mfa_verified": False}}


async def board(flow, c: dict, track: dict, query: str = "") -> tuple[dict, str]:
    res = await flow.get(f"/api/f1/challenges/{c['id']}/leaderboard?track_id={track['id']}{query}")
    assert res.status_code == 200, res.text
    return res.json(), res.text


def by_rank(entries: list[dict]) -> dict[int, dict]:
    return {entry["rank"]: entry for entry in entries}


# -------------------------------------------------------------------------------------------------------------- Bestenliste

@pytest.mark.asyncio
async def test_bestenliste_fremde_sehen_verborgene_ohne_bild_namen_und_kennung(flow):
    w = await world(flow)
    people, c = w["people"], w["challenge"]
    for label, viewer in (await strangers(flow)).items():
        flow.act_as(viewer)
        data, text = await board(flow, c, c["tracks"][0])
        for key in HIDDEN:
            assert leaks(text, people[key]) == SEEN[key], f"{label}: {key} nur mit Benutzername - ohne Bild, Anzeigename und Kennung"
        assert set(leaks(text, people["offen"])) == {"id", "username", "display_name", "avatar"}, f"{label}: gelistet wie bisher"
        rows = by_rank(data["entries"])
        assert len(rows) == 4, label
        # Die Rangfolge bleibt: verborgen 1., offen 2., gesperrt 3., Gast 4.
        for rank, key in ((1, "verborgen"), (3, "gesperrt")):
            row = rows[rank]
            assert row["user_id"].startswith("anon-") and row["participant_id"] == row["user_id"], label
            # Der Benutzername im angezeigten Namen, nie als ``username`` - so baut kein Client einen Profil-Link.
            assert (row["username"], row["display_name"], row["avatar_url"], row["own"]) == (None, shown_name(people, key), None, False), label
            assert row["time_str"] and row["attempts"] == 1, f"{label}: Zeit und Versuche wie bisher"
        assert rows[1]["user_id"] != rows[3]["user_id"], f"{label}: zwei Personen, zwei Ersatzkennungen"
        assert (rows[2]["user_id"], rows[2]["display_name"], rows[2]["avatar_url"]) == (people["offen"]["id"], people["offen"]["display_name"], face("offen")), label
        # Der Gast steht mit dem eingetragenen Namen wie bisher - wie eine Einzelanmeldung bei Turnieren.
        assert (rows[4]["display_name"], rows[4]["is_guest"], rows[4]["guest_id"], rows[4]["user_id"]) == (GUEST_NAME, True, w["guest_id"], None), label
        assert rows[4]["participant_id"] == f"guest-{w['guest_id']}", label
        # Vereins-Referenz nach derselben Regel.
        reference = data["club_reference_entries"]
        assert len(reference) == 1 and reference[0]["display_name"] == people["referenz"]["username"] and reference[0]["user_id"].startswith("anon-"), label


@pytest.mark.asyncio
async def test_bestenliste_eigene_zeile_bleibt_erkennbar(flow):
    w = await world(flow)
    people, c = w["people"], w["challenge"]
    me = people["verborgen"]
    flow.act_as(me)
    data, text = await board(flow, c, c["tracks"][0])
    rows = by_rank(data["entries"])
    assert (rows[1]["user_id"], rows[1]["participant_id"], rows[1]["own"]) == (me["id"], me["id"], True), "echte Kennung und own"
    assert (rows[1]["username"], rows[1]["display_name"], rows[1]["avatar_url"]) == (me["username"], me["display_name"], face("verborgen"))
    assert rows[3]["user_id"].startswith("anon-") and rows[3]["own"] is False, "die anderen nach der Regel"
    assert leaks(text, people["gesperrt"]) == [] and leaks(text, people["referenz"]) == ["username"]


@pytest.mark.asyncio
async def test_ersatzkennung_stabil_je_challenge_und_verschieden_zwischen_challenges(flow):
    w = await world(flow)
    c, hidden = w["challenge"], w["people"]["verborgen"]
    other = await challenge(flow, title="Probe Zweitlap")
    await lap(flow, other, other["tracks"][0], 79000, user=hidden)
    flow.act_as(None)
    first, _ = await board(flow, c, c["tracks"][0])
    again, _ = await board(flow, c, c["tracks"][0])
    second_track, _ = await board(flow, c, c["tracks"][1])
    championship = (await flow.get(f"/api/f1/challenges/{c['id']}/championship")).json()
    elsewhere, _ = await board(flow, other, other["tracks"][0])
    stand_in = by_rank(first["entries"])[1]["user_id"]
    assert stand_in == by_rank(again["entries"])[1]["user_id"], "stabil"
    assert stand_in == by_rank(second_track["entries"])[1]["user_id"], "auf jeder Strecke der Challenge dieselbe"
    assert stand_in == by_rank(championship["standings"])[1]["user_id"], "Gesamtwertung und Bestenliste passen zusammen"
    assert by_rank(elsewhere["entries"])[1]["user_id"] not in (stand_in, hidden["id"]), "eine andere Challenge, eine andere"


async def lead_viewers(flow, c: dict) -> dict:
    helper = await person(flow, "zeitnehmer", public=False)
    await flow.db.f1_staff_assignments.insert_one({"id": new_id(), "challenge_id": c["id"], "user_id": helper["id"],
                                                   "role": "scorekeeper", "is_active": True})
    return {"leitung": await flow.add_staff("Probe Leitung"), "helfer": helper}


@pytest.mark.asyncio
async def test_bestenliste_leitung_und_helfer_namen_wie_bisher_bilder_nach_der_regel(flow):
    w = await world(flow)
    people, c = w["people"], w["challenge"]
    for label, viewer in (await lead_viewers(flow, c)).items():
        flow.act_as(viewer)
        data, text = await board(flow, c, c["tracks"][0])
        rows = by_rank(data["entries"])
        assert {rows[rank]["user_id"] for rank in (1, 2, 3)} == {people[key]["id"] for key in ("verborgen", "offen", "gesperrt")}, label
        assert (rows[1]["username"], rows[1]["display_name"]) == (people["verborgen"]["username"], people["verborgen"]["display_name"]), label
        assert data["club_reference_entries"][0]["user_id"] == people["referenz"]["id"], label
        assert "anon-" not in text, label
        # Bilder wie #2676 auch für die Leitung: fremde nur bei gelistetem Profil.
        for key in HIDDEN:
            assert face(key) not in text, f"{label}: kein Bild von {key}"
        assert rows[2]["avatar_url"] == face("offen"), label

        # Am TV (``public=1``) steht auch die Leitung vor Publikum: dieselbe Fassung wie für Fremde.
        data, text = await board(flow, c, c["tracks"][0], "&public=1")
        for key in HIDDEN:
            assert leaks(text, people[key]) == SEEN[key], f"{label} am TV: {key}"
        assert by_rank(data["entries"])[2]["user_id"] == people["offen"]["id"], label


@pytest.mark.asyncio
async def test_zeitenliste_der_leitung_bilder_nach_der_regel(flow):
    w = await world(flow)
    people, c = w["people"], w["challenge"]
    for label, viewer in (await lead_viewers(flow, c)).items():
        flow.act_as(viewer)
        res = await flow.get(f"/api/f1/challenges/{c['id']}/times?track_id={c['tracks'][0]['id']}")
        assert res.status_code == 200, f"{label}: {res.text}"
        shown = {row["user_id"]: row["user"] for row in res.json() if row.get("user_id")}
        assert shown[people["verborgen"]["id"]]["display_name"] == people["verborgen"]["display_name"], f"{label}: Namen wie bisher"
        assert shown[people["verborgen"]["id"]]["avatar_url"] is None and shown[people["gesperrt"]["id"]]["avatar_url"] is None, label
        assert shown[people["offen"]["id"]]["avatar_url"] == face("offen"), label


@pytest.mark.asyncio
async def test_bestenliste_speziallink_zaehlt_wie_fremd(flow):
    from services.access_links import hash_access_token

    w = await world(flow)
    people, c = w["people"], w["challenge"]
    await flow.db.f1_challenges.update_one({"id": c["id"]}, {"$set": {"visibility": "members"}})
    token = "probe-speziallink-fastlap"
    await flow.db.access_links.insert_one({"id": new_id(), "target_type": "fastlap", "target_id": c["id"], "grants": ["view"],
                                           "token_hash": hash_access_token(token), "is_active": True, "use_count": 0})
    flow.act_as(None)
    url = f"/api/f1/challenges/{c['id']}/leaderboard?track_id={c['tracks'][0]['id']}"
    assert (await flow.get(url)).status_code == 403, "ohne Link nicht sichtbar"
    res = await flow.get(f"{url}&access={token}")
    assert res.status_code == 200, res.text
    for key in HIDDEN:
        assert leaks(res.text, people[key]) == SEEN[key], key
    assert by_rank(res.json()["entries"])[2]["user_id"] == people["offen"]["id"]


@pytest.mark.asyncio
async def test_widget_nennt_nur_gelistete_profile(flow):
    """Das Widget steht auf fremden Seiten - ohne Anmeldung, also immer die Fassung für Fremde, auch ohne Kennungen."""
    w = await world(flow)
    people, c = w["people"], w["challenge"]
    flow.act_as(await flow.add_staff("Probe Leitung"))
    res = await flow.get(f"/api/widgets/f1/{c['slug']}/leaderboard?track_id={c['tracks'][0]['id']}")
    assert res.status_code == 200, res.text
    for key in ("verborgen", "gesperrt"):
        assert leaks(res.text, people[key]) == SEEN[key], key
    assert leaks(res.text, people["referenz"]) == [], "Referenzzeiten stehen nicht im Widget"
    names = {row["rank"]: row["display_name"] for row in res.json()["entries"]}
    assert names == {1: shown_name(people, "verborgen"), 2: people["offen"]["display_name"], 3: shown_name(people, "gesperrt")}, \
        "Gäste und Referenz fehlen wie bisher"


@pytest.mark.asyncio
async def test_discord_bestzeit_nennt_nur_gelistete_profile_und_erwaehnt_niemanden(flow, monkeypatch):
    """Discord ist öffentlich: bei nicht gelistetem Profil der Benutzername (#2700), nie der Anzeigename, nie eine
    Discord-Kennung."""
    import discord_service

    sent: list[dict] = []

    async def capture(item, title, description="", **kwargs):
        sent.append({"title": title, "description": description, **kwargs})
        return {"ok": True}

    monkeypatch.setattr(discord_service, "send_public_discord", capture)
    await flow.db.mutation_locks.create_index("resource", unique=True)
    discord_id = "412345678901234567"
    hidden = await person(flow, "discord-privat", public=False, discord_id=discord_id, discord_name="probe#0001")
    listed = await person(flow, "discord-offen")
    c = await challenge(flow, championship=False)
    track = c["tracks"][0]
    flow.act_as(await flow.add_staff("Probe Leitung"))
    for user, ms in ((hidden, 90000), (listed, 89000)):
        res = await flow.post(f"/api/f1/challenges/{c['id']}/times", json={"user_id": user["id"], "track_id": track["id"], "time_ms": ms})
        assert res.status_code == 200, res.text
    assert len(sent) == 2, "zwei neue Bestzeiten, zwei Meldungen"
    first, second = sent
    text = repr(first)
    assert leaks(text, hidden) == ["username"] and "probe#0001" not in text, "kein Anzeigename, kein Discord-Name"
    assert f"**{hidden['username']}**" in first["description"]
    assert "<@" not in text and discord_id not in text, "niemand wird erwähnt"
    assert f"**{listed['display_name']}**" in second["description"], "gelistet mit Namen wie bisher"


# ---------------------------------------------------------------------------------------------------------- Gesamtwertung

@pytest.mark.asyncio
async def test_gesamtwertung_fremde_selbst_und_leitung(flow):
    w = await world(flow)
    people, c = w["people"], w["challenge"]
    viewers = {**await strangers(flow), "selbst": people["verborgen"]}
    for label, viewer in viewers.items():
        flow.act_as(viewer)
        res = await flow.get(f"/api/f1/challenges/{c['id']}/championship")
        assert res.status_code == 200, f"{label}: {res.text}"
        data = res.json()
        own = label == "selbst"
        assert leaks(res.text, people["gesperrt"]) == [], label
        assert (leaks(res.text, people["verborgen"]) != ["username"]) is own, label
        standings = by_rank(data["standings"])
        assert len(standings) == 3, f"{label}: Gäste und Referenz zählen nicht"
        first = standings[1]
        if own:
            assert (first["user_id"], first["own"], first["avatar_url"]) == (people["verborgen"]["id"], True, face("verborgen")), label
        else:
            assert (first["username"], first["display_name"], first["avatar_url"], first["own"]) == (None, people["verborgen"]["username"], None, False), label
        assert (first["points"], first["wins"], first["races"]) == (50, 2, 2), f"{label}: die Wertung bleibt"
        assert standings[2]["user_id"] == people["offen"]["id"] and standings[2]["display_name"] == people["offen"]["display_name"], label
        # Je Strecke dieselben Kennungen wie in der Wertung.
        shown = {row["user_id"] for row in data["standings"]}
        for entry in data["per_track"].values():
            assert {result["user_id"] for result in entry["results"]} == shown, label

    flow.act_as(await flow.add_staff("Probe Leitung"))
    res = await flow.get(f"/api/f1/challenges/{c['id']}/championship")
    assert {row["user_id"] for row in res.json()["standings"]} == {people[key]["id"] for key in ("verborgen", "offen", "gesperrt")}
    assert "anon-" not in res.text and people["verborgen"]["display_name"] in res.text
    assert face("verborgen") not in res.text and face("offen") in res.text, "Bilder nach der Regel aus #2676"


# --------------------------------------------------------------------------------------------------------------- Warteliste

async def queue_world(flow) -> dict:
    w = await world(flow)
    c, people = w["challenge"], w["people"]
    track = c["tracks"][0]
    rows = [("verborgen", "on_track", "Probe Station 1"), ("offen", "waiting", None), ("gast", "waiting", None)]
    for order, (key, state, station) in enumerate(rows):
        await flow.db.f1_queue.insert_one({
            "id": new_id(), "challenge_id": c["id"], "track_id": track["id"], "state": state, "station": station, "order": order,
            "user_id": None if key == "gast" else people[key]["id"], "guest_id": w["guest_id"] if key == "gast" else None,
            "started_at": "2026-11-20T10:00:00+00:00" if state == "on_track" else None,
        })
    return w


@pytest.mark.asyncio
async def test_warteliste_fremde_sehen_verborgene_nur_mit_benutzername(flow):
    w = await queue_world(flow)
    people, c = w["people"], w["challenge"]
    track = c["tracks"][0]
    for label, viewer in (await strangers(flow)).items():
        flow.act_as(viewer)
        res = await flow.get(f"/api/f1/challenges/{c['id']}/queue?track_id={track['id']}")
        assert res.status_code == 200, f"{label}: {res.text}"
        data = res.json()
        assert leaks(res.text, people["verborgen"]) == ["username"], label
        assert [row["display_name"] for row in data["on_track"]] == [people["verborgen"]["username"]], label
        assert [row["display_name"] for row in data["next"]] == [people["offen"]["display_name"], GUEST_NAME], label
        assert all(set(row) == {"id", "state", "station", "display_name", "attempts_used", "position"} for row in data["on_track"] + data["next"]), label

    flow.act_as(people["verborgen"])
    own = (await flow.get(f"/api/f1/challenges/{c['id']}/queue?track_id={track['id']}")).json()
    assert own["on_track"][0]["display_name"] == people["verborgen"]["display_name"], "der eigene Name immer"

    flow.act_as(await flow.add_staff("Probe Leitung"))
    full = await flow.get(f"/api/f1/challenges/{c['id']}/queue?track_id={track['id']}")
    on_track = full.json()["on_track"][0]
    assert (on_track["user_id"], on_track["display_name"]) == (people["verborgen"]["id"], people["verborgen"]["display_name"]), "die Leitung führt die Liste wie bisher"
    assert on_track["avatar_url"] is None and full.json()["next"][0]["avatar_url"] == face("offen"), "Bilder nach der Regel aus #2676"
    tv = await flow.get(f"/api/f1/challenges/{c['id']}/queue?track_id={track['id']}&public=1")
    assert leaks(tv.text, people["verborgen"]) == ["username"] and tv.json()["on_track"][0]["display_name"] == people["verborgen"]["username"], "am TV"


# ------------------------------------------------------------------------------------------- Interne Aufrufer: Export, Gewinne

@pytest.mark.asyncio
async def test_ergebnis_pdf_fuer_fremde_nach_der_regel_urkunden_mit_echten_namen(flow, monkeypatch):
    from routes import export_routes

    w = await world(flow, status="completed")
    people, c = w["people"], w["challenge"]
    seen: dict[str, list] = {}

    def capture(key: str, index: int):
        """Statt des PDF: festhalten, welche Zeilen hineingingen."""
        def fake(*args, **_kwargs) -> bytes:
            value = args[index]
            seen[key] = value if isinstance(value, list) else [value]
            return b"%PDF-probe"
        return fake

    monkeypatch.setattr(export_routes, "pdf_f1_leaderboard", capture("board", 2))
    monkeypatch.setattr(export_routes, "pdf_standings", capture("championship", 1))
    monkeypatch.setattr(export_routes, "pdf_certificate", capture("certificate", 1))
    monkeypatch.setattr(export_routes, "pdf_certificates", capture("certificates", 0))
    track = c["tracks"][0]

    flow.act_as(None)
    assert (await flow.get(f"/api/exports/f1/{c['slug']}/leaderboard.pdf?track_id={track['id']}")).status_code == 200
    names = {entry["rank"]: entry["display_name"] for entry in seen["board"]}
    assert people["verborgen"]["display_name"] not in names.values() and names[2] == people["offen"]["display_name"]
    assert (await flow.get(f"/api/exports/f1/{c['slug']}/championship.pdf")).status_code == 200
    assert people["verborgen"]["display_name"] not in {row["display_name"] for row in seen["championship"]}

    # Die eigene Urkunde: echte Kennung, echter Name - auch mit privatem Profil.
    me = people["verborgen"]
    flow.act_as(me)
    res = await flow.get(f"/api/exports/f1/{c['slug']}/certificates/{me['id']}.pdf?track_id={track['id']}")
    assert res.status_code == 200, res.text
    certificate = seen.pop("certificate")
    assert certificate[0]["display_name"] == me["display_name"]
    res = await flow.get(f"/api/exports/f1/{c['slug']}/championship-certificates/{me['id']}.pdf")
    assert res.status_code == 200, res.text
    assert seen["certificate"][0]["display_name"] == me["display_name"]

    # Alle Urkunden für die Leitung - mit echten Namen.
    flow.act_as(await flow.add_staff("Probe Leitung"))
    res = await flow.get(f"/api/exports/f1/{c['slug']}/certificates.pdf?track_id={track['id']}")
    assert res.status_code == 200, res.text
    assert {item["row"]["display_name"] for item in seen["certificates"]} >= {people["verborgen"]["display_name"], people["gesperrt"]["display_name"]}

    # Die Ergebnis-PDFs sind immer die öffentliche Fassung (#2700) - auch für die Leitung, wie das TV.
    for url, key in ((f"/api/exports/f1/{c['slug']}/leaderboard.pdf?track_id={track['id']}", "board"),
                     (f"/api/exports/f1/{c['slug']}/championship.pdf", "championship")):
        seen.pop(key)
        assert (await flow.get(url)).status_code == 200, url
        names = {row["display_name"] for row in seen[key]}
        assert people["verborgen"]["display_name"] not in names and people["verborgen"]["username"] in names, f"Leitung, {key}"
        assert people["gesperrt"]["display_name"] not in names and people["offen"]["display_name"] in names, f"Leitung, {key}"


@pytest.mark.asyncio
async def test_csv_export_der_leitung_mit_echten_namen(flow):
    w = await world(flow)
    people, c = w["people"], w["challenge"]
    flow.act_as(await flow.add_staff("Probe Leitung"))
    res = await flow.get(f"/api/f1/challenges/{c['id']}/export.csv")
    assert res.status_code == 200, res.text
    for key in ("verborgen", "offen", "gesperrt"):
        assert people[key]["display_name"] in res.text, key
    assert GUEST_NAME in res.text


@pytest.mark.asyncio
async def test_meine_urkunden_finden_die_eigene_platzierung(flow):
    w = await world(flow, status="completed", championship=False)
    me = w["people"]["verborgen"]
    flow.act_as(me)
    res = await flow.get("/api/prizes/me/certificates")
    assert res.status_code == 200, res.text
    mine = {row["category"]: row for row in res.json() if row.get("source_type") == "fastlap"}
    assert set(mine) == {"Probe Ring", "Probe Kurs"}
    assert all(row["rank"] == 1 and row["display_name"] == me["display_name"] for row in mine.values())
    assert all(me["id"] in row["download_url"] for row in mine.values())

    championship = await challenge(flow, status="completed", title="Probe Meisterlauf")
    for track in championship["tracks"]:
        await lap(flow, championship, track, 75000, user=me)
    rows = [row for row in (await flow.get("/api/prizes/me/certificates")).json() if row.get("category") == "Gesamtwertung"]
    assert len(rows) == 1 and rows[0]["rank"] == 1 and me["id"] in rows[0]["download_url"]
