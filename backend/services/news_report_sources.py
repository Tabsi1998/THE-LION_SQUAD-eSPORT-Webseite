"""News-Entwurf aus einem abgeschlossenen Turnier, einer Fast Lap oder einer Serie (#1668) - die Daten.

Je Art eine Funktion, die die Daten für die Textbausteine (``services/news_report_text.py``) sammelt. Gerechnet wird
nichts Neues - es gelten dieselben Lesewege wie auf den öffentlichen Seiten:

- **Turnier:** Rangliste, Podest und Namen wie im Rückblick des Events (``services/event_recap.py``) - erst, wenn das
  Turnier beendet, veröffentlicht oder archiviert ist. Gesperrte und gelöschte Konten stehen als „Spieler“ da.
- **Fast Lap:** Wertung und Podest wie im Rückblick. Namen nach der Profilregel für Fremde (#2700): wer kein gelistetes
  Profil hat, steht unter dem Namen, den auch die öffentliche Bestenliste zeigt. Erst, wenn die Fast Lap vorbei ist.
- **Serie:** genau das, was die Serienseite liefert (``reference_series_public_routes.public_series``):
  ausgeblendete Namen kommen gar nicht mit, Vereinsmitglied ist, wer dort so markiert ist. Erst, wenn die Saison
  abgeschlossen ist.

Vereinsmitglieder bei Turnier und Fast Lap: aktive oder Ehrenmitglieder (``member_announcements.member_user_ids``);
ein Team zählt, wenn ein Mitglied darin gespielt hat (Aufstellung wie im Rückblick, nie das heutige Team).

Fehlt etwas oder ist es noch nicht abgeschlossen, kommt ``ReportUnavailable`` mit einer Meldung für die Verwaltung.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from services import event_recap, series_kinds
from services.member_announcements import member_user_ids
from services.profile_avatars import hidden_names, listed_accounts

TABLE_LIMIT = 16
# Im Blick (#1668): das beste Mitglied bekommt den eigenen Absatz, wenn es unter den ersten zehn oder im ersten Drittel ist.
SPOTLIGHT_TOP = 10
RETIREMENT_MARKS = {"dnf", "dns", "dsq"}
VISIBILITY_ORDER = ("public", "community", "members", "internal")


class ReportUnavailable(Exception):
    """Kein Entwurf möglich: ``status`` 404 (gibt es nicht) oder 409 (noch nicht abgeschlossen)."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def stricter(*levels) -> str:
    """Die strengste Sichtbarkeit - der Entwurf ist nie offener als seine Quelle."""
    known = [level for level in levels if level in VISIBILITY_ORDER]
    return max(known, key=VISIBILITY_ORDER.index) if known else "public"


def _table(title: str, columns: list[str], rows: list[dict], *, keep_members: bool = False) -> dict:
    """Die ersten ``TABLE_LIMIT`` Zeilen. ``keep_members``: Zeilen mit Vereinsmitgliedern weiter hinten bleiben drin
    (#1668, Schritt 1) - ausgelassen werden dann nur Plätze ohne Mitglied (``gap``)."""
    shown = rows[:TABLE_LIMIT]
    if keep_members:
        shown += [row for row in rows[TABLE_LIMIT:] if row.get("member")]
    return {"title": title, "columns": columns, "rows": shown, "more": len(rows) - len(shown),
            "gap": keep_members and len(shown) > TABLE_LIMIT}


