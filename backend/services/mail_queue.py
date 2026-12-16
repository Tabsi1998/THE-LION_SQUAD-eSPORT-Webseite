"""Phase 8: Mail Queue with SMTP + Resend support, retry with backoff."""
from services.club_name import CLUB_NAME
import os
import logging
import asyncio
import ssl
import smtplib
import ipaddress
from datetime import timedelta
from email.utils import parseaddr

import aiosmtplib
import resend
import dns.resolver
import dns.reversename

from database import get_db
from models import new_id, now_utc
from services.email_delivery import html_to_text, mailbox_domain
from services.log_safe import log_safe, mask_addresses, mask_addresses_deep
from services.svg_logo import raster_urls_in_text
from services.mail_outbox import enqueue_mail  # noqa: F401 - umgezogen (#1420), hier weiter erreichbar

# Bewusster Wiederexport (#1420): diese Namen holen andere Module und Tests weiterhin von hier.
__all__ = ["enqueue_mail"]

logger = logging.getLogger("tls.mailqueue")

# Felder, die die Liste der Warteschlange nie zeigt (#1418): die ganze Adresse, der Mailtext und der Schlüssel gegen
# doppelten Versand. Die Adresse steht gekürzt in ``to_masked``; ganz nur über „Adresse zeigen“ (mit Protokoll).
# `headers` (#2119): die Abmelde-Kopfzeile trägt den persönlichen Schlüssel des Empfängers - nie in die Liste.
LIST_HIDDEN_FIELDS = ("to", "html", "dedupe_key", "headers")


def masked_recipient(address) -> str:
    """Die Empfänger gekürzt (#1418): je Adresse erster Buchstabe und Domain - ``paula@gmail.com`` → ``p***@gmail.com``,
    mehrere Empfänger je für sich (``log_safe.mask_addresses``). Was keine Adresse enthält, wird ganz verdeckt."""
    text = str(address or "").strip()
    if not text:
        return ""
    if "@" not in text:
        return "***"
    return mask_addresses(text)


def masked_job(job: dict | None) -> dict | None:
    """Ein Eintrag der Warteschlange ohne ganze Adresse (#1418) - auch nicht in Betreff, Fehlermeldung, Zusatzdaten oder
    deren Schlüsseln: der Mailserver nennt die Adresse oft in seiner Antwort („550 … <paula@…> unknown“)."""
    if not job:
        return job
    shown = mask_addresses_deep({key: value for key, value in job.items() if key not in LIST_HIDDEN_FIELDS})
    shown["to_masked"] = masked_recipient(job.get("to"))
    return shown


# Backoff schedule in minutes for retry attempts (1m, 5m, 30m, 2h, 12h)
RETRY_BACKOFF_MIN = [1, 5, 30, 120, 720]
MAX_ATTEMPTS = len(RETRY_BACKOFF_MIN) + 1
SENDING_STALE_MINUTES = 15
QUEUE_CLEANUP_SENT_DAYS = 30


def resolve_smtp_security(port: int, raw_mode: str | None) -> str:
    mode = (raw_mode or "auto").strip().lower()
    if mode in {"starttls", "tls", "none"}:
        return mode
    if port == 465:
        return "tls"
    if port == 25:
        return "none"
    return "starttls"


def explain_smtp_error(exc: Exception) -> str:
    raw = str(exc)
    if "AUTH extension is not supported" in raw:
        return (
            "Der SMTP-Server bietet auf diesem Host/Port keine Anmeldung an. "
            "Für normalen E-Mail-Versand ohne Relay brauchst du den Submission-Port "
            "mit SMTP AUTH, meistens 587 mit STARTTLS und Login."
        )
    if "Relay access denied" in raw:
        return (
            "Relay access denied: Der Mailserver erlaubt dem Backend nicht, an externe "
            "Empfänger zu senden. Lösung: SMTP AUTH auf dem Submission-Port verwenden "
            "oder die exakte Docker-/Server-IP im Mailserver als vertrauenswürdiges Relay "
            "eintragen. Port 25 ohne AUTH funktioniert nur für vertrauenswürdige interne "
            "Hosts und darf nie als offenes Relay konfiguriert werden."
        )
    if "CERTIFICATE_VERIFY_FAILED" in raw or "self-signed certificate" in raw:
        return (
            "TLS-Zertifikat konnte nicht verifiziert werden. Für lokale/self-signed Server "
            "im Admin 'TLS Zertifikat prüfen' deaktivieren oder ein vertrauenswürdiges Zertifikat installieren."
        )
    return raw


def _smtp_tls_context(validate_certs: bool):
    context = ssl.create_default_context()
    if not validate_certs:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    return context


def _is_ip_literal(value: str | None) -> bool:
    try:
        ipaddress.ip_address((value or "").strip())
        return True
    except ValueError:
        return False


