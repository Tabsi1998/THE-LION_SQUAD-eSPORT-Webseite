"""Turnier-Bracket als Einbettung im Discord (#571).

Wer im Discord mitfiebert, sieht das Bracket dort: je laufendem Turnier eine Nachricht im Kanal
„Events und Turniere“ - Runden als Felder, je Zeile „**Paula** 2 : 1 Leon“, offene Partien mit
Termin; Gruppen- und Ligaphasen als Tabelle (Top 8); Link „Bracket ansehen“. Der Bot postet die
Nachricht einmal, pinnt sie und **bearbeitet** sie bei jedem bestätigten Ergebnis - gebremst auf eine
Bearbeitung pro Minute wie die anderen Einbettungen (#569); nach dem Turnierende ein letztes Mal als
„Endstand“ mit Podium. Große Brackets: nur die aktuelle und die nächste Runde vollständig, frühere und
spätere Runden zusammengefasst (Discord: höchstens 25 Felder, 1024 Zeichen je Feld, 6000 gesamt).

Seit #572 steht die Nachricht im Thread des Turniers, sobald es einen gibt. Dort ist der Endstand die letzte
Nachricht: Steht beim Ende schon etwas darunter (etwa „Beendet“), postet der Bot ihn neu ans Ende und löscht
die alte Fassung - kommt danach noch eine Meldung („Ergebnisse veröffentlicht“), wandert er wieder nach unten.
Eine Nachricht, die schon vor dem Thread im Kanal stand, bleibt dort und wird weiter bearbeitet.

Turniere nur für Mitglieder (#910): das Bracket steht im Thread des Turniers im Mitglieder-Kanal - nie öffentlich.

Als Bild (#575): Hat das Turnier eine K.-o.-Phase, hängt der ganze Baum als PNG an der Nachricht (``services/bracket_image``);
die Felder zeigen weiter die aktuelle Runde. Ein neues Bild kommt nur, wenn sich am Baum etwas ändert.

Mehrere Server (#628): Hat das Spiel einen eigenen Server, steht das Bracket im Turnier-Thread dort; am Hauptserver nur, wenn
die Regel von „Turnier: jetzt live“ „beide voll“ sagt - sonst steht dort der Querverweis. Nimmt der Spielserver es nicht an,
kommt es voll an den Hauptserver.
"""
from __future__ import annotations

from services.brand_colors import BRAND_INT
import hashlib
import json
import logging
from datetime import datetime, timedelta

from models import REGISTRATION_LIMIT, now_utc
from services.discord_bracket_state import FIELD, GUILD_FIELD, _dirty, _state_at, forget, pending, request_refresh, revising, version  # noqa: F401 - umgezogen (#1420)
from services.log_safe import log_safe
from services.bracket_common import (
    CLARIFICATION, DONE, LIVE, TABLE_STAGE_TYPES, _dt, _safe_int, _score, clarification_count, in_clarification, late_entry_note, round_label,
    section_label,
)
from services.date_text import format_moment

# Bewusster Wiederexport (#1420): diese Namen holen andere Module und Tests weiterhin von hier.
__all__ = ["pending", "request_refresh"]

logger = logging.getLogger("tls.discord.bracket")

ROUTE_KEY = "tournament.live"
MIN_EDIT_SECONDS = 60
MAX_FIELDS = 12
FIELD_LIMIT = 1000
TOTAL_LIMIT = 5500
TOP_TABLE = 8
FINAL_STATUSES = {"completed", "results_published", "archived"}
# Nachziehen eines Endstands (#2494): So viele Läufe des Minuten-Jobs bekommt ein vorübergehender Fehler, dann ist Schluss.
REVISE_ATTEMPTS = 3
TRANSIENT_REASONS = ("bot_offline", "error")


def _http_status(result: dict) -> int | None:
    """Der HTTP-Status einer Discord-Antwort - aus ``status`` oder dem Text „Discord 503: …“."""
    if isinstance(result.get("status"), int):
        return result["status"]
    for token in str(result.get("error") or "").replace(":", " ").split():
        if len(token) == 3 and token.isdigit():
            return int(token)
    return None


