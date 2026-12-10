"""Seite Rennliga (#1746): was eine Spur der Art ``racing`` zur Serienseite (#1745) dazu bekommt.

Gerechnet wird nichts - alles kommt aus dem gespeicherten Stand der letzten gewerteten Runde
(``reference_standings``, ``services/series_standings.py``):

- **Saisons der Spur** für den Umschalter (F1 aktuell, F2, Vorsaison): sichtbar und nicht archiviert, neueste Saison
  zuerst, darin nach Stufe. Die Sichtbarkeit jeder Saison gilt wie für ihre Seite; geladen wird gesammelt
  (``visible_seasons``: eine Abfrage, eine Prüfung je Sichtbarkeitsstufe).
- **Teamwertung** (``scope = teams``), wenn die Regeln sie einschalten: je Team Rang, Punkte, offizieller Wert mit
  Abweichung, je Rennen die gezählten Fahrer und über die Saison alle Fahrer des Teams nach Punkten. Dazu der Beitrag
  je Fahrer (``driver_points``): seine Punkte in den Rennen, in denen er fürs Team gezählt hat - so, wie der Rechenkern
  sie gezählt hat (``counting_drivers``, ``guests_count``), aus dem gespeicherten Stand und nicht im Web nachgebaut.
- **Fahrer:** je Fahrer das Team je Rennen (Team der Zeile, sonst das Standard-Team - wie die Teamwertung zählt), das
  aktuelle Team (das des letzten Rennens) und die Marke „Gast“. Mehr nicht: Namen kommen wie auf der Serienseite nur
  über die Tabelle, ohne Startnummer, Profil oder Verknüpfung.
- **Vereinsteams:** alle eigenen Teams der Saison (``own_teams``, #1926 - früher nur ``team_name``) und jedes Team,
  für das ein Vereinsmitglied zuletzt gefahren ist - in der Reihenfolge der Teamwertung, ohne sie nach Namen. Andere
  Schreibweisen eines eigenen Teams (auch als Standard-Team eines Fahrers) zählen als dieses Team.
- **Qualifying** (``qualifying``, #1930): je veröffentlichtem Qualifying fürs Rennen (nicht dem Shootout), das nicht
  abgesagt ist, die Plätze der Fahrer aus der Fahrerwertung - nur Kennungen, wie die Tabelle sie hat. Daraus zählt die
  Seite Poles und das Quali-Duell.
- **Fahrer-Detail** (``club_drivers``): nur öffentlich sichtbare Vereinsmitglieder - Mitglied, Profil aktiv, Name nicht
  ausgeblendet; dieselbe Regel wie der Profil-Link der Tabelle. Die Seite zeigt ein Detail und
  Vereinsnamen außerhalb der Tabellen nur für diese Kennungen.
"""
from __future__ import annotations

from services.own_teams import Matcher, own_teams
from services.race_weekend import is_main_qualifying, pole_holder
from services.scoring_rules import normalize_rules
from services.visibility import user_can_see

SEASON_FIELDS = ("season", "tier", "title", "season_slug", "status", "season_result")  # Vermerk der Saison (#1898)


async def visible_seasons(db, user, lineage_id: str) -> list[dict]:
    """Sichtbare, nicht archivierte Saisons einer Spur - eine Abfrage, eine Prüfung je Sichtbarkeitsstufe."""
    found = await db.reference_series.find(
        {"lineage_id": lineage_id, "status": {"$ne": "archived"}},
        {"_id": 0, "id": 1, "visibility": 1, "team_name": 1, "own_teams": 1,
         **{key: 1 for key in SEASON_FIELDS}}).to_list(None)
    allowed: dict = {}  # je Sichtbarkeitsstufe einmal prüfen, nicht je Saison
    for item in found:
        level = item.get("visibility")
        if level not in allowed:
            allowed[level] = await user_can_see(user, level)
    seen = [item for item in found if allowed[item.get("visibility")]]
    return sorted(seen, key=lambda item: (str(item.get("season") or ""), str(item.get("tier") or ""), item["id"]))


TEAM_ROW_FIELDS = ("rank", "tiebreak", "points", "computed_points", "official_points", "deviation",
                   "adjustment_points", "driver_adjustment_points")
# Anpassungen (#1960) gehen mit Punkten, Grund, Tag und Termin hinaus - öffentlich als „−5“ mit Grund.
ADJUSTMENT_FIELDS = ("points", "reason", "day", "round_id")
# #2000: nur, wo gesetzt - zählt auch fürs Team, für welches bzw. warum für keines.
ADJUSTMENT_TEAM_FIELDS = ("counts_for_team", "credited_team", "team_note")


