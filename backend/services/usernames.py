"""Der Benutzername (#2126): eine Regel für neue Namen - gleich in frontend/src/lib/username.js.

Die Regel gilt beim Anlegen. Ältere Konten behalten ihren Namen, auch mit Leerzeichen oder nur in der Schreibweise
verschieden („Max“ und „max“): Die Anmeldung läuft über die E-Mail, Profile findet die exakte Schreibweise zuerst und
danach jede andere. Nichts wird umbenannt.

Eindeutig ohne Groß/klein (#2700): Jeder Name, der seither geschrieben wird (Registrierung, Google-Anlage, Einladung,
Wahl), trägt ``username_lower`` mit eindeutigem, lückenhaftem Index (``database.ensure_username_indexes``). Ältere Konten
haben das Feld nicht und stehen nicht im Index - ein Doppelter aus der Zeit davor verhindert ihn so nicht, und es braucht
keine Migration. Ihre Namen ändern sich nicht von selbst; ``username_taken`` prüft sie vorher. Zwei gleichzeitige neue
Namen fängt der Index: ``DuplicateKeyError`` heißt „vergeben“.
"""
import re
import secrets
import unicodedata
from collections.abc import Iterable
from urllib.parse import quote

USERNAME_PATTERN = re.compile(r"(?=.*[A-Za-z0-9])[A-Za-z0-9_.-]{3,32}")
# Ohne Feldnamen: services/validation_messages.py setzt „Benutzername:“ davor.
USERNAME_RULE = "3 bis 32 Zeichen, nur Buchstaben ohne Umlaute, Ziffern und _ . - (keine Leerzeichen), mindestens ein Buchstabe oder eine Ziffer"


def username_problem(username: str) -> str | None:
    return None if USERNAME_PATTERN.fullmatch(username or "") else USERNAME_RULE


def can_be_a_username(name: str) -> bool:
    """Vor jeder Suche: so lang oder mit NUL gab es nie einen Benutzernamen - die Antwort ist ohne Datenbank „nicht gefunden“."""
    return len(name) <= 200 and "\x00" not in name


def any_case(username: str) -> dict:
    """Die Abfrage für denselben Namen in jeder Schreibweise."""
    return {"username": {"$regex": f"^{re.escape(username)}$", "$options": "i"}}


async def username_taken(db, username: str) -> bool:
    return bool(await db.users.find_one(any_case(username), {"_id": 0, "id": 1}))


# Reservierte Namen (#2700, Entscheidung Runde 4): Sie gibt es bei Registrierung, Wahl und Ändern nicht - ohne Unterschied
# der Schreibweise. Die Erwähnungen der Leitung im Matchchat (``@leitung`` usw.) gehören dazu; „Loewe“ mit Ziffern vergibt
# nur der Server (``neutral_username``). Bestehende Konten mit solchen Namen behalten sie; den eigenen Namen bestätigen geht.
STAFF_MENTION_HANDLES = {"leitung", "turnierleitung", "orga", "organizer", "staff", "admin", "referee", "schiri", "scorekeeper"}
RESERVED_USERNAMES = frozenset({"admin", "administrator", "leitung", "turnierleitung", "support", "moderator", "mod", "staff",
                                "system", "spieler", "teilnehmer", "lionsquad", "tls"} | STAFF_MENTION_HANDLES)
RESERVED_NEUTRAL = re.compile(r"loewe\d+")
USERNAME_RESERVED = "Benutzername ist reserviert"


def username_reserved(username: str) -> bool:
    name = (username or "").strip().lower()
    return name in RESERVED_USERNAMES or bool(RESERVED_NEUTRAL.fullmatch(name))


def username_fields(username: str) -> dict:
    """Was beim Schreiben eines Namens mitgeht: der Name und sein Schlüssel ohne Groß/klein für den eindeutigen Index."""
    return {"username": username, "username_lower": username.lower()}


def username_from_name(name: str | None) -> str:
    """Ein gültiger Vorschlag aus einem Klarnamen (Google-Anmeldung): „Jörg Müller“ wird zu „Jorg_Muller“."""
    plain = unicodedata.normalize("NFKD", (name or "").replace("ß", "ss")).encode("ascii", "ignore").decode()
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", plain).strip("_.-")[:20]
    return cleaned if len(cleaned) >= 3 else "player"


def profile_path(username: str) -> str:
    return f"/u/{quote(str(username), safe='')}"


def registration_name(name: str | None, user: dict) -> str | None:
    """Der Startname einer Selbstanmeldung (#2700, Entscheidung Runde 4): Ist er der Anzeigename des Kontos (ohne
    Leerzeichen am Rand und ohne Groß/klein) und nicht der Benutzername, gilt der Benutzername - der Anzeigename kann ein
    echter Name sein, und die App schickt ihn bis zu ihrem nächsten Paket von selbst mit. Ein bewusst anderer Name bleibt."""
    text = (name or "").strip().casefold()
    display = (user.get("display_name") or "").strip().casefold()
    username = user.get("username") or ""
    if text and text == display and text != username.casefold() and username:
        return username
    return name