def transient(result: dict) -> bool:
    """Kommt der Fehler beim nächsten Mal vielleicht nicht mehr (#2494)? Bot offline, Zeitüberschreitung, Discord 5xx oder 429 -
    ja. Nachricht, Kanal oder Rechte weg, jeder andere HTTP-Fehler - nein, der bleibt."""
    reason = result.get("reason")
    if reason in TRANSIENT_REASONS:
        return True
    status = _http_status(result) if reason == "http" else None
    return status is not None and (status >= 500 or status == 429)


def match_line(match: dict, names: dict[str, str]) -> str:
    """Eine Partie als Zeile: fertig mit Ergebnis (Sieger fett), offen mit Termin - „in Klärung“ wie auf der Ligaseite (#2363)."""
    line = _match_line(match, names)
    return f"{line} · {CLARIFICATION}" if in_clarification(match) else line


def _match_line(match: dict, names: dict[str, str]) -> str:
    slots = sorted(match.get("slots") or [], key=lambda slot: _safe_int(slot.get("position"), 999))
    results = {row.get("registration_id"): row for row in match.get("results") or []}

    def name_of(slot):
        if not slot:
            return "offen"
        source = slot.get("source") or {}
        if not slot.get("registration_id"):
            return "Freilos" if source.get("type") == "bye" else "offen"
        return names.get(slot.get("registration_id")) or "Teilnehmer"

    a = slots[0] if slots else None
    b = slots[1] if len(slots) > 1 else None
    name_a, name_b = name_of(a), name_of(b)
    status = str(match.get("status") or "").lower()
    if status in DONE:
        result_a = results.get((a or {}).get("registration_id"))
        result_b = results.get((b or {}).get("registration_id"))
        winner_a = bool(result_a and result_a.get("outcome") == "winner")
        winner_b = bool(result_b and result_b.get("outcome") == "winner")
        left = f"**{name_a}**" if winner_a else name_a
        right = f"**{name_b}**" if winner_b else name_b
        score_a, score_b = _score(result_a), _score(result_b)
        if status == "forfeit":
            return f"{left} – {right} (kampflos)"
        if score_a is not None or score_b is not None:
            return f"{left} {score_a if score_a is not None else '–'} : {score_b if score_b is not None else '–'} {right}"
        return f"{left} – {right}"
    when = _dt(match.get("scheduled_at"))
    if in_clarification(match):
        return f"{name_a} – {name_b}"
    tail = " · live" if status in LIVE else (f" · {format_moment(when)}" if when else "")
    return f"{name_a} – {name_b}{tail}"


def _stage_of(match: dict, stages_by_id: dict[str, dict]) -> dict:
    return stages_by_id.get(match.get("stage_id")) or {}


