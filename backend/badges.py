"""Achievement Engine v4 (Phase B Final) — Group-aware tiers + Admin CRUD support.

Backwards-compatible function names so existing route hooks keep firing.

Collections:
  - achievement_groups  (groups, public/private/special/negative)
  - achievements        (tier entries, group_code + level)
  - user_achievements   (per-user awards keyed by tier-code)

Public/profile listing rules:
  - Negative/fun groups stay hidden until a user has earned at least one tier
    in that group. Once earned, only the earned tiers are shown publicly.
  - Special manual-only tiers appear once awarded (or in catalog when group.public=True).
  - Within a public group, all tiers are listed; locked tiers are returned with
    a `locked=True` flag plus current/target progress so the UI can grey them out.
"""
from services.brand_colors import BRAND_HEX, brand_or_default
import logging
from contextlib import nullcontext

from pymongo.errors import DuplicateKeyError

from database import get_db
from models import now_utc, new_id
from achievement_catalog import (
    ACHIEVEMENT_GROUPS, ACHIEVEMENT_TIERS, TIER_BY_CODE,
    CONDITION_KEY_STATUS, apply_category_overrides, annotate_tier, material_color, material_name,
)
from services.membership_service import get_membership, is_active_member
from services import achievement_core, achievement_reach, achievement_reason
from services import achievement_recount as recount
from services.achievement_core import NEGATIVE_INCIDENTS  # umgezogen (#1420), hier weiter erreichbar
from services.achievement_core import due_tiers, note_loud_award, quiet_scope
from services.achievement_progress import (  # noqa: F401 - umgezogen (#1420), hier weiter erreichbar
    PROFILE_FIELDS,
    compute_profile_completeness,
)
from services import xp
# Das Band der Wappen (#2741) steht seit #2743 in einem Blatt-Modul - das Teilen-Bild braucht dieselbe Zahl.
from services.achievement_band import BAND_YEAR_GROUPS, band_year, season_year  # noqa: F401 - hier weiter erreichbar

# Bewusster Wiederexport (#1420): diese Namen holen andere Module und Tests weiterhin von hier.
__all__ = ["PROFILE_FIELDS", "compute_profile_completeness", "BAND_YEAR_GROUPS", "band_year", "season_year"]

logger = logging.getLogger("tls.achievements")


# ---------------- Seed / Migration ----------------
# Felder, die der Code-Katalog nur manchmal trägt: steht eines nicht (mehr) im Katalog, nimmt der Seed es auch aus der
# Datenbank - sonst bliebe etwa eine gestrichene weibliche Form („name_f“) für immer stehen.
SEED_OPTIONAL_FIELDS = ("name_f",)


def _seed_unset(doc: dict) -> dict:
    gone = {field: "" for field in SEED_OPTIONAL_FIELDS if field not in doc}
    return {"$unset": gone} if gone else {}


