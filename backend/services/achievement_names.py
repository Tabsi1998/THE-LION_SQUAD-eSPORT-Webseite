"""Erfolgsnamen nach der Person („Schneekönig“ / „Schneekönigin“).

Der Katalog trägt je Gruppe und Stufe wahlweise eine weibliche Form (``name_f``, achievement_catalog/female_names.py).
Welche Form gilt, steht am Konto: ``achievement_name_form`` - ``auto`` (Vorgabe), ``male`` oder ``female``. Automatisch
heißt: mit Geschlecht „weiblich“ im Profil die weibliche Form, sonst der heutige Name.

Überall, wo ein Erfolg einer Person steht (eigenes und öffentliches Profil, Laufband, Erfolg der Woche, Teilen-Karte,
Zeremonie, Benachrichtigung, Discord), gilt ihre Form; der allgemeine Katalog ohne Person bleibt beim heutigen Namen.
Die Einstellung selbst geht nie nach außen - nur der aufgelöste Name.
"""
from __future__ import annotations

FIELD = "achievement_name_form"
FORMS = ("auto", "male", "female")
DEFAULT = "male"
# Aus dem Konto werden dafür nur ``gender`` und ``achievement_name_form`` gelesen - die Abfragen schreiben die Projektion
# aus (der Wächter tests/test_private_fields_guard_unit.py liest nur ausgeschriebene Felder).


def form_of(user: dict | None) -> str:
    """``female`` oder ``male`` (= der heutige Name)."""
    user = user or {}
    choice = user.get(FIELD) or "auto"
    if choice in ("male", "female"):
        return choice
    return "female" if user.get("gender") == "female" else DEFAULT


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
    return form_of(await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, "gender": 1, "achievement_name_form": 1}))


async def forms_for(db, user_ids) -> dict[str, str]:
    ids = sorted({uid for uid in (user_ids or []) if uid})
    if not ids:
        return {}
    found = {row["id"]: form_of(row) async for row in db.users.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "gender": 1, "achievement_name_form": 1})}
    return {uid: found.get(uid, DEFAULT) for uid in ids}
