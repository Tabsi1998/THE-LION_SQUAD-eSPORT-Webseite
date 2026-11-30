"""Getränke-Strichliste mit Produktbildern aus Dolibarr (#2634).

- Beim Hinzufügen und bei „Aus Dolibarr neu übernehmen“ holt der Server die erste Bilddatei unter „Verknüpfte Dateien“ des
  Produkts, prüft sie (Inhalt, nicht Endung) und legt sie als eigenes Bild der Website ab - mit den üblichen Fassungen.
- Das Terminal und die Event-Seite bekommen nur die Adresse der Website, nie etwas aus Dolibarr.
- Kein Bild, falsches Format, zu groß oder Dolibarr gestört: das Getränk kommt ohne Bild, mit klarem Hinweis - kein Abbruch.
- Neu übernehmen ersetzt das Bild; ist Dolibarr nur kurz weg, bleibt das bisherige. Striche bleiben, wie sie sind.
- Eigene Einträge bekommen ihr Bild per Upload, mit derselben Prüfung.
- In Dolibarr wird nie geschrieben.

Dolibarr ist der Fake, die Bilder sind synthetisch, die Uploads liegen im Testordner.
"""
import io
import pathlib
import sys

import pytest
import pytest_asyncio
from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from test_event_tally_flow import START, Clock, connect, fake, own_mark, person, setup_event, terminal, terminal_mark  # noqa: E402,F401
from dolibarr_fake import BASE_URL  # noqa: E402
from flow_harness import make_flow  # noqa: E402
from services import event_tally, event_tally_images, image_upload, image_variants, media_audit  # noqa: E402


def picture(color=(220, 160, 40, 255), size=(512, 512), fmt="PNG") -> bytes:
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((size[0] // 4, size[1] // 4, size[0] * 3 // 4, size[1] * 3 // 4), fill=color)
    out = io.BytesIO()
    image.save(out, format=fmt)
    return out.getvalue()


SVG = b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" width="512" height="512"><script>alert(1)</script></svg>'


@pytest.fixture
def clock(monkeypatch):
    instance = Clock(START)
    monkeypatch.setattr(event_tally, "now_utc", instance)
    return instance


@pytest.fixture
def public(tmp_path, monkeypatch):
    folder = tmp_path / "public"
    monkeypatch.setattr(event_tally_images, "PUBLIC_UPLOAD_DIR", folder)
    # Fassungen gleich hier bauen statt im Hintergrund - der Test sieht sie dann sicher.
    monkeypatch.setattr(image_upload, "schedule_variants", image_variants.build_all_variants)
    return folder


@pytest_asyncio.fixture
async def flow(clock, public):
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def ready(flow, fake):
    await connect(flow)
    leitung, event, people = await setup_event(flow)
    flow.act_as(leitung)
    assert (await flow.put(f"/api/admin/events/{event['id']}/tally", json={"enabled": True})).status_code == 200
    return leitung, event, people


async def add_product(flow, event, product_id=31):
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"product_id": product_id})
    assert response.status_code == 200, response.text
    data = response.json()
    return data, next(drink for drink in data["drinks"] if drink["product_id"] == product_id)


def stored_file(public, drink):
    assert drink["image_url"].startswith("/api/static/uploads/"), drink
    return public / drink["image_url"].rsplit("/", 1)[-1]


def downloads(fake):
    return [row for row in fake.document_requests if row["kind"] == "download"]