async def seed_badges():
    """Seed groups + tiers; one-time wipe of legacy `badges` / `user_badges`."""
    db = get_db()
    legacy_marker = await db.settings.find_one({"id": "achievements_v4_migrated"})
    if not legacy_marker:
        try:
            await db.badges.drop()
            await db.user_badges.drop()
        except Exception:
            logger.warning("[achievements] Alte Sammlungen badges/user_badges nicht gelöscht", exc_info=True)
        await db.settings.update_one(
            {"id": "achievements_v4_migrated"},
            {"$set": {"id": "achievements_v4_migrated", "migrated_at": now_utc().isoformat()}},
            upsert=True,
        )
        logger.info("[achievements] v4 migration complete — legacy collections dropped.")

    # „Nicht mehr erreichbar“ (#2339) schreibt der Seed nicht jedes Mal über, sondern nur, wenn sich die Entscheidung im
    # Code ändert - was die Verwaltung setzt, bleibt (services/achievement_reach.apply_catalog_retirement).
    seeded_groups: list[dict] = []
    hints: dict[str, str] = {}
    for g in ACHIEVEMENT_GROUPS:
        g = apply_category_overrides(g)
        flags = {key: g.pop(key) for key in achievement_reach.RETIRED_FIELDS if key in g}
        # Der Tipp beim Siegel (#2741) ist ein Vorschlag aus dem Code: Hat die Verwaltung ihn geändert (``hint_manual``),
        # bleibt ihrer - unten nur für Gruppen ohne eigene Fassung.
        if "hint" in g:
            hints[g["code"]] = g.pop("hint")
        # Ausdrücklich (Review N6): Was der Code nicht als Leitung oder Aufgabe im Verein führt, ist es auch in der
        # Datenbank nicht - auch wenn ein älterer Stand es dort stehen hat.
        g.setdefault("staff_only", False)
        g.setdefault("role_only", False)
        await db.achievement_groups.update_one(
            {"code": g["code"]},
            {"$set": {**g, "id": g["code"]},
             "$setOnInsert": {"created_at": now_utc().isoformat(), "is_admin_created": False},
             **_seed_unset(g)},
            upsert=True,
        )
        seeded_groups.append({"code": g["code"], **flags})
    for code, hint in hints.items():
        await db.achievement_groups.update_one({"code": code, "hint_manual": {"$ne": True}}, {"$set": {"hint": hint}})
    seeded_tiers: list[dict] = []
    for tier_doc in ACHIEVEMENT_TIERS:
        t = {key: value for key, value in tier_doc.items() if key not in achievement_reach.RETIRED_FIELDS}
        flags = {key: tier_doc[key] for key in achievement_reach.RETIRED_FIELDS if key in tier_doc}
        await db.achievements.update_one(
            {"code": t["code"]},
            {"$set": {**t, "id": t["code"]},
             "$setOnInsert": {"created_at": now_utc().isoformat()},
             **_seed_unset(t)},
            upsert=True,
        )
        seeded_tiers.append({"code": t["code"], **flags})
    await achievement_reach.apply_catalog_retirement(db.achievement_groups, seeded_groups)
    await achievement_reach.apply_catalog_retirement(db.achievements, seeded_tiers)
    await achievement_reach.apply_rules(db)
    # Von Hand angelegte Stufen (Admin) bekommen Material und Rang nachgetragen (#611).
    async for t in db.achievements.find({"material": {"$exists": False}}, {"_id": 0}):
        group = await db.achievement_groups.find_one({"code": t.get("group_code")}, {"_id": 0})
        annotated = annotate_tier(t, group)
        await db.achievements.update_one({"code": t["code"]}, {"$set": {k: annotated[k] for k in ("material", "rank", "material_name", "material_color", "art", "how_to")}})
    await db.user_achievements.create_index([("user_id", 1), ("tier_code", 1)], unique=True)
    await db.user_achievements.create_index([("user_id", 1), ("earned_at", -1)])
    await db.achievements.create_index([("group_code", 1), ("level", 1)])
    await db.achievements.create_index([("group_code", 1), ("rank", 1)])
    await xp.ensure_indexes(db)
    # Erfolge II (#611): Vergaben mit Material versehen und die Abbildung alt → neu anwenden.
    try:
        from services.achievement_migration import run_all
        from services.achievement_counters import refresh as refresh_counters
        # Die Abbildung alt → neu wertet mit allen Zählern aus (alter Block plus Registry), nicht nur mit dem alten Block.
        result = await run_all(db, compute_progress=refresh_counters)
        if result["annotated"]["updated"] or result["mapping"]["groups"]:
            logger.info("[achievements] v2: %s", result)
    except Exception:  # noqa: BLE001 - ein Fehler hier darf den Start nicht stoppen
        logger.warning("[achievements] v2-Migration fehlgeschlagen", exc_info=True)


# ---------------- Award ----------------
async def can_award_tier_to_user(user_id: str, tier: dict | None) -> bool:
    """Return whether a tier can be awarded to the user under membership rules."""
    if not tier:
        return False
    if not tier.get("member_only"):
        return True
    return is_active_member(await get_membership(user_id))


async def award_achievement(user_id: str, tier_code: str, context: dict | None = None,
                             awarded_by: str | None = None, *, recount_id: str | None = None,
                             occasion: dict | None = None) -> bool:
    """Eine Stufe vergeben. Mit ``recount_id`` (#2340) still aus der Neuberechnung: gespeichert wie jede Vergabe (XP,
    Kronen), aber ohne Meldung und markiert - gemeldet wird sie mit der Sammel-Nachricht am Ende. ``occasion`` (#2740):
    der Anlass für den Grund (``context.reason``) - ohne Angabe aus dem ``context`` älterer Auslöser (Turnier, Match,
    Fast-Lap-Challenge)."""
    db = get_db()
    tier = await db.achievements.find_one({"code": tier_code}, {"_id": 0})
    if not tier:
        return False
    group = await db.achievement_groups.find_one({"code": tier["group_code"]}, {"_id": 0})
    if not group:
        return False
    if not await can_award_tier_to_user(user_id, tier):
        return False
    existing = await db.user_achievements.find_one({"user_id": user_id, "tier_code": tier_code})
    if existing:
        return False
    # Der Name des Anlasses so, wie er jetzt heißt (#2740) - erst hier, wenn wirklich vergeben wird. Von Hand verliehen
    # nutzt der Grund keinen Anlass: dann auch keine Abfrage.
    if (context or {}).get("manual"):
        occasion = None
    else:
        occasion = await achievement_reason.resolve(db, occasion or achievement_reason.from_context(context))
    doc = award_doc(user_id, tier, group, context=context, awarded_by=awarded_by, occasion=occasion)
    if recount_id:
        doc.update({"recount": True, "recount_id": recount_id})
    try:
        await db.user_achievements.insert_one(doc)
    except DuplicateKeyError:
        # concurrent evaluation already awarded this tier — not an error
        return False
    await after_award([user_id], tier, group, notify=not recount_id and (context or {}).get("notify") is not False,
                      quiet=bool(recount_id))
    return True


