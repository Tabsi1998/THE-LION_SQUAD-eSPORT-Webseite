"""Dolibarr-Anbindung (#316, #295, #297, #330): Verwaltung, Zuordnungen, Webhook.

Wer was sieht:
- **System** (Club-Admin, Superadmin): Verbindung und API-Schlüssel. Der
  Schlüssel kommt nie zurück, nur „gespeichert“.
- **Vereinsverwaltung**: Stand des Abgleichs, Zuordnungen Konto ↔ Mitglied,
  Vorschau der Umstellung. Das sind Mitgliederdaten - die Redaktion und die
  Turnierleitung sehen nichts davon.
- **Superadmin**: die Freigabe „Funktion → Bereich“, weil sie Rechte vergibt.
- Die betroffene Person: den eigenen Stand unter `/api/membership/me`.
"""
from __future__ import annotations

import re

import hmac
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from auth import get_current_user, require_area, require_super
from database import get_db
from models import new_id, now_utc
from services.dolibarr_billing import (ONSITE_CARD_FIELD, ONSITE_CASH_FIELD, DEFAULT_MODE_CODE, DEFAULT_PDF_LANG, DEFAULT_TAX_RATES, DEFAULT_TERM_CODE, PDF_LANGS, SHOP_TERM_FIELD, TERM_FIELDS, pdf_lang,
                                       shop_payment_term, tax_confirmed, tax_rate_for, terms_complete)
from services.dolibarr_client import (
    ENVIRONMENTS, MODES, SETTINGS_ID, DolibarrClient, DolibarrError, capabilities_for, clean_base_url, load_settings,
    write_capable,
)
from services.dolibarr_links import OPEN_STATUSES, LinkConflict, close_link, link_for_user, note_candidate, verify_link
from services.dolibarr_policy import DERIVABLE_AREAS, areas_from_functions, clean_policy_map, policy_active
from services import dolibarr_identity, dolibarr_participations, payment_qr, vereine_webhooks
from services.dolibarr_sync import DEFAULT_FIELD_MAP, FIELD_MAP_COLUMNS, STATE_ID, apply_summary, migration_preview, queue_member, run_sync, sync_state
from services.log_safe import log_safe
from services.membership_service import VALID_TYPES
from services.permissions import user_has_area
from services.rate_limit import enforce_rate_limit
from services.secret_store import decrypt_secret, encrypt_secret, secret_is_configured
from services.date_text import as_utc

admin_router = APIRouter(prefix="/api/admin/dolibarr", tags=["dolibarr-admin"])
public_router = APIRouter(prefix="/api/integrations/dolibarr", tags=["dolibarr"])
member_router = APIRouter(prefix="/api/membership/dolibarr", tags=["membership"])


async def _audit(actor_id: str | None, action: str, target_id: str, data: dict | None = None):
    await get_db().audit_logs.insert_one({
        "id": new_id(), "action": action, "actor_id": actor_id, "target_id": target_id,
        "data": data or {}, "created_at": now_utc().isoformat(),
    })


def _error(exc: DolibarrError) -> HTTPException:
    return HTTPException(502, f"Dolibarr: {exc.text}")


def _vienna_moment(value) -> str:
    """Gespeichert wird UTC; die Stand-Zeile liest ein Mensch in Tirol (#2131)."""
    if not value:
        return ""
    from services.date_text import format_moment
    moment = as_utc(value)
    return format_moment(moment) if moment else str(value)


# ---------------------------------------------------------------- Stand (Vereinsverwaltung und System)

async def _statutes_feature(db, branding: dict, facts: dict) -> tuple[bool, str]:
    """„Statuten öffentlich“ (#1252): an oder aus und - wenn an - was die Vorstandsseite gerade zeigt."""
    from routes.contact_board_routes import statutes_document

    if branding.get("statutes_public") is False:
        return False, "aus – die Statuten stehen nur im Mitgliederbereich"
    if branding.get("legal_from_dolibarr"):
        statutes = facts.get("statutes") if isinstance(facts.get("statutes"), dict) else None
        current = (statutes or {}).get("current") or {}
        if not statutes:
            return False, "an · aus Dolibarr noch nicht gelesen – es erscheint noch nichts"
        if statutes.get("state") == "not_published":
            return False, "an · im Vereinsmodul nicht für die Öffentlichkeit freigegeben – es erscheint nichts"
        if current:
            return True, f"an · Fassung {current.get('version')} aus Dolibarr freigegeben"
        return False, "an · in Dolibarr gilt gerade keine Fassung"
    doc = await statutes_document(db)
    if not doc:
        return False, "an · kein Dokument der Kategorie „Statuten“ unter Verwaltung → Dokumente"
    return True, f"an · Dokument „{doc.get('title') or 'Statuten'}“ aus Verwaltung → Dokumente"


