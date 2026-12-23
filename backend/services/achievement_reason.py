"""Wofür es einen Erfolg gab (#2740): der Grund an der Vergabe und der Satz daraus - an einer Stelle.

**Gespeichert** wird der Grund bei jeder Vergabe in ``user_achievements.context.reason`` (``badges.award_doc``), nur intern:

- ``kind``: ``counter`` (ein Zähler hat das Ziel erreicht), ``placement`` (ein Platz in einem Turnier), ``manual`` (von der
  Vereinsleitung verliehen) oder ``incident`` (ein Vorfall, etwa ein Dispute).
- ``key``, ``count``, ``target``: Zähler, Stand bei der Vergabe und Ziel der Stufe (bei ``counter``/``placement``).
- ``at``: wann es passiert ist - der Moment des Anlasses (Spiel beendet), sonst der Moment der Vergabe.
- ``ref`` (nur, wenn der Anlass bekannt ist und zur Stufe passt): ``{type, id, name}`` - ``type`` ist ``tournament``,
  ``league`` (Liga-Staffel), ``fastlap``, ``season``, ``team`` oder ``match``; ``name`` steht so, wie er zum
  Zeitpunkt der Vergabe hieß (umbenannt danach bleibt der alte Name).
- ``rank``: der Platz (``placement``); ``detail``: ``{"time": "23:41"}`` bei Erfolgen, die an der Uhrzeit hängen.
- ``note``: nur bei ``manual`` und nur, wenn die Notiz für die Person gedacht ist (``note_visible``, „Meine Strafen“).

Der **Anlass** (``occasion``) kommt von dem, der auswertet: ``{event, ref, at, rank}``. ``event`` sagt, welche Zähler er
speist (``keys_for``) - eine Spiel-Meldung wertet voll aus, aber nur die Spiel-Zähler bekommen das Turnier als Anlass. Ein
Platz nur dort, wo er zur Stufe passt (``RANK_RULES``), eine Uhrzeit nur, wenn sie die Bedingung erfüllt (``TIME_RULES``).
Den Namen holt ``resolve`` erst bei einer Vergabe - in der Warteschlange steht nur die Kennung.

**Der Satz** (``reason_text``) wird am Server gebaut, kurz und neutral: „Für 500 gespielte Matches – zuletzt beim Turnier
„Winter Cup 2026“.“ Alte Vergaben ohne Grund bekommen einen Satz aus Bedingung und Ziel der Stufe. Ausgeliefert wird er nur
in den eigenen Ansichten (``/achievements/me`` und ``/me/ceremony``) - nie auf fremden Profilen, beim Teilen oder auf Discord.
"""
from __future__ import annotations

import logging

from services.date_text import as_vienna

logger = logging.getLogger("tls.achievements.reason")

MANUAL_TEXT = "Verliehen von der Vereinsleitung."
MAX_NAME = 120
MAX_NOTE = 200
# Ab wie viel über dem Ziel kein Ort mehr (``far_beyond``).
FAR_BEYOND_MIN = 2

