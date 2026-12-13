"""Phase C — Membership applications & profile completeness routes.

Endpoints:
  GET  /api/users/me/profile-completeness        — score + missing fields
  POST /api/membership/apply                     — registered user submits application
  GET  /api/membership/applications              — admin queue
  PATCH /api/membership/applications/{id}        — admin approve/reject
"""
import logging

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field, field_validator
from typing import Optional, Literal

from database import get_db
from auth import get_current_user, require_area
from models import now_utc, new_id
from badges import compute_profile_completeness, PROFILE_FIELDS, evaluate_membership_badges, evaluate_user_progress
from services import club_shirts, dolibarr_applications, membership_age, membership_fees, membership_invitations, membership_notices
from services.dolibarr_client import DolibarrClient, DolibarrError, load_settings as load_dolibarr_settings
from services.dolibarr_links import verified_link
from services.log_safe import log_safe
from services.membership_service import MemberNumberConflict, upsert_membership
from services.private_fields import private_projection

router = APIRouter(prefix="/api", tags=["phase-c"])
logger = logging.getLogger("tls.membership")


# -------------- Profile Completeness --------------
@router.get("/users/me/profile-completeness")
async def my_profile_completeness(me: dict = Depends(get_current_user)):
    db = get_db()
    user = await db.users.find_one({"id": me["id"]}, private_projection())
    if not user:
        raise HTTPException(404, "Nicht gefunden.")
    score = compute_profile_completeness(user)
    missing = []
    for key, _w in PROFILE_FIELDS:
        v = user.get(key)
        ok = (isinstance(v, list) and len(v) > 0) or (isinstance(v, bool)) or (v not in (None, "", 0))
        if not ok:
            missing.append(key)
    # Ein Abruf zum Lesen vergibt nichts (#1296): hier lief früher die ganze Auswertung - gleichzeitig geladene Erfolge
    # zeigten dann kurz den alten Stand (Level 5 statt 9). Ausgewertet wird beim Speichern des Profils (Warteschlange),
    # im Profil von App und Web vor dem Laden der Erfolge und alle 15 Minuten für alle, die gerade aktiv sind.
    return {"score": score, "missing": missing, "fields_total": len(PROFILE_FIELDS)}


# -------------- Membership Applications --------------
class ApplicationConsent(BaseModel):
    code: str = Field(max_length=32)
    version: int = Field(ge=1)


class ApplyBody(BaseModel):
    # Website-Antrag (ohne Dolibarr): Motivation und Beitragswunsch.
    motivation: Optional[str] = Field(default=None, max_length=2000)
    contribution_pref: Literal["full", "supporter", "youth", "honorary"] = "full"
    accept_statutes: bool
    accept_privacy: bool
    notes: Optional[str] = Field(default=None, max_length=2000)
    # Antrag nach Dolibarr (#328): Person, Mitgliedsart, eigene Felder, Einwilligungen mit gezeigter Version.
    type_id: Optional[int] = Field(default=None, ge=1)
    firstname: Optional[str] = Field(default=None, max_length=80)
    lastname: Optional[str] = Field(default=None, max_length=80)
    phone: Optional[str] = Field(default=None, max_length=40)
    birth: Optional[str] = Field(default=None, max_length=10)
    address: Optional[str] = Field(default=None, max_length=160)
    zip: Optional[str] = Field(default=None, max_length=16)
    town: Optional[str] = Field(default=None, max_length=80)
    country_code: Optional[str] = Field(default="AT", max_length=2)
    fields: dict[str, str] = Field(default_factory=dict)
    consents: list[ApplicationConsent] = Field(default_factory=list)
    # Vereins-T-Shirt beim Erstbeitritt (#2963): die Größe, wenn die Mitgliedsart einen einmaligen Zusatz hat.
    shirt_size: Optional[str] = Field(default=None, max_length=12)

    @field_validator("motivation")
    @classmethod
    def clean_motivation(cls, value: Optional[str]):
        # Weggelassen ist erlaubt (Antrag über Dolibarr); wer etwas schreibt, schreibt mindestens 20 Zeichen.
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 20:
            raise ValueError("Motivation muss mindestens 20 Zeichen enthalten")
        return cleaned

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, value: Optional[str]):
        cleaned = str(value or "").strip()
        return cleaned or None

    @field_validator("birth")
    @classmethod
    def clean_birth(cls, value: Optional[str]):
        cleaned = str(value or "").strip()[:10]
        if cleaned:
            from datetime import date as _date
            try:
                _date.fromisoformat(cleaned)
            except ValueError:
                raise ValueError("Geburtsdatum als JJJJ-MM-TT angeben")
        return cleaned or None


