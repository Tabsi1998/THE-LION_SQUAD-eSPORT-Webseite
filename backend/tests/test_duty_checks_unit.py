"""Prüfungen im Dienstplan (#2635): gesperrt ist nur die Überschneidung bei einer Person, alles andere ist ein Hinweis.

Feste Daten - nichts hier hängt an „jetzt“. Namen sind erfunden."""
from datetime import datetime, timedelta, timezone

from services import duty_checks

DAY = {"date": "2026-06-13", "start": "10:00", "end": "22:00", "start_at": "2026-06-13T08:00:00+00:00", "end_at": "2026-06-13T20:00:00+00:00",
       "door_at": None}
NEXT = {"date": "2026-06-14", "start": "10:00", "end": "18:00", "start_at": "2026-06-14T08:00:00+00:00", "end_at": "2026-06-14T16:00:00+00:00",
        "door_at": None}
RULES = dict(duty_checks.DEFAULT_RULES)
NAMES = {"u-anna": "Anna Beispiel", "u-ben": "Ben Muster"}


def _at(day: str, clock: str) -> str:
    """Wiener Sommerzeit (UTC+2) - genug für feste Juni-Daten."""
    hour, minute = map(int, clock.split(":"))
    local = datetime.fromisoformat(f"{day}T00:00:00+00:00") + timedelta(hours=hour - 2, minutes=minute)
    return local.astimezone(timezone.utc).isoformat()


def shift(shift_id: str, user: str, start: str, end: str, *, kind: str = "duty", area: str = "a-einlass", day: str = "2026-06-13",
          end_day: str | None = None) -> dict:
    return {"id": shift_id, "user_id": user, "area_id": area, "kind": kind, "event_day": day, "start_at": _at(day, start),
            "end_at": _at(end_day or day, end)}


AREAS = [{"id": "a-einlass", "name": "Einlass", "staffing": []}, {"id": "a-bar", "name": "Bar", "staffing": []}]


def codes(hints):
    return sorted({hint["code"] for hint in hints})


def test_ueberschneidung_bei_einer_person_ist_die_sperre():
    existing = [shift("s1", "u-anna", "10:00", "14:00")]
    assert duty_checks.conflict(shift("neu", "u-anna", "13:00", "15:00", area="a-bar"), existing)["id"] == "s1"
    # Anschließen ist keine Überschneidung, eine andere Person auch nicht.
    assert duty_checks.conflict(shift("neu", "u-anna", "14:00", "16:00"), existing) is None
    assert duty_checks.conflict(shift("neu", "u-ben", "10:00", "14:00"), existing) is None
    # Eine Pause im Dienst ist gewollt; zwei Pausen zugleich nicht.
    assert duty_checks.conflict(shift("p1", "u-anna", "12:00", "12:30", kind="break"), existing) is None
    pauses = existing + [shift("p1", "u-anna", "12:00", "12:30", kind="break")]
    assert duty_checks.conflict(shift("p2", "u-anna", "12:15", "12:45", kind="break"), pauses)["id"] == "p1"
    # Ein entfernter Block (noch nicht gemeldet) sperrt nicht mehr; der Block selbst auch nicht.
    assert duty_checks.conflict(shift("neu", "u-anna", "10:00", "14:00"), [{**existing[0], "removed": True}]) is None
    assert duty_checks.conflict(existing[0], existing) is None


def test_besetzung_zaehlt_pausen_heraus_und_zeigt_luecken_und_ueberbesetzung():
    areas = [{"id": "a-einlass", "name": "Einlass", "staffing": [
        {"id": "w1", "event_day": "2026-06-13", "start_at": _at("2026-06-13", "10:00"), "end_at": _at("2026-06-13", "14:00"), "min": 2, "want": 2}]}]
    shifts = [shift("s1", "u-anna", "10:00", "14:00"), shift("s2", "u-ben", "11:00", "15:00"),
              shift("p1", "u-anna", "12:00", "12:30", kind="break")]
    covered = duty_checks.coverage(areas, shifts, [DAY])["a-einlass"]["2026-06-13"]
    states = [(row["start_at"][11:16], row["end_at"][11:16], row["count"], row["state"]) for row in covered]
    assert states == [("08:00", "09:00", 1, "short"), ("09:00", "10:00", 2, "ok"), ("10:00", "10:30", 1, "short"),
                      ("10:30", "12:00", 2, "ok"), ("12:00", "13:00", 1, "free")]
    over = duty_checks.coverage(areas, shifts + [shift("s3", "u-carl", "11:00", "12:00")], [DAY])["a-einlass"]["2026-06-13"]
    assert ("09:00", 3, "over") in [(row["start_at"][11:16], row["count"], row["state"]) for row in over]


