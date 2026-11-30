"""Teilnehmer als Gesichter auf der Event-Seite (#2676): das Profilbild steht nur bei sichtbarem Profil.

Geprüft über die echte Route ``GET /api/events/{slug}`` - anonym, als Mitglied und als Turnierleitung, dazu das
vereinsinterne Unter-Event (#2663) und sein Speziallink: Wer sein Profil verbirgt, gesperrt, deaktiviert oder gelöscht
ist, steht ohne Bild da. An der Tür Eingetragene und Begleitpersonen haben kein Konto in der Liste und bekommen nie ein
Bild; die Namen der Begleitung bleiben bei der Verwaltung. Listen werden nie nach ihrer Reihenfolge verglichen. Alle Namen
sind erfunden, die Bilder sind nur Pfade.
"""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services.access_links import hash_access_token, new_access_token  # noqa: E402

# Was eine öffentliche Zeile tragen darf - alles andere (E-Mail, Notiz, Preis, Namen der Begleitung …) ist zu viel.
PUBLIC_KEYS = {"id", "user_id", "display_name", "status", "companion_count", "seat_count", "created_at", "updated_at", "avatar_url",
               "cancelled_with_event", "deleted"}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def face(name: str) -> str:
    return f"/uploads/probe-gesicht-{name}.webp"


async def person(flow, name: str, *, public: bool = True, avatar: bool = True, member: bool = False, **fields) -> dict:
    user = await flow.add_user(name=name)
    fields = {"privacy_public_profile": public, **({"avatar_url": face(name)} if avatar else {}), **fields}
    if member:
        await flow.db.memberships.insert_one({"id": f"m-{name}", "user_id": user["id"], "member_status": "active"})
        fields["is_club_member"] = True
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    return user


async def stored_event(flow, slug: str, **extra) -> dict:
    start = now_utc() + timedelta(days=5)
    doc = {
        "id": new_id(), "slug": slug, "name": f"Probe {slug}", "status": "registration_open", "visibility": "public", "event_type": "lan_party",
        "start_date": start.isoformat(), "end_date": (start + timedelta(hours=6)).isoformat(), "has_registration": True,
        "show_participants": True, "max_participants": 30, "allow_companions": True, "max_companions_per_registration": 3, **extra,
    }
    await flow.db.events.insert_one(dict(doc))
    return doc


async def registration(flow, event: dict, user: dict | None, *, status: str = "registered", plus: int = 0, **extra) -> dict:
    """``plus``: Begleitpersonen (Zahl); eine Liste mit Namen kommt als ``companions`` dazu."""
    reg_id = new_id()
    doc = {
        "id": reg_id, "event_id": event["id"], "user_id": user["id"] if user else f"walkin:{reg_id}",
        "display_name": (user or {}).get("display_name") or "Probe Tür", "status": status, "companion_count": plus,
        "seat_count": 1 + plus, "email": (user or {}).get("email"), "note": "nur für die Leitung",
        "created_at": now_utc().isoformat(), "updated_at": now_utc().isoformat(), **extra,
    }
    await flow.db.event_registrations.insert_one(dict(doc))
    return doc


async def page(flow, slug: str, **params) -> dict:
    res = await flow.get(f"/api/events/{slug}", params=params)
    assert res.status_code == 200, res.text
    return res.json()


def by_user(rows: list[dict]) -> dict[str, dict]:
    return {row["user_id"]: row for row in rows}