CONTRIBUTION_OPTIONS = [
    {"value": "full", "label": "Vollmitgliedschaft"}, {"value": "supporter", "label": "Unterstützer-Mitgliedschaft"},
    {"value": "youth", "label": "Jugend-Mitgliedschaft"}, {"value": "honorary", "label": "Ehrenmitgliedschaft (auf Einladung)"},
]


async def _account(db, me: dict) -> dict:
    """E-Mail und Name so, wie sie jetzt am Konto stehen - nicht aus der Sitzung."""
    fresh = await db.users.find_one({"id": me["id"]}, {"_id": 0, "id": 1, "username": 1, "display_name": 1, "email": 1, "email_verified": 1})
    return fresh or me


async def _application_client(db):
    """Die Anbindung für Anträge - oder None, solange Anträge auf der Website bleiben."""
    settings = await load_dolibarr_settings(db)
    if not dolibarr_applications.coupled(settings):
        return settings, None
    try:
        return settings, DolibarrClient(settings)
    except DolibarrError as exc:
        raise HTTPException(503, f"Mitgliederverwaltung nicht erreichbar: {exc.text}")


# „Mitglied werden“ (#1251, #1335): die vier Vorteils-Kacheln und der Satz, wofür der Beitrag verwendet wird - gepflegt
# unter Verwaltung → Bewerbungen. Die Vorgabe sind die Punkte, die die Seite bisher fest aufzählte.
JOIN_PAGE_ID = "join_page"
JOIN_ICONS = ("vote", "gift", "trophy", "card", "users", "calendar", "star", "shield", "heart", "gamepad")
DEFAULT_JOIN_BENEFITS = [
    {"icon": "vote", "title": "Stimmrecht im Verein", "text": "Bei den Versammlungen redest du mit und wählst den Vorstand."},
    {"icon": "gift", "title": "Vorteile bei Partnern", "text": "Mit der Mitgliedskarte gibt es Rabatte und Partnerangebote."},
    {"icon": "trophy", "title": "Turniere nur für Mitglieder", "text": "Mitglieder-Turniere, Challenges und eine frühere Anmeldung zu Events."},
    {"icon": "card", "title": "Eigene Mitgliedskarte", "text": "Mit Mitgliedsnummer und Prüfcode – im Browser und in der LionsAPP."},
]


class JoinBenefit(BaseModel):
    icon: str = Field("star", max_length=20)
    title: str = Field(..., min_length=1, max_length=60)
    text: str = Field("", max_length=200)


class JoinPageBody(BaseModel):
    fee_purpose: str = Field("", max_length=300)
    benefits: list[JoinBenefit] = Field(default_factory=list)


async def _join_page(db) -> dict:
    saved = await db.settings.find_one({"id": JOIN_PAGE_ID}, {"_id": 0}) or {}
    benefits = [
        {"icon": row.get("icon") if row.get("icon") in JOIN_ICONS else "star", "title": str(row.get("title") or "").strip()[:60], "text": str(row.get("text") or "").strip()[:200]}
        for row in saved.get("benefits") or [] if isinstance(row, dict) and str(row.get("title") or "").strip()
    ]
    return {"fee_purpose": str(saved.get("fee_purpose") or "").strip()[:300], "benefits": benefits[:4] if "benefits" in saved else [dict(row) for row in DEFAULT_JOIN_BENEFITS],
            "icons": list(JOIN_ICONS)}


@router.get("/membership/join-page")
async def membership_join_page():
    """Die Texte von „Mitglied werden“: vier Vorteile mit Symbol und Satz, dazu wofür der Beitrag verwendet wird."""
    return await _join_page(get_db())