def test_unter_mindestbesetzung_ist_ein_hinweis():
    areas = [{"id": "a-einlass", "name": "Einlass", "staffing": [
        {"id": "w1", "event_day": "2026-06-13", "start_at": _at("2026-06-13", "10:00"), "end_at": _at("2026-06-13", "12:00"), "min": 2, "want": 3}]}]
    hints = duty_checks.evaluate(days=[DAY], rules=RULES, areas=areas, shifts=[shift("s1", "u-anna", "10:00", "12:00")], names=NAMES)
    assert codes(hints) == ["understaffed"]
    assert "nur 1 von 2 besetzt" in hints[0]["text"] and hints[0]["level"] == "warn"
    empty = duty_checks.evaluate(days=[DAY], rules=RULES, areas=areas, shifts=[], names=NAMES)
    assert "nicht besetzt" in empty[0]["text"]


def test_lange_ohne_pause_und_zu_wenig_pause():
    long_day = [shift("s1", "u-anna", "10:00", "14:00"), shift("s2", "u-anna", "14:00", "17:00", area="a-bar")]
    hints = duty_checks.evaluate(days=[DAY], rules=RULES, areas=AREAS, shifts=long_day, names=NAMES)
    # Sieben Stunden am Stück (über zwei Bereiche): „ohne Pause“ - der Tageshinweis zur Pause kommt dann nicht doppelt.
    assert codes(hints) == ["no_break"] and sorted(hints[0]["shift_ids"]) == ["s1", "s2"]
    short_break = long_day + [shift("p1", "u-anna", "13:00", "13:15", kind="break")]
    hints = duty_checks.evaluate(days=[DAY], rules=RULES, areas=AREAS, shifts=short_break, names=NAMES)
    assert codes(hints) == ["break_short"] and "6 Std. 45 Min. Dienst und 15 Min. Pause" in hints[0]["text"]
    enough = long_day + [shift("p1", "u-anna", "13:00", "13:30", kind="break")]
    assert duty_checks.evaluate(days=[DAY], rules=RULES, areas=AREAS, shifts=enough, names=NAMES) == []
    # Die Vorgabe ist je Event einstellbar.
    strict = {**RULES, "max_block_minutes": 180, "break_after_minutes": 240}
    assert "no_break" in codes(duty_checks.evaluate(days=[DAY], rules=strict, areas=AREAS, shifts=enough, names=NAMES))


def test_ruhezeit_zwischen_zwei_tagen():
    late_early = [shift("s1", "u-anna", "18:00", "22:00"), shift("s2", "u-anna", "06:00", "10:00", day="2026-06-14")]
    hints = duty_checks.evaluate(days=[DAY, NEXT], rules=RULES, areas=AREAS, shifts=late_early, names=NAMES)
    rest = [hint for hint in hints if hint["code"] == "rest"]
    assert len(rest) == 1 and "8 Std. Ruhe" in rest[0]["text"] and "vorgesehen sind 11 Std." in rest[0]["text"]
    relaxed = {**RULES, "rest_minutes": 8 * 60}
    assert not [h for h in duty_checks.evaluate(days=[DAY, NEXT], rules=relaxed, areas=AREAS, shifts=late_early, names=NAMES) if h["code"] == "rest"]


def test_ausserhalb_der_event_zeiten_und_tag_gibt_es_nicht_mehr():
    shifts = [shift("s1", "u-anna", "08:00", "11:00"), shift("s2", "u-ben", "10:00", "12:00", day="2026-06-20")]
    hints = duty_checks.evaluate(days=[DAY], rules=RULES, areas=AREAS, shifts=shifts, names=NAMES)
    outside = [hint for hint in hints if hint["code"] == "outside"]
    assert {hint["user_id"] for hint in outside} == {"u-anna", "u-ben"}
    assert all(hint["level"] == "info" for hint in outside)
    assert any("Tag, den das Event nicht mehr hat" in hint["text"] for hint in outside)
    # Mit Einlass um 08:00 liegt der Aufbau ab 08:00 innerhalb.
    with_door = {**DAY, "door_at": _at("2026-06-13", "08:00")}
    assert not [h for h in duty_checks.evaluate(days=[with_door], rules=RULES, areas=AREAS, shifts=shifts[:1], names=NAMES) if h["code"] == "outside"]


