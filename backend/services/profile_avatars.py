"""Profilbilder und Personenangaben in Listen mit anderen Personen (#2676, #2697): eine Regel für alle Flächen.

Die eigene Person sieht ihr Bild immer. Alle anderen - Gäste, Mitglieder, die Leitung, ein Speziallink - sehen es nur bei
einem Profil, das auf öffentlichen Listen stehen darf (``achievement_visibility.listed_accounts_query``: öffentlich, nicht
gesperrt, nicht deaktiviert, nicht gelöscht). Wer fremd ist, bekommt aus dieser Regel nur das Bild, nie Benutzername oder
Kennung einer Person, deren Profil das nicht ohnehin öffentlich zeigt; was eine Antwort sonst über die Person zeigt, regelt
sie selbst.

Wo die Regel gilt:

- Events: Teilnehmerliste (``routes/event_routes._visible_avatars``).
- Turniere: Anmeldungen und Baum (``routes/tournament_common.attach_registration_avatars``); der Turnier-Chat zeigt Bilder
  nach ihr (nur Teilnehmende und Leitung lesen ihn, Benutzername und Kennung bleiben dort).
- Spielseite: Teilnehmer, Terminvorschläge und Matchchat (``routes/match_routes._public_user_map``). Zuschauer - wer weder
  spielt noch das Spiel leitet - bekommen im Matchchat statt der Kennung des Kontos eine Ersatzkennung je Spiel
  (``stand_in_id``) und vom Autor nur Anzeigename und Bild; eigene Nachrichten tragen die echte Kennung und ``own``.
- Teamseite: Wer weder zum Team gehört noch es pflegt, sieht Mitglieder ohne gelistetes Profil nur mit Rolle - ohne Bild,
  Namen, Benutzername und Kennung (statt ihrer eine Ersatzkennung je Team, damit Rollen und Reihenfolge stimmen).
  Team-Chat und Co-Teams lesen nur das Team und wer es pflegt.

Gerechnet wird aus den Rohdaten (Kennungen der Konten), bevor eine öffentliche Fassung die Kennung herausnimmt.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from collections.abc import Iterable

from services.achievement_visibility import listed_accounts_query

# Präfix der Ersatzkennungen - so verwechselt sie niemand mit der Kennung eines Kontos.
STAND_IN_PREFIX = "anon-"
# Wie Fremde eine Person ohne gelistetes Profil sehen (#2697) - Teamseite und Matchchat lesen ``hidden_person_name``.
HIDDEN_PERSON_NAME = "Spieler"


def hidden_person_name(user: dict | None) -> str:
    """Der Name, unter dem Fremde eine Person ohne gelistetes Profil sehen - auf der Teamseite und im Matchchat, immer ohne
    Bild, Benutzername, Kennung und Link. Die eine Stelle für die Darstellung: Soll statt „Spieler“ der Anzeigename stehen,
    wird daraus ``return (user or {}).get("display_name") or HIDDEN_PERSON_NAME``."""
    return HIDDEN_PERSON_NAME


def _ids(user_ids: Iterable[str | None] | None) -> set[str]:
    return {str(user_id) for user_id in user_ids or () if user_id}


async def visible_avatars(db, user_ids: Iterable[str | None], viewer: dict | None) -> dict[str, str]:
    """Kennung → Bild für alle Konten aus ``user_ids``, deren Bild ``viewer`` sehen darf - ohne Bild kein Eintrag."""
    ids = _ids(user_ids)
    if not ids:
        return {}
    query = listed_accounts_query(ids)
    own = (viewer or {}).get("id")
    if own and own in ids:
        query = {"$or": [query, {"id": own}]}
    users = await db.users.find(query, {"_id": 0, "id": 1, "avatar_url": 1}).to_list(len(ids))
    return {user["id"]: user["avatar_url"] for user in users if user.get("avatar_url")}


async def listed_accounts(db, user_ids: Iterable[str | None]) -> set[str]:
    """Die Kennungen aus ``user_ids``, deren Profil auf öffentlichen Listen stehen darf - für alle Betrachter gleich."""
    ids = _ids(user_ids)
    if not ids:
        return set()
    users = await db.users.find(listed_accounts_query(ids), {"_id": 0, "id": 1}).to_list(len(ids))
    return {user["id"] for user in users}


def _stand_in_key() -> bytes:
    """Ein eigener, aus dem Server-Geheimnis (JWT_SECRET) abgeleiteter Schlüssel nur für Ersatzkennungen - wie bei der
    Newsletter-Abmeldung (services/newsletter_unsubscribe): in Produktion Pflicht, lokal und in Tests ein fester Ersatz."""
    configured = os.environ.get("JWT_SECRET", "").strip()
    if not configured:
        if os.environ.get("APP_ENV", "development").strip().lower() in {"production", "prod"}:
            raise RuntimeError("JWT_SECRET is required in production.")
        configured = "tls-local-development-profile-stand-in"
    return hmac.new(configured.encode("utf-8"), b"profile-stand-in-v1", hashlib.sha256).digest()


def stand_in_id(scope: str, user_id: str) -> str:
    """Ersatzkennung einer Person in einem Rahmen (``match:<id>``, ``team:<id>``): innerhalb des Rahmens stabil, zwischen
    Rahmen verschieden, ohne das Server-Geheimnis keinem Konto zuzuordnen. Web und App gruppieren und ordnen damit, wie
    sie es mit der Kennung täten."""
    digest = hmac.new(_stand_in_key(), f"{scope}:{user_id}".encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{STAND_IN_PREFIX}{digest}"