@router.put("/membership/join-page")
async def save_membership_join_page(body: JoinPageBody, me: dict = Depends(require_area("club"))):
    db = get_db()
    benefits = [{"icon": row.icon if row.icon in JOIN_ICONS else "star", "title": row.title.strip(), "text": row.text.strip()} for row in body.benefits if row.title.strip()]
    await db.settings.update_one({"id": JOIN_PAGE_ID}, {"$set": {"fee_purpose": body.fee_purpose.strip(), "benefits": benefits[:4], "updated_at": now_utc().isoformat(), "updated_by": me.get("id")},
                                                        "$setOnInsert": {"id": JOIN_PAGE_ID}}, upsert=True)
    return await _join_page(db)


@router.get("/membership/fees")
async def membership_fees_public():
    """Die Mitgliedsbeiträge offen (#1251): Mitgliedsarten für Personen aus Dolibarr (nur lesen, zwischengespeichert), der
    letzte Stand mit Datum, wenn Dolibarr nicht antwortet - und der Satz, wofür der Beitrag verwendet wird."""
    db = get_db()
    fees = await membership_fees.public_fees(db)
    return {**fees, "purpose": (await _join_page(db))["fee_purpose"]}


@router.get("/membership/apply/form")
async def membership_apply_form(me: dict = Depends(get_current_user)):
    """Was „Mitglied werden“ fragt: mit Dolibarr die Pflichtfelder, Mitgliedsarten und Einwilligungstexte
    von dort - sonst die Beitragswünsche der Website (mit den Beträgen aus Dolibarr, wenn es welche gibt, #1251)."""
    db = get_db()
    settings, client = await _application_client(db)
    me = await _account(db, me)
    account = {"email": me.get("email"), "display_name": me.get("display_name") or me.get("username")}
    if client is None:
        fees = await membership_fees.public_fees(db)
        return {"coupled": False, "contribution_options": CONTRIBUTION_OPTIONS, "account": account,
                "fees": fees["fees"] if fees.get("available") else [], "fees_as_of": fees.get("as_of"), "fees_stale": bool(fees.get("stale"))}
    try:
        bundle = await dolibarr_applications.form_bundle(client)
    except DolibarrError as exc:
        return {"coupled": True, "available": False, "error": exc.kind, "text": exc.text, "account": account}
    # Vereins-T-Shirt (#2963): die Größen, wenn die Automatik an ist - gefragt wird nur bei einer Art mit Zusatz.
    club_shirt = await club_shirts.form_offer(db, next((fee["oneoff"] for fee in bundle["fees"] if fee.get("oneoff")), None))
    return {"coupled": True, "available": True, **bundle, "account": account, "club_shirt": club_shirt}


@router.post("/membership/apply")
async def membership_apply(body: ApplyBody, me: dict = Depends(get_current_user)):
    if not body.accept_statutes or not body.accept_privacy:
        raise HTTPException(400, "Statuten und Datenschutz müssen akzeptiert werden.")
    # Mindestalter (#1698): Vereinsmitglied ab 18 am Wiener Tag des Antrags - auf beiden Wegen, vor jedem Speichern.
    age_problem = membership_age.membership_birth_problem(body.birth)
    if age_problem:
        raise HTTPException(422, age_problem)
    db = get_db()
    # Reject if already an active member
    existing_member = await db.memberships.find_one(
        {"user_id": me["id"], "member_status": {"$in": ["active", "honorary"]}})
    if existing_member:
        raise HTTPException(409, "Du bist bereits aktives Vereinsmitglied.")
    pending = await db.membership_applications.find_one(
        {"user_id": me["id"], "status": {"$in": ["pending", "submitting"]}})
    if pending:
        raise HTTPException(409, "Du hast bereits eine offene Bewerbung.")
    settings, client = await _application_client(db)
    if client is not None:
        result = await _apply_via_dolibarr(db, client, body, me)
        # Einladung (#507): der Antrag ist gestellt - die offene Einladung ist damit erledigt.
        await membership_invitations.mark_applied(db, me["id"], (result or {}).get("id"))
        return result
    if not body.motivation or len(body.motivation) < 20:
        raise HTTPException(422, "Bitte beschreibe deine Motivation mit mindestens 20 Zeichen.")
    # Gewählte Mitgliedsart mit Betrag (#1251): nur eine, die die Seite gerade zeigt - der Vorstand sieht sie im Antrag.
    chosen = None
    if body.type_id:
        public = await membership_fees.public_fees(db)
        chosen = membership_fees.fee_by_id(public.get("fees") if public.get("available") else [], body.type_id)
        if not chosen:
            raise HTTPException(422, "Diese Mitgliedsart gibt es gerade nicht – bitte neu wählen.")
    doc = {
        "id": new_id(),
        "user_id": me["id"],
        "motivation": body.motivation,
        "contribution_pref": body.contribution_pref,
        "type_id": chosen["id"] if chosen else None,
        "type_label": chosen["label"] if chosen else None,
        "notes": body.notes,
        "birth": body.birth,
        "status": "pending",
        "created_at": now_utc().isoformat(),
        "decided_at": None,
        "decided_by": None,
        "decision_note": None,
    }
    await db.membership_applications.insert_one(doc)
    await membership_invitations.mark_applied(db, me["id"], doc["id"])  # Einladung (#507) erledigt
    # Vorstands-Kanal (#300): nur der Hinweis, keine Namen - Discord ist ein fremder Dienst.
    from services.discord_announcements import notify_board
    await notify_board("membership.application", "Ein neuer Antrag wartet auf die Entscheidung des Vorstands.")
    # Alle mit der Vereinsverwaltung (#2125) - Vorstand und Freigaben entscheiden hier genauso wie Club-Admins (best-effort).
    try:
        from services.membership_notices import mail_club_area
        applicant_name = me.get("display_name") or me.get("username") or "Spieler"
        # Werte nur als {{…}} - render_template setzt sie als Text ein.
        await mail_club_area(db, "membership_application_admin", {"applicant": applicant_name}, subject="Neue Mitgliedsbewerbung",
                             html="<p>{{applicant}} hat eine Mitgliedsbewerbung eingereicht.</p>")
    except Exception:
        logger.warning("[membership] Mail an den Vorstand zur neuen Bewerbung fehlgeschlagen", exc_info=True)
    doc.pop("_id", None)
    return doc


