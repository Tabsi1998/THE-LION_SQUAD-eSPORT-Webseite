"""Ergebnis als Bild teilen (#1194): Platz, Turnier, Datum und dein Weg - hoch für WhatsApp-Status und
Instagram-Story (1080×1920), breit als Link-Vorschau (1200×630). Gezeichnet mit dem gemeinsamen Bild-Baustein.

Geteilt wird nur, was öffentlich ist: das Profil der Person ist öffentlich, das Turnier ist öffentlich und hat
Ergebnisse. Bei Teams steht der Teamname drauf (jedes Mitglied kann teilen), bei Durchgängen die Plätze je Runde.
Gegner stehen nicht auf dem Bild - nur Runde und Ergebnis. Ein angefochtenes Ergebnis (Liga, E.2) steht „in Klärung“
da wie auf der Ligaseite (#2363): im Hochformat eine Zeile in Warnfarbe unter dem Schritt, breit am Schildchen. Wird es
eng, haben angefochtene Schritte Vorrang beim Platz; passt auch das nicht, sagt ein Sammelhinweis „… in Klärung“, dass
ein verdeckter Schritt angefochten ist (#2375). Der Zwischenspeicher (``share_image_cache``) zeichnet neu, sobald sich der
Stand ändert - er steht in den Daten des Bildes.

Die Seite zum Teilen ist /tournaments/<turnier>/ergebnis/<benutzername>; Discord, WhatsApp & Co. bekommen dort das
breite Bild als Vorschau (seo_render_routes).
"""
from __future__ import annotations

from services.club_name import CLUB_NAME
from PIL import ImageDraw

from services import share_image
from services.bracket_common import CLARIFICATION, WARN_RGB
from services.profile_references import (
    REFERENCE_REGISTRATION_STATUSES,
    RESULT_TOURNAMENT_STATUSES,
    _team_ids_for_user,
    _tournament_rank_for_user,
    _visible_tournament,
)
from services.team_history import team_by_id
from services.tournament_path import chip_text, clarification_note, path_kind, tournament_path

WARN = (*WARN_RGB, 255)
CLARIFICATION_ROW = 40
STEP_ROW = 92
MAX_CHIPS = 8
CHIP_GAP = 10
CHIP_LINE = 52


async def _tournament(db, ref: str) -> dict | None:
    return await db.tournaments.find_one({"$or": [{"id": ref}, {"slug": ref}]}, {"_id": 0})


async def own_registrations(db, tournament: dict, user: dict) -> tuple[list[dict], dict | None]:
    """Die Anmeldungen dieser Person: einzeln oder über ihr Team - beim Team darf jedes Mitglied teilen,
    auch wer an dem Tag nicht in der Aufstellung stand (es ist das Ergebnis des Teams)."""
    team_ids = await _team_ids_for_user(user["id"])
    query = {"tournament_id": tournament["id"], "status": {"$in": sorted(REFERENCE_REGISTRATION_STATUSES)},
             "$or": [{"user_id": user["id"], "team_id": {"$in": [None, ""]}}, *([{"team_id": {"$in": team_ids}}] if team_ids else [])]}
    regs = await db.tournament_registrations.find(query, {"_id": 0}).to_list(20)
    team = None
    for reg in regs:
        if reg.get("team_id") and not team:
            team = await team_by_id(db, reg["team_id"], {"_id": 0, "id": 1, "name": 1, "tag": 1, "is_public": 1})
    return regs, team


