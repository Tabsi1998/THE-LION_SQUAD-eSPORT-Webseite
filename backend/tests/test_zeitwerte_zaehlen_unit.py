"""Zeitwerte zählen (#1568): erst zählen, dann entscheiden.

Das Werkzeug zählt je Sammlung und Feld, in welcher Form gespeicherte Zeitpunkte vorliegen - und schreibt dabei nie.
"""
import asyncio
import importlib.util
import io
import json
import pathlib
from datetime import datetime, timezone

import mongomock.collection
import mongomock.database
import pytest
from mongomock_motor import AsyncMongoMockClient

from services import zeitwerte_zaehlen as zz

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "zeitwerte_zaehlen.py"

WRITE_METHODS = (
    "insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_one", "delete_many",
    "bulk_write", "create_index", "create_indexes", "drop_index", "drop_indexes", "find_one_and_update",
    "find_one_and_replace", "find_one_and_delete", "drop", "rename",
)


def fresh():
    return AsyncMongoMockClient()["zeitwerte"]


def run(coro):
    return asyncio.run(coro)


def row(report, collection, field):
    matches = [r for r in report["felder"] if r["sammlung"] == collection and r["feld"] == field]
    assert len(matches) == 1
    return matches[0]


@pytest.fixture
def no_writes(monkeypatch):
    """Nach dem Anlegen der Testdaten aufrufen: ab dann wirft jeder Schreibzugriff auf eine Sammlung oder die
    Datenbank."""
    def forbidden(name):
        def boom(*_args, **_kwargs):
            raise AssertionError(f"Schreibzugriff: {name}")
        return boom

    def lock():
        for name in WRITE_METHODS:
            if hasattr(mongomock.collection.Collection, name):
                monkeypatch.setattr(mongomock.collection.Collection, name, forbidden(name))
        for name in ("create_collection", "drop_collection"):
            monkeypatch.setattr(mongomock.database.Database, name, forbidden(name))

    return lock


def test_schreibsperre_greift(no_writes):
    db = fresh()
    no_writes()
    for call in (lambda: db.events.insert_one({"id": "x"}), lambda: db.events.update_many({}, {"$set": {"a": 1}}),
                 lambda: db.events.delete_many({}), lambda: db.events.create_index("id")):
        with pytest.raises(AssertionError, match="Schreibzugriff"):
            run(call())


@pytest.mark.parametrize("value, form", [
    ("2026-07-04T18:00:00Z", "mit_zone"),
    ("2026-07-04T18:00:00+02:00", "mit_zone"),
    ("2026-07-04T16:00:00.123000+00:00", "mit_zone"),
    (datetime(2026, 7, 4, 16, tzinfo=timezone.utc), "mit_zone"),
    ("2026-07-04T18:00:00", "ohne_zone_text"),
    ("2026-07-04T18:00", "ohne_zone_text"),
    ("2026-07-04 18:00:00", "ohne_zone_text"),
    ("2026-07-04", "nur_tag"),
    (" 2026-07-04 ", "nur_tag"),
    (datetime(2026, 7, 4, 16), "datetime_naiv"),
    (None, "leer"),
    ("", "leer"),
    ("   ", "leer"),
    ("morgen Abend", "unlesbar"),
    ("2026-13-45", "unlesbar"),
    (12345, "unlesbar"),
    ({"tag": 1}, "unlesbar"),
    ([1, 2], "unlesbar"),
    (True, "unlesbar"),
])
def test_jede_form_wird_erkannt(value, form):
    assert zz.classify(value) == form


def test_zaehlt_formen_je_feld_mit_fehlendem_feld_als_leer(no_writes):
    db = fresh()
    run(db.news_posts.insert_many([
        {"id": "n1", "published_at": "2026-05-01T10:00:00+00:00"},
        {"id": "n2", "published_at": "2026-05-01T10:00:00"},
        {"id": "n3", "published_at": datetime(2026, 5, 1, 8)},
        {"id": "n4", "published_at": "2026-05-01"},
        {"id": "n5"},
        {"id": "n6", "published_at": "kaputt"},
    ]))
    no_writes()
    report = run(zz.count(db, {"news_posts": ("published_at",)}))
    news = row(report, "news_posts", "published_at")
    assert {form: news[form] for form in zz.FORMS} == {
        "mit_zone": 1, "ohne_zone_text": 1, "nur_tag": 1, "datetime_naiv": 1, "leer": 1, "unlesbar": 1,
    }
    assert news["beispiele_ohne_zone"] == ["n2"]
    assert news["beispiele_unlesbar"] == ["n6"]
    assert report["betroffen"] == {"werte": 1, "felder": 1}


