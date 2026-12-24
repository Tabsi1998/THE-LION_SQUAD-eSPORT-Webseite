"""Personensuche nach der Profilregel (#2700, Entscheidung Fabian 01.12.2026): Direktnachricht, Team-Einladung und die
Erwähnung im Turnier.

- Öffentliche Profile (gelistet: ``privacy_public_profile``, nicht gelöscht) findet man wie bisher mit jedem Teil von
  Benutzername oder Anzeigename und sieht sie wie bisher.
- Private Profile findet man nur mit dem exakten Benutzernamen (ohne Groß- und Kleinschreibung). Angezeigt wird dann nur
  der Benutzername - im angezeigten Namen und als ``username`` (den hat die Person ja eingetippt) -, ohne Anzeigename,
  Bild und ``is_club_member``. Die Kennung bleibt in der Antwort: Nachricht schreiben und Einladen brauchen sie, und wer
  den exakten Benutzernamen kennt, erfährt über die Kennung nichts Neues - eine Ersatzkennung würde die Aktion nur
  umständlich machen.
- Kontakte findet und sieht man wie bisher (``contacts_of``). Kontakt ist, wer einem selbst schon geschrieben hat
  (Entscheidung Runde 4), mit wem eine Freundschaft angenommen ist und wer einem eine Freundschaft angeboten hat (Runde 5).
  Wer einer privaten Person schreibt oder ihr eine Freundschaft anbietet, sieht von ihr bis zur Antwort bzw. Annahme nur
  den Benutzernamen - in Chatliste und Chat (``routes/message_routes.py``), in der Freundesliste, der Blockliste und den
  offenen Team-Einladungen (``shown_contact``).
- Automatisch benannte Altkonten (Name aus der Google-Anlage, noch nicht gewählt) findet niemand über den exakten Namen
  (Entscheidung Runde 4, ``findable``) - er ist ja noch nicht der eigene.

Gesperrte und abgeschaltete Konten schließen die Routen selbst aus (``is_active``, ``is_banned``).
"""
from __future__ import annotations

import re

from services.usernames import any_case, auto_named_ids

# Höchstens so viele Suchen je Minute und Konto, je Suche gezählt (Runden 4 und 5, ``rate_limit.enforce_rate_limit``) - der
# exakte Benutzername soll sich nicht durchprobieren lassen. Streng nur, wo private Treffer über ihn möglich sind
# (Direktnachricht, Team-Einladung); Erwähnungen und die Turnierleitung haben die höhere Grenze (``search_limit``).
SEARCH_LIMIT = 30
SEARCH_LIMIT_WIDE = 120
SEARCH_WINDOW_SECONDS = 60


def search_limit(user: dict | None, *, exact_private_hits: bool) -> int:
    from services.permissions import is_confirmed_tournament_lead

    return SEARCH_LIMIT if exact_private_hits and not is_confirmed_tournament_lead(user) else SEARCH_LIMIT_WIDE

# Felder, die nur die Entscheidung tragen - sie verlassen den Server nicht.
DECISION_FIELDS = ("privacy_public_profile", "anonymized_at", "username_chosen", "auth_provider")


async def contacts_of(db, me_id: str) -> set[str]:
    """Die Kontakte von ``me_id``: wer einem selbst geschrieben hat, angenommene Freundschaften und Freundschaftsanfragen an
    einen selbst. Eigene Nachrichten und eigene, noch offene Anfragen machen niemanden zum Kontakt."""
    received = await db.direct_messages.distinct("sender_id", {"recipient_id": me_id})
    rows = await db.friendships.find(
        {"$or": [{"requester_id": me_id}, {"recipient_id": me_id}], "status": {"$in": ["accepted", "pending"]}},
        {"_id": 0, "requester_id": 1, "recipient_id": 1, "status": 1},
    ).to_list(2000)
    friends = {row.get("recipient_id") if row.get("requester_id") == me_id else row.get("requester_id")
               for row in rows if row.get("status") == "accepted" or row.get("recipient_id") == me_id}
    return {user_id for user_id in [*received, *friends] if user_id and user_id != me_id}


async def shown_contact(db, users: dict[str, dict], me_id: str, contacts: set[str] | None = None) -> dict[str, dict]:
    """Personen aus einer eigenen Liste (Freunde, Blockliste, Einladungen) nach der Profilregel: ``users`` je Kennung mit
    ``username``, ``display_name``, ``avatar_url``, ``privacy_public_profile`` und ``anonymized_at``. Zurück kommen sie ohne die
    Entscheidungsfelder; private Profile, die kein Kontakt sind, nur mit dem Benutzernamen. Die eigene Person wie sie ist."""
    if contacts is None:
        contacts = await contacts_of(db, me_id)
    known = contacts | {me_id}
    return {user_id: shown_person(user, known) for user_id, user in users.items()}


def search_text(q: str | None) -> str:
    """Das Suchwort: ohne Leerzeichen am Rand und ohne ``@`` am Anfang - „@name“ sucht wie „name“ (Runde 4)."""
    return (q or "").strip().lstrip("@").strip()


def search_filter(needle: str | None, contacts: set[str]) -> dict:
    """Wen die Suche findet: gelistete Profile und Kontakte mit jedem Teil von Benutzer- oder Anzeigename, alle anderen
    nur mit dem exakten Benutzernamen. Ohne Suchwort nur gelistete Profile und Kontakte."""
    listed = {"privacy_public_profile": True, "anonymized_at": None}
    known = {"id": {"$in": sorted(contacts)}}
    text = search_text(needle)
    if not text:
        return {"$or": [listed, known]}
    pattern = re.escape(text)
    partial = {"$or": [{"username": {"$regex": pattern, "$options": "i"}}, {"display_name": {"$regex": pattern, "$options": "i"}}]}
    return {"$or": [{"$and": [partial, listed]}, {"$and": [partial, known]}, any_case(text)]}


def _listed(user: dict) -> bool:
    return user.get("privacy_public_profile") is True and not user.get("anonymized_at")


async def findable(db, users: list[dict], contacts: set[str]) -> list[dict]:
    """Die Treffer ohne automatisch benannte Altkonten, die nur über den exakten Namen gefunden wurden (weder gelistet noch
    Kontakt). ``users`` tragen ``usernames.USERNAME_CHOICE_FIELDS`` und die Entscheidungsfelder."""
    exact_only = [user for user in users if not _listed(user) and user.get("id") not in contacts]
    auto = await auto_named_ids(db, exact_only) if exact_only else set()
    return [user for user in users if user.get("id") not in auto]


def person_visible(user: dict, contacts: set[str]) -> bool:
    """Darf die suchende Person Name und Bild sehen (öffentlich gelistet oder Kontakt)?"""
    return bool(_listed(user) or user.get("id") in contacts)


def shown_person(user: dict, contacts: set[str]) -> dict:
    """Ein Treffer, wie die suchende Person ihn sieht - ohne die Entscheidungsfelder. Ein privates Profil, das kein
    Kontakt ist (also über den exakten Benutzernamen gefunden), nur mit dem Benutzernamen."""
    shown = {key: value for key, value in user.items() if key not in DECISION_FIELDS}
    if person_visible(user, contacts):
        return shown
    shown.pop("is_club_member", None)
    shown.update({"display_name": user.get("username"), "avatar_url": None})
    return shown
