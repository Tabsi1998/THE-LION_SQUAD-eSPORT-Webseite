"""Turnier aus Vorlage (#1658) unter /api/tournament-templates - Bereich Turnierleitung.

- ``GET ""``: fertige und gespeicherte Vorlagen.
- ``POST ""``: ein Turnier als Vorlage speichern (Name), ``PATCH /{id}`` umbenennen, ``DELETE /{id}`` entfernen.
- ``POST /preview``: was beim Anlegen entstünde - ohne zu schreiben.
- ``POST /create``: das Turnier anlegen, immer als Entwurf. Quelle ist eine fertige oder gespeicherte Vorlage oder ein
  bestehendes Turnier („Als Vorlage kopieren“).

Eigener Router statt unter /api/tournaments: dort fängt ``GET /{slug_or_id}`` jede feste Adresse ab. Die Regeln, was
eine Vorlage ist, stehen in ``services/tournament_templates.py``; angelegt wird über ``create_tournament_doc`` wie beim
Formular, mit denselben Prüfungen.
"""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError
from pymongo.errors import DuplicateKeyError

from auth import require_admin
from database import get_db
from models import TournamentCreate, new_id, now_utc
from services import event_program, tournament_templates as templates
from services.league_scope import is_league_staffel
from services.slug_utils import find_by_slug_or_history
from services.station_runtime import free_stations_of_deleted_matches
from routes.tournament_common import _audit_tournament_action

router = APIRouter(prefix="/api/tournament-templates", tags=["tournaments"])

NOT_FOUND = "Diese Vorlage gibt es nicht mehr."
STAFFEL = "Eine Liga-Staffel wird nicht kopiert – die nächste Season eröffnest du in der Liga."


class TemplateSource(BaseModel):
    kind: Literal["builtin", "saved", "tournament"]
    key: Optional[str] = Field(default=None, max_length=120)


class TemplateAnswers(BaseModel):
    title: str = Field(default="", max_length=200)
    start_date: Optional[str] = Field(default=None, max_length=40)
    registration_open_until: Optional[str] = Field(default=None, max_length=40)
    location: Optional[str] = Field(default=None, max_length=200)
    event_id: Optional[str] = Field(default=None, max_length=120)
    game_id: Optional[str] = Field(default=None, max_length=120)


class TemplateUse(BaseModel):
    source: TemplateSource
    answers: TemplateAnswers


class TemplateSave(BaseModel):
    tournament_id: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=templates.NAME_MAX)


class TemplateRename(BaseModel):
    name: str = Field(min_length=1, max_length=templates.NAME_MAX)


async def _tournament(reference: str) -> dict:
    tournament, _ = await find_by_slug_or_history(get_db().tournaments, reference, {"_id": 0})
    if not tournament:
        raise HTTPException(404, "Turnier nicht gefunden.")
    if is_league_staffel(tournament):
        raise HTTPException(422, STAFFEL)
    return tournament


async def _stages_of(tournament_id: str) -> list[dict]:
    return await get_db().tournament_stages.find(
        {"tournament_id": tournament_id}, {"_id": 0, "name": 1, "number": 1, "stage_type": 1, "match_type": 1, "settings": 1},
    ).sort("number", 1).to_list(50)


async def _resolve(source: TemplateSource) -> dict:
    """Die Vorlage als ``{name, settings, timing, stages}`` - gleich für alle drei Quellen."""
    if source.kind == "builtin":
        template = templates.BUILTIN_BY_KEY.get(source.key or "")
        if not template:
            raise HTTPException(404, NOT_FOUND)
        return templates.builtin_view(template)
    if source.kind == "saved":
        row = await get_db().tournament_templates.find_one({"id": source.key}, {"_id": 0})
        if not row:
            raise HTTPException(404, NOT_FOUND)
        return templates.saved_view(row)
    tournament = await _tournament(source.key or "")
    return {"name": tournament.get("title"), "source_tournament_id": tournament["id"],
            **templates.snapshot(tournament, await _stages_of(tournament["id"]))}