# Zähler → (beim ersten Mal, Mehrzahl): „Für deinen ersten Turniersieg“, „Für 500 gespielte Matches“. Ohne Eintrag gilt die
# Beschreibung der Stufe als eigener Satz („6000 Minuten gesendet.“). Jeder Zähler, der einen Anlass bekommen kann, steht
# hier (Wächter-Test), dazu die, deren Beschreibung bei 1 holpert („1 Siege zu Null“).
LABELS: dict[str, tuple[str, str]] = {
    # Spielen
    "matches_played": ("dein erstes gespieltes Match", "gespielte Matches"),
    "matches_won": ("deinen ersten Sieg", "gewonnene Matches"),
    "match_streak_max": ("deinen ersten Sieg", "Siege in Folge"),
    "matches_after_23": ("dein erstes Match ab 23 Uhr", "Matches ab 23 Uhr"),
    "matches_before_9": ("dein erstes Match vor 9 Uhr", "Matches vor 9 Uhr"),
    "weekend_matches": ("dein erstes Match am Wochenende", "Matches am Wochenende"),
    "witching_hour_matches": ("dein erstes Match zwischen 0:00 und 0:15 Uhr", "Matches zwischen 0:00 und 0:15 Uhr"),
    "night_shift_nights": ("deine erste Nacht mit fünf Matches zwischen 22 und 6 Uhr", "Nächte mit fünf Matches zwischen 22 und 6 Uhr"),
    "night_owl_matches": ("dein erstes Match zwischen 2 und 4 Uhr", "Matches zwischen 2 und 4 Uhr"),
    "clean_sheets": ("deinen ersten Sieg zu null", "Siege zu null"),
    "comebacks": ("dein erstes Comeback", "Comebacks"),
    "deciders_won": ("deine erste gewonnene Entscheidungskarte", "gewonnene Entscheidungskarten"),
    "full_distance_series": ("deine erste Serie über die volle Distanz", "Serien über die volle Distanz"),
    "bracket_resets_won": ("deinen ersten gewonnenen Bracket Reset", "gewonnene Bracket Resets"),
    "upsets": ("deinen ersten Sieg gegen besser Gesetzte", "Siege gegen besser Gesetzte"),
    "same_opponent_max": ("dein erstes Match gegen denselben Gegner", "Matches gegen denselben Gegner"),
    "distinct_maps": ("deine erste Karte", "verschiedene Karten"),
    "matches_ready_on_time": ("dein erstes pünktliches Match", "pünktliche Matches"),
    "results_reported_accepted": ("dein erstes gemeldetes Ergebnis", "gemeldete Ergebnisse"),
    "dispute_free_streak": ("dein erstes Match ohne Dispute", "Matches in Folge ohne Dispute"),
    "streamed_matches": ("dein erstes Match im Rampenlicht", "Matches im Rampenlicht"),
    "commendations_given": ("dein erstes gegebenes GG", "gegebene GGs"),
    "commendations_received": ("dein erstes erhaltenes GG", "erhaltene GGs"),
    "team_match_wins": ("deinen ersten Team-Sieg", "Team-Siege"),
    "disputes_resolved_as_staff": ("deinen ersten entschiedenen Dispute", "entschiedene Disputes"),
    "win_rate_qualified": ("deine erste Siegquote", "% Siegquote bei mindestens 30 Matches"),
    "match_months_streak_max": ("deinen ersten Monat mit Matches", "Monate in Folge mit Matches"),
    "distinct_game_wins_one_season": ("deinen ersten Sieg in einer Saison", "Siege in verschiedenen Spielen in einer Saison"),
    # Turniere
    "tournaments_registered": ("dein erstes gespieltes Turnier", "gespielte Turniere"),
    "tournaments_won": ("deinen ersten Turniersieg", "Turniersiege"),
    "tournaments_won_undefeated": ("deinen ersten ungeschlagenen Turniersieg", "ungeschlagene Turniersiege"),
    "podium_finishes": ("deinen ersten Podestplatz", "Podestplätze"),
    "top8_finishes": ("deine erste Top-8-Platzierung", "Top-8-Platzierungen"),
    "finals_played": ("dein erstes Finale", "gespielte Finals"),
    "lower_bracket_top4": ("deinen ersten Lower-Bracket-Lauf in die Top 4", "Lower-Bracket-Läufe in die Top 4"),
    "group_stage_firsts": ("deinen ersten Gruppensieg", "Gruppensiege"),
    "tournaments_completed": ("dein erstes abgeschlossenes Turnier", "abgeschlossene Turniere"),
    "tournaments_completed_no_forfeit": ("dein erstes durchgezogenes Turnier", "durchgezogene Turniere"),
    "team_tournaments_played": ("dein erstes Teamturnier", "Teamturniere"),
    "tournaments_staffed_completed": ("dein erstes geleitetes Turnier", "geleitete Turniere"),
    "prizes_received": ("deinen ersten Preis", "Preise"),
    "rank_4_count": ("deinen ersten vierten Platz", "vierte Plätze"),
    "distinct_games_registered": ("dein erstes Spiel", "verschiedene Spiele"),
    "distinct_formats": ("dein erstes Format", "verschiedene Formate"),
    "first_checkins": ("deinen ersten Check-in als Erste:r", "Check-ins als Erste:r"),
    "checkin_streak": ("deinen ersten Check-in", "Check-ins in Folge"),
    "fast_registrations": ("deine erste schnelle Anmeldung", "schnelle Anmeldungen"),
    "own_tournament_streams": ("dein erstes live gestreamtes Turnier", "live gestreamte Turniere"),
    # Fast Lap
    "fastlap_valid_count": ("deine erste gültige Runde", "gültige Runden"),
    "distinct_tracks": ("deine erste Strecke", "verschiedene Strecken"),
    "pole_count": ("deine erste Pole Position", "Pole Positions"),
    "pb_improvements": ("deine erste verbesserte Bestzeit", "verbesserte Bestzeiten"),
    "sub_target_laps": ("deine erste Runde unter der Zielzeit", "Runden unter der Zielzeit"),
    "track_records_held": ("deinen ersten Streckenrekord", "Streckenrekorde"),
    "consistent_sessions": ("deine erste konstant gefahrene Strecke", "konstant gefahrene Strecken"),
    "championship_top3": ("deine erste Top-3-Platzierung in einer Championship", "Top-3-Platzierungen in Championships"),
    "grand_prix_entries": ("deine erste Grand-Prix-Anmeldung", "Grand-Prix-Anmeldungen"),
    "palindrome_laps": ("deine erste Palindrom-Runde", "Palindrom-Runden"),
    # Saison
    "season_points_total": ("deinen ersten Saisonpunkt", "Saisonpunkte"),
    "season_wins": ("deinen ersten Saisonsieg", "Saisonsiege"),
    "season_top10_finishes": ("deine erste Top-10-Platzierung in einer Saison", "Top-10-Platzierungen in Saisons"),
    "season_climbs_10": ("deinen ersten Aufstieg um zehn Plätze", "Aufstiege um zehn Plätze"),
    "season_openers_played": ("deinen ersten gespielten Saisonstart", "gespielte Saisonstarts"),
    "seasons_active": ("deine erste aktive Saison", "aktive Saisons"),
    "seasons_fully_played": ("deine erste komplett gespielte Saison", "komplett gespielte Saisons"),
    # Teams
    "teams_founded": ("dein erstes gegründetes Team", "gegründete Teams"),
    "team_invites_accepted": ("deine erste angenommene Einladung", "angenommene Einladungen"),
    # Verein und Community - Beschreibungen, die bei 1 holpern
    "events_attended": ("dein erstes besuchtes Event", "besuchte Events"),
    "club_events_attended": ("dein erstes internes Event", "interne Events"),
    "events_hosted_completed": ("dein erstes ausgerichtetes Event", "ausgerichtete Events"),
    "meetings_attended": ("deine erste Generalversammlung", "Generalversammlungen"),
    "meetings_first_admitted": ("deinen ersten Einlass als Erste:r bei einer Generalversammlung",
                                "Generalversammlungen, bei denen du zuerst eingelassen wurdest"),
    "member_documents_opened": ("dein erstes gelesenes Vereinsdokument", "gelesene Vereinsdokumente"),
    "external_podiums": ("deinen ersten Podestplatz bei einem externen Wettbewerb", "Podestplätze bei externen Wettbewerben"),
    "external_seasons": ("deine erste zu Ende gespielte externe Saison", "zu Ende gespielte externe Saisons"),
    "community_messages_sent": ("deine erste Nachricht in offenen Chats", "Nachrichten in offenen Chats"),
    "discord_messages": ("deine erste Nachricht auf Discord", "Nachrichten auf Discord"),
    "friends_count": ("deine erste Freundschaft", "Freundschaften"),
    "gallery_uploads_approved": ("dein erstes Foto in der Galerie", "Fotos in der Galerie"),
    "reports_actioned": ("deine erste Meldung mit Folgen", "Meldungen mit Folgen"),
    "stickers_collected": ("deinen ersten Sticker", "verschiedene Sticker"),
    "distinct_platforms": ("deine erste Plattform im Profil", "Plattformen im Profil"),
    "birthday_logins": ("deinen ersten Geburtstag bei uns", "Geburtstage bei uns"),
    "prestige_stars": ("deinen ersten Prestige-Stern", "Prestige-Sterne"),
    "twitch_live_sessions": ("deine erste Live-Session", "Live-Sessions"),
    "clips_synced": ("deinen ersten Clip", "Clips"),
    "easter_eggs_found": ("dein erstes Osterei", "gefundene Ostereier"),
    "snowflakes_clicked": ("deine erste Schneeflocke", "gefangene Schneeflocken"),
    "leap_day_logins": ("deinen ersten Besuch an einem Schalttag", "Besuche an Schalttagen"),
    "logo_clicks": ("deinen ersten Klick auf das Logo", "Klicks auf das Logo"),
}
# Einmalige Erfolge, deren Beschreibung oder Anleitung als „Wofür“ nicht taugt (Befehlston, Beispiel, abgeschnitten).
SENTENCES: dict[str, str] = {
    "echo_results": "Für drei Matches in Folge mit demselben Endstand",
    "full_moon_wins": "Für einen Sieg bei Vollmond",
    "lucky_seven_days": "Für sieben Siege an einem Siebten",
    "konami_found": "Für den Konami-Code auf der Website",
    "lost_404": "Für den Löwen auf einer Seite, die es nicht gibt",
    "loewen_sprung_days": "Für 500 Punkte im Löwen-Sprung auf einer Seite, die es nicht gibt",
    "audience_votes_won": "Für den Sieg in einer Live-Abstimmung des Publikums am Event-Abend",
    "explorer_done": "Für einen Besuch in allen Bereichen der Website",
    "profile_completed_fast": "Für ein vollständiges Profil binnen zehn Minuten nach der Registrierung",
}

