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

# Zähler → (Einzahl, Mehrzahl) für „Für 500 gespielte Matches“. Ohne Eintrag gilt die Beschreibung der Stufe („6000 Minuten
# gesendet.“) - die Liste wächst mit den Sätzen, die Fabian freigibt.
LABELS: dict[str, tuple[str, str]] = {
    "matches_played": ("gespieltes Match", "gespielte Matches"),
    "matches_won": ("gewonnenes Match", "gewonnene Matches"),
    "match_streak_max": ("Sieg in Folge", "Siege in Folge"),
    "tournaments_registered": ("gespieltes Turnier", "gespielte Turniere"),
    "tournaments_won": ("Turniersieg", "Turniersiege"),
    "podium_finishes": ("Podestplatz", "Podestplätze"),
    "top8_finishes": ("Top-8-Platzierung", "Top-8-Platzierungen"),
    "tournaments_completed_no_forfeit": ("durchgezogenes Turnier", "durchgezogene Turniere"),
    "matches_after_23": ("Match ab 23 Uhr", "Matches ab 23 Uhr"),
    "matches_before_9": ("Match vor 9 Uhr", "Matches vor 9 Uhr"),
    "weekend_matches": ("Match am Wochenende", "Matches am Wochenende"),
    "fastlap_valid_count": ("gültige Runde", "gültige Runden"),
    "distinct_tracks": ("Strecke", "verschiedene Strecken"),
    "pole_count": ("Pole Position", "Pole Positions"),
    "events_attended": ("besuchtes Event", "besuchte Events"),
    "season_points_total": ("Saisonpunkt", "Saisonpunkte"),
    "meetings_attended": ("Generalversammlung", "Generalversammlungen"),
    "teams_founded": ("gegründetes Team", "gegründete Teams"),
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
    "weekend_matches": lambda t: t.weekday() >= 5,
}
# Bei diesen steht die Uhrzeit im Satz („zuletzt um 3:12 Uhr“).
SHOW_TIME = frozenset({"matches_after_23", "matches_before_9", "witching_hour_matches", "night_shift_nights"})

# Wie der Anlass im Satz heißt - mit Name und ohne.
REF_PHRASES: dict[str, tuple[str, str]] = {
    "tournament": ("beim Turnier „{name}“", "bei einem Turnier"),
    "league": ("in der Liga-Staffel „{name}“", "in der Vereinsliga"),
    "fastlap": ("bei der Fast-Lap-Challenge „{name}“", "bei einer Fast-Lap-Challenge"),
    "season": ("in der Saison „{name}“", "in der Saison"),
    "team": ("mit dem Team „{name}“", "mit deinem Team"),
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


def _base(tier: dict, target: int | None) -> str | None:
    """„Für 500 gespielte Matches“ - oder die Beschreibung der Stufe ohne Punkt, sonst „So geht's“."""
    label = LABELS.get(tier.get("condition_key") or "")
    if label and target:
        return f"Für {_number(target)} {label[0] if target == 1 else label[1]}"
    description = " ".join(str(tier.get("description") or "").split())
    if len(description) < GENERIC_BELOW:
        description = _first_sentence(tier.get("how_to") or "") or description
    return description.rstrip(" .") or None


def _place(ref: dict | None) -> str | None:
    if not ref or not ref.get("type"):
        return None
    with_name, without = REF_PHRASES.get(ref["type"], ("", ""))
    if not with_name:
        return None
    return with_name.format(name=ref["name"]) if ref.get("name") and "{name}" in with_name else without


def _clock(value: str | None) -> str | None:
    if not value or ":" not in str(value):
        return None
    hours, minutes = str(value).split(":", 1)
    return f"{int(hours)}:{minutes}" if hours.isdigit() else None


def text(reason: dict, tier: dict, group: dict | None = None) -> str | None:
    """Der Satz zu einem gespeicherten Grund."""
    kind = reason.get("kind")
    if kind == "manual":
        note = str(reason.get("note") or "").strip()
        return f"Verliehen von der Vereinsleitung – „{note}“." if note else MANUAL_TEXT
    place = _place(reason.get("ref"))
    target = _int(reason.get("target")) or _int(tier.get("progress_target"))
    rank = _int(reason.get("rank"))
    if kind == "placement" and rank and place:
        base = _base(tier, target) if target and target > 1 and (tier.get("condition_key") in LABELS) else None
        return f"{base} – zuletzt Platz {rank} {place}." if base else f"Für Platz {rank} {place}."
    negative = bool((group or {}).get("is_negative"))
    if kind == "incident" or negative:
        # Negatives verrät seine Beschreibung nicht - nur wo es vermerkt wurde.
        return f"Vermerkt {place}." if place else None
    base = _base(tier, target)
    if not base:
        return None
    if place:
        clock = _clock((reason.get("detail") or {}).get("time"))
        return f"{base} – zuletzt{f' um {clock} Uhr' if clock else ''} {place}."
    return f"{base}."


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