def _is_private_ip(value: str | None) -> bool:
    try:
        return ipaddress.ip_address((value or "").strip()).is_private
    except ValueError:
        return False


def _domain_from_address(address: str, fallback: str = "") -> str:
    _, parsed = parseaddr(address or "")
    if "@" not in parsed:
        return fallback
    return parsed.rsplit("@", 1)[1].strip().lower()


def _dns_txt(name: str) -> list[str]:
    try:
        answers = dns.resolver.resolve(name, "TXT", lifetime=5)
        return ["".join(part.decode() if isinstance(part, bytes) else str(part) for part in r.strings) for r in answers]
    except Exception:
        return []


def _dns_mx(name: str) -> list[str]:
    try:
        answers = dns.resolver.resolve(name, "MX", lifetime=5)
        return [str(r.exchange).rstrip(".") for r in answers]
    except Exception:
        return []


def _dns_ptr(ip: str) -> list[str]:
    try:
        rev = dns.reversename.from_address(ip)
        answers = dns.resolver.resolve(rev, "PTR", lifetime=5)
        return [str(r).rstrip(".") for r in answers]
    except Exception:
        return []


def _find_dkim_records(domain: str) -> list[dict]:
    selectors = ["default", "mail", "smtp", "dkim", "selector1", "selector2", "google", "s1", "s2"]
    found = []
    for selector in selectors:
        name = f"{selector}._domainkey.{domain}"
        records = [r for r in _dns_txt(name) if "V=DKIM1" in r.upper()]
        if records:
            found.append({"selector": selector, "name": name, "record": records[0][:220]})
    return found


def _deliverability_sync(cfg: dict) -> dict:
    sender_email = cfg.get("sender_email") or ""
    smtp_user = cfg.get("smtp_user") or ""
    smtp_auth = (cfg.get("smtp_auth") or "login").lower()
    envelope_from = cfg.get("smtp_envelope_from") or (smtp_user if smtp_auth != "none" else "") or sender_email
    from_domain = _domain_from_address(sender_email, mailbox_domain(sender_email))
    envelope_domain = _domain_from_address(envelope_from, from_domain)
    message_id_domain = (cfg.get("message_id_domain") or from_domain).strip().lower()
    smtp_host = (cfg.get("smtp_host") or "").strip()

    result = {
        "ok": False,
        "from_domain": from_domain,
        "envelope_domain": envelope_domain,
        "message_id_domain": message_id_domain,
        "smtp_host": smtp_host,
        "checks": [],
        "recommendations": [],
    }

    def add(ok: bool, label: str, detail: str = "", severity: str = "error"):
        result["checks"].append({"ok": ok, "label": label, "detail": detail, "severity": severity})

    spf_records = [r for r in _dns_txt(from_domain) if r.lower().startswith("v=spf1")]
    add(bool(spf_records), "SPF für From-Domain", spf_records[0] if spf_records else f"Kein SPF TXT für {from_domain} gefunden.")

    if envelope_domain != from_domain:
        env_spf = [r for r in _dns_txt(envelope_domain) if r.lower().startswith("v=spf1")]
        add(bool(env_spf), "SPF für Envelope-Domain", env_spf[0] if env_spf else f"Kein SPF TXT für {envelope_domain} gefunden.")

    dmarc_records = [r for r in _dns_txt(f"_dmarc.{from_domain}") if r.lower().startswith("v=dmarc1")]
    add(bool(dmarc_records), "DMARC für From-Domain", dmarc_records[0] if dmarc_records else f"Kein DMARC TXT für _dmarc.{from_domain} gefunden.")

    mx_records = _dns_mx(from_domain)
    add(bool(mx_records), "MX für From-Domain", ", ".join(mx_records[:5]) if mx_records else f"Keine MX Records für {from_domain} gefunden.", "warning")

    aligned = envelope_domain == from_domain or message_id_domain == from_domain
    add(aligned, "Domain Alignment", f"From={from_domain}, Envelope={envelope_domain}, Message-ID={message_id_domain}", "warning")

    if _is_ip_literal(smtp_host):
        if _is_private_ip(smtp_host):
            add(True, "Lokaler SMTP Host", f"{smtp_host} ist eine private IP. Für Gmail zählt die öffentliche Ausgangs-IP deines Mailservers, nicht die Backend-IP.", "info")
        else:
            ptr_records = _dns_ptr(smtp_host)
            add(bool(ptr_records), "PTR/rDNS für SMTP Host", ", ".join(ptr_records) if ptr_records else f"Kein PTR für {smtp_host} gefunden.", "warning")
    elif smtp_host:
        add(True, "SMTP Host", smtp_host, "info")

    if not cfg.get("smtp_helo_name"):
        add(True, "HELO/EHLO Name", "Nicht gesetzt. Das ist erlaubt; die SMTP-Bibliothek nutzt ihren Standardnamen.", "info")
    else:
        add(True, "HELO/EHLO Name", cfg.get("smtp_helo_name"), "info")

    dkim_records = _find_dkim_records(from_domain)
    if dkim_records:
        selectors = ", ".join(r["selector"] for r in dkim_records)
        add(True, "DKIM DNS", f"DKIM Record gefunden für Selector: {selectors}", "info")
    else:
        add(False, "DKIM DNS", "Kein DKIM Record mit typischen Selectors gefunden. Wenn dein Selector anders heißt, prüfe ihn manuell. Der Mailserver sollte ausgehende Mails für die From-Domain DKIM-signieren.", "warning")

    if not spf_records:
        result["recommendations"].append(f"SPF für {from_domain} setzen und die öffentliche sendende Mailserver-IP erlauben.")
    if not dmarc_records:
        result["recommendations"].append(f"DMARC für {from_domain} setzen, z.B. _dmarc.{from_domain} TXT mit p=none zum Start.")
    if not dkim_records:
        result["recommendations"].append(f"DKIM für {from_domain} aktivieren. Gmail empfiehlt SPF, DKIM und DMARC; ohne DKIM landen neue oder kleine Domains schneller im Spam.")
    result["recommendations"].append("Prüfe am Mailserver die Queue und Logs: App 'sent' bedeutet nur, dass dein SMTP-Server die Mail angenommen hat.")
    result["recommendations"].append("Wenn eine Mail bei Gmail ankommt, dort 'Original anzeigen' öffnen und SPF/DKIM/DMARC Ergebnisse prüfen.")

    blocking = [c for c in result["checks"] if not c["ok"] and c.get("severity") == "error"]
    result["ok"] = not blocking
    return result