async def _game_names(ids) -> dict:
    wanted = sorted({i for i in ids if i})
    if not wanted:
        return {}
    rows = await get_db().games.find({"id": {"$in": wanted}}, {"_id": 0, "id": 1, "name": 1}).to_list(len(wanted))
    return {row["id"]: row.get("name") for row in rows}


async def _prepared(body: TemplateUse) -> tuple[dict, TournamentCreate, dict | None]:
    template = await _resolve(body.source)
    answers = body.answers.model_dump()
    event = None
    if answers.get("event_id"):
        event, _ = await find_by_slug_or_history(get_db().events, answers["event_id"], {"_id": 0})
        if not event:
            raise HTTPException(404, "Event nicht gefunden.")
        answers["event_id"] = event["id"]
        defaults = event_program.tournament_defaults(event)
        answers["location"] = answers.get("location") or defaults.get("location")
        answers["start_date"] = answers.get("start_date") or defaults.get("start_date")
    try:
        payload = templates.build_create_payload(template, answers)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    try:
        create = TournamentCreate.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(422, "Die Vorlage passt so nicht: " + "; ".join(
            str(error.get("msg")) for error in exc.errors()[:3]))
    if event:
        problem = event_program.fits(event, "tournament", create.model_dump())
        if problem:
            raise HTTPException(400, problem)
    return template, create, event


@router.get("")
async def list_templates(me: dict = Depends(require_admin())):
    rows = await get_db().tournament_templates.find({}, {"_id": 0}).sort("name_key", 1).to_list(templates.SAVED_LIMIT)
    names = await _game_names((row.get("settings") or {}).get("game_id") for row in rows)
    return {
        "builtin": [templates.builtin_view(template) for template in templates.BUILTIN_TEMPLATES],
        "saved": [templates.saved_view(row, names.get((row.get("settings") or {}).get("game_id"))) for row in rows],
    }


@router.post("")
async def save_template(body: TemplateSave, me: dict = Depends(require_admin())):
    db = get_db()
    name = templates.clean_name(body.name)
    if not name:
        raise HTTPException(422, "Bitte einen Namen für die Vorlage angeben.")
    if await db.tournament_templates.count_documents({}) >= templates.SAVED_LIMIT:
        raise HTTPException(409, f"Es sind schon {templates.SAVED_LIMIT} Vorlagen gespeichert – bitte erst eine entfernen.")
    tournament = await _tournament(body.tournament_id)
    now = now_utc().isoformat()
    row = {
        "id": new_id(), "name": name, "name_key": templates.name_key(name),
        "source_tournament_id": tournament["id"], "source_title": tournament.get("title"),
        **templates.snapshot(tournament, await _stages_of(tournament["id"])),
        "created_at": now, "updated_at": now, "created_by": me.get("id"), "updated_by": me.get("id"),
    }
    if await db.tournament_templates.find_one({"name_key": row["name_key"]}, {"_id": 0, "id": 1}):
        raise HTTPException(409, "Eine Vorlage mit diesem Namen gibt es schon.")
    try:
        await db.tournament_templates.insert_one(row)
    except DuplicateKeyError:
        raise HTTPException(409, "Eine Vorlage mit diesem Namen gibt es schon.")
    row.pop("_id", None)
    await _audit_tournament_action(db, "tournament.template.save", me.get("id"), tournament["id"],
                                   {"template_id": row["id"], "name": name})
    names = await _game_names([row["settings"].get("game_id")])
    return templates.saved_view(row, names.get(row["settings"].get("game_id")))


