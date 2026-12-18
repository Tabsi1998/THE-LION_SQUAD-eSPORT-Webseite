"""Season-Historie an Team und Spieler (F.2, #1627, docs/LIGA.md „F.2 Neue Season aus dem Vorgänger“).

Je abgeschlossener Staffel eine Zeile: Liga, Season, Liga N, Staffel, Platz von wie vielen, Meister und die Zone (Auf- oder Abstieg).
Quelle ist allein der geltende Endstand (``league_final_tables``, ``active``) - was der Abschluss festhielt, steht hier; eine spätere
Änderung an Regeln oder Spielen ändert es nicht. Sichtbar nur Seasons, die die Person sehen darf, und nur Staffeln, die sie als Turnier sähe
(``hidden``: die Regel der Turnierseite, die Route reicht ``tournament_hidden_reason`` herein - ein Service importiert keine Route).
"""
from __future__ import annotations

from services import league_cross_zones, league_zones
from services.league_current import badge
from services import league_division_name

LIMIT = 100


async def _rows(db, query: dict, user: dict | None, hidden=None, scope=None) -> list[tuple[dict, dict, dict, bool, dict]]:
    """(Endstand, Season, Liga, intern, Liga N) je sichtbarer Staffel. ``scope`` (Profil, #2521, ``services/profile_visibility``): die Regel des
    Profils statt ``user`` und ``hidden`` - je Season, Liga und Stufe einmal entschieden. Intern ist, was ein Gast nicht sähe."""
    from services.league_service import can_see_season
    from services.profile_visibility import PUBLIC, public_season, sees_listed_tournament, sees_season

    # Je Season eine Zeile aus dem Tabellen-Endstand (#2404, F.6): Playoff- und Relegations-Fassungen sind keine weitere Staffel.
    finals = await db.league_final_tables.find({"active": True, "kind": None, **query}, {"_id": 0}).sort("closed_at", -1).to_list(LIMIT)
    season_ids = sorted({row.get("season_id") for row in finals if row.get("season_id")})
    seasons = {row["id"]: row for row in await db.league_seasons.find({"id": {"$in": season_ids}}, {"_id": 0}).to_list(len(season_ids) + 1)}
    league_ids = sorted({row.get("league_id") for row in seasons.values() if row.get("league_id")})
    leagues = {row["id"]: row for row in await db.leagues.find({"id": {"$in": league_ids}}, {"_id": 0, "id": 1, "name": 1, "slug": 1}).to_list(
        len(league_ids) + 1)}
    tournament_ids = sorted({row.get("tournament_id") for row in finals if row.get("tournament_id")})
    tournaments = {row["id"]: row for row in await db.tournaments.find({"id": {"$in": tournament_ids}}, {"_id": 0}).to_list(len(tournament_ids) + 1)}
    # Liga N je Endstand für das Abzeichen (#1638) - Stufe und Beiname, eine Abfrage für alle.
    division_ids = sorted({row.get("division_id") for row in finals if row.get("division_id")})
    divisions = {row["id"]: row for row in await db.league_divisions.find(
        {"id": {"$in": division_ids}}, {"_id": 0, "id": 1, **league_division_name.NAME_FIELDS}).to_list(len(division_ids) + 1)} if division_ids else {}
    visible: dict[str, bool] = {}
    out = []
    # Plätze über Staffeln hinweg (#1627): Die Zone steht nicht im Endstand, sondern ergibt sich aus allen Endständen der Liga N.
    await league_cross_zones.overlay_finals(db, finals)
    for final in finals:
        season = seasons.get(final.get("season_id") or "")
        if not season:
            continue
        if season["id"] not in visible:
            visible[season["id"]] = (await sees_season(scope, season) if scope is not None
                                     else season.get("status") != "archived" and await can_see_season(user, season))
        if not visible[season["id"]]:
            continue
        tournament = tournaments.get(final.get("tournament_id") or "")
        if scope is not None:
            if not await sees_listed_tournament(scope, tournament):
                continue
        elif not tournament or (hidden and await hidden(db, tournament, user)):
            continue
        # Intern heißt: ein Gast sähe die Zeile nicht. Zwei Schritte statt eines Ausdrucks mit ``await`` - CodeQL hielt
        # ``internal`` sonst für womöglich nicht gesetzt (py/uninitialized-local-variable, Fehlalarm).
        guest_sees = public_season(season)
        if guest_sees:
            guest_sees = await sees_listed_tournament(PUBLIC, tournament)
        internal = not guest_sees
        out.append((final, season, leagues.get(season.get("league_id") or "") or {}, internal, divisions.get(final.get("division_id") or "")))
    return out