def award_doc(user_id: str, tier: dict, group: dict, *, context: dict | None = None, awarded_by: str | None = None,
              earned_at: str | None = None, occasion: dict | None = None) -> dict:
    """Eine Vergabe, wie sie in ``user_achievements`` steht - für die Einzelvergabe und die Massenvergabe (E10). Dazu
    (#2740) einheitlich der Grund in ``context.reason`` (services/achievement_reason.py) - nur intern, ausgeliefert wird
    daraus nur der Satz in den eigenen Ansichten."""
    annotated = annotate_tier(tier, group)
    stamp = earned_at or now_utc().isoformat()
    context = dict(context or {})
    if isinstance(context.get("reason"), str):
        # Älterer Freitext eines Auslösers („forfeit“, „late_checkin“) heißt jetzt ``cause`` - ``reason`` ist der Grund.
        context["cause"] = context.pop("reason")
    context["reason"] = achievement_reason.build(tier, context, occasion=occasion, at=stamp)
    return {
        "id": new_id(),
        "user_id": user_id,
        "tier_code": tier["code"],
        "group_code": tier["group_code"],
        "level": annotated["level"],
        "material": annotated["material"],
        "rank": annotated["rank"],
        "earned_at": stamp,
        "context": context,
        "awarded_by": awarded_by,
    }


async def after_award(user_ids: list[str], tier: dict, group: dict, *, notify: bool = True, quiet: bool = False) -> None:
    """Was auf eine neue Vergabe folgt - für eine Person oder viele (Massenvergabe, E10): XP, die Schlange für
    Sammler und Co., die Kronen und die gebündelte Meldung. ``notify`` aus (Admin: „ohne Benachrichtigung“)
    lässt nur die Meldung weg. ``quiet`` (Neuberechnung, #2340): dazu meldet sich kein Aufstieg, und die
    Folge-Auswertung bleibt still. Negative Gruppen bringen nichts davon."""
    if group.get("is_negative") or not user_ids:
        return
    with quiet_scope() if quiet else nullcontext():
        # XP (#617): jeder Erfolg bringt Punkte × 10 - einmal je Stufe, der Bezug ist der Stufen-Code. Viele auf
        # einmal (Massenvergabe) gebündelt in wenigen Schreibzügen.
        try:
            if len(user_ids) == 1:
                await xp.grant_achievement(user_ids[0], tier)
            else:
                await xp.grant_achievement_many(user_ids, tier)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"xp for achievement failed: {e}")
        # Sammler, Kategorie-Meister, Geheimnisträger (#616): über die Schlange, nicht im selben Lauf. Im stillen
        # Modus (#2340) meldet diese Folge-Auswertung nie laut - sie ist selbst schon Neuberechnung.
        try:
            from services.achievement_queue import request_evaluation
            await request_evaluation(user_ids, "award", sources={"achievement"}, announce=())
        except Exception as e:  # noqa: BLE001
            logger.debug(f"queue after award failed: {e}")
    # Kronen: eine stille Vergabe (#2340) stößt keinen Abgleich an - die Kronen rechnet der Abschluss einmal neu.
    try:
        from services.crown_events import schedule_crown_sync
        if not quiet:
            schedule_crown_sync()
    except Exception as e:
        logger.debug(f"crown sync scheduling failed: {e}")
    if not notify:
        return
    # Gemeldet wird gebündelt und nur, was öffentlich sein darf (#301):
    # services/achievement_queue.py schickt eine Meldung je Person und Minute.
    try:
        from services.achievement_queue import note_awards
        await note_awards(user_ids, tier, group)
    except Exception as e:
        logger.debug(f"achievement announcement queue failed: {e}")


# Legacy alias used by older code/tests
async def award_badge(user_id: str, code: str, context: dict | None = None) -> bool:
    return await award_achievement(user_id, code, context=context)


BADGE_BY_CODE = TIER_BY_CODE


def _user_can_see_badge(group: dict, user: dict | None) -> bool:
    if group.get("is_negative"):
        return bool(user and user.get("role") in ("club_admin", "superadmin"))
    if not group.get("public", True):
        return bool(user and user.get("role") in ("club_admin", "superadmin"))
    return True


# ---------------- Group-aware listing ----------------
def _color_for_level(level: int) -> str:
    return {1: "#CD7F32", 2: "#C0C0C0", 3: "#FFD700", 4: BRAND_HEX, 5: "#FF3B30"}.get(level, "#CD7F32")


def _level_name(level: int, group: dict | None = None) -> str:
    if int(level or 1) == 5:
        if group and group.get("is_negative"):
            return "Geheim"
        if group and (group.get("is_special") or group.get("category") == "special"):
            return "Sonderauszeichnung"
        return "Legendär"
    return {1: "Bronze", 2: "Silber", 3: "Gold", 4: "Platin"}.get(int(level or 1), "?")