@router.patch("/{template_id}")
async def rename_template(template_id: str, body: TemplateRename, me: dict = Depends(require_admin())):
    db = get_db()
    name = templates.clean_name(body.name)
    if not name:
        raise HTTPException(422, "Bitte einen Namen für die Vorlage angeben.")
    other = await db.tournament_templates.find_one({"name_key": templates.name_key(name)}, {"_id": 0, "id": 1})
    if other and other["id"] != template_id:
        raise HTTPException(409, "Eine Vorlage mit diesem Namen gibt es schon.")
    try:
        result = await db.tournament_templates.update_one({"id": template_id}, {"$set": {
            "name": name, "name_key": templates.name_key(name), "updated_at": now_utc().isoformat(), "updated_by": me.get("id"),
        }})
    except DuplicateKeyError:
        raise HTTPException(409, "Eine Vorlage mit diesem Namen gibt es schon.")
    if not result.matched_count:
        raise HTTPException(404, NOT_FOUND)
    row = await db.tournament_templates.find_one({"id": template_id}, {"_id": 0})
    names = await _game_names([(row.get("settings") or {}).get("game_id")])
    return templates.saved_view(row, names.get((row.get("settings") or {}).get("game_id")))


@router.delete("/{template_id}")
async def remove_template(template_id: str, me: dict = Depends(require_admin())):
    db = get_db()
    row = await db.tournament_templates.find_one({"id": template_id}, {"_id": 0, "id": 1, "name": 1, "source_tournament_id": 1})
    if not row:
        raise HTTPException(404, NOT_FOUND)
    await db.tournament_templates.delete_one({"id": template_id})
    await _audit_tournament_action(db, "tournament.template.remove", me.get("id"), row.get("source_tournament_id") or "",
                                   {"template_id": template_id, "name": row.get("name")})
    return {"ok": True}


@router.post("/preview")
async def preview_from_template(body: TemplateUse, me: dict = Depends(require_admin())):
    template, create, event = await _prepared(body)
    names = await _game_names([create.game_id])
    return {
        "name": template.get("name"),
        "tournament": create.model_dump(mode="json", exclude={"billing"}),
        "stages": template.get("stages") or [],
        "game_name": names.get(create.game_id),
        "event_title": (event or {}).get("name") or (event or {}).get("title"),
    }


async def _apply_stages(db, tournament: dict, wanted: list[dict], actor_id: str | None) -> None:
    """Die Phasen der Vorlage: Hat das Anlegen schon dieselben gebaut (Vorschau des Turnierbaums), bleiben sie. Sonst
    weicht die leere Vorschau - das Turnier ist eben erst entstanden, ohne Anmeldung und Ergebnis - den Phasen der
    Vorlage; deren Spiele erzeugt die Turnierleitung wie gewohnt unter „Phasen“."""
    if not wanted:
        return
    tid = tournament["id"]
    created = await _stages_of(tid)
    if templates.same_stages(wanted, created):
        return
    # Wie jeder Löschweg (#2386): erst die Stationen der gelöschten Spiele freigeben - bei einem frischen Turnier keine.
    preview_ids = await db.matches_v2.distinct("id", {"tournament_id": tid})
    await free_stations_of_deleted_matches(db, preview_ids)
    await db.matches_v2.delete_many({"tournament_id": tid})
    await db.tournament_stages.delete_many({"tournament_id": tid})
    now = now_utc().isoformat()
    await db.tournament_stages.insert_many([{
        **stage, "id": new_id(), "tournament_id": tid, "status": "pending",
        "created_at": now, "updated_at": now, "created_by": actor_id,
    } for stage in wanted])


@router.post("/create")
async def create_from_template(body: TemplateUse, me: dict = Depends(require_admin())):
    from routes.tournament_crud_routes import create_tournament_doc

    db = get_db()
    template, create, _ = await _prepared(body)
    tournament = await create_tournament_doc(create, me)
    if tournament.get("idempotent_replay"):
        return tournament
    await _apply_stages(db, tournament, template.get("stages") or [], me.get("id"))
    await _audit_tournament_action(db, "tournament.create_from_template", me.get("id"), tournament["id"], {
        "source": body.source.kind, "template": body.source.key, "name": template.get("name"),
        "source_tournament_id": template.get("source_tournament_id"),
    })
    return tournament