def test_arrays_und_unterobjekte_werden_durchlaufen(no_writes):
    db = fresh()
    run(db.events.insert_many([
        {"id": "e1", "locations": [
            {"start_date": "2026-06-01T18:00:00", "plans": [
                {"start_date": "2026-06-01T19:00:00"}, {"start_date": "2026-06-01T17:00:00Z"}, {}]},
            {"start_date": "2026-06-02T18:00:00+02:00"},
        ], "min_registrations": {"count": 5, "deadline": "2026-05-20T12:00:00"}},
        {"id": "e2", "locations": [], "min_registrations": None},
        {"id": "e3"},
        {"id": "e4", "locations": "kein Array"},
    ]))
    fields = {"events": ("locations[].start_date", "locations[].plans[].start_date", "min_registrations.deadline")}
    no_writes()
    report = run(zz.count(db, fields))
    loc = row(report, "events", "locations[].start_date")
    # e4: Die Projektion auf „locations.start_date“ lässt einen Text statt der Liste weg (wie Mongo) - kein Wert.
    assert (loc["ohne_zone_text"], loc["mit_zone"], loc["unlesbar"], loc["leer"]) == (1, 1, 0, 0)
    plans = row(report, "events", "locations[].plans[].start_date")
    # Der zweite Standort hat keine Pläne: keine Werte. Ein Plan ohne Zeit ist leer.
    assert (plans["ohne_zone_text"], plans["mit_zone"], plans["leer"]) == (1, 1, 1)
    deadline = row(report, "events", "min_registrations.deadline")
    assert (deadline["ohne_zone_text"], deadline["leer"]) == (1, 3)
    assert report["betroffen"] == {"werte": 3, "felder": 3}


def test_fehlende_sammlung_wird_gemeldet_nicht_angelegt(no_writes):
    db = fresh()
    run(db.news_posts.insert_one({"id": "n1", "published_at": "2026-05-01T10:00:00Z"}))
    no_writes()
    report = run(zz.count(db, {"news_posts": ("published_at",), "gibt_es_nicht": ("start_date",)}))
    missing = row(report, "gibt_es_nicht", "start_date")
    assert missing["sammlung_vorhanden"] is False
    assert all(missing[form] == 0 for form in zz.FORMS)
    assert report["fehlende_sammlungen"] == ["gibt_es_nicht"]
    assert "gibt_es_nicht" not in run(db.list_collection_names())
    assert "(Sammlung fehlt)" in zz.render_table(report)


def test_hoechstens_drei_beispiele_und_aeltester_juengster_wert(no_writes):
    db = fresh()
    run(db.tournaments.insert_many(
        [{"id": f"t{i}", "start_date": f"2026-0{i}-10T18:00:00"} for i in range(1, 8)]
        + [{"id": f"x{i}", "start_date": f"unlesbar {i}"} for i in range(5)]
    ))
    no_writes()
    report = run(zz.count(db, {"tournaments": ("start_date",)}))
    start = row(report, "tournaments", "start_date")
    assert start["ohne_zone_text"] == 7 and start["unlesbar"] == 5
    assert len(start["beispiele_ohne_zone"]) == 3
    assert set(start["beispiele_ohne_zone"]) <= {f"t{i}" for i in range(1, 8)}
    assert len(start["beispiele_unlesbar"]) == 3
    assert set(start["beispiele_unlesbar"]) <= {f"x{i}" for i in range(5)}
    assert start["aeltester_ohne_zone"] == "2026-01-10T18:00:00"
    assert start["juengster_ohne_zone"] == "2026-07-10T18:00:00"


