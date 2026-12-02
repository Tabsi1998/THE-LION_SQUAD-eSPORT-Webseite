"""Wofür es einen Erfolg gab (#2740): der gespeicherte Grund (``context.reason``) und der Satz daraus (``reason_text``).

Eine Stelle baut beides (``services/achievement_reason.py``). Hier steht fest:

- Zähler: „Für 500 gespielte Matches – zuletzt beim Turnier „Winter Cup 2026“.“ - der Anlass nur, wenn er zum Zähler passt.
- Platzierung: „Für Platz 1 beim Turnier „X“.“ - der Platz nur, wenn er zur Stufe passt.
- Uhrzeit nur bei Erfolgen, die an der Uhrzeit hängen, und nur, wenn sie die Bedingung erfüllt.
- Verwaltung: „Verliehen von der Vereinsleitung.“ - die Notiz nur, wenn sie für die Person gedacht ist (``note_visible``).
- Alte Vergaben ohne Grund: ein Satz aus Bedingung und Ziel der Stufe.
- Negatives verrät keine Beschreibung.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import achievement_counters, achievement_recount  # noqa: E402
from services import achievement_reason as reason  # noqa: E402

AT = "2026-11-28T20:15:00+00:00"
MATCHES = {"code": "matches_played_5", "group_code": "matches_played", "condition_key": "matches_played", "progress_target": 500,
           "description": "500 Matches gespielt."}
MINUTES = {"code": "twitch_minutes_4", "group_code": "twitch_minutes", "condition_key": "twitch_stream_minutes", "progress_target": 6000,
           "description": "6000 Minuten gesendet."}
CHAMPION = {"code": "champion_1", "group_code": "champion", "condition_key": "tournaments_won", "progress_target": 1, "description": "1 Turnier gewonnen."}
CHAMPION_5 = {**CHAMPION, "code": "champion_3", "progress_target": 5, "description": "5 Turniere gewonnen."}
NIGHT = {"code": "night_owl_1", "group_code": "night_owl", "condition_key": "matches_after_23", "progress_target": 1, "description": "1 Match nach 23 Uhr."}
HOLZ = {"code": "neg_holzmedaille", "group_code": "neg_holz", "description": "Platz 4. Knapp daneben."}
SNOW = {"code": "snow_king_1", "group_code": "snow_king", "condition_key": "snowflakes_clicked", "progress_target": 50, "description": "Gefunden.",
        "how_to": "Im Winter fünfzig Schneeflocken anklicken. Höchstens 200 am Tag zählen."}
SPECIAL = {"code": "ehrenloewe_1", "group_code": "ehrenloewe", "manual_only": True, "description": "Für besondere Verdienste."}
NEGATIVE = {"code": "neg_dispute", "group_code": "neg_dispute", "manual_only": True, "description": "Dispute eröffnet."}
NEG_GROUP = {"code": "neg_dispute", "is_negative": True}
WINTER = {"type": "tournament", "id": "t-1", "name": "Winter Cup 2026"}


def counted(tier, current, occasion=None):
    ctx = {"auto_progress": True, "current": current, "target": tier.get("progress_target")}
    return reason.build(tier, ctx, occasion=occasion, at=AT)


def match_at(at, ref=WINTER):
    return reason.occasion("match", ref=dict(ref), at=at)


# ------------------------------------------------------------------ Gespeicherter Grund

def test_counter_with_match_occasion_keeps_count_target_and_ref():
    stored = counted(MATCHES, 503, match_at("2026-11-28T19:00:00+00:00"))
    assert stored["kind"] == "counter" and stored["key"] == "matches_played"
    assert (stored["count"], stored["target"]) == (503, 500)
    assert stored["ref"] == WINTER and stored["at"] == "2026-11-28T19:00:00+00:00"
    assert "detail" not in stored and "rank" not in stored


def test_occasion_only_for_counters_it_feeds():
    # Eine Spiel-Meldung wertet voll aus - die Minuten auf Twitch hat das Spiel nicht gebracht.
    stored = counted(MINUTES, 6010, match_at("2026-11-28T19:00:00+00:00"))
    assert "ref" not in stored and stored["at"] == AT


def test_without_occasion_the_award_time_counts():
    stored = counted(MATCHES, 500)
    assert stored == {"kind": "counter", "key": "matches_played", "count": 500, "target": 500, "at": AT}


def test_no_place_when_the_count_is_far_beyond_the_target():
    # Nachtrag/Altanspruch: 7 von 3 - das Ziel wurde längst vorher erreicht, nicht bei diesem Anlass.
    occ = match_at("2026-11-28T19:00:00+00:00")
    tier3 = {**MATCHES, "progress_target": 3}
    assert "ref" not in counted(tier3, 7, occ)
    assert "ref" not in counted({**MATCHES, "progress_target": 2}, 5, occ)
    # Knapp darüber (ein Spiel mit zwei Zählern, eine verzögerte Auswertung) bleibt der Anlass.
    assert counted(tier3, 4, occ)["ref"] == WINTER
    assert counted({**MATCHES, "progress_target": 1}, 2, occ)["ref"] == WINTER, "doppelt, aber nur +1"
    assert counted(MATCHES, 503, occ)["ref"] == WINTER


def test_time_detail_only_when_the_time_meets_the_condition():
    late = counted(NIGHT, 1, match_at("2026-11-28T22:41:00+00:00"))   # 23:41 in Wien
    assert late["detail"] == {"time": "23:41"} and late["ref"] == WINTER
    early = counted(NIGHT, 1, match_at("2026-11-28T18:00:00+00:00"))   # 19:00 in Wien - zählt nicht für die Nachteule
    assert "ref" not in early and "detail" not in early


def test_placement_rank_only_when_it_fits_the_tier():
    won = counted(CHAMPION, 1, reason.occasion("tournament", ref=dict(WINTER), rank=1))
    assert won["kind"] == "placement" and won["rank"] == 1 and won["ref"] == WINTER
    second = counted(CHAMPION, 1, reason.occasion("tournament", ref=dict(WINTER), rank=2))
    assert second["kind"] == "counter" and "ref" not in second and "rank" not in second
    # Ohne Platz (Team-Turnier über die Warteschlange) kein Anlass - ob dieses Turnier der Sieg war, weiß niemand.
    unknown = counted(CHAMPION, 1, reason.occasion("tournament", ref=dict(WINTER)))
    assert "ref" not in unknown


def test_manual_award_keeps_the_note_only_when_meant_for_the_person():
    internal = reason.build(SPECIAL, {"manual": True, "by": "chef", "note": "LAN-Abend"}, at=AT)
    assert internal == {"kind": "manual", "at": AT}
    visible = reason.build(NEGATIVE, {"manual": True, "by": "chef", "note": " Runde 3 ", "note_visible": True}, at=AT)
    assert visible == {"kind": "manual", "at": AT, "note": "Runde 3"}


def test_incident_with_rank_is_a_placement():
    holz = reason.build(HOLZ, {"tournament_id": "t-1"}, occasion=reason.occasion("tournament", ref=dict(WINTER), rank=4), at=AT)
    assert holz["kind"] == "placement" and holz["rank"] == 4 and holz["ref"] == WINTER


def test_occasion_from_context_of_old_hooks():
    assert reason.from_context({"tournament_id": "t-1"}) == {"event": "incident", "ref": {"type": "tournament", "id": "t-1"}}
    assert reason.from_context({"match_id": "m-1", "cause": "forfeit"}) == {"event": "incident", "ref": {"type": "match", "id": "m-1"}}
    assert reason.from_context({"challenge_id": "c-1", "invalids": 5}) == {"event": "incident", "ref": {"type": "fastlap", "id": "c-1"}}
    assert reason.from_context({"auto_progress": True}) is None and reason.from_context(None) is None


# ------------------------------------------------------------------ Der Satz

def test_text_counter_with_tournament():
    stored = counted(MATCHES, 503, match_at("2026-11-28T19:00:00+00:00"))
    assert reason.text(stored, MATCHES) == "Für 500 gespielte Matches – zuletzt beim Turnier „Winter Cup 2026“."


def test_text_counter_without_label_uses_the_description():
    assert reason.text(counted(MINUTES, 6000), MINUTES) == "6000 Minuten gesendet."
    league = {"type": "league", "id": "t-9", "name": "Liga Season 1 · Staffel A"}
    stored = {"kind": "counter", "key": "twitch_stream_minutes", "target": 6000, "at": AT, "ref": league}
    # Ein eigener Satz aus der Beschreibung: der Ort als zweiter, neutraler Satz - keine „– zuletzt“-Verknüpfung.
    assert reason.text(stored, MINUTES) == "6000 Minuten gesendet. Erreicht in der Liga-Staffel „Liga Season 1 · Staffel A“."


def test_text_large_numbers_and_singular():
    big = {**MATCHES, "progress_target": 2500}
    assert reason.text(counted(big, 2500), big) == "Für 2.500 gespielte Matches."
    first = {**MATCHES, "progress_target": 1}
    assert reason.text(counted(first, 1), first) == "Für dein erstes gespieltes Match."
    # Das erste Mal mit Ort: ohne „zuletzt“.
    assert reason.text(counted(first, 1, match_at(AT)), first) == "Für dein erstes gespieltes Match beim Turnier „Winter Cup 2026“."
    assert reason.text(counted(CHAMPION, 1), CHAMPION) == "Für deinen ersten Turniersieg."
    tracks = {"code": "tracks_1", "condition_key": "distinct_tracks", "progress_target": 1, "description": "1 verschiedene Strecken."}
    assert reason.text(counted(tracks, 1), tracks) == "Für deine erste Strecke."
    clean = {"code": "clean_1", "condition_key": "clean_sheets", "progress_target": 1, "description": "1 Siege zu Null."}
    assert reason.text(counted(clean, 1), clean) == "Für deinen ersten Sieg zu null."


def test_text_team_only_with_its_name():
    founded = {"code": "founder_1", "condition_key": "teams_founded", "progress_target": 1, "description": "1 Team gegründet."}
    named = {"kind": "counter", "target": 1, "ref": {"type": "team", "id": "x", "name": "Lions"}}
    assert reason.text(named, founded) == "Für dein erstes gegründetes Team: „Lions“."
    assert reason.text({"kind": "counter", "target": 1, "ref": {"type": "team", "id": "x"}}, founded) == "Für dein erstes gegründetes Team."
    five = {**founded, "progress_target": 5}
    assert reason.text({**named, "target": 5}, five) == "Für 5 gegründete Teams – zuletzt „Lions“."


def test_text_quotes_and_notes():
    tricky = {"kind": "counter", "target": 500, "ref": {"type": "tournament", "id": "t", "name": "Nacht „Cup“"}}
    assert reason.text(tricky, MATCHES) == "Für 500 gespielte Matches – zuletzt beim Turnier ‚Nacht „Cup“‘."
    both = {**tricky, "ref": {"type": "tournament", "id": "t", "name": "„A“ und ‚B‘"}}
    assert reason.text(both, MATCHES) == "Für 500 gespielte Matches – zuletzt beim Turnier „A“ und ‚B‘."
    assert reason.text({"kind": "manual", "note": "Runde 3 verpasst."}, NEGATIVE) == "Verliehen von der Vereinsleitung – „Runde 3 verpasst“."
    assert reason.text({"kind": "manual", "note": "Runde „3“ verpasst."}, NEGATIVE) == "Verliehen von der Vereinsleitung – ‚Runde „3“ verpasst‘."


def test_text_fixed_sentences_for_odd_descriptions():
    moon = {"code": "full_moon_1", "condition_key": "full_moon_wins", "progress_target": 1, "description": "Gefunden.",
            "how_to": "Ein Match gewinnen, während der Mond voll ist (die Phase wird berechnet)."}
    assert reason.text(counted(moon, 1), moon) == "Für einen Sieg bei Vollmond."
    assert reason.text(counted(moon, 1, match_at(AT)), moon) == "Für einen Sieg bei Vollmond beim Turnier „Winter Cup 2026“."


def test_text_placement():
    won = counted(CHAMPION, 1, reason.occasion("tournament", ref=dict(WINTER), rank=1))
    assert reason.text(won, CHAMPION) == "Für Platz 1 beim Turnier „Winter Cup 2026“."
    fifth = counted(CHAMPION_5, 5, reason.occasion("tournament", ref=dict(WINTER), rank=1))
    assert reason.text(fifth, CHAMPION_5) == "Für 5 Turniersiege – zuletzt Platz 1 beim Turnier „Winter Cup 2026“."


def test_text_time():
    late = counted(NIGHT, 1, match_at("2026-11-28T22:41:00+00:00"))   # 23:41 in Wien
    assert reason.text(late, NIGHT) == "Für dein erstes Match ab 23 Uhr – um 23:41 Uhr beim Turnier „Winter Cup 2026“."
    shift = {"code": "night_shift_1", "group_code": "night_shift", "condition_key": "night_shift_nights", "progress_target": 3,
             "description": "3 Nachtschichten."}
    deep = counted(shift, 3, match_at("2026-11-29T02:12:00+00:00"))   # 3:12 in Wien
    assert reason.text(deep, shift) == "Für 3 Nächte mit fünf Matches zwischen 22 und 6 Uhr – zuletzt um 3:12 Uhr beim Turnier „Winter Cup 2026“."
    owl = {"code": "x", "condition_key": "witching_hour_matches_unbekannt", "progress_target": 1, "description": "Eine Geisterstunde erlebt."}
    stored = {"kind": "counter", "target": 1, "ref": dict(WINTER), "detail": {"time": "00:07"}}
    assert reason.text(stored, owl) == "Eine Geisterstunde erlebt. Erreicht um 0:07 Uhr beim Turnier „Winter Cup 2026“."


def test_text_manual():
    assert reason.text({"kind": "manual", "at": AT}, SPECIAL) == "Verliehen von der Vereinsleitung."
    assert reason.text({"kind": "manual", "at": AT, "note": "Runde 3"}, NEGATIVE) == "Verliehen von der Vereinsleitung – „Runde 3“."


def test_text_without_name_and_without_anything():
    nameless = {"kind": "counter", "key": "matches_played", "target": 500, "at": AT, "ref": {"type": "tournament", "id": "weg"}}
    assert reason.text(nameless, MATCHES) == "Für 500 gespielte Matches – zuletzt bei einem Turnier."
    assert reason.text({"kind": "counter", "at": AT}, {"code": "x"}) is None


def test_generic_description_falls_back_to_the_first_sentence_of_how_to():
    # Im Katalog verhindert test_catalog_sentences_read_well das (Befehlston) - der Rückfall bleibt für neue Stufen.
    unknown = {**SNOW, "condition_key": "neuer_zaehler"}
    assert reason.text(counted(unknown, 50), unknown) == "Im Winter fünfzig Schneeflocken anklicken."
    assert reason.text(counted(SNOW, 50), SNOW) == "Für 50 gefangene Schneeflocken."


# ------------------------------------------------------------------ Gespeichert oder alt

def test_reason_text_prefers_the_stored_reason():
    stored = counted(MATCHES, 503, match_at("2026-11-28T19:00:00+00:00"))
    award = {"tier_code": "matches_played_5", "context": {"auto_progress": True, "reason": stored}}
    assert reason.reason_text(award, MATCHES) == "Für 500 gespielte Matches – zuletzt beim Turnier „Winter Cup 2026“."


def test_old_awards_get_a_sentence_from_the_tier():
    assert reason.reason_text({"context": {"auto_progress": True, "current": 512, "target": 500}}, MATCHES) == "Für 500 gespielte Matches."
    assert reason.reason_text({"context": {}}, MATCHES) == "Für 500 gespielte Matches."
    assert reason.reason_text({}, MINUTES) == "6000 Minuten gesendet."
    assert reason.reason_text({"context": {"migrated_from": "grind_legend"}}, MATCHES) == "Für 500 gespielte Matches."
    # Alte Verwaltungs-Vergabe: die Notiz stand nur im Protokoll.
    assert reason.reason_text({"context": {"manual": True, "note": "LAN"}}, MATCHES) == "Verliehen von der Vereinsleitung."
    assert reason.reason_text({"context": {}}, SPECIAL) == "Verliehen von der Vereinsleitung."
    # Ein alter Text unter „reason“ (Forfeit, später Check-in) ist kein gespeicherter Grund.
    assert reason.reason_text({"context": {"reason": "forfeit", "match_id": "m"}}, MATCHES) == "Für 500 gespielte Matches."


def test_negative_never_shows_its_description():
    assert reason.reason_text({"context": {}}, NEGATIVE, NEG_GROUP) == "Verliehen von der Vereinsleitung."
    assert reason.reason_text({"context": {"match_id": "m"}}, {**NEGATIVE, "manual_only": False}, NEG_GROUP) is None
    incident = {"kind": "incident", "at": AT, "ref": dict(WINTER)}
    assert reason.reason_text({"context": {"reason": incident}}, NEGATIVE, NEG_GROUP) == "Vermerkt beim Turnier „Winter Cup 2026“."
    holz = {"kind": "placement", "rank": 4, "at": AT, "ref": dict(WINTER)}
    # Der Platz verriete die Bedingung der Holzmedaille - Negatives nennt nur, wo es vermerkt wurde.
    assert reason.reason_text({"context": {"reason": holz}}, HOLZ, {"is_negative": True}) == "Vermerkt beim Turnier „Winter Cup 2026“."


# ------------------------------------------------------------------ Wächter

def test_every_named_key_exists():
    known = set(achievement_counters.REGISTRY) | set(achievement_counters.LEGACY_KEYS)
    named = set(reason.LABELS) | set(reason.TIME_RULES) | set(reason.RANK_RULES)
    for keys in reason.EVENT_KEYS.values():
        named |= set(keys)
    assert named <= known, sorted(named - known)
    # Spiel-Anlässe kommen aus den Quellen der Zähler - dieselbe Zuordnung wie im stillen Modus (#2340).
    assert reason.keys_for("match") == achievement_recount.loud_keys({"match"})
    assert "matches_played" in reason.keys_for("match") and "twitch_stream_minutes" not in reason.keys_for("match")
    assert reason.keys_for("unbekannt") == frozenset()


def test_catalog_sentences_read_well():
    """Jede Stufe des Katalogs: jeder Zähler mit möglichem Anlass hat einen „Für …“-Satz, kein Satz kommt aus der
    Anleitung (Befehlston), keiner holpert bei 1 („1 Siege“) oder doppelt in der Zeichensetzung."""
    import achievement_catalog as catalog

    reachable = set()
    for event in ("match", "fastlap", "season", *reason.EVENT_KEYS):
        reachable |= reason.keys_for(event)
    assert reachable <= set(reason.LABELS) | set(reason.SENTENCES), sorted(reachable - set(reason.LABELS) - set(reason.SENTENCES))
    groups = {g["code"]: g for g in catalog.ACHIEVEMENT_GROUPS}
    ref = dict(WINTER)
    bad = []
    for tier in catalog.ACHIEVEMENT_TIERS:
        key = tier.get("condition_key")
        group = groups.get(tier.get("group_code"), {})
        if key and key not in reason.LABELS and key not in reason.SENTENCES and not group.get("is_negative"):
            description = " ".join(str(tier.get("description") or "").split())
            if len(description) < reason.GENERIC_BELOW:
                bad.append(f"{tier['code']}: Satz käme aus der Anleitung")
            first_word = description.split(" ")[1:2]
            if tier.get("progress_target") == 1 and description.startswith("1 ") and first_word and first_word[0].endswith(("e", "en", "n", "s")) \
                    and first_word[0] not in ONE_OK:
                bad.append(f"{tier['code']}: {description}")
        for stored in ({"kind": "counter", "target": tier.get("progress_target")},
                       {"kind": "counter", "target": tier.get("progress_target"), "ref": ref, "detail": {"time": "00:07"}}):
            sentence = reason.text(stored, tier, group)
            if sentence and any(mark in sentence for mark in ("..", ". –", "!.", "?.", " .", "“.“", "„„")):
                bad.append(f"{tier['code']}: {sentence}")
    assert not bad, "\n".join(bad)


# Einzahl-Wörter nach „1 “, die auf -e/-en/-n/-s enden und trotzdem stimmen.
ONE_OK = {"Kategorie", "Ehrung", "Rückmeldung", "geheimen", "Jahresrückblick", "Gewinn"}
