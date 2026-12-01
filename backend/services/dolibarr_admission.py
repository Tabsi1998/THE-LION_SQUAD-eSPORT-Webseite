"""Einlass bei der Generalversammlung (#845, Vereine 1.7.0): Mitgliedskarte am Eingang scannen, Anwesenheit in Dolibarr.

Am Eingang scannt ein Vorstandsmitglied den QR-Code der Mitgliedskarte. Die Website löst den fünf Minuten gültigen
Prüfcode in das Konto auf, über die bestätigte Zuordnung in die Mitgliedsnummer, und setzt im Vereinsmodul „anwesend“
(``PUT /vereine/meetings/{id}/attendance/{member}``) - **im Namen des scannenden Vorstandsmitglieds**: über dessen
Zuordnung (der API-Benutzer braucht das Recht „Mitglieder bei einer Generalversammlung einlassen“) oder seine Bindung
mit der Fähigkeit ``attendance``. Wer am Tag keine Vorstandsfunktion hat, bekommt vom Modul ein Nein; das prüft das
Modul, nicht die Website. Damit gelten Stimmrecht und Beschlussfähigkeit sofort, und das Abstimmen erscheint bei den
Anwesenden.

- Dieselbe Karte noch einmal ändert nichts: Die Kennung hängt an Versammlung, Mitglied und Einlass-Runde.
- Rücknahme („war ein Versehen“) mit Grund: ``DELETE`` - danach beginnt für dieses Mitglied eine neue Runde.
- Ohne Karte: die Mitgliedsnummer eintippen (``members/lookup``).
- Die Zahlen (anwesend, stimmberechtigt, beschlussfähig ab) kommen mit jeder Antwort; die Website merkt sich die
  letzten je Versammlung, damit alle Geräte am Eingang denselben Stand sehen.
- Erfolg „Erste/r im Saal“ (#2691): Der früheste gültige Einlass einer Versammlung trägt den Merker ``first`` - je
  Versammlung höchstens einer, das stellt ein eindeutiger Teil-Index in der Datenbank sicher (auch bei zwei Scans
  zugleich). Gemerkt wird dafür nur der Moment des Einlasses (``admitted_at``) am ohnehin gespeicherten Einlass.
"""
from __future__ import annotations

import logging
import re
from datetime import timedelta

from pymongo.errors import DuplicateKeyError

from models import now_utc
from services import dolibarr_identity, dolibarr_policy
from services.dolibarr_client import DolibarrClient, DolibarrError, load_settings
from services.member_card import VERIFY_PATH, card_status

COLLECTION = "meeting_admissions"
STATE_COLLECTION = "meeting_admission_counts"
GENERAL_KINDS = ("general", "extraordinary")
RIGHT_LABEL = "Mitglieder bei einer Generalversammlung einlassen"
REASON_TEXTS = {
    "own": "stimmberechtigt",
    "proxy": "stimmberechtigt, mit Vollmacht",
    "no_voting_right": "ohne Stimmrecht (laut Einladung)",
    "not_member": "am Versammlungstag kein Mitglied – ohne Stimmrecht",
    "absent": "nicht anwesend",
}
NOT_READY_TEXTS = {
    "not_connected": "Die Mitgliederverwaltung ist nicht live angebunden.",
    "not_bound": "Dein Konto ist keinem Mitglied zugeordnet – Einlass geht nur im Namen eines Vorstandsmitglieds mit Zuordnung.",
    "no_capability": "Deine Verbindung zur Vereinsakte erlaubt den Einlass nicht – in Dolibarr die Fähigkeit „Einlass bei der Generalversammlung“ einschalten.",
}
TOKEN = re.compile(r"[A-Za-z0-9_-]{8,40}")
# Erste/r im Saal (#2691): der Merker am frühesten gültigen Einlass einer Versammlung.
FIRST_FIELD = "first"
logger = logging.getLogger("tls.dolibarr_admission")