async def _apply_via_dolibarr(db, client, body: ApplyBody, me: dict) -> dict:
    """Antrag nach Dolibarr (#328): erst lokal festhalten (feste external_id), dann senden."""
    try:
        bundle = await dolibarr_applications.form_bundle(client)
    except DolibarrError as exc:
        raise HTTPException(503, f"Mitgliederverwaltung nicht erreichbar: {exc.text}")
    me = await _account(db, me)
    email = str(me.get("email") or "").strip()
    if not email or not me.get("email_verified", True):
        raise HTTPException(400, "Für den Antrag braucht dein Konto eine bestätigte E-Mail-Adresse.")
    person = {
        "firstname": str(body.firstname or "").strip(), "lastname": str(body.lastname or "").strip(), "email": email,
        "phone": str(body.phone or "").strip(), "birth": body.birth or "", "address": str(body.address or "").strip(),
        "zip": str(body.zip or "").strip(), "town": str(body.town or "").strip(), "country_code": (body.country_code or "AT").upper()[:2],
    }
    consents = [{"code": c.code, "version": c.version, "granted_at": now_utc().isoformat()} for c in body.consents]
    problems = dolibarr_applications.validate_submission(bundle, person, body.type_id, consents, body.fields)
    if problems:
        raise HTTPException(422, " ".join(problems))
    oneoff = next((fee.get("oneoff") for fee in bundle["fees"] if fee["id"] == body.type_id), None)
    shirt_offer = await club_shirts.form_offer(db, oneoff)
    shirt_size = None
    if shirt_offer and body.shirt_size:
        try:
            shirt_size = club_shirts.clean_size(body.shirt_size, shirt_offer["sizes"])
        except club_shirts.ClubShirtError as exc:
            raise HTTPException(422, str(exc))
    app_id = new_id()
    doc = {
        "id": app_id, "user_id": me["id"], "external_id": dolibarr_applications.external_id_for(app_id), "source": "dolibarr",
        # Die Nachricht an den Verein kommt als `notes` (frei, ohne Mindestlänge) und geht als Notiz nach Dolibarr.
        "motivation": body.notes or body.motivation, "contribution_pref": None, "notes": None, "type_id": body.type_id,
        "type_label": next((fee["label"] for fee in bundle["fees"] if fee["id"] == body.type_id), None),
        "person": person, "fields": {code: str(value).strip() for code, value in body.fields.items() if str(value).strip()}, "consents": consents,
        "status": "submitting", "created_at": now_utc().isoformat(), "decided_at": None, "decided_by": None, "decision_note": None, "dolibarr": {"attempts": 0},
        **({"club_shirt": {"size": shirt_size, "oneoff": oneoff}} if shirt_offer else {}),
    }
    await db.membership_applications.insert_one(doc)
    doc.pop("_id", None)
    saved = await dolibarr_applications.submit(db, client, doc)
    if saved.get("status") == "failed":
        raise HTTPException(502, f"Die Mitgliederverwaltung hat den Antrag nicht angenommen ({saved.get('dolibarr', {}).get('error_text') or 'Fehler'}). Bitte Angaben prüfen und neu stellen.")
    if shirt_offer:
        try:
            await club_shirts.note_application(db, saved, size=shirt_size, oneoff=oneoff)
        except Exception:  # noqa: BLE001 - der Antrag gilt; das Shirt holt Finanzen notfalls von Hand nach
            logger.warning("[membership] Vereins-T-Shirt zum Antrag nicht vermerkt", exc_info=True)
    from services.discord_announcements import notify_board
    await notify_board("membership.application", "Ein neuer Antrag ist in der Mitgliederverwaltung eingegangen.")
    return dolibarr_applications.own_view(saved)