def bracket_fields(matches: list[dict], stages: list[dict], registrations: list[dict], names: dict[str, str], *,
                   tournament: dict | None = None) -> list[dict]:
    """Runden als Felder: die aktuelle und die nächste Runde je Abschnitt vollständig, der Rest als Zeile. Die Tabelle
    rechnet mit den Punkten des Turniers (``scoring_rules``, Liga) - dieselbe wie auf der Website."""
    from services.competition_standings import round_robin_standings, stage_standings, swiss_standings, table_rules

    rules = table_rules(tournament)
    # Nachmeldung (#2422): „nachgemeldet ab Woche 3“ wie in der Ligatabelle - erklärt die kleinere Spielzahl.
    late = {row.get("id"): row.get("late_entry") for row in registrations or [] if row.get("late_entry")}

    stages_by_id = {stage.get("id"): stage for stage in stages if stage.get("id")}
    fields: list[dict] = []
    # Tabellenphasen: Top 8.
    table_stage_ids = {stage_id for stage_id, stage in stages_by_id.items() if str(stage.get("stage_type") or "") in TABLE_STAGE_TYPES}
    for stage_id in table_stage_ids:
        stage = stages_by_id[stage_id]
        stage_matches = [match for match in matches if match.get("stage_id") == stage_id]
        kind = str(stage.get("stage_type") or "")
        rows = swiss_standings(stage_matches, registrations, tournament) if kind == "swiss" else round_robin_standings(stage_matches, registrations, rules, tournament=tournament) if kind in ("round_robin_groups", "round_robin", "league") else stage_standings(stage_matches, registrations)
        lines = []
        for index, row in enumerate(rows[:TOP_TABLE], start=1):
            points = row.get("points", 0)
            wins = row.get("won", row.get("wins", 0))
            # Angefochtene Ergebnisse (#2363): wie die Zeile der Ligatabelle „1 Spiel in Klärung“ - ohne steht die Zeile wie bisher.
            notes = [text for text in (late_entry_note(late.get(row.get("registration_id"))), clarification_count(row.get("contested"))) if text]
            lines.append(f"{index}. {row.get('display_name') or 'Teilnehmer'} · {points} Pkt · {wins} Siege" + "".join(f" · {note}" for note in notes))
        fields.append({"name": f"{stage.get('name') or 'Tabelle'} (Top {TOP_TABLE})"[:256], "value": ("\n".join(lines) or "Noch keine Partie gespielt.")[:FIELD_LIMIT], "inline": False})

    # Bracket-Phasen: je Abschnitt Runden.
    groups: dict[tuple, dict[int, list[dict]]] = {}
    for match in matches:
        if match.get("stage_id") in table_stage_ids or match.get("is_preview"):
            continue
        key = (_safe_int(_stage_of(match, stages_by_id).get("number"), _safe_int(match.get("stage_number"))), str(match.get("section") or "main").lower())
        groups.setdefault(key, {}).setdefault(_safe_int(match.get("round"), 1), []).append(match)
    for (stage_number, section), rounds in sorted(groups.items()):
        numbers = sorted(rounds)
        open_rounds = [number for number in numbers if any(str(m.get("status") or "").lower() not in DONE for m in rounds[number])]
        current = open_rounds[0] if open_rounds else numbers[-1]
        detailed = {current, current + 1}
        label = section_label(section)
        for number in numbers:
            round_matches = sorted(rounds[number], key=lambda m: _safe_int(m.get("order"), 0))
            title = " · ".join(part for part in (label, round_label(round_matches[0])) if part)
            done = sum(1 for m in round_matches if str(m.get("status") or "").lower() in DONE)
            if number in detailed:
                value = "\n".join(match_line(m, names) for m in round_matches)
            elif number < current:
                value = f"{done} von {len(round_matches)} Partien gespielt"
            else:
                value = f"{len(round_matches)} Partien, noch offen"
            fields.append({"name": title[:256], "value": (value or "–")[:FIELD_LIMIT], "inline": False})
    # Grenzen: höchstens MAX_FIELDS Felder und TOTAL_LIMIT Zeichen - Tabellen und die aktuellen Runden zuerst.
    total = 0
    kept: list[dict] = []
    for field in fields:
        size = len(field["name"]) + len(field["value"])
        if len(kept) >= MAX_FIELDS or total + size > TOTAL_LIMIT:
            break
        kept.append(field)
        total += size
    return kept


def podium_lines(matches: list[dict], registrations: list[dict]) -> list[str]:
    from services.competition_standings import elimination_standings

    rows = elimination_standings(matches, registrations)
    medals = ["🥇", "🥈", "🥉"]
    return [f"{medals[index]} {row.get('display_name') or 'Teilnehmer'}" for index, row in enumerate(rows[:3])]


def bracket_embed(tournament: dict, matches: list[dict], stages: list[dict], registrations: list[dict], origin: str,
                  now: datetime | None = None, *, final: bool = False) -> dict:
    """Die ganze Einbettung - reine Rechnung, damit der Test sie ohne Discord prüft."""
    names = {}
    for registration in registrations:
        if registration.get("id"):
            names[registration["id"]] = registration.get("display_name") or registration.get("ingame_name") or (registration.get("user") or {}).get("display_name") or "Teilnehmer"
    title = f"🏆 {tournament.get('title') or 'Turnier'} – {'Endstand' if final else 'Bracket'}"
    slug = tournament.get("slug") or tournament.get("id")
    link = f"{origin}/tournaments/{slug}/bracket"
    done = sum(1 for m in matches if str(m.get("status") or "").lower() in DONE)
    if final:
        lines = podium_lines(matches, registrations) or ["Kein Ergebnis eingetragen."]
        lines.append(f"\n{done} Partien gespielt. Alle Ergebnisse: {link}")
    else:
        lines = [f"{done} von {len(matches)} Partien gespielt – Bracket ansehen: {link}"] if matches else [f"Noch keine Partien – Bracket ansehen: {link}"]
    stamp = format_moment(now or now_utc(), now=now)
    return {"title": title[:256], "description": "\n".join(lines)[:4000], "color": 0xFFD700 if final else BRAND_INT, "url": link,
            "fields": bracket_fields(matches, stages, registrations, names, tournament=tournament), "image_url": None,
            "footer": f"{'Endstand' if final else 'Stand'}: {stamp}"}