class AdmissionError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def token_from(code: str) -> str:
    """Der Prüfcode aus dem QR-Inhalt: die Adresse …/karte/pruefen/<code> oder der Code allein."""
    text = str(code or "").strip()
    if VERIFY_PATH in text:
        text = text.split(VERIFY_PATH, 1)[1].strip("/").split("/")[0].split("?")[0]
    return text if TOKEN.fullmatch(text) else ""


def short_name(firstname: str, lastname: str, fallback: str = "Mitglied") -> str:
    first, last = str(firstname or "").strip(), str(lastname or "").strip()
    if first and last:
        return f"{first} {last[0]}."
    return first or last or fallback


async def _scanner(db, user: dict):
    """Wie die Website für das scannende Vorstandsmitglied beim Modul auftritt - oder warum nicht."""
    settings = await load_settings(db)
    if settings.get("mode") != "live":
        return None, None, "not_connected"
    access = await dolibarr_identity.access_for(db, settings, user["id"])
    if not access:
        return None, None, "not_bound"
    if access["mode"] == "subject" and "attendance" not in access["capabilities"]:
        return access, None, "no_capability"
    try:
        client = DolibarrClient(settings)
    except DolibarrError as exc:
        raise AdmissionError(503, exc.text) from exc
    return access, client, None


def _meeting_today(row: dict, today: str) -> bool:
    return str(row.get("kind") or "") in GENERAL_KINDS and str(row.get("status") or "") == "invited" and str(row.get("day") or "") == today


async def overview(db, user: dict, *, today: str | None = None) -> dict:
    """Die Generalversammlungen von heute, ihre letzten Zahlen und wer zuletzt eingelassen wurde."""
    day = today or dolibarr_policy.club_today()
    access, client, reason = await _scanner(db, user)
    if reason:
        return {"ready": False, "reason": reason, "text": NOT_READY_TEXTS[reason], "meetings": []}
    try:
        rows = await client.my_meetings(access["params"])
    except DolibarrError as exc:
        if exc.kind == "forbidden":
            await dolibarr_identity.forbidden(db, access)
            return {"ready": False, "reason": "right_missing", "text": dolibarr_identity.MEMBER_RIGHT_TEXT, "meetings": []}
        return {"ready": False, "reason": exc.kind, "text": f"Dolibarr antwortet gerade nicht ({exc.text}).", "meetings": []}
    meetings = []
    for row in rows:
        if not _meeting_today(row, day):
            continue
        meeting_id = int(row.get("id") or 0)
        counts = await db[STATE_COLLECTION].find_one({"meeting_id": meeting_id}, {"_id": 0}) or None
        recent = await db[COLLECTION].find({"meeting_id": meeting_id}, {"_id": 0}).sort("updated_at", -1).to_list(20)
        meetings.append({"id": meeting_id, "title": row.get("title") or "", "kind": row.get("kind"), "day": row.get("day"), "time": row.get("time") or "",
                         "place": row.get("place") or "", "counts": counts, "recent": [_admission_view(item) for item in recent]})
    text = "" if meetings else "Heute ist keine Generalversammlung, zu der du eingeladen bist – Einlass geht nur am Versammlungstag."
    return {"ready": bool(meetings), "reason": None if meetings else "no_meeting", "text": text, "meetings": meetings}


def _admission_view(row: dict) -> dict:
    return {"member_id": row.get("member_id"), "name": row.get("name") or "", "state": row.get("state"), "voting": bool(row.get("voting")),
            "reason_text": REASON_TEXTS.get(str(row.get("reason") or ""), ""), "arrived": row.get("arrived") or "", "by_name": row.get("by_name") or "",
            "updated_at": row.get("updated_at"), "undo_reason": row.get("undo_reason") or ""}


