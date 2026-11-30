"""Unter-Events (#2663): ein Event gehört zu einem anderen - etwa die vereinsinterne LAN nach der öffentlichen Messe.

Gespeichert wird nur am Unter-Event (``parent_event_id``); das Haupt-Event selbst ändert sich nicht. Darum bleibt alles, was
das Haupt-Event nach außen zeigt (Liste, Suche, Sitemap, Link-Vorschau, ICS, Abo), wie es war. Das Unter-Event kommt nur
über ``sub_events`` an der Event-Seite des Haupt-Events dazu - je Person gefiltert, mit derselben Regel wie die Event-Seite
des Unter-Events selbst (``lead_can_see`` oder ein gültiger Speziallink). Entwürfe und Abgesagte stehen nie im Kasten.

Eine Ebene, keine Kette: Ein Haupt-Event ist selbst kein Unter-Event, und ein Event mit Unter-Events hängt an keinem.
"""
from __future__ import annotations

from services.access_links import public_access_link_payload, validate_access_link
from services.permissions import is_confirmed_tournament_lead
from services.visibility import lead_can_see

FIELD = "parent_event_id"
# Nie im Kasten „Dazu gehört“: Entwürfe und Abgesagte - die sieht die Leitung in der Verwaltung.
HIDDEN_STATUSES = ("draft", "cancelled")
# An einem archivierten Haupt-Event hängt nichts mehr (es verliert beim Archivieren seine Unter-Events).
CLOSED_PARENT_STATUSES = ("archived",)
LIMIT = 50

SELF = "Ein Event kann nicht zu sich selbst gehören."
MISSING = "Das gewählte Haupt-Event gibt es nicht (mehr)."
PARENT_IS_CHILD = "Das gewählte Event gehört selbst schon zu einem anderen – Unter-Events lassen sich nicht verschachteln."
HAS_CHILDREN = "Zu diesem Event gehören selbst Unter-Events – es kann darum nicht an einem anderen hängen."
ARCHIVED = "Das gewählte Haupt-Event ist archiviert – an ihm lässt sich nichts mehr anhängen."

_SUB_FIELDS = ("id", "slug", "name", "visibility", "status", "start_date", "end_date", "location", "city", "is_online")
_ADMIN_FIELDS = ("id", "slug", "name", "visibility", "status", "start_date")


class ParentError(Exception):
    def __init__(self, detail: str, status: int = 400):
        super().__init__(detail)
        self.detail = detail
        self.status = status


def _projection(fields) -> dict:
    return {"_id": 0, **{field: 1 for field in fields}}


async def validate(db, event_id: str | None, parent_id) -> str | None:
    """Die Kennung des Haupt-Events, wie sie gespeichert wird - leer heißt: gehört zu keinem. ``event_id`` ist das Event,
    das gerade gespeichert wird (beim Anlegen leer). Sonst ``ParentError`` mit dem Satz für die Verwaltung."""
    parent_id = str(parent_id or "").strip()
    if not parent_id:
        return None
    if event_id and parent_id == event_id:
        raise ParentError(SELF)
    parent = await db.events.find_one({"id": parent_id}, {"_id": 0, "id": 1, "status": 1, FIELD: 1})
    if not parent:
        raise ParentError(MISSING)
    if parent.get(FIELD):
        raise ParentError(PARENT_IS_CHILD)
    if parent.get("status") in CLOSED_PARENT_STATUSES:
        raise ParentError(ARCHIVED)
    if event_id and await db.events.find_one({FIELD: event_id}, {"_id": 1}):
        raise ParentError(HAS_CHILDREN)
    return parent_id


async def detach_children(db, parent_id: str) -> int:
    """Haupt-Event gelöscht oder archiviert: Die Unter-Events bleiben, sie verlieren nur den Bezug."""
    if not parent_id:
        return 0
    result = await db.events.update_many({FIELD: parent_id}, {"$set": {FIELD: None}})
    return int(result.modified_count or 0)


def _sort_key(row: dict):
    return (str(row.get("start_date") or "9999"), str(row.get("name") or "").lower(), row.get("id") or "")


async def public_sub_events(db, parent: dict, user: dict | None, access: str | None = None) -> list[dict]:
    """Der Kasten „Dazu gehört“: nur, was die Person sehen darf - nach der Regel der Event-Seite (``lead_can_see``) oder
    mit einem gültigen Speziallink des Unter-Events. Entwürfe und Abgesagte nie. Nur Titel, Zeit, Ort, Sichtbarkeit."""
    rows = await db.events.find(
        {FIELD: parent["id"], "status": {"$nin": list(HIDDEN_STATUSES)}}, _projection(_SUB_FIELDS),
    ).to_list(LIMIT)
    out: list[dict] = []
    for row in rows:
        link = await validate_access_link(db, access, "event", row["id"], user, "view")
        if not link and not await lead_can_see(user, row.get("visibility") or "public"):
            continue
        item = {field: row.get(field) for field in _SUB_FIELDS}
        if link:
            item["access_link"] = public_access_link_payload(link)
        out.append(item)
    out.sort(key=_sort_key)
    return out


async def public_parent(db, event: dict, user: dict | None) -> dict | None:
    """Der Rückverweis „Teil von …“ am Unter-Event - nur, wenn die Person das Haupt-Event sehen darf."""
    parent_id = event.get(FIELD)
    if not parent_id:
        return None
    parent = await db.events.find_one({"id": parent_id}, {"_id": 0, "id": 1, "slug": 1, "name": 1, "status": 1, "visibility": 1})
    if not parent:
        return None
    if parent.get("status") == "draft" and not is_confirmed_tournament_lead(user):
        return None
    if not await lead_can_see(user, parent.get("visibility") or "public"):
        return None
    return {"id": parent["id"], "slug": parent.get("slug"), "name": parent.get("name")}


async def admin_view(db, event: dict) -> dict:
    """Für die Bearbeiten-Seite: das Haupt-Event und alle Unter-Events, auch Entwürfe und Abgesagte."""
    parent = None
    if event.get(FIELD):
        parent = await db.events.find_one({"id": event[FIELD]}, _projection(_ADMIN_FIELDS))
    children = await db.events.find({FIELD: event["id"]}, _projection(_ADMIN_FIELDS)).to_list(LIMIT)
    children.sort(key=_sort_key)
    return {"parent_event": parent, "sub_events": children}
