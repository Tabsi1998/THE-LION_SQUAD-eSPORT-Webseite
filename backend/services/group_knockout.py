"""Von der Gruppenphase in die K.-o.-Phase (#1778, Teil 1).

Ein Gruppenturnier bekommt eine zweite Phase: einen K.-o.-Baum, dessen erste Runde nicht aus Setzplätzen, sondern aus
Gruppenplätzen besteht (``G:A:1`` = Sieger Gruppe A, Quelle im Schema von ``custom_bracket``).

- **Kreuzsetzung** (``cross_first_round``): A1 gegen B2, B1 gegen A2, C1 gegen D2 … - die Gruppen-Ersten stehen auf den
  vordersten Setzplätzen und damit möglichst weit auseinander; zwei aus derselben Gruppe treffen frühestens im Finale
  (bei zwei Weiterkommern je Gruppe). Reicht die Teilnehmerzahl nicht für einen vollen Baum, bekommen die vordersten
  Setzplätze ein Freilos.
- **Einzug** (``fill_from_groups``): Sobald eine Gruppe fertig ist (jedes Spiel gewertet, kampflos oder abgesagt),
  rücken ihre Platzierten in den Baum. Gleichstand löst zuerst die Tabelle (``table_tiebreakers`` des Turniers). Teilen
  sich danach noch mehrere einen Platz, der für den Baum zählt, bleibt er offen, bis die Turnierleitung die Reihenfolge
  festlegt (``decide_tie``, mit Begründung im Protokoll).
- **Freilos:** Hat eine Gruppe weniger aktive Teilnehmer als Plätze in den Baum führen (kleine Gruppe, Austritt,
  Disqualifikation), wird der fehlende Platz ein Freilos - der Gegner kommt kampflos weiter (``resolve_walkovers``).
- **Auslosung** (Setzmuster ``draw``, Teil 3): Der Baum steht sofort, seine Plätze in Runde 1 tragen aber
  ``source.draw`` („Gruppensieger (Auslosung)“). Erst wenn alle Gruppen fertig und alle Gleichstände geklärt sind,
  lost der Server einmal (``draw_first_round``, Zufall wie #1590) und schreibt die Herkunft fest; danach läuft alles
  wie bei der Kreuzsetzung. Sieger bleiben auf Sieger-Plätzen (und bekommen die Freilose), zwei aus derselben Gruppe
  treffen sich in Runde 1 nur, wenn es nicht anders geht.
- Geändert wird nur, was noch nicht begonnen hat: Ein Spiel im Baum mit Ergebnis oder in einem anderen Stand als
  „offen“/„bereit“ bleibt, wie es ist.
"""
from __future__ import annotations

import logging

from models import REGISTRATION_LIMIT, now_utc
from services.competition_standings import STANDING_REGISTRATION_STATUSES, group_standings
from services.advancement_draw import DRAW_RNG as _SYSTEM_RNG
from services.custom_bracket import _auto_single_elim_schema, _next_power_of_two, _seed_positions
from services.log_safe import log_safe
from services.match_v2_results import _status_after_slot_fill, resolve_walkovers

logger = logging.getLogger("tls.group_knockout")

GROUP_STAGE_TYPE = "round_robin_groups"
KNOCKOUT_STAGE_NAME = "K.-o.-Phase"
# Eine Gruppe ist fertig, wenn keines ihrer Spiele mehr offen ist.
DONE_STATUSES = {"completed", "forfeit", "cancelled", "archived", "bye"}
# Nur ein Spiel, das noch nicht begonnen hat, bekommt neue Plätze.
OPEN_STATUSES = {"pending", "ready", "scheduled"}
REASON_MIN, REASON_MAX = 5, 500
# Was der Einzug an einem Spiel ändert - auch ein zurückgenommenes Freilos (Ergebnis und Abschluss).
WRITTEN_FIELDS = ("slots", "status", "results", "result_meta", "completed_at", "completed_by")
# Setzmuster (Teil 3): Kreuzsetzung (Vorgabe) oder Auslosung nach der Gruppenphase.
SEEDINGS = ("cross", "draw")
DRAW_GROUP = "groups"
DRAW_LABEL = "Gruppenphase"
# Zufallsquelle des Loses - dieselbe wie bei den Auslosungs-Modi (#1590); Tests setzen hier einen festen Startwert.
DRAW_RNG = _SYSTEM_RNG
DRAW_TRIES = 200