async def _withdraw_website_application(db, app: dict, actor_id: str, action: str, note: str | None = None) -> dict:
    """Ein Antrag ohne Dolibarr geht auf „Zurückgezogen“ - nur solange er offen ist."""
    now = now_utc().isoformat()
    changed = await db.membership_applications.update_one(
        {"id": app["id"], "status": "pending"},
        {"$set": {"status": "withdrawn", "withdrawn_at": now, "decided_at": now, "decided_by": actor_id, "decision_note": note}},
    )
    if changed.modified_count != 1:
        raise HTTPException(409, "Über diesen Antrag ist schon entschieden.")
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "actor_id": actor_id, "target_id": app["user_id"],
                                    "data": {"application_id": app["id"], **({"note": note} if note else {})}, "created_at": now})
    return await db.membership_applications.find_one({"id": app["id"]}, {"_id": 0})


class ShirtSize(BaseModel):
    size: str = Field(min_length=1, max_length=12)


@router.get("/membership/club-shirt")
async def own_club_shirt(me: dict = Depends(get_current_user)):
    """Das eigene Vereins-T-Shirt (#2963): Stand und Größe - ``null`` ohne Eintrag."""
    return {"club_shirt": await club_shirts.own_view(get_db(), me["id"])}


@router.put("/membership/club-shirt/size")
async def set_club_shirt_size(body: ShirtSize, me: dict = Depends(get_current_user)):
    """Größe angeben oder ändern, solange noch nicht bestellt. War die erste Beitragsrechnung schon bezahlt, wird jetzt
    bestellt."""
    db = get_db()
    try:
        await club_shirts.set_size(db, me["id"], body.size, actor_id=me["id"])
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except club_shirts.ShopConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except club_shirts.ShopError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"club_shirt": await club_shirts.own_view(db, me["id"])}


@router.post("/membership/apply/withdraw")
async def withdraw_application(me: dict = Depends(get_current_user)):
    """Zurückziehen, solange der Verein nicht entschieden hat (#328)."""
    db = get_db()
    app = await db.membership_applications.find_one({"user_id": me["id"], "status": {"$in": ["pending", "submitting", "failed"]}}, {"_id": 0}, sort=[("created_at", -1)])
    if not app:
        raise HTTPException(404, "Kein offener Antrag.")
    if not app.get("external_id"):
        # Antrag auf der Website (#2125): die Person zieht ihn selbst zurück, der Vorstand sieht ihn unter „Zurückgezogen“.
        return await _withdraw_website_application(db, app, me["id"], "membership.application_withdrawn")
    if app.get("status") in ("submitting", "failed"):
        now = now_utc().isoformat()
        await db.membership_applications.update_one({"id": app["id"]}, {"$set": {"status": "withdrawn", "withdrawn_at": now, "decided_at": now, "decided_by": me["id"]}})
        return dolibarr_applications.own_view(await db.membership_applications.find_one({"id": app["id"]}, {"_id": 0}))
    settings, client = await _application_client(db)
    if client is None:
        raise HTTPException(409, "Die Anbindung ist aus - bitte den Vorstand bitten, den Antrag in Dolibarr zurückzuziehen.")
    try:
        return dolibarr_applications.own_view(await dolibarr_applications.withdraw(db, client, app))
    except DolibarrError as exc:
        if exc.kind == "conflict":
            fresh = await dolibarr_applications.refresh(db, settings, client, app, force=True)
            raise HTTPException(409, "Der Verein hat schon entschieden." if fresh.get("status") != "pending" else "Der Antrag lässt sich gerade nicht zurückziehen.")
        raise HTTPException(503, f"Mitgliederverwaltung nicht erreichbar: {exc.text}")