def material_fields(tier: dict, group: dict | None = None) -> dict:
    """Erfolge II (#611): Material, Rang, Name und Farbe einer Stufe - alte Stufen werden abgeleitet.
    ``level_name``/``level_color`` folgen dem Material, ``level`` bleibt 1–5 für alte Clients."""
    annotated = annotate_tier(tier, group)
    name = material_name(annotated["material"])
    if annotated["material"] == "legendary" and group and (group.get("is_special") or group.get("category") == "special") and not tier.get("material"):
        name = _level_name(5, group)
    return {
        "material": annotated["material"], "rank": annotated["rank"], "material_name": annotated["material_name"],
        "material_color": annotated["material_color"], "level": annotated["level"],
        "level_name": name, "level_color": material_color(annotated["material"]),
        "art": annotated.get("art"), "how_to": annotated.get("how_to") or "",
        # Szene bzw. Wappen (#2741): die neutrale Kennung - nur dort, wo die Stufe ohnehin zu sehen ist.
        **({"scene_id": scene_of(tier, group)} if scene_of(tier, group) else {}),
    }


def scene_of(tier: dict | None, group: dict | None) -> str | None:
    """Die neutrale Szenen-Kennung einer Stufe (#2741): bei Negativ- und Fun-Stufen hängt sie an der Stufe (jede Plakette
    hat ihr eigenes Missgeschick, Teil B), bei Geheim und Legendär an der Gruppe."""
    return (tier or {}).get("scene_id") or (group or {}).get("scene_id") or None


def _safe_negative_description() -> str:
    return "Geheimes Fun-/Negative-Achievement freigeschaltet."


def _safe_negative_group_description() -> str:
    return "Freigeschaltete geheime Fun-/Negative-Achievements. Nicht freigeschaltete bleiben verborgen."