# Anlass → die Zähler, die er speist. Spiel, Fast Lap und Saison über die Quellen der Zähler (dieselbe Zuordnung wie im
# stillen Modus, achievement_recount.loud_keys); die anderen genau, weil ihre Quelle mehr umfasst als das Ereignis.
SOURCE_EVENTS: dict[str, tuple[str, ...]] = {"match": ("match",), "fastlap": ("fastlap",), "season": ("season",)}
EVENT_KEYS: dict[str, frozenset[str]] = {
    # Turnier veröffentlicht: Platzierungen, Abschluss, Gewinne, Jahreswertung.
    "tournament": frozenset({
        "tournaments_won", "podium_finishes", "rank_4_count", "top8_finishes", "finals_played", "tournaments_completed",
        "tournaments_completed_no_forfeit", "lower_bracket_top4", "tournaments_won_undefeated", "group_stage_firsts",
        "distinct_game_wins_one_season", "tournaments_staffed_completed", "prizes_received", "team_tournaments_played",
        "season_points_total",
    }),
    "checkin": frozenset({"first_checkins", "checkin_streak"}),
    "registration": frozenset({"fast_registrations", "grand_prix_entries"}),
    "team_created": frozenset({"teams_founded"}),
    "team_joined": frozenset({"team_invites_accepted"}),
}

