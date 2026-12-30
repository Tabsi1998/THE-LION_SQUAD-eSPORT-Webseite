"""Profilbilder und Personenangaben in Listen mit anderen Personen (#2676, #2697, #2700).

Bilder (``visible_avatars``): Die eigene Person sieht ihr Bild immer. Alle anderen - Gäste, Mitglieder, die Leitung, ein
Speziallink - sehen es nur bei einem Profil, das auf öffentlichen Listen stehen darf
(``achievement_visibility.listed_accounts_query``: öffentlich, nicht gesperrt, nicht deaktiviert, nicht gelöscht). So bei
Events (Teilnehmerliste, ``routes/event_routes._visible_avatars``), Turnieren (Anmeldungen und Baum,
``routes/tournament_common.attach_registration_avatars``; Turnier-Chat), auf der Spielseite (Teilnehmer,
Terminvorschläge, Matchchat, ``routes/match_routes._public_user_map``) und bei Fast Lap (Bestenliste, Gesamtwertung,
Warteliste, Zeitenliste der Leitung; ``routes/f1_routes._shown_driver``, ``list_times``) - dort auch für die Leitung.

Ausnahme Teamseite: Wer zum Team gehört, es leitet, als Admin mit bestätigter Zwei-Faktor-Anmeldung verwaltet oder pflegt
(Freigabe Turnierleitung), sieht alle Mitglieder mit Bild, Namen und Kennung wie bisher; ebenso in Team-Chat und Co-Teams,
die nur sie lesen.

Fremde (``listed_accounts``, ``hidden_names``, ``hidden_person_name``, ``stand_in_id``) - Grundsatz (Fabian,
01.12.2026): Der Benutzername (Gamertag) ist immer sichtbar, auch bei privatem Profil. Bei einem Profil, das nicht auf
öffentlichen Listen steht, bleiben verborgen: Bild, Anzeigename (kann ein echter Name sein), Profil-Link und die echte
Kennung. Der Benutzername steht dann im Feld für den angezeigten Namen (``display_name``), nie als ``username`` - so baut
weder Web noch App einen Link auf das Profil. Gesperrte, abgeschaltete und gelöschte Konten und Konten ohne
Benutzername heißen „Spieler“ (``HIDDEN_PERSON_NAME``) - ebenso Konten, deren Name noch automatisch vergeben und nicht
selbst gewählt ist (``usernames.username_auto_named``: Google-Anlage), damit nie ungewollt ein Klarname dasteht.

- Teamseite (``routes/team_routes._outside_people``), für alle außer den oben Genannten (also auch für Admins ohne
  Zwei-Faktor): ein gelistetes Profil wie bisher; alle anderen mit Rolle unter ``hidden_person_name``, ohne Bild,
  Anzeigenamen und Kennung - statt ihrer eine Ersatzkennung je Team, damit Rollen und Reihenfolge stimmen.
- Matchchat (``routes/match_routes._spectator_authors``) für Zuschauer - wer weder spielt (auch als Mitglied einer Seite)
  noch das Spiel leitet: den Namen bei gelistetem Profil (ohne Anzeigenamen den Benutzernamen) mit Bild; wer als
  Einzelanmeldung im Spiel steht, den Namen der Anmeldung ohne Bild; alle anderen ``hidden_person_name`` ohne Bild. Statt
  der Kennung eine Ersatzkennung je Spiel; eigene Nachrichten tragen die echte Kennung und ``own``.
- Turnier-Chat (``routes/tournament_chat_routes``, ``shown_authors``, Runde 5): für alle, die das Turnier nicht leiten,
  ein gelistetes Profil wie bisher, alle anderen unter ``hidden_person_name`` ohne Bild, ``username`` und Kennung - statt
  ihrer eine Ersatzkennung je Turnier (``tournament:<id>``); eigene Nachrichten echt mit ``own``. Ebenso die Vorschau in
  der Liste der Chats (``routes/chat_routes``) und die Benachrichtigungen „Neue Turniernachricht“ und „Erwähnung“
  (``public_label``). Eine Meldung aus der App mit der Ersatzkennung findet über die gemeldete Nachricht die Person
  (``report_context.real_target``).
- Fast Lap (``routes/f1_routes._shown_driver``): Bestenliste mit Vereins-Referenz, Gesamtwertung (auch je Strecke), die
  Warteliste „Am Start / Als Nächstes“ und die öffentlichen Ergebnis-PDFs - für alle, die die Fast Lap nicht leiten
  (anonym, fremd, Speziallink, Admin ohne Zwei-Faktor). Ein gelistetes Profil wie bisher; alle anderen Konten unter
  ``hidden_person_name`` ohne Bild, Anzeigenamen und Kennung - statt ``user_id`` und ``participant_id`` eine Ersatzkennung
  je Challenge (``fastlap:<id>``), gleich auf jeder Strecke und in der Gesamtwertung. Die eigene Zeile trägt die echte
  Kennung und ``own``. Gäste ohne Konto stehen mit ihrem eingetragenen Namen wie bisher - wie Einzelanmeldungen bei
  Turnieren. Die Leitung (Turnierleitung mit Zwei-Faktor, Zuteilung mit Zeit-Recht) behält Namen und Kennungen, Bilder
  nach der Regel oben; am TV und in den Ergebnis-PDFs (``public=1`` bzw. ``public=True``) bekommt sie dieselbe Fassung
  wie Fremde. Urkunden, CSV und „Meine Urkunden“ rechnen intern mit echten Kennungen (``leaderboard_payload``,
  ``championship_payload``). Das Widget für fremde Seiten
  (``routes/widget_routes.widget_f1``) nennt nur Namen - bei gelistetem Profil, sonst ``hidden_person_name``; ebenso die
  öffentliche Discord-Meldung „Neue Bestzeit“ (``routes/f1_routes._add_time_locked``), ohne Discord-Kennung. Das
  Fast-Lap-Podest im Event-Rückblick (``services/event_recap.fastlap_named``) folgt der Bestenliste; der Entwurf der
  Rückblick-News (``routes/event_routes._fastlap_recap_podium``) wird öffentlich und nennt nur gelistete Profile.
- Jahreswertung (``services/season_service.shown_standings``): Seite, Startseite, App-Startseite und Discord-Rangliste.
  Ein gelistetes Profil wie bisher; alle anderen unter ``hidden_person_name``, ohne Bild, Anzeigenamen, ``username`` und
  Kennung - statt ``id``/``user_id`` eine Ersatzkennung je Saison (``season:<id>``). Die eigene Zeile echt mit ``own``;
  die Turnierleitung mit Zwei-Faktor behält Namen und Kennungen, Bilder nach der Regel oben; Discord immer als Fremde.
  Der Zwischenspeicher der App-Startseite (``routes/mobile_routes._season_cache``) hält nur die ungefilterte Fassung.

Was eine Antwort sonst über eine Person zeigt, regelt sie selbst. Gerechnet wird aus den Rohdaten (Kennungen der Konten),
bevor eine öffentliche Fassung die Kennung herausnimmt.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from collections.abc import Iterable

from services.achievement_visibility import listed_accounts_query
from services.xp_view import prestige_map

# Präfix der Ersatzkennungen - so verwechselt sie niemand mit der Kennung eines Kontos.
STAND_IN_PREFIX = "anon-"
# Der Name, wenn es keinen Benutzernamen zu zeigen gibt (#2697, #2700): Konto gesperrt, abgeschaltet, gelöscht oder ohne
# Benutzername.
HIDDEN_PERSON_NAME = "Spieler"
# Was ``hidden_person_name`` vom Konto braucht - mehr liest es nicht (mit ``usernames.USERNAME_CHOICE_FIELDS``).
HIDDEN_NAME_FIELDS = {"_id": 0, "id": 1, "username": 1, "is_active": 1, "is_banned": 1, "anonymized_at": 1,
                      "username_chosen": 1, "auth_provider": 1}


def _account_gone(user: dict) -> bool:
    return user.get("is_active") is False or user.get("is_banned") is True or bool(user.get("anonymized_at"))


def hidden_person_name(user: dict | None, *, auto_named: bool | None = None) -> str:
    """Der Name, unter dem Fremde eine Person ohne gelistetes Profil sehen - Teamseite, Matchchat, Fast Lap,
    Jahreswertung: der Benutzername (Gamertag), nie der Anzeigename; immer ohne Bild, Kennung und Link. „Spieler“, wenn
    es keinen Benutzernamen gibt, das Konto gesperrt, abgeschaltet oder gelöscht ist oder der Name noch automatisch
    vergeben und nicht selbst gewählt ist (#2700, ``usernames.username_auto_named``; ``auto_named`` sagt es von außen).
    ``user`` braucht dafür die Felder aus ``HIDDEN_NAME_FIELDS``; wer sie nicht hat, nimmt ``hidden_names``."""
    from services.usernames import username_auto_named

    user = user or {}
    if _account_gone(user):
        return HIDDEN_PERSON_NAME
    if (auto_named if auto_named is not None else username_auto_named(user) is True):
        return HIDDEN_PERSON_NAME
    return str(user.get("username") or "").strip() or HIDDEN_PERSON_NAME


def _ids(user_ids: Iterable[str | None] | None) -> set[str]:
    return {str(user_id) for user_id in user_ids or () if user_id}


async def hidden_names(db, user_ids: Iterable[str | None]) -> dict[str, str]:
    """Kennung → ``hidden_person_name`` für alle Konten aus ``user_ids``, aus der Datenbank (mit Kontostand). Ein Konto,
    das es nicht mehr gibt, fehlt - dafür steht ``hidden_person_name(None)``."""
    from services.usernames import auto_named_ids

    ids = _ids(user_ids)
    if not ids:
        return {}
    users = await db.users.find({"id": {"$in": sorted(ids)}}, HIDDEN_NAME_FIELDS).to_list(len(ids))
    auto = await auto_named_ids(db, users)
    return {user["id"]: hidden_person_name(user, auto_named=user["id"] in auto) for user in users}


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
    """Ersatzkennung einer Person in einem Rahmen (``match:<id>``, ``team:<id>``, ``fastlap:<id>``, ``season:<id>``): im Rahmen
    stabil, zwischen Rahmen verschieden, ohne das Server-Geheimnis keinem Konto zuzuordnen. Web und App gruppieren und
    ordnen damit, wie sie es mit der Kennung täten."""
    digest = hmac.new(_stand_in_key(), f"{scope}:{user_id}".encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{STAND_IN_PREFIX}{digest}"


async def shown_authors(db, scope: str, user_ids: Iterable[str | None], viewer: dict | None, *, lead: bool,
                        with_prestige: bool = True) -> dict[str, dict]:
    """Kennung → Autor eines Gruppenchats, wie ``viewer`` ihn sieht (Turnier-Chat, #2700 Runde 5): Wer leitet (``lead``),
    sieht alle wie bisher, jede Person sich selbst ebenso; sonst ein gelistetes Profil wie bisher und alle anderen unter
    ``hidden_person_name`` - ohne Bild, ohne ``username`` und mit einer Ersatzkennung je ``scope`` (``tournament:<id>``)."""
    ids = _ids(user_ids)
    if not ids:
        return {}
    users = {user["id"]: user for user in await db.users.find(
        {"id": {"$in": sorted(ids)}}, {"_id": 0, "id": 1, "username": 1, "display_name": 1}).to_list(len(ids))}
    avatars = await visible_avatars(db, ids, viewer)
    own = (viewer or {}).get("id")
    open_ids = set(ids) if lead else await listed_accounts(db, ids) | ({own} & ids)
    names = await hidden_names(db, ids - open_ids)
    # Prestige am Namen (#2755) nur bei offenem Profil - verborgene Personen bleiben ohne. Die Vorschau der Chatliste zeigt
    # es nicht und spart sich mit ``with_prestige=False`` die Abfrage.
    prestige = await prestige_map(db, open_ids) if with_prestige else {}
    out = {}
    for uid in ids:
        user = users.get(uid) or {}
        if uid in open_ids:
            out[uid] = {"id": uid, "username": user.get("username"), "avatar_url": avatars.get(uid),
                        "display_name": user.get("display_name") or user.get("username") or "Benutzer",
                        **({"prestige": prestige.get(uid, 0)} if with_prestige else {})}
        else:
            out[uid] = {"id": stand_in_id(scope, uid), "username": None, "avatar_url": None,
                        "display_name": names.get(uid) or HIDDEN_PERSON_NAME}
    return out


async def public_label(db, user: dict | None) -> str:
    """Der Name einer Person für alle, die sie nicht kennen (Benachrichtigungen an eine Gruppe, #2700 Runde 5): bei
    gelistetem Profil der Anzeigename (sonst der Benutzername), sonst ``hidden_person_name``."""
    user_id = (user or {}).get("id")
    if not user_id:
        return HIDDEN_PERSON_NAME
    if user_id in await listed_accounts(db, [user_id]):
        return (user or {}).get("display_name") or (user or {}).get("username") or HIDDEN_PERSON_NAME
    return (await hidden_names(db, [user_id])).get(user_id) or HIDDEN_PERSON_NAME