async def list_groups_for_user(user_id: str | None, viewer: dict | None, *, with_reasons: bool = False) -> list[dict]:
    """Public/profile catalog with secret negative/fun awards after unlock.

    Für alle gleich (#2736): auch Club-Admin und Superadmin sehen Geheimes erst, wenn sie es selbst gefunden haben, und
    nicht öffentliche Gruppen gar nicht. Alles zeigt nur die Verwaltung (/api/admin/achievements/...). ``with_reasons``
    (#2740): je erhaltener Stufe ``reason_text`` - nur für die Person selbst (``/achievements/me``), nie für andere."""
    db = get_db()
    groups = await db.achievement_groups.find({}, {"_id": 0}).sort("sort_order", 1).to_list(500)
    tiers = await db.achievements.find({}, {"_id": 0}).sort("rank", 1).to_list(2000)
    awards: list = []
    progress: dict = {}
    if user_id:
        awards = await db.user_achievements.find({"user_id": user_id}, {"_id": 0}).to_list(500)
        from services import achievement_counters
        progress = await achievement_counters.stats(user_id)
    awarded_codes = {a["tier_code"]: a for a in awards}
    earned_group_codes = {a.get("group_code") for a in awards if a.get("group_code")}
    # Gruppen der Leitung (#2339, Turnierleitung, Schiedsrichter, Gastgeber): ganz sieht sie nur, wer sie schaffen kann -
    # gemeint ist die Person, um deren Erfolge es geht (ohne Person: wer schaut). Alle anderen nur, was sie schon haben.
    subject = viewer if viewer and (not user_id or viewer.get("id") == user_id) else None
    if user_id and subject is None:
        subject = await db.users.find_one({"id": user_id}, {"_id": 0, "id": 1, "role": 1, "areas": 1})
    # Je Gruppe (Review N5): Turnierleitung und Gastgeber die Turnierleitung, Schiedsrichter auch die Liga-Leitung.
    scopes = await achievement_reach.staff_scopes(db, subject)
    now = now_utc()
    # Stufen-Gruppen (App-Nutzer, Überall dabei): der Fortschritt in Tagen bzw. Servern statt der Stufen-Nummer.
    from services import achievement_stages
    enabled_servers = await achievement_stages.servers_enabled(db) if any(t.get("condition_key") == achievement_stages.SERVER_STAGE_KEY for t in tiers) else 0
    # Namen in der Form der Person, um deren Erfolge es geht („Schneekönigin“) - ohne Person der heutige Name.
    from services import achievement_names
    form = await achievement_names.form_for(db, user_id)
    # Fremde Erfolge: Geheimes nur, wenn die ansehende Person es selbst gefunden hat.
    from services import achievement_visibility
    foreign = bool(user_id) and not (viewer and viewer.get("id") == user_id)
    known = await achievement_visibility.known_secrets(db, viewer) if foreign else None
    own_reasons = with_reasons and bool(user_id) and not foreign

    out = []
    for g in groups:
        is_negative = bool(g.get("is_negative"))
        # Geheime Gruppen (#611) tauchen wie negative erst nach der ersten Freischaltung auf - auch für Admins (#2736).
        is_hidden = bool(g.get("hidden")) and not is_negative
        # Nicht mehr erreichbar (#2339): nur wer etwas davon hat, sieht die Gruppe - und dann nur das Erhaltene.
        group_retired = achievement_reach.is_retired(g, now)
        only_earned = group_retired or not achievement_reach.sees_staff_group(g, scopes)
        if is_negative:
            if not user_id or g["code"] not in earned_group_codes:
                continue
        elif is_hidden:
            if not user_id or g["code"] not in earned_group_codes or (known is not None and g["code"] not in known):
                continue
        elif not g.get("public"):
            continue
        if only_earned and (not user_id or g["code"] not in earned_group_codes):
            continue
        gtiers = [t for t in tiers if t.get("group_code") == g["code"]]
        if is_negative or is_hidden or only_earned:
            gtiers = [t for t in gtiers if t["code"] in awarded_codes]
        elif gtiers:
            # Eine einzelne Stufe kann nicht mehr erreichbar sein - auch sie sieht nur, wer sie hat.
            gtiers = [t for t in gtiers if t["code"] in awarded_codes or not achievement_reach.is_retired(t, now)]
            if not gtiers:
                continue
        gtiers.sort(key=lambda x: (x.get("rank") or 0, x.get("level", 0)))
        out_tiers = []
        for t in gtiers:
            ck = t.get("condition_key")
            target = t.get("progress_target") or 0
            cur = progress.get(ck, 0) if ck else 0
            staged = achievement_stages.tier_progress(t, progress, enabled_servers=enabled_servers)
            if staged:
                cur, target = staged
            earned_doc = awarded_codes.get(t["code"])
            # „Push einschalten“ statt „29/30, Noch 1“ (App-Nutzer III) - nur für die Person selbst, solange die Stufe offen ist.
            hint = achievement_stages.tier_hint(t, progress) if staged and not earned_doc and not foreign else None
            year = await band_year(db, user_id, earned_doc, g["code"]) if earned_doc else None
            tier_payload = {
                **achievement_names.personal(t, form),
                **material_fields(t, g),
                "earned": bool(earned_doc),
                "earned_at": earned_doc["earned_at"] if earned_doc else None,
                "silent": bool(earned_doc.get("silent")) if earned_doc else False,
                # Nachgerechnet (#2340): die Zeremonie feiert solche Stufen gesammelt, nicht einzeln.
                "recount": bool(earned_doc.get("recount_id")) if earned_doc else False,
                "current": min(cur, target) if target else cur,
                "target": target,
                "percent": (round(100 * min(cur, target) / target) if target else (100 if earned_doc else 0)),
                "manual_only": bool(t.get("manual_only")),
                "member_only": bool(t.get("member_only")),
                "condition_status": CONDITION_KEY_STATUS.get(ck) if ck else None,
                "is_negative": is_negative,
                "secret": is_negative,
                # Nicht mehr erreichbar (#2339): zählt nirgends mit - die Seite zeigt es an der erhaltenen Stufe.
                "retired": achievement_reach.tier_retired(t, g, now),
                "retired_reason": achievement_reach.retired_reason(t, g) if achievement_reach.tier_retired(t, g, now) else None,
                **({"hint": hint} if hint else {}),
                # Band (#2741): die Jahreszahl der Saison bei Jahressieger und Saison-MVP.
                **({"band_year": year} if year else {}),
                # Wofür (#2740): nur in der eigenen Ansicht.
                **({"reason_text": achievement_reason.reason_text(earned_doc, t, g)} if own_reasons and earned_doc else {}),
            }
            if is_negative:
                tier_payload.update({
                    "description": _safe_negative_description(),
                    "condition_key": None,
                    "progress_target": None,
                    "current": 0,
                    "target": 0,
                    "percent": 100,
                    "manual_only": True,
                })
            out_tiers.append(tier_payload)
        earned_levels = [t["level"] for t in out_tiers if t["earned"]]
        earned_ranks = [int(t.get("rank") or 0) for t in out_tiers if t["earned"]]
        out.append({
            **achievement_names.personal(g, form),
            "hidden": is_hidden,
            "retired": group_retired,
            "description": _safe_negative_group_description() if is_negative else g.get("description"),
            "tiers": out_tiers,
            "highest_earned_level": max(earned_levels) if earned_levels else 0,
            "highest_earned_rank": max(earned_ranks) if earned_ranks else 0,
            "tier_count": len(out_tiers),
            "earned_count": len(earned_levels),
        })
    return out


async def list_user_awards(user_id: str, viewer: dict | None, *, with_reasons: bool = False) -> list[dict]:
    """Profile/public award list. Earned negative/fun awards are visible, but secret. ``with_reasons`` (#2740):
    ``reason_text`` je Vergabe - nur für die Person selbst."""
    db = get_db()
    awards = await db.user_achievements.find({"user_id": user_id}, {"_id": 0}).sort("earned_at", -1).to_list(500)
    # Namen in der Form der Person, der die Vergaben gehören („Schneekönigin“).
    from services import achievement_names
    form = await achievement_names.form_for(db, user_id)
    # Fremde Erfolge: Geheimes nur, wenn die ansehende Person es selbst gefunden hat - auch Admins (#2736).
    from services import achievement_visibility
    own_view = bool(viewer) and viewer.get("id") == user_id
    known = None if own_view else await achievement_visibility.known_secrets(db, viewer)
    out = []
    for a in awards:
        t = await db.achievements.find_one({"code": a["tier_code"]}, {"_id": 0})
        if not t:
            continue
        g = await db.achievement_groups.find_one({"code": t["group_code"]}, {"_id": 0})
        if not g:
            continue
        if known is not None and achievement_visibility.is_secret_group(g) and g["code"] not in known:
            continue
        is_negative = bool(g.get("is_negative"))
        year = await band_year(db, user_id, a, g["code"])
        out.append({
            **achievement_names.personal(t, form),
            **({"band_year": year} if year else {}),
            "award_id": a.get("id"),
            "description": _safe_negative_description() if is_negative else t.get("description"),
            "condition_key": None if is_negative else t.get("condition_key"),
            "progress_target": None if is_negative else t.get("progress_target"),
            "group_name": achievement_names.name_for(g, form),
            "group_category": g["category"],
            "group_icon": g["icon"],
            "group_accent": brand_or_default(g["accent_color"], None),
            "is_negative": is_negative,
            "secret": is_negative,
            "member_only": bool(t.get("member_only")),
            "condition_status": CONDITION_KEY_STATUS.get(t.get("condition_key")) if t.get("condition_key") else None,
            **material_fields(t, g),
            "earned_at": a["earned_at"],
            "silent": bool(a.get("silent")),
            # Nicht mehr erreichbar (#2339): bleibt bei der Person, zählt aber in keinem „x von y“.
            "retired": achievement_reach.tier_retired(t, g),
            **({"reason_text": achievement_reason.reason_text(a, t, g)} if with_reasons and own_view else {}),
        })
    return out