async def lineup(flow, event: dict) -> dict:
    """Sichtbar, verborgen, ohne Bild, gesperrt, deaktiviert, Warteliste, mit Begleitung (benannt) und eine Person an der Tür."""
    people = {
        "sichtbar": await person(flow, "sichtbar"),
        "verborgen": await person(flow, "verborgen", public=False),
        "ohnebild": await person(flow, "ohnebild", avatar=False),
        "gesperrt": await person(flow, "gesperrt", is_banned=True),
        "inaktiv": await person(flow, "inaktiv", is_active=False),
        "wartend": await person(flow, "wartend"),
        "begleitet": await person(flow, "begleitet"),
    }
    for key in ("sichtbar", "verborgen", "ohnebild", "gesperrt", "inaktiv"):
        await registration(flow, event, people[key])
    await registration(flow, event, people["wartend"], status="waitlist")
    # Begleitpersonen mit Namen (#2615) stehen in der Anmeldung - eine davon mit Konto und öffentlichem Profil: Sie ist
    # keine eigene Zeile und bekommt auch so kein Bild.
    gast = await person(flow, "gastkonto")
    await registration(flow, event, people["begleitet"], status="checked_in", plus=2, companions=[
        {"id": "c1", "name": "Begleitung Quarzlicht", "user_id": gast["id"]},
        {"id": "c2", "name": "Begleitung Mondkiesel"},
    ])
    await registration(flow, event, None, status="checked_in", walk_in=True, display_name="Tür Glimmerstein")
    return people


@pytest.mark.asyncio
async def test_bild_nur_bei_sichtbarem_profil_fuer_gast_mitglied_und_leitung(flow):
    event = await stored_event(flow, "lan-gesichter")
    people = await lineup(flow, event)
    hidden_faces = [face(name) for name in ("verborgen", "gesperrt", "inaktiv", "gastkonto")]

    viewers = {
        "anonym": None,
        "mitglied": await person(flow, "betrachter", member=True),
        "leitung": await flow.add_user(role="tournament_admin", name="leitung"),
    }
    for label, viewer in viewers.items():
        flow.act_as(viewer)
        res = await flow.get(f"/api/events/{event['slug']}")
        assert res.status_code == 200, res.text
        data = res.json()
        rows = by_user(data["registrations"] + data.get("waitlist_registrations", []))
        assert rows[people["sichtbar"]["id"]]["avatar_url"] == face("sichtbar"), label
        assert rows[people["wartend"]["id"]]["avatar_url"] == face("wartend"), f"{label}: auch auf der Warteliste"
        assert rows[people["begleitet"]["id"]]["avatar_url"] == face("begleitet"), label
        for key in ("verborgen", "ohnebild", "gesperrt", "inaktiv"):
            assert rows[people[key]["id"]]["avatar_url"] is None, f"{label}: {key} ohne Bild"
        # Kein verborgenes Bild irgendwo in der Antwort - auch nicht das der Begleitung mit Konto.
        for url in hidden_faces:
            assert url not in res.text, f"{label}: {url} steht in der Antwort"
        # Begleitung: Plätze zählen, Namen nur für die Verwaltung.
        companion_row = rows[people["begleitet"]["id"]]
        assert companion_row["seat_count"] == 3 and companion_row["companion_count"] == 2
        # Da: die Begleitete mit zwei Begleitpersonen und die Person an der Tür.
        assert data["registration_summary"]["checked_in_seats"] == 4
        if label == "leitung":
            assert data["participant_view"] == "staff"
            walk_ins = [row for row in data["registrations"] if row["display_name"] == "Tür Glimmerstein"]
            assert len(walk_ins) == 1 and walk_ins[0]["avatar_url"] is None, "an der Tür Eingetragene haben kein Bild"
            assert {item["name"] for item in companion_row["companions"]} == {"Begleitung Quarzlicht", "Begleitung Mondkiesel"}
        else:
            assert data["participant_view"] == "public"
            assert "Tür Glimmerstein" not in res.text, f"{label}: an der Tür Eingetragene stehen nur bei der Leitung"
            assert "Quarzlicht" not in res.text and "Mondkiesel" not in res.text, f"{label}: Namen der Begleitung"
            for row in rows.values():
                assert set(row) <= PUBLIC_KEYS, f"{label}: zu viel in {sorted(set(row) - PUBLIC_KEYS)}"