def _probe_smtp_port(host: str, port: int, security: str, validate_certs: bool, helo_name: str | None) -> dict:
    result = {
        "port": port,
        "security": security,
        "connect_ok": False,
        "starttls_ok": False,
        "auth_supported": False,
        "error": None,
    }
    smtp = None
    try:
        context = _smtp_tls_context(validate_certs)
        if security == "tls":
            smtp = smtplib.SMTP_SSL(host=host, port=port, timeout=5, context=context, local_hostname=helo_name)
        else:
            smtp = smtplib.SMTP(host=host, port=port, timeout=5, local_hostname=helo_name)
        result["connect_ok"] = True
        smtp.ehlo()
        if security == "starttls":
            if not smtp.has_extn("starttls"):
                result["error"] = "STARTTLS nicht angeboten"
                return result
            smtp.starttls(context=context)
            result["starttls_ok"] = True
            smtp.ehlo()
        result["auth_supported"] = smtp.has_extn("auth")
        return result
    except Exception as exc:
        result["error"] = str(exc)[:180]
        return result
    finally:
        if smtp is not None:
            try:
                smtp.quit()
            except Exception:
                pass


def _probe_common_smtp_ports(host: str, validate_certs: bool, helo_name: str | None) -> list[dict]:
    checks = [
        (587, "starttls"),
        (465, "tls"),
        (25, "starttls"),
        (25, "none"),
    ]
    seen = set()
    results = []
    for port, security in checks:
        key = (port, security)
        if key in seen:
            continue
        seen.add(key)
        results.append(_probe_smtp_port(host, port, security, validate_certs, helo_name))
    return results


def _append_port_probe_recommendations(result: dict):
    checks = result.get("port_checks") or []
    auth_ports = [c for c in checks if c.get("auth_supported")]
    if auth_ports:
        labels = ", ".join(f"{c['port']} {c['security'].upper()}" for c in auth_ports)
        result["recommendations"].append(f"Gefundene Ports mit SMTP AUTH auf diesem Host: {labels}. Nutze einen davon mit Benutzer/Passwort.")
    else:
        reachable = [c for c in checks if c.get("connect_ok")]
        if reachable:
            labels = ", ".join(f"{c['port']} {c['security'].upper()}" for c in reachable)
            result["recommendations"].append(f"Erreichbar, aber ohne SMTP AUTH: {labels}. Am Mailserver Submission/Auth aktivieren.")
        else:
            result["recommendations"].append("Keiner der typischen SMTP-Ports 587/465/25 war von diesem Backend aus sinnvoll erreichbar.")