async def _member_from_card(db, settings: dict, code: str) -> tuple[int, str, str | None]:
    """Prüfcode → Konto → Mitgliedsnummer. Unbekannt, abgelaufen, beendet: klare Ablehnung, kein Rätselraten."""
    token = token_from(code)
    if not token:
        raise AdmissionError(400, "Das ist kein QR-Code einer Mitgliedskarte.")
    row = await db.member_card_tokens.find_one({"token": token, "expires_at": {"$gt": now_utc()}}, {"_id": 0})
    if not row:
        raise AdmissionError(409, "Die Karte ist abgelaufen oder unbekannt – bitte die Karte in der App neu öffnen lassen.")
    user = await db.users.find_one({"id": row["user_id"], "is_active": True, "is_banned": {"$ne": True}},
                                   {"_id": 0, "id": 1, "display_name": 1, "username": 1, "first_name": 1, "last_name": 1}) or {}
    membership = await db.memberships.find_one({"user_id": row["user_id"]}, {"_id": 0})
    if not user or card_status(membership) != "valid":
        raise AdmissionError(409, "Diese Mitgliedskarte ist nicht gültig.")
    access = await dolibarr_identity.access_for(db, settings, row["user_id"])
    member_id = (access or {}).get("member_id")
    if not member_id:
        raise AdmissionError(409, "Dieses Konto ist keinem Mitglied in der Mitgliederverwaltung zugeordnet – bitte die Mitgliedsnummer eintippen.")
    name = short_name((membership or {}).get("first_name") or user.get("first_name"), (membership or {}).get("last_name") or user.get("last_name"),
                      user.get("display_name") or user.get("username") or "Mitglied")
    return int(member_id), name, row["user_id"]


async def _member_from_number(client: DolibarrClient, number: str) -> tuple[int, str, None]:
    ref = str(number or "").strip()
    if not ref or len(ref) > 40:
        raise AdmissionError(400, "Bitte die Mitgliedsnummer eintragen.")
    try:
        found = await client.lookup_by_ref(ref)
    except DolibarrError as exc:
        if exc.kind == "not_found":
            raise AdmissionError(404, f"Keine Mitgliedsnummer {ref} in der Mitgliederverwaltung.") from exc
        if exc.kind == "conflict":
            raise AdmissionError(409, f"Die Mitgliedsnummer {ref} passt auf mehrere Mitglieder – bitte in Dolibarr klären.") from exc
        raise AdmissionError(503, f"Dolibarr antwortet gerade nicht ({exc.text}).") from exc
    return int(found["id"]), short_name(found.get("firstname"), found.get("lastname"), f"Mitglied {ref}"), None


def _scan_error(exc: DolibarrError, access: dict) -> AdmissionError:
    """Was das Modul zum Einlass sagt, in einem Satz für den Eingang."""
    message = str((exc.detail or {}).get("message") or "").lower()
    if exc.kind == "forbidden":
        if "board" in message:
            return AdmissionError(403, "Du hast heute keine Funktion im Vorstand – einlassen darf nur der Vorstand.")
        if access["mode"] == "member":
            return AdmissionError(403, f"Dem API-Benutzer der Website fehlt in Dolibarr das Recht „{RIGHT_LABEL}“.")
        return AdmissionError(403, "Deine Verbindung zur Vereinsakte erlaubt den Einlass nicht mehr.")
    if exc.kind == "not_found":
        return AdmissionError(404, "Dieses Mitglied ist zu dieser Versammlung nicht eingeladen.")
    if exc.kind == "conflict":
        if "external_id" in message:
            return AdmissionError(409, "Dieser Einlass wurde gerade schon anders erfasst – bitte die Liste neu laden.")
        return AdmissionError(409, "Einlass geht nur am Tag einer offenen Generalversammlung.")
    if exc.kind == "bad_request":
        return AdmissionError(400, "Dolibarr lehnt die Angabe ab.")
    return AdmissionError(503, f"Dolibarr antwortet gerade nicht ({exc.text}).")


async def _remember(db, meeting_id: int, answer: dict) -> dict:
    counts = {key: answer.get(key) for key in ("present", "eligible", "quorum_from", "quorum_reached")}
    counts.update({"meeting_id": meeting_id, "at": now_utc().isoformat()})
    await db[STATE_COLLECTION].update_one({"meeting_id": meeting_id}, {"$set": counts}, upsert=True)
    return {key: value for key, value in counts.items() if key != "meeting_id"}