# Der Platz muss zur Stufe passen: ein Turniersieg nur mit Platz 1. Ohne Platz kein Anlass - ob es dieses Turnier war, weiß
# dann niemand.
RANK_RULES = {
    "tournaments_won": lambda rank: rank == 1,
    "podium_finishes": lambda rank: rank <= 3,
    "rank_4_count": lambda rank: rank == 4,
    "top8_finishes": lambda rank: rank <= 8,
}
# Zeit-Erfolge (Wiener Uhr, wie die Zähler): der Anlass nur, wenn seine Uhrzeit die Bedingung erfüllt.
TIME_RULES = {
    "matches_after_23": lambda t: t.hour >= 23,
    "matches_before_9": lambda t: t.hour < 9,
    "witching_hour_matches": lambda t: t.hour == 0 and t.minute < 15,
    "night_shift_nights": lambda t: t.hour >= 22 or t.hour < 6,
    "night_owl_matches": lambda t: 2 <= t.hour < 4,
    "weekend_matches": lambda t: t.weekday() >= 5,
}
# Bei diesen steht die Uhrzeit im Satz („zuletzt um 3:12 Uhr“).
SHOW_TIME = frozenset({"matches_after_23", "matches_before_9", "witching_hour_matches", "night_shift_nights", "night_owl_matches"})

# Wie der Anlass im Satz heißt - mit Name und ohne.
REF_PHRASES: dict[str, tuple[str, str | None]] = {
    "tournament": ("beim Turnier {name}", "bei einem Turnier"),
    "league": ("in der Liga-Staffel {name}", "in der Vereinsliga"),
    "fastlap": ("bei der Fast-Lap-Challenge {name}", "bei einer Fast-Lap-Challenge"),
    "season": ("in der Saison {name}", "in der Saison"),
    # Nur der Name („Für dein erstes gegründetes Team: „Lions““). Ohne Namen kein Ort - „mit deinem Team“ hinter „Für dein
    # erstes gegründetes Team“ wäre ein halber Satz.
    "team": ("{name}", None),
    "match": ("bei einem Match", "bei einem Match"),
}
# Beschreibungen, die nichts sagen („Gefunden.“) - dann der erste Satz von „So geht's“.
GENERIC_BELOW = 12


