"""Strukturierte Daten für Events und Turniere (#1688): Status bei Absage, Wiener Zeit, Anmeldung, nichts Privates."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from routes import seo_render_routes
from routes.seo_render_routes import resolve_meta, schema_moment

REQUEST = SimpleNamespace(headers={}, url=SimpleNamespace(scheme="https", netloc="lionsquad.at"))
NOW = datetime.now(timezone.utc)


def _iso(delta: timedelta) -> str:
    return (NOW + delta).isoformat()


class _Settings:
    async def find_one(self, *args, **kwargs):
        return {"domain": "https://lionsquad.at", "club_name": "THE LION SQUAD"}


class _Docs:
    def __init__(self, doc):
        self.doc = doc

    async def find_one(self, *args, **kwargs):
        return self.doc


class _Db:
    settings = _Settings()

    def __init__(self, **collections):
        for name, doc in collections.items():
            setattr(self, name, _Docs(doc))


def _node(monkeypatch, path: str, schema_type: str, **collections) -> dict | None:
    db = _Db(**collections)
    monkeypatch.setattr(seo_render_routes, "get_db", lambda: db)
    meta = asyncio.run(resolve_meta(path, REQUEST))
    nodes = meta["json_ld"].get("@graph") or [meta["json_ld"]]
    return next((node for node in nodes if node.get("@type") == schema_type), None), meta


def _event(**extra) -> dict:
    return {"slug": "lan", "name": "LAN Party", "status": "scheduled", "visibility": "public",
            "start_date": _iso(timedelta(days=20)), "end_date": _iso(timedelta(days=21)), "location": "Vereinsheim",
            **extra}


def _tournament(**extra) -> dict:
    return {"slug": "cup", "title": "Winter Cup", "status": "scheduled", "visibility": "public",
            "start_date": _iso(timedelta(days=10)), **extra}


def test_schema_moment_reads_stored_values_as_vienna_time():
    assert schema_moment("2026-07-04T18:00") == "2026-07-04T18:00:00+02:00"  # ohne Zone: Wiener Uhr, Sommerzeit
    assert schema_moment("2026-01-10T17:00:00Z") == "2026-01-10T18:00:00+01:00"
    assert schema_moment(datetime(2026, 1, 10, 17, 0, 30, 123, tzinfo=timezone.utc)) == "2026-01-10T18:00:30+01:00"
    assert schema_moment("2026-05-23") == "2026-05-23"
    assert schema_moment(None) is None and schema_moment("kein Datum") is None


def test_public_event_has_status_place_organizer_and_open_registration(monkeypatch):
    event = _event(has_registration=True, registration_opens_at=_iso(timedelta(days=-1)),
                   registration_closes_at=_iso(timedelta(days=5)))
    node, meta = _node(monkeypatch, "/events/lan", "Event", events=event)

    assert node["eventStatus"] == "https://schema.org/EventScheduled"
    assert node["eventAttendanceMode"] == "https://schema.org/OfflineEventAttendanceMode"
    assert node["startDate"].endswith(("+01:00", "+02:00"))
    assert node["location"]["name"] == "Vereinsheim"
    assert node["organizer"]["@type"] == "Organization"
    assert node["offers"]["url"] == "https://lionsquad.at/events/lan"
    assert node["offers"]["availability"] == "https://schema.org/InStock"
    assert node["offers"]["validFrom"].endswith(("+01:00", "+02:00"))
    assert meta["type"] == "website"


def test_event_registration_not_yet_open_is_preorder_and_external_link_wins(monkeypatch):
    event = _event(registration_url="https://anmeldung.example/lan", registration_opens_at=_iso(timedelta(days=3)))
    node, _ = _node(monkeypatch, "/events/lan", "Event", events=event)

    assert node["offers"]["availability"] == "https://schema.org/PreOrder"
    assert node["offers"]["url"] == "https://anmeldung.example/lan"


def test_event_without_registration_or_end_has_no_offer_and_no_empty_fields(monkeypatch):
    node, _ = _node(monkeypatch, "/events/lan", "Event", events=_event(end_date=None))

    assert "offers" not in node
    assert "endDate" not in node
    assert None not in node.values()


def test_cancelled_event_is_marked_cancelled_without_registration(monkeypatch):
    event = _event(status="cancelled", has_registration=True, registration_closes_at=_iso(timedelta(days=5)))
    node, _ = _node(monkeypatch, "/events/lan", "Event", events=event)

    assert node["eventStatus"] == "https://schema.org/EventCancelled"
    assert "offers" not in node


def test_non_public_event_and_tournament_get_no_structured_data(monkeypatch):
    for visibility in ("members", "community", "internal"):
        event_node, event_meta = _node(monkeypatch, "/events/lan", "Event", events=_event(visibility=visibility))
        assert event_node is None
        assert event_meta["robots"] == "noindex, nofollow"
        cup_node, cup_meta = _node(monkeypatch, "/tournaments/cup", "SportsEvent",
                                   tournaments=_tournament(visibility=visibility))
        assert cup_node is None
        assert cup_meta["robots"] == "noindex, nofollow"
    hidden_node, _ = _node(monkeypatch, "/tournaments/cup", "SportsEvent", tournaments=_tournament(is_public=False))
    assert hidden_node is None


def test_public_tournament_open_registration_points_to_its_page(monkeypatch):
    cup = _tournament(status="registration_open", event_mode="online", game_name="Rocket League",
                      registration_open_until=_iso(timedelta(days=5)))
    node, _ = _node(monkeypatch, "/tournaments/cup/bracket", "SportsEvent", tournaments=cup)

    assert node["eventStatus"] == "https://schema.org/EventScheduled"
    assert node["eventAttendanceMode"] == "https://schema.org/OnlineEventAttendanceMode"
    assert node["location"] == {"@type": "VirtualLocation", "url": "https://lionsquad.at/tournaments/cup"}
    assert node["sport"] == "Rocket League"
    assert node["offers"]["url"] == "https://lionsquad.at/tournaments/cup"
    assert node["offers"]["availability"] == "https://schema.org/InStock"
    assert node["url"] == "https://lionsquad.at/tournaments/cup/bracket"


def test_tournament_on_site_and_hybrid_have_a_place(monkeypatch):
    local, _ = _node(monkeypatch, "/tournaments/cup", "SportsEvent",
                     tournaments=_tournament(event_mode="local", location="Vereinsheim"))
    assert local["eventAttendanceMode"] == "https://schema.org/OfflineEventAttendanceMode"
    assert local["location"]["@type"] == "Place" and local["location"]["name"] == "Vereinsheim"

    hybrid, _ = _node(monkeypatch, "/tournaments/cup", "SportsEvent",
                      tournaments=_tournament(event_mode="hybrid", location="Vereinsheim"))
    assert {place["@type"] for place in hybrid["location"]} == {"Place", "VirtualLocation"}


def test_cancelled_or_invite_only_tournament_offers_no_registration(monkeypatch):
    cancelled, _ = _node(monkeypatch, "/tournaments/cup", "SportsEvent", tournaments=_tournament(status="cancelled"))
    assert cancelled["eventStatus"] == "https://schema.org/EventCancelled"
    assert "offers" not in cancelled

    invite, _ = _node(monkeypatch, "/tournaments/cup", "SportsEvent",
                      tournaments=_tournament(status="registration_open", is_invite_only=True))
    assert "offers" not in invite


def _challenge(**extra) -> dict:
    return {"slug": "monza", "title": "Monza Hotlap", "status": "active", "visibility": "public",
            "start_date": "2026-05-23T16:00:00+00:00", **extra}


def test_fastlap_uses_vienna_time_status_and_drops_empty_fields(monkeypatch):
    node, _ = _node(monkeypatch, "/fastlap/monza", "SportsEvent", f1_challenges=_challenge())
    assert node["startDate"] == "2026-05-23T18:00:00+02:00"
    assert node["eventStatus"] == "https://schema.org/EventScheduled"
    assert node["eventAttendanceMode"] == "https://schema.org/OnlineEventAttendanceMode"
    assert "endDate" not in node

    cancelled, _ = _node(monkeypatch, "/fastlap/monza", "SportsEvent", f1_challenges=_challenge(status="cancelled"))
    assert cancelled["eventStatus"] == "https://schema.org/EventCancelled"


def test_private_fastlap_gets_no_structured_data(monkeypatch):
    node, _ = _node(monkeypatch, "/fastlap/monza", "SportsEvent", f1_challenges=_challenge(visibility="members"))
    assert node is None


def _og(html: str, prop: str) -> str | None:
    import re

    match = re.search(rf'<meta property="og:image:{prop}" content="([^"]+)"', html)
    return match.group(1) if match else None


def test_share_preview_names_image_size_only_for_own_images(monkeypatch, tmp_path):
    from PIL import Image

    import storage

    monkeypatch.setattr(storage, "PUBLIC_UPLOAD_DIR", tmp_path)
    Image.new("RGB", (1600, 900)).save(tmp_path / "banner.png")
    base = {"title": "LAN", "description": "x", "url": "https://lionsquad.at/events/lan",
            "canonical": "https://lionsquad.at/events/lan", "site_name": "THE LION SQUAD"}

    own = seo_render_routes.render_preview_html({**base, "image": "https://lionsquad.at/api/static/uploads/banner.png"})
    assert (_og(own, "width"), _og(own, "height")) == ("1600", "900")

    default = seo_render_routes.render_preview_html({**base, "image": "https://lionsquad.at/assets/brand/og-default.png"})
    assert (_og(default, "width"), _og(default, "height")) == ("1200", "630")

    for image in ("https://cdn.example.org/api/static/uploads/banner.png",
                  "https://lionsquad.at/api/static/uploads/fehlt.png",
                  "https://lionsquad.at/api/static/uploads/../secret.png"):
        html = seo_render_routes.render_preview_html({**base, "image": image})
        assert _og(html, "width") is None and _og(html, "height") is None


def test_default_share_image_size_matches_file():
    from PIL import Image

    path = Path(__file__).resolve().parents[2] / "frontend" / "public" / "assets" / "brand" / "og-default.png"
    with Image.open(path) as image:
        assert image.size == seo_render_routes.DEFAULT_SHARE_IMAGE_SIZE
