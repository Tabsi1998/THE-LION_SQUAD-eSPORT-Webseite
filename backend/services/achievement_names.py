"""Erfolgsnamen nach der Person („Schneekönig“ / „Schneekönigin“).

Der Katalog trägt je Gruppe und Stufe wahlweise eine weibliche Form (``name_f``, achievement_catalog/female_names.py).
Welche Form gilt, steht am Konto: ``achievement_name_form`` - ``male`` (heutige Form) oder ``female``. Ohne eigene Wahl
gilt die heutige Form - niemand wird ungefragt umbenannt (Fabian). Wer im Profil „weiblich“ angegeben und noch nicht
gewählt hat, bekommt auf der eigenen Erfolge-Seite einmal die Frage (``name_form_hint``); „Nein danke“ speichert ``male``.

Überall, wo ein Erfolg einer Person steht (eigenes und öffentliches Profil, Laufband, Erfolg der Woche, Teilen-Karte,
Zeremonie, Benachrichtigung, Discord), gilt ihre Form; der allgemeine Katalog ohne Person bleibt beim heutigen Namen.
Die Einstellung und das Geschlecht gehen nie nach außen - nur der aufgelöste Name, die Frage nur an die Person selbst.
"""
from __future__ import annotations

FIELD = "achievement_name_form"
FORMS = ("male", "female")
DEFAULT = "male"
# Aus dem Konto werden dafür nur ``gender`` und ``achievement_name_form`` gelesen - die Abfragen schreiben die Projektion
# aus (der Wächter tests/test_private_fields_guard_unit.py liest nur ausgeschriebene Felder).


def form_of(user: dict | None) -> str:
    """``female`` nur nach eigener Wahl - sonst ``male`` (= der heutige Name)."""
    return "female" if (user or {}).get(FIELD) == "female" else DEFAULT


def asks_for_form(user: dict | None) -> bool:
    """Die einmalige Frage nach der weiblichen Form: Geschlecht „weiblich“ im Profil und noch keine eigene Wahl."""
    user = user or {}
    return user.get("gender") == "female" and user.get(FIELD) not in FORMS


def name_for(doc: dict | None, form: str) -> str:
    """Der Name einer Gruppe oder Stufe in dieser Form - ohne weibliche Form der heutige."""
    doc = doc or {}
    if form == "female" and str(doc.get("name_f") or "").strip():
        return str(doc["name_f"])
    return str(doc.get("name") or "")


def personal(doc: dict, form: str) -> dict:
    """Eine Kopie mit dem Namen in dieser Form - ``name_f`` fällt weg, nach außen geht nur der aufgelöste Name."""
    out = dict(doc)
    out["name"] = name_for(doc, form)
    out.pop("name_f", None)
    return out


async def form_for(db, user_id: str | None) -> str:
    if not user_id:
        return DEFAULT
    return form_of(await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, "achievement_name_form": 1}))


async def forms_for(db, user_ids) -> dict[str, str]:
    ids = sorted({uid for uid in (user_ids or []) if uid})
    if not ids:
        return {}
    found = {row["id"]: form_of(row) async for row in db.users.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "achievement_name_form": 1})}
    return {uid: found.get(uid, DEFAULT) for uid in ids}


async def hint_for(db, user_id: str) -> bool:
    """Für die eigene Erfolge-Seite: ist die Frage nach der weiblichen Form fällig?"""
    return asks_for_form(await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, "gender": 1, "achievement_name_form": 1}))