def adjustment_view(item: dict) -> dict:
    """Eine Anpassung, wie die Serienseite sie zeigt: Punkte, Grund, Tag, Termin - und, nur wo gesetzt, ob sie auch
    fürs Team zählt (#2000). Keine Kennung."""
    return {**{key: item.get(key) for key in ADJUSTMENT_FIELDS},
            **{key: item[key] for key in ADJUSTMENT_TEAM_FIELDS if item.get(key)}}


def _text(value) -> str:
    return str(value or "").strip()


async def lineage_seasons(db, user: dict | None, lineage: dict, current_id: str) -> list[dict]:
    """Sichtbare, nicht archivierte Saisons der Spur: neueste Saison zuerst, darin nach Stufe."""
    visible = await visible_seasons(db, user, lineage["id"])
    visible.sort(key=lambda item: (_text(item.get("tier")).casefold(), str(item.get("id"))))
    visible.sort(key=lambda item: _text(item.get("season")).casefold(), reverse=True)
    return [{**{field: item.get(field) for field in SEASON_FIELDS}, "current": item["id"] == current_id}
            for item in visible]


def driver_teams(rows: list[dict], participants: dict, matcher: Matcher | None = None) -> dict:
    """Je Fahrer der Fahrerwertung: Team je Rennen, aktuelles Team (das des letzten Rennens) und „Gast“. ``matcher``
    führt das Standard-Team auf den Namen eines eigenen Teams zurück (#1926) - wie beim Rechnen, mit allen
    Standard-Teams als Gegenüber. Das Team je Rennen steht schon so im gespeicherten Stand - was im Feld steht (#1960):
    ein Rennen ohne Team hat keines. Das Standard-Team gilt nur als Team des Fahrers, wenn kein Rennen eines nennt."""
    defaults = [_text(person.get("default_team")) for person in participants.values() if person.get("default_team")]
    out = {}
    for row in rows:
        pid = row.get("participant_id")
        person = participants.get(pid) or {}
        default = _text(person.get("default_team")) or None
        if matcher and default:
            default = matcher.canonical(default, defaults)
        round_teams = {item.get("round_id"): _text(item.get("team")) or None for item in row.get("results") or []}
        current = next((team for team in reversed(list(round_teams.values())) if team), default)
        out[pid] = {"team": current, "guest": person.get("link") == "guest", "round_teams": round_teams,
                    "team_since": _team_since(round_teams, current)}
    return out


def _team_since(round_teams: dict, current: str | None) -> str | None:
    """Ab welchem Rennen ein Fahrer im aktuellen Team ist (#1960) - nur nach einem Wechsel, sonst ``None``: der erste
    Termin der letzten Folge mit diesem Team."""
    since = None
    changed = False
    for round_id, team in round_teams.items():
        if not team:
            continue
        if team == current:
            since = since or round_id
        else:
            since, changed = None, True
    return since if changed else None


def _number(value):
    return int(value) if isinstance(value, float) and value.is_integer() else value


def driver_results(rows: list[dict]) -> dict:
    """Punkte je Fahrer und Rennen aus dem gespeicherten Fahrerstand (``result_points`` des Rechenkerns)."""
    out = {}
    for row in rows:
        results = row.get("results") or []
        out[row.get("participant_id")] = {item.get("round_id"): item.get("points") or 0 for item in results}
    return out


def team_rows(rows: list[dict], results: dict | None = None) -> list[dict]:
    """Die gespeicherte Teamwertung, wie die Seite sie zeigt. ``results`` (aus ``driver_results``) ergibt je Fahrer
    seinen Beitrag: die Punkte der Rennen, in denen er laut gespeichertem Stand fürs Team gezählt hat."""
    results = results or {}
    out = []
    for row in rows:
        change, rank = row.get("rank_change"), row.get("rank")
        contribution: dict[str, float] = {}
        for item in row.get("round_points") or []:
            for pid in item.get("driver_ids") or []:
                points = (results.get(pid) or {}).get(item.get("round_id"), 0)
                contribution[pid] = contribution.get(pid, 0) + points
        out.append({
            "key": row.get("team"), "team": row.get("team"),
            **{field: row.get(field) for field in TEAM_ROW_FIELDS},
            "previous_rank": None if change is None or rank is None else rank + change,
            "adjustments": [adjustment_view(item) for item in row.get("adjustments") or []],
            # #2000: Fahrer-Anpassungen, die fürs Team zählen - der Fahrer als Kennung wie in ``drivers``; den Namen
            # nimmt die Seite aus der Fahrerwertung (ausgeblendete Namen bleiben ausgeblendet).
            "driver_adjustments": [{**adjustment_view(item), "driver": item.get("participant_id")}
                                   for item in row.get("driver_adjustments") or []],
            "drivers": list(row.get("driver_ids") or []),
            "driver_points": {pid: _number(points) for pid, points in contribution.items()},
            "results": [{"round_id": item.get("round_id"), "points": item.get("points"),
                         "drivers": list(item.get("driver_ids") or [])} for item in row.get("round_points") or []],
        })
    return out


