"""Erfolge neu, Stufe 5 (#2743), Nachprüfung: das Teilen-Bild blockiert den Server nicht (Thread, höchstens zwei zugleich,
Zwischenspeicher vorher), der Vereinsname steht exakt da („THE LION SQUAD - eSPORTS“, kein Großschreiben), das Motiv
fällt wie im Profil auf das der Gruppe zurück, Kicker und Rückfall-Text stimmen, und „Erfolg der Woche“ zeigt das Bild
auch mit einer gespeicherten Gestaltung ohne {image}."""
import asyncio
import pathlib
import sys
import threading
import time

import pytest
import pytest_asyncio
from PIL import ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
import badges  # noqa: E402
from services import achievement_share as share  # noqa: E402
from services import achievement_visibility as visibility  # noqa: E402
from services import discord_design  # noqa: E402

CLUB = "THE LION SQUAD - eSPORTS"
BASE = {"award_id": "x", "name": "Spielmacher V", "description": "500 Matches gespielt.", "group_name": "Spielmacher", "points": 60,
        "earned_at": "2026-12-02T18:00:00+00:00", "holders": 3, "percent": 4.2, "user": {"id": "u1", "display_name": "Anna"},
        "art": "gamepad", "icon": "gamepad-2", "material": "gold", "material_name": "Gold", "material_color": "#FFD700", "rank": 5}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        await badges.seed_badges()
        visibility.reset_rarity_cache()
        yield instance
    finally:
        visibility.reset_rarity_cache()
        await shutdown()


def drawn_texts(monkeypatch, render, payload) -> list[str]:
    """Alle Texte, die ein Zeichner auf die Karte schreibt."""
    texts: list[str] = []
    original = ImageDraw.ImageDraw.text

    def spy(self, xy, text, *args, **kwargs):
        texts.append(str(text))
        return original(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy)
    render(payload)
    monkeypatch.setattr(ImageDraw.ImageDraw, "text", original)
    return texts


# ------------------------------------------------------------------ Vereinsname

@pytest.mark.parametrize("render", [share.render_card, share.render_classic_card], ids=["medaille", "rueckfall"])
def test_vereinsname_exakt_ohne_grossschreiben(monkeypatch, render):
    texts = drawn_texts(monkeypatch, render, {**BASE, "club_name": CLUB})
    assert CLUB in texts, texts
    assert not any("ESPORTS" in text for text in texts), "das „e“ bleibt klein"
    # Ohne Branding: der volle Name, keine Kurzform.
    assert CLUB in drawn_texts(monkeypatch, render, {**BASE, "club_name": None})


@pytest.mark.asyncio
async def test_vereinsname_im_payload_ohne_branding(flow):
    anna = await flow.add_user(name="anna")
    await flow.db.users.update_one({"id": anna["id"]}, {"$set": {"privacy_public_profile": True}})
    assert await badges.award_achievement(anna["id"], "matches_played_1")
    award = await flow.db.user_achievements.find_one({"user_id": anna["id"]}, {"_id": 0, "id": 1})
    await flow.db.settings.delete_one({"id": "branding"})
    assert (await share.share_payload(flow.db, award["id"]))["club_name"] == CLUB


# ------------------------------------------------------------------ Texte der Karte

def test_rueckfall_sagt_erfolg_freigeschaltet(monkeypatch):
    texts = drawn_texts(monkeypatch, share.render_classic_card, BASE)
    assert "ERFOLG FREIGESCHALTET" in texts and "ACHIEVEMENT FREIGESCHALTET" not in texts


def test_kicker_entfaellt_wenn_er_dem_namen_gleicht(monkeypatch):
    lion = {**BASE, "name": "Ehrenlöwe", "group_name": "Ehrenlöwe", "material": "legendary", "material_name": "Legendär",
            "scene_id": "sbee44c"}
    texts = drawn_texts(monkeypatch, share.render_card, lion)
    assert "Ehrenlöwe" in texts and "EHRENLÖWE" not in texts, texts
    # Verschieden: der Kicker bleibt.
    assert "SPIELMACHER" in drawn_texts(monkeypatch, share.render_card, BASE)