@pytest.mark.asyncio
async def test_einlass_zaehlt_plaetze_samt_begleitung(flow):
    event = await stored_event(flow, "lan-einlass", status="checkin_open")
    da = await person(flow, "da")
    fehlt = await person(flow, "fehlt")
    await registration(flow, event, da, status="checked_in", plus=2)
    await registration(flow, event, fehlt, plus=1)
    await registration(flow, event, None, status="checked_in", walk_in=True, display_name="Tür Probe")
    flow.act_as(None)
    summary = (await page(flow, event["slug"]))["registration_summary"]
    # Drei Plätze da (mit Begleitung) plus die Tür; reserviert sind sechs - es fehlen zwei.
    assert summary["checked_in_seats"] == 4 and summary["reserved_seats"] == 6 and summary["checked_in_count"] == 2
    assert summary["admission_active"] is True


def test_einlass_laeuft_nur_nach_beginn_und_mit_jemandem_drinnen():
    """Der Server entscheidet, ob Einlass ist (#2676): Check-in, läuft, Tagespause oder Pause - und mindestens eine
    Anmeldung ist eingelassen. Vorher nie, auch nicht, wenn die Tür schon jemanden eingetragen hat."""
    from services.event_registration import admission_open

    for state in ("check_in", "live", "day_break", "paused"):
        assert admission_open(state, 1) is True, state
        assert admission_open(state, 0) is False, f"{state} ohne Eingelassene"
    for state in ("registration_open", "registration_closed", "registration_pending", "announced", "completed", "cancelled", None):
        assert admission_open(state, 3) is False, state


@pytest.mark.asyncio
async def test_einlass_im_zusammenhang_der_seite(flow):
    """Online-Event, das läuft, ohne Einlass; ein Event, das läuft, mit Eingelassenen; die Tür vor dem Beginn zählt nicht."""
    running = now_utc() - timedelta(hours=1)
    online = await stored_event(flow, "online-ohne-einlass", status="live", start_date=running.isoformat(),
                                end_date=(running + timedelta(hours=5)).isoformat(), event_type="online_event")
    await registration(flow, online, await person(flow, "online"))
    lan = await stored_event(flow, "lan-laeuft", status="registration_closed", start_date=running.isoformat(),
                             end_date=(running + timedelta(hours=5)).isoformat())
    await registration(flow, lan, await person(flow, "drinnen"), status="checked_in")
    await registration(flow, lan, await person(flow, "draussen"))
    frueh = await stored_event(flow, "tuer-vor-beginn")
    await registration(flow, frueh, await person(flow, "frueh"))
    await registration(flow, frueh, None, status="checked_in", walk_in=True, display_name="Tür Früh")
    flow.act_as(None)
    assert (await page(flow, online["slug"]))["registration_summary"]["admission_active"] is False
    assert (await page(flow, lan["slug"]))["registration_summary"]["admission_active"] is True
    assert (await page(flow, frueh["slug"]))["registration_summary"]["admission_active"] is False


@pytest.mark.asyncio
async def test_geloeschtes_konto_steht_ohne_bild_und_ohne_namen(flow):
    from services.account_erasure import _registrations, anonymized_account_update

    event = await stored_event(flow, "lan-geloescht")
    weg = await person(flow, "weg")
    halb = await person(flow, "halb")
    await registration(flow, event, weg)
    await registration(flow, event, halb)
    now = now_utc().isoformat()
    # Das ganze Konto gelöscht (wie die DSGVO-Löschung): Profil zu, Bild weg, Anmeldung überschrieben.
    await flow.db.users.update_one({"id": weg["id"]}, anonymized_account_update(now))
    await _registrations(flow.db, weg["id"], now)
    # Nur die Anmeldung anonymisiert, das Konto steht (noch) mit Bild da: trotzdem kein Bild an der Zeile.
    await flow.db.event_registrations.update_one({"user_id": halb["id"]}, {"$set": {"anonymized_at": now, "display_name": "Gelöschter User"}})

    bleibt = await person(flow, "bleibt")
    await registration(flow, event, bleibt)
    # An der Tür Eingetragene, deren Name nach der Frist geschwärzt ist, sind kein gelöschtes Konto.
    await registration(flow, event, None, status="checked_in", walk_in=True, display_name="Teilnehmer", anonymized_at=now)

    for viewer in (None, await flow.add_user(role="tournament_admin", name="leitung")):
        flow.act_as(viewer)
        res = await flow.get(f"/api/events/{event['slug']}")
        rows = by_user(res.json()["registrations"])
        assert rows[weg["id"]]["avatar_url"] is None and rows[weg["id"]]["display_name"] == "Gelöschter User"
        assert rows[halb["id"]]["avatar_url"] is None
        assert face("weg") not in res.text and face("halb") not in res.text
        # Gelöscht (#2676): ein Kennzeichen statt der Anfangsbuchstaben „GU“ - Web und App zeigen ein neutrales Symbol.
        assert rows[weg["id"]]["deleted"] is True and rows[halb["id"]]["deleted"] is True
        assert "deleted" not in rows[bleibt["id"]]
        for row in rows.values():
            if row["display_name"] == "Teilnehmer":
                assert "deleted" not in row, "die Tür ist kein gelöschtes Konto"