# ------------------------------------------------------------------ Anlass

def occasion(event: str, *, ref: dict | None = None, at: str | None = None, rank: int | None = None) -> dict:
    """Ein Anlass für die Auswertung - nur Kennungen, der Name kommt bei der Vergabe (``resolve``)."""
    out: dict = {"event": event}
    if ref and ref.get("type"):
        out["ref"] = {key: ref[key] for key in ("type", "id", "name") if ref.get(key)}
    if at:
        out["at"] = str(at)
    if rank:
        out["rank"] = int(rank)
    return out


def from_context(context: dict | None) -> dict | None:
    """Ältere Auslöser (Holzmedaille, ungültige Runden, Dispute, Forfeit, später Check-in) nennen ihren Bezug nur im
    ``context`` - daraus ein Anlass."""
    ctx = context or {}
    for field, kind in (("tournament_id", "tournament"), ("match_id", "match"), ("challenge_id", "fastlap")):
        if ctx.get(field):
            return {"event": "incident", "ref": {"type": kind, "id": str(ctx[field])}}
    return None


def keys_for(event: str | None) -> frozenset[str]:
    if event in EVENT_KEYS:
        return EVENT_KEYS[event]
    if event in SOURCE_EVENTS:
        from services.achievement_recount import loud_keys

        return loud_keys(SOURCE_EVENTS[event])
    return frozenset()


async def resolve(db, occ: dict | None) -> dict | None:
    """Den Namen zum Anlass holen - einmal, bei der Vergabe. Ein Match wird zu seinem Turnier, ein Turnier der Liga zur
    Staffel. Fehlt etwas, bleibt der Anlass ohne Namen."""
    if not occ or occ.get("resolved") or not occ.get("ref"):
        return occ
    ref = dict(occ["ref"])
    kind, ref_id = ref.get("type"), ref.get("id")
    try:
        if kind == "match" and ref_id:
            match = await db.matches_v2.find_one({"id": ref_id}, {"_id": 0, "tournament_id": 1}) or {}
            if match.get("tournament_id"):
                kind, ref_id = "tournament", match["tournament_id"]
                ref = {"type": kind, "id": ref_id}
        if kind in ("tournament", "league") and ref_id:
            from services.league_scope import is_league_staffel

            row = await db.tournaments.find_one({"id": ref_id}, {"_id": 0, "title": 1, "league_context": 1}) or {}
            ref["type"] = "league" if is_league_staffel(row) else "tournament"
            ref["name"] = row.get("title")
        elif kind == "fastlap" and ref_id:
            ref["name"] = ((await db.f1_challenges.find_one({"id": ref_id}, {"_id": 0, "title": 1})) or {}).get("title")
        elif kind == "team" and ref_id:
            ref["name"] = ((await db.teams.find_one({"id": ref_id}, {"_id": 0, "name": 1})) or {}).get("name")
        elif kind == "season" and ref_id:
            ref["name"] = ((await db.seasons.find_one({"id": ref_id}, {"_id": 0, "name": 1})) or {}).get("name")
    except Exception:  # noqa: BLE001 - ohne Namen geht der Grund auch
        logger.debug("[achievements] Anlass ohne Namen", exc_info=True)
    name = str(ref.get("name") or "").strip()[:MAX_NAME]
    ref = {key: value for key, value in {**ref, "name": name}.items() if value}
    return {**occ, "ref": ref, "resolved": True}


def applies(key: str | None, occ: dict | None) -> bool:
    """Hat dieser Anlass den Zähler gebracht? Nur dann steht er im Grund."""
    if not occ or not occ.get("ref") or not key or key not in keys_for(occ.get("event")):
        return False
    if key in RANK_RULES:
        rank = occ.get("rank")
        return bool(rank) and RANK_RULES[key](int(rank))
    if key in TIME_RULES:
        local = as_vienna(occ.get("at"))
        return bool(local) and TIME_RULES[key](local)
    return True


# ------------------------------------------------------------------ Gespeicherter Grund

def _int(value) -> int | None:
    try:
        return int(value) if value is not None and value != "" else None
    except (TypeError, ValueError):
        return None