def content_hash(embed: dict) -> str:
    body = {key: value for key, value in embed.items() if key != "footer"}
    return hashlib.sha1(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8"), usedforsecurity=False).hexdigest()


def mark_clarification(matches: list[dict], sources: list[dict]) -> list[dict]:
    """Maps in Klärung (D.5, #2363): Die Quelle ist dieselbe wie auf der Ligaseite (``positions_in_clarification`` aus den
    Vorfällen am Spiel). Gesetzt nur, wo es so ist - alle anderen Partien bleiben wie bisher."""
    from services.league_incident_rules import positions_in_clarification

    clarifying = {source.get("id") for source in sources if source.get("incidents") and positions_in_clarification(source)}
    for match in matches:
        if match.get("id") in clarifying:
            match["in_clarification"] = True
    return matches


async def _load(db, tournament: dict) -> tuple[list[dict], list[dict], list[dict], str]:
    from services.competition_read import load_competition_read_model
    from services.competition_snapshot import adapt_stage_matches
    from services.platform_links import frontend_url

    read_model = await load_competition_read_model(db, tournament["id"])
    matches = mark_clarification(adapt_stage_matches(read_model.stage_matches), read_model.stage_matches)
    registrations = await db.tournament_registrations.find({"tournament_id": tournament["id"]}, {"_id": 0, "id": 1, "display_name": 1, "ingame_name": 1, "user_id": 1}).to_list(REGISTRATION_LIMIT)
    origin = (frontend_url() or "https://lionsquad.at").rstrip("/")
    return read_model.stages, matches, registrations, origin


async def build(db, tournament: dict, now: datetime | None = None, *, final: bool = False) -> dict:
    stages, matches, registrations, origin = await _load(db, tournament)
    return bracket_embed(tournament, matches, stages, registrations, origin, now, final=final)


async def build_with_image(db, tournament: dict, now: datetime | None = None, *, final: bool = False) -> tuple[dict, bytes | None]:
    """Einbettung und Bild (#575) aus denselben Daten. Gibt es ein Bild, steht seine Prüfsumme im Inhalt - so kommt ein
    neues Bild auch, wenn sich nur eine frühere Runde ändert. Scheitert die Zeichnung, bleibt es bei der Einbettung."""
    from services import bracket_image

    stages, matches, registrations, origin = await _load(db, tournament)
    raw = bracket_embed(tournament, matches, stages, registrations, origin, now, final=final)
    try:
        image = bracket_image.render(tournament, matches, stages, registrations, final=final, now=now)
    except Exception as exc:  # noqa: BLE001 - ohne Bild geht die Einbettung trotzdem hinaus
        logger.warning("[discord-bracket] %s: Bild nicht gezeichnet: %s", tournament.get("id"), type(exc).__name__)
        image = None
    if image:
        raw["image_signature"] = bracket_image.signature(bracket_image.bracket_sections(matches, stages))
    return raw, image


async def _lanes(db, cfg: dict, tournament: dict, members: bool) -> tuple[list[dict], dict | None]:
    """Wo das Bracket steht (#628): Mitglieder-Turniere im Mitglieder-Thread (#910); sonst nach der Regel von „Turnier:
    jetzt live“ - auf dem Spielserver im Turnier-Thread dort, am Hauptserver nur bei „beide voll“ (sonst steht dort der
    Querverweis); ohne Spielserver am Hauptserver wie bisher. Zweiter Wert: der Hauptserver als Rückfall, wenn der
    Spielserver das Bracket nicht annimmt."""
    from discord_service import resolve_target
    from services import discord_routing
    from services.discord_threads import FIELD as THREAD_FIELD, GUILD_FIELD as THREAD_GUILD_FIELD, MEMBERS_FIELD, thread_of

    if members:
        channel = resolve_target(cfg, "members")["channel_id"]
        return [{"key": "members", "guild_id": None, "field": FIELD, "thread_field": MEMBERS_FIELD, "channel": channel,
                 "thread_id": thread_of(tournament, channel, members=True), "members": True}], None
    channel = resolve_target(cfg, "events")["channel_id"]
    main = {"key": "main", "guild_id": None, "field": FIELD, "thread_field": THREAD_FIELD, "channel": channel,
            "thread_id": thread_of(tournament, channel)}
    plan = await discord_routing.plan(db, cfg, ROUTE_KEY, tournament, "events")
    if not plan["game"]:
        return [main], None
    row = plan["game"]
    guild_id = str(row["guild_id"])
    game_channel = resolve_target(cfg, "events", row)["channel_id"]
    game = {"key": guild_id, "guild_id": guild_id, "field": f"{GUILD_FIELD}.{guild_id}", "thread_field": f"{THREAD_GUILD_FIELD}.{guild_id}",
            "channel": game_channel, "thread_id": thread_of(tournament, game_channel, guild_id)}
    return ([game, main], None) if plan["main"] == "full" else ([game], main)


async def refresh(db, tournament_id: str, *, force: bool = False, final: bool | None = None, revise: bool = False,
                  now: datetime | None = None) -> dict:
    """Die Bracket-Nachricht eines Turniers aktuell halten - posten, pinnen, bearbeiten; nach dem Ende einmal „Endstand“.
    Je Bahn (#628): Spielserver, Hauptserver, Mitglieder-Thread - jede mit eigenem Stand und eigener Bremse. Das
    Ergebnis ist das der ersten Bahn, dazu ``lanes`` mit allen. ``revise`` (#2375): Ein stehender Endstand wird bearbeitet,
    wenn sich sein Inhalt geändert hat (Verfahren, Vorfall) - an seinem Platz, ohne neue Nachricht."""
    from discord_service import REASON_TEXTS, _get_discord_config, build_embed, resolve_buttons
    from services import discord_routing
    from services.discord_threads import members_only

    current = now or now_utc()
    started = version(tournament_id)
    tournament = await db.tournaments.find_one({"id": tournament_id}, {"_id": 0})
    if not tournament:
        forget(tournament_id, since=started)
        return {"ok": False, "reason": "unknown_tournament"}
    if final is None:
        final = str(tournament.get("status") or "") in FINAL_STATUSES
    if tournament.get("discord_skip"):
        forget(tournament_id, since=started)
        return {"ok": False, "reason": "author_opt_out"}
    members = members_only(tournament)
    if not members and (tournament.get("is_public") is False or (tournament.get("visibility") or "public") != "public"):
        forget(tournament_id, since=started)
        return {"ok": False, "reason": "private_visibility"}
    cfg = await _get_discord_config()
    if not cfg["master"]:
        return {"ok": False, "reason": "disabled", "error": REASON_TEXTS["disabled"]}
    if not cfg["bot"]["enabled"]:
        return {"ok": False, "reason": "bot_off", "error": REASON_TEXTS["bot_off"]}
    lanes, fallback = await _lanes(db, cfg, tournament, members)
    content: dict = {}

    async def message():
        # Einmal bauen, für alle Bahnen gleich - und nur, wenn eine Bahn ihn wirklich braucht.
        if not content:
            from services import bracket_image

            raw, image = await build_with_image(db, tournament, current, final=bool(final))
            embed = await build_embed(raw["title"], raw["description"], color=raw["color"], url=raw["url"], fields=raw["fields"], footer=raw["footer"])
            if image:
                # Das Bild (#575) hängt an der Nachricht; die Einbettung zeigt es groß unter dem Text.
                embed["image"] = {"url": f"attachment://{bracket_image.FILENAME}"}
            content.update(raw=raw, digest=content_hash(raw), embed=embed, files=[(bracket_image.FILENAME, image)] if image else None,
                           buttons=await resolve_buttons([{"label": "Bracket ansehen", "url": raw["url"]}]))  # #573
        return content

    results: dict[str, dict] = {}
    for lane in lanes:
        results[lane["key"]] = await _refresh_lane(db, tournament, lane, message, force=force, final=bool(final), revise=revise, current=current)
    first = results[lanes[0]["key"]]
    # Ein stehender Endstand, der nur nachgezogen werden sollte (#2375), bekommt keinen zweiten am Hauptserver.
    if fallback and not first.get("ok") and not first.get("revising") and first.get("reason") in discord_routing.FALLBACK_REASONS + (
            "channel_missing", "unknown_channel"):
        # Der Spielserver nimmt das Bracket nicht an: voll am Hauptserver statt nirgends.
        results[fallback["key"]] = await _refresh_lane(db, tournament, fallback, message, force=force, final=bool(final), revise=revise,
                                                     current=current)
    if any(result.get("reason") == "throttled" for result in results.values()):
        _dirty[tournament_id] = bool(_dirty.get(tournament_id)) or bool(final)
    elif all(result.get("ok") or result.get("reason") in ("final",) or (result.get("revising") and not result.get("retry"))
             for result in results.values()):
        # Ein gescheitertes Nachziehen eines Endstands ist notiert und wird nicht jede Minute wiederholt (#2375) - ein
        # vorübergehender Fehler (``retry``) bleibt vorgemerkt, bis seine Versuche aufgebraucht sind (#2494).
        forget(tournament_id, since=started)
    return {**first, "lanes": results}


async def _refresh_lane(db, tournament: dict, lane: dict, message, *, force: bool, final: bool, current: datetime,
                        revise: bool = False) -> dict:
    """Eine Bahn: posten, pinnen, bearbeiten - der Endstand als letzte Nachricht im Thread (#572). ``revise``: ein stehender
    Endstand mit geändertem Inhalt wird an seinem Platz bearbeitet (#2375)."""
    from discord_service import REASON_TEXTS
    from services.discord_runtime import bot

    tournament_id = tournament["id"]
    field, thread_id = lane["field"], lane["thread_id"]
    state = _state_at(tournament, field)
    if lane.get("members") and str(state.get("channel_id") or "") not in ("", thread_id, str(lane["channel"] or "")):
        # War das Turnier vorher öffentlich: die Bracket-Nachricht beginnt im Mitglieder-Thread neu - die Fassung für
        # Mitglieder landet nie in der alten, öffentlichen Nachricht (#910).
        state = {}
    revising_final = revise and final and bool(state.get("final")) and bool(state.get("message_id"))
    if state.get("final") and not force and not revising_final:
        return {"ok": False, "reason": "final", "message_id": state.get("message_id")}
    channel_id = str(state.get("channel_id") or thread_id or lane["channel"] or "")
    in_thread = bool(thread_id) and channel_id == thread_id
    if not channel_id:
        return {"ok": False, "reason": "channel_missing", "error": REASON_TEXTS["channel_missing"]}
    last = _dt(state.get("updated_at"))
    if last and current - last < timedelta(seconds=MIN_EDIT_SECONDS) and not (final and not state.get("final")):
        return {"ok": False, "reason": "throttled"}
    built = await message()
    digest, embed, buttons = built["digest"], built["embed"], built["buttons"]
    attach = {"files": built["files"]} if built.get("files") else {}
    if state.get("message_id") and state.get("hash") == digest and not force and (not final or revising_final):
        return {"ok": True, "reason": "unchanged", "message_id": state.get("message_id")}
    message_id = str(state.get("message_id") or "")
    # Endstand als letzte Nachricht im Thread (#572): steht etwas darunter, kommt er neu ans Ende.
    replaced = ""
    if final and not revising_final and in_thread and message_id and str(_state_at(tournament, lane["thread_field"]).get("last_message_id") or "") != message_id:
        replaced, message_id = message_id, ""
    action = "edited"
    result: dict = {"ok": False, "reason": "error"}
    try:
        if message_id:
            result = await bot.edit_embed(channel_id, message_id, embed, buttons=buttons, **attach)
            if not result.get("ok") and result.get("reason") == "unknown_message" and not revising_final:
                # Beim Nachziehen eines Endstands nicht (#2375): Wer ihn im Discord gelöscht hat, bekommt ihn nicht neu.
                message_id = ""
        if not message_id:
            action = "posted"
            result = await bot.send_embed(channel_id, embed, buttons=buttons, **attach)
            if result.get("ok"):
                pinned = await bot.pin_message(channel_id, str(result.get("message_id")))
                result["pinned"] = bool(pinned.get("ok"))
                if replaced:
                    await bot.delete_message(channel_id, replaced)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[discord-bracket] %s: %s", tournament_id, type(exc).__name__)
        result = {"ok": False, "reason": "error", "error": type(exc).__name__}
    stamp = current.isoformat()
    if result.get("ok"):
        patch = {"channel_id": channel_id, "message_id": str(result.get("message_id") or message_id), "hash": digest, "updated_at": stamp,
                 "error": None, "final": bool(final), "last_action": action}
        if action == "posted":
            patch["posted_at"] = stamp
        # Geklappt: der Zähler der Fehlversuche beim Nachziehen (#2494) fällt weg.
        updates = {field: {key: value for key, value in {**state, **patch}.items() if key != "revise_failures"}}
        if in_thread and action == "posted":
            updates[f"{lane['thread_field']}.last_message_id"] = patch["message_id"]
            updates[f"{lane['thread_field']}.last_message_at"] = stamp
        await db.tournaments.update_one({"id": tournament_id}, {"$set": updates})
        return {"ok": True, "reason": action, "message_id": patch["message_id"], "final": bool(final), "pinned": result.get("pinned"),
                "moved": bool(replaced)}
    error = result.get("error") or REASON_TEXTS.get(result.get("reason") or "", "") or str(result.get("reason") or "error")
    if revising_final:
        # Nachziehen gescheitert (#2375): Der Endstand mit Nachricht bleibt - kein Neu-Post, kein Rückfall. Ein vorübergehender
        # Fehler (#2494) bleibt vorgemerkt, bis ``REVISE_ATTEMPTS`` Läufe gescheitert sind; ein bleibender wird einmal notiert.
        failures = _safe_int(state.get("revise_failures"), 0) + 1
        if transient(result) and failures < REVISE_ATTEMPTS:
            await db.tournaments.update_one({"id": tournament_id}, {"$set": {f"{field}.error": error, f"{field}.revise_failures": failures}})
            return {"ok": False, "reason": result.get("reason") or "error", "error": error, "revising": True, "retry": True}
        logger.info("[discord-bracket] %s: Endstand nicht nachgezogen (%s)", log_safe(tournament_id), log_safe(result.get("reason")))
        await db.tournaments.update_one({"id": tournament_id}, {"$set": {f"{field}.error": error}, "$unset": {f"{field}.revise_failures": ""}})
        return {"ok": False, "reason": result.get("reason") or "error", "error": error, "revising": True}
    if result.get("reason") == "unknown_channel" and state.get("channel_id"):
        # Kanal oder Thread gelöscht: beim nächsten Mal neu - im heutigen Thread oder Kanal.
        await db.tournaments.update_one({"id": tournament_id}, {"$set": {field: {"error": error}}})
    else:
        await db.tournaments.update_one({"id": tournament_id}, {"$set": {f"{field}.error": error}})
    return {"ok": False, "reason": result.get("reason") or "error", "error": error}


async def sweep(db, *, full: bool = False) -> dict:
    """Job: die vorgemerkten Turniere; alle zehn Minuten jedes laufende Turnier (und Beendete ein letztes Mal - auch die,
    deren Bracket nur auf einem Spielserver steht, #628)."""
    outcome = {"checked": 0, "edited": 0, "posted": 0, "errors": 0, "throttled": 0}
    if full:
        live = await db.tournaments.find({"status": "live", "is_public": {"$ne": False}}, {"_id": 0, "id": 1}).to_list(200)
        unfinished = [{f"{FIELD}.message_id": {"$exists": True}, f"{FIELD}.final": {"$ne": True}}, {GUILD_FIELD: {"$exists": True}}]
        ended = await db.tournaments.find({"status": {"$in": list(FINAL_STATUSES)}, "$or": unfinished}, {"_id": 0, "id": 1, FIELD: 1, GUILD_FIELD: 1}).to_list(200)
        targets = {row["id"]: False for row in live}
        targets.update({row["id"]: True for row in ended if _open_lanes(row)})
    else:
        targets = dict(_dirty)
    for tournament_id, final in targets.items():
        outcome["checked"] += 1
        result = await refresh(db, tournament_id, final=True if final else None, force=full and not final,
                               revise=revising(tournament_id))
        if result.get("ok") and result.get("reason") in ("edited", "posted"):
            outcome[result["reason"]] += 1
        elif result.get("reason") == "throttled":
            outcome["throttled"] += 1
        elif not result.get("ok") and result.get("reason") not in ("unchanged", "final", "private_visibility", "author_opt_out", "unknown_tournament"):
            outcome["errors"] += 1
    return outcome


def _open_lanes(row: dict) -> bool:
    """Steht irgendwo noch ein Bracket, das noch nicht „Endstand“ ist?"""
    states = [row.get(FIELD) or {}] + list((row.get(GUILD_FIELD) or {}).values())
    return any(state.get("message_id") and not state.get("final") for state in states if isinstance(state, dict))