@router.get("/membership/apply/me")
async def my_application(me: dict = Depends(get_current_user)):
    db = get_db()
    app = await db.membership_applications.find_one(
        {"user_id": me["id"]}, {"_id": 0}, sort=[("created_at", -1)])
    if app and app.get("external_id") and app.get("status") in ("pending", "submitting"):
        # Der eigene Stand: hängende Sendung gleich versuchen, offenen Antrag nachlesen (gedrosselt).
        settings, client = await _application_client(db)
        if client is not None:
            if app["status"] == "submitting":
                app = await dolibarr_applications.submit(db, client, app)
            if app.get("status") == "pending":
                app = await dolibarr_applications.refresh(db, settings, client, app)
        return dolibarr_applications.own_view(app)
    if app and app.get("external_id"):
        return dolibarr_applications.own_view(app)
    return app


@router.get("/membership/applications")
async def admin_list_applications(status: Optional[str] = None,
                                   me: dict = Depends(require_area("club"))):
    db = get_db()
    q: dict = {}
    if status:
        q["status"] = status
    apps = await db.membership_applications.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    # Anträge aus Dolibarr (#328): Stand und Mitgliedskarte, aber keine zweite Entscheidung auf der Website.
    settings = await load_dolibarr_settings(db)
    apps = [dolibarr_applications.admin_view(a, settings) for a in apps]
    for a in apps:
        a.pop("person", None)
    user_ids = [a["user_id"] for a in apps]
    users = {u["id"]: u for u in await db.users.find(
        {"id": {"$in": user_ids}},
        {"_id": 0, "id": 1, "username": 1, "display_name": 1, "email": 1, "avatar_url": 1}
    ).to_list(500)}
    for a in apps:
        u = users.get(a["user_id"], {})
        a["user_username"] = u.get("username")
        a["user_display_name"] = u.get("display_name")
        a["user_email"] = u.get("email")
        a["user_avatar_url"] = u.get("avatar_url")
    return apps


class DecisionBody(BaseModel):
    decision: Literal["approve", "reject"]
    note: Optional[str] = None


# Beitragswunsch im Antrag → Mitgliedsart. Mit einer Mitgliedsart samt Betrag (#1251) entscheidet deren Name.
PREF_TO_TYPE = {"full": "ordinary", "supporter": "supporting", "youth": "youth", "honorary": "honorary"}
TYPE_WORDS = (("unterstütz", "supporting"), ("förder", "supporting"), ("jugend", "youth"), ("ehren", "honorary"), ("gast", "guest"))


def _membership_type_of(app: dict) -> str:
    label = str(app.get("type_label") or "").lower()
    if app.get("type_id") or label:
        return next((kind for word, kind in TYPE_WORDS if word in label), "ordinary")
    return PREF_TO_TYPE.get(app.get("contribution_pref"), "ordinary")


