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
HIDDEN_PARENT = "Dieses Event gehört zu einem Event, das du nicht sehen darfst – den Bezug ändert, wer beide sieht."

_SUB_FIELDS = ("id", "slug", "name", "visibility", "status", "start_date", "end_date", "location", "city", "is_online")
_ADMIN_FIELDS = ("id", "slug", "name", "visibility", "status", "start_date")


class ParentError(Exception):
    def __init__(self, detail: str, status: int = 400):
        super().__init__(detail)
        self.detail = detail
        self.status = status


def _projection(fields) -> dict:
    return {"_id": 0, **{field: 1 for field in fields}}


class _Seer:
    """Sieht die Person Events dieser Sichtbarkeit? Je Stufe einmal entschieden (wie ``filter_visible``) - die Bereiche
    einer Person brauchen Datenbank-Abfragen, und zwanzig Unter-Events sollen sie nicht zwanzigmal stellen."""

    def __init__(self, user: dict | None):
        self.user = user
        self.decided: dict[str, bool] = {}

    async def sees(self, visibility: str | None) -> bool:
        level = visibility or "public"
        if level not in self.decided:
            self.decided[level] = await lead_can_see(self.user, level)
        return self.decided[level]


async def validate(db, event_id: str | None, parent_id, user: dict | None = None) -> str | None:
    """Die Kennung des Haupt-Events, wie sie gespeichert wird - leer heißt: gehört zu keinem. ``event_id`` ist das Event,
    das gerade gespeichert wird (beim Anlegen leer), ``user`` die Person, die speichert. Sonst ``ParentError`` mit dem
    Satz für die Verwaltung.

    Ein Haupt-Event, das die Person nicht sehen darf (``lead_can_see``), gilt als nicht vorhanden - mit demselben Satz und
    vor allen anderen Prüfungen. So verrät kein Fehlertext, ob es eine Kennung gibt, ob sie archiviert ist oder selbst an
    einem Event hängt (Review #2663)."""
    parent_id = str(parent_id or "").strip()
    if not parent_id:
        return None
    if event_id and parent_id == event_id:
        raise ParentError(SELF)
    parent = await db.events.find_one({"id": parent_id}, {"_id": 0, "id": 1, "status": 1, "visibility": 1, FIELD: 1})
    if not parent or not await lead_can_see(user, parent.get("visibility") or "public"):
        raise ParentError(MISSING)
    if parent.get(FIELD):
        raise ParentError(PARENT_IS_CHILD)
    if parent.get("status") in CLOSED_PARENT_STATUSES:
        raise ParentError(ARCHIVED)
    if event_id and await db.events.find_one({FIELD: event_id}, {"_id": 1}):
        raise ParentError(HAS_CHILDREN)
    return parent_id


async def refuse_hidden_change(db, existing: dict, new_parent_id: str | None, user: dict | None) -> None:
    """Hängt das Event an einem Haupt-Event, das die Person nicht sehen darf, ändert sie den Bezug nicht - weder lösen
    noch ersetzen. Die Maske zeigt ihr den Bezug nicht; ein Speichern soll ihn nicht unbemerkt verschwinden lassen."""
    current = existing.get(FIELD)
    if not current or current == (new_parent_id or None):
        return
    parent = await db.events.find_one({"id": current}, {"_id": 0, "visibility": 1})
    if parent and not await lead_can_see(user, parent.get("visibility") or "public"):
        raise ParentError(HIDDEN_PARENT, status=403)


async def detach_children(db, parent_id: str) -> int:
    """Haupt-Event gelöscht oder archiviert: Die Unter-Events bleiben, sie verlieren nur den Bezug."""
    if not parent_id:
        return 0
    result = await db.events.update_many({FIELD: parent_id}, {"$set": {FIELD: None}})
    return int(result.modified_count or 0)


# In der Datenbank sortiert, bevor die Grenze greift - sonst wären es bei mehr als ``LIMIT`` irgendwelche.
_DB_ORDER = [("start_date", 1), ("id", 1)]


async def public_sub_events(db, parent: dict, user: dict | None, access: str | None = None) -> list[dict]:
    """Der Kasten „Dazu gehört“: nur, was die Person sehen darf - nach der Regel der Event-Seite (``lead_can_see``) oder
    mit einem gültigen Speziallink des Unter-Events. Entwürfe und Abgesagte nie. Nur Titel, Zeit, Ort, Sichtbarkeit."""
    rows = await db.events.find(
        {FIELD: parent["id"], "status": {"$nin": list(HIDDEN_STATUSES)}}, _projection(_SUB_FIELDS),
    ).sort(_DB_ORDER).to_list(LIMIT)
    seer = _Seer(user)
    out: list[dict] = []
    for row in rows:
        link = await validate_access_link(db, access, "event", row["id"], user, "view")
        if not link and not await seer.sees(row.get("visibility")):
            continue
        item = {field: row.get(field) for field in _SUB_FIELDS}
        if link:
            item["access_link"] = public_access_link_payload(link)
        out.append(item)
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


async def admin_view(db, event: dict, user: dict | None) -> dict:
    """Für die Bearbeiten-Seite: das Haupt-Event und die Unter-Events, auch Entwürfe und Abgesagte - aber nur, was ``user``
    nach ``lead_can_see`` sehen darf (Review #2663: die Turnierleitung ohne Bereich Verein sieht nichts „Nur intern“). Von
    ausgeblendeten Unter-Events steht nur die Zahl da (``hidden_sub_events``): Die Wahl bleibt für ein Haupt-Event gesperrt,
    ohne Name, Kennung oder Termin zu verraten."""
    seer = _Seer(user)
    parent = None
    if event.get(FIELD):
        found = await db.events.find_one({"id": event[FIELD]}, _projection(_ADMIN_FIELDS))
        if found and await seer.sees(found.get("visibility")):
            parent = found
    children = await db.events.find({FIELD: event["id"]}, _projection(_ADMIN_FIELDS)).sort(_DB_ORDER).to_list(LIMIT)
    shown = [child for child in children if await seer.sees(child.get("visibility"))]
    return {"parent_event": parent, "sub_events": shown, "hidden_sub_events": len(children) - len(shown)}


async def hide_unseen_parents(db, user: dict | None, rows: list[dict]) -> None:
    """Die Verwaltungsliste trägt ``parent_event_id`` nur, wenn die Person das Haupt-Event sehen darf - sonst verriete ein
    sichtbares Unter-Event die Kennung eines internen Haupt-Events. Eine Abfrage für die ganze Liste."""
    ids = sorted({row.get(FIELD) for row in rows if row.get(FIELD)})
    if not ids:
        return
    seer = _Seer(user)
    seen = {parent["id"] async for parent in db.events.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "visibility": 1})
            if await seer.sees(parent.get("visibility"))}
    for row in rows:
        if row.get(FIELD) and row[FIELD] not in seen:
            row.pop(FIELD, None)
            # Dass es einen Bezug gibt, bleibt sichtbar: Die Wahl bietet ein Unter-Event so nicht als Haupt-Event an.
            row["parent_hidden"] = True