def _count(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _leaders(counts: dict[str, int], names: dict[str, str]) -> tuple[list[str], int] | None:
    """Wer bei einer Zahl vorne liegt (auch geteilt) - ``None``, wenn niemand mehr als null hat."""
    best = max(counts.values(), default=0)
    if best <= 0:
        return None
    return sorted(names.get(key) or event_recap.NEUTRAL_NAME for key, value in counts.items() if value == best), best


def _leader_text(found: tuple[list[str], int] | None, one: str, many: str) -> str | None:
    if not found:
        return None
    people, value = found
    joined = people[0] if len(people) == 1 else ", ".join(people[:-1]) + " und " + people[-1]
    return f"{joined} ({'je ' if len(people) > 1 else ''}{_plural(value, one, many)})"


async def _game_name(db, game_id) -> str | None:
    if not game_id:
        return None
    game = await db.games.find_one({"id": game_id}, {"_id": 0, "name": 1}) or {}
    return game.get("name")


async def _event(db, event_id) -> dict:
    if not event_id:
        return {}
    return await db.events.find_one({"id": event_id}, {"_id": 0, "id": 1, "name": 1, "location": 1, "banner_url": 1,
                                                        "start_date": 1, "end_date": 1, "visibility": 1}) or {}


def _where(item: dict, event: dict) -> str | None:
    if item.get("event_mode") == "online":
        return "online"
    place = item.get("location") or event.get("location")
    if event.get("name") and place and place != event.get("name"):
        return f"{event['name']}, {place}"
    return event.get("name") or place or None


# ---------------------------------------------------------------- Turnier

def _registration_member(table: dict, reg: dict, members: set[str]) -> bool:
    if reg.get("team_id"):
        return bool(table["players"].get(reg.get("id"), set()) & members)
    return reg.get("user_id") in members


# Modus in Alltagswörtern (#1668, Schritt 3) - steht in der Kurzinfo.
FORMAT_LABELS = {
    "single_elim": "K.-o.-System", "double_elim": "Doppel-K.-o.", "round_robin": "Jeder gegen jeden", "swiss": "Schweizer System",
    "groups": "Gruppen und K.-o.", "ffa": "Jeder gegen jeden in Läufen", "battle_royale": "Battle Royale", "league": "Liga",
    "time_trial": "Zeitfahren", "grand_prix": "Grand Prix", "custom_bracket": "eigener Turnierbaum",
    "ffa_custom_bracket": "Läufe im eigenen Turnierbaum",
}
# Formate mit Endspiel im Baum - dort steht das Finale mit Ergebnis unter den Besonderheiten.
BRACKET_FORMATS = {"single_elim", "double_elim", "groups", "custom_bracket"}
# Formate mit Tabelle aus Spielen - dort steht je Mitglied die Bilanz (Siege und Niederlagen).
RECORD_FORMATS = {"round_robin", "swiss", "league", "groups"}


def _account_href(user: dict | None, listed: set[str]) -> str | None:
    """Link auf das öffentliche Profil eines Kontos (``/u/<name>``) - nur bei gelistetem Profil und aktivem Konto. Der
    News-Editor erkennt den Link als Erwähnung (``mentioned_user_ids``)."""
    if not user or event_recap.account_gone(user) or user.get("id") not in listed or not user.get("username"):
        return None
    return f"/u/{user['username']}"


def _score(match: dict, reg_id: str):
    return next((item.get("score") for item in match.get("results") or [] if item.get("registration_id") == reg_id), None)


async def _final_text(db, tournament_id: str, first: dict | None, second: dict | None) -> str | None:
    """Das Endspiel: das späteste gespielte Duell zwischen Platz 1 und 2 - „A – B 3:1“, ohne Ergebnis nur die Namen."""
    if not first or not second:
        return None
    pair = {first["reg_id"], second["reg_id"]}
    matches = await db.matches_v2.find({"tournament_id": tournament_id, "status": "completed"}, {"_id": 0}).to_list(5000)
    duels = [match for match in matches
             if {slot.get("registration_id") for slot in match.get("slots") or []} == pair]
    if not duels:
        return None
    final = max(duels, key=lambda match: (match.get("stage_number") or 0, match.get("round") or 0, match.get("order") or 0))
    one, two = _score(final, first["reg_id"]), _score(final, second["reg_id"])
    score = f" {one}:{two}" if one is not None and two is not None else ""
    return f"{first['name']} – {second['name']}{score}"


async def tournament_facts(db, tournament_id: str) -> dict:
    tournament = await db.tournaments.find_one({"id": tournament_id}, {"_id": 0})
    if not tournament:
        raise ReportUnavailable(404, "Turnier nicht gefunden.")
    if tournament.get("status") not in event_recap.RESULT_STATUSES:
        raise ReportUnavailable(409, "Den News-Entwurf gibt es, sobald das Turnier beendet ist.")
    table = (await event_recap.tournament_tables(db, [tournament]))[tournament_id]
    regs = table["registrations"]
    users = await event_recap.load_users(db, {reg.get("user_id") for reg in regs.values()})
    members = await member_user_ids(db)
    listed = await listed_accounts(db, {reg.get("user_id") for reg in regs.values() if reg.get("user_id") in members})
    team = tournament.get("team_mode") == "team" or any(reg.get("team_id") for reg in regs.values())
    tournament_format = tournament.get("format")

    ranked = []
    for index, row in enumerate(table["rows"], start=1):
        reg = regs.get(row.get("registration_id"))
        if not reg:
            continue
        wins = row.get("wins") if row.get("wins") is not None else row.get("won")
        losses = row.get("losses") if row.get("losses") is not None else row.get("lost")
        member = _registration_member(table, reg, members)
        # Verlinkt wird nur ein Mitglied, das allein spielt und ein öffentliches Profil hat - ein Team hat kein Konto.
        href = _account_href(users.get(reg.get("user_id")), listed) if member and not reg.get("team_id") else None
        ranked.append({"rank": event_recap._row_rank(row, index), "name": event_recap.registration_name(reg, users),
                       "team": bool(reg.get("team_id")), "wins": _count(wins), "losses": None if losses is None else _count(losses),
                       "points": row.get("points"), "member": member, "href": href, "reg_id": reg["id"]})
    podium = event_recap.podium_from(table, users)
    # Dieselben Zeilen wie ``podium_from``: die ersten drei der Rangliste, ohne Zeilen ohne Anmeldung.
    by_reg = {row["reg_id"]: row for row in ranked}
    podium_regs = [row["registration_id"] for row in table["rows"][:event_recap.PODIUM_SIZE] if row.get("registration_id") in regs]
    for place, reg_id in zip(podium, podium_regs):
        own = by_reg.get(reg_id) or {}
        place["member"], place["href"] = own.get("member", False), own.get("href")
        if place.get("path"):
            # Im Baum (#2336): der Weg aufs Podest zuerst, die gewonnenen Spiele dahinter.
            place["detail"] = ", ".join(part for part in (place["path"], place.get("detail")) if part)

    show_wins = any(row["wins"] for row in ranked)
    show_points = any(row["points"] not in (None, "") for row in ranked)
    columns = ["Platz", "Team" if team else "Name"] + (["Siege"] if show_wins else []) + (["Punkte"] if show_points else [])
    rows = [{"cells": [f"{row['rank']}.", {"text": row["name"], "href": row["href"]}] + ([str(row["wins"])] if show_wins else [])
             + ([str(row["points"]) if row["points"] not in (None, "") else ""] if show_points else []),
             "member": row["member"]} for row in ranked]

    highlights = []
    if tournament_format in BRACKET_FORMATS:
        first = next((row for row in ranked if row["rank"] == 1), None)
        second = next((row for row in ranked if row["rank"] == 2), None)
        final = await _final_text(db, tournament_id, first, second)
        if final:
            highlights.append({"label": "Finale", "text": final})
    most = _leader_text(_leaders({str(i): row["wins"] for i, row in enumerate(ranked)},
                                 {str(i): row["name"] for i, row in enumerate(ranked)}), "Sieg", "Siege")
    if most:
        highlights.append({"label": "Meiste Siege", "text": most})
    if table.get("played"):
        highlights.append({"label": "Gespielte Partien", "text": str(table["played"])})

    record = tournament_format in RECORD_FORMATS
    member_rows = [{"name": row["name"], "href": row["href"], "rank": row["rank"], "of": len(ranked), "team": row["team"],
                    "wins": row["wins"], "points": row["points"] if row["points"] not in (None, "") else None,
                    "losses": row["losses"] if record else None,
                    "feats": [_plural(row["wins"], "Sieg", "Siege")] if row["wins"] and row["rank"] > 1 and not record else []}
                   for row in ranked if row["member"]]
    event = await _event(db, tournament.get("event_id"))
    return {
        "kind": "tournament", "source_id": tournament_id, "name": tournament.get("title") or "Turnier",
        "game": tournament.get("game_name") or await _game_name(db, tournament.get("game_id")),
        "mode": FORMAT_LABELS.get(tournament_format),
        "start": tournament.get("start_date") or event.get("start_date"),
        "end": tournament.get("end_date") or tournament.get("start_date") or event.get("end_date"),
        "where": _where(tournament, event),
        "count": sum(1 for reg in regs.values() if reg.get("status") in event_recap.PARTICIPANT_STATUSES) or len(ranked),
        "count_unit": "teams" if team else "people",
        "podium": podium, "table": _table("Endstand", columns, rows, keep_members=True), "highlights": highlights,
        "members": member_rows,
        "spotlight": pick_spotlight(member_rows),
        "names": {row["name"]: row["href"] for row in ranked if row["href"]},
        "link": f"/tournaments/{tournament.get('slug') or tournament_id}",
        "banner_url": tournament.get("banner_url") or event.get("banner_url"),
        # ``is_public: false`` blendet das Turnier aus Listen und Seite aus - dann bleibt auch der Entwurf intern.
        "visibility": stricter(tournament.get("visibility"), event.get("visibility") if event else None,
                               "internal" if tournament.get("is_public") is False else None),
        "links": {"linked_tournament_ids": [tournament_id], "linked_event_ids": [event["id"]] if event.get("id") else []},
    }


# ---------------------------------------------------------------- Fast Lap

async def fastlap_facts(db, challenge_id: str, now: datetime | None = None) -> dict:
    challenge = await db.f1_challenges.find_one({"id": challenge_id}, {"_id": 0})
    if not challenge:
        raise ReportUnavailable(404, "Fast Lap nicht gefunden.")
    now = now or datetime.now(timezone.utc)
    if challenge.get("status") in event_recap.HIDDEN_STATUSES or not event_recap.challenge_over(challenge, now):
        raise ReportUnavailable(409, "Den News-Entwurf gibt es, sobald die Fast Lap vorbei ist.")
    summary = (await event_recap.fastlap_summaries(db, [challenge]))[challenge_id]
    tracks = summary["tracks"]
    single = len(tracks) == 1
    ranking = (summary["per_track"][tracks[0]["id"]]["results"] if single else summary["standings"]) if tracks else []
    ids = {row["user_id"] for row in summary["standings"]}
    users = await event_recap.load_users(db, ids)
    # Wie für Fremde (#2700): gelistete Profile mit Namen, die übrigen wie auf der öffentlichen Bestenliste.
    named = await listed_accounts(db, ids)
    hidden = await hidden_names(db, ids)
    members = await member_user_ids(db)

    def name(user_id: str) -> str:
        return event_recap.driver_name(user_id, users, named, hidden)

    def href(user_id: str) -> str | None:
        # Nur Mitglieder mit öffentlichem Profil (``named`` = gelistet) - wie beim Turnier.
        return _account_href(users.get(user_id), named) if user_id in members else None

    podium = event_recap.fastlap_podium(summary, users, named, hidden)["podium"] if tracks else []
    for place, row in zip(podium, ranking[:event_recap.PODIUM_SIZE]):
        place["member"], place["href"] = row["user_id"] in members, href(row["user_id"])

    if single:
        columns = ["Platz", "Fahrer", "Zeit"]
        rows = [{"cells": [f"{row['rank']}.", {"text": name(row["user_id"]), "href": href(row["user_id"])}, event_recap.lap_label(row["time_ms"])],
                 "member": row["user_id"] in members} for row in ranking]
    else:
        columns = ["Platz", "Fahrer", "Punkte", "Streckensiege"]
        rows = [{"cells": [f"{row['rank']}.", {"text": name(row["user_id"]), "href": href(row["user_id"])}, str(row["points"]), str(row["wins"])],
                 "member": row["user_id"] in members} for row in ranking]

    highlights = []
    track_best: dict[str, list[str]] = {}
    for track in tracks:
        results = summary["per_track"][track["id"]]["results"]
        if results:
            best = results[0]
            track_best.setdefault(best["user_id"], []).append(track.get("name") or "Strecke")
            highlights.append({"label": f"Bestzeit {track.get('name') or 'Strecke'}",
                               "text": f"{name(best['user_id'])} – {event_recap.lap_label(best['time_ms'])}"})
    if not single:
        most = _leader_text(_leaders({row["user_id"]: row["wins"] for row in ranking},
                                     {row["user_id"]: name(row["user_id"]) for row in ranking}), "Streckensieg", "Streckensiege")
        if most:
            highlights.append({"label": "Meiste Streckensiege", "text": most})

    member_rows = []
    for row in ranking:
        if row["user_id"] not in members:
            continue
        own = event_recap.own_best_lap(summary, row["user_id"]) or {}
        feats = [f"die Bestzeit auf {track}" for track in track_best.get(row["user_id"], []) if row["rank"] > 1 or not single]
        if not feats and own.get("best_lap"):
            feats.append(f"eine beste Runde von {own['best_lap']}" + (f" auf {own['track']}" if own.get("track") and not single else ""))
        member_rows.append({"name": name(row["user_id"]), "href": href(row["user_id"]), "rank": row["rank"], "of": len(ranking), "team": False, "feats": feats})

    event = await _event(db, challenge.get("event_id"))
    return {
        "kind": "fastlap", "source_id": challenge_id, "name": challenge.get("title") or "Fast Lap",
        "game": challenge.get("game_name") or await _game_name(db, challenge.get("game_id")),
        "start": challenge.get("start_date") or event.get("start_date"),
        "end": challenge.get("end_date") or event.get("end_date"),
        "where": _where(challenge, event),
        "count": len(ids), "count_unit": "drivers",
        "podium": podium,
        "table": _table("Endstand" if single else "Gesamtwertung", columns, rows, keep_members=True),
        "highlights": highlights, "members": member_rows, "spotlight": pick_spotlight(member_rows),
        "names": {item["name"]: item["href"] for item in member_rows if item["href"]},
        "link": f"/fastlap/{challenge.get('slug') or challenge_id}",
        "banner_url": challenge.get("banner_url") or event.get("banner_url"),
        "visibility": stricter(challenge.get("visibility"), event.get("visibility") if event else None),
        "links": {"linked_f1_challenge_ids": [challenge_id], "linked_event_ids": [event["id"]] if event.get("id") else []},
    }


# ---------------------------------------------------------------- Serie

def _person(row: dict) -> str:
    return row.get("name") if row.get("name") and not row.get("name_hidden") else event_recap.NEUTRAL_NAME


async def _previous_ranks(db, series: dict) -> tuple[dict[str, int], str | None]:
    """Platz je Vereinsprofil in der Saison davor (gleiche Spur, gleiche Stufe, abgeschlossen) - für „Verbesserung“ -
    und der Name dieser Saison („2025 / 2“).

    Nur, wenn diese Saison mindestens so offen ist wie die jetzige: Eine archivierte oder strenger sichtbare Vorsaison
    ergibt keinen Vergleich - ihr Platz stünde sonst im (öffentlichen) Entwurf. Dann wird auch keine ältere Saison
    herangezogen, sonst hieße eine falsche Saison „Vorsaison“."""
    candidates = await db.reference_series.find(
        {"lineage_id": series.get("lineage_id"), "status": {"$in": ["completed", "archived"]},
         "id": {"$ne": series["id"]}},
        {"_id": 0, "id": 1, "season": 1, "tier": 1, "status": 1, "visibility": 1}).to_list(None)
    season = str(series.get("season") or "").casefold()
    earlier = [item for item in candidates
               if str(item.get("tier") or "") == str(series.get("tier") or "") and str(item.get("season") or "").casefold() < season]
    if not earlier:
        return {}, None
    previous = max(earlier, key=lambda item: str(item.get("season") or "").casefold())
    own = stricter(series.get("visibility"))
    if previous.get("status") != "completed" or stricter(previous.get("visibility"), own) != own:
        return {}, None
    profiles = {item["id"]: item["profile_id"] async for item in db.reference_participants.find(
        {"series_id": previous["id"], "link": "member", "profile_id": {"$nin": [None, ""]}},
        {"_id": 0, "id": 1, "profile_id": 1})}
    latest = await db.reference_standings.find_one(
        {"series_id": previous["id"], "scope": "drivers"}, {"_id": 0, "rows": 1}, sort=[("round_seq", -1)]) or {}
    ranks = {profiles[row["participant_id"]]: row["rank"] for row in latest.get("rows") or []
             if row.get("participant_id") in profiles and row.get("rank")}
    label = " ".join(str(part) for part in (previous.get("season"), previous.get("tier")) if part) or None
    return ranks, label


def pick_spotlight(members: list[dict]) -> dict | None:
    """Das beste Mitglied, wenn es vorne mitspielt (unter den ersten zehn oder im ersten Drittel) - sonst niemand."""
    leader = min((item for item in members if item.get("rank")), key=lambda item: item["rank"], default=None)
    return leader if leader and leader["rank"] <= max(SPOTLIGHT_TOP, (leader.get("of") or 0) // 3) else None


def _best_day(rows: list[dict], rounds: list[dict], names: dict) -> str | None:
    """Turnierserie (TFT): der höchste Tageswert eines Turniertags - „Name – 38 Punkte (T3)“."""
    codes = {item.get("id"): item.get("code") for item in rounds}
    best = None
    for row in rows:
        for result in row.get("results") or []:
            value = result.get("day_points")
            if isinstance(value, (int, float)) and (best is None or value > best[0]):
                best = (value, row.get("key"), codes.get(result.get("round_id")))
    if not best or best[0] <= 0:
        return None
    value = int(best[0]) if float(best[0]).is_integer() else best[0]
    return f"{names.get(best[1]) or event_recap.NEUTRAL_NAME} – {_plural(value, 'Punkt', 'Punkte')}" + (f" ({best[2]})" if best[2] else "")


def _href(row: dict) -> str | None:
    """Link auf das Vereinsprofil - nur für Mitglieder mit öffentlichem Profil (wie die Serienseite)."""
    return f"/members/{row['profile_slug']}" if row.get("club_member") and row.get("profile_slug") else None


async def series_facts(db, series_id: str, load_page) -> dict:
    """``load_page(spur, saison)``: die öffentliche Serienseite (``public_series``) - die Route reicht sie herein, damit
    dieser Dienst keine Route importiert."""
    series = await db.reference_series.find_one({"id": series_id}, {"_id": 0})
    if not series:
        raise ReportUnavailable(404, "Serie nicht gefunden.")
    if series.get("status") != "completed":
        raise ReportUnavailable(409, "Den News-Entwurf gibt es, sobald die Saison abgeschlossen ist.")
    lineage = await db.reference_lineages.find_one({"id": series.get("lineage_id")}, {"_id": 0}) or {}
    if not lineage.get("slug") or not series.get("season_slug"):
        raise ReportUnavailable(404, "Serie nicht gefunden.")
    page = await load_page(lineage["slug"], series["season_slug"])
    kind = lineage.get("kind")
    # Begriffe der Art (#1668, Schritt 3): Rennen/Turniertage/Spieltage, Fahrer/Spieler, Name der Wertung.
    rounds_word = series_kinds.word(kind, "round_many") or "Termine"
    person_word = series_kinds.word(kind, "person_one") or "Name"
    standings_word = series_kinds.word(kind, "standings_label") or "Gesamtwertung"
    win_one, win_many = ("Tagessieg", "Tagessiege") if kind == "series" else ("Sieg", "Siege")
    racing = page.get("racing") or {}
    rows = ((page.get("standings") or {}).get("rows")) or []
    final_rows = [row for row in ((page.get("final") or {}).get("rows") or []) if row.get("place")]

    if final_rows:
        podium_rows = [{"rank": row["place"], "name": _person(row), "member": bool(row.get("club_member")),
                        "href": _href(row), "detail": "im Finale"} for row in final_rows[:3]]
    else:
        podium_rows = [{"rank": row.get("rank"), "name": _person(row), "member": bool(row.get("club_member")),
                        "href": _href(row), "detail": _plural(_count(row.get("points")), "Punkt", "Punkte") if row.get("points") is not None else None}
                       for row in rows[:3] if row.get("rank")]

    names = {row.get("key"): _person(row) for row in rows}
    wins = {row.get("key"): _count(row.get("wins")) for row in rows}
    fastest, day, poles = Counter(), Counter(), Counter()
    for row in rows:
        for result in row.get("results") or []:
            marks = result.get("marks") or []
            if "fastest_lap" in marks:
                fastest[row.get("key")] += 1
            if result.get("driver_of_the_day"):
                day[row.get("key")] += 1
            if "pole" in marks:
                poles[row.get("key")] += 1
    quali = [item.get("pole") for item in racing.get("qualifying") or [] if item.get("pole")]
    if quali:
        poles = Counter(quali)

    highlights = []
    for label, counts, one, many in (
            (f"Meiste {win_many}", wins, win_one, win_many),
            ("Meiste Pole-Positions", dict(poles), "Pole-Position", "Pole-Positions"),
            ("Meiste schnellste Runden", dict(fastest), "Mal", "Mal"),
            ("Am öftesten Fahrer des Tages", dict(day), "Mal", "Mal")):
        text = _leader_text(_leaders({key: value for key, value in counts.items() if key in names}, names), one, many)
        if text:
            highlights.append({"label": label, "text": text})
    best_day = _best_day(rows, page.get("rounds") or [], names) if kind == "series" else None
    if best_day:
        highlights.append({"label": f"Bester {series_kinds.word(kind, 'round_one') or 'Termin'}", "text": best_day})

    columns = ["Platz", person_word, "Punkte"] + ([win_many] if any(wins.values()) else [])
    table_rows = [{"cells": [f"{row.get('rank')}." if row.get("rank") else "", {"text": _person(row), "href": _href(row)},
                             str(row.get("points")) if row.get("points") is not None else ""]
                   + ([str(wins.get(row.get("key")) or 0)] if any(wins.values()) else []),
                   "member": bool(row.get("club_member"))} for row in rows]

    teams = ((racing.get("teams") or {}).get("rows")) or []
    club_teams = set(racing.get("club_teams") or [])
    team_podium = [{"rank": row.get("rank"), "name": row.get("team"), "team": True, "member": row.get("team") in club_teams,
                    "detail": _plural(_count(row.get("points")), "Punkt", "Punkte") if row.get("points") is not None else None}
                   for row in teams[:3] if row.get("rank") and row.get("team")]
    team_table = _table("Teamwertung", ["Platz", "Team", "Punkte"], [
        {"cells": [f"{row.get('rank')}." if row.get("rank") else "", row.get("team") or "",
                   str(row.get("points")) if row.get("points") is not None else ""],
         "member": row.get("team") in club_teams} for row in teams], keep_members=True) if teams else None
    club_team_rows = [{"name": row.get("team"), "rank": row.get("rank"), "of": len(teams), "points": row.get("points")}
                      for row in teams if row.get("team") in club_teams and row.get("rank")]

    profile_of = {item["id"]: item.get("profile_id") async for item in db.reference_participants.find(
        {"series_id": series_id, "link": "member"}, {"_id": 0, "id": 1, "profile_id": 1})}
    previous, previous_season = await _previous_ranks(db, series) if any(row.get("club_member") for row in rows) else ({}, None)
    rounds_total = _count((page.get("progress") or {}).get("scored")) or None
    drivers = racing.get("drivers") or {}
    final_place = {row.get("key"): row.get("place") for row in final_rows}
    members = []
    for row in rows:
        if not row.get("club_member") or row.get("name_hidden"):
            continue
        key = row.get("key")
        feats = []
        if wins.get(key) and (final_place.get(key) or row.get("rank")) != 1:
            feats.append(_plural(wins[key], win_one, win_many))
        if poles.get(key):
            feats.append(_plural(poles[key], "Pole-Position", "Pole-Positions"))
        if fastest.get(key):
            feats.append("die schnellste Runde" if fastest[key] == 1 else f"{fastest[key]}-mal die schnellste Runde")
        if day.get(key):
            feats.append("die Wahl zum Fahrer des Tages" if day[key] == 1 else f"{day[key]}-mal Fahrer des Tages")
        results = row.get("results") or []
        members.append({
            "name": _person(row), "href": _href(row), "rank": final_place.get(key) or row.get("rank"),
            "of": len(final_rows) if key in final_place else len(rows), "team": False,
            "previous_rank": None if key in final_place else previous.get(profile_of.get(key)),
            "previous_season": previous_season, "feats": feats,
            "points": row.get("points"), "wins": wins.get(key) or 0, "podiums": _count(row.get("podiums")),
            "rounds_played": _count(row.get("rounds_played")) or len(results) or None,
            "rounds_total": rounds_total, "rounds_word": rounds_word,
            # Ausfälle nur bei Rennserien: nicht beendet, nicht gestartet, disqualifiziert.
            "retirements": sum(1 for item in results if RETIREMENT_MARKS & set(item.get("marks") or [])) if kind == "racing" else None,
            "team_name": (drivers.get(key) or {}).get("team"),
        })
    spotlight = pick_spotlight(members)

    days = [item.get("club_day") for item in page.get("rounds") or [] if item.get("club_day") and item.get("state") != "cancelled"]
    head = page.get("series") or {}
    season_name = " ".join(str(part) for part in (head.get("season"), head.get("tier")) if part)
    title = head.get("title") or " ".join(part for part in (lineage.get("title"), season_name) if part)
    return {
        "kind": "series", "source_id": series_id, "name": title or "Serie",
        "game": (page.get("lineage") or {}).get("game_name"),
        "start": min(days) if days else None, "end": max(days) if days else None,
        "where": f"veranstaltet von {lineage['organizer']}" if lineage.get("organizer") else None,
        "count": len(rows), "count_unit": "drivers" if kind == "racing" else "people",
        "podium": podium_rows, "team_podium": team_podium,
        "table": _table(standings_word, columns, table_rows, keep_members=True), "team_table": team_table,
        "highlights": highlights, "members": members, "spotlight": spotlight, "club_teams": club_team_rows,
        "names": {_person(row): _href(row) for row in rows if _href(row)},
        "link": f"/references/series/{lineage['slug']}/{series['season_slug']}",
        "banner_url": head.get("logo_url"),
        "visibility": stricter(lineage.get("visibility"), series.get("visibility")),
        "links": {},
    }


# ---------------------------------------------------------------- Bilder des Veranstalters (Schritt 2)

ORIGINAL_KINDS = {"qualifying": "Qualifying", "sprint": "Sprint", "race": "Rennen", "scoreboard": "Scoreboard",
                  "table": "Tabelle", "other": "Bild"}


async def series_originals(db, series_id: str) -> list[dict]:
    """Die öffentlichen Bilder des Veranstalters einer Saison - dieselbe Regel wie die Serienseite
    (``reference_originals.public_map``: freigegeben, Ergebnis veröffentlicht, kein ausgeblendeter Name darin), in der
    Reihenfolge der Termine. Je Bild Kennung, öffentliche Adresse (für die Vorschau) und eine Bildunterschrift."""
    from services import reference_originals

    series = await db.reference_series.find_one({"id": series_id}, {"_id": 0})
    if not series:
        raise ReportUnavailable(404, "Serie nicht gefunden.")
    lineage = await db.reference_lineages.find_one({"id": series.get("lineage_id")}, {"_id": 0, "slug": 1}) or {}
    if not lineage.get("slug"):
        return []
    rounds = await db.reference_rounds.find({"series_id": series_id}, {"_id": 0}).to_list(None)
    rounds.sort(key=lambda item: (str(item.get("club_day") or ""), item.get("position") or item.get("order") or 0, str(item["id"])))
    mapping = await reference_originals.public_map(db, series, rounds, lineage["slug"])
    out = []
    for item in rounds:
        label = " ".join(str(part) for part in (item.get("code"), item.get("title")) if part) or "Termin"
        for view in mapping.get(item["id"]) or []:
            kind = ORIGINAL_KINDS.get(view.get("kind") or "", "Bild")
            out.append({"id": view["id"], "url": view["url"], "kind": view.get("kind"), "caption": f"{label} – {kind}",
                        "width": view.get("width"), "height": view.get("height")})
    return out
