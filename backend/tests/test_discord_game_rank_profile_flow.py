"""Spiel-Ränge im Profil (#2243 Teil 2): die Rangrollen des verknüpften Discord-Kontos stehen im öffentlichen Profil -
je Spiel der höchste Rang mit dem Emoji des Servers als Emblem (Top 2 als GIF), einmal lokal abgelegt. Nur verknüpfte
Konten, nur wo Discord im Profil sichtbar ist und der Schalter an ist; nicht mehr am Server heißt keine Ränge."""
import pathlib
import sys
from types import SimpleNamespace

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import discord_game_ranks as ranks  # noqa: E402

MAIN = "600000000000000001"
PAULA, FREMD = "700000000000000001", "700000000000000002"


PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 16
GIF = b"GIF89a" + b"0" * 16


class FakeEmoji(SimpleNamespace):
    reads = 0

    async def read(self):
        FakeEmoji.reads += 1
        if self.data is None:
            raise RuntimeError("weg")
        return self.data


def emoji(name, emoji_id, animated=False, data=None):
    return FakeEmoji(name=name, id=emoji_id, animated=animated, available=True, data=(GIF if animated else PNG) if data is None else data)


@pytest.fixture(autouse=True)
def uploads(tmp_path, monkeypatch):
    import storage

    folder = tmp_path / "public"
    monkeypatch.setattr(storage, "PUBLIC_UPLOAD_DIR", folder)
    return folder


EMOJIS = [emoji("V_Rank_Radiant", 801), emoji("V_Rank_Radiant_anim", 802, True), emoji("LoL_Rank_Gold", 803)]


def member(*role_names):
    return SimpleNamespace(roles=[SimpleNamespace(name=name) for name in role_names])


class FakeGuild:
    def __init__(self, members, *, chunked=True, guild_id=MAIN):
        self.id = int(guild_id)
        self.members = members
        self.chunked = chunked
        self.emojis = EMOJIS

    def get_member(self, member_id):
        return self.members.get(str(member_id))


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


@pytest.mark.asyncio
async def test_eintraege_je_spiel_hoechster_rang_mit_lokal_abgelegtem_emblem(uploads):
    entries = await ranks.profile_entries(["LoL_Gold Rang", "V_Gold Rang", "V_Radiant Rang", "Mitglied", "Löwenrang · Jungtier"], EMOJIS)
    assert [(e["code"], e["rank"], e["top"]) for e in entries] == [("V", "Radiant", True), ("LoL", "Gold", False)]
    # Top 2: das animierte Emoji als GIF; sonst das statische als PNG - abgelegt unter den öffentlichen Uploads.
    assert entries[0]["emblem_url"] == "/api/static/uploads/discord-emoji-802.gif"
    assert entries[1]["emblem_url"] == "/api/static/uploads/discord-emoji-803.png"
    assert (uploads / "discord-emoji-802.gif").read_bytes() == GIF
    assert (uploads / "discord-emoji-803.png").read_bytes() == PNG
    # Liegt das Bild schon da, wird nichts mehr geladen.
    before = FakeEmoji.reads
    await ranks.profile_entries(["V_Radiant Rang"], EMOJIS)
    assert FakeEmoji.reads == before
    # Ohne Emoji am Server: der Rang ohne Bild.
    entries = await ranks.profile_entries(["RL_Grand-Champion Rang"], EMOJIS)
    assert entries[0]["emblem_url"] == ""
    assert await ranks.profile_entries([], EMOJIS) == []


@pytest.mark.asyncio
async def test_kaputtes_oder_fehlendes_bild_gibt_den_rang_ohne_emblem(uploads):
    # Kein Bild (Fehler beim Laden), kein PNG trotz Endung, zu groß: nichts abgelegt, der Rang steht ohne Bild da.
    for emoji_id, data in ((901, None), (902, b"<html>"), (903, b"GIF8" + b"0" * ranks.EMBLEM_MAX_BYTES)):
        broken = FakeEmoji(name="V_Rank_Radiant_anim", id=emoji_id, animated=True, available=True, data=data)
        entries = await ranks.profile_entries(["V_Radiant Rang"], [broken])
        assert entries[0]["emblem_url"] == ""
    assert not uploads.exists() or not any(uploads.iterdir())