async def admit(db, user: dict, meeting_id: int, *, code: str = "", number: str = "", today: str | None = None) -> dict:
    """Ein Scan (``code``) oder eine eingetippte Mitgliedsnummer (``number``) → anwesend in Dolibarr."""
    access, client, reason = await _scanner(db, user)
    if reason:
        raise AdmissionError(409, NOT_READY_TEXTS[reason])
    settings = await load_settings(db)
    if code:
        member_id, name, member_user_id = await _member_from_card(db, settings, code)
    else:
        member_id, name, member_user_id = await _member_from_number(client, number)
    key = {"meeting_id": int(meeting_id), "member_id": member_id}
    earlier = await db[COLLECTION].find_one(key, {"_id": 0}) or {}
    round_ = int(earlier.get("round") or 0)
    try:
        answer = await client.admit(int(meeting_id), member_id, access["params"], external_id=f"in-{int(meeting_id)}-{member_id}-{round_}")
    except DolibarrError as exc:
        raise _scan_error(exc, access) from exc
    at = now_utc().isoformat()
    already = earlier.get("state") == "present"
    present = answer.get("state") == "present"
    # Der Moment des Einlasses (#2691): ein zweiter Scan derselben Runde ändert ihn nicht.
    admitted_at = (earlier.get("admitted_at") or earlier.get("updated_at") or at) if already else at
    doc = {**key, "round": round_, "name": name, "user_id": member_user_id, "state": answer.get("state"), "voting": bool(answer.get("voting")),
           "reason": answer.get("reason"), "arrived": answer.get("arrived") or "", "by": user["id"],
           "by_name": user.get("display_name") or user.get("username") or "", "updated_at": at, "admitted_at": admitted_at if present else None}
    await db[COLLECTION].update_one(key, {"$set": doc, "$unset": {"undo_reason": ""}}, upsert=True)
    counts = await _remember(db, int(meeting_id), answer)
    if present:
        await _after_admission(db, int(meeting_id), member_id, member_user_id)
    return {"ok": True, "already": already, "admission": _admission_view(doc), "counts": counts,
            "headline": f"{'Schon anwesend' if already else 'Anwesend'}: {name}", "detail": REASON_TEXTS.get(str(answer.get("reason") or ""), "")}


async def undo(db, user: dict, meeting_id: int, member_id: int, reason: str) -> dict:
    """Rücknahme („war ein Versehen“) mit Grund. Danach beginnt eine neue Runde - ein neuer Scan ist ein neuer Einlass."""
    text = str(reason or "").strip()
    if not text:
        raise AdmissionError(400, "Bitte einen Grund angeben, etwa „falscher Ausweis“.")
    access, client, why = await _scanner(db, user)
    if why:
        raise AdmissionError(409, NOT_READY_TEXTS[why])
    key = {"meeting_id": int(meeting_id), "member_id": int(member_id)}
    earlier = await db[COLLECTION].find_one(key, {"_id": 0})
    if not earlier or earlier.get("state") != "present":
        raise AdmissionError(404, "Dieses Mitglied ist hier nicht als anwesend eingetragen.")
    round_ = int(earlier.get("round") or 0)
    try:
        answer = await client.admit_undo(int(meeting_id), int(member_id), access["params"], external_id=f"out-{int(meeting_id)}-{int(member_id)}-{round_}", reason=text[:200])
    except DolibarrError as exc:
        raise _scan_error(exc, access) from exc
    doc = {"state": answer.get("state"), "voting": bool(answer.get("voting")), "reason": answer.get("reason"), "arrived": "", "round": round_ + 1,
           "undo_reason": text[:200], "by": user["id"], "by_name": user.get("display_name") or user.get("username") or "", "updated_at": now_utc().isoformat(),
           "admitted_at": None}
    await db[COLLECTION].update_one(key, {"$set": doc})
    counts = await _remember(db, int(meeting_id), answer)
    await _hand_on_first(db, int(meeting_id), earlier)
    return {"ok": True, "admission": _admission_view({**earlier, **doc}), "counts": counts}