@pytest.mark.asyncio
async def test_vereinsinternes_unterevent_und_speziallink_gleiche_regel(flow):
    messe = await stored_event(flow, "messe-gesichter", show_participants=False, has_registration=False)
    lan = await stored_event(flow, "lan-intern-gesichter", visibility="members", parent_event_id=messe["id"])
    offen = await person(flow, "offen", member=True)
    zu = await person(flow, "zu", public=False, member=True)
    await registration(flow, lan, offen)
    await registration(flow, lan, zu, plus=1)

    # Fremde sehen das Unter-Event nicht - und über das Haupt-Event kommt keine Zeile, kein Bild heraus.
    flow.act_as(None)
    assert (await flow.get(f"/api/events/{lan['slug']}")).status_code == 403
    res = await flow.get(f"/api/events/{messe['slug']}")
    assert res.status_code == 200 and res.json()["registrations"] == []
    assert face("offen") not in res.text and face("zu") not in res.text

    # Ein Mitglied und der Speziallink des Unter-Events: dieselbe Liste, dieselbe Regel, nichts Zusätzliches.
    token = new_access_token()
    await flow.db.access_links.insert_one({
        "id": new_id(), "target_type": "event", "target_id": lan["id"], "grants": ["view"], "token_hash": hash_access_token(token),
        "expires_at": None, "max_uses": None, "use_count": 0, "user_id": None, "email": None, "note": None, "is_active": True,
    })
    views = {"mitglied": (await person(flow, "schauend", member=True), {}), "speziallink": (None, {"access": token})}
    for label, (viewer, params) in views.items():
        flow.act_as(viewer)
        res = await flow.get(f"/api/events/{lan['slug']}", params=params)
        assert res.status_code == 200, f"{label}: {res.text}"
        rows = by_user(res.json()["registrations"])
        assert rows[offen["id"]]["avatar_url"] == face("offen"), label
        assert rows[zu["id"]]["avatar_url"] is None and rows[zu["id"]]["seat_count"] == 2, label
        assert face("zu") not in res.text, label
        for row in rows.values():
            assert set(row) <= PUBLIC_KEYS, f"{label}: zu viel in {sorted(set(row) - PUBLIC_KEYS)}"


@pytest.mark.asyncio
async def test_eigene_anmeldung_und_verwaltungsliste_bleiben_wie_sie_sind(flow):
    """Das Bild gehört nur zur Teilnehmerliste: die eigene Anmeldung und die Liste der Verwaltung tragen kein neues Feld."""
    event = await stored_event(flow, "lan-eigene")
    ich = await person(flow, "ich")
    await registration(flow, event, ich)
    flow.act_as(ich)
    data = await page(flow, event["slug"])
    assert "avatar_url" not in data["own_registration"]
    flow.act_as(await flow.add_user(role="tournament_admin", name="leitung"))
    listed = await flow.get(f"/api/events/{event['id']}/registrations")
    assert listed.status_code == 200, listed.text
    assert all("avatar_url" not in row for row in listed.json()["registrations"])
