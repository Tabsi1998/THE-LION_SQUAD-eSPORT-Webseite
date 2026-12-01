"""Profilbilder in Listen mit anderen Personen (#2676): eine Regel für Events, Turniere und die Spielseite.

Die eigene Person sieht ihr Bild immer. Alle anderen - Gäste, Mitglieder, die Leitung, ein Speziallink - sehen es nur bei
einem Profil, das auf öffentlichen Listen stehen darf (``achievement_visibility.listed_accounts_query``: öffentlich, nicht
gesperrt, nicht deaktiviert, nicht gelöscht). Wer fremd ist, bekommt aus dieser Regel nur das Bild, nie Benutzername oder
Kennung; was eine Antwort sonst über die Person zeigt, regelt sie selbst.

Gerechnet wird aus den Rohdaten (Kennungen der Konten), bevor eine öffentliche Fassung die Kennung herausnimmt.
"""
from __future__ import annotations

from collections.abc import Iterable

from services.achievement_visibility import listed_accounts_query


async def visible_avatars(db, user_ids: Iterable[str | None], viewer: dict | None) -> dict[str, str]:
    """Kennung → Bild für alle Konten aus ``user_ids``, deren Bild ``viewer`` sehen darf - ohne Bild kein Eintrag."""
    ids = {str(user_id) for user_id in user_ids or () if user_id}
    if not ids:
        return {}
    query = listed_accounts_query(ids)
    own = (viewer or {}).get("id")
    if own and own in ids:
        query = {"$or": [query, {"id": own}]}
    users = await db.users.find(query, {"_id": 0, "id": 1, "avatar_url": 1}).to_list(len(ids))
    return {user["id"]: user["avatar_url"] for user in users if user.get("avatar_url")}
