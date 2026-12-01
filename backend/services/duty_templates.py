"""Vorlagen für Bereiche im Dienstplan (#2635, Stufe 2): ``duty_area_templates``.

Ein Bereich lässt sich als Vorlage speichern und beim Anlegen eines Bereichs wieder wählen: Name, Beschreibung, Aufgaben, Farbe
und die Standard-Besetzung (mindestens / gewünscht). Ansprechperson, Telefon, Standort und Zeiten gehören zum Event und stehen
nie in einer Vorlage. Vorlagen gelten für alle Events; der Name ist eindeutig (ohne Groß- und Kleinschreibung) - wer unter einem
vorhandenen Namen speichert, aktualisiert diese Vorlage. Vereinsinhalt: nur die Kennung, wer angelegt bzw. geändert hat.
"""
from __future__ import annotations

from pymongo.errors import DuplicateKeyError

from models import new_id, now_utc
from services import duty_roster
from services.duty_roster import DutyError

TEMPLATE_MAX = 100


def _key(name: str) -> str:
    return " ".join(name.split()).casefold()


def _view(row: dict) -> dict:
    return {key: row.get(key) for key in ("id", "name", "description", "tasks", "color", "min", "want", "updated_at")}


async def list_templates(db) -> list[dict]:
    rows = await db.duty_area_templates.find({}, {"_id": 0}).to_list(TEMPLATE_MAX + 10)
    return [_view(row) for row in sorted(rows, key=lambda row: (row.get("name_key") or "", row["id"]))]


def _fields(raw: dict) -> dict:
    name = duty_roster._clean_text(raw.get("name"), duty_roster.NAME_MAX)
    if not name:
        raise DutyError(400, "Bitte einen Namen für die Vorlage eingeben.")
    tasks = [duty_roster._clean_text(task, duty_roster.TASK_MAX) for task in raw.get("tasks") or []]
    tasks = [task for task in tasks if task]
    if len(tasks) > duty_roster.TASKS_MAX:
        raise DutyError(400, f"Höchstens {duty_roster.TASKS_MAX} Aufgaben je Bereich.")
    color = str(raw.get("color") or "").strip()
    if color and not duty_roster._COLOR.match(color):
        raise DutyError(400, "Die Farbe ist kein Farbwert (#RRGGBB).")
    need, want = int(raw.get("min") or 0), int(raw.get("want") or 0)
    if not 0 <= need <= 99 or not 0 <= want <= 99:
        raise DutyError(400, "Besetzung zwischen 0 und 99.")
    return {"name": name, "name_key": _key(name), "description": duty_roster._clean_block(raw.get("description"), duty_roster.DESCRIPTION_MAX),
            "tasks": tasks, "color": color.upper() or None, "min": need, "want": max(want, need)}


async def save(db, raw: dict, me: dict, _again: bool = True) -> dict:
    """Neu anlegen oder - gleicher Name - die vorhandene Vorlage aktualisieren. ``updated``: es gab sie schon."""
    fields = _fields(raw)
    stamp = now_utc().isoformat()
    existing = await db.duty_area_templates.find_one({"name_key": fields["name_key"]}, {"_id": 0, "id": 1})
    if existing:
        await db.duty_area_templates.update_one({"id": existing["id"]}, {"$set": {**fields, "updated_at": stamp, "updated_by": me["id"]}})
        await _audit(db, "duty.template.update", me, existing["id"])
        return {"id": existing["id"], "updated": True}
    if await db.duty_area_templates.count_documents({}) >= TEMPLATE_MAX:
        raise DutyError(400, f"Höchstens {TEMPLATE_MAX} Vorlagen – bitte zuerst eine löschen.")
    doc = {"id": new_id(), **fields, "created_at": stamp, "created_by": me["id"], "updated_at": stamp, "updated_by": me["id"]}
    try:
        await db.duty_area_templates.insert_one(dict(doc))
    except DuplicateKeyError:
        # Gleichzeitig unter demselben Namen gespeichert - dann gilt die andere; diese aktualisiert sie.
        if not _again:
            raise DutyError(409, "Gerade speichert jemand anderes eine Vorlage mit diesem Namen. Bitte noch einmal versuchen.") from None
        return await save(db, raw, me, _again=False)
    await _audit(db, "duty.template.create", me, doc["id"])
    return {"id": doc["id"], "updated": False}


async def delete(db, template_id: str, me: dict) -> None:
    result = await db.duty_area_templates.delete_one({"id": template_id})
    if not result.deleted_count:
        raise DutyError(404, "Diese Vorlage gibt es nicht (mehr).")
    await _audit(db, "duty.template.delete", me, template_id)


async def _audit(db, action: str, me: dict, template_id: str) -> None:
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "actor_id": me["id"], "target_id": template_id,
                                    "data": {"template_id": template_id}, "created_at": now_utc().isoformat()})
