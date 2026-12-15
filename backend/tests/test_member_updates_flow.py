"""„Was ist neu“ für Mitglieder (#3056): eine kurze Update-Notiz in Alltagssprache, in der Verwaltung geschrieben und
freigegeben. Ohne Freigabe sieht sie niemand; die neueste freigegebene kommt über ``/api/member-updates/latest``."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402

ADMIN = "/api/admin/member-updates"
TEXT = "Ab heute lädt die Website neue Versionen selbst. Du musst nichts mehr anklicken. Viel Spaß beim Zocken!"


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def _editor(flow):
    editor = await flow.add_user(role="club_admin", name="redaktion")
    flow.act_as(editor)
    return editor


@pytest.mark.asyncio
async def test_entwurf_ist_unsichtbar_bis_zur_freigabe(flow):
    await _editor(flow)
    res = await flow.post(ADMIN, json={"title": "Die Website lädt sich selbst neu", "text": TEXT, "version": "1.140.0"})
    assert res.status_code == 200, res.text
    note = res.json()
    assert note["status"] == "draft" and note["published_at"] is None

    flow.act_as(None)
    latest = await flow.get("/api/member-updates/latest")
    assert latest.status_code == 200 and latest.json() == {"update": None}

    await _editor(flow)
    res = await flow.post(f"{ADMIN}/{note['id']}/publish")
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "published" and res.json()["published_at"]

    flow.act_as(None)
    latest = (await flow.get("/api/member-updates/latest")).json()["update"]
    assert latest["id"] == note["id"] and latest["text"] == TEXT and latest["version"] == "1.140.0"
    assert "created_by" not in latest
    listed = (await flow.get("/api/member-updates")).json()["items"]
    assert [item["id"] for item in listed] == [note["id"]]

    await _editor(flow)
    res = await flow.post(f"{ADMIN}/{note['id']}/unpublish")
    assert res.status_code == 200 and res.json()["status"] == "draft"
    flow.act_as(None)
    assert (await flow.get("/api/member-updates/latest")).json() == {"update": None}


@pytest.mark.asyncio
async def test_die_neueste_freigabe_gewinnt_und_aenderung_bleibt_freigegeben(flow):
    await _editor(flow)
    first = (await flow.post(ADMIN, json={"title": "Erste", "text": "Das ist neu. Schau es dir an."})).json()
    second = (await flow.post(ADMIN, json={"title": "Zweite", "text": "Noch etwas ist neu. Probier es aus."})).json()
    await flow.post(f"{ADMIN}/{second['id']}/publish")
    await flow.post(f"{ADMIN}/{first['id']}/publish")
    assert (await flow.get("/api/member-updates/latest")).json()["update"]["id"] == first["id"]

    res = await flow.patch(f"{ADMIN}/{first['id']}", json={"title": "Erste, besser", "text": "Das ist neu. Schau gleich rein."})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "published" and res.json()["title"] == "Erste, besser"

    rows = (await flow.get(ADMIN)).json()["items"]
    assert {row["id"] for row in rows} == {first["id"], second["id"]}

    assert (await flow.delete(f"{ADMIN}/{first['id']}")).status_code == 200
    assert (await flow.get("/api/member-updates/latest")).json()["update"]["id"] == second["id"]
    assert (await flow.delete(f"{ADMIN}/{first['id']}")).status_code == 404


@pytest.mark.asyncio
async def test_eingaben_werden_geprueft(flow):
    await _editor(flow)
    too_long = "Ein Satz. " * 100
    assert (await flow.post(ADMIN, json={"title": "", "text": TEXT})).status_code == 422
    assert (await flow.post(ADMIN, json={"title": "Kurz", "text": "  "})).status_code == 422
    assert (await flow.post(ADMIN, json={"title": "Kurz", "text": too_long})).status_code == 422
    assert (await flow.post(ADMIN, json={"title": "Kurz", "text": TEXT, "version": "neu<b>"})).status_code == 422
    # Bilder nur aus dem eigenen Upload - eine fremde Adresse würde jedes Mitglied bei Dritten abrufen lassen.
    assert (await flow.post(ADMIN, json={"title": "Kurz", "text": TEXT, "image_url": "https://example.com/a.png"})).status_code == 422
    ok = await flow.post(ADMIN, json={"title": "Kurz", "text": TEXT, "image_url": "/api/static/uploads/neu_1.webp?v=2"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["image_url"] == "/api/static/uploads/neu_1.webp?v=2"
    cleared = await flow.patch(f"{ADMIN}/{ok.json()['id']}", json={"image_url": ""})
    assert cleared.status_code == 200 and cleared.json()["image_url"] is None


@pytest.mark.asyncio
async def test_nur_die_redaktion_verwaltet(flow):
    player = await flow.add_user(name="spieler")
    flow.act_as(player)
    assert (await flow.get(ADMIN)).status_code == 403
    assert (await flow.post(ADMIN, json={"title": "Kurz", "text": TEXT})).status_code == 403
    flow.act_as(None)
    assert (await flow.get(ADMIN)).status_code == 401


@pytest.mark.asyncio
async def test_freigabe_steht_im_protokoll(flow):
    editor = await _editor(flow)
    note = (await flow.post(ADMIN, json={"title": "Kurz", "text": TEXT})).json()
    await flow.post(f"{ADMIN}/{note['id']}/publish")
    actions = [row["action"] async for row in flow.db.audit_logs.find({"target_id": note["id"], "actor_id": editor["id"]})]
    assert actions == ["member_update.create", "member_update.publish"]