# ---------------- Auto-eval ----------------
# Wer automatisch Erfolge bekommt: aktiv, nicht gesperrt, nicht anonymisiert - wie achievement_recount.ACCOUNTS, dazu die
# Anonymisierung (#2741).
EARNING_ACCOUNT = {"is_active": True, "is_banned": {"$ne": True}, "anonymized_at": None}

async def evaluate_user_progress(user_id: str, sources=None, legacy: bool = True, *, announce=None, occasion: dict | None = None) -> int:
    """Stufen prüfen und vergeben. Mit ``sources`` (#616) werden nur die betroffenen Zähler neu gerechnet
    und nur Stufen mit diesen Schlüsseln angesehen; ohne Quelle alles. ``legacy`` aus (#678, nur mit ``sources``):
    der alte Block bleibt liegen und nur die Stufen dieser Zähler werden geladen - leicht genug für jede Meldung.
    ``announce`` (#2340): die Quellen des auslösenden Ereignisses, ohne Angabe ``sources``. Im stillen Modus der
    Neuberechnung meldet sich nur eine Stufe laut, deren Zähler zu ihnen gehört - und nur bei einer Person, die schon
    einmal voll und still ausgewertet wurde; alles andere kommt still und markiert. Eine Auswertung ohne Quelle (Sweep,
    Nachtlauf, Profilbesuch) ist im stillen Modus ganz still und setzt diese Marke. ``occasion`` (#2740,
    services/achievement_reason.py): der Anlass - er steht im Grund jeder Stufe, deren Zähler er gespeist hat."""
    db = get_db()
    # Nur Konten, die es noch gibt (#2741, Nachprüfung): ``season_standings`` und andere Spuren bleiben bei der Löschung
    # stehen - ein gelöschtes, anonymisiertes oder gesperrtes Konto bekommt beim Saison-Abschluss oder aus der Warteschlange
    # keine Stufe. Von Hand verleihen kann die Verwaltung weiter (award_achievement).
    if not await db.users.find_one({"id": user_id, **EARNING_ACCOUNT}, {"_id": 1}):
        return 0
    from services import achievement_counters
    light = bool(sources) and not legacy
    with achievement_counters.counting() as failed_counters:
        counters = await achievement_counters.refresh(user_id, sources, legacy=not light)
    only_keys = None if not sources else (achievement_counters.keys_for_sources(sources) | (frozenset() if light else achievement_counters.LEGACY_KEYS))
    active_member = is_active_member(await get_membership(user_id))
    earned_codes = {a["tier_code"] async for a in db.user_achievements.find({"user_id": user_id})}
    new_count = 0
    query = {"manual_only": {"$ne": True}}
    if light:
        query["condition_key"] = {"$in": sorted(only_keys)}
    tiers = await db.achievements.find(query, {"_id": 0}).to_list(2000)
    # Altansprüche vor „erreichbar bis“ (Pionier: das Konto ist älter) bleiben offen - Review M1.
    retired_groups = await achievement_reach.retired_group_codes(db, user_id=user_id)
    decide = recount.Decider(user_id, sources if announce is None else announce)
    # Mehrere Stufen auf einmal (#1296): eine Meldung „Level X erreicht“ mit dem erreichten Level, nicht eine je Aufstieg.
    async with xp.collected_level_ups():
        for t in due_tiers(tiers, counters, earned_codes, active_member=active_member, only_keys=only_keys, retired_groups=retired_groups):
            ck = t["condition_key"]
            context = {"auto_progress": True, "current": counters.get(ck), "target": t["progress_target"]}
            marker = await decide.marker_for(ck)
            # Den Namen holt die Vergabe nur, wenn der Anlass zu dieser Stufe passt - und nie bei einer still
            # nachgerechneten Stufe (Neuberechnung, Nachtrag): die ist nicht bei diesem Anlass entstanden.
            fits = occasion if not marker and achievement_reason.applies(ck, occasion) else None
            if await award_achievement(user_id, t["code"], context, recount_id=marker, occasion=fits):
                new_count += 1
                if not marker:
                    note_loud_award(t["code"])
    # Die Marke der Neuberechnung (#2340) nur nach einer vollständigen Auswertung - fiel ein Zähler aus, stand er auf 0.
    if not sources and not failed_counters:
        await decide.after_full_evaluation()
    return new_count