def _smtp_diagnose_sync(cfg: dict, to: str) -> dict:
    host = cfg.get("smtp_host")
    port = int(cfg.get("smtp_port") or 587)
    configured_security = cfg.get("smtp_security") or "auto"
    security = resolve_smtp_security(port, configured_security)
    auth_mode = (cfg.get("smtp_auth") or "login").lower()
    validate_certs = bool(cfg.get("smtp_tls_verify", True))
    username = cfg.get("smtp_user") or ""
    password = cfg.get("smtp_pass") or ""
    envelope_from = cfg.get("smtp_envelope_from") or (username if auth_mode != "none" else "") or cfg.get("sender_email")
    helo_name = (cfg.get("smtp_helo_name") or "").strip() or None

    result = {
        "ok": False,
        "host": host,
        "port": port,
        "security": security,
        "configured_security": configured_security,
        "auth_mode": auth_mode,
        "auth_supported": False,
        "auth_ok": False,
        "relay_ok": False,
        "helo_name": helo_name or "",
        "port_checks": [],
        "steps": [],
        "recommendations": [],
    }
    if not host:
        result["recommendations"].append("SMTP Host fehlt.")
        return result

    smtp = None
    try:
        context = _smtp_tls_context(validate_certs)
        if _is_ip_literal(host) and security in {"starttls", "tls"} and validate_certs:
            result["recommendations"].append("Du verbindest per IP. Falls das Zertifikat auf einen DNS-Namen ausgestellt ist, deaktiviere TLS-Zertifikat prüfen oder nutze den Zertifikatsnamen als Host.")
        if security == "tls":
            smtp = smtplib.SMTP_SSL(host=host, port=port, timeout=15, context=context, local_hostname=helo_name)
            result["steps"].append({"ok": True, "label": f"SSL/TLS Verbindung zu {host}:{port} hergestellt."})
        else:
            smtp = smtplib.SMTP(host=host, port=port, timeout=15, local_hostname=helo_name)
            result["steps"].append({"ok": True, "label": f"SMTP Verbindung zu {host}:{port} hergestellt."})

        code, msg = smtp.ehlo()
        result["steps"].append({"ok": 200 <= code < 400, "label": f"EHLO: {code} {msg.decode(errors='ignore') if isinstance(msg, bytes) else msg}"})
        if security == "starttls":
            if not smtp.has_extn("starttls"):
                result["steps"].append({"ok": False, "label": "STARTTLS wird von diesem Host/Port nicht angeboten."})
                result["recommendations"].append("Stelle Sicherheit auf 'Keine' oder nutze den richtigen STARTTLS-Port.")
                return result
            smtp.starttls(context=context)
            result["steps"].append({"ok": True, "label": "STARTTLS erfolgreich aktiviert."})
            code, msg = smtp.ehlo()
            result["steps"].append({"ok": 200 <= code < 400, "label": f"EHLO nach STARTTLS: {code}"})

        auth_supported = smtp.has_extn("auth")
        result["auth_supported"] = auth_supported
        result["features"] = sorted((smtp.esmtp_features or {}).keys())
        result["steps"].append({"ok": auth_supported or auth_mode == "none", "label": f"AUTH angeboten: {'ja' if auth_supported else 'nein'}"})

        should_login = auth_mode == "login" or (auth_mode == "auto" and username and password and auth_supported)
        if auth_mode == "login" and not auth_supported:
            result["recommendations"].append("Dieser Host/Port bietet kein SMTP AUTH. Die IP ist okay, aber du brauchst auf dieser IP einen Submission-Port mit AUTH, meistens 587 STARTTLS oder 465 SSL/TLS.")
            result["recommendations"].append("Port 25 ist für Server-zu-Server-Transport gedacht und ist ohne Relay-Regel kein normaler Client-Versand.")
            result["port_checks"] = _probe_common_smtp_ports(host, validate_certs, helo_name)
            _append_port_probe_recommendations(result)
            return result
        if should_login:
            if not username or not password:
                result["recommendations"].append("SMTP Anmeldung ist aktiv, aber User oder Passwort fehlt.")
                return result
            smtp.login(username, password)
            result["auth_ok"] = True
            result["steps"].append({"ok": True, "label": "SMTP Login erfolgreich."})
        elif auth_mode == "none":
            result["steps"].append({"ok": True, "label": "SMTP Login bewusst übersprungen (lokaler Relay-Modus)."})
        else:
            result["steps"].append({"ok": False, "label": "Auto-Modus konnte keinen Login durchführen. Stelle auf 'Mit Benutzer/Passwort' und nutze Port 587 STARTTLS."})
            result["recommendations"].append("Auto-Modus ist nur für Altbestand gedacht. Empfohlen ist 'Mit Benutzer/Passwort'.")
            return result

        mail_code, mail_msg = smtp.mail(envelope_from)
        result["steps"].append({"ok": 200 <= mail_code < 400, "label": f"MAIL FROM <{envelope_from}>: {mail_code} {mail_msg.decode(errors='ignore') if isinstance(mail_msg, bytes) else mail_msg}"})
        if not (200 <= mail_code < 400):
            result["recommendations"].append("Der technische SMTP-Absender wird vom Server abgelehnt. Nutze office@lionsquad.at oder den eingeloggten SMTP-User.")
            return result

        rcpt_code, rcpt_msg = smtp.rcpt(to)
        rcpt_text = rcpt_msg.decode(errors="ignore") if isinstance(rcpt_msg, bytes) else str(rcpt_msg)
        result["relay_ok"] = 200 <= rcpt_code < 400
        result["steps"].append({"ok": result["relay_ok"], "label": f"RCPT TO <{to}>: {rcpt_code} {rcpt_text}"})
        if result["relay_ok"]:
            result["ok"] = True
            result["recommendations"].append("SMTP Diagnose erfolgreich. Der Server akzeptiert den Empfänger vor DATA.")
        elif "Relay access denied" in rcpt_text:
            result["recommendations"].append("Relay fehlt: Der Mailserver akzeptiert den Absender, erlaubt diesem Backend aber keine externen Empfänger.")
            result["recommendations"].append("Wenn du per lokaler IP verbinden musst, ist das okay: auf dieser IP muss aber Port 587 oder 465 mit SMTP AUTH aktiv sein.")
            result["recommendations"].append("Alternative für lokalen Relay-Betrieb: Port 25 ohne Anmeldung lassen, aber nur die exakte Webserver-/Docker-IP in mynetworks/permit_mynetworks erlauben. Nicht 0.0.0.0/0 freigeben.")
            result["recommendations"].append("Prüfe im Mailserver-Log, welche Quell-IP beim RCPT-Versuch ankommt; genau diese IP muss erlaubt werden.")
            result["port_checks"] = _probe_common_smtp_ports(host, validate_certs, helo_name)
            _append_port_probe_recommendations(result)
        else:
            result["recommendations"].append("Empfänger wurde vor DATA abgelehnt. Prüfe Mailserver-Logs für die genaue Regel.")
        return result
    except Exception as exc:
        result["steps"].append({"ok": False, "label": explain_smtp_error(exc)})
        result["recommendations"].append(explain_smtp_error(exc))
        return result
    finally:
        if smtp is not None:
            try:
                smtp.rset()
                smtp.quit()
            except Exception:
                pass