# --------------------------------------------------------------------------- Übernehmen
@pytest.mark.asyncio
async def test_the_first_picture_of_the_product_becomes_an_own_picture_of_the_website(flow, fake, public):
    fake.set_product_files(31, ("a-preisliste.pdf", b"%PDF-1.4 kein Bild"), ("bier.png", picture()), ("zz-glas.webp", picture(fmt="WEBP")))
    leitung, event, people = await ready(flow, fake)
    data, drink = await add_product(flow, event)
    assert data.get("image_notice") in (None, ""), "alles gut - kein Hinweis"
    path = stored_file(public, drink)
    with Image.open(path) as image:
        assert image.format == "PNG" and image.size == (512, 512) and "A" in image.getbands(), "das erste Bild, mit Transparenz"
    assert drink["image_source"] == "dolibarr" and drink["image_file"] == "bier.png" and not drink["image_issue_text"]
    assert [row["original_file"] for row in downloads(fake)] == ["BIER/bier.png"], "nur die erste Bilddatei geladen"
    listing = next(row for row in fake.document_requests if row["kind"] == "list")
    assert listing["modulepart"] == "product" and listing["id"] == "31"
    # Mit den üblichen Fassungen und in der Medienverwaltung wie jeder Upload.
    assert (public / "variants" / f"{path.stem}-400.webp").is_file()
    upload = await flow.db.media_uploads.find_one({"filename": path.name}, {"_id": 0})
    assert upload and upload["media_scope"] == "admin" and upload["owner_id"] == leitung["id"] and upload["mime"] == "image/png"
    assert await media_audit.still_referenced(flow.db, {path.name}) == {path.name}, "das Bild gilt als verwendet"
    # In Dolibarr wird nie geschrieben.
    assert not fake.posts and all(method_path[0].startswith(("/products", "/categories", "/documents")) for method_path in fake.calls)
    # Terminal und Event-Seite bekommen die Adresse der Website - nie Dolibarr.
    term = await terminal(flow, leitung, event)
    flow.act_as(None)
    view = (await flow.get(f"/api/events/{event['id']}/tally/terminal", params={"key": term["token"]})).json()
    assert view["drinks"] == [{"id": drink["id"], "name": "Bier 0,5", "price_cents": 350, "image_url": drink["image_url"]}]
    flow.act_as(people["paula"])
    page = (await flow.get(f"/api/events/{event['slug']}")).json()["tally"]
    assert page["drinks"][0]["image_url"] == drink["image_url"]
    assert BASE_URL not in str(view) + str(page) and "dolibarr" not in str(view).lower() and "BIER/" not in str(page)


@pytest.mark.asyncio
async def test_without_a_picture_the_drink_comes_with_a_notice(flow, fake, public):
    fake.set_product_files(32, ("preisliste.pdf", b"%PDF-1.4"))
    _leitung, event, _people = await ready(flow, fake)
    data, drink = await add_product(flow, event, 31)
    assert drink["image_url"] is None and drink["image_issue"] == "none" and "kein Bild" in drink["image_issue_text"]
    assert "kein Bild" in data["image_notice"]
    _data, other = await add_product(flow, event, 32)
    assert other["image_url"] is None and other["image_issue"] == "none", "nur ein PDF ist kein Bild"
    assert not downloads(fake) and not list(public.glob("*"))


@pytest.mark.parametrize("name, content, issue, word", [
    ("bier.png", SVG, "svg", "SVG"),
    ("bier.png", b"Das ist nur Text mit der Endung .png", "broken", "keine lesbare Bilddatei"),
    ("bier.jpg", None, "format", "PNG oder WebP"),
    ("bier.png", picture(size=(120, 120)), "pixels_small", "256"),
    ("bier.png", picture(size=(3000, 3000)), "pixels_large", "2048"),
])
@pytest.mark.asyncio
async def test_a_wrong_picture_is_refused_with_a_clear_notice_and_the_drink_stays(flow, fake, public, name, content, issue, word):
    if content is None:
        out = io.BytesIO()
        Image.new("RGB", (512, 512), (200, 50, 50)).save(out, format="JPEG")
        content = out.getvalue()
    fake.set_product_files(31, (name, content))
    _leitung, event, _people = await ready(flow, fake)
    data, drink = await add_product(flow, event)
    assert drink["image_url"] is None and drink["image_issue"] == issue, drink
    assert word in drink["image_issue_text"] and word in data["image_notice"]
    assert drink["name"] == "Bier 0,5" and drink["price_cents"] == 350, "das Getränk kommt trotzdem"
    assert not list(public.glob("*.*")), "nichts abgelegt"


@pytest.mark.asyncio
async def test_a_too_large_picture_is_not_even_downloaded(flow, fake, public):
    fake.set_product_files(31, ("bier.png", picture()))
    fake.product_file_sizes[(31, "bier.png")] = 3 * 1024 * 1024
    _leitung, event, _people = await ready(flow, fake)
    data, drink = await add_product(flow, event)
    assert drink["image_issue"] == "too_large" and "1 MB" in data["image_notice"]
    assert not downloads(fake), "die Dateiliste sagt zu groß - nicht geladen"


