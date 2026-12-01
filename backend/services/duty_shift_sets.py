"""Schicht-Sätze als Vorlage (#2718): ``duty_shift_templates``, z. B. „Früh/Spät“ oder „Früh/Spät/Nacht“.

Eine eigene Sammlung neben den Vorlagen für Bereiche (``duty_area_templates``) - begründet: Ein Schicht-Satz ist eine Liste von
Schichten (Name, Beginn, Ende), keine Bereichsangabe; in einer gemeinsamen Sammlung bräuchte jede Abfrage und jede Prüfung eine
Weiche nach der Art. Das Muster ist dasselbe: Name eindeutig ohne Groß- und Kleinschreibung, unter einem vorhandenen Namen
gespeichert aktualisiert es den Satz, höchstens ``TEMPLATE_MAX``, Vereinsinhalt mit nur der Kennung, wer angelegt bzw. geändert hat.

Tage stehen nie in einem Satz - sie gehören zum Event. Beim Übernehmen gilt jede Schicht an allen Tagen des Plans; die Leitung
wählt danach ab, was nicht passt.
"""
from __future__ import annotations

from pymongo.errors import DuplicateKeyError

from models import new_id, now_utc
from services import duty_shift_defs
from services.duty_roster import DutyError

TEMPLATE_MAX = 50


def _key(name: str) -> str:
    return " ".join(name.split()).casefold()


def _view(row: dict) -> dict:
    return {key: row.get(key) for key in ("id", "name", "shifts", "updated_at")}


async def list_sets(db) -> list[dict]:
    rows = await db.duty_shift_templates.find({}, {"_id": 0}).to_list(TEMPLATE_MAX + 10)
    return [_view(row) for row in sorted(rows, key=lambda row: (row.get("name_key") or "", row["id"]))]


def _fields(raw: dict) -> dict:
    name = " ".join(str(raw.get("name") or "").split())[:duty_shift_defs.NAME_MAX * 2]
    if not name:
        raise DutyError(400, "Bitte einen Namen für den Schicht-Satz eingeben (z. B. Früh/Spät).")
    try:
        shifts = duty_shift_defs.clean_defs([{**row, "days": None} for row in raw.get("shifts") or [] if isinstance(row, dict)], [])
    except duty_shift_defs.DefError as exc:
        raise DutyError(400, str(exc)) from None
    if not shifts:
        raise DutyError(400, "Ein Schicht-Satz braucht mindestens eine Schicht.")
    return {"name": name, "name_key": _key(name), "shifts": [{key: row[key] for key in ("name", "start", "end")} for row in shifts]}


async def save(db, raw: dict, me: dict, _again: bool = True) -> dict:
    """Neu anlegen oder - gleicher Name - den vorhandenen Satz aktualisieren. ``updated``: es gab ihn schon."""
    fields = _fields(raw)
    stamp = now_utc().isoformat()
    existing = await db.duty_shift_templates.find_one({"name_key": fields["name_key"]}, {"_id": 0, "id": 1})
    if existing:
        await db.duty_shift_templates.update_one({"id": existing["id"]}, {"$set": {**fields, "updated_at": stamp, "updated_by": me["id"]}})
        await _audit(db, "duty.shift_set.update", me, existing["id"])
        return {"id": existing["id"], "updated": True}
    if await db.duty_shift_templates.count_documents({}) >= TEMPLATE_MAX:
        raise DutyError(400, f"Höchstens {TEMPLATE_MAX} Schicht-Sätze – bitte zuerst einen löschen.")
    doc = {"id": new_id(), **fields, "created_at": stamp, "created_by": me["id"], "updated_at": stamp, "updated_by": me["id"]}
    try:
        await db.duty_shift_templates.insert_one(dict(doc))
    except DuplicateKeyError:
        if not _again:
            raise DutyError(409, "Gerade speichert jemand anderes einen Schicht-Satz mit diesem Namen. Bitte noch einmal versuchen.") from None
        return await save(db, raw, me, _again=False)
    await _audit(db, "duty.shift_set.create", me, doc["id"])
    return {"id": doc["id"], "updated": False}


async def delete(db, set_id: str, me: dict) -> None:
    result = await db.duty_shift_templates.delete_one({"id": set_id})
    if not result.deleted_count:
        raise DutyError(404, "Diesen Schicht-Satz gibt es nicht (mehr).")
    await _audit(db, "duty.shift_set.delete", me, set_id)


async def _audit(db, action: str, me: dict, set_id: str) -> None:
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "actor_id": me["id"], "target_id": set_id,
                                    "data": {"shift_set_id": set_id}, "created_at": now_utc().isoformat()})
