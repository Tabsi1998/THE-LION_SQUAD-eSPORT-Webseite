"""Erfolge neu, Stufe 5 (#2743): das Teilen-Bild mit der echten Medaille - je Material, Wappen bei Legendär, Szene bei
Geheim (nur für wen, der ihn selbst gefunden hat), Rückfall auf den alten Stil, Discord (Erfolg der Woche und Gratulation,
nur mit Attrappen - nie eine echte Sendung) und die Zwischenspeicher-Regeln."""
import io
import pathlib
import sys

import pytest
import pytest_asyncio
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
import badges  # noqa: E402
from services import achievement_art as art  # noqa: E402
from services import achievement_share as share  # noqa: E402
from services import achievement_visibility as visibility  # noqa: E402

COIN = ("wood", "iron", "bronze", "silver", "gold", "platinum")
TOKEN = "test" * 6 + ".fake." + "token" * 8
DISCORD_ID = "200000000000000001"
BASE = {"award_id": "x", "name": "Spielmacher V", "description": "500 Matches gespielt.", "group_name": "Spielmacher", "points": 60,
        "earned_at": "2026-12-02T18:00:00+00:00", "holders": 3, "percent": 4.2, "user": {"id": "u1", "display_name": "Anna"},
        "club_name": "THE LION SQUAD", "art": "gamepad", "icon": "gamepad-2"}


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


