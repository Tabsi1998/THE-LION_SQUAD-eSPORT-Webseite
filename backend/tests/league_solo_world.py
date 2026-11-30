"""Gemeinsamer Aufbau der Solo-Liga-Tests (#1629, P1): Spiel, Liga, Season, Liga N und Staffel über die Verwaltung.
Dazu (P2) eine Solo-Liga mit Anmeldefenster und Regelwerk, in der sich Spieler selbst anmelden. Nur erfundene Namen."""
from __future__ import annotations

# Solo-Season (S11): Teamgröße und Mindestkader sind dort fest 1 - die Vorgaben der Team-Testwelt (4) passen nicht.
SOLO_SIZES = {"team_size": 1, "min_squad_size": 1, "max_squad_size": 1, "lineup_min_players": 1}

ADMIN = "/api/admin/leagues"
DUELL = {"name": "Probe Duell", "slug": "probe-duell", "match_modes": [{"mode": "duell", "label": "Duell"}]}
SEASON = {"start_date": "2026-11-10T00:00:00"}


async def make_game(flow, **extra) -> dict:
    created = await flow.post("/api/games", json={**DUELL, **extra})
    assert created.status_code == 200, created.text
    return created.json()


async def make_league(flow, game: dict, kind: str | None, name: str) -> dict:
    body = {"name": name, "game_id": game["id"], "slug": name.lower().replace(" ", "-")}
    if kind:
        body["participant_kind"] = kind
    created = await flow.post(ADMIN, json=body)
    assert created.status_code == 200, created.text
    return created.json()


async def make_staffel(flow, league: dict, season_body: dict | None = None) -> tuple[dict, dict, dict]:
    season = await flow.post(f"{ADMIN}/{league['id']}/seasons", json={**SEASON, **(season_body or {})})
    assert season.status_code == 200, season.text
    season = season.json()
    division = await flow.post(f"{ADMIN}/seasons/{season['id']}/divisions", json={})
    assert division.status_code == 200, division.text
    staffel = await flow.post(f"{ADMIN}/divisions/{division.json()['id']}/staffeln", json={})
    assert staffel.status_code == 200, staffel.text
    tournament = await flow.db.tournaments.find_one({"id": staffel.json()["tournament_id"]}, {"_id": 0})
    return season, division.json(), tournament


async def assign_person(flow, tournament: dict, user: dict):
    return await flow.post(f"/api/tournaments/{tournament['id']}/squad-registrations", json={"user_id": user["id"]})


async def solo_world(flow) -> dict:
    admin = await flow.add_staff()
    flow.act_as(admin)
    game = await make_game(flow)
    league = await make_league(flow, game, "solo", "Duell Liga")
    season, division, tournament = await make_staffel(flow, league)
    return {"admin": admin, "game": game, "league": league, "season": season, "division": division, "tournament": tournament}


# ---------------------------------------------------------------- Selbstanmeldung als Spieler (#1629, P2)

async def solo_application_world(flow, *, players: int = 3, staffeln: int = 1, rules: bool = True, open_window: bool = True,
                                 **season) -> dict:
    """Wie ``league_application_world.application_world``, nur als Solo-Liga: oeffentliche Season mit Fenster und Regelwerk, Liga 1 mit
    ``staffeln`` leeren Staffeln, dazu ``players`` Konten ohne Team. Dieselben Schluessel, damit ``base_url``, ``inbox_url`` und
    ``decide`` passen."""
    from league_application_world import window
    from league_rules_world import ADMIN_LEAGUES, GAME, publish
    from league_start_world import ok, season_body

    lead = await flow.add_staff()
    flow.act_as(lead)
    game = ok(await flow.post("/api/games", json=GAME))
    league = ok(await flow.post(ADMIN_LEAGUES, json={"name": "Duell Anmeldung", "game_id": game["id"], "participant_kind": "solo"}))
    fields = {**(window() if open_window else {}), **SOLO_SIZES, **season}
    row = ok(await flow.post(f"{ADMIN_LEAGUES}/{league['id']}/seasons", json=season_body(visibility="public", **fields)))
    division = ok(await flow.post(f"{ADMIN_LEAGUES}/seasons/{row['id']}/divisions", json={}))
    tids = [ok(await flow.post(f"{ADMIN_LEAGUES}/divisions/{division['id']}/staffeln", json={}))["tournament_id"] for _ in range(staffeln)]
    world = {"lead": lead, "game": game, "league": league, "season": row, "division": division, "tid": tids[0], "tids": tids}
    world["players"] = [await flow.add_user(name=f"Duellant {chr(65 + index)}") for index in range(players)]
    if rules:
        world["rule"] = await publish(flow, world)
    return world


async def submit_person(flow, world: dict, player: dict, **body):
    """Einreichen wie das Web in der Solo-Liga: ohne Co-Team, mit der gezeigten Fassung und beiden Zustimmungen."""
    from league_application_world import base_url

    flow.act_as(player)
    payload = {"rule_version_id": (world.get("rule") or {}).get("id"), "accept_rules": True, "accept_privacy": True, **body}
    return await flow.post(f"{base_url(world)}/applications", json=payload)