async def _features(db, settings: dict) -> list[dict]:
    """Was Dolibarr auf der Website übernimmt - je Funktion: an oder aus, und wo der Schalter liegt.
    Der Betreiber wollte das an einer Stelle sehen, weil die Schalter über mehrere Seiten verteilt sind."""
    from services import club_facts, dolibarr_sponsors
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "legal_from_dolibarr": 1, "channels_from_dolibarr": 1, "statutes_public": 1}) or {}
    source = await dolibarr_sponsors.load_source_settings(db)
    facts = await club_facts.snapshot(db)
    mode = settings.get("mode") or "off"
    live = mode == "live"
    connection = "/admin/dolibarr?tab=connection"
    # Ein Ort für alle Schalter (#510): wer eine Funktion an- oder ausschalten will, tut es unter Dolibarr → Funktionen.
    features_tab = "/admin/dolibarr?tab=features"
    state = await sync_state(db)
    # Vereinsakte ohne Einladungscode (#531): Modul ab 1.4.0 und das Recht „im Namen jedes Mitglieds handeln“.
    member_mode = dolibarr_identity.module_supports_member_id(state)
    member_access = state.get("member_access") or {}
    if not live:
        member_state = "erst im Modus Live"
    elif not member_mode:
        member_state = f"Modul {state.get('module_version') or '–'} – braucht Vereine 1.4.0; bis dahin Einladungscode"
    elif member_access.get("ok") is False:
        member_state = f"Recht fehlt · seit {_vienna_moment(member_access.get('at'))}"
    else:
        member_state = "an (bestätigte Zuordnung reicht)"
    # Mitgliederverzeichnis aus der Einwilligung (#410 Nachtrag): eigener Code oder der des Moduls fürs Website-Profil.
    directory_code = str(settings.get("directory_consent_code") or (await sync_state(db)).get("website_profile_consent") or "").strip()
    directory_entries = await db.club_member_profiles.count_documents({"source": "dolibarr"})
    # Ohne Website-Konto (#505): die Karte kommt aus der Vereinsakte allein, das Konto verknüpft der Vorstand später.
    directory_without_account = await db.club_member_profiles.count_documents({"source": "dolibarr", "user_id": None})
    facts_state = "an" if branding.get("legal_from_dolibarr") else "aus"
    if facts.get("fetched_at"):
        facts_state += f" · Stand {_vienna_moment(facts['fetched_at'])}"
    elif mode != "off":
        facts_state += " · noch nie gelesen (Rechtliches → „Jetzt nachlesen“)"
    mode_state = {"live": "Modus Live", "preview": "Modus Vorschau (liest, übernimmt nichts)", "off": "aus"}.get(mode, mode)
    # Teilnahmen in die Akte (#847): eigener Schalter, ab Vereine 1.8.0; die Zeile zeigt den letzten Lauf und Abgelehntes.
    participations = await dolibarr_participations.admin_view(db, settings)
    participations_on = bool(settings.get("participations_enabled"))
    participations_module = dolibarr_identity.parse_version(state.get("module_version")) >= dolibarr_participations.MIN_VERSION
    participations_last = participations.get("last_run") or {}
    if not participations_on:
        participations_state = "aus"
    elif not live:
        participations_state = "Schalter an, wirkt erst im Modus Live"
    elif not participations_module:
        participations_state = f"Modul {state.get('module_version') or '–'} – braucht Vereine 1.8.0"
    elif participations_last.get("error"):
        participations_state = f"Fehler: {participations_last.get('text') or participations_last.get('error')}"
    else:
        participations_state = f"an · {participations['sent']} gemeldet" + (f", {participations['failed_total']} abgelehnt" if participations["failed_total"] else "")
    statutes_on, statutes_state = await _statutes_feature(db, branding, facts)
    signed_source = vereine_webhooks.secret_source(settings)
    legacy_active = vereine_webhooks.legacy_enabled(settings) and secret_is_configured(settings.get("webhook_token"))
    return [
        {"key": "members", "label": "Mitgliedschaft, Beitrag und Funktionen aus Dolibarr", "enabled": live, "state": mode_state,
         "hint": "Gilt für Konten mit bestätigter Zuordnung (Reiter Zuordnungen und Umstellung).", "where": connection, "where_label": "Verbindung → Modus"},
        {"key": "club_facts", "label": "Vereinsdaten, Obmann und Vorstand aus Dolibarr", "enabled": bool(branding.get("legal_from_dolibarr")), "state": facts_state,
         "hint": "Impressum, Kontakt, Datenschutz, „Über uns“ und die Vorstandsseite nehmen Name, ZVR, Anschrift, Telefon, Obmann und die Vorstandsfunktionen aus dem Vereinsmodul (stündlich); Namen nur mit Einwilligung.",
         "switch": {"on": bool(branding.get("legal_from_dolibarr"))}, "where": features_tab, "where_label": "Dolibarr → Funktionen"},
        {"key": "channels", "label": "Kanäle des Vereins aus Dolibarr (Footer, Suchmaschinen)", "enabled": bool(branding.get("channels_from_dolibarr")),
         "state": "an" if branding.get("channels_from_dolibarr") else "aus",
         "hint": "Discord, Instagram, YouTube usw. kommen aus dem Vereinsmodul (Einrichtung → Vereine → Kanäle und Konten) statt aus der Liste unter Einstellungen → Socials.",
         "switch": {"on": bool(branding.get("channels_from_dolibarr"))}, "where": features_tab, "where_label": "Dolibarr → Funktionen"},
        {"key": "statutes", "label": "Statuten öffentlich auf „Vorstand“", "enabled": statutes_on, "state": statutes_state,
         "hint": "Die geltende Fassung als PDF für alle – mit „Vereinsdaten aus Dolibarr“ nur, was der Verein im Vereinsmodul für die "
                 "Öffentlichkeit freigibt (Einrichtung → Statuten), sonst das Dokument der Kategorie „Statuten“ unter Verwaltung → Dokumente. "
                 "Aus: die Statuten stehen nur im Mitgliederbereich.",
         "switch": {"on": branding.get("statutes_public") is not False}, "where": features_tab, "where_label": "Dolibarr → Funktionen"},
        {"key": "sponsors", "label": "Sponsoren und Partner aus Dolibarr", "enabled": bool(source.get("from_dolibarr")), "state": "an" if source.get("from_dolibarr") else "aus",
         "hint": "Geschäftspartner in den Kategorien Sponsor und Partner; Unterkategorie = Stufe bzw. Art, Laufzeit aus den Zusatzfeldern "
                 "laufzeit_von und laufzeit_bis (Typ Datum; ältere Codes sponsor_start/sponsor_end gelten weiter). Ehemalige rutschen von selbst nach unten.",
         "switch": {"on": bool(source.get("from_dolibarr"))}, "where": features_tab, "where_label": "Dolibarr → Funktionen"},
        {"key": "applications", "label": "Beitrittsanträge nach Dolibarr", "enabled": live and bool(settings.get("applications_enabled")),
         "state": "an" if live and settings.get("applications_enabled") else ("Haken gesetzt, wirkt erst im Modus Live" if settings.get("applications_enabled") else "aus"),
         "hint": "Braucht in Dolibarr das API-Recht „Beitrittsanträge über die API anlegen“ und die Pflichtfelder unter Einrichtung › Vereine › Mitgliedsantrag.",
         "switch": {"on": bool(settings.get("applications_enabled"))}, "where": features_tab, "where_label": "Dolibarr → Funktionen"},
        {"key": "consents", "label": "Einwilligungen unter „Meine Mitgliedschaft“", "enabled": live, "state": "an (Modus Live)" if live else "erst im Modus Live",
         "hint": "Läuft von selbst mit Vereinsmodul ab 0.8.0; das API-Recht für Beitrittsanträge deckt es mit ab.",
         "where": connection, "where_label": "Verbindung → Modus"},
        {"key": "member_access", "label": "Vereinsakte ohne Einladungscode (Unterlagen, eigene Daten, Website-Profil)",
         "enabled": live and member_mode and member_access.get("ok") is not False, "state": member_state,
         "hint": f"Ab Vereinsmodul 1.4.0 reicht die bestätigte Zuordnung des Kontos; der API-Benutzer der Website braucht in Dolibarr das Recht „{dolibarr_identity.MEMBER_RIGHT_LABEL}“. Fehlt eines davon, bleibt der Einladungscode (Einrichtung → Externe Identitäten) der Weg.",
         "where": "/admin/dolibarr?tab=links", "where_label": "Dolibarr → Zuordnungen"},
        {"key": "directory", "label": "Mitgliederverzeichnis und Profile aus Dolibarr", "enabled": live and bool(directory_code),
         "state": (f"Einwilligung „{directory_code}“{' (aus dem Modul)' if directory_code and not settings.get('directory_consent_code') else ''} · "
                   f"{directory_entries} Einträge aus Dolibarr" + (f", davon {directory_without_account} ohne Konto" if directory_without_account else "")) if live and directory_code else ("erst im Modus Live" if directory_code else "aus (keine Einwilligung gewählt)"),
         "hint": "Wer in Dolibarr dieser Einwilligung zugestimmt hat, bekommt sein Vereinsprofil von selbst; Gamertag, Kurztext, Spiele und Foto kommen von der Mitgliedskarte (Reiter Verein), wenn sie dort gepflegt sind. Widerruf nimmt den Eintrag offline.",
         "switch": {"on": live and bool(directory_code), "kind": "select"}, "where": features_tab, "where_label": "Dolibarr → Funktionen"},
        {"key": "participations", "label": "Teilnahmen in die Mitgliederakte (Check-ins, Turniere und Helferdienste)",
         "enabled": live and participations_on and participations_module and not participations_last.get("error"), "state": participations_state,
         "hint": "Besuchte Vereinsevents (Check-in) und gespielte Turniere stehen beim Mitglied in Dolibarr – nur für Konten mit bestätigter Zuordnung, "
                 "nie für Gäste. Dazu geleistete Dienste aus dem Dienstplan der Website mit Stunden; Helferdienste aus dem "
                 "Dolibarr-Helferaufruf trägt das Vereinsmodul selbst ein. Braucht Vereine 1.8.0 und in Dolibarr das Recht "
                 f"„{dolibarr_participations.RIGHT_LABEL}“.",
         "switch": {"on": participations_on}, "where": features_tab, "where_label": "Dolibarr → Funktionen", "participations": participations},
        {"key": "invoices", "label": "Rechnungen und Geschäftspartner in Dolibarr anlegen", "enabled": bool(settings.get("write_enabled")), "state": "an" if settings.get("write_enabled") else "aus",
         "hint": "Schreibzugriff einschalten; Belege werden erst mit vollständigen Konditionen und geprüften Steuersätzen von selbst freigegeben.",
         "switch": {"on": bool(settings.get("write_enabled")), "system_only": True}, "where": features_tab, "where_label": "Dolibarr → Funktionen"},
        {"key": "webhook", "label": "Benachrichtigung aus Dolibarr (signierter Webhook)", "enabled": signed_source is not None,
         "state": {"env": "eingerichtet (Server-Umgebung)", "settings": "eingerichtet"}.get(signed_source or "", "aus (Abgleich alle 10 Minuten)"),
         "hint": f"Dolibarr meldet Änderungen sofort, sonst holt der Abgleich alle 10 Minuten auf. Im Vereinsmodul unter Einrichtung → Vereine → "
                 f"Webhooks die Adresse {vereine_webhooks.PATH} eintragen; Schlüssel-Kennung und Geheimnis trägt „System“ unter Verbindung → "
                 f"Signierter Webhook ein oder hinterlegt sie in der Server-Umgebung ({vereine_webhooks.SECRETS_ENV}), die bei gleicher Kennung Vorrang hat.",
         "where": connection, "where_label": "Verbindung → Signierter Webhook"},
        {"key": "legacy_webhook", "label": "Alter Webhook-Weg (Token in der Adresse)", "enabled": legacy_active,
         "state": "an" if legacy_active else ("abgeschaltet" if not vereine_webhooks.legacy_enabled(settings) else "aus (kein Token)"),
         "hint": "Bleibt nur bis zur Umstellung auf signierte Webhooks. Erst im Vereinsmodul den signierten Webhook einrichten, dann hier abschalten.",
         "switch": {"on": vereine_webhooks.legacy_enabled(settings), "system_only": True}, "where": features_tab, "where_label": "Dolibarr → Funktionen"},
    ]