# ---------------- Hooks (preserve old function names) ----------------
async def evaluate_membership_badges(user_id: str):
    # Mitgliedschaft geändert (#2340): im stillen Modus melden sich die Vereins-Stufen laut, alles andere still.
    await evaluate_user_progress(user_id, announce={"club"})


async def _xp(user_id: str | None, source: str, ref: str, **kwargs) -> None:
    """XP (#617) gutschreiben, ohne dass ein Fehler den Auslöser stört."""
    if not user_id:
        return
    try:
        await xp.grant(user_id, source, ref, **kwargs)
    except Exception:  # noqa: BLE001
        logger.debug("xp grant failed", exc_info=True)


async def _is_league_staffel(tournament_id: str) -> bool:
    """Liga-Staffeln (docs/LIGA.md, Abschnitt 7) bringen keine XP für Teilnahme und Podest - Spiele zählen weiter."""
    from services.league_scope import ONLY_LEAGUE

    return bool(tournament_id) and bool(await get_db().tournaments.find_one({"id": tournament_id, **ONLY_LEAGUE},
                                                                            {"_id": 1}))


async def on_tournament_registered(user_id: str, tournament_id: str):
    """Nur die Zähler der Anmeldung, ohne den alten Block (#1871): am Einlass melden sich viele zugleich an. Alles
    andere (Spiele, Plätze, Profil, Mitgliedschaft) holt der volle Lauf nach - nächtlich oder ohne Quelle."""
    if not await _is_league_staffel(tournament_id):
        await _xp(user_id, "tournament_registered", tournament_id)
    await evaluate_user_progress(user_id, {"registration"}, legacy=False,
                                 occasion=_tournament_occasion("registration", tournament_id))


def _tournament_occasion(event: str, tournament_id: str | None, **extra) -> dict | None:
    """Anlass mit Turnier (#2740) - der Name kommt bei der Vergabe, eine Liga-Staffel wird dort erkannt."""
    if not tournament_id:
        return None
    return achievement_reason.occasion(event, ref={"type": "tournament", "id": tournament_id}, **extra)


async def on_checked_in(user_id: str, tournament_id: str):
    if not await _is_league_staffel(tournament_id):
        await _xp(user_id, "checked_in", tournament_id)
    await evaluate_user_progress(user_id, {"tournament"}, occasion=_tournament_occasion("checkin", tournament_id))


async def on_match_completed(winner_user_id: str, loser_user_id: str | None,
                              tournament_id: str, match_id: str):
    occasion = _tournament_occasion("match", tournament_id, at=now_utc().isoformat())
    if winner_user_id:
        await _xp(winner_user_id, "match_played", match_id)
        await _xp(winner_user_id, "match_won", match_id)
        await evaluate_user_progress(winner_user_id, {"match", "tournament"}, occasion=occasion)
    if loser_user_id:
        await _xp(loser_user_id, "match_played", match_id)
        await evaluate_user_progress(loser_user_id, {"match", "tournament"}, occasion=occasion)


async def match_xp_for_result(db, match: dict, registrations: list[dict]) -> None:
    """XP für ein bestätigtes Spiel (#1669) - aufgerufen mit jeder Ergebnis-Meldung (``match_notifications``), im Turnier
    wie in der Liga-Staffel. Was als Spiel zählt, regelt ``services.match_winner`` wie bei den Spiel-Erfolgen: kein
    Freilos, wer nicht angetreten ist, bekommt nichts, ein Unentschieden ist kein Sieg. Je Person und Spiel einmal (der
    Bezug ist das Spiel). Nach einer Korrektur stimmt der Stand wieder: wer den Sieg verlor oder doch nicht antrat,
    gibt diese XP zurück."""
    from services.match_audience import playing_ids, teams_by_id
    from services.match_winner import is_real_match, match_winner_id, no_show_ids

    match_id = str(match.get("id") or "")
    if not match_id or not is_real_match(match):
        return
    absent, winner = no_show_ids(match), match_winner_id(match)
    teams = await teams_by_id(db, registrations)
    for reg in registrations:
        reg_id = str(reg.get("id") or "")
        if not reg_id:
            continue
        for user_id in sorted(playing_ids(reg, teams.get(reg.get("team_id") or ""))):
            try:
                if reg_id in absent:
                    await xp.revoke(user_id, "match_played", match_id)
                    await xp.revoke(user_id, "match_won", match_id)
                    continue
                await xp.grant(user_id, "match_played", match_id)
                if reg_id == winner:
                    await xp.grant(user_id, "match_won", match_id)
                else:
                    await xp.revoke(user_id, "match_won", match_id)
            except Exception:  # noqa: BLE001 - XP halten kein Ergebnis auf
                logger.debug("match xp failed", exc_info=True)