def far_beyond(count: int | None, target: int | None) -> bool:
    """Liegt der Zähler weit über dem Ziel (ab dem 1,5-fachen und mindestens +2), wurde das Ziel längst vorher erreicht -
    ein Altanspruch oder Nachtrag. Dann nennt der Grund keinen Ort, nur die Zahl."""
    if not count or not target:
        return False
    return count >= 1.5 * target and count - target >= FAR_BEYOND_MIN


def _ref(ref: dict) -> dict:
    return {key: ref[key] for key in ("type", "id", "name") if ref.get(key)}


def build(tier: dict, context: dict | None, *, occasion: dict | None = None, at: str) -> dict:
    """Der Grund einer Vergabe - für ``context.reason``. ``occasion`` aus der Auswertung oder dem Auslöser."""
    ctx = context or {}
    if ctx.get("manual"):
        out = {"kind": "manual", "at": at}
        note = str(ctx.get("note") or "").strip()
        if ctx.get("note_visible") and note:
            out["note"] = note[:MAX_NOTE]
        return out
    key = tier.get("condition_key") or None
    if ctx.get("auto_progress"):
        out = {"kind": "counter", "key": key, "count": _int(ctx.get("current")), "target": _int(tier.get("progress_target")), "at": at}
        if not applies(key, occasion) or far_beyond(out["count"], out["target"]):
            return out
    else:
        out = {"kind": "incident", "at": at}
        if _int(ctx.get("invalids")):
            out["count"] = _int(ctx.get("invalids"))
        if not occasion or not occasion.get("ref"):
            return out
    out["ref"] = _ref(occasion["ref"])
    if occasion.get("at"):
        out["at"] = occasion["at"]
    if occasion.get("rank") and (out["kind"] == "incident" or key in RANK_RULES):
        out["kind"] = "placement"
        out["rank"] = int(occasion["rank"])
    if key in SHOW_TIME:
        local = as_vienna(occasion.get("at"))
        if local:
            out["detail"] = {"time": local.strftime("%H:%M")}
    return out


# ------------------------------------------------------------------ Der Satz