# ---------------------------------------------------------------- Erste/r im Saal (#2691)
# Regeln: Der Merker ``first`` sitzt am frühesten gültigen Einlass einer Versammlung, je Versammlung höchstens einer
# (eindeutiger Teil-Index). Er gilt nur für die Einlass-Runde, in der er gesetzt wurde (``first_round``): Wer nach einer
# Rücknahme wieder eingelassen wird, ist nicht wieder Erste oder Erster. Bei einer Rücknahme wandert der Merker zum
# nächsten gültigen Einlass, solange er noch keinen Erfolg gebracht hat; danach bleibt die Versammlung ohne Erste.

FIRST_ROUND = "first_round"
FIRST_TIER_PREFIX = "first_in_hall_"


def arrival_key(row: dict) -> tuple:
    """Reihenfolge der Einlässe einer Versammlung: die Ankunft laut Vereinsmodul (``arrived``, Uhrzeit), dann der Moment
    des Einlasses (``admitted_at``), dann die Mitgliedsnummer. ``updated_at`` zählt nie - ein zweiter Scan schiebt ihn
    weiter. Ohne beides steht ein Einlass hinten."""
    return (str(row.get("arrived") or "~"), str(row.get("admitted_at") or "~"), int(row.get("member_id") or 0))


_ORDER_FIELDS = {"_id": 0, "member_id": 1, "arrived": 1, "admitted_at": 1, "updated_at": 1, "round": 1, "user_id": 1}


async def _present(db, meeting_id: int) -> list[dict]:
    return await db[COLLECTION].find({"meeting_id": int(meeting_id), "state": "present"}, _ORDER_FIELDS).to_list(5000)


async def earliest_present(db, meeting_id: int) -> dict | None:
    """Der früheste Einlass einer Versammlung, der noch gilt - oder None."""
    rows = await _present(db, meeting_id)
    return min(rows, key=arrival_key) if rows else None


async def claim_first(db, meeting_id: int) -> int | None:
    """Hat die Versammlung noch keine Erste oder keinen Ersten, bekommt den Merker der früheste gültige Einlass - für seine
    Einlass-Runde. Die Datenbank lässt je Versammlung nur einen Merker zu (eindeutiger Teil-Index): Zwei Scans zugleich
    ergeben nie zwei Erste. Liefert die Mitgliedsnummer, wenn der Merker jetzt gesetzt wurde."""
    meeting_id = int(meeting_id)
    if await db[COLLECTION].find_one({"meeting_id": meeting_id, FIRST_FIELD: True}, {"_id": 1}):
        return None
    first = await earliest_present(db, meeting_id)
    if not first:
        return None
    try:
        result = await db[COLLECTION].update_one(
            {"meeting_id": meeting_id, "member_id": first["member_id"], "state": "present", "round": first.get("round")},
            {"$set": {FIRST_FIELD: True, FIRST_ROUND: int(first.get("round") or 0)}})
    except DuplicateKeyError:
        return None  # ein Scan zugleich war schneller
    return int(first["member_id"]) if result.modified_count else None


def _settled_before() -> str:
    from services.member_activity import ADMISSION_SETTLE_MINUTES

    return (now_utc() - timedelta(minutes=ADMISSION_SETTLE_MINUTES)).isoformat()


def _since(row: dict) -> str:
    return str(row.get("admitted_at") or row.get("updated_at") or "")


async def _first_brought_award(db, row: dict) -> bool:
    """Hat der Merker schon einen Erfolg gebracht - eine Stufe „Erste/r im Saal“ seit diesem Einlass? Ohne Konto nie."""
    from services.member_activity import user_of_member

    user_id = row.get("user_id") or await user_of_member(db, row.get("member_id"))
    since = str(row.get("admitted_at") or "")
    if not user_id or not since:
        return False
    return bool(await db.user_achievements.find_one(
        {"user_id": user_id, "tier_code": {"$regex": f"^{FIRST_TIER_PREFIX}"}, "earned_at": {"$gte": since}}, {"_id": 1}))