@admin_router.get("/status")
async def dolibarr_status(me: dict = Depends(require_area("club", "system"))):
    db = get_db()
    settings = await load_settings(db)
    state = await sync_state(db)
    links = {}
    async for row in db.dolibarr_links.aggregate([{"$group": {"_id": "$status", "n": {"$sum": 1}}}]):
        links[row["_id"]] = row["n"]
    unmapped = await db.memberships.count_documents({"source": "dolibarr", "dolibarr.type_unmapped": True})
    policy = settings.get("function_policy") or {}
    signed_webhook = {"configured": vereine_webhooks.secret_source(settings) is not None,
                      "source": vereine_webhooks.secret_source(settings), "path": vereine_webhooks.PATH}
    if await user_has_area(me, "system"):
        # Die Felder unter Verbindung (#2131): die Kennung zum Wiedererkennen, vom Geheimnis nur, ob eines gespeichert ist.
        signed_webhook.update({"key_id": str(settings.get("signed_webhook_key_id") or ""), "secret_stored": secret_is_configured(settings.get("signed_webhook_secret"))})
    return {
        "mode": settings["mode"],
        "environment": settings["environment"],
        "instance": settings.get("instance") or "",
        "entity": settings.get("entity") or 1,
        "base_url": settings.get("base_url") or "",
        "api_key_configured": secret_is_configured(settings.get("api_key")),
        "write_api_key_configured": secret_is_configured(settings.get("write_api_key")),
        "write_enabled": bool(settings.get("write_enabled")),
        "write_capable": write_capable(settings),
        "invoice_auto_validate": bool(settings.get("invoice_auto_validate")),
        # Steuersätze (#322): was je Profil auf den Beleg käme - und ob das jemand bestätigt hat.
        "tax_rates": {profile: tax_rate_for(settings, profile) for profile in DEFAULT_TAX_RATES},
        "tax_confirmed": {"at": settings.get("tax_confirmed_at"), "by": settings.get("tax_confirmed_by_name")} if settings.get("tax_confirmed_at") else None,
        # Konditionen (#370): ohne die drei bleibt jeder Beleg Entwurf.
        "invoice_terms": invoice_terms_view(settings),
        "webhook_configured": secret_is_configured(settings.get("webhook_token")),
        # Signierte Webhooks (#1540): ob ein Geheimnis da ist und woher - nie das Geheimnis selbst.
        "signed_webhook": signed_webhook,
        "legacy_webhook_enabled": vereine_webhooks.legacy_enabled(settings),
        "auto_link_verified_email": bool(settings.get("auto_link_verified_email")),
        "applications_enabled": bool(settings.get("applications_enabled")),
        "applications_coupled": settings["mode"] == "live" and bool(settings.get("applications_enabled")),
        "type_map": settings.get("type_map") or {},
        "website_types": sorted(VALID_TYPES),
        # Mitgliederverzeichnis aus der Einwilligung (#410 Nachtrag): welcher Einwilligungscode den Eintrag steuert.
        "directory_consent_code": settings.get("directory_consent_code") or "",
        # Feldzuordnung fürs Verzeichnis (Vereine 1.2): welcher Feldcode in Gamertag, Kurztext, Spiele, Plattformen landet.
        "directory_field_map": {**DEFAULT_FIELD_MAP, **{k: v for k, v in (settings.get("directory_field_map") or {}).items() if k in FIELD_MAP_COLUMNS}},
        "website_profile_fields": state.get("website_profile_fields") or [],
        "sync": state,
        "links": links,
        "open_links": sum(links.get(status, 0) for status in OPEN_STATUSES),
        "members_led_by_dolibarr": await db.memberships.count_documents({"source": "dolibarr"}),
        "unmapped_types": unmapped,
        "features": await _features(db, settings),
        "policy": {
            "active": policy_active(settings), "version": policy.get("version"), "map": policy.get("map") or {},
            "approved_at": policy.get("approved_at"), "derivable_areas": list(DERIVABLE_AREAS),
        },
    }


def invoice_terms_view(settings: dict) -> dict:
    """Die Rechnungskonditionen (#370) und die Sprache der PDFs (#840) - für Dolibarr → Stand und die Rechnungsangaben
    der Finanzübersicht (#1358)."""
    return {
        "payment_term_id": settings.get("invoice_payment_term_id") or None,
        # Shop (#1717): eigenes Zahlungsziel (Vorgabe 14 Tage wie an der Kasse); ohne bleibt jeder Shop-Beleg Entwurf.
        "shop_payment_term_id": shop_payment_term(settings),
        "payment_mode_id": settings.get("invoice_payment_mode_id") or None,
        "bank_account_id": settings.get("invoice_bank_account_id") or None,
        # Startgeld vor Ort (#2869): Kassakonto für bar, Konto für Karte (ohne Angabe das Bankkonto oben).
        "onsite_cash_account_id": settings.get(ONSITE_CASH_FIELD) or None,
        "onsite_card_account_id": settings.get(ONSITE_CARD_FIELD) or None,
        "complete": terms_complete(settings),
        # Zahlungs-QR-Code bei Rechnungen (#1244): an (Vorgabe) oder aus - steht beim Bankkonto, aus dem er entsteht.
        "payment_qr": payment_qr.enabled(settings),
        # Sprache der Rechnungs-PDFs (#840) - ohne Angabe käme bei „automatisch“ in Dolibarr ein englisches PDF.
        "pdf_lang": pdf_lang(settings),
        "pdf_langs": [{"code": code, "label": label} for code, label in PDF_LANGS.items()],
    }


def invoice_details_view(settings: dict) -> dict:
    """Was der Kassier unter Finanzübersicht → Rechnungsangaben sieht (#1358) - ohne Adresse, Schlüssel oder Modus."""
    return {
        "connected": settings.get("mode") != "off",
        "write_enabled": bool(settings.get("write_enabled")),
        "write_capable": write_capable(settings),
        "invoice_auto_validate": bool(settings.get("invoice_auto_validate")),
        "tax_rates": {profile: tax_rate_for(settings, profile) for profile in DEFAULT_TAX_RATES},
        "tax_confirmed": {"at": settings.get("tax_confirmed_at"), "by": settings.get("tax_confirmed_by_name")} if settings.get("tax_confirmed_at") else None,
        "terms": invoice_terms_view(settings),
    }


# Die Felder, die der Kassier selbst pflegt (#1358) - alle anderen Dolibarr-Einstellungen bleiben beim System.
INVOICE_DETAIL_FIELDS = (*TERM_FIELDS, SHOP_TERM_FIELD, ONSITE_CASH_FIELD, ONSITE_CARD_FIELD, "invoice_payment_qr", "invoice_pdf_lang", "tax_confirmed", "invoice_auto_validate")


def apply_invoice_updates(data: dict, current: dict, me: dict, updates: dict) -> None:
    """Rechnungsangaben prüfen und in ``updates`` schreiben - derselbe Weg für System (Verbindung) und Finanzen
    (Rechnungsangaben). Zahlungsziel, Zahlungsart, Bankkonto, Sprache der PDFs, „Steuersätze geprüft“ und „Rechnungen
    gleich freigeben“."""
    for key in (*TERM_FIELDS, SHOP_TERM_FIELD, ONSITE_CASH_FIELD, ONSITE_CARD_FIELD):
        if key in data:
            updates[key] = int(data[key]) if data[key] else None
    if "invoice_payment_qr" in data and data["invoice_payment_qr"] is not None:
        updates["invoice_payment_qr"] = bool(data["invoice_payment_qr"])
    if "invoice_payment_qr" in updates or "invoice_bank_account_id" in updates:
        payment_qr.forget()   # Schalter oder Konto neu: sofort wirksam, nicht erst nach dem kurzen Zwischenstand
    if "invoice_pdf_lang" in data:
        value = DEFAULT_PDF_LANG if data["invoice_pdf_lang"] is None else data["invoice_pdf_lang"]
        if value not in PDF_LANGS:
            raise HTTPException(400, "Diese Sprache gibt es für Rechnungs-PDFs nicht.")
        updates["invoice_pdf_lang"] = value
    if "tax_confirmed" in data:
        if data["tax_confirmed"]:
            updates["tax_confirmed_at"] = now_utc().isoformat()
            updates["tax_confirmed_by"] = me["id"]
            updates["tax_confirmed_by_name"] = str(me.get("display_name") or me.get("username") or "")
        else:
            updates["tax_confirmed_at"] = None
            updates["tax_confirmed_by"] = None
            updates["tax_confirmed_by_name"] = None
            # Ohne bestätigte Steuersätze gibt die Website nichts mehr von selbst frei.
            if current.get("invoice_auto_validate"):
                updates["invoice_auto_validate"] = False
    if "invoice_auto_validate" in data:
        if data["invoice_auto_validate"] and not terms_complete({**current, **updates}):
            raise HTTPException(400, "Zum automatischen Freigeben braucht es Zahlungsziel, Zahlungsart und Bankkonto (unten eintragen).")
        if data["invoice_auto_validate"] and not tax_confirmed({**current, **updates}):
            raise HTTPException(400, "Zum automatischen Freigeben müssen die Steuersätze bestätigt sein (Haken „Steuersätze geprüft“).")
        updates["invoice_auto_validate"] = bool(data["invoice_auto_validate"])