def test_eigenes_turnierspiel_und_anmeldung_sind_hinweise():
    start = datetime.fromisoformat(_at("2026-06-13", "12:00"))
    tournaments = {"u-anna": [{"kind": "match", "title": "Sommer-Cup", "start": start, "end": start + timedelta(minutes=30)},
                              {"kind": "registration", "title": "Sommer-Cup", "start": start, "end": start + timedelta(hours=4)}]}
    hints = duty_checks.evaluate(days=[DAY], rules=RULES, areas=AREAS, shifts=[shift("s1", "u-anna", "11:00", "13:00")], names=NAMES,
                                 tournaments=tournaments)
    assert codes(hints) == ["tournament_match", "tournament_registration"]
    assert {hint["level"] for hint in hints} == {"warn", "info"}
    later = duty_checks.evaluate(days=[DAY], rules=RULES, areas=AREAS, shifts=[shift("s1", "u-anna", "17:00", "19:00")], names=NAMES,
                                 tournaments=tournaments)
    assert later == []


def test_hinweise_je_block_fuers_raster():
    hints = [{"code": "no_break", "shift_ids": ["s1", "s2"]}, {"code": "outside", "shift_ids": ["s1"]}, {"code": "understaffed"}]
    assert duty_checks.shift_hint_codes(hints) == {"s1": ["no_break", "outside"], "s2": ["no_break"]}


def test_vorgaben_mit_standardwerten():
    assert duty_checks.rules_of(None) == duty_checks.DEFAULT_RULES
    assert duty_checks.rules_of({"rules": {"break_minutes": 45}})["break_minutes"] == 45


def test_luecke_zwischen_zwei_diensten_ist_pause():
    """Review #2635, Punkt 2: 08–12 und 13–17 hat eine Stunde Pause - kein Hinweis. Eine Lücke von 15 Minuten reicht nicht."""
    early = {**DAY, "start": "08:00", "start_at": _at("2026-06-13", "08:00")}
    gap = [shift("s1", "u-anna", "08:00", "12:00"), shift("s2", "u-anna", "13:00", "17:00", area="a-bar")]
    assert duty_checks.evaluate(days=[early], rules=RULES, areas=AREAS, shifts=gap, names=NAMES) == []
    tight = [shift("s1", "u-anna", "08:00", "12:00"), shift("s2", "u-anna", "12:15", "16:30")]
    hints = duty_checks.evaluate(days=[early], rules=RULES, areas=AREAS, shifts=tight, names=NAMES)
    assert codes(hints) == ["break_short"] and "15 Min. Pause" in hints[0]["text"]
    # Am Stück zählt nur, was wirklich ohne Unterbrechung aneinander liegt: zweimal 4 Stunden mit Lücke sind nie „ohne Pause“.
    assert "no_break" not in codes(hints)


def test_saetze_enden_mit_genau_einem_punkt():
    long_day = [shift("s1", "u-anna", "10:00", "17:00")]
    late_early = [shift("s2", "u-ben", "18:00", "22:00"), shift("s3", "u-ben", "06:00", "10:00", day="2026-06-14")]
    hints = duty_checks.evaluate(days=[DAY, NEXT], rules=RULES, areas=AREAS, shifts=long_day + late_early, names=NAMES)
    assert {"no_break", "rest"} <= set(codes(hints))
    assert all(not hint["text"].endswith("..") for hint in hints), [hint["text"] for hint in hints]


def test_aufbau_tag_ohne_ausserhalb_aber_mit_ruhezeit():
    """Review #2635, Punkt 8: am Aufbau-Tag gibt es kein „außerhalb“; die Ruhezeit zählt über alle Tage."""
    setup = {"date": "2026-06-12", "start": None, "end": None, "start_at": None, "end_at": None, "door_at": None, "title": "Aufbau", "kind": "setup"}
    event_day = {**DAY, "kind": "event"}
    shifts = [shift("s1", "u-anna", "18:00", "23:00", day="2026-06-12"), shift("s2", "u-anna", "06:00", "10:00")]
    hints = duty_checks.evaluate(days=[setup, event_day], rules=RULES, areas=AREAS, shifts=shifts, names=NAMES)
    outside = [hint for hint in hints if hint["code"] == "outside"]
    assert [hint["shift_ids"] for hint in outside] == [["s2"]], "nur der Dienst vor dem Event-Beginn, nicht der Aufbau"
    assert "rest" in codes(hints)


def test_nachtdienst_am_ersten_tag_eines_langen_events_ohne_tage_ist_nicht_ausserhalb():
    """Ein Event über 24 Stunden ohne eigene Tage (Sa 10:00 – So 16:00): der Nachtdienst Sa 22:00–02:00 liegt im Event."""
    from services import duty_time

    days = duty_time.plan_days({"start_date": "2026-06-13T08:00:00+00:00", "end_date": "2026-06-14T14:00:00+00:00"})
    start, end = duty_time.resolve(days[0], "22:00", "02:00")
    night = [{"id": "n", "user_id": "u-anna", "area_id": "a-bar", "kind": "duty", "event_day": days[0]["date"],
              "start_at": start.isoformat(), "end_at": end.isoformat()}]
    assert duty_checks.evaluate(days=days, rules=RULES, areas=AREAS, shifts=night, names=NAMES) == []