async def _hand_on_first(db, meeting_id: int, earlier: dict) -> None:
    """Rücknahme beim Merker: Hat er noch keinen Erfolg gebracht (die Vergabe richtet sich nach dem Merker zum Zeitpunkt
    der Auswertung), geht er an den nächsten gültigen Einlass. Sonst bleibt er an der zurückgenommenen Runde - die zählt
    nicht mehr, auch nicht nach einem neuen Einlass, und zwei Erste gibt es nie."""
    if not earlier.get(FIRST_FIELD):
        return
    try:
        if await _first_brought_award(db, earlier):
            return
        await db[COLLECTION].update_one({"meeting_id": meeting_id, "member_id": earlier["member_id"], FIRST_FIELD: True},
                                        {"$unset": {FIRST_FIELD: "", FIRST_ROUND: ""}})
        claimed = await claim_first(db, meeting_id)
        if claimed:
            await _evaluate(db, [claimed], [])
    except Exception:  # noqa: BLE001 - der Erfolg hält die Rücknahme nie auf
        logger.warning("[admission] first place not handed on", exc_info=True)


async def _after_admission(db, meeting_id: int, member_id: int, member_user_id: str | None) -> None:
    """Nach einem gültigen Einlass: den Merker vergeben, falls die Versammlung noch keinen hat, und die Erfolge der
    Eingelassenen auswerten lassen - erst wenn der Einlass zählt. Ein Fehler hier hält den Einlass nie auf."""
    try:
        claimed = await claim_first(db, meeting_id)
        await _evaluate(db, [member_id, *([claimed] if claimed and claimed != member_id else [])], [member_user_id])
    except Exception:  # noqa: BLE001 - der Erfolg hält den Einlass nie auf
        logger.warning("[admission] achievements not queued", exc_info=True)


async def _evaluate(db, member_ids: list[int], user_ids: list[str | None]) -> None:
    from services.achievement_queue import request_evaluation
    from services.member_activity import ADMISSION_SETTLE_MINUTES, user_of_member

    wanted = {user_id for user_id in user_ids if user_id}
    for member_id in member_ids:
        found = await user_of_member(db, member_id)
        if found:
            wanted.add(found)
    if wanted:
        await request_evaluation(sorted(wanted), "meeting_admission", sources={"club"}, delay_seconds=ADMISSION_SETTLE_MINUTES * 60 + 30)


def _legacy_first(rows: list[dict]) -> int | None:
    """Versammlungen von vor #2691 (ohne Merker): dieselbe Regel wie live, aber nur mit stabiler Ankunft. Fehlt sie bei
    einem gültigen Einlass oder teilen sich zwei die früheste, ist die Reihenfolge nicht sicher - dann niemand."""
    if not rows or any(not row.get("arrived") for row in rows):
        return None
    ordered = sorted(rows, key=lambda row: str(row["arrived"]))
    if len(ordered) > 1 and str(ordered[0]["arrived"]) == str(ordered[1]["arrived"]):
        return None
    return int(ordered[0]["member_id"])


async def first_meetings(db, user_id: str, member_id: int | None = None) -> set[int]:
    """Versammlungen, bei denen die Person als Erste oder Erster eingelassen wurde und es geblieben ist - über das Konto
    (Karte gescannt) oder die Mitgliedsnummer, nur in der Einlass-Runde mit dem Merker. Ganz frische Einlässe zählen noch
    nicht. Versammlungen von vor #2691 tragen keinen Merker: dort ``_legacy_first``."""
    who: list[dict] = [{"user_id": user_id}]
    if member_id:
        who.append({"member_id": int(member_id)})
    settled = _settled_before()
    mine = await db[COLLECTION].find({"state": "present", "$or": who},
                                     {**_ORDER_FIELDS, "meeting_id": 1, FIRST_FIELD: 1, FIRST_ROUND: 1}).to_list(1000)
    out: set[int] = set()
    for row in mine:
        meeting_id = int(row.get("meeting_id") or 0)
        if not meeting_id or not _since(row) or _since(row) > settled:
            continue
        if row.get(FIRST_FIELD):
            if FIRST_ROUND in row and int(row.get(FIRST_ROUND) or 0) == int(row.get("round") or 0):
                out.add(meeting_id)
        elif not await db[COLLECTION].find_one({"meeting_id": meeting_id, FIRST_FIELD: True}, {"_id": 1}):
            if _legacy_first(await _present(db, meeting_id)) == int(row["member_id"]):
                out.add(meeting_id)
    return out