# ---------------------------------------------------------------- Vereinsdaten und Vorstand (#326)

@admin_router.get("/public")
async def dolibarr_public(me: dict = Depends(require_area("club", "system"))):
    """Für den Reiter Rechtliches: was Dolibarr über den Verein und den Vorstand liefert, Stand und Fehler."""
    from services import club_facts
    db = get_db()
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "legal_from_dolibarr": 1}) or {}
    return await club_facts.admin_view(db, branding)


@admin_router.post("/public/refresh")
async def dolibarr_public_refresh(me: dict = Depends(require_area("club", "system"))):
    """Jetzt nachlesen statt beim stündlichen Job - nur lesen."""
    from services import club_facts
    db = get_db()
    settings = await load_settings(db)
    if settings.get("mode") == "off":
        raise HTTPException(409, "Dolibarr ist nicht angebunden.")
    try:
        client = DolibarrClient(settings)
    except DolibarrError as exc:
        raise HTTPException(503, f"Dolibarr: {exc.text}")
    result = await club_facts.refresh(db, settings, client)
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "legal_from_dolibarr": 1}) or {}
    return {**result, "view": await club_facts.admin_view(db, branding)}


# ---------------------------------------------------------------- Sponsoren und Partner (#405)

class SponsorSourceUpdate(BaseModel):
    from_dolibarr: bool | None = None
    sponsor_category: str | None = Field(None, max_length=80)
    partner_category: str | None = Field(None, max_length=80)


@admin_router.get("/sponsors")
async def dolibarr_sponsors(me: dict = Depends(require_area("content", "system"))):
    """Für den Block „Aus Dolibarr“ auf den Sponsoren- und Partnerseiten: Schalter, Kategorien, Stand, Fehler."""
    from services import dolibarr_sponsors
    return await dolibarr_sponsors.admin_view(get_db())


async def _set_sponsor_source(db, me: dict, updates: dict) -> dict:
    """Schalter und Kategorienamen. Einschalten liest sofort nach, damit die Listen nicht eine Stunde leer bleiben."""
    from services import dolibarr_sponsors
    current = await dolibarr_sponsors.load_source_settings(db)
    for key in ("sponsor_category", "partner_category"):
        if key in updates and not str(updates[key]).strip():
            raise HTTPException(422, "Der Kategoriename darf nicht leer sein.")
    merged = dolibarr_sponsors.normalize_settings({**current, **updates})
    if merged["from_dolibarr"] and not current["from_dolibarr"]:
        settings = await load_settings(db)
        if settings.get("mode") == "off":
            raise HTTPException(409, "Dolibarr ist nicht angebunden (Finanzen → Dolibarr-Anbindung).")
    await db.settings.update_one({"id": dolibarr_sponsors.SETTINGS_ID}, {"$set": {"id": dolibarr_sponsors.SETTINGS_ID, **merged}}, upsert=True)
    changed = sorted(key for key in merged if merged[key] != current[key])
    if changed:
        await _audit(me.get("id"), "dolibarr.sponsor_source", dolibarr_sponsors.SETTINGS_ID, {"changed": changed, "from_dolibarr": merged["from_dolibarr"]})
    result = None
    if merged["from_dolibarr"] and changed:
        settings = await load_settings(db)
        if settings.get("mode") != "off":
            try:
                result = await dolibarr_sponsors.refresh(db, DolibarrClient(settings), source=merged)
            except DolibarrError as exc:
                result = {"ok": False, "kind": exc.kind, "text": exc.text}
    return {"ok": True, "result": result, "view": await dolibarr_sponsors.admin_view(db)}


@admin_router.patch("/sponsors")
async def update_sponsor_source(body: SponsorSourceUpdate, me: dict = Depends(require_area("content", "system"))):
    updates = {key: value for key, value in body.model_dump(exclude_unset=True).items() if value is not None}
    return await _set_sponsor_source(get_db(), me, updates)


@admin_router.post("/sponsors/refresh")
async def dolibarr_sponsors_refresh(me: dict = Depends(require_area("content", "system"))):
    """Jetzt nachlesen statt beim stündlichen Job - nur lesen aus Dolibarr, schreiben nur in die eigenen Listen."""
    from services import dolibarr_sponsors
    db = get_db()
    source = await dolibarr_sponsors.load_source_settings(db)
    if not source["from_dolibarr"]:
        raise HTTPException(409, "Der Schalter „Sponsoren und Partner aus Dolibarr“ ist aus.")
    settings = await load_settings(db)
    if settings.get("mode") == "off":
        raise HTTPException(409, "Dolibarr ist nicht angebunden.")
    try:
        client = DolibarrClient(settings)
    except DolibarrError as exc:
        raise HTTPException(503, f"Dolibarr: {exc.text}")
    result = await dolibarr_sponsors.refresh(db, client, source=source)
    return {**result, "view": await dolibarr_sponsors.admin_view(db)}


# ---------------------------------------------------------------- Verbindung (System)

class DolibarrSettingsUpdate(BaseModel):
    mode: str | None = None
    environment: str | None = None
    base_url: str | None = Field(None, max_length=300)
    api_key: str | None = Field(None, max_length=300)
    # Schreibzugriff (#316): eigener Schlüssel eines Dolibarr-Benutzers mit Rechten auf Kunden
    # und Rechnungen - getrennt vom Lese-Schlüssel, getrennt einschaltbar.
    write_api_key: str | None = Field(None, max_length=300)
    write_enabled: bool | None = None
    # Rechnungen gleich freigeben - oder als Entwurf zur Prüfung lassen (sichere Erstinbetriebnahme, #317).
    invoice_auto_validate: bool | None = None
    # Steuersätze bestätigt (#322): Voraussetzung fürs automatische Freigeben; wer und wann wird gemerkt.
    tax_confirmed: bool | None = None
    # Konditionen (#370): Dolibarr-Nummern aus den Wörterbüchern und der Kontenliste; 0 löscht.
    invoice_payment_term_id: int | None = Field(None, ge=0, le=999999)
    invoice_payment_mode_id: int | None = Field(None, ge=0, le=999999)
    invoice_bank_account_id: int | None = Field(None, ge=0, le=999999)
    # Startgeld vor Ort (#2869).
    onsite_cash_account_id: int | None = Field(None, ge=0, le=999999)
    onsite_card_account_id: int | None = Field(None, ge=0, le=999999)
    # Zahlungsziel nur für Shop-Rechnungen (#1717) - ohne bleibt jeder Shop-Beleg Entwurf.
    invoice_shop_payment_term_id: int | None = Field(None, ge=0, le=999999)
    # Zahlungs-QR-Code bei Rechnungen (#1244): Vorgabe an.
    invoice_payment_qr: bool | None = None
    # Sprache der Rechnungs-PDFs (#840): ein Code aus PDF_LANGS, "" = wie in Dolibarr eingestellt.
    invoice_pdf_lang: str | None = Field(None, max_length=10)
    instance: str | None = Field(None, max_length=60)
    entity: int | None = Field(None, ge=1, le=9999)
    auto_link_verified_email: bool | None = None
    # Beitrittsanträge nach Dolibarr (#328): nur im Modus „live“ wirksam; aus = Antrag und Entscheidung auf der Website.
    applications_enabled: bool | None = None
    type_map: dict[str, str] | None = None
    directory_consent_code: str | None = Field(None, max_length=60)
    directory_field_map: dict[str, str] | None = None
    # Teilnahmen in die Mitgliederakte (#847): Check-ins und Turniere; ab dem Einschalten, Älteres per Nachzug.
    participations_enabled: bool | None = None
    # Signierte Webhooks (#1540): Schlüssel-Kennung und Geheimnis aus dem Vereinsmodul; das Geheimnis kommt nie zurück.
    signed_webhook_key_id: str | None = Field(None, max_length=64)
    signed_webhook_secret: str | None = Field(None, max_length=300)
    # Der ältere Webhook-Weg: bis zur Umstellung an, danach abschalten.
    legacy_webhook_enabled: bool | None = None


