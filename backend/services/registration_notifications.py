"""Turnier-Anmeldung (#1133): wer sich anmeldet oder dessen Anmeldung sich ändert, bekommt Bescheid.

Entscheidung des Betreibers (07.10.2026): Angebunden sind die drei Anmelde-Mails - eingegangen (wartet auf Freigabe
oder Warteliste), bestätigt (auch beim Nachrücken von der Warteliste) und abgelehnt mit Grund - und „Turnier beendet“.
Dazu kommt je eine Nachricht im Postfach und per Push; die Mail nur, wenn die Person „Turnier-Updates“ per Mail
zulässt.

Empfänger (#1136): die Verantwortlichen der Anmeldung - wer angemeldet hat, bei Teams Teamleitung und Co-Leitung. Wer
die Anmeldung gerade selbst abgeschickt hat, sieht das Ergebnis auf dem Bildschirm: für sie oder ihn gibt es die
Bestätigung im Postfach und per Mail, aber keinen Push. „Turnier beendet“ geht an alle Spieler.
"""
from __future__ import annotations

import logging

from services import pricing
from services.event_notifications import kept_invoice_line
from services.match_audience import player_user_ids, responsible_user_ids, users_for
from services.notification_preferences import send_user_template
from services.tournament_fees import BILLABLE_STATUSES
from services.tournament_onsite_fees import ONSITE_OPEN
from services.tournament_rules import self_checkin_allowed
from services.user_notifications import build_public_url, create_user_notification

logger = logging.getLogger("tls.registration_notifications")

NOTIFIED_STATUSES = {"approved", "checked_in", "pending", "waitlist", "rejected"}


def _log_safe(value, limit: int = 120) -> str:
    """Werte ins Protokoll nur ohne Zeilenumbrüche und gekürzt."""
    return str(value or "").replace("\r", " ").replace("\n", " ")[:limit]


def _when(value) -> str:
    # Ohne Zone gilt die Wiener Uhr (#1568, date_text.as_utc).
    from services.date_text import as_utc, format_moment

    moment = as_utc(value)
    return format_moment(moment) if moment else ""


def _checkin_line(tournament: dict) -> str:
    start = _when(tournament.get("check_in_from"))
    if not start:
        return ""
    if self_checkin_allowed(tournament):
        return f"Denk an den Check-in ab {start} – auf der Turnierseite oder in der App."
    return f"Check-in vor Ort bei der Turnierleitung ab {start}."


def _onsite_line(registration: dict) -> str:
    """Startgeld vor Ort (#2902): offen heißt „beim Check-in bar oder mit Karte“ - sonst klingt es nach Rechnung oder gratis."""
    snapshot = registration.get("price_snapshot") or {}
    if registration.get("billing_status") != ONSITE_OPEN or not snapshot.get("total_cents"):
        return ""
    amount = pricing.format_cents(int(snapshot["total_cents"]), snapshot.get("currency") or "EUR")
    return f"Das Startgeld ({amount}) zahlst du beim Check-in vor Ort – bar oder mit Karte; den Beleg bekommst du danach."


def registration_message(tournament: dict, status: str, previous: str | None = None, reason: str | None = None,
                         registration: dict | None = None) -> dict | None:
    """Titel, Text und Mail-Vorlage für einen Stand der Anmeldung - oder nichts, wenn es dazu keine Nachricht gibt.

    Nach einem Storno mit schon gestellter Rechnung zurück (#2368, wie bei Events #2184): kein Betrag, aber der Hinweis, dass
    es die Rechnung schon gibt und der Verein sie prüft (``kept_invoice_line``)."""
    title = tournament.get("title") or "Turnier"
    if status in {"approved", "checked_in"}:
        promoted = previous == "waitlist"
        detail = "Ein Platz ist frei geworden – du bist von der Warteliste nachgerückt." if promoted else ""
        kept = kept_invoice_line(registration or {}, BILLABLE_STATUSES)
        onsite = _onsite_line(registration or {})
        checkin = _checkin_line(tournament) if status == "approved" else ""
        body = " ".join(part for part in (detail or "Deine Anmeldung ist bestätigt.", kept, onsite, checkin) if part)
        return {"title": f"{'Nachgerückt' if promoted else 'Du bist dabei'}: {title}", "body": body,
                "template": "registration_approved", "detail": " ".join(part for part in (detail, kept, onsite, checkin) if part)}
    if status == "waitlist":
        detail = ("Das Turnier ist voll – du stehst auf der Warteliste. Wird ein Platz frei, holt dich die "
                  "Turnierleitung nach; dann bekommst du Bescheid.")
        return {"title": f"Warteliste: {title}", "body": detail, "template": "registration_received", "detail": detail}
    if status == "pending":
        detail = "Die Turnierleitung prüft deine Anmeldung; du bekommst Bescheid, sobald sie entschieden hat."
        return {"title": f"Anmeldung eingegangen: {title}", "body": detail, "template": "registration_received", "detail": detail}
    if status == "rejected":
        clean = " ".join((reason or "").split())[:300]
        body = "Die Turnierleitung hat deine Anmeldung abgelehnt." + (f" Grund: {clean}" if clean else "")
        return {"title": f"Anmeldung abgelehnt: {title}", "body": body, "template": "registration_rejected", "reason": clean}
    return None