@router.put("/membership/applications/{app_id}")
@router.patch("/membership/applications/{app_id}")
async def admin_decide_application(app_id: str, body: DecisionBody,
                                    me: dict = Depends(require_area("club"))):
    db = get_db()
    app = await db.membership_applications.find_one({"id": app_id})
    if not app:
        raise HTTPException(404, "Bewerbung nicht gefunden.")
    if app.get("external_id"):
        raise HTTPException(409, "Dieser Antrag liegt in der Mitgliederverwaltung (Dolibarr) - dort aufnehmen oder ablehnen; die Website übernimmt den Stand.")
    if app["status"] != "pending":
        raise HTTPException(400, "Bereits entschieden.")
    if body.decision == "approve":
        # Führt Dolibarr die Mitgliedschaft, käme der nächste Abgleich darüber - wie beim Ändern von Hand (#295).
        settings = await load_dolibarr_settings(db)
        if settings["mode"] == "live" and await verified_link(db, settings, app["user_id"]):
            raise HTTPException(409, "Diese Mitgliedschaft wird in Dolibarr geführt – dort aufnehmen; die Website übernimmt den Stand.")
    new_status = "approved" if body.decision == "approve" else "rejected"
    claimed = await db.membership_applications.update_one(
        {"id": app_id, "status": "pending"},
        {"$set": {
            "status": new_status,
            "decided_at": now_utc().isoformat(),
            "decided_by": me["id"],
            "decision_note": body.note,
        }},
    )
    if claimed.modified_count != 1:
        raise HTTPException(400, "Bereits entschieden.")
    if body.decision == "approve":
        # Derselbe Weg wie von Hand (#2125): Nummer nur beim ersten Mal, Art aus dem Antrag, Verlauf, Mitglieder-Erfolge.
        try:
            await upsert_membership(app["user_id"], me["id"], member_status="active", membership_type=_membership_type_of(app))
        except MemberNumberConflict as exc:
            # Ohne Mitgliedschaft bleibt der Antrag offen - nie „aufgenommen“ ohne Nummer und ohne Mail.
            await db.membership_applications.update_one({"id": app_id, "status": new_status}, {"$set": {"status": "pending", "decided_at": None, "decided_by": None, "decision_note": None}})
            raise HTTPException(409, str(exc))
        await db.memberships.update_one({"user_id": app["user_id"]}, {"$set": {"contribution_pref": app.get("contribution_pref")}})
        # Im stillen Modus (#2340) melden sich die Vereins-Stufen laut, Altansprüche still.
        await evaluate_user_progress(app["user_id"], announce={"club"})
        try:
            await evaluate_membership_badges(app["user_id"])
        except Exception:
            logger.warning("[achievements] Mitglieder-Erfolge für %s nicht ausgewertet", log_safe(app["user_id"]), exc_info=True)

    # Die Person erfährt es immer (#2125), die Verwaltung sieht, ob die Mail draußen ist.
    mail_state = membership_notices.FAILED
    try:
        from services.membership_decision_mail import queue_decision_mail
        u = await db.users.find_one(
            {"id": app["user_id"]},
            {"_id": 0, "id": 1, "email": 1, "display_name": 1, "username": 1},
        )
        mail_state = await membership_notices.honest_mail_state(
            await queue_decision_mail(u, approved=body.decision == "approve", note=body.note or "", application_id=app_id))
    except Exception:
        logger.warning("[membership] Mail zur Entscheidung über Bewerbung %s fehlgeschlagen", log_safe(app_id), exc_info=True)

    await db.audit_logs.insert_one({
        "id": new_id(),
        "action": f"membership.{body.decision}",
        "actor_id": me["id"], "target_id": app["user_id"],
        "data": {"application_id": app_id, "note": body.note},
        "created_at": now_utc().isoformat(),
    })
    return {**await db.membership_applications.find_one({"id": app_id}, {"_id": 0}), "mail": mail_state}


class AdminWithdrawBody(BaseModel):
    note: Optional[str] = Field(default=None, max_length=500)


@router.post("/membership/applications/{app_id}/withdraw")
async def admin_withdraw_application(app_id: str, body: AdminWithdrawBody | None = None, me: dict = Depends(require_area("club"))):
    """Der Vorstand zieht einen Website-Antrag zurück (#2125) - etwa, wenn die Person es so wünscht. Sie bekommt eine Meldung."""
    db = get_db()
    app = await db.membership_applications.find_one({"id": app_id}, {"_id": 0})
    if not app:
        raise HTTPException(404, "Bewerbung nicht gefunden.")
    if app.get("external_id"):
        raise HTTPException(409, "Dieser Antrag liegt in der Mitgliederverwaltung (Dolibarr) - dort zurückziehen; die Website übernimmt den Stand.")
    note = ((body.note if body else None) or "").strip() or None
    saved = await _withdraw_website_application(db, app, me["id"], "membership.application_withdrawn_by_board", note)
    await membership_notices.tell_person(app["user_id"], "Deine Mitgliedsbewerbung wurde zurückgezogen", f"Der Vorstand hat deine Bewerbung zurückgezogen. {note or ''}".strip(), "/membership/apply",
                                         push_body=f"Der Vorstand hat deine Bewerbung zurückgezogen. {membership_notices.first_sentence(note)}".strip())
    return saved