@pytest.mark.asyncio
async def test_a_picture_larger_than_its_listing_says_is_cut_off_while_reading(flow, fake, public):
    big = b"\x89PNG\r\n\x1a\n" + b"\0" * (2 * 1024 * 1024)
    fake.set_product_files(31, ("bier.png", big))
    fake.product_file_sizes[(31, "bier.png")] = 1000
    _leitung, event, _people = await ready(flow, fake)
    _data, drink = await add_product(flow, event)
    assert drink["image_issue"] == "too_large" and drink["image_url"] is None
    assert len(downloads(fake)) == 1, "einmal versucht, nicht wiederholt"


@pytest.mark.asyncio
async def test_when_dolibarr_is_down_for_the_picture_the_drink_stays_without(flow, fake, public):
    fake.set_product_files(31, ("bier.png", picture()))
    _leitung, event, _people = await ready(flow, fake)
    fake.fail_with, fake.fail_paths = 503, {"/documents"}
    data, drink = await add_product(flow, event)
    assert drink["image_url"] is None and drink["image_issue"] == "unavailable"
    assert "nicht erreichbar" in data["image_notice"]
    fake.fail_paths = {"/documents/download"}
    _data, other = await add_product(flow, event, 32)
    assert other["image_url"] is None and other["image_issue"] in ("none", "unavailable")


@pytest.mark.asyncio
async def test_a_slow_dolibarr_picture_does_not_hold_up_the_drink(flow, fake, public, monkeypatch):
    import asyncio

    fake.set_product_files(31, ("bier.png", picture()))
    _leitung, event, _people = await ready(flow, fake)
    monkeypatch.setattr(event_tally_images, "WAIT_SECONDS", 0.05)
    original = event_tally_images._download

    async def slow(*args, **kwargs):
        await asyncio.sleep(1)
        return await original(*args, **kwargs)

    monkeypatch.setattr(event_tally_images, "_download", slow)
    _data, drink = await add_product(flow, event)
    assert drink["image_url"] is None and drink["image_issue"] == "timeout"


# --------------------------------------------------------------------------- Neu übernehmen
@pytest.mark.asyncio
async def test_taking_over_again_replaces_the_picture_and_never_touches_the_marks(flow, fake, public):
    fake.set_product_files(31, ("bier.png", picture((220, 160, 40, 255))))
    leitung, event, people = await ready(flow, fake)
    _data, drink = await add_product(flow, event)
    first = stored_file(public, drink)
    assert (await own_mark(flow, people["paula"], event, drink)).status_code == 200
    term = await terminal(flow, leitung, event)
    flow.act_as(None)
    assert (await terminal_mark(flow, event, term["token"], people["max"], drink)).status_code == 200
    marks_before = await flow.db.event_tally_marks.find({}, {"_id": 0}).sort("created_at", 1).to_list(10)
    assert all("image" not in key for mark in marks_before for key in mark), "das Bild gehört zum Getränk, nicht zum Strich"

    # Unverändert in Dolibarr: kein neues Bild, keine neue Datei.
    flow.act_as(leitung)
    same = (await flow.patch(f"/api/admin/events/{event['id']}/tally/drinks/{drink['id']}", json={"refresh": True})).json()
    assert same["drinks"][0]["image_url"] == drink["image_url"] and len(list(public.glob("*.png"))) == 1

    fake.set_product_files(31, ("bier.png", picture((40, 120, 220, 255))))
    response = await flow.patch(f"/api/admin/events/{event['id']}/tally/drinks/{drink['id']}", json={"refresh": True})
    assert response.status_code == 200, response.text
    renewed = response.json()["drinks"][0]
    assert renewed["image_url"] != drink["image_url"]
    with Image.open(stored_file(public, renewed)) as image:
        assert image.getpixel((256, 256))[:3] == (40, 120, 220), "das neue Bild"
    assert first.is_file(), "die alte Datei räumt die Medienverwaltung auf, nicht die Strichliste"
    marks_after = await flow.db.event_tally_marks.find({}, {"_id": 0}).sort("created_at", 1).to_list(10)
    assert marks_after == marks_before, "alte Striche bleiben unverändert"
    audit = await flow.db.audit_logs.find({"action": "event.tally.drink_update"}, {"_id": 0}).to_list(10)
    assert audit[-1]["data"]["after"]["image_url"] == renewed["image_url"] and audit[-1]["data"]["before"]["image_url"] == drink["image_url"]
    # Am Handy zeigt der eigene Strich das Bild des Getränks von heute.
    flow.act_as(people["paula"])
    own = (await flow.get(f"/api/events/{event['id']}/tally")).json()["guests"][0]
    assert own["marks"][0]["drink_image_url"] == renewed["image_url"]
    # Die Kasse sieht es klein bei den Strichen.
    flow.act_as(leitung)
    detail = (await flow.get(f"/api/admin/events/{event['id']}/tally/guests/user:{people['paula']['id']}/marks")).json()
    assert detail["marks"][0]["drink_image_url"] == renewed["image_url"]