def _entry(final: dict, season: dict, league: dict, registration_id: str, division: dict | None = None, squad_id: str | None = None) -> dict | None:
    row = next((item for item in final.get("rows") or [] if item.get("registration_id") == registration_id), None)
    if not row:
        return None
    title = final.get("title") or {}
    champion = (final.get("champion") or {}).get("registration_id") == registration_id
    zone = row.get("zone") if "zone" in row else (final.get("promotion") or {}).get(registration_id)
    return {
        "season_id": season["id"], "season_name": season.get("name") or title.get("season"), "season_number": season.get("number"),
        "league_name": league.get("name") or title.get("league"),
        "url": f"/liga/{league.get('slug')}/{season.get('slug')}" if league.get("slug") and season.get("slug") else None,
        "division_label": title.get("division"), "staffel": final.get("staffel"), "display_name": row.get("display_name"),
        # Co-Team-Kennung (Review #1638): Der Saisonverlauf der Teamseite erkennt daran, wer gerade spielt.
        "squad_id": squad_id,
        # Von wie vielen: wer in der Wertung blieb - ohne Ausgeschiedene (wie ``participants`` im Endstand).
        "rank": row.get("rank"), "of": int(final.get("participants") or len([item for item in final.get("rows") or [] if not item.get("exit")])),
        "points": row.get("points"),
        "champion": champion, "zone": zone, "zone_label": league_zones.LABELS.get(zone or ""),
        # Liga-Abzeichen (#1638): Liga N, Beiname, Gold nur für den Meister. Ohne Liga N (alter Endstand ohne ``division_id``) ``None``.
        "badge": badge(division, champion=champion),
        "exit": (row.get("exit") or {}).get("kind") if isinstance(row.get("exit"), dict) else None,
        "closed_at": final.get("closed_at"),
    }


def _order(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda row: (str(row.get("closed_at") or "")), reverse=True)


async def for_team(db, team_id: str, user: dict | None, *, hidden=None) -> list[dict]:
    """Die Seasons eines Hauptteams - je Co-Team und Staffel eine Zeile."""
    out = []
    for final, season, league, _internal, division in await _rows(db, {"team_ids": team_id}, user, hidden):
        for registration_id, side in (final.get("sides") or {}).items():
            if side.get("team_id") == team_id:
                entry = _entry(final, season, league, registration_id, division, side.get("squad_id"))
                if entry:
                    out.append(entry)
    return _order(out)


async def for_player(db, user_id: str, viewer: dict | None, *, hidden=None, scope=None) -> list[dict]:
    """Die Seasons einer Person: wo sie eingesetzt war (bzw. im Kader des Co-Teams, wenn es keine Aufstellung gab).

    ``scope`` (Profil, #2521): wer schaut - die Person selbst alles, Vereinsmitglieder dazu Internes (Schalter der Person), sonst nur,
    was Gäste sehen. Dann trägt jede Zeile ``internal``: ein Gast sähe sie nicht. Darf der Betrachter die Season-Seite nicht öffnen
    (die eigene Season „Aus“ oder „Nur Liga-Leitung“), steht sie ohne Link da (``url: None``) - sonst führte er auf 404 bzw. 403."""
    from services.profile_visibility import opens_season_page

    out = []
    opens: dict = {}
    found = await _rows(db, {"player_ids": user_id}, viewer, hidden, scope)
    # Ein privates Team (``is_public: false``) zeigt das Profil nur der Person selbst - wie „Aktuelle Ligen“ (#1630) und die Teamseite (404).
    private: set[str] = set()
    if scope is not None and not scope.everything:
        from services.league_current import private_team_ids

        private = await private_team_ids(db, [side.get("team_id") for final, *_rest in found for side in (final.get("sides") or {}).values()
                                              if user_id in (side.get("player_ids") or [])])
    for final, season, league, internal, division in found:
        for registration_id, side in (final.get("sides") or {}).items():
            if user_id in (side.get("player_ids") or []) and side.get("team_id") not in private:
                entry = _entry(final, season, league, registration_id, division, side.get("squad_id"))
                if not entry:
                    continue
                if scope is not None:
                    entry["internal"] = internal
                    if entry["url"] and scope.mode != "public" and not await opens_season_page(viewer, season, opens):
                        entry["url"] = None
                out.append(entry)
    return _order(out)