@pytest.mark.asyncio
async def test_motiv_faellt_auf_das_der_gruppe_zurueck(flow):
    anna = await flow.add_user(name="anna")
    await flow.db.users.update_one({"id": anna["id"]}, {"$set": {"privacy_public_profile": True}})
    tier = await flow.db.achievements.find_one({"code": "matches_played_1"}, {"_id": 0})
    await flow.db.achievements.update_one({"code": "matches_played_1"}, {"$unset": {"art": ""}})
    await flow.db.achievement_groups.update_one({"code": tier["group_code"]}, {"$set": {"art": "gamepad"}})
    assert await badges.award_achievement(anna["id"], "matches_played_1")
    award = await flow.db.user_achievements.find_one({"user_id": anna["id"]}, {"_id": 0, "id": 1})
    assert (await share.share_payload(flow.db, award["id"]))["art"] == "gamepad"


# ------------------------------------------------------------------ Server bleibt frei

@pytest.mark.asyncio
async def test_teilen_bild_blockiert_den_server_nicht(flow, monkeypatch):
    from services.share_image_cache import share_images

    anna = await flow.add_user(name="anna")
    await flow.db.users.update_one({"id": anna["id"]}, {"$set": {"privacy_public_profile": True}})
    assert await badges.award_achievement(anna["id"], "matches_played_1")
    award_id = (await flow.db.user_achievements.find_one({"user_id": anna["id"]}, {"_id": 0, "id": 1}))["id"]
    share_images.clear()
    lock = threading.Lock()
    state = {"now": 0, "max": 0, "calls": 0}

    def slow(payload):
        with lock:
            state["now"] += 1
            state["calls"] += 1
            state["max"] = max(state["max"], state["now"])
        time.sleep(0.6)
        with lock:
            state["now"] -= 1
        return b"\x89PNG-test"

    monkeypatch.setattr(share, "render_card", slow)
    gaps = [0.0]
    done = asyncio.Event()

    async def ticker():
        last = time.perf_counter()
        while not done.is_set():
            await asyncio.sleep(0.01)
            now = time.perf_counter()
            gaps.append(now - last)
            last = now

    flow.act_as(None)
    # Aufwärmen (Importe, Seltenheit) - gemessen wird nur das Zeichnen.
    assert (await flow.get(f"/api/achievements/award/{award_id}")).status_code == 200
    task = asyncio.create_task(ticker())
    try:
        replies = await asyncio.gather(*[flow.get(f"/api/achievements/share/{award_id}.png") for _ in range(4)])
    finally:
        done.set()
        await task
    assert [reply.status_code for reply in replies] == [200] * 4
    # Ein Bild braucht hier 0,6 s - liefe es im Event-Loop, stünde der so lange still. Die Grenze 0,4 s lässt dem
    # langsamen CI-Runner Luft (dort lag eine Lücke schon bei 0,151 s) und erkennt Blockieren trotzdem sicher.
    assert max(gaps) < 0.4, f"der Event-Loop stand {max(gaps):.2f} s still"
    assert state["max"] <= 2, "höchstens zwei Bilder zugleich"
    # Danach aus dem Zwischenspeicher - ohne neu zu zeichnen.
    calls = state["calls"]
    assert (await flow.get(f"/api/achievements/share/{award_id}.png")).content == b"\x89PNG-test"
    assert state["calls"] == calls
    share_images.clear()


# ------------------------------------------------------------------ Discord-Gestaltung

def test_erfolg_der_woche_zeigt_das_bild_auch_ohne_platzhalter_in_der_gestaltung():
    values = {"achievement": "Erstes Match", "material_color": "#A0703C", "image": "https://lionsquad.example/api/achievements/share/a1.png",
              "link": "https://lionsquad.example/achievements", "group": "Erfolge"}
    saved = {"title": "{achievement}", "url": "{link}", "color": "{material_color}"}
    embed = discord_design.render("achievement_week", saved, values)["embed"]
    assert embed["image"]["url"] == values["image"], "eine ältere Gestaltung ohne {image} zeigt das Bild trotzdem"
    off = discord_design.render("achievement_week", {**saved, "image": False}, values)["embed"]
    assert "image" not in off, "„image“: false schaltet es ab"
    assert discord_design.validate("achievement_week", {**saved, "image": False}) == []
    # Ohne Bild-Wert bleibt das Feld leer, andere Arten bekommen kein Bild geschenkt.
    assert "image" not in discord_design.render("achievement_week", saved, {**values, "image": ""})["embed"]
    assert "image" not in discord_design.render("ranking", {"title": "x"}, {"image": values["image"]})["embed"]
