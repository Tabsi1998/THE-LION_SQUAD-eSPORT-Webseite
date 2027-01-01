"""Neue Turniere (#3298): „Anmeldung offen“ an alle, die das Spiel im Profil gewählt haben.

- **Wer:** Konten mit dem Spiel in ``followed_game_ids`` (nur IDs aus ``db.games``, siehe ``clean_followed_game_ids``). Wer kein
  Spiel wählt, bekommt nichts - die Wahl ist die Zustimmung, ein Newsletter-Haken braucht es nicht.
- **Wann:** beim Wechsel auf ``registration_open`` - von Hand, nach Zeitplan oder direkt beim Anlegen (``tournament_progress.
  status_changed``, für Fast Laps ``notify_f1_status``). Einmal je Turnier und Person (``dedupe_key``): Schließen und wieder
  öffnen schickt nichts doppelt.
- **Nicht:** an schon Angemeldete (auch Warteliste und ausstehend), bei Liga-Staffeln (die Liga hat eigene Meldungen), bei
  verborgenen Turnieren (``is_public`` aus) und bei „Nur Mitglieder“ bzw. „Nur intern“ an Konten, die das Turnier in der Liste
  nicht sehen (dieselbe Regel wie die Turnierliste, ``services.visibility.user_can_see``).
- **Nur im Moment des Wechsels:** Wird ein Turnier verborgen oder ohne Spiel geöffnet und erst danach öffentlich geschaltet
  bzw. mit einem Spiel versehen, kommt keine Meldung - eine Änderung am offenen Turnier soll niemanden nachträglich anschreiben.
- **Wege:** Glocke, App-Push und Browser unter dem Thema „Neue Turniere“, dazu die Mail „Turnier: Anmeldung offen“, wenn die
  Person Mails dafür zulässt. Keine Discord-Direktnachricht (``discord_dm.EXCLUDED_KINDS``).
"""
from __future__ import annotations

import logging

from services.log_safe import log_safe

logger = logging.getLogger("tls.tournament_openings")

KIND = "tournament_opening"
TOPIC = "tournament_openings"
FIELD = "followed_game_ids"
# Mehr Spiele hat der Katalog nicht sinnvoll - die Grenze hält nur übergroße Anfragen auf.
FOLLOW_LIMIT = 50
# Wer schon dabei ist oder es werden will, braucht den Hinweis nicht.
REGISTERED_STATUSES = ("pending", "approved", "checked_in", "waitlist")
OPEN = "registration_open"
# Obergrenze je Öffnung - wird sie erreicht, steht eine Warnung im Protokoll (bei der Vereinsgröße kaum zu erwarten).
MAX_FOLLOWERS = 20000


async def clean_followed_game_ids(db, wanted, current=None) -> list[str]:
    """Die gewählten Spiele zum Speichern: ohne Doppelte und Leeres, nur Spiele aus dem Katalog. Ein archiviertes Spiel darf
    nicht neu gewählt werden (``ValueError``) - ein schon gewähltes bleibt, damit kein anderes Speichern daran hängen bleibt
    (wie ``game_usage.chosen_is_archived``)."""
    from services import game_usage

    ids: list[str] = []
    for value in wanted or []:
        text = str(value or "").strip()
        if text and text not in ids:
            ids.append(text)
    if len(ids) > FOLLOW_LIMIT:
        raise ValueError(f"Höchstens {FOLLOW_LIMIT} Spiele.")
    if not ids:
        return []
    games = {game["id"]: game async for game in db.games.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "status": 1})}
    before = set(current or [])
    # Ein schon gespeichertes, inzwischen gelöschtes Spiel fällt still weg - sonst ließe sich die Auswahl nie mehr ändern
    # oder leeren, weil Web und App die tote Kennung bei jedem Speichern mitschicken.
    ids = [game_id for game_id in ids if game_id in games or game_id not in before]
    if any(game_id not in games for game_id in ids):
        raise ValueError("Dieses Spiel gibt es nicht (mehr) – bitte lade die Seite neu.")
    if any(game_usage.is_archived(games[game_id]) and game_id not in before for game_id in ids):
        raise ValueError(game_usage.ARCHIVED_DETAIL)
    return ids


def opening_message(item: dict, game_name: str, deadline: str) -> tuple[str, str]:
    """Titel und Text: „Anmeldung offen: FC 26 Cup“ - „EA FC 26 · bis Sa 23. Mai · 18:00“."""
    title = f"Anmeldung offen: {item.get('title') or 'Turnier'}"
    parts = [part for part in (game_name, f"bis {deadline}" if deadline else "") if part]
    body = " · ".join(parts) if parts else "Melde dich jetzt an."
    return title, body


async def _registered_user_ids(db, item: dict) -> set[str]:
    from services.match_audience import player_user_ids

    registrations = await db.tournament_registrations.find(
        {"tournament_id": item["id"], "status": {"$in": list(REGISTERED_STATUSES)}},
        {"_id": 0, "id": 1, "user_id": 1, "team_id": 1, "squad_id": 1},
    ).to_list(5000)
    return set(await player_user_ids(db, registrations)) if registrations else set()