@admin_router.get("/consent-texts")
async def dolibarr_consent_texts(me: dict = Depends(require_area("club", "system"))):
    """Die Einwilligungstexte des Vereins (Code, Bezeichnung) - für die Auswahl, welche das Verzeichnis steuert. Auch für
    die Vereinsverwaltung (#2131): sie stellt die Auswahl unter Funktionen ein. Scheitert das Lesen, sagt ``text`` warum."""
    settings = await load_settings(get_db())
    if settings.get("mode") == "off":
        return []
    try:
        texts = await DolibarrClient(settings).consent_texts()
    except DolibarrError as exc:
        return {"error": exc.kind, "text": exc.text, "texts": []}
    return [{"code": str(t.get("code") or ""), "label": str(t.get("label") or t.get("code") or ""), "version": t.get("version")} for t in texts if t.get("code")]


@admin_router.put("/settings")
async def update_dolibarr_settings(body: DolibarrSettingsUpdate, me: dict = Depends(require_area("system"))):
    db = get_db()
    current = await load_settings(db)
    updates: dict = {}
    data = body.model_dump(exclude_unset=True)
    if "environment" in data:
        if data["environment"] not in ENVIRONMENTS:
            raise HTTPException(400, "Umgebung ist „test“ oder „production“.")
        updates["environment"] = data["environment"]
    environment = updates.get("environment", current["environment"])
    if "base_url" in data:
        try:
            updates["base_url"] = clean_base_url(data["base_url"], environment=environment) if data["base_url"] else ""
        except DolibarrError as exc:
            raise HTTPException(400, exc.text)
    elif "environment" in updates and current.get("base_url"):
        try:
            clean_base_url(current["base_url"], environment=environment)
        except DolibarrError:
            raise HTTPException(400, "Die gespeicherte Adresse ist für diese Umgebung nicht zulässig (https nötig).")
    # Nur bei neuer Adresse oder Umgebung: Eine schon gespeicherte Adresse darf das Speichern anderer Felder nicht sperren.
    changed = "base_url" in updates and updates["base_url"] != (current.get("base_url") or "")
    target = updates.get("base_url", current.get("base_url")) if changed or environment != current["environment"] else ""
    if target:
        from services.outbound_address import outbound_block_reason
        # Eine Testumgebung darf auf dem eigenen Rechner laufen (http://localhost), die Produktion nicht (#2112).
        reason = await outbound_block_reason(target, allow_local=environment == "test")
        if reason:
            raise HTTPException(400, reason)
    if data.get("api_key"):
        updates["api_key"] = encrypt_secret(data["api_key"].strip())
    if data.get("write_api_key"):
        updates["write_api_key"] = encrypt_secret(data["write_api_key"].strip())
    # Neue Adresse (#2112): gespeicherte Schlüssel gehören zur bisherigen. Den API-Schlüssel braucht es neu; ein eigener
    # Schreib-Schlüssel, der nicht neu mitkommt, wird entfernt (geschrieben wird dann mit dem API-Schlüssel).
    write_key_removed = False
    if "base_url" in updates and updates["base_url"] != (current.get("base_url") or ""):
        if current.get("api_key") and not data.get("api_key"):
            raise HTTPException(400, "Neue Adresse: bitte den API-Schlüssel neu eintragen. Der gespeicherte gilt nur für die bisherige Adresse.")
        if current.get("write_api_key") and not data.get("write_api_key"):
            updates["write_api_key"] = ""
            write_key_removed = True
    if "write_enabled" in data:
        if data["write_enabled"] and not (data.get("write_api_key") or current.get("write_api_key") or data.get("api_key") or current.get("api_key")):
            raise HTTPException(400, "Schreibzugriff braucht einen API-Schlüssel (der des Website-Benutzers reicht).")
        updates["write_enabled"] = bool(data["write_enabled"])
    if "applications_enabled" in data:
        updates["applications_enabled"] = bool(data["applications_enabled"])
    if "signed_webhook_key_id" in data:
        key_id = str(data["signed_webhook_key_id"] or "").strip()
        if key_id and not vereine_webhooks.KEY_ID_PATTERN.fullmatch(key_id):
            raise HTTPException(400, "Die Schlüssel-Kennung besteht aus Buchstaben, Ziffern, „_“ und „-“.")
        updates["signed_webhook_key_id"] = key_id
    if data.get("signed_webhook_secret"):
        secret = data["signed_webhook_secret"].strip()
        if len(secret) < vereine_webhooks.MIN_SECRET_LENGTH:
            raise HTTPException(400, f"Das Geheimnis hat mindestens {vereine_webhooks.MIN_SECRET_LENGTH} Zeichen.")
        if not updates.get("signed_webhook_key_id", current.get("signed_webhook_key_id")):
            raise HTTPException(400, "Zum Geheimnis gehört die Schlüssel-Kennung aus dem Vereinsmodul.")
        updates["signed_webhook_secret"] = encrypt_secret(secret)
    if "legacy_webhook_enabled" in data:
        updates["legacy_webhook_enabled"] = bool(data["legacy_webhook_enabled"])
    if "participations_enabled" in data:
        updates["participations_enabled"] = bool(data["participations_enabled"])
        if updates["participations_enabled"] and not current.get("participations_enabled"):
            # Ab heute meldet der Abgleich; was davor war, holt der Nachzug - kein stiller Schwall in die Akten.
            updates["participations_since"] = dolibarr_participations.current_day().isoformat()
    apply_invoice_updates(data, current, me, updates)
    if "instance" in data:
        updates["instance"] = (data["instance"] or "").strip()
    if "entity" in data and data["entity"]:
        updates["entity"] = data["entity"]
    if "auto_link_verified_email" in data:
        updates["auto_link_verified_email"] = bool(data["auto_link_verified_email"])
    if "directory_consent_code" in data:
        code = str(data["directory_consent_code"] or "").strip()
        if code and not all(ch.isalnum() or ch in "_-" for ch in code):
            raise HTTPException(400, "Der Einwilligungscode besteht aus Buchstaben, Ziffern, „_“ und „-“.")
        updates["directory_consent_code"] = code
    if "directory_field_map" in data:
        cleaned_map: dict[str, str] = {}
        for column, code in (data["directory_field_map"] or {}).items():
            if column not in FIELD_MAP_COLUMNS:
                raise HTTPException(400, f"Unbekannte Spalte: {column}")
            code = str(code or "").strip()
            if code and not re.fullmatch(r"[a-z][a-z0-9_]*", code):
                raise HTTPException(400, "Ein Feldcode besteht aus Kleinbuchstaben, Ziffern und „_“.")
            cleaned_map[column] = code
        updates["directory_field_map"] = {**(current.get("directory_field_map") or {}), **cleaned_map}
    if "type_map" in data:
        cleaned = {}
        for type_id, target in (data["type_map"] or {}).items():
            if target and target not in VALID_TYPES:
                raise HTTPException(400, f"Unbekannte Mitgliedsart der Website: {target}")
            if target and str(type_id).strip().isdigit():
                cleaned[str(type_id).strip()] = target
        updates["type_map"] = cleaned
    if "mode" in data:
        if data["mode"] not in MODES:
            raise HTTPException(400, "Modus ist „off“, „preview“ oder „live“.")
        if data["mode"] == "live" and current["mode"] != "live":
            # Kein stilles Umschalten: erst ein gelungener Lauf in der Vorschau.
            state = await sync_state(db)
            if current["mode"] != "preview" or not state.get("ok"):
                raise HTTPException(409, "Erst „Vorschau“ einschalten und einen Abgleich ohne Fehler durchlaufen lassen, dann „Live“.")
        updates["mode"] = data["mode"]
    instance_changed = any(key in updates and updates[key] != current.get(key) for key in ("instance", "entity"))
    if instance_changed and await db.dolibarr_links.count_documents({"status": "verified"}):
        if updates.get("mode", current["mode"]) == "live":
            raise HTTPException(409, "Instanz oder Entity lassen sich im Live-Betrieb nicht ändern – Zuordnungen gelten je Installation.")
    if not updates:
        return {"ok": True, "changed": []}
    updates["updated_at"] = now_utc().isoformat()
    updates["updated_by"] = me["id"]
    await db.settings.update_one({"id": SETTINGS_ID}, {"$set": {"id": SETTINGS_ID, **updates}}, upsert=True)
    if instance_changed or "base_url" in updates:
        # Der Merker gehört zur alten Installation.
        await db.settings.update_one({"id": "dolibarr_sync_state"}, {"$unset": {"cursor": "", "last_full_at": ""}})
    changed = sorted(key for key in updates if key not in ("updated_at", "updated_by"))
    await _audit(me["id"], "dolibarr.settings", SETTINGS_ID, {"changed": changed, "mode": updates.get("mode")})
    return {"ok": True, "changed": changed, **({"write_api_key_removed": True} if write_key_removed else {})}