def test_profil_nimmt_den_hoechsten_rang_ueber_alle_server_und_nur_eigene_bilder():
    link = {"game_ranks": {
        "1": [{"code": "LoL", "game": "League of Legends", "rank": "Gold", "index": 3, "emblem_url": "https://evil.example/x.png"}],
        "2": [{"code": "LoL", "game": "League of Legends", "rank": "Master", "index": 7,
               "emblem_url": "/api/static/uploads/discord-emoji-../geheim.png"},
              {"code": "V", "game": "Valorant", "rank": "Radiant", "index": 8, "top": True,
               "emblem_url": "/api/static/uploads/discord-emoji-802.gif"},
              {"code": "XX", "game": "Unbekannt", "rank": "?", "index": 1}],
    }}
    assert ranks.profile_ranks(link) == [
        {"code": "V", "game": "Valorant", "rank": "Radiant", "top": True, "emblem_url": "/api/static/uploads/discord-emoji-802.gif"},
        {"code": "LoL", "game": "League of Legends", "rank": "Master", "top": False, "emblem_url": ""},
    ]
    assert ranks.profile_ranks(None) == []
    # Fremde Adressen und fremde Dateien kommen nie ins Profil.
    assert ranks.profile_ranks({"game_ranks": {"1": link["game_ranks"]["1"]}})[0]["emblem_url"] == ""


async def linked_person(flow, *, visibility="public"):
    paula = await flow.add_user(name="paula")
    await flow.db.users.update_one({"id": paula["id"]}, {"$set": {
        "privacy_public_profile": True, "discord_name": "paula", "platform_verified": {"discord": True},
        "profile_visibility": {"discord": visibility}}})
    await flow.db.platform_links.insert_one({"id": "link-paula", "user_id": paula["id"], "platform": "discord", "external_id": PAULA,
                                             "handle": "paula"})
    return paula


@pytest.mark.asyncio
async def test_abgleich_schreibt_nur_verknuepfte_und_raeumt_beim_verlassen_ab(flow):
    await linked_person(flow)
    guild = FakeGuild({PAULA: member("V_Radiant Rang", "Mitglied"), FREMD: member("V_Gold Rang")})
    result = await ranks.sync_profiles(flow.db, [guild], {PAULA: "user-paula"})
    assert result == 1
    link = await flow.db.platform_links.find_one({"external_id": PAULA}, {"_id": 0})
    assert [e["rank"] for e in link["game_ranks"][MAIN]] == ["Radiant"]
    # Unverändert: kein Schreiben.
    result = await ranks.sync_profiles(flow.db, [guild], {PAULA: "user-paula"})
    assert result == 0
    # Ohne vollständige Mitgliederliste bleibt der bisherige Stand, wenn die Person nicht im Speicher ist.
    result = await ranks.sync_profiles(flow.db, [FakeGuild({}, chunked=False)], {PAULA: "user-paula"})
    assert result == 0
    # Nicht mehr am Server (vollständige Liste): keine Ränge.
    result = await ranks.sync_profiles(flow.db, [FakeGuild({})], {PAULA: "user-paula"})
    assert result == 1
    link = await flow.db.platform_links.find_one({"external_id": PAULA}, {"_id": 0})
    assert link["game_ranks"] == {}
    # Unverknüpfte Konten bekommen nichts.
    assert await flow.db.platform_links.count_documents({"external_id": FREMD}) == 0


@pytest.mark.asyncio
async def test_rollenwechsel_zieht_sofort_nach_und_ohne_verknuepfung_nichts(flow):
    await linked_person(flow)
    result = await ranks.remember_member(flow.db, MAIN, PAULA, ["LoL_Gold Rang"], EMOJIS)
    assert result is True
    result = await ranks.remember_member(flow.db, MAIN, FREMD, ["LoL_Gold Rang"], EMOJIS)
    assert result is False
    link = await flow.db.platform_links.find_one({"external_id": PAULA}, {"_id": 0})
    assert link["game_ranks"][MAIN][0]["emblem_url"] == "/api/static/uploads/discord-emoji-803.png"