class GroupKnockoutProblem(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


# ---------------------------------------------------------------- Kreuzsetzung


def _partner_order(count: int) -> list[int]:
    """Die Partnergruppe je Gruppe: paarweise (A↔B, C↔D …); bei ungerader Zahl im Kreis (A→B, B→C, C→A)."""
    if count <= 1:
        return list(range(count))
    if count % 2 == 0:
        return [index ^ 1 for index in range(count)]
    return [(index + 1) % count for index in range(count)]


def cross_seed_order(group_keys: list[str], per_group: int) -> list[tuple[str, int]]:
    """Setzliste (Gruppe, Platz) für den Baum: erst alle Gruppen-Ersten, dann die Zweiten über Kreuz gespiegelt - so
    trifft im vollen Baum Setzplatz s (Erster von X) auf den Zweiten der Partnergruppe von X. Ab Platz 3 abwechselnd
    gerade und gespiegelt."""
    count = len(group_keys)
    if count == 1:
        return [(group_keys[0], rank) for rank in range(1, per_group + 1)]
    partner = _partner_order(count)
    order: list[tuple[str, int]] = []
    for rank in range(1, per_group + 1):
        if rank % 2 == 1:
            order.extend((group_keys[index], rank) for index in range(count))
        else:
            # Setzplatz (rank*count + 1 - s) bekommt den Platz ``rank`` der Partnergruppe von Setzplatz s dieser Ebene.
            tier = [None] * count
            for index in range(count):
                tier[count - 1 - index] = (group_keys[partner[index]], rank)
            order.extend(tier)
    return order


def _meeting_cost(positions: list[tuple[str, int] | None]) -> int:
    """Wie früh sich zwei aus derselben Gruppe im Baum treffen könnten: je Paar ``2^(Runden - Treffrunde)`` - ein Treffen
    in Runde 1 wiegt am meisten, im Finale am wenigsten."""
    size = len(positions)
    levels = max(1, size.bit_length() - 1)
    by_group: dict[str, list[int]] = {}
    for index, entry in enumerate(positions):
        if entry:
            by_group.setdefault(entry[0], []).append(index)
    cost = 0
    for indexes in by_group.values():
        for first, left in enumerate(indexes):
            for right in indexes[first + 1:]:
                meet = (left ^ right).bit_length()  # 1 = Runde 1, levels = Finale
                cost += 2 ** (levels - meet)
    return cost


def cross_first_round(group_keys: list[str], per_group: int) -> list[tuple[str, int] | None]:
    """Die erste Runde in Baum-Reihenfolge, je Platz (Gruppe, Platz) oder ``None`` für ein Freilos.

    Bei gerader Gruppenzahl und vollem Baum ist die Kreuzsetzung schon ideal. Sonst (ungerade Gruppenzahl, Freilose)
    tauscht eine kleine Suche gleiche Gruppenplätze verschiedener Gruppen, solange sich zwei aus derselben Gruppe
    dadurch später treffen. Gleiche Eingabe, gleicher Baum."""
    entrants = cross_seed_order(group_keys, per_group)
    size = _next_power_of_two(max(2, len(entrants)))
    positions: list[tuple[str, int] | None] = [
        entrants[seed - 1] if seed <= len(entrants) else None for seed in _seed_positions(size)
    ]
    if len(group_keys) < 2:
        return positions
    cost = _meeting_cost(positions)
    improved = True
    while improved and cost:
        improved = False
        for left in range(size):
            for right in range(left + 1, size):
                a, b = positions[left], positions[right]
                if not a or not b or a[1] != b[1] or a[0] == b[0]:
                    continue
                positions[left], positions[right] = b, a
                candidate = _meeting_cost(positions)
                if candidate < cost:
                    cost, improved = candidate, True
                else:
                    positions[left], positions[right] = a, b
    return positions


def _round_one_pairs(positions: list[tuple[str, int] | None]) -> int:
    """Wie viele Spiele der ersten Runde zwei aus derselben Gruppe hätten."""
    return sum(1 for index in range(0, len(positions) - 1, 2)
               if positions[index] and positions[index + 1] and positions[index][0] == positions[index + 1][0])


def draw_first_round(positions: list[tuple[str, int] | None], rng=None) -> list[tuple[str, int] | None]:
    """Das Los für die erste Runde (Setzmuster ``draw``): Je Gruppenplatz (alle Sieger, alle Zweiten …) werden die
    Gruppen zufällig auf die Plätze dieser Ebene verteilt - Freilose und Ebenen bleiben, wo die Kreuzsetzung sie hat.
    Bis zu ``DRAW_TRIES`` Lose: das erste ohne Spiel innerhalb einer Gruppe in Runde 1 gilt, sonst das mit den
    wenigsten. Nie schlechter als die Kreuzsetzung selbst."""
    rng = rng or DRAW_RNG
    tiers: dict[int, list[int]] = {}
    for index, entry in enumerate(positions):
        if entry:
            tiers.setdefault(entry[1], []).append(index)
    limit = _round_one_pairs(positions)
    best: list[tuple[str, int] | None] | None = None
    best_cost = limit + 1
    for _try in range(DRAW_TRIES):
        candidate = list(positions)
        for rank, indexes in tiers.items():
            keys = [positions[index][0] for index in indexes]
            rng.shuffle(keys)
            for index, key in zip(indexes, keys):
                candidate[index] = (key, rank)
        cost = _round_one_pairs(candidate)
        if cost < best_cost:
            best, best_cost = candidate, cost
        if best_cost == 0:
            break
    return best if best is not None and best_cost <= limit else list(positions)


def mark_for_draw(matches: list[dict]) -> None:
    """Beim Bau mit Setzmuster ``draw``: Die Gruppenplätze warten auf das Los."""
    for match in matches:
        for slot in match.get("slots") or []:
            source = slot.get("source") or {}
            if source.get("type") == "group":
                source["draw"] = {"group": DRAW_GROUP, "label": DRAW_LABEL}


def _waiting_for_draw(slots: list[tuple[dict, dict]]) -> list[tuple[dict, dict]]:
    return [(match, slot) for match, slot in slots if isinstance(slot["source"].get("draw"), dict)]


def seeding_of(state: dict) -> dict:
    """Setzmuster der K.-o.-Phase und ob schon gelost ist - für die Verwaltung."""
    slots = _group_slots(state["knockout_matches"])
    stage = state.get("knockout_stage") or {}
    seeding = (stage.get("settings") or {}).get("seeding") or ("draw" if _waiting_for_draw(slots) else "cross")
    return {"seeding": seeding, "drawn": seeding == "draw" and bool(slots) and not _waiting_for_draw(slots)}


def _draw_ready(overview: dict[str, dict], slots: list[tuple[dict, dict]]) -> bool:
    keys = {str(slot["source"].get("group_key")) for _match, slot in slots}
    return all((overview.get(key) or {}).get("complete") and not (overview.get(key) or {}).get("ties") for key in keys)


def _perform_draw(waiting: list[tuple[dict, dict]]) -> list[list[str]]:
    """Lost die wartenden Plätze (in Baum-Reihenfolge) und schreibt die Herkunft fest. Rückgabe: die Paarungen."""
    ordered = sorted(waiting, key=lambda item: (item[0].get("round") or 0, item[0].get("order") or 0,
                                                (item[0].get("slots") or []).index(item[1])))
    by_match: dict[str, list[dict]] = {}
    for match, _slot in ordered:
        by_match.setdefault(match["id"], list(match.get("slots") or []))
    # Die ganze erste Runde in Baum-Reihenfolge, Freilose eingeschlossen - nur so sieht das Los die Paarungen.
    seats: list[dict | None] = []
    for match_id in dict.fromkeys(match["id"] for match, _slot in ordered):
        for slot in by_match[match_id]:
            seats.append(slot if isinstance((slot.get("source") or {}).get("draw"), dict) else None)
    positions = [(str(slot["source"]["group_key"]), int(slot["source"]["rank"])) if slot else None for slot in seats]
    drawn = draw_first_round(positions)
    for slot, entry in zip(seats, drawn):
        if not slot or not entry:
            continue
        slot["source"].update({"group_key": entry[0], "rank": entry[1], "raw": source_token(entry)})
        slot["source"].pop("draw", None)
    pairs: list[list[str]] = []
    for match_id, slots in by_match.items():
        pairs.append([str((slot.get("source") or {}).get("raw") or "bye") for slot in slots])
    return pairs


def source_token(entry: tuple[str, int] | None) -> str:
    return f"G:{entry[0]}:{entry[1]}" if entry else "bye"


def knockout_schema(group_keys: list[str], per_group: int, bronze_match: bool = False) -> str:
    """Der K.-o.-Baum nach den Gruppen als Schema - derselbe Baum wie bei der Einzelausscheidung, nur mit
    Gruppenplätzen statt Setzplätzen in Runde 1."""
    first_round = [source_token(entry) for entry in cross_first_round(group_keys, per_group)]
    return _auto_single_elim_schema(len(first_round), bronze_match, first_round=first_round)


# ---------------------------------------------------------------- Plätze aus den Gruppen


def _group_matches(matches: list[dict], group: dict) -> list[dict]:
    section = group.get("section") or f"group_{group.get('group_key')}"
    return [match for match in matches
            if match.get("group_id") == group.get("id") or match.get("section") == section]


def group_is_complete(matches: list[dict], group: dict) -> bool:
    own = [match for match in _group_matches(matches, group) if not match.get("is_preview")]
    return bool(own) and all(str(match.get("status") or "") in DONE_STATUSES for match in own)


def group_placements(group: dict, matches: list[dict], registrations: list[dict], *, tournament: dict | None,
                     needed: int) -> dict:
    """Wer aus dieser Gruppe auf welchem Platz in den Baum geht.

    Rückgabe: ``complete`` (Gruppe fertig), ``places`` ({Platz: Anmeldung} für entschiedene Plätze bis ``needed``),
    ``byes`` (Plätze bis ``needed`` ohne aktiven Teilnehmer), ``ties`` (offene Gleichstände: Plätze und Anmeldungen).
    Ausgetretene und Disqualifizierte zählen in der Tabelle mit, belegen aber keinen Platz - die Nächsten rücken auf."""
    result = {"group_key": group.get("group_key"), "complete": False, "places": {}, "byes": [], "ties": [],
              "order": [], "needed": needed}
    if not group_is_complete(matches, group):
        return result
    result["complete"] = True
    table = group_standings(matches, registrations, [group], tournament=tournament)[0]["standings"]
    status_of = {row.get("id"): row.get("status") or "approved" for row in registrations}
    active = [row for row in table if status_of.get(row.get("registration_id")) in STANDING_REGISTRATION_STATUSES]
    decision = [str(item) for item in ((group.get("placement_decision") or {}).get("order") or [])]
    position = 1
    index = 0
    while index < len(active):
        block = [row for row in active[index:] if row.get("rank") == active[index].get("rank")]
        members = [row["registration_id"] for row in block]
        places = list(range(position, position + len(block)))
        if len(block) > 1 and all(member in decision for member in members):
            members.sort(key=decision.index)
        elif len(block) > 1:
            open_places = [place for place in places if place <= needed]
            if open_places:
                result["ties"].append({"places": places, "registration_ids": members})
            # Die Reihenfolge aller Aktiven (``order``): ein offener Gleichstand belegt seine Plätze, aber ungeklärt.
            result["order"].extend({"registration_id": member, "tied": bool(open_places), "place": position}
                                   for member in members)
            position += len(block)
            index += len(block)
            continue
        result["order"].extend({"registration_id": member, "tied": False, "place": place}
                               for place, member in zip(places, members))
        for place, member in zip(places, members):
            if place <= needed:
                result["places"][place] = member
        position += len(block)
        index += len(block)
    result["byes"] = [place for place in range(len(active) + 1, needed + 1)]
    return result


def _group_slots(matches: list[dict]) -> list[tuple[dict, dict]]:
    return [(match, slot) for match in matches for slot in match.get("slots") or []
            if (slot.get("source") or {}).get("type") == "group"]


async def _load(db, tournament_id: str) -> dict | None:
    stages = await db.tournament_stages.find({"tournament_id": tournament_id}, {"_id": 0}).to_list(50)
    group_stage = next((stage for stage in stages if stage.get("stage_type") == GROUP_STAGE_TYPE), None)
    if not group_stage:
        return None
    matches = await db.matches_v2.find({"tournament_id": tournament_id}, {"_id": 0}).to_list(5000)
    group_matches = [match for match in matches if match.get("stage_id") == group_stage["id"]]
    knockout = [match for match in matches if match.get("stage_id") != group_stage["id"]
                and any((slot.get("source") or {}).get("type") == "group" for slot in match.get("slots") or [])]
    stage_ids = {match.get("stage_id") for match in knockout}
    return {
        "group_stage": group_stage,
        "knockout_stage": next((stage for stage in stages if stage.get("id") in stage_ids), None),
        "group_matches": group_matches,
        "knockout_stage_ids": stage_ids,
        "knockout_matches": [match for match in matches if match.get("stage_id") in stage_ids],
        "groups": await db.tournament_groups.find({"tournament_id": tournament_id}, {"_id": 0}).to_list(200),
        "registrations": await db.tournament_registrations.find(
            {"tournament_id": tournament_id}, {"_id": 0}).to_list(REGISTRATION_LIMIT),
    }


def advancement_overview(state: dict, tournament: dict) -> list[dict]:
    """Je Gruppe: fertig, entschiedene Plätze, Freilose und offene Gleichstände - für die Verwaltung."""
    needed: dict[str, int] = {}
    for _match, slot in _group_slots(state["knockout_matches"]):
        source = slot["source"]
        key = str(source.get("group_key"))
        needed[key] = max(needed.get(key, 0), int(source.get("rank") or 0))
    overview = []
    for group in sorted(state["groups"], key=lambda row: str(row.get("group_key") or "")):
        key = str(group.get("group_key"))
        overview.append(group_placements(group, state["group_matches"], state["registrations"],
                                         tournament=tournament, needed=needed.get(key, 0)))
    return overview


def _clear_slot(slot: dict) -> bool:
    changed = bool(slot.get("registration_id") or slot.get("status") != "pending")
    slot.update({"registration_id": None, "user_id": None, "status": "pending"})
    slot.pop("source_result", None)
    return changed


def _plainly_locked(match: dict) -> bool:
    """Begonnen, aufgerufen, gewertet oder sonst nicht mehr offen: daran ändert der Einzug nichts."""
    return (str(match.get("status") or "") not in OPEN_STATUSES or bool(match.get("results"))
            or bool(match.get("started_at")) or bool(match.get("called_at"))
            or isinstance(match.get("pending_result"), dict))


def _auto_bye(match: dict) -> bool:
    return (str(match.get("status") or "") == "completed"
            and (match.get("result_meta") or {}).get("source") == "auto_bye"
            and not match.get("started_at"))


def _revertible(match: dict, by_id: dict[str, dict]) -> bool:
    """Ein kampflos entschiedenes Spiel (Freilos), dessen Folgespiele noch nicht begonnen haben: Ändert sich ein
    Gruppenplatz darin, wird es wieder offen und neu entschieden."""
    if not _auto_bye(match):
        return False
    targets = [by_id.get(entry.get("to_match_id")) for entry in match.get("advancement") or []]
    return all(target is None or not _plainly_locked(target) for target in targets)


def _locked(match: dict, by_id: dict[str, dict]) -> bool:
    if match.get("is_preview"):
        return True
    return _plainly_locked(match) and not _revertible(match, by_id)


def _reopen(match: dict, by_id: dict[str, dict], now_iso: str) -> list[str]:
    """Nimmt ein Freilos zurück: das Spiel ist wieder offen, der Platz im Folgespiel wartet wieder."""
    match.update({"results": [], "result_meta": None, "completed_at": None, "completed_by": None})
    touched = []
    for entry in match.get("advancement") or []:
        target = by_id.get(entry.get("to_match_id"))
        if not target:
            continue
        for slot in target.get("slots") or []:
            if (slot.get("source_result") or {}).get("from_match_id") == match["id"]:
                _clear_slot(slot)
                target["status"] = _open_status(target)
                target["updated_at"] = now_iso
                touched.append(target["id"])
    return touched


def _open_status(match: dict) -> str:
    status = _status_after_slot_fill(match, preserve_terminal=False)
    return "scheduled" if status == "ready" and match.get("scheduled_at") else status


def _desired(info: dict, slots: list[tuple[dict, dict]], locked: set[str]) -> tuple[dict[int, object], bool]:
    """Was in die offenen Plätze einer Gruppe gehört: ``{id(slot): Anmeldung | "bye" | None}`` und ob gesperrte
    Plätze der Tabelle widersprechen.

    Gesperrte Plätze (Spiel begonnen oder gewertet) behalten ihre Person. Die offenen Plätze bekommen der Reihe nach
    die Übrigen aus der Tabelle - so steht nie jemand doppelt im Baum und niemand fehlt."""
    ordered = sorted(slots, key=lambda item: int(item[1]["source"].get("rank") or 0))
    held = {slot.get("registration_id") for match, slot in ordered if match["id"] in locked and slot.get("registration_id")}
    order = info.get("order") or []
    complete = bool(info.get("complete"))
    conflict = False
    for match, slot in ordered:
        if match["id"] not in locked:
            continue
        rank = int(slot["source"].get("rank") or 0)
        expected = order[rank - 1] if complete and rank <= len(order) else None
        occupant = slot.get("registration_id")
        if occupant and (not expected or expected["tied"] or expected["registration_id"] != occupant):
            conflict = True
    pool = [entry for entry in order if entry["registration_id"] not in held]
    desired: dict[int, object] = {}
    index = 0
    for match, slot in ordered:
        if match["id"] in locked:
            continue
        if not complete:
            desired[id(slot)] = None
        elif index < len(pool):
            entry = pool[index]
            desired[id(slot)] = None if entry["tied"] else entry["registration_id"]
            index += 1
        else:
            desired[id(slot)] = "bye"
    return desired, conflict


def _plan_fill(state: dict, tournament: dict, now_iso: str) -> tuple[list[str], list[str]]:
    """Setzt die Plätze in ``state['knockout_matches']`` (im Speicher). Rückgabe: geänderte Spiele und Gruppen, deren
    gesperrte Plätze nicht mehr zur Tabelle passen. Wartet der Baum auf das Los (Setzmuster ``draw``), wird erst gelost,
    wenn alle Gruppen fertig und geklärt sind - vorher bleibt alles offen (``state['draw']`` nennt das Los)."""
    overview = {row["group_key"]: row for row in advancement_overview(state, tournament)}
    waiting = _waiting_for_draw(_group_slots(state["knockout_matches"]))
    drawn_ids: list[str] = []
    if waiting:
        if not _draw_ready(overview, waiting):
            return [], []
        state["draw"] = _perform_draw(waiting)
        drawn_ids = list(dict.fromkeys(match["id"] for match, _slot in waiting))
    user_of = {row.get("id"): row.get("user_id") for row in state["registrations"]}
    by_id = {match["id"]: match for match in state["knockout_matches"]}
    locked = {match["id"] for match in state["knockout_matches"] if _locked(match, by_id)}
    by_group: dict[str, list[tuple[dict, dict]]] = {}
    for match, slot in _group_slots(state["knockout_matches"]):
        by_group.setdefault(str(slot["source"].get("group_key")), []).append((match, slot))
    changed: list[str] = []
    conflicts: list[str] = []
    for key, slots in sorted(by_group.items()):
        desired, conflict = _desired(overview.get(key) or {}, slots, locked)
        if conflict:
            conflicts.append(key)
        for match, slot in slots:
            if id(slot) not in desired:
                continue
            want = desired[id(slot)]
            rank = int(slot["source"].get("rank") or 0)
            origin = {"from_group": key, "rank": rank, "confirmed_at": now_iso}
            if want == "bye":
                same = slot.get("status") == "bye" and not slot.get("registration_id")
            elif want:
                same = slot.get("status") == "filled" and slot.get("registration_id") == want
            else:
                same = slot.get("status") == "pending" and not slot.get("registration_id")
            if same:
                continue
            if _auto_bye(match):
                changed.extend(_reopen(match, by_id, now_iso))
            if want == "bye":
                slot.update({"registration_id": None, "user_id": None, "status": "bye",
                             "source_result": {**origin, "reason": "bye"}})
            elif want:
                slot.update({"registration_id": want, "user_id": user_of.get(want), "status": "filled",
                             "source_result": origin})
            else:
                # Gruppe noch offen, Gleichstand oder Tabelle geändert: der Platz wartet wieder.
                _clear_slot(slot)
            match["status"] = _open_status(match)
            match["updated_at"] = now_iso
            changed.append(match["id"])
    return list(dict.fromkeys([*drawn_ids, *changed])), conflicts


CONFLICT_NOTICE = ("Gruppe {groups}: Die Tabelle hat sich geändert, aber im K.-o.-Baum hat schon ein Spiel mit diesen "
                   "Plätzen begonnen. Die begonnenen Spiele bleiben, wie sie sind – bitte den Baum prüfen und bei Bedarf "
                   "über „K.-o.-Phase neu anlegen“ oder Korrekturen richten.")


async def _record_conflicts(db, state: dict, tournament: dict, conflicts: list[str], actor_id: str | None,
                            now_iso: str) -> list[str]:
    """Merkt Widersprüche an der Gruppe (nur für die Leitung) und schreibt neue ins Protokoll. Rückgabe: neu."""
    from routes.tournament_common import _audit_tournament_action

    fresh: list[str] = []
    for group in state["groups"]:
        key = str(group.get("group_key"))
        had = bool(group.get("advancement_conflict"))
        if key in conflicts and not had:
            await db.tournament_groups.update_one(
                {"id": group["id"]}, {"$set": {"advancement_conflict": {"since": now_iso}}})
            fresh.append(key)
        elif key not in conflicts and had:
            await db.tournament_groups.update_one({"id": group["id"]}, {"$set": {"advancement_conflict": None}})
    if fresh:
        await _audit_tournament_action(db, "tournament.groups.advance_conflict", actor_id, tournament["id"],
                                       {"engine": "graph", "groups": fresh})
    return fresh


async def fill_from_groups(db, tournament: dict, *, actor_id: str | None) -> dict:
    """Trägt die Platzierten fertiger Gruppen in den Baum ein und löst Freilose auf. Der Aufrufer hält die
    Schreibsperre des Turniers. Rückgabe: ``changed`` (geänderte Spiele) und ``conflicts`` (Gruppen, deren
    begonnene Spiele nicht mehr zur Tabelle passen)."""
    state = await _load(db, tournament["id"])
    if not state or not state["knockout_matches"]:
        return {"changed": [], "conflicts": []}
    now_iso = now_utc().isoformat()
    filled, conflicts = _plan_fill(state, tournament, now_iso)
    await _record_conflicts(db, state, tournament, conflicts, actor_id, now_iso)
    if filled:
        changed = await _write_fill(db, state, tournament, filled, actor_id, now_iso)
    else:
        changed = []
    # „Tabellenplatz 2: weiter“ bzw. „Ausgeschieden als Dritter“ (#2569) - nach dem Einzug, auch wenn sich nichts änderte.
    try:
        from services.tournament_progress import notify_group_result

        await notify_group_result(db, tournament, advancement_overview(state, tournament), state["groups"], conflicts)
    except Exception:  # noqa: BLE001 - eine Meldung hält den Einzug nicht auf
        logger.warning("Gruppen-Meldung nicht verschickt tournament=%s", log_safe(tournament.get("id")), exc_info=True)
    return {"changed": changed, "conflicts": conflicts}


async def _write_fill(db, state: dict, tournament: dict, filled: list[str], actor_id: str | None,
                      now_iso: str) -> list[str]:
    """Schreibt die geplanten Plätze, löst Freilose auf und schreibt ins Protokoll. Rückgabe: geänderte Spiele."""
    by_id = {match["id"]: match for match in state["knockout_matches"]}
    target_sets: dict[str, dict] = {}
    resolve_walkovers(filled, by_id, target_sets, now_iso)
    changed = list(dict.fromkeys([*filled, *target_sets]))
    for match_id in changed:
        match = by_id[match_id]
        update = {key: match.get(key) for key in WRITTEN_FIELDS}
        update.update({"updated_at": now_iso, **target_sets.get(match_id, {})})
        await db.matches_v2.update_one({"id": match_id}, {"$set": update})
    from routes.tournament_common import _audit_tournament_action
    from services.competition_versions import persist_competition_versions

    await persist_competition_versions(db, tournament, "graph")
    if state.get("draw"):
        await _audit_tournament_action(db, "tournament.groups.knockout_draw", actor_id, tournament["id"],
                                       {"engine": "graph", "pairs": state["draw"]})
    await _audit_tournament_action(db, "tournament.groups.advance", actor_id, tournament["id"],
                                   {"engine": "graph", "match_ids": changed, "filled_match_ids": filled})
    return changed


async def advance_after_write(db, tournament_id: str | None, *, actor_id: str | None) -> dict:
    """Nach jedem gewerteten (oder zurückgenommenen) Spiel eines Gruppenturniers: fertige Gruppen ziehen in den Baum
    ein. Der Aufrufer hält die Schreibsperre. Eine Störung hier darf das Ergebnis nicht verlieren - der nächste
    Auslöser versucht es erneut."""
    empty = {"changed": [], "conflicts": []}
    if not tournament_id:
        return empty
    try:
        tournament = await db.tournaments.find_one({"id": tournament_id}, {"_id": 0})
        if not tournament or tournament.get("format") != "groups":
            return empty
        outcome = await fill_from_groups(db, tournament, actor_id=actor_id)
    except Exception as exc:  # noqa: BLE001 - das Ergebnis steht, der Einzug folgt beim nächsten Auslöser.
        logger.warning("Einzug aus der Gruppenphase fehlgeschlagen tournament=%s type=%s",
                       log_safe(tournament_id), type(exc).__name__)
        return empty
    if outcome["changed"]:
        try:
            from services.change_events import publish_tournament_event

            await publish_tournament_event(str(tournament_id), "slot_filled", match_ids=outcome["changed"])
        except Exception:  # noqa: BLE001 - die Plätze stehen, die Anzeige lädt beim nächsten Takt.
            logger.debug("Anzeige-Ereignis für den Einzug nicht verschickt", exc_info=True)
    return outcome


def conflict_notice(outcome: dict) -> str | None:
    groups = outcome.get("conflicts") or []
    return CONFLICT_NOTICE.format(groups=", ".join(groups)) if groups else None


async def started_knockout_for(db, match: dict) -> dict | None:
    """Ein Spiel der Gruppenphase: das erste begonnene oder gewertete Spiel im Baum, das einen Platz seiner Gruppe
    hält - dann lässt sich das Gruppenergebnis nicht mehr einfach zurücknehmen."""
    if match.get("stage_type") != GROUP_STAGE_TYPE:
        return None
    section = str(match.get("section") or "")
    if not section.startswith("group_"):
        return None
    key = section[len("group_"):]
    rows = await db.matches_v2.find(
        {"tournament_id": match.get("tournament_id"), "slots.source.type": "group", "slots.source.group_key": key},
        {"_id": 0}).to_list(500)
    if not rows:
        return None
    # Ein Freilos-Spiel (#1778, QA): Es zählt als begonnen, sobald sein Folgespiel begonnen hat - dann steht der
    # Gruppenplatz schon weiter hinten im Baum.
    stage_ids = sorted({row.get("stage_id") for row in rows if row.get("stage_id")})
    stage_matches = await db.matches_v2.find({"stage_id": {"$in": stage_ids}}, {"_id": 0}).to_list(5000)
    by_id = {row["id"]: row for row in stage_matches}
    for row in sorted(rows, key=lambda item: (item.get("round") or 0, item.get("order") or 0)):
        if not _plainly_locked(row):
            continue
        if not _auto_bye(row):
            return row
        if not _revertible(row, by_id):
            return next((by_id[entry["to_match_id"]] for entry in row.get("advancement") or []
                         if entry.get("to_match_id") in by_id and _plainly_locked(by_id[entry["to_match_id"]])), row)
    return None


def decision_problem(group: dict, overview_row: dict, order: list[str], reason: str) -> str | None:
    """Prüft eine Entscheidung der Leitung bei Gleichstand: die Gruppe ist fertig, es gibt einen offenen Gleichstand und
    die Reihenfolge nennt genau dessen Teilnehmer."""
    text = (reason or "").strip()
    if len(text) < REASON_MIN or len(text) > REASON_MAX:
        return f"Bitte begründe die Entscheidung ({REASON_MIN} bis {REASON_MAX} Zeichen)."
    if not overview_row.get("complete"):
        return "Die Gruppe ist noch nicht fertig – erst wenn alle Spiele gewertet sind, steht ein Gleichstand fest."
    tied = [set(tie["registration_ids"]) for tie in overview_row.get("ties") or []]
    if not tied:
        return "In dieser Gruppe gibt es keinen offenen Gleichstand."
    if len(set(order)) != len(order) or set(order) not in tied:
        return "Die Reihenfolge muss genau die Teilnehmer eines offenen Gleichstands nennen."
    return None


def merged_decision(group: dict, order: list[str]) -> list[str]:
    """Die neue Reihenfolge ersetzt nur die Einträge dieser Teilnehmer; frühere Entscheidungen anderer Gleichstände
    derselben Gruppe bleiben."""
    previous = [item for item in ((group.get("placement_decision") or {}).get("order") or []) if item not in order]
    return [*previous, *order]