@admin_router.delete("/settings/api-key")
async def clear_dolibarr_key(me: dict = Depends(require_area("system"))):
    """Den Lese-Schlüssel entfernen (#2112): ohne ihn ist die Anbindung aus. Das Protokoll nennt nur, dass er weg ist."""
    db = get_db()
    await db.settings.update_one({"id": SETTINGS_ID}, {"$set": {"api_key": "", "mode": "off", "updated_at": now_utc().isoformat(),
                                                                "updated_by": me["id"]}}, upsert=True)
    await _audit(me["id"], "dolibarr.key_removed", SETTINGS_ID)
    return {"ok": True}


@admin_router.delete("/settings/write-api-key")
async def clear_dolibarr_write_key(me: dict = Depends(require_area("system"))):
    """Den eigenen Schreib-Schlüssel entfernen (#2112). Danach schreibt die Website mit dem Lese-Schlüssel weiter -
    gibt es keinen, geht der Schreibzugriff aus."""
    db = get_db()
    current = await load_settings(db)
    updates = {"write_api_key": "", "updated_at": now_utc().isoformat(), "updated_by": me["id"]}
    if not current.get("api_key"):
        updates["write_enabled"] = False
    await db.settings.update_one({"id": SETTINGS_ID}, {"$set": updates}, upsert=True)
    await _audit(me["id"], "dolibarr.write_key_removed", SETTINGS_ID, {"write_enabled": updates.get("write_enabled", current.get("write_enabled"))})
    return {"ok": True}


@admin_router.delete("/settings/signed-webhook")
async def clear_signed_webhook(me: dict = Depends(require_area("system"))):
    """Kennung und Geheimnis des signierten Webhooks aus den Einstellungen entfernen (#2131). Was in der Server-Umgebung
    steht, bleibt - das ändert nur, wer auf den Server darf. Das Protokoll nennt nur, dass sie weg sind."""
    db = get_db()
    await db.settings.update_one({"id": SETTINGS_ID}, {"$set": {"signed_webhook_key_id": "", "signed_webhook_secret": "", "updated_at": now_utc().isoformat(),
                                                                "updated_by": me["id"]}}, upsert=True)
    await _audit(me["id"], "dolibarr.signed_webhook_removed", SETTINGS_ID)
    return {"ok": True}


# ---------------------------------------------------------------- Funktionen (#510): alle Schalter an einem Ort

class FeatureUpdate(BaseModel):
    key: str = Field(max_length=40)
    on: bool | None = None
    options: dict | None = None


@admin_router.put("/features")
async def update_feature(body: FeatureUpdate, me: dict = Depends(require_area("club", "system"))):
    """Ein Ort für alle Dolibarr-Schalter (#510). Die Werte bleiben in ihren Einstellungen (Branding,
    Sponsorenquelle, Dolibarr-Einstellungen); hier werden sie nur zusammen gelesen und gesetzt."""
    db = get_db()
    key = body.key
    options = body.options or {}
    if key in ("club_facts", "channels", "statutes"):
        if body.on is None:
            raise HTTPException(400, "An oder aus fehlt.")
        from routes.settings_routes import BrandingSettings, update_branding
        field = {"club_facts": "legal_from_dolibarr", "channels": "channels_from_dolibarr", "statutes": "statutes_public"}[key]
        await update_branding(BrandingSettings(**{field: bool(body.on)}), me)
    elif key == "sponsors":
        updates: dict = {}
        if body.on is not None:
            updates["from_dolibarr"] = bool(body.on)
        for name in ("sponsor_category", "partner_category"):
            if options.get(name) is not None:
                updates[name] = str(options[name])
        if not updates:
            raise HTTPException(400, "Nichts zu ändern.")
        await _set_sponsor_source(db, me, updates)
    elif key == "legacy_webhook":
        if body.on is None:
            raise HTTPException(400, "An oder aus fehlt.")
        if not await user_has_area(me, "system"):
            raise HTTPException(403, "Den Webhook-Weg schaltet nur „System“.")
        await update_dolibarr_settings(DolibarrSettingsUpdate(legacy_webhook_enabled=bool(body.on)), me)
    elif key in ("applications", "invoices", "members", "directory", "participations"):
        patch: dict = {}
        if key == "applications" and body.on is not None:
            patch["applications_enabled"] = bool(body.on)
        if key == "participations" and body.on is not None:
            patch["participations_enabled"] = bool(body.on)
        if key == "invoices" and body.on is not None:
            patch["write_enabled"] = bool(body.on)
        if key == "members" and "auto_link_verified_email" in options:
            patch["auto_link_verified_email"] = bool(options["auto_link_verified_email"])
        if key == "directory":
            if "directory_consent_code" in options:
                patch["directory_consent_code"] = str(options["directory_consent_code"] or "")
            if isinstance(options.get("directory_field_map"), dict):
                patch["directory_field_map"] = options["directory_field_map"]
        if not patch:
            raise HTTPException(400, "Nichts zu ändern.")
        if "write_enabled" in patch and not await user_has_area(me, "system"):
            raise HTTPException(403, "Den Schreibzugriff für Rechnungen schaltet nur „System“ (Schlüssel und Geld).")
        await update_dolibarr_settings(DolibarrSettingsUpdate(**patch), me)
    else:
        raise HTTPException(404, "Diese Funktion hat keinen Schalter – sie läuft mit dem Modus oder dem Modul.")
    return {"ok": True, "features": await _features(db, await load_settings(db))}


@admin_router.post("/participations/backfill")
async def participations_backfill(me: dict = Depends(require_area("club", "system"))):
    """Teilnahmen der letzten zwölf Monate nachtragen (#847): der erste Teil gleich, der Rest mit dem Abgleich."""
    result = await dolibarr_participations.request_backfill(get_db())
    await _audit(me["id"], "dolibarr.participations_backfill", SETTINGS_ID,
                 {key: result.get(key) for key in ("sent", "replaced", "retracted", "failed", "pending", "error", "skipped") if result.get(key) is not None})
    return result


@admin_router.get("/invoice-options")
async def invoice_options(me: dict = Depends(require_area("system"))):
    return await invoice_options_view(get_db())