async def get_mail_settings() -> dict:
    from services.secret_store import decrypt_secret
    db = get_db()
    s = await db.settings.find_one({"id": "mail"}, {"_id": 0}) or {}
    legacy = await db.settings.find_one({"id": "email"}, {"_id": 0}) or {}
    # Provider: smtp or resend (default smtp if SMTP host present, else resend)
    provider = s.get("provider")
    if not provider:
        provider = "smtp" if s.get("smtp_host") else "resend"
    sender_name = s.get("sender_name") or legacy.get("sender_name") or CLUB_NAME
    if str(sender_name).strip().lower() == "tls arena":
        sender_name = CLUB_NAME
    return {
        "provider": provider,
        "smtp_host": s.get("smtp_host", ""),
        "smtp_port": int(s.get("smtp_port") or 587),
        "smtp_user": s.get("smtp_user", ""),
        "smtp_pass": decrypt_secret(s.get("smtp_pass")),
        "smtp_auth": s.get("smtp_auth", "login"),
        "smtp_security": s.get("smtp_security", "auto"),  # auto | starttls | tls | none
        "smtp_tls_verify": s.get("smtp_tls_verify", False),
        "smtp_envelope_from": s.get("smtp_envelope_from", ""),
        "smtp_helo_name": s.get("smtp_helo_name", ""),
        "sender_name": sender_name,
        "sender_email": s.get("sender_email") or legacy.get("sender_email") or os.environ.get("SENDER_EMAIL", "noreply@lionsquad.at"),
        "reply_to_email": s.get("reply_to_email") or legacy.get("reply_to_email") or s.get("sender_email") or legacy.get("sender_email") or os.environ.get("SENDER_EMAIL", "noreply@lionsquad.at"),
        "message_id_domain": s.get("message_id_domain") or legacy.get("message_id_domain") or "",
        "resend_api_key": decrypt_secret(legacy.get("resend_api_key") or s.get("resend_api_key")) or os.environ.get("RESEND_API_KEY", ""),
        "enabled": s.get("enabled", True) if "enabled" in s else legacy.get("enabled", True),
    }


# Zusätzliche Kopfzeilen aus der Warteschlange (#2119 ML4) - nur diese; alles andere setzt der Versand selbst.
EXTRA_HEADERS = ("List-Unsubscribe", "List-Unsubscribe-Post")


def _extra_headers(headers: dict | None) -> dict[str, str]:
    return {name: str(headers[name]) for name in EXTRA_HEADERS if headers and headers.get(name)}