async def submitted_person(flow, world: dict, player: dict) -> dict:
    answer = await submit_person(flow, world, player)
    assert answer.status_code == 200, answer.text
    return answer.json()


# ---------------------------------------------------------------- Kader und Berechtigung je Person (#1629, P3, S8)

# Eine Solo-Season mit Werten, die nur für Co-Teams gelten (ein Team je Season, Wartezeit, Stichtag in der Vergangenheit, Höchstkader):
# Sie dürfen in der Solo-Staffel nichts bewirken - der Kader ist die Person selbst.
TEAM_LEFTOVERS = {"one_team_per_season": True, "new_player_wait_days": 7, "roster_deadline": "2020-01-01", "max_squad_size": 1,
                  "transfer_windows": [{"start_date": "2020-01-01", "end_date": "2099-12-31"}]}
ID_MAIN_SLUG = "probe-duell-haupt"


def duel_ids(value: str | None) -> dict:
    return {"game_ids": {ID_MAIN_SLUG: {"activision_id": value}}} if value else {"game_ids": {}}


async def solo_match_world(flow, *, season: dict | None = None, with_ids: bool = False, checkin: dict | None = None, **staffel) -> dict:
    """Eine Solo-Staffel im Spielbetrieb, direkt geschrieben (der feste Spielplan einer Solo-Staffel folgt erst mit dem Spielbetrieb):
    Liga ``participant_kind="solo"``, Season mit ``TEAM_LEFTOVERS``, Staffel ``team_mode="solo"`` mit Pool, zwei Einzel-Anmeldungen und
    ein Spiel zwischen ihnen. ``with_ids``: Das Spiel hat eine Pflicht-ID (über das Hauptspiel, wie im Profil), jede Person trägt eine."""
    from flow_harness import new_id
    from league_match_world import GAME_ID, add_pool, duel
    from models import now_utc

    if with_ids:
        await flow.db.games.insert_one({"id": "probe-duell-main", "slug": ID_MAIN_SLUG, "name": "Probe Duell Haupt", "kind": "game",
                                        "player_id_fields": [{"key": "activision_id", "label": "Activision-ID", "required": True}]})
        await flow.db.games.insert_one({"id": GAME_ID, "slug": "probe-shooter", "name": "Probe Shooter", "kind": "edition",
                                        "parent_game_id": "probe-duell-main"})
    league = {"id": new_id(), "name": "Duell Liga", "slug": f"duell-{new_id()[:6]}", "game_id": GAME_ID, "participant_kind": "solo"}
    await flow.db.leagues.insert_one(dict(league))
    row = {"id": new_id(), "league_id": league["id"], "name": "Season 1", "slug": "season-1", "number": 1, "status": "active",
           "visibility": "public", "team_size": 1, "min_squad_size": 1, "lineup_mode": "series", "lineup_min_players": 1, "min_age": 0,
           "unique_game_ids": True, **TEAM_LEFTOVERS, **(season or {})}
    await flow.db.league_seasons.insert_one(dict(row))
    division = {"id": new_id(), "season_id": row["id"], "league_id": league["id"], "level": 1, "status": "active"}
    await flow.db.league_divisions.insert_one(dict(division))
    fields = {"lineup_mode": "series", "lineup_min_players": 1, **staffel}
    if checkin is not None:
        fields["checkin_rules"] = dict(checkin)
    tournament = await flow.create_tournament(
        team_mode="solo", team_size=1, min_squad_size=1, format="league", game_id=GAME_ID, status="live", best_of=3, event_mode="online",
        max_participants=8, game_mode_order=["stellung", "suchen"],
        league_context={"league_id": league["id"], "season_id": row["id"], "division_id": division["id"], "staffel": "A"}, **fields)
    await add_pool(flow, tournament)
    users = {name: await flow.add_user(name=name) for name in ("Duellant A", "Duellant B", "Fremd")}
    regs = {}
    for key, name in (("reg_a", "Duellant A"), ("reg_b", "Duellant B")):
        user = users[name]
        reg = {"id": new_id(), "tournament_id": tournament["id"], "user_id": user["id"], "team_id": None, "status": "approved",
               "registration_type": "solo", "display_name": name, "ingame_name": name, "identity_key": f"{tournament['id']}:user:{user['id']}",
               "league_squad_key": f"{row['id']}:user:{user['id']}", "created_at": now_utc().isoformat()}
        await flow.db.tournament_registrations.insert_one(dict(reg))
        regs[key] = reg
        if with_ids:
            await flow.db.users.update_one({"id": user["id"]}, {"$set": duel_ids(f"Duell{key}#{1000000 + len(regs)}")})
    match = await duel(flow, tournament, regs["reg_a"], regs["reg_b"])
    return {"league": league, "season": row, "division": division, "tournament": tournament, "users": users, **regs, "match": match}