def _number(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _first_sentence(text: str) -> str:
    """Bis zum ersten Satzzeichen, auf das ein Leerzeichen oder das Ende folgt - ohne regulären Ausdruck."""
    text = " ".join(str(text or "").split())
    for index, char in enumerate(text):
        if char in ".!?" and (index + 1 == len(text) or text[index + 1] == " "):
            return text[:index + 1]
    return text


class _Base(tuple):
    """Der Kern des Satzes: Text, ob er ein „Für …“ ist (sonst ein eigener Satz aus der Beschreibung) und ob es das erste
    Mal ist („Für deinen ersten Turniersieg“ - dann ohne „zuletzt“)."""

    text = property(lambda self: self[0])
    labelled = property(lambda self: self[1])
    first = property(lambda self: self[2])


def _base(tier: dict, target: int | None) -> _Base | None:
    """„Für 500 gespielte Matches“, „Für deinen ersten Turniersieg“ - oder die Beschreibung der Stufe ohne Punkt, bei einer
    nichtssagenden Beschreibung der erste Satz von „So geht's“."""
    key = tier.get("condition_key") or ""
    label = LABELS.get(key)
    if label and target:
        return _Base((f"Für {label[0]}", True, True) if target == 1 else (f"Für {_number(target)} {label[1]}", True, False))
    if key in SENTENCES:
        return _Base((SENTENCES[key], True, True))
    description = " ".join(str(tier.get("description") or "").split())
    if len(description) < GENERIC_BELOW:
        description = _first_sentence(tier.get("how_to") or "") or description
    description = description.rstrip(" .")
    return _Base((description, False, False)) if description else None


def quoted(value: str) -> str:
    """In „…“ - steht darin schon „ oder “, in ‚…‘; steht auch ‚ oder ‘ darin, ohne Zeichen."""
    value = str(value)
    if not any(mark in value for mark in "„“\""):
        return f"„{value}“"
    if not any(mark in value for mark in "‚‘"):
        return f"‚{value}‘"
    return value


def _place(ref: dict | None) -> str | None:
    """„beim Turnier „X““ - ein Team nur mit Namen (ohne bliebe nur ein halber Satz)."""
    if not ref or not ref.get("type") or ref["type"] not in REF_PHRASES:
        return None
    with_name, without = REF_PHRASES[ref["type"]]
    if ref.get("name") and "{name}" in with_name:
        return with_name.format(name=quoted(ref["name"]))
    return without


def _clock(value: str | None) -> str | None:
    if not value or ":" not in str(value):
        return None
    hours, minutes = str(value).split(":", 1)
    return f"{int(hours)}:{minutes}" if hours.isdigit() else None


def text(reason: dict, tier: dict, group: dict | None = None) -> str | None:
    """Der Satz zu einem gespeicherten Grund."""
    kind = reason.get("kind")
    if kind == "manual":
        note = str(reason.get("note") or "").strip().rstrip(" .")
        return f"Verliehen von der Vereinsleitung – {quoted(note)}." if note else MANUAL_TEXT
    place = _place(reason.get("ref"))
    target = _int(reason.get("target")) or _int(tier.get("progress_target"))
    rank = _int(reason.get("rank"))
    negative = bool((group or {}).get("is_negative"))
    if kind == "incident" or negative:
        # Negatives verrät nie seine Bedingung - weder die Beschreibung noch den Platz (Holzmedaille: Platz 4), nur wo es
        # vermerkt wurde. Darum vor dem Platz.
        return f"Vermerkt {place}." if place else None
    if kind == "placement" and rank and place:
        base = _base(tier, target) if target and target > 1 and tier.get("condition_key") in LABELS else None
        return f"{base.text} – zuletzt Platz {rank} {place}." if base else f"Für Platz {rank} {place}."
    base = _base(tier, target)
    if not base:
        return None
    if not place:
        return f"{base.text}."
    clock = _clock((reason.get("detail") or {}).get("time"))
    when = f" um {clock} Uhr" if clock else ""
    if (reason.get("ref") or {}).get("type") == "team":
        if not base.labelled:
            return f"{base.text}. Erreicht mit dem Team {place}."
        return f"{base.text}: {place}." if base.first else f"{base.text} – zuletzt {place}."
    if not base.labelled:
        # Ein eigener Satz aus der Beschreibung: der Ort als zweiter, neutraler Satz („Level 5 erreicht“ ohne Doppelung).
        if base.text.endswith(" erreicht"):
            return f"{base.text}{when} {place}."
        return f"{base.text}. Erreicht{when} {place}."
    if base.first:
        return f"{base.text}{f' –{when}' if when else ''} {place}."
    return f"{base.text} – zuletzt{when} {place}."


def reason_text(award: dict, tier: dict, group: dict | None = None) -> str | None:
    """Der Satz zu einer Vergabe: aus dem gespeicherten Grund, bei alten Vergaben aus der Stufe."""
    ctx = award.get("context") or {}
    stored = ctx.get("reason")
    if isinstance(stored, dict) and stored.get("kind"):
        return text(stored, tier, group)
    if ctx.get("manual"):
        return text(build(tier, ctx, at=""), tier, group)
    if (group or {}).get("is_negative"):
        return MANUAL_TEXT if tier.get("manual_only") else None
    if tier.get("manual_only"):
        return MANUAL_TEXT
    return text({"kind": "counter", "target": _int(tier.get("progress_target"))}, tier, group)


async def texts_for_codes(db, user_id: str, codes: list[str]) -> dict[str, str]:
    """Die Sätze zu eigenen Vergaben (Zeremonie) - Stufen-Code → Satz, ohne die, zu denen es keinen gibt."""
    codes = [code for code in codes or [] if code]
    if not codes:
        return {}
    awards = await db.user_achievements.find({"user_id": user_id, "tier_code": {"$in": codes}}, {"_id": 0, "tier_code": 1, "context": 1}).to_list(len(codes))
    tiers = {t["code"]: t async for t in db.achievements.find({"code": {"$in": codes}}, {"_id": 0})}
    group_codes = sorted({t.get("group_code") for t in tiers.values() if t.get("group_code")})
    groups = {g["code"]: g async for g in db.achievement_groups.find({"code": {"$in": group_codes}}, {"_id": 0})}
    out = {}
    for award in awards:
        tier = tiers.get(award.get("tier_code"))
        if not tier:
            continue
        sentence = reason_text(award, tier, groups.get(tier.get("group_code")))
        if sentence:
            out[award["tier_code"]] = sentence
    return out