async def notify_registration_status(db, tournament: dict, registration: dict, status: str, *,
                                     previous: str | None = None, reason: str | None = None,
                                     actor_id: str | None = None) -> int:
    """Eine Nachricht je Stand der Anmeldung an ihre Verantwortlichen - Postfach, Push und, wenn erlaubt, Mail."""
    if status not in NOTIFIED_STATUSES or not registration or previous == status:
        return 0
    if status in {"approved", "checked_in"} and previous in {"approved", "checked_in"}:
        return 0  # Einchecken oder Auschecken ändert nichts daran, dass die Person dabei ist
    message = registration_message(tournament, status, previous, reason, registration=registration)
    if not message:
        return 0
    recipients = await users_for(db, await responsible_user_ids(db, [registration]))
    if not recipients:
        return 0
    path = f"/tournaments/{tournament.get('slug') or tournament.get('id')}"
    absolute_url = await build_public_url(path)
    stamp = registration.get("updated_at") or registration.get("created_at") or ""
    dedupe = f"registration:{registration.get('id')}:{status}:{stamp}"
    promoted = status in {"approved", "checked_in"} and previous == "waitlist"
    sent = 0
    for user in recipients:
        meta = {"category": "tournament_updates", "dedupe_key": dedupe, "tournament_id": tournament.get("id"),
                "registration_id": registration.get("id"), "status": status}
        if promoted:
            # Nachgerückt (Fabian 26.11., F): zeitkritisch wie eine Absage.
            meta.update(timely=True, starts_at=tournament.get("start_date"))
        if user["id"] == actor_id:
            meta["in_app_only"] = True  # wer gerade selbst angemeldet hat, sieht es schon auf dem Bildschirm
        if await create_user_notification(user["id"], message["title"], message["body"], url=path,
                                          kind="tournament_registration", meta=meta):
            sent += 1
        kwargs = {"tournament_title": tournament.get("title") or "Turnier"}
        if message["template"] == "registration_rejected":
            kwargs.update(reason=message.get("reason") or "", url=absolute_url)
        else:
            kwargs.update(url=absolute_url, detail=message.get("detail") or "")
        try:
            await send_user_template(
                user, message["template"], never_collect=promoted, dedupe_key=f"{dedupe}:{user['id']}:mail",
                mail_meta={"kind": "tournament_registration", "tournament_id": tournament.get("id"), "user_id": user["id"]},
                **kwargs,
            )
        except Exception as exc:  # noqa: BLE001 - eine Mail hält keine Anmeldung auf
            logger.warning("Registration mail failed for tournament=%s type=%s", _log_safe(tournament.get("id")), type(exc).__name__)
    return sent


CANCEL_NOTIFIED_STATUSES = ["pending", "approved", "checked_in", "waitlist"]
CANCEL_REASON_LIMIT = 300


def cancellation_message(tournament: dict, reason: str | None = None) -> dict:
    """Titel und Text der Absage (#2120, TA24) - der Grund ist freiwillig und steht nur in dieser Nachricht."""
    title = tournament.get("title") or "Turnier"
    clean = " ".join((reason or "").split())[:CANCEL_REASON_LIMIT]
    body = "Die Turnierleitung hat das Turnier abgesagt. Deine Anmeldung ist damit hinfällig."
    if clean:
        body += f" Grund: {clean}"
    return {"title": f"Turnier abgesagt: {title}", "body": body}


