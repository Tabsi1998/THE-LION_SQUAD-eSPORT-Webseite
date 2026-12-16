"""Versand nach außen sperren (#1609): im lokalen Abnahme-Stand laufen einzelne Hintergrund-Jobs mit (gehaltene
Ergebnisse, Show-Auslosung). Was sie an Benachrichtigungen anstoßen, bleibt in der App - kein Push an Expo, keine
Discord-Direktnachricht, kein Discord-Bot.

``OUTBOUND_DISABLED=true`` (und ``STAGING_MODE=true``, #1684) sperrt das hart, egal was in der Datenbank eingestellt ist. Mit einer Job-Auswahl
(``SCHEDULER_JOBS``) startet der Discord-Bot nur, wenn ``discord_bot`` dabei ist.
"""
import os


def staging_mode() -> bool:
    """Staging-Stand (#1684): Versand aus, nicht für Suchmaschinen, nur Testdaten."""
    return os.environ.get("STAGING_MODE", "").strip().lower() == "true"


def outbound_disabled() -> bool:
    return staging_mode() or os.environ.get("OUTBOUND_DISABLED", "").strip().lower() == "true"


def scheduler_job_selection() -> set[str] | None:
    """Die Auswahl aus ``SCHEDULER_JOBS``; leer oder nicht gesetzt: ``None`` (alle Jobs)."""
    names = {part.strip() for part in os.environ.get("SCHEDULER_JOBS", "").split(",") if part.strip()}
    return names or None


# Prüfkonto für die App-Stores (#3146): die Anmeldekennung ist eine erzeugte Adresse ohne Postfach. Mails dorthin kämen
# nie an und schadeten nur dem Ruf des Absenders - darum gehen sie gar nicht erst hinaus.
REVIEW_LOGIN_PREFIX = "app-review-"
REVIEW_LOGIN_DOMAIN = "example.com"


def undeliverable_address(address) -> bool:
    """Eine erzeugte Prüfkonto-Adresse - an sie geht keine Mail."""
    value = str(address or "").strip().lower()
    return value.startswith(REVIEW_LOGIN_PREFIX) and value.endswith("@" + REVIEW_LOGIN_DOMAIN)


def discord_bot_allowed() -> bool:
    selection = scheduler_job_selection()
    return not outbound_disabled() and (selection is None or "discord_bot" in selection)