# ---------------------------------------------------------------- Der nachgestellte Server im Browser-Test (Review #2635)

def _mock_state_hints() -> set[str]:
    """Die Hinweise, die der Server für den Stand in frontend/e2e/dienstplan.spec.js liefert: ohne und mit Anna, und der Plan mit
    vielen Bereichen (kurze Blöcke von Pia, die um 13:15 im Turnier spielt). Winterzeit (UTC+1)."""
    date = "2026-12-12"

    def at(clock: str) -> str:
        hour, minute = map(int, clock.split(":"))
        return f"{date}T{hour - 1:02d}:{minute:02d}:00+00:00"

    def block(shift_id, user, area, start, end, kind="duty"):
        return {"id": shift_id, "user_id": user, "area_id": area, "kind": kind, "event_day": date, "start_at": at(start), "end_at": at(end)}

    day = {"date": date, "start_at": at("10:00"), "end_at": at("22:00"), "door_at": at("09:30"), "kind": "event"}
    areas = [{"id": "a-einlass", "name": "Einlass", "staffing": [{"event_day": date, "start_at": at("12:00"), "end_at": at("16:00"), "min": 2, "want": 2}]},
             {"id": "a-bar", "name": "Bar", "staffing": [{"event_day": date, "start_at": at("11:00"), "end_at": at("17:00"), "min": 1, "want": 2}]},
             {"id": "a-kassa", "name": "Kassa", "staffing": []}, {"id": "a-x0", "name": "Station 1", "staffing": []}]
    names = {"anna-1": "Anna Helferin", "max-1": "Max Kasse", "ben-1": "Ben Theke", "pia-1": "Pia Probe"}
    base = [block("s-ben", "ben-1", "a-bar", "11:00", "18:30"), block("s-max", "max-1", "a-kassa", "10:00", "14:00"),
            block("p-max", "max-1", "a-kassa", "12:00", "12:30", "break")]
    anna = [block("s-neu-3", "anna-1", "a-einlass", "12:00", "16:00")]
    short = [block("s-kurz-60", "pia-1", "a-x0", "11:00", "12:00"), block("s-kurz-30", "pia-1", "a-x0", "13:00", "13:30"),
             block("s-kurz-10", "pia-1", "a-x0", "15:00", "15:10"), block("p-kurz", "pia-1", "a-x0", "16:00", "16:20", "break")]
    match = {"pia-1": [{"kind": "match", "title": "Winter-Cup", "start": datetime.fromisoformat(at("13:15")),
                        "end": datetime.fromisoformat(at("14:00"))}]}
    texts = set()
    for shifts, tournaments in ((base, None), (base + anna, None), (base + short, match)):
        texts |= {hint["text"] for hint in duty_checks.evaluate(days=[day], rules=dict(duty_checks.DEFAULT_RULES), areas=areas, shifts=shifts,
                                                                 names=names, tournaments=tournaments)}
    return texts


def test_browser_test_zeigt_nur_hinweise_die_der_server_so_liefert():
    import pathlib
    import re

    spec = (pathlib.Path(__file__).resolve().parents[2] / "frontend" / "e2e" / "dienstplan.spec.js").read_text(encoding="utf-8")
    written = re.findall(r'code: "\w+", level: "\w+", text: "([^"]+)"', spec)
    assert written, "keine Hinweise im nachgestellten Stand gefunden"
    server = _mock_state_hints()
    assert [text for text in written if text not in server] == []


def test_jeder_hinweis_des_servers_hat_im_web_einen_namen():
    """Das Web zeigt über jedem Hinweis seinen Namen (HINT_LABELS in frontend/src/lib/dutyRoster.js) - ein neuer Hinweis am Server
    braucht dort einen, sonst stünde nur „Hinweis“ da."""
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parents[2]
    server = set(re.findall(r'_hint\("(\w+)"', (root / "backend" / "services" / "duty_checks.py").read_text(encoding="utf-8")))
    web = (root / "frontend" / "src" / "lib" / "dutyRoster.js").read_text(encoding="utf-8")
    labels = set(re.findall(r"^\s+(\w+): \"", re.search(r"export const HINT_LABELS = \{(.*?)\};", web, re.S).group(1), re.M))
    assert "day_changed" in server and server - labels == set()