def _png(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    assert image.format == "PNG" and image.size == (1200, 630), "Format der Link-Vorschau bleibt"
    return image.convert("RGB")


def _scene(kind: str, code: str | None = None) -> str:
    groups = {g["code"]: g for g in __import__("achievement_catalog").ACHIEVEMENT_GROUPS if g.get("scene_id")}
    if code:
        return groups[code]["scene_id"]
    return next(sid for sid, s in art.manifest()["scenes"].items() if s["kind"] == kind)


def _payload(material: str, **extra) -> dict:
    from achievement_catalog import MATERIALS

    info = MATERIALS[material]
    return {**BASE, "material": material, "material_name": info["name"], "material_color": info["color"], **extra}


# ------------------------------------------------------------------ Bild je Art

def test_jede_medaille_hat_ihr_bild_und_steht_gross_im_teilen_bild():
    data = art.manifest()
    assert data and data["canvas_px"] == 560 and data["medal_px"] == 420
    seen = set()
    for material in (*COIN, "diamond"):
        medal = art.medal_image(_payload(material))
        assert medal is not None and medal.size == (560, 560), material
        center = medal.getpixel((280, 280))
        assert center[3] == 255, f"{material}: die Medaille füllt die Mitte"
        seen.add(medal.tobytes()[:: 997])
        card = _png(share.render_card(_payload(material)))
        assert card.tobytes() != _png(share.render_classic_card(_payload(material))).tobytes(), f"{material}: neue Karte"
        # Die Medaille sitzt links groß (Mitte 300|315), rechts steht der Text.
        bright = sum(1 for x in range(120, 481, 6) for y in range(130, 501, 6) if max(card.getpixel((x, y))) > 140)
        assert bright > 400, f"{material}: Medaille groß sichtbar ({bright})"
    assert len(seen) == 7, "jedes Material sieht anders aus"


def test_motiv_wie_im_web_gewaehlt():
    # Motiv der Gruppe, sonst Motiv zum Symbol (auch als Alias), sonst Lucide-Symbol, unbekannt der Pokal.
    assert art.motif_file("coin", "gamepad", "x") == "motif/coin/gamepad.webp"
    assert art.motif_file("gem", "nicht-da", "trophy") == "motif/gem/champion.webp", "Alias trophy → champion"
    icon = sorted(art.manifest()["motifs"]["icons"])[0]
    assert art.motif_file("coin", "nicht-da", icon) == f"icon/coin/{icon}.webp"
    assert art.motif_file("coin", "nicht-da", "gibt-es-auch-nicht") == "icon/coin/_fallback.webp"
    assert art._icon_name("CalendarClock") == "calendar-clock" and art._icon_name(" bar_chart 3") == "bar-chart-3"
    # Eingefärbt wird multipliziert: Weiß wird zur Materialfarbe, die dunklen Details (Knöpfe am Controller) bleiben dunkler.
    probe = Image.new("RGBA", (2, 1), (255, 255, 255, 255))
    probe.putpixel((1, 0), (115, 115, 115, 255))
    tinted = art._tinted(probe, "#FFF0B0")
    assert tinted.getpixel((0, 0)) == (255, 240, 176, 255) and tinted.getpixel((1, 0))[0] < 120
    # Alle Dateien aus dem Manifest liegen da.
    missing = [rel for rel in art.manifest()["files"] if not (art.ART_DIR / rel).is_file()]
    assert missing == []


def test_legendaer_mit_wappen_und_glut_ohne_schriftzug():
    lion = _scene("legendary", "ehrenloewe")
    payload = _payload("legendary", scene_id=lion, name="Ehrenlöwe", group_name="Ehrenlöwe")
    medal = art.medal_image(payload)
    assert medal is not None and medal.getpixel((280, 280))[3] == 255
    look = share._look(payload)
    assert look["label"] is None, "kein Schriftzug „Legendär“"
    card = _png(share.render_card(payload))
    # Flammen-Rahmen: unten glühend rot-orange, oben golden.
    bottom, top = card.getpixel((600, 606)), card.getpixel((600, 24))
    assert bottom[0] > 150 and bottom[0] > bottom[2] + 80, bottom
    assert top[0] > 150 and top[1] > 120, top
    # Ohne Wappen im Register: Rückfall.
    assert art.medal_image(_payload("legendary", scene_id="s000000")) is None


def test_band_mit_jahreszahl_schreibt_der_server():
    crests = {sid: s for sid, s in art.manifest()["scenes"].items() if s["kind"] == "legendary" and s.get("mark")}
    assert {s["mark"]["kind"] for s in crests.values()} == {"year", "award_year"}
    by_year = next(sid for sid, s in crests.items() if s["mark"]["kind"] == "year")
    with_year = art.medal_image(_payload("legendary", scene_id=by_year, band_year="2025"))
    without = art.medal_image(_payload("legendary", scene_id=by_year))
    assert with_year.tobytes() != without.tobytes(), "Jahreszahl statt Stern im Band"
    by_award = next(sid for sid, s in crests.items() if s["mark"]["kind"] == "award_year")
    first = art.medal_image(_payload("legendary", scene_id=by_award), award_year="2026")
    second = art.medal_image(_payload("legendary", scene_id=by_award), award_year="2027")
    assert first.tobytes() != second.tobytes()
    assert share._award_year("2026-12-31T23:30:00+00:00") == "2027", "Jahr in Wien"


def test_geheim_mit_szene():
    snow = _scene("secret", "snow_king")
    payload = _payload("hidden", scene_id=snow, hidden=True)
    assert art.medal_image(payload) is not None
    assert share._look(payload)["label"] == "Geheim"
    _png(share.render_card(payload))
    # Eine Legendär-Kennung zählt nicht als Szene (und umgekehrt).
    assert art.medal_image(_payload("hidden", scene_id=_scene("legendary", "ehrenloewe"))) is None


# ------------------------------------------------------------------ Rückfall

def test_rueckfall_auf_den_alten_stil(monkeypatch):
    payload = _payload("gold")
    classic = share.render_classic_card(payload)
    # Nur diesen Ersatz zurücknehmen: ``monkeypatch.undo()`` nähme auch die feste Uhr der Datums-Texte (conftest) mit -
    # dann trüge der Rückfall ab 2027 die Jahreszahl und gliche dem alten Stil nicht mehr (#2672).
    with monkeypatch.context() as patch:
        patch.setattr(art, "medal_image", lambda *_a, **_k: None)
        assert share.render_card(payload) == classic, "ohne Medaille der alte Stil"

    def broken(*_a, **_k):
        raise RuntimeError("kaputt")

    monkeypatch.setattr(share, "_medal_card", broken)
    assert share.render_card(payload) == classic, "Fehler beim Zeichnen: alter Stil statt gar keinem Bild"


def test_rueckfall_ohne_manifest(monkeypatch, tmp_path):
    art.manifest.cache_clear(), art._motifs.cache_clear(), art._layer.cache_clear()
    monkeypatch.setattr(art, "ART_DIR", tmp_path)
    try:
        assert art.manifest() is None and art.medal_image(_payload("gold")) is None
        assert share.render_card(_payload("gold")) == share.render_classic_card(_payload("gold"))
    finally:
        monkeypatch.undo()
        art.manifest.cache_clear(), art._motifs.cache_clear(), art._layer.cache_clear()
    assert art.manifest() is not None


# ------------------------------------------------------------------ Sichtbarkeit

async def _public(flow, name: str) -> dict:
    user = await flow.add_user(name=name)
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {"privacy_public_profile": True}})
    return user


async def _award(flow, user_id: str, code: str) -> str:
    assert await badges.award_achievement(user_id, code)
    return (await flow.db.user_achievements.find_one({"user_id": user_id, "tier_code": code}, {"_id": 0, "id": 1}))["id"]