async def share_payload(db, tournament_ref: str, username: str) -> dict | None:
    """Das Ergebnis als Daten - None, wenn es das nicht gibt oder es nicht öffentlich geteilt werden darf."""
    # Ein geteilter Link mit einem in den letzten 90 Tagen geänderten Namen führt weiter (#2700).
    from services.usernames import username_owner_id

    owner_id = await username_owner_id(db, username)
    user = await db.users.find_one({"id": owner_id}, {"_id": 0, "id": 1, "username": 1, "display_name": 1, "avatar_url": 1,
                                                      "privacy_public_profile": 1, "is_active": 1, "is_banned": 1}) if owner_id else None
    if not user or not user.get("privacy_public_profile") or user.get("is_active") is False or user.get("is_banned"):
        return None
    tournament = await _tournament(db, tournament_ref)
    if not tournament or tournament.get("status") not in RESULT_TOURNAMENT_STATUSES or not await _visible_tournament(tournament):
        return None
    regs, team = await own_registrations(db, tournament, user)
    if not regs:
        return None
    if team and team.get("is_public") is False:
        team = {**team, "name": None}
    rank, participant_count = await _tournament_rank_for_user(tournament["id"], user["id"], await _team_ids_for_user(user["id"]))
    steps = await tournament_path(db, tournament, {reg["id"] for reg in regs}, public=True)
    event = await db.events.find_one({"id": tournament.get("event_id")}, {"_id": 0, "name": 1}) if tournament.get("event_id") else None
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "club_name": 1, "domain": 1}) or {}
    slug = tournament.get("slug") or tournament["id"]
    team_mode = (tournament.get("team_mode") or "solo") != "solo"
    return {
        "tournament": {"id": tournament["id"], "slug": slug, "title": tournament.get("title") or "Turnier", "game_name": tournament.get("game_name")},
        "event_name": (event or {}).get("name"),
        "date": share_image.date_label(tournament.get("start_date"), vienna=True),
        "user": {"username": user["username"], "display_name": user.get("display_name") or user["username"]},
        "team_name": (team or {}).get("name"),
        "rank": rank,
        "participant_count": participant_count,
        "participant_word": "Teams" if team_mode else "Spieler",
        "kind": path_kind(steps),
        "steps": [{"label": step["label"], "result": step["result"], "outcome": step["outcome"], "kind": step["kind"],
                   **({"contested": step["contested"]} if step.get("contested") else {})} for step in steps],
        "chips": [chip_text(step) for step in steps][:MAX_CHIPS],
        "club_name": branding.get("club_name") or CLUB_NAME,
        "domain": str(branding.get("domain") or "lionsquad.at").replace("https://", "").replace("http://", "").strip("/"),
        "path": f"/tournaments/{slug}/ergebnis/{user['username']}",
        "image_paths": {
            "story": f"/api/share/result/{slug}/{user['username']}/story.png",
            "wide": f"/api/share/result/{slug}/{user['username']}/wide.png",
        },
    }


def headline(payload: dict) -> str:
    """„Platz 2 im FC 26 Cup“ - ohne Platz „Dabei beim …“."""
    title = payload["tournament"]["title"]
    return f"Platz {payload['rank']} im {title}" if payload.get("rank") else f"Dabei beim {title}"


def share_text(payload: dict) -> str:
    who = payload.get("team_name") or "Ich"
    verb = "hat" if payload.get("team_name") else "habe"
    if payload.get("rank"):
        return f"{who} {verb} Platz {payload['rank']} im {payload['tournament']['title']} geholt – bei {payload['club_name']}."
    return f"{who} {verb} beim {payload['tournament']['title']} mitgespielt – bei {payload['club_name']}."


def _step_colors(step: dict, accent: tuple) -> tuple[tuple, tuple]:
    """Sieg in Cyan, Unentschieden und Platzierung weiß, Niederlage grau - Farbe für Strich und Ergebnis."""
    outcome = step.get("outcome")
    if outcome == "win":
        return accent, accent
    if outcome == "loss":
        return (110, 116, 124, 255), (170, 176, 184, 255)
    return (220, 224, 230, 255), (255, 255, 255, 255)


def _rank_color(rank) -> tuple:
    return share_image.hex_color(share_image.RANK_COLORS.get(int(rank or 0), "#FFFFFF"))


def _row_cost(step: dict) -> int:
    return STEP_ROW + (CLARIFICATION_ROW if clarification_note(step) else 0)


def story_rows(rows: list[dict], room: int) -> dict:
    """Welche Schritte ins Hochformat passen (Daten vor dem Zeichnen). Alle, wenn genug Platz ist - sonst eine Zeile für den
    Hinweis „+ 2 frühere Runden“ und davor zuerst die angefochtenen Schritte (#2375, die jüngsten zuerst), dann die letzten
    Runden am Stück. Ein Schritt braucht 92 Punkte, mit „in Klärung“ darunter mehr (#2363).

    ``shown`` die Schritte in ihrer Reihenfolge, ``hidden`` wie viele fehlen, ``hidden_contested`` wie viele davon angefochten
    sind (dann sagt es der Hinweis), ``earlier`` ob alle fehlenden vor dem ersten gezeigten liegen."""
    room = max(room, STEP_ROW)
    if sum(_row_cost(step) for step in rows) <= room:
        return {"shown": list(rows), "hidden": 0, "hidden_contested": 0, "earlier": True}
    budget, kept = room - STEP_ROW, set()
    for index in reversed(range(len(rows))):
        if clarification_note(rows[index]) and _row_cost(rows[index]) <= budget:
            budget -= _row_cost(rows[index])
            kept.add(index)
    for index in reversed(range(len(rows))):
        if index in kept or clarification_note(rows[index]):
            continue
        if _row_cost(rows[index]) > budget:
            break
        budget -= _row_cost(rows[index])
        kept.add(index)
    missing = [index for index in range(len(rows)) if index not in kept]
    return {"shown": [rows[index] for index in sorted(kept)], "hidden": len(missing),
            "hidden_contested": sum(1 for index in missing if clarification_note(rows[index])),
            "earlier": not kept or max(missing) < min(kept)}