@pytest.mark.asyncio
async def test_taking_over_again_while_dolibarr_hiccups_keeps_the_picture_and_removed_in_dolibarr_removes_it(flow, fake, public):
    fake.set_product_files(31, ("bier.png", picture()))
    leitung, event, _people = await ready(flow, fake)
    _data, drink = await add_product(flow, event)
    fake.fail_with, fake.fail_paths = 503, {"/documents/download"}
    kept = (await flow.patch(f"/api/admin/events/{event['id']}/tally/drinks/{drink['id']}", json={"refresh": True})).json()
    assert kept["drinks"][0]["image_url"] == drink["image_url"], "kurz gestört: das bisherige Bild bleibt"
    assert kept["drinks"][0]["image_issue"] == "unavailable" and "bisherige" in kept["image_notice"]
    fake.fail_with, fake.fail_paths = None, set()
    fake.set_product_files(31)
    gone = (await flow.patch(f"/api/admin/events/{event['id']}/tally/drinks/{drink['id']}", json={"refresh": True})).json()
    assert gone["drinks"][0]["image_url"] is None and gone["drinks"][0]["image_issue"] == "none", "wie in Dolibarr: ohne Bild"
    fake.set_product_files(31, ("bier.png", SVG))
    flow.act_as(leitung)
    svg = (await flow.patch(f"/api/admin/events/{event['id']}/tally/drinks/{drink['id']}", json={"refresh": True})).json()
    assert svg["drinks"][0]["image_url"] is None and svg["drinks"][0]["image_issue"] == "svg"


# --------------------------------------------------------------------------- Eigener Eintrag
@pytest.mark.asyncio
async def test_an_own_entry_takes_an_optional_upload_with_the_same_check(flow, fake, public):
    fake.set_product_files(31, ("bier.png", picture()))
    leitung, event, _people = await ready(flow, fake)
    response = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks", json={"name": "Glühwein", "price": "4"})
    drink = next(row for row in response.json()["drinks"] if row["name"] == "Glühwein")
    assert drink["image_url"] is None and drink["image_issue"] is None, "ohne Bild ist bei eigenen Einträgen kein Fehler"
    url = f"/api/admin/events/{event['id']}/tally/drinks/{drink['id']}/image"
    for name, content, status, word in (("gluehwein.png", SVG, 400, "SVG"), ("gluehwein.png", b"nur Text", 400, "keine lesbare Bilddatei"),
                                        ("gluehwein.png", b"\x89PNG\r\n\x1a\n" + b"\0" * (1024 * 1024 + 10), 413, "1 MB"),
                                        ("gluehwein.png", picture(size=(100, 100)), 400, "256")):
        refused = await flow.post(url, files={"file": (name, content, "image/png")})
        assert refused.status_code == status and word in refused.json()["detail"], (name, refused.text)
    assert not list(public.glob("*.*"))
    ok = await flow.post(url, files={"file": ("gluehwein.webp", picture(fmt="WEBP"), "image/webp")})
    assert ok.status_code == 200, ok.text
    stored = next(row for row in ok.json()["drinks"] if row["id"] == drink["id"])
    assert stored["image_source"] == "upload" and stored_file(public, stored).suffix == ".webp"
    removed = await flow.delete(url)
    assert next(row for row in removed.json()["drinks"] if row["id"] == drink["id"])["image_url"] is None
    # Ein Dolibarr-Getränk bekommt sein Bild aus Dolibarr - nie per Upload.
    _data, beer = await add_product(flow, event)
    other = await flow.post(f"/api/admin/events/{event['id']}/tally/drinks/{beer['id']}/image", files={"file": ("x.png", picture(), "image/png")})
    assert other.status_code == 409 and "Dolibarr" in other.json()["detail"]
    # Nur die Turnierleitung.
    kassier = await person(flow, "kassier", areas=["finance"])
    flow.act_as(kassier)
    assert (await flow.post(url, files={"file": ("x.png", picture(), "image/png")})).status_code == 403