def test_beispiele_nennen_nur_ids_keine_inhalte(no_writes):
    db = fresh()
    run(db.news_posts.insert_one({"id": "n1", "title": "Geheimer Titel", "author_name": "Testperson",
                                  "published_at": "2026-05-01T10:00:00"}))
    no_writes()
    report = run(zz.count(db, {"news_posts": ("published_at",)}))
    text = zz.report_json(report)
    assert "Geheimer Titel" not in text and "Testperson" not in text


def test_ohne_id_feld_steht_die_mongo_id(no_writes):
    db = fresh()
    run(db.seasons.insert_one({"start_date": "2026-01-01T00:00:00"}))
    no_writes()
    report = run(zz.count(db, {"seasons": ("start_date",)}))
    ids = row(report, "seasons", "start_date")["beispiele_ohne_zone"]
    assert len(ids) == 1 and len(ids[0]) == 24


def test_unlesbare_werte_crashen_nicht(no_writes):
    db = fresh()
    run(db.access_links.insert_many([
        {"id": "a1", "expires_at": "9999-12-31T23:59:59"},
        {"id": "a2", "expires_at": "0001-01-01T00:30:00"},
        {"id": "a3", "expires_at": {"$weird": 1}},
        {"id": "a4", "expires_at": ["2026-01-01T00:00:00"]},
        {"id": "a5", "expires_at": float("nan")},
    ]))
    no_writes()
    report = run(zz.count(db, {"access_links": ("expires_at",)}))
    links = row(report, "access_links", "expires_at")
    assert links["ohne_zone_text"] == 2
    assert links["unlesbar"] == 3
    zz.render_table(report)
    json.loads(zz.report_json(report))


def test_falsche_struktur_zaehlt_als_unlesbar():
    assert [zz.classify(v) if not isinstance(v, zz._Unreadable) else "unlesbar"
            for v in zz.values_at({"locations": "kein Array"}, "locations[].start_date")] == ["unlesbar"]
    assert [type(v).__name__ for v in zz.values_at({"min_registrations": [1]}, "min_registrations.deadline")] \
        == ["_Unreadable"]
    assert zz.values_at({"locations": None}, "locations[].start_date") == []
    assert zz.values_at({}, "min_registrations.deadline") == [None]


def test_feldliste_ist_eine_erweiterbare_konstante():
    assert "events" in zz.TIME_FIELDS and "min_registrations.deadline" in zz.TIME_FIELDS["events"]
    for collection, paths in zz.TIME_FIELDS.items():
        assert paths and len(set(paths)) == len(paths), collection


def test_ganze_feldliste_auf_leerer_datenbank(no_writes):
    no_writes()
    report = run(zz.count(fresh()))
    assert len(report["felder"]) == sum(len(paths) for paths in zz.TIME_FIELDS.values())
    assert set(report["fehlende_sammlungen"]) == set(zz.TIME_FIELDS)
    assert report["betroffen"] == {"werte": 0, "felder": 0}


def _load_script():
    spec = importlib.util.spec_from_file_location("zeitwerte_zaehlen_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_skript_tabelle_auf_stderr_json_auf_stdout(no_writes):
    db = fresh()
    run(db.matches_v2.insert_many([
        {"id": "m1", "scheduled_at": "2026-04-01T18:00:00"},
        {"id": "m2", "scheduled_at": "2026-04-01T16:00:00+00:00"},
    ]))
    run(db.news_posts.insert_one({"id": "n1", "published_at": "2026-04-02T09:00:00"}))
    out, err = io.StringIO(), io.StringIO()
    no_writes()
    assert run(_load_script().main([], db=db, out=out, err=err)) == 0
    report = json.loads(out.getvalue())
    assert report["betroffen"] == {"werte": 2, "felder": 2}
    table = err.getvalue()
    assert "matches_v2.scheduled_at" in table
    assert table.rstrip().splitlines()[-1] == "Betroffen: 2 Werte ohne Zone in 2 Feldern"
    assert "Betroffen" not in out.getvalue().splitlines()[0]


def test_skript_kennt_keinen_schreibschalter():
    script = _load_script()
    with pytest.raises(SystemExit):
        script.parse(["--anwenden"])