def public_club_drivers(rows: list[dict], people: dict) -> list[str]:
    """Wer ein Fahrer-Detail bekommt: öffentlich sichtbare Vereinsmitglieder (Mitglied, Profil aktiv, Name nicht
    ausgeblendet - ``people`` setzt ``profile_slug`` nur dann), in der Reihenfolge der Fahrerwertung."""
    out = []
    for row in rows:
        person = people.get(row.get("participant_id")) or {}
        if person.get("club_member") and person.get("profile_slug") and not person.get("name_hidden"):
            out.append(row.get("participant_id"))
    return out


def club_teams(drivers: dict, people: dict, team_order: list[str], own: list[str] | None) -> list[str]:
    """Die eigenen Teams der Saison und jedes Team, für das ein Vereinsmitglied zuletzt gefahren ist."""
    teams = {team for team in own or [] if team}
    teams |= {item["team"] for pid, item in drivers.items()
              if item.get("team") and (people.get(pid) or {}).get("club_member")}
    position = {team: index for index, team in enumerate(team_order)}
    return sorted(teams, key=lambda team: (position.get(team, len(position)), team.casefold(), team))


async def qualifying_places(db, series_id: str, wanted: set) -> list[dict]:
    """Je veröffentlichtem Qualifying der Saison (nicht archiviert, nicht abgesagt) die Plätze der Fahrer in ``wanted``:
    ``[{"round_id", "places": {Kennung: Platz}, "pole": Kennung | None}]``."""
    rounds = await db.reference_rounds.find(
        {"series_id": series_id, "archived_at": None, "session": {"$nin": [None, ""]}},
        {"_id": 0, "id": 1, "session": 1, "status": 1}).to_list(None)
    quali = [item["id"] for item in rounds
             if is_main_qualifying(item.get("session")) and item.get("status") != "cancelled"]
    if not quali:
        return []
    out = []
    async for sheet in db.reference_round_results.find(
            {"series_id": series_id, "status": "published", "round_id": {"$in": quali}},
            {"_id": 0, "round_id": 1, "rows": 1}):
        places = {row["participant_id"]: row["place"] for row in sheet.get("rows") or []
                  if row.get("participant_id") in wanted and row.get("place")}
        # Die Pole nach derselben Regel wie beim Rechnen (ohne Disqualifikation) - nur, wenn sie in der Tabelle steht.
        pole = pole_holder(sheet.get("rows") or [])
        out.append({"round_id": sheet["round_id"], "places": places, "pole": pole if pole in wanted else None})
    return sorted(out, key=lambda item: quali.index(item["round_id"]))


async def racing_block(db, user: dict | None, lineage: dict, series: dict, people: dict,
                       latest: dict | None) -> dict | None:
    """Der Rennliga-Teil der Serienseite - bei anderen Arten ``None``. ``people``: öffentliche Personen der Saison (wie
    die Tabelle sie zeigt), ``latest``: der gespeicherte Fahrerstand der letzten gewerteten Runde (oder ``None``)."""
    if lineage.get("kind") != "racing":
        return None
    sid = series["id"]
    try:
        scoring = normalize_rules(series.get("rules") or {})["team_scoring"]
    except ValueError:
        scoring = normalize_rules({})["team_scoring"]
    participants = {item["id"]: item async for item in db.reference_participants.find(
        {"series_id": sid}, {"_id": 0, "id": 1, "default_team": 1, "link": 1})}
    driver_rows = (latest or {}).get("rows") or []
    matcher = Matcher(own_teams(series))
    drivers = driver_teams(driver_rows, participants, matcher)
    stored = await db.reference_standings.find_one(
        {"series_id": sid, "scope": "teams"}, {"_id": 0, "round_id": 1, "round_seq": 1, "rows": 1, "computed_at": 1},
        sort=[("round_seq", -1)]) if scoring["enabled"] else None
    rows = team_rows((stored or {}).get("rows") or [], driver_results(driver_rows))
    teams = None if not stored else {
        "round_id": stored.get("round_id"), "round_seq": stored.get("round_seq"),
        "computed_at": stored.get("computed_at"),
        # Quelle (#1960): laut Veranstalter, sobald das letzte Blatt die Teamwertung trägt - sonst berechnet.
        "source": "official" if any(row.get("official_points") is not None for row in rows) else "computed",
        "rows": rows,
    }
    order = [row["team"] for row in (teams or {}).get("rows") or []]
    return {
        "seasons": await lineage_seasons(db, user, lineage, sid),
        "team_scoring": scoring,
        "teams": teams,
        "drivers": drivers,
        "club_teams": club_teams(drivers, people, order, matcher.names),
        "club_drivers": public_club_drivers(driver_rows, people),
        "qualifying": await qualifying_places(db, sid, {row.get("participant_id") for row in driver_rows}),
    }