async def notify_tournament_cancelled(db, tournament: dict, reason: str | None = None) -> int:
    """„Abgesagt“ (#2120, TA24): einmal je Turnier und Person an alle Spieler der Anmeldungen, die noch mitspielen
    wollten (ausstehend, bestätigt, eingecheckt, Warteliste) - im Postfach, per Push und mit der Mail „Turnier
    abgesagt“ (#2119), wenn die Person Mails zu Turnier-Updates zulässt."""
    registrations = await db.tournament_registrations.find(
        {"tournament_id": tournament.get("id"), "status": {"$in": CANCEL_NOTIFIED_STATUSES}},
        {"_id": 0, "id": 1, "user_id": 1, "team_id": 1, "squad_id": 1},
    ).to_list(5000)
    if not registrations:
        return 0
    path = f"/tournaments/{tournament.get('slug') or tournament.get('id')}"
    absolute_url = await build_public_url(path)
    message = cancellation_message(tournament, reason)
    clean_reason = " ".join((reason or "").split())[:CANCEL_REASON_LIMIT]
    sent = 0
    # Staffel nach „Absage zurücknehmen“ wieder abgesagt (#2766): eine neue Absage, ein neuer Schlüssel.
    cancel_round = len(tournament.get("staffel_cancel_history") or []) + 1
    suffix = f":{cancel_round}" if cancel_round > 1 else ""
    for user in await users_for(db, await player_user_ids(db, registrations)):
        dedupe = f"tournament_cancelled:{tournament.get('id')}:{user['id']}{suffix}"
        if await create_user_notification(
            user["id"], message["title"], message["body"], url=path, kind="tournament_cancelled",
            meta={"category": "tournament_updates", "dedupe_key": dedupe, "tournament_id": tournament.get("id"),
                  "starts_at": tournament.get("start_date")},
        ):
            sent += 1
        try:
            await send_user_template(
                user, "tournament_cancelled", dedupe_key=f"{dedupe}:mail",
                mail_meta={"kind": "tournament_cancelled", "tournament_id": tournament.get("id"), "user_id": user["id"]},
                display_name=user.get("display_name") or user.get("username") or "",
                tournament_title=tournament.get("title") or "Turnier", reason=clean_reason, url=absolute_url,
            )
        except Exception as exc:  # noqa: BLE001 - eine Mail hält keine Absage auf
            logger.warning("Cancel mail failed for tournament=%s type=%s", _log_safe(tournament.get("id")), type(exc).__name__)
    return sent


async def notify_tournament_finished(db, tournament: dict) -> int:
    """„Turnier beendet“ (#1133): einmal je Turnier und Person an alle Spieler der bestätigten Anmeldungen - im
    Postfach (ohne Push, die Ergebnisse kommen ohnehin) und, wenn die Person es zulässt, per Mail."""
    registrations = await db.tournament_registrations.find(
        {"tournament_id": tournament.get("id"), "status": {"$in": ["approved", "checked_in"]}},
        {"_id": 0, "id": 1, "user_id": 1, "team_id": 1, "squad_id": 1},
    ).to_list(5000)
    if not registrations:
        return 0
    path = f"/tournaments/{tournament.get('slug') or tournament.get('id')}"
    absolute_url = await build_public_url(path)
    title = tournament.get("title") or "Turnier"
    sent = 0
    for user in await users_for(db, await player_user_ids(db, registrations)):
        dedupe = f"tournament_finished:{tournament.get('id')}:{user['id']}"
        if await create_user_notification(
            user["id"], f"Turnier beendet: {title}", "Platzierungen und Ergebnisse stehen auf der Turnierseite.",
            url=path, kind="tournament_finished",
            meta={"category": "tournament_updates", "dedupe_key": dedupe, "tournament_id": tournament.get("id"), "in_app_only": True},
        ):
            sent += 1
        try:
            await send_user_template(user, "tournament_finished", tournament_title=title, url=absolute_url, dedupe_key=f"{dedupe}:mail",
                                     mail_meta={"kind": "tournament_finished", "tournament_id": tournament.get("id"), "user_id": user["id"]})
        except Exception as exc:  # noqa: BLE001 - eine Mail hält keinen Statuswechsel auf
            logger.warning("Finished mail failed for tournament=%s type=%s", _log_safe(tournament.get("id")), type(exc).__name__)
    return sent