@pytest.mark.asyncio
async def test_rollenwechsel_auf_server_ausserhalb_des_abgleichs_bleibt_aussen_vor(flow):
    await linked_person(flow)
    other = "600000000000000099"
    await flow.db.discord_guilds.insert_many([{"guild_id": MAIN, "role": "main"},
                                              {"guild_id": other, "role": "sub", "enabled": False}])
    result = await ranks.remember_member(flow.db, other, PAULA, ["LoL_Gold Rang"], EMOJIS, guild_ids=[MAIN, other], main_id=MAIN)
    assert result is False
    link = await flow.db.platform_links.find_one({"external_id": PAULA}, {"_id": 0})
    assert other not in (link.get("game_ranks") or {})
    result = await ranks.remember_member(flow.db, MAIN, PAULA, ["LoL_Gold Rang"], EMOJIS, guild_ids=[MAIN, other], main_id=MAIN)
    assert result is True


@pytest.mark.asyncio
async def test_oeffentliches_profil_zeigt_spiel_raenge_nur_mit_sichtbarem_discord(flow):
    paula = await linked_person(flow)
    await ranks.remember_member(flow.db, MAIN, PAULA, ["V_Radiant Rang"], EMOJIS)
    flow.act_as(None)
    response = await flow.get("/api/users/public/paula")
    assert response.status_code == 200, response.text
    assert response.json()["game_ranks"] == [{"code": "V", "game": "Valorant", "rank": "Radiant", "top": True,
                                              "emblem_url": "/api/static/uploads/discord-emoji-802.gif"}]
    # Discord nur für Mitglieder: Gäste sehen auch die Ränge nicht.
    await flow.db.users.update_one({"id": paula["id"]}, {"$set": {"profile_visibility": {"discord": "members"}}})
    response = await flow.get("/api/users/public/paula")
    assert response.json()["game_ranks"] == []
    # Verknüpfung getrennt: der Eintrag samt Rängen ist weg.
    await flow.db.users.update_one({"id": paula["id"]}, {"$set": {"profile_visibility": {"discord": "public"}}})
    await flow.db.platform_links.delete_one({"external_id": PAULA})
    response = await flow.get("/api/users/public/paula")
    assert response.json()["game_ranks"] == []


@pytest.mark.asyncio
async def test_schalter_im_profil_versteckt_die_spiel_raenge_vor_anderen(flow):
    # Entscheidung 07.12.2026: der Spiel-Rang ist im Profil sichtbar und abschaltbar.
    paula = await linked_person(flow)
    await ranks.remember_member(flow.db, MAIN, PAULA, ["V_Radiant Rang"], EMOJIS)
    flow.act_as(paula)
    response = await flow.patch("/api/users/me", json={"privacy_game_ranks_public": False})
    assert response.status_code == 200, response.text
    stored = await flow.db.users.find_one({"id": paula["id"]}, {"_id": 0, "privacy_game_ranks_public": 1})
    assert stored["privacy_game_ranks_public"] is False
    # Die Person selbst sieht ihre Ränge weiter - in „So sehen dich andere“ nicht mehr.
    response = await flow.get("/api/users/public/paula")
    assert [row["rank"] for row in response.json()["game_ranks"]] == ["Radiant"]
    response = await flow.get("/api/users/public/paula?view_as=public")
    assert response.json()["game_ranks"] == []
    flow.act_as(await flow.add_user(name="gast"))
    response = await flow.get("/api/users/public/paula")
    assert response.json()["game_ranks"] == []
    flow.act_as(None)
    response = await flow.get("/api/users/public/paula")
    assert response.json()["game_ranks"] == []
    # Wieder an: alle sehen sie.
    await flow.db.users.update_one({"id": paula["id"]}, {"$set": {"privacy_game_ranks_public": True}})
    response = await flow.get("/api/users/public/paula")
    assert [row["rank"] for row in response.json()["game_ranks"]] == ["Radiant"]