async def invoice_options_view(db) -> dict:
    """Konditionen (#370) zum Auswählen: Zahlungsziele und Zahlungsarten aus den Wörterbüchern,
    Bankkonten aus der Kontenliste. Darf der Website-Benutzer eine Liste nicht lesen, ist sie
    ``null`` - dann wird die Nummer eingetippt. Vorschlag: 30 Tage, Banküberweisung. Auch für die
    Rechnungsangaben der Finanzübersicht (#1358)."""
    settings = await load_settings(db)
    if settings.get("mode") == "off":
        return {"available": False, "reason": "not_connected", "terms": None, "modes": None, "accounts": None, "suggested": {},
                "payment_qr": await payment_qr.admin_status(settings)}
    try:
        client = DolibarrClient(settings)
    except DolibarrError as exc:
        # Ohne Adresse oder Schlüssel gibt es keine Listen - die Seite lässt dann die Nummer eintippen.
        return {"available": False, "reason": exc.kind, "reason_text": exc.text, "terms": None, "modes": None, "accounts": None, "suggested": {},
                "payment_qr": {"enabled": payment_qr.enabled(settings), "ready": False, "reason": "unavailable", "reason_text": f"Dolibarr: {exc.text}", "account": None}}

    async def view(rows: list[dict] | None, label_keys: tuple[str, ...], german: dict[str, str] | None = None) -> list[dict] | None:
        if rows is None:
            return None
        out = []
        for row in rows:
            try:
                row_id = int(row.get("id") or row.get("rowid") or 0)
            except (TypeError, ValueError):
                continue
            if row_id < 1:
                continue
            code = str(row.get("code") or row.get("ref") or "")
            raw = next((str(row[key]) for key in label_keys if row.get(key)), "") or f"Nr. {row_id}"
            # Die API liefert die Wörterbuch-Texte auf Englisch - übersetzen tut nur Dolibarrs
            # eigene Oberfläche. Bekannte Codes bekommen hier ihren deutschen Text.
            out.append({"id": row_id, "code": code, "label": (german or {}).get(code) or raw})
        return out

    try:
        terms = await view(await client.payment_terms(), ("label", "libelle_facture", "libelle"), PAYMENT_TERM_LABELS)
        modes = await view(await client.payment_types(), ("label", "libelle"), PAYMENT_MODE_LABELS)
        accounts = await view(await client.bank_accounts(), ("label", "ref", "bank"))
    except DolibarrError as exc:
        return {"available": False, "reason": exc.kind, "reason_text": exc.text, "terms": None, "modes": None, "accounts": None, "suggested": {},
                "payment_qr": await payment_qr.admin_status(settings, client)}
    suggested = {
        "payment_term_id": next((row["id"] for row in terms or [] if row["code"] == DEFAULT_TERM_CODE), None),
        "payment_mode_id": next((row["id"] for row in modes or [] if row["code"] == DEFAULT_MODE_CODE), None),
        "bank_account_id": accounts[0]["id"] if accounts and len(accounts) == 1 else None,
    }
    return {
        "available": True, "terms": terms, "modes": modes, "accounts": accounts, "suggested": suggested,
        # Warum die Kontenliste fehlt - damit die Seite sagen kann, welches Recht fehlt.
        "accounts_reason": None if accounts is not None else "forbidden",
        # Zahlungs-QR-Code (#1244): erscheint er bei offenen Rechnungen - und wenn nicht, warum. Frisch gelesen, IBAN gekürzt.
        "payment_qr": await payment_qr.admin_status(settings, client),
    }


# Dolibarrs Wörterbuch-Codes auf Deutsch (die API liefert die englischen Rohtexte).
PAYMENT_TERM_LABELS = {
    "RECEP": "Sofort bei Erhalt", "30D": "30 Tage", "30DENDMONTH": "30 Tage zum Monatsende", "60D": "60 Tage",
    "60DENDMONTH": "60 Tage zum Monatsende", "PT_ORDER": "Bei Bestellung", "PT_DELIVERY": "Bei Lieferung",
    "PT_5050": "50 % bei Bestellung, 50 % bei Lieferung", "10D": "10 Tage", "10DENDMONTH": "10 Tage zum Monatsende",
    "14D": "14 Tage", "14DENDMONTH": "14 Tage zum Monatsende", "7D": "7 Tage", "45D": "45 Tage", "90D": "90 Tage",
}
PAYMENT_MODE_LABELS = {
    "VIR": "Banküberweisung", "PRE": "Lastschrift", "LIQ": "Bar", "CB": "Kreditkarte", "CHQ": "Scheck", "TIP": "Zahlschein",
    "VAD": "Online-Zahlung", "FAC": "Factoring", "TRA": "Wechsel", "DC": "Bankkarte", "PP": "PayPal",
}


@admin_router.post("/test")
async def test_dolibarr_connection(me: dict = Depends(require_area("system"))):
    try:
        status = await (await DolibarrClient.from_db()).status()
    except DolibarrError as exc:
        return {"ok": False, "error": exc.kind, "text": exc.text, "status": exc.status}
    # Die Modulversion gleich merken: davon hängt ab, ob die Vereinsakte ohne Einladungscode geht (#531).
    await get_db().settings.update_one({"id": STATE_ID}, {"$set": {"id": STATE_ID, "module_version": status.get("module_version"),
                                                                    "api_version": status.get("api_version")}}, upsert=True)
    return {
        "ok": True, "module_version": status.get("module_version"), "api_version": status.get("api_version"),
        "server_time": status.get("server_time"), "capabilities": capabilities_for(status),
    }


@admin_router.post("/webhook-token")
async def new_webhook_token(me: dict = Depends(require_area("system"))):
    """Neues Token. Es wird genau einmal gezeigt - für die Ziel-URL im Dolibarr-Modul „Webhooks“."""
    token = secrets.token_urlsafe(32)
    await get_db().settings.update_one(
        {"id": SETTINGS_ID}, {"$set": {"id": SETTINGS_ID, "webhook_token": encrypt_secret(token)}}, upsert=True
    )
    await _audit(me["id"], "dolibarr.webhook_token", SETTINGS_ID)
    return {"ok": True, "path": f"/api/integrations/dolibarr/webhook/{token}"}


# ---------------------------------------------------------------- Abgleich und Vorschau (Vereinsverwaltung)

@admin_router.post("/sync")
async def sync_now(full: bool = False, me: dict = Depends(require_area("club", "system"))):
    result = await run_sync(get_db(), full=True if full else None)
    await _audit(me["id"], "dolibarr.sync", SETTINGS_ID, {"full": full, "ok": result.get("ok")})
    return result


@admin_router.get("/preview")
async def preview_migration(me: dict = Depends(require_area("club"))):
    settings = await load_settings()
    if settings["mode"] == "off":
        raise HTTPException(409, "Die Anbindung ist ausgeschaltet.")
    try:
        return await migration_preview(get_db())
    except DolibarrError as exc:
        raise _error(exc)


# ---------------------------------------------------------------- Zuordnungen (Vereinsverwaltung)

@admin_router.get("/links")
async def list_links(me: dict = Depends(require_area("club"))):
    db = get_db()
    links = await db.dolibarr_links.find({}, {"_id": 0, "history": 0}).sort("updated_at", -1).to_list(1000)
    users = {
        u["id"]: u async for u in db.users.find(
            {"id": {"$in": [link["user_id"] for link in links]}}, {"_id": 0, "id": 1, "username": 1, "display_name": 1}
        )
    }
    for link in links:
        user = users.get(link["user_id"]) or {}
        link["username"] = user.get("username")
        link["display_name"] = user.get("display_name")
    return links


class LinkConfirm(BaseModel):
    user_id: str
    member_id: int = Field(ge=1)


@admin_router.post("/links")
async def confirm_link(body: LinkConfirm, me: dict = Depends(require_area("club"))):
    """Geprüfte Zuordnung: Die Vereinsverwaltung bestätigt, dass dieses Konto dieses Mitglied ist."""
    db = get_db()
    settings = await load_settings(db)
    if settings["mode"] == "off":
        raise HTTPException(409, "Die Anbindung ist ausgeschaltet.")
    user = await db.users.find_one({"id": body.user_id}, {"_id": 0, "id": 1})
    if not user:
        raise HTTPException(404, "Benutzer nicht gefunden.")
    try:
        summary = await DolibarrClient(settings).member_summary(body.member_id)
    except DolibarrError as exc:
        if exc.kind == "not_found":
            raise HTTPException(404, "Dieses Mitglied gibt es in Dolibarr nicht.")
        raise _error(exc)
    try:
        link = await verify_link(db, settings, user_id=body.user_id, member_id=body.member_id,
                                 member_ref=summary.get("ref"), source="admin", actor_id=me["id"])
    except LinkConflict as exc:
        raise HTTPException(409, str(exc))
    applied = None
    if settings["mode"] == "live":
        applied = await apply_summary(db, settings, link, summary)
    await _audit(me["id"], "dolibarr.link_verified", body.user_id, {"member_id": body.member_id, "applied": applied})
    link.pop("history", None)
    return link