async def _secret_tier(flow) -> dict:
    group = await flow.db.achievement_groups.find_one({"code": "snow_king"}, {"_id": 0})
    assert group and group.get("hidden") and group.get("scene_id")
    return await flow.db.achievements.find_one({"group_code": "snow_king"}, {"_id": 0}, sort=[("rank", 1)])


@pytest.mark.asyncio
async def test_geheim_nur_fuer_wer_ihn_gefunden_hat(flow):
    tier = await _secret_tier(flow)
    anna = await _public(flow, "anna")
    bert = await _public(flow, "bert")
    carla = await _public(flow, "carla")
    award_id = await _award(flow, anna["id"], tier["code"])
    await _award(flow, carla["id"], tier["code"])
    visibility.reset_rarity_cache()

    # Nicht gefunden: weder Gäste noch Crawler noch angemeldete Fremde sehen Karte oder Daten.
    for who in (None, bert):
        flow.act_as(who)
        assert (await flow.get(f"/api/achievements/award/{award_id}")).status_code == 404
        assert (await flow.get(f"/api/achievements/share/{award_id}.png")).status_code == 404
    flow.act_as(None)
    assert (await flow.get(f"/api/seo/meta?path=/achievements/a/{award_id}")).status_code == 404
    assert await share.share_payload(flow.db, award_id) is None

    # Gefunden: die Person selbst (und wer ihn auch gefunden hat) - mit Szene, nie zwischengespeichert.
    for who in (anna, carla):
        flow.act_as(who)
        data = await flow.get(f"/api/achievements/award/{award_id}")
        assert data.status_code == 200 and data.json()["scene_id"] == _scene("secret", "snow_king")
        assert data.headers["cache-control"] == "private, no-store"
        res = await flow.get(f"/api/achievements/share/{award_id}.png")
        assert res.status_code == 200 and res.headers["content-type"] == "image/png"
        assert res.headers["cache-control"] == "private, no-store", "nie öffentlich zwischenspeichern (Cloudflare)"
        _png(res.content)
    payload = await share.share_payload(flow.db, award_id, anna)
    assert payload["hidden"] is True and art.medal_image(payload) is not None, "die Szene steht im Bild"

    # Profil privat: auch die Person selbst bekommt keine Teilen-Karte (wie bei allen Erfolgen).
    await flow.db.users.update_one({"id": anna["id"]}, {"$set": {"privacy_public_profile": False}})
    flow.act_as(anna)
    assert (await flow.get(f"/api/achievements/share/{award_id}.png")).status_code == 404


@pytest.mark.asyncio
async def test_oeffentliche_karte_bleibt_oeffentlich_zwischenspeicherbar(flow):
    anna = await _public(flow, "anna")
    award_id = await _award(flow, anna["id"], "matches_played_1")
    neg_id = await _award(flow, anna["id"], "neg_dispute")
    flow.act_as(None)
    res = await flow.get(f"/api/achievements/share/{award_id}.png")
    assert res.status_code == 200 and res.headers["cache-control"] == "public, max-age=300"
    _png(res.content)
    flow.act_as(anna)
    assert (await flow.get(f"/api/achievements/share/{neg_id}.png")).status_code == 404, "Negatives nie - auch nicht für sich selbst"


@pytest.mark.asyncio
async def test_legendaer_traegt_das_jahr_der_saison(flow):
    anna = await _public(flow, "anna")
    award_id = await _award(flow, anna["id"], "ehrenloewe_1")
    payload = await share.share_payload(flow.db, award_id)
    assert payload["scene_id"] == _scene("legendary", "ehrenloewe") and "band_year" not in payload
    _png(share.render_card(payload))


# ------------------------------------------------------------------ Discord (nur Attrappen)

class FakeBot:
    def __init__(self):
        self.dms: list[dict] = []

    async def send_dm(self, discord_user_id, embed, buttons=None, image=None):
        self.dms.append({"to": discord_user_id, "embed": embed, "image": image})
        return {"ok": True, "message_id": f"d{len(self.dms)}"}


async def _discord_ready(flow, monkeypatch) -> FakeBot:
    from services import discord_runtime

    fake = FakeBot()
    monkeypatch.setattr(discord_runtime.bot, "send_dm", fake.send_dm)

    async def fake_apply():
        return True

    monkeypatch.setattr(discord_runtime.bot, "apply_settings", fake_apply)
    admin = await flow.add_user(role="superadmin", name="admin")
    flow.act_as(admin)
    res = await flow.put("/api/settings/discord", json={"bot_token": TOKEN, "bot_enabled": True})
    assert res.status_code == 200, res.text
    flow.act_as(None)
    return fake