def _rows_that_fit(rows: list[dict], room: int) -> list[dict]:
    return story_rows(rows, room)["shown"]


def hidden_hint(plan: dict) -> str:
    """„+ 2 frühere Runden“, mit verdecktem angefochtenen Schritt „+ 2 frühere Runden · 1 davon in Klärung“ (#2375)."""
    count = plan["hidden"]
    word = ("frühere" if plan["earlier"] else "weitere") + (" Runde" if count == 1 else " Runden")
    text = f"+ {count} {word}"
    if plan["hidden_contested"]:
        text += f" · {plan['hidden_contested']} davon {CLARIFICATION}"
    return text


def chip_entries(payload: dict) -> list[dict]:
    """Die Schildchen fürs Breitformat: die ersten acht Schritte - und ein angefochtener Schritt dahinter auch (#2375)."""
    steps = payload.get("steps") or []
    entries = [{"index": index, "text": text, "warn": index < len(steps) and bool(clarification_note(steps[index]))}
               for index, text in enumerate((payload.get("chips") or [])[:MAX_CHIPS])]
    first = len(entries)
    entries += [{"index": index, "text": chip_text(step), "warn": True}
                for index, step in enumerate(steps) if index >= first and clarification_note(step)]
    return entries


def _flow(widths: list[float], left: int, right: int, top: int, bottom: int) -> list[tuple[float, int]] | None:
    """Schildchen nebeneinander, bei Bedarf in die nächste Zeile; ``None``, wenn eins unter ``bottom`` rutscht."""
    x, y, spots = left, top, []
    for width in widths:
        if x + width > right:
            x, y = left, y + CHIP_LINE
        if y > bottom:
            return None
        spots.append((x, y))
        x += width + CHIP_GAP
    return spots


def wide_chips(entries: list[dict], measure, left: int, right: int, top: int, bottom: int) -> list[dict]:
    """Welche Schildchen ins Breitformat passen und wohin (Daten vor dem Zeichnen). Alle, wenn sie passen - sonst fallen
    zuerst die hinteren ohne Verfahren weg, angefochtene haben Vorrang (#2375). Passt auch ein angefochtenes nicht mehr, weicht
    das älteste - wie im Hochformat bleiben die jüngsten - und am Ende steht der Sammelhinweis „+ 1 weitere in Klärung“.
    ``measure`` gibt die Breite eines Schildchens."""
    chosen, dropped_warn = list(entries), 0
    while True:
        items = chosen + ([{"index": None, "text": f"+ {dropped_warn} weitere {CLARIFICATION}", "warn": True, "hint": True}] if dropped_warn else [])
        spots = _flow([measure(item["text"]) for item in items], left, right, top, bottom)
        if spots is not None or not chosen:
            break
        plain = [position for position, item in enumerate(chosen) if not item["warn"]]
        drop = plain[-1] if plain else 0
        dropped_warn += 0 if plain else 1
        chosen.pop(drop)
    if spots is None:
        return []
    return [{**item, "x": x, "y": y} for item, (x, y) in zip(items, spots)]