async def _smtp_send(cfg: dict, to: str, subject: str, html: str, headers: dict | None = None) -> str:
    """Send via aiosmtplib. Returns message-id-like marker."""
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText
    from email.utils import formataddr, formatdate, make_msgid

    smtp_auth = (cfg.get("smtp_auth") or "login").lower()
    if smtp_auth == "auto":
        smtp_auth = "login"
    auth_user_for_envelope = cfg.get("smtp_user") if smtp_auth != "none" else ""
    envelope_from = cfg.get("smtp_envelope_from") or auth_user_for_envelope or cfg["sender_email"]
    configured_msg_domain = (cfg.get("message_id_domain") or "").strip()
    message_id_domain = configured_msg_domain or mailbox_domain(cfg["sender_email"])
    reply_to = (cfg.get("reply_to_email") or cfg["sender_email"]).strip()

    msg = MIMEMultipart("alternative")
    msg["From"] = formataddr((cfg["sender_name"], cfg["sender_email"]))
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain=message_id_domain)
    msg["Auto-Submitted"] = "auto-generated"
    msg["X-Auto-Response-Suppress"] = "All"
    if reply_to:
        msg["Reply-To"] = reply_to
    if envelope_from and envelope_from.lower() != cfg["sender_email"].lower():
        msg["Sender"] = envelope_from
    for name, value in _extra_headers(headers).items():
        msg[name] = value
    msg.attach(MIMEText(html_to_text(html), "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))

    resolved_security = resolve_smtp_security(int(cfg["smtp_port"]), cfg.get("smtp_security"))
    use_tls = resolved_security == "tls"
    start_tls = resolved_security == "starttls"
    tls_context = None
    validate_certs = bool(cfg.get("smtp_tls_verify", True))
    if (use_tls or start_tls) and not validate_certs:
        tls_context = ssl.create_default_context()
        tls_context.check_hostname = False
        tls_context.verify_mode = ssl.CERT_NONE

    username = cfg["smtp_user"] or None
    password = cfg["smtp_pass"] or None
    if smtp_auth == "none":
        username = None
        password = None
    elif smtp_auth == "login" and (not username or not password):
        raise RuntimeError("SMTP Login ist aktiv, aber Benutzer oder Passwort fehlt.")

    kwargs = {
        "hostname": cfg["smtp_host"],
        "port": cfg["smtp_port"],
        "username": username,
        "password": password,
        "sender": envelope_from,
        "recipients": [to],
        "use_tls": use_tls,
        "start_tls": start_tls,
        "timeout": 30,
    }
    if cfg.get("smtp_helo_name"):
        kwargs["local_hostname"] = cfg["smtp_helo_name"]
    if tls_context is not None:
        kwargs["tls_context"] = tls_context
    # If both falsy -> plain
    if not (use_tls or start_tls):
        kwargs["use_tls"] = False
        kwargs["start_tls"] = False
    await aiosmtplib.send(msg, **kwargs)
    return msg["Message-ID"]


async def _resend_send(cfg: dict, to: str, subject: str, html: str, headers: dict | None = None) -> str:
    if not cfg["resend_api_key"]:
        raise RuntimeError("Resend API key not configured")
    resend.api_key = cfg["resend_api_key"]
    params = {
        "from": f"{cfg['sender_name']} <{cfg['sender_email']}>",
        "to": [to],
        "subject": subject,
        "html": html,
        "text": html_to_text(html),
        "headers": {
            "Auto-Submitted": "auto-generated",
            "X-Auto-Response-Suppress": "All",
            **_extra_headers(headers),
        },
    }
    if cfg.get("reply_to_email"):
        params["reply_to"] = cfg["reply_to_email"]
    resp = await asyncio.to_thread(resend.Emails.send, params)
    return resp.get("id") if isinstance(resp, dict) else "ok"


async def _dispatch(cfg: dict, to: str, subject: str, html: str, headers: dict | None = None) -> str:
    from services.outbound_guard import outbound_disabled

    if outbound_disabled():
        # Staging und Abnahme (#1684): letzte Sperre vor SMTP und Resend, egal was die Einstellungen sagen.
        raise RuntimeError("Versand gesperrt (Staging/Abnahme).")
    # Mail-Programme zeigen kein SVG: jedes hochgeladene SVG-Logo geht als seine PNG-Fassung raus (#1952).
    html = raster_urls_in_text(html)
    extra = {"headers": headers} if _extra_headers(headers) else {}
    if cfg["provider"] == "smtp":
        if not cfg["smtp_host"]:
            raise RuntimeError("SMTP host not configured")
        return await _smtp_send(cfg, to, subject, html, **extra)
    return await _resend_send(cfg, to, subject, html, **extra)


async def recover_stale_sending_jobs() -> int:
    """Move abandoned sending jobs back to pending.

    This covers app restarts or worker crashes after a job was claimed but before
    it was marked sent/failed. Attempts are kept so retry limits still apply.
    """
    db = get_db()
    stale_before = (now_utc() - timedelta(minutes=SENDING_STALE_MINUTES)).isoformat()
    res = await db.mail_jobs.update_many(
        {"status": "sending", "updated_at": {"$lte": stale_before}},
        {"$set": {
            "status": "pending",
            "next_attempt_at": now_utc().isoformat(),
            "last_error": "Versand wurde unterbrochen und automatisch neu eingereiht.",
            "updated_at": now_utc().isoformat(),
        }},
    )
    return int(res.modified_count or 0)


async def mail_queue_stats() -> dict:
    db = get_db()
    counts = {}
    for status in ("pending", "sending", "sent", "failed", "skipped"):
        counts[status] = await db.mail_jobs.count_documents({"status": status})
    now_iso = now_utc().isoformat()
    due_pending = await db.mail_jobs.count_documents({"status": "pending", "next_attempt_at": {"$lte": now_iso}})
    stale_before = (now_utc() - timedelta(minutes=SENDING_STALE_MINUTES)).isoformat()
    stale_sending = await db.mail_jobs.count_documents({"status": "sending", "updated_at": {"$lte": stale_before}})
    latest_problem = await db.mail_jobs.find_one(
        {"status": {"$in": ["failed", "skipped"]}},
        {"_id": 0, "html": 0},
        sort=[("updated_at", -1)],
    )
    next_pending = await db.mail_jobs.find_one(
        {"status": "pending"},
        {"_id": 0, "id": 1, "to": 1, "template_key": 1, "next_attempt_at": 1},
        sort=[("next_attempt_at", 1)],
    )
    return {
        "counts": counts,
        "due_pending": due_pending,
        "stale_sending": stale_sending,
        "latest_problem": masked_job(latest_problem),
        "next_pending": masked_job(next_pending),
        "max_attempts": MAX_ATTEMPTS,
        "stale_after_minutes": SENDING_STALE_MINUTES,
    }


async def retry_failed_jobs() -> int:
    db = get_db()
    res = await db.mail_jobs.update_many(
        # Geschwärzte Einladungen (#2615) enthalten den Link nicht mehr - sie gehen nicht noch einmal hinaus.
        {"status": "failed", "redacted": {"$ne": True}},
        {"$set": {
            "status": "pending",
            "attempts": 0,
            "next_attempt_at": now_utc().isoformat(),
            "last_error": None,
            "updated_at": now_utc().isoformat(),
        }},
    )
    return int(res.modified_count or 0)


async def cleanup_sent_jobs(days: int = QUEUE_CLEANUP_SENT_DAYS) -> int:
    db = get_db()
    cutoff = (now_utc() - timedelta(days=max(1, int(days)))).isoformat()
    res = await db.mail_jobs.delete_many({
        "status": {"$in": ["sent", "skipped"]},
        "updated_at": {"$lte": cutoff},
    })
    return int(res.deleted_count or 0)


def _log_link(job: dict) -> dict:
    """Zu welcher Kontaktanfrage eine Log-Zeile gehört (#2131): läuft die Anfrage ab, geht genau ihre Zeile mit - auch wenn
    eine andere denselben Betreff trägt."""
    meta = job.get("meta") or {}
    link = {"contact_id": meta["contact_id"]} if meta.get("contact_id") else {}
    # Einladung einer Begleitperson (#2615): geht mit der Begleitung bzw. dem Event.
    if meta.get("companion_id"):
        link.update({"companion_id": meta["companion_id"], "companion_event_id": meta.get("companion_event_id")})
    return link


# Mails mit einem Zugangs-Token (#2615): nach dem endgültigen Versand bleibt der Text nicht in der Warteschlange stehen.
REDACTED_HTML = "<p>[Inhalt nach dem Versand entfernt – er enthielt einen persönlichen Link.]</p>"


REDACTED_RETRY = "Der Link ist aus Sicherheitsgründen entfernt – bitte neuen Link erzeugen."


def _redacted(job: dict) -> dict:
    """Geschwärzt wird beim endgültigen Ende des Jobs (gesendet, fehlgeschlagen, übersprungen). Ein geschwärzter Job
    geht nie noch einmal hinaus - er enthielte nur den Platzhalter (``redacted``, Nachprüfung N1)."""
    return {"html": REDACTED_HTML, "redacted": True} if (job.get("meta") or {}).get("redact_after_send") else {}


async def _try_send_job(job: dict) -> None:
    db = get_db()
    cfg = await get_mail_settings()
    if not cfg["enabled"]:
        await db.mail_jobs.update_one(
            {"id": job["id"]},
            {"$set": {
                "status": "skipped",
                "last_error": "Versand deaktiviert",
                "updated_at": now_utc().isoformat(),
                **_redacted(job),
            }},
        )
        return
    try:
        extra = {"headers": job["headers"]} if job.get("headers") else {}
        msg_id = await _dispatch(cfg, job["to"], job["subject"], job["html"], **extra)
        await db.mail_jobs.update_one(
            {"id": job["id"]},
            {"$set": {
                "status": "sent",
                "message_id": msg_id,
                "sent_at": now_utc().isoformat(),
                "updated_at": now_utc().isoformat(),
                **_redacted(job),
            }, "$inc": {"attempts": 1}},
        )
        # mirror to email_logs for backwards compat
        await db.email_logs.insert_one({
            "id": new_id(),
            "to": job["to"],
            "subject": job["subject"],
            "template_key": job.get("template_key", "custom"),
            "status": "sent",
            "message_id": msg_id,
            "error": None,
            "provider": cfg["provider"],
            "created_at": now_utc().isoformat(),
            **_log_link(job),
        })
    except Exception as exc:
        # Ins Protokoll ohne Mail-Adressen und in einer Zeile; die volle Meldung steht unten im Eintrag der
        # Warteschlange, den der Admin unter System sieht.
        logger.error("[mailqueue] %s failed: %s", job["id"], log_safe(mask_addresses(exc), 300))
        attempts = (job.get("attempts") or 0) + 1
        if attempts >= MAX_ATTEMPTS:
            await db.mail_jobs.update_one(
                {"id": job["id"]},
                {"$set": {
                    "status": "failed",
                    "last_error": str(exc)[:500],
                    "updated_at": now_utc().isoformat(),
                    **_redacted(job),
                }, "$inc": {"attempts": 1}},
            )
            await db.email_logs.insert_one({
                "id": new_id(),
                "to": job["to"],
                "subject": job["subject"],
                "template_key": job.get("template_key", "custom"),
                "status": "failed",
                "error": str(exc)[:300],
                "provider": cfg["provider"],
                "created_at": now_utc().isoformat(),
                **_log_link(job),
            })
            # Alarm (#517): endgültig nicht zustellbar - nur per Discord, eine Mail darüber käme ja auch nicht an.
            try:
                from services.ops_alerts import notify
                masked = f"{str(job['to'])[:1]}***{str(job['to'])[str(job['to']).find('@'):]}" if "@" in str(job["to"]) else "***"
                await notify(db, "mail_failed", f"Mail nicht zustellbar: {job.get('subject') or ''}"[:180],
                             f"An {masked} · Vorlage {job.get('template_key', 'custom')} · {mask_addresses(exc)[:200]}", key=f"mail:{job.get('template_key', 'custom')}")
            except Exception:  # noqa: BLE001 - ein Alarm darf den Versand nicht abbrechen
                logger.warning("[mailqueue] Alarm fehlgeschlagen", exc_info=True)
        else:
            backoff = RETRY_BACKOFF_MIN[min(attempts - 1, len(RETRY_BACKOFF_MIN) - 1)]
            next_at = (now_utc() + timedelta(minutes=backoff)).isoformat()
            await db.mail_jobs.update_one(
                {"id": job["id"]},
                {"$set": {
                    "status": "pending",
                    "last_error": str(exc)[:500],
                    "next_attempt_at": next_at,
                    "updated_at": now_utc().isoformat(),
                }, "$inc": {"attempts": 1}},
            )


async def process_mail_queue(batch: int = 10) -> dict:
    db = get_db()
    recovered = await recover_stale_sending_jobs()
    now = now_utc().isoformat()
    cursor = db.mail_jobs.find(
        {"status": "pending", "next_attempt_at": {"$lte": now}}
    ).sort("next_attempt_at", 1).limit(batch)
    jobs = await cursor.to_list(batch)
    sent = 0
    for job in jobs:
        # claim
        claimed = await db.mail_jobs.find_one_and_update(
            {"id": job["id"], "status": "pending", "next_attempt_at": {"$lte": now}},
            {"$set": {"status": "sending", "updated_at": now_utc().isoformat()}},
        )
        if not claimed:
            continue
        try:
            await _try_send_job(claimed)
            sent += 1
        except Exception as exc:
            # Ohne Stacktrace: der trüge die Meldung samt Mail-Adresse ins Protokoll.
            logger.error("[mailqueue] dispatch crash (%s): %s", type(exc).__name__, log_safe(mask_addresses(exc), 300))
    return {"processed": len(jobs), "sent": sent, "recovered": recovered}


async def smtp_diagnose(to: str) -> dict:
    cfg = await get_mail_settings()
    if cfg["provider"] != "smtp":
        return {"ok": False, "recommendations": ["Provider ist nicht auf SMTP gesetzt."], "steps": []}
    return await asyncio.to_thread(_smtp_diagnose_sync, cfg, to)


async def smtp_deliverability() -> dict:
    cfg = await get_mail_settings()
    if cfg["provider"] != "smtp":
        return {"ok": False, "recommendations": ["Provider ist nicht auf SMTP gesetzt."], "checks": []}
    return await asyncio.to_thread(_deliverability_sync, cfg)
