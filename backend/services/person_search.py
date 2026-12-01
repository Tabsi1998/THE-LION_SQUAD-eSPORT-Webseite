"""Personensuche nach der Profilregel (#2700, Entscheidung Fabian 01.12.2026): Direktnachricht, Team-Einladung und die
Erwähnung im Turnier.

- Öffentliche Profile (gelistet: ``privacy_public_profile``, nicht gelöscht) findet man wie bisher mit jedem Teil von
  Benutzername oder Anzeigename und sieht sie wie bisher.
- Private Profile findet man nur mit dem exakten Benutzernamen (ohne Groß- und Kleinschreibung). Angezeigt wird dann nur
  der Benutzername - im angezeigten Namen und als ``username`` (den hat die Person ja eingetippt) -, ohne Anzeigename,
  Bild und ``is_club_member``. Die Kennung bleibt in der Antwort: Nachricht schreiben und Einladen brauchen sie, und wer
  den exakten Benutzernamen kennt, erfährt über die Kennung nichts Neues - eine Ersatzkennung würde die Aktion nur
  umständlich machen.
- Kontakte findet und sieht man wie bisher. Kontakt ist nur, wer einem selbst schon geschrieben hat (Entscheidung
  Runde 4): Wer einer privaten Person schreibt, sieht von ihr bis zu ihrer Antwort auch in der Chatliste und im Chat nur
  den Benutzernamen (``routes/message_routes.py``).

Gesperrte und abgeschaltete Konten schließen die Routen selbst aus (``is_active``, ``is_banned``).
"""
from __future__ import annotations

import re

from services.usernames import any_case

# Felder, die nur die Entscheidung tragen - sie verlassen den Server nicht.
DECISION_FIELDS = ("privacy_public_profile", "anonymized_at")


async def chat_partners(db, me_id: str) -> set[str]:
    """Wer ``me_id`` schon selbst geschrieben hat: Nur empfangene Nachrichten machen eine Person zum Kontakt, eigene nicht."""
    received = await db.direct_messages.distinct("sender_id", {"recipient_id": me_id})
    return {user_id for user_id in received if user_id and user_id != me_id}


def search_filter(needle: str | None, contacts: set[str]) -> dict:
    """Wen die Suche findet: gelistete Profile und Kontakte mit jedem Teil von Benutzer- oder Anzeigename, alle anderen
    nur mit dem exakten Benutzernamen. Ohne Suchwort nur gelistete Profile und Kontakte."""
    listed = {"privacy_public_profile": True, "anonymized_at": None}
    known = {"id": {"$in": sorted(contacts)}}
    text = (needle or "").strip()
    if not text:
        return {"$or": [listed, known]}
    pattern = re.escape(text)
    partial = {"$or": [{"username": {"$regex": pattern, "$options": "i"}}, {"display_name": {"$regex": pattern, "$options": "i"}}]}
    return {"$or": [{"$and": [partial, listed]}, {"$and": [partial, known]}, any_case(text)]}


def shown_person(user: dict, contacts: set[str]) -> dict:
    """Ein Treffer, wie die suchende Person ihn sieht - ohne die Entscheidungsfelder. Ein privates Profil, das kein
    Kontakt ist (also über den exakten Benutzernamen gefunden), nur mit dem Benutzernamen."""
    listed = user.get("privacy_public_profile") is True and not user.get("anonymized_at")
    shown = {key: value for key, value in user.items() if key not in DECISION_FIELDS}
    if listed or user.get("id") in contacts:
        return shown
    shown.pop("is_club_member", None)
    shown.update({"display_name": user.get("username"), "avatar_url": None})
    return shown