def render(payload: dict, fmt: str = "story") -> bytes:
    """Das Bild im Vereinslook: oben der Verein, groß der Platz, darunter Turnier, Datum, Person oder Team und der Weg."""
    size = share_image.STORY if fmt == "story" else share_image.WIDE
    accent = share_image.hex_color(share_image.CYAN)
    image = share_image.canvas(size, accent)
    draw = ImageDraw.Draw(image)
    share_image.frame(draw, size, accent)
    width, height = size
    rank = payload.get("rank")
    rank_color = _rank_color(rank)
    title_line = headline(payload)
    sub = " · ".join(part for part in (payload.get("event_name"), payload.get("date")) if part)
    person = payload.get("team_name") or payload["user"]["display_name"]
    shared_by = f"geteilt von {payload['user']['display_name']}" if payload.get("team_name") else ""
    count = f"{payload['participant_count']} {payload['participant_word']}".upper() if payload.get("participant_count") else ""

    if fmt == "story":
        left, right = 96, width - 96
        draw.text((left, 150), f"{payload['club_name']} · ESPORTS".upper(), font=share_image.font(34), fill=accent)
        big = f"{rank}." if rank else "Dabei"
        big_font = share_image.fit(draw, big, 380 if rank else 200, right - left, min_size=120)
        draw.text((left - 10, 230), big, font=big_font, fill=rank_color)
        y = 230 + draw.textbbox((0, 0), big, font=big_font)[3] + 40
        for line in share_image.wrap(draw, title_line, share_image.font(64), right - left, 3):
            draw.text((left, y), line, font=share_image.font(64), fill=(255, 255, 255, 255))
            y += 80
        if sub:
            draw.text((left, y + 10), sub, font=share_image.font(38, bold=False), fill=(255, 255, 255, 170))
            y += 80
        y += 40
        draw.ellipse((left, y, left + 110, y + 110), fill=share_image.blend(accent, 90), outline=accent, width=3)
        initials_font = share_image.font(40)
        mark = share_image.initials(person)
        box = draw.textbbox((0, 0), mark, font=initials_font)
        draw.text((left + 55 - (box[2] - box[0]) / 2 - box[0], y + 55 - (box[3] - box[1]) / 2 - box[1]), mark, font=initials_font, fill=(255, 255, 255, 255))
        name_font = share_image.fit(draw, person, 52, right - left - 140, min_size=30)
        draw.text((left + 140, y + 14), share_image.ellipsis(draw, person, name_font, right - left - 140), font=name_font, fill=(255, 255, 255, 240))
        if shared_by:
            draw.text((left + 140, y + 74), share_image.ellipsis(draw, shared_by, share_image.font(30, bold=False), right - left - 140), font=share_image.font(30, bold=False), fill=(255, 255, 255, 150))
        y += 190
        rows = payload.get("steps") or []
        if rows:
            draw.text((left, y), "UNSER WEG" if payload.get("team_name") else "MEIN WEG", font=share_image.font(30), fill=(255, 255, 255, 140))
            y += 56
            plan = story_rows(rows, height - 260 - y)
            if plan["hidden"]:
                # Zu viele Runden: die angefochtenen und die letzten zählen (Finale, Halbfinale …), davor ein Hinweis - in
                # Warnfarbe, wenn ein verdeckter Schritt angefochten ist (#2375).
                draw.text((left, y + 18), hidden_hint(plan), font=share_image.font(30, bold=False),
                          fill=WARN if plan["hidden_contested"] else (255, 255, 255, 130))
                y += STEP_ROW
                rows = plan["shown"]
            row_font = share_image.font(38)
            for step in rows:
                mark, value_color = _step_colors(step, accent)
                share_image.row(draw, left, y, right - left, step.get("label") or "", step.get("result") or "", row_font, mark=mark, value_color=value_color)
                y += 92
                note = clarification_note(step)
                if note:
                    # Angefochten (#2363): unter dem Schritt, in Warnfarbe - das Ergebnis zählt vorläufig.
                    draw.text((left + 40, y - 12), f"{note} – zählt vorläufig", font=share_image.font(28, bold=False), fill=WARN)
                    y += CLARIFICATION_ROW
        foot_font = share_image.font(34)
        draw.text((left, height - 170), payload["domain"].upper(), font=foot_font, fill=accent)
        if count:
            draw.text((right - draw.textlength(count, font=foot_font), height - 170), count, font=foot_font, fill=accent)
        return share_image.png(image)

    # Breit: links der Platz, rechts Turnier, Datum, Person und Weg.
    draw.text((70, 64), f"{payload['club_name']} · ESPORTS".upper(), font=share_image.font(24), fill=accent)
    big = f"{rank}." if rank else "–"
    big_font = share_image.fit(draw, big, 260, 330, min_size=120)
    draw.text((60, 120), big, font=big_font, fill=rank_color)
    left, right = 420, width - 70
    y = 130
    for line in share_image.wrap(draw, title_line, share_image.font(50), right - left, 2):
        draw.text((left, y), line, font=share_image.font(50), fill=(255, 255, 255, 255))
        y += 62
    if sub:
        draw.text((left, y + 6), sub, font=share_image.font(28, bold=False), fill=(255, 255, 255, 160))
        y += 50
    name_font = share_image.font(34)
    draw.text((left, y + 16), share_image.ellipsis(draw, person, name_font, right - left), font=name_font, fill=(255, 255, 255, 235))
    y += 76
    chip_font = share_image.font(24)
    entries = [{**entry, "text": share_image.ellipsis(draw, entry["text"], chip_font, right - left - 20)} for entry in chip_entries(payload)]

    def measure(text: str) -> float:
        box = draw.textbbox((0, 0), text, font=chip_font)
        return box[2] - box[0] + 28

    for item in wide_chips(entries, measure, left, right, y, height - 140):
        share_image.chip(draw, item["x"], item["y"], item["text"], chip_font, color=WARN if item["warn"] else accent)
    foot_font = share_image.font(24)
    draw.text((70, height - 92), payload["domain"].upper(), font=foot_font, fill=(255, 255, 255, 160))
    if count:
        draw.text((right - draw.textlength(count, font=foot_font), height - 92), count, font=foot_font, fill=accent)
    return share_image.png(image)