# ---------------------------------------------------------------- Selbst gewählt? (#2700, Entscheidung Fabian 01.12.)
#
# Der Benutzername ist immer sichtbar. Darum wählt ihn die Person selbst: Neue Google-Konten bekommen einen neutralen
# Vorschlag („Loewe1234“ - nie aus dem Klarnamen, den Google liefert) und wählen oder bestätigen ihn beim ersten Anmelden
# (``username_chosen``: False, bis es geschehen ist). Ältere Google-Konten tragen einen aus dem Klarnamen gebildeten Namen
# (``username_from_name``) und haben den Merker nicht: Sie werden zur Laufzeit erkannt, ohne Migration. Solange der Name nicht
# selbst gewählt ist und das Profil privat, steht die Person öffentlich als „Spieler“ da (``profile_avatars``).

NEUTRAL_PREFIX = "Loewe"
# Die Herkunft der Einwilligungen bei der Anlage mit Google (``routes/auth_routes._record_registration_consents``).
GOOGLE_REGISTRATION_SOURCE = "google_registration"
# Was ``username_auto_named`` vom Konto braucht.
USERNAME_CHOICE_FIELDS = {"id": 1, "username_chosen": 1, "auth_provider": 1}


def neutral_username() -> str:
    """Ein neutraler Vorschlag für ein neues Google-Konto: „Loewe“ und vier Ziffern. Er verrät nichts über die Person und
    passt zur Regel; die Person ändert ihn ohnehin beim ersten Anmelden oder bestätigt ihn bewusst."""
    return f"{NEUTRAL_PREFIX}{secrets.randbelow(9000) + 1000}"


def username_auto_named(user: dict | None) -> bool | None:
    """Ist der Benutzername automatisch vergeben und noch nicht selbst gewählt oder bestätigt?

    Der Merker ``username_chosen`` entscheidet, wo er steht. Fehlt er, gilt der Name als gewählt - außer bei einem Konto aus
    der Google-Anlage: ``auth_provider`` „google“ heißt sicher ja. „hybrid“ ist ein Google-Konto, das später ein Passwort
    bekam, ein Passwort-Konto, das Google verknüpft hat, oder eine Einladung mit gesetztem Passwort - ``None``: das klärt
    erst die Einwilligung aus der Anlage (``auto_named_ids``). Benutzernamen lassen sich sonst nicht ändern, ein
    Google-Konto ohne Merker trägt also noch den Namen aus der Anlage. (Die Google-Kennung selbst ist ein privates Feld und
    wird dafür nicht gelesen.)"""
    user = user or {}
    if user.get("username_chosen") is not None:
        return not bool(user["username_chosen"])
    provider = user.get("auth_provider")
    if provider == "google":
        return True
    if provider == "hybrid":
        return None
    return False


def username_state(user: dict | None, *, auto_named: bool | None = None) -> dict:
    """Für die eigene Antwort (Anmeldung, ``/auth/me``): ``username_chosen`` (wirksam), ``username_choice_required`` (ein
    neues Google-Konto wählt seinen Namen, bevor es weitergeht) und ``username_hint`` (ein älteres, automatisch benanntes
    Konto sieht einmal „Benutzername wählen?“ in Mein Bereich, bis es ihn schließt). ``auto_named`` klärt den offenen Fall
    aus ``username_auto_named`` von außen."""
    user = user or {}
    auto = auto_named if auto_named is not None else username_auto_named(user) is True
    required = user.get("username_chosen") is False
    return {"username_chosen": not auto, "username_choice_required": required,
            "username_hint": bool(auto and not required and not user.get("username_hint_closed_at"))}


# Automatisch benannte Altkonten (Entscheidung Runde 4): anmelden erst nach der Wahl - Turnier, Event und Liga antworten
# 409 mit diesem Satz; das Web führt dann zu /benutzername (``frontend/src/lib/username.js``).
CHOOSE_USERNAME_FIRST = "Bitte wähle zuerst deinen Benutzernamen."


async def username_still_open(db, user_id: str) -> bool:
    """Ist der Name dieses Kontos noch automatisch vergeben (neues Google-Konto vor der Wahl, älteres ohne Merker)?"""
    user = await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, "username_chosen": 1, "auth_provider": 1})
    return bool(user) and user["id"] in await auto_named_ids(db, [user])


async def auto_named_ids(db, users: Iterable[dict]) -> set[str]:
    """Die Kennungen der Konten aus ``users`` (mit ``USERNAME_CHOICE_FIELDS``), deren Name noch automatisch vergeben ist -
    die offenen Fälle aus ``username_auto_named`` mit einer Abfrage auf die Einwilligungen der Google-Anlage."""
    sure, unsure = set(), []
    for user in users:
        verdict = username_auto_named(user)
        if verdict is True:
            sure.add(user["id"])
        elif verdict is None:
            unsure.append(user["id"])
    if unsure:
        found = await db.consent_records.distinct("user_id", {"user_id": {"$in": sorted(unsure)}, "source": GOOGLE_REGISTRATION_SOURCE})
        sure.update(user_id for user_id in found if user_id)
    return sure