async def notify_registration_open(db, item: dict, *, source: str = "tournament") -> int:
    """Schickt „Anmeldung offen“ für ein Turnier (``source="tournament"``) oder eine Fast Lap (``"f1"``). Rückgabe: Zahl der
    neuen Meldungen. Prüft selbst, ob das Turnier gerade offen ist - Aufrufer brauchen nur den Statuswechsel zu melden."""
    from services.date_text import format_moment
    from services.league_scope import is_league_staffel
    from services.notification_preferences import send_user_template
    from services.private_fields import private_projection
    from services.user_notifications import build_public_url, create_user_notification, send_collected_pushes
    from services.visibility import user_can_see

    if not item or item.get("status") != OPEN or not item.get("game_id"):
        return 0
    if is_league_staffel(item) or item.get("is_public") is False:
        return 0
    # Turnier nur auf Einladung oder mit Anmeldung aus: Die Seite zeigt keine offene Anmeldung und die Route lehnt ab -
    # wie bei den Check-in-Erinnerungen, den News-Karten und Discord schweigt dann auch dieser Hinweis. Fast Laps haben
    # eigene Schalter (die Meldung kommt dort auch ohne Online-Anmeldung) und bleiben davon unberührt.
    if source == "tournament" and (item.get("is_invite_only") or item.get("registration_enabled") is False):
        return 0
    followers = await db.users.find(
        {FIELD: item["game_id"], "is_active": {"$ne": False}, "is_banned": {"$ne": True}}, private_projection(),
    ).to_list(MAX_FOLLOWERS)
    if not followers:
        return 0
    if len(followers) >= MAX_FOLLOWERS:
        logger.warning("[turnier] „Anmeldung offen“ %s: mehr als %d Folgende, nur die ersten bekommen den Hinweis",
                       log_safe(item["id"]), MAX_FOLLOWERS)
    # Fast Laps haben keine Anmeldeliste wie Turniere (Warteschlange und Rundenzeiten entstehen erst im offenen Zustand),
    # deshalb nimmt dort niemand als „schon angemeldet“ aus.
    registered = await _registered_user_ids(db, item) if source == "tournament" else set()
    game = await db.games.find_one({"id": item["game_id"]}, {"_id": 0, "name": 1, "short_name": 1}) or {}
    game_name = str(game.get("name") or game.get("short_name") or "")
    deadline = format_moment(item.get("registration_open_until"))
    title, body = opening_message(item, game_name, deadline)
    path = f"/fastlap/{item.get('slug') or item['id']}" if source == "f1" else f"/tournaments/{item.get('slug') or item['id']}"
    absolute_url = await build_public_url(path)
    preferences_url = await build_public_url("/mein-bereich/benachrichtigungen")
    visibility = item.get("visibility") or "public"
    sent = 0
    batch: list[dict] = []
    for user in followers:
        if user["id"] in registered:
            continue
        if not await user_can_see(user, visibility, for_request=False):
            continue
        dedupe = f"opening:{source}:{item['id']}"
        try:
            if await create_user_notification(
                user["id"], title, body, url=path, kind=KIND, push_batch=batch,
                meta={"category": TOPIC, "dedupe_key": dedupe, "challenge_id" if source == "f1" else "tournament_id": item["id"],
                      "source": source, "game_id": item["game_id"]},
            ):
                sent += 1
        except Exception:  # noqa: BLE001 - eine Meldung hält das Öffnen nicht auf
            logger.warning("[turnier] „Anmeldung offen“ %s an %s nicht verschickt", log_safe(item["id"]), log_safe(user["id"]),
                           exc_info=True)
        try:
            await send_user_template(
                user, "tournament_opening", category=TOPIC, dedupe_key=f"{dedupe}:{user['id']}:mail",
                mail_meta={"kind": KIND, "challenge_id" if source == "f1" else "tournament_id": item["id"], "user_id": user["id"]},
                display_name=user.get("display_name") or user.get("username") or "",
                tournament_title=item.get("title") or "Turnier", game_name=game_name, deadline=deadline,
                url=absolute_url, preferences_url=preferences_url,
            )
        except Exception:  # noqa: BLE001
            logger.warning("[turnier] Mail „Anmeldung offen“ %s nicht verschickt", log_safe(item["id"]), exc_info=True)
    try:
        await send_collected_pushes(batch)
    except Exception:  # noqa: BLE001
        logger.warning("[turnier] Pushes zu „Anmeldung offen“ %s nicht verschickt", log_safe(item["id"]), exc_info=True)
    return sent


async def notify_f1_status(db, challenge_id: str, prev: str | None, status: str | None) -> None:
    """Fast Laps (#3298): dieselbe Meldung beim Wechsel auf „Anmeldung offen“ - von Hand oder nach Zeitplan."""
    if status != OPEN or prev == OPEN:
        return
    try:
        fresh = await db.f1_challenges.find_one({"id": challenge_id}, {"_id": 0})
        await notify_registration_open(db, fresh or {}, source="f1")
    except Exception:  # noqa: BLE001
        logger.warning("[fastlap] „Anmeldung offen“ nicht verschickt: %s", log_safe(challenge_id), exc_info=True)