@pytest.mark.asyncio
async def test_erfolg_der_woche_zeigt_das_teilen_bild(flow, monkeypatch):
    from services import discord_embeds

    anna = await _public(flow, "anna")
    award_id = await _award(flow, anna["id"], "matches_played_1")
    doc = {"award": {"award_id": award_id, "name": "Erstes Match", "material_name": "Holz", "material_color": "#A0703C", "holders": 1, "percent": 100,
                     "user": {"username": "anna", "display_name": "anna"}}}
    embed = discord_embeds.achievement_week_embed(doc, "https://lionsquad.example", share_image=True)
    assert embed["image"]["url"] == f"https://lionsquad.example/api/achievements/share/{award_id}.png"
    assert "image" not in discord_embeds.achievement_week_embed(doc, "https://lionsquad.example"), "ohne Prüfung kein Bild"
    assert "image" not in discord_embeds.achievement_week_embed({"award": None}, "https://lionsquad.example")

    # Der echte Weg prüft die Freigabe: öffentlich → Bild; Profil privat → kein Bild.
    async def week(db, now=None):
        return doc

    monkeypatch.setattr(visibility, "achievement_of_week", week)
    values, _rows = await discord_embeds.context(flow.db, "achievement_week")
    assert values["image"].endswith(f"/api/achievements/share/{award_id}.png")
    await flow.db.users.update_one({"id": anna["id"]}, {"$set": {"privacy_public_profile": False}})
    values, _rows = await discord_embeds.context(flow.db, "achievement_week")
    assert values["image"] == ""


@pytest.mark.asyncio
async def test_gratulation_bekommt_das_bild(flow, monkeypatch):
    from services import achievement_queue, discord_dm

    fake = await _discord_ready(flow, monkeypatch)
    anna = await _public(flow, "anna")
    await flow.db.platform_links.insert_one({"id": "l-anna", "user_id": anna["id"], "platform": "discord", "external_id": DISCORD_ID, "handle": "anna"})
    award_id = await _award(flow, anna["id"], "matches_played_1")

    # Jedes Material, nicht nur Legendär: öffentlich teilbar → Bild über die Adresse.
    meta = await achievement_queue._share_card(anna["id"], {"tier_code": "matches_played_1", "material": "wood"})
    assert meta == {"share_award_id": award_id}
    note = {"id": "n1", "user_id": anna["id"], "kind": "achievement", "title": "Erfolg", "body": "Holz", "url": "/profile?tab=achievements",
            "meta": {"awards": [{"name": "Erstes Match", "points": 5}], "top": {"material": "wood"}, **meta}}
    assert await discord_dm.send_discord_dm_for_notification(note, "achievements") == 1
    sent = fake.dms[-1]
    assert sent["embed"]["image"]["url"].endswith(f"/api/achievements/share/{award_id}.png") and sent["image"] is None

    # Geheim gefunden: keine Adresse für alle - die Karte mit der Szene kommt als Anhang nur an die Person.
    tier = await _secret_tier(flow)
    secret_id = await _award(flow, anna["id"], tier["code"])
    meta = await achievement_queue._share_card(anna["id"], {"tier_code": tier["code"], "material": "hidden"})
    assert meta == {"share_secret_award_id": secret_id}
    content = discord_dm.achievement_content({"meta": {**meta, "top": {"material": "hidden"}}}, "Anna")
    assert "image_path" not in content and content["secret_award_id"] == secret_id
    note = {**note, "id": "n2", "meta": {"awards": [{"name": "Geheim", "points": 40}], "top": {"material": "hidden"}, **meta}}
    assert await discord_dm.send_discord_dm_for_notification(note, "achievements") == 1
    sent = fake.dms[-1]
    assert sent["embed"]["image"] == {"url": "attachment://erfolg.png"}
    _png(sent["image"])
    assert "/api/achievements/share/" not in str(sent["embed"]), "keine öffentliche Adresse für Geheimes"

    # Nicht mehr sichtbar (Profil privat): Gratulation ohne Bild.
    await flow.db.users.update_one({"id": anna["id"]}, {"$set": {"privacy_public_profile": False}})
    assert await achievement_queue._share_card(anna["id"], {"tier_code": tier["code"], "material": "hidden"}) == {}
    assert await discord_dm.send_discord_dm_for_notification({**note, "id": "n3"}, "achievements") == 1
    assert "image" not in fake.dms[-1]["embed"] and fake.dms[-1]["image"] is None