async def on_tournament_completed(tournament_id: str, placements: list[dict]):
    if await _is_league_staffel(tournament_id):
        return  # Liga-Titel und Pokale kommen mit #1638 ff.
    for p in placements:
        uid = p.get("user_id")
        if uid:
            await _xp(uid, "tournament_completed", tournament_id)
            rank = p.get("rank")
            if rank in (1, 2, 3):
                await _xp(uid, f"podium_{rank}", tournament_id)
            # Wofür (#2740): das Turnier mit dem Platz - der Platz zählt nur bei Stufen, zu denen er passt.
            occasion = _tournament_occasion("tournament", tournament_id, rank=rank if isinstance(rank, int) else None)
            await evaluate_user_progress(uid, {"tournament", "season"}, occasion=occasion)
            if rank == 4:
                await award_achievement(uid, "neg_holzmedaille", {"tournament_id": tournament_id}, occasion=occasion)


async def on_lap_submitted(user_id: str, challenge_id: str, track_id: str,
                            was_new_leader: bool, is_invalid: bool = False):
    db = get_db()
    if is_invalid:
        invalids = await db.f1_lap_times.count_documents(
            {"user_id": user_id, "challenge_id": challenge_id, "is_invalid": True}
        )
        if invalids >= 5:
            await award_achievement(user_id, "neg_invalid_lap",
                                    {"challenge_id": challenge_id, "invalids": invalids})
        return
    stamp = now_utc().isoformat()
    await _xp(user_id, "lap_valid", f"{challenge_id}:{track_id}:{stamp}")
    if was_new_leader:
        await _xp(user_id, "pole", f"{challenge_id}:{track_id}:{stamp}")
    await evaluate_user_progress(user_id, {"fastlap"},
                                 occasion=achievement_reason.occasion("fastlap", ref={"type": "fastlap", "id": challenge_id}, at=stamp))


async def on_team_created(user_id: str, team_id: str):
    await _xp(user_id, "team_joined", team_id)
    await evaluate_user_progress(user_id, {"team"}, occasion=achievement_reason.occasion("team_created", ref={"type": "team", "id": team_id}))


async def on_team_joined(user_id: str, team_id: str):
    await _xp(user_id, "team_joined", team_id)
    await evaluate_user_progress(user_id, {"team"}, occasion=achievement_reason.occasion("team_joined", ref={"type": "team", "id": team_id}))


# ---------- Phase B v4.1 — Negative incident trigger ----------


async def trigger_negative_incident(user_id: str, incident_type: str,
                                     context: dict | None = None,
                                     awarded_by: str | None = None) -> str | None:
    """Public helper for hooks/admin endpoints to award a negative tier.

    Returns the awarded tier_code or None if the incident type is unknown.
    """
    code = NEGATIVE_INCIDENTS.get(incident_type)
    if not code:
        return None
    awarded = await award_achievement(user_id, code, context=context, awarded_by=awarded_by)
    return code if awarded else None


async def on_dispute_opened(user_id: str, match_id: str | None = None):
    await trigger_negative_incident(user_id, "dispute_open", {"match_id": match_id})


async def on_match_disconnect(user_id: str, match_id: str | None = None):
    await trigger_negative_incident(user_id, "rage_quit", {"match_id": match_id})


# ---------- Phase B v4.1 — Season completion hook ----------
async def on_season_completed(season_id: str) -> dict:
    """Saison abgeschlossen (#613): die Rangliste wird festgeschrieben (``season_standings``, vorher hat sie niemand
    geschrieben), jede platzierte Person bekommt XP, dann werden die Saison-Zähler und -Stufen neu ausgewertet -
    Saisonspitze, Saisonmeister, Volle Saison und Aufsteiger kommen aus dem Katalog B, nicht mehr aus festen Stufen.
    Liefert {awarded, ranked}.
    """
    db = get_db()
    from services.season_ranks import write_standings
    standings = await write_standings(db, season_id)
    awarded_total = 0
    for s in standings:
        uid = s.get("user_id")
        if not uid:
            continue
        await _xp(uid, "season_completed", season_id)
        try:
            occasion = achievement_reason.occasion("season", ref={"type": "season", "id": season_id})
            awarded_total += int(await evaluate_user_progress(uid, ["season"], occasion=occasion) or 0)
        except Exception:  # noqa: BLE001 - eine Person hält die anderen nicht auf
            logger.warning("season evaluation failed for %s", uid, exc_info=True)
    return {"awarded": awarded_total, "ranked": len(standings)}


# Die Warteschlange (services/achievement_queue.py) und der nächtliche Abgleich (services/achievement_counters.py)
# werten über services/achievement_core.py aus, ohne dieses Modul zu importieren (#1420). Der Umweg über den
# Modulnamen hält ``badges.evaluate_user_progress`` austauschbar (Tests ersetzen die Auswertung dort).
async def _evaluate_registered(*args, **kwargs) -> int:
    return await evaluate_user_progress(*args, **kwargs)


achievement_core.register_evaluator(_evaluate_registered)