@admin_router.delete("/links/{user_id}")
async def remove_link(user_id: str, me: dict = Depends(require_area("club"))):
    """Zuordnung lösen. Der zuletzt übernommene Stand bleibt stehen und wird wieder lokal gepflegt."""
    db = get_db()
    settings = await load_settings(db)
    link = await link_for_user(db, settings, user_id)
    if not link:
        raise HTTPException(404, "Keine Zuordnung.")
    await close_link(db, link, status="revoked", actor_id=me["id"], note="von der Vereinsverwaltung gelöst")
    from services.dolibarr_invoices import forget_cache
    await forget_cache(db, user_id)
    await db.memberships.update_one({"user_id": user_id, "source": "dolibarr"}, {"$set": {"source": "local", "dolibarr.functions": []}})
    await _audit(me["id"], "dolibarr.link_revoked", user_id, {"member_id": link.get("member_id")})
    return {"ok": True}


# ---------------------------------------------------------------- Funktion → Bereich (Superadmin)

class PolicyUpdate(BaseModel):
    map: dict[str, list[str]]
    confirm: bool = False


@admin_router.put("/function-policy")
async def update_function_policy(body: PolicyUpdate, me: dict = Depends(require_super())):
    """Ohne `confirm` nur die Vorschau: wer bekäme was. Mit `confirm` gilt die neue Fassung."""
    db = get_db()
    settings = await load_settings(db)
    cleaned = clean_policy_map(body.map)
    affected = []
    async for membership in db.memberships.find(
        {"source": "dolibarr", "member_status": {"$in": ["active", "honorary"]}, "dolibarr.functions.0": {"$exists": True}},
        {"_id": 0, "user_id": 1, "dolibarr.functions": 1},
    ):
        grants = areas_from_functions((membership.get("dolibarr") or {}).get("functions"), cleaned)
        if grants:
            affected.append({"user_id": membership["user_id"], "grants": grants})
    names = {
        u["id"]: u async for u in db.users.find({"id": {"$in": [row["user_id"] for row in affected]}}, {"_id": 0, "id": 1, "username": 1, "display_name": 1})
    }
    for row in affected:
        row["username"] = (names.get(row["user_id"]) or {}).get("username")
        row["display_name"] = (names.get(row["user_id"]) or {}).get("display_name")
    if not body.confirm:
        return {"ok": True, "preview": True, "map": cleaned, "affected": affected}
    previous = settings.get("function_policy") or {}
    policy = {
        "version": int(previous.get("version") or 0) + 1, "map": cleaned,
        "approved_at": now_utc().isoformat() if cleaned else None, "approved_by": me["id"],
    }
    await db.settings.update_one({"id": SETTINGS_ID}, {"$set": {"id": SETTINGS_ID, "function_policy": policy}}, upsert=True)
    await _audit(me["id"], "dolibarr.function_policy", SETTINGS_ID, {
        "version": policy["version"], "map": cleaned, "previous": previous.get("map") or {}, "affected": [row["user_id"] for row in affected],
    })
    return {"ok": True, "preview": False, "policy": policy, "affected": affected}


# ---------------------------------------------------------------- Webhook (öffentlich, mit Token)

@public_router.post("/webhook/{token}", status_code=202)
async def dolibarr_webhook(token: str, request: Request):
    """Der ältere Weg: das Token in der Adresse ist der Ausweis. Bleibt bis zur Umstellung auf signierte
    Webhooks (#1540) und lässt sich unter Dolibarr → Funktionen abschalten. Das Ereignis trägt keinen
    Stand - es ist nur der Anlass, die Zusammenfassung in ein paar Sekunden neu zu lesen."""
    await enforce_rate_limit(request, "dolibarr:webhook", limit=120, window_seconds=60)
    db = get_db()
    settings = await load_settings(db)
    if not vereine_webhooks.legacy_enabled(settings):
        raise HTTPException(404, "Not found")
    try:
        expected = decrypt_secret(settings.get("webhook_token"))
    except RuntimeError:
        expected = ""
    if not expected or not hmac.compare_digest(expected.encode(), token.encode()):
        raise HTTPException(404, "Not found")
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "Kein JSON.")
    obj = payload.get("object") if isinstance(payload, dict) else None
    member_id = (obj or {}).get("member_id") if isinstance(obj, dict) else None
    if payload.get("triggercode") != "VEREINE_MEMBER_CHANGED" or not isinstance(member_id, int) or member_id < 1:
        raise HTTPException(400, "Unbekanntes Ereignis.")
    if settings["mode"] == "live":
        await queue_member(db, settings, member_id)
    return {"accepted": True}


async def _read_limited(request: Request, limit: int) -> bytes | None:
    """Den Body lesen, aber nie mehr als ``limit`` Bytes - None, wenn er größer ist."""
    declared = request.headers.get("content-length") or ""
    if declared.isdigit() and int(declared) > limit:
        return None
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


@public_router.post("/vereine-webhook")
async def vereine_signed_webhook(request: Request):
    """Signierter Hinweis des Vereinsmoduls (#1540): Kopf, Schlüssel, Zeitfenster, HMAC, Ereignis-Kennung -
    in dieser Reihenfolge (services/vereine_webhooks.py). Ohne Geheimnis bleibt die Tür zu (503)."""
    await enforce_rate_limit(request, "dolibarr:vereine-webhook", limit=120, window_seconds=60)
    db = get_db()
    settings = await load_settings(db)
    known = vereine_webhooks.configured_secrets(settings)
    if not known:
        vereine_webhooks.logger.warning("[dolibarr] signierter Webhook ohne eingerichtetes Geheimnis abgewiesen")
        raise HTTPException(503, "Signierte Webhooks sind nicht eingerichtet.")
    body = await _read_limited(request, vereine_webhooks.MAX_BODY_BYTES)
    if body is None:
        vereine_webhooks.logger.warning("[dolibarr] signierter Webhook abgewiesen: zu groß")
        raise HTTPException(413, "Zu groß.")
    header = request.headers.get(vereine_webhooks.HEADER)
    problem = vereine_webhooks.verify(header, body, known, vereine_webhooks.clock())
    if problem:
        vereine_webhooks.logger.warning("[dolibarr] signierter Webhook abgewiesen: %s", problem)
        if problem == "header":
            raise HTTPException(400, "Signatur-Kopf fehlt oder ist nicht lesbar.")
        raise HTTPException(401, "Signatur ungültig.")
    event = vereine_webhooks.parse_event(body, vereine_webhooks.read_header(header)["event_id"])
    if event is None:
        vereine_webhooks.logger.warning("[dolibarr] signierter Webhook abgewiesen: Body nicht lesbar")
        raise HTTPException(400, "Unbekanntes Format.")
    if not await vereine_webhooks.remember(db, settings, event):
        vereine_webhooks.logger.info("[dolibarr] signierter Webhook %s… schon verarbeitet", log_safe(event["event_id"], 12))
        return {"ok": True, "result": "duplicate"}
    try:
        result = await vereine_webhooks.handle(db, settings, event)
    except Exception as exc:  # noqa: BLE001 - nicht eingereiht heißt: Kennung freigeben, das Modul wiederholt
        await vereine_webhooks.forget(db, settings, event["event_id"])
        vereine_webhooks.logger.warning("[dolibarr] signierter Webhook %s… nicht eingereiht: %s", log_safe(event["event_id"], 12), type(exc).__name__)
        raise HTTPException(503, "Gerade nicht verarbeitbar, bitte wiederholen.") from exc
    vereine_webhooks.logger.info("[dolibarr] signierter Webhook %s… %s/%s: %s", log_safe(event["event_id"], 12), log_safe(event["object_type"], 40), log_safe(event["change"], 40), log_safe(result, 80))
    return {"ok": True, "result": result}


# ---------------------------------------------------------------- Die betroffene Person

class LinkRequest(BaseModel):
    member_ref: str | None = Field(None, max_length=40)


@member_router.post("/link-request")
async def request_link(body: LinkRequest, request: Request, user: dict = Depends(get_current_user)):
    """„Ich bin Mitglied“: Die Vereinsverwaltung prüft und bestätigt. Eine Mitgliedsnummer beweist nichts."""
    await enforce_rate_limit(request, "dolibarr:link-request", limit=5, window_seconds=3600)
    db = get_db()
    settings = await load_settings(db)
    if settings["mode"] == "off":
        raise HTTPException(409, "Die Mitgliederverwaltung ist noch nicht angebunden.")
    existing = await link_for_user(db, settings, user["id"])
    if existing and existing.get("status") == "verified":
        return {"status": "verified"}
    ref = (body.member_ref or "").strip() or None
    link = await note_candidate(db, settings, user_id=user["id"], member_id=None, member_ref=ref,
                                source="user_request", status="requested", note="vom Mitglied angefragt")
    return {"status": link["status"]}
