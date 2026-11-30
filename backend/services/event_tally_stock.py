"""Bestand der Getränke-Strichliste aus dem Dolibarr-Lager (#2655).

Entscheidungen von Fabian (30.11.2026):

- **Quelle ist das Lager im Dolibarr des Vereins** (die Anbindung unter Einstellungen → Dolibarr, nie ein anderes Dolibarr).
  Die Verwaltung wählt je Event ein Lager (``GET /warehouses``). Ohne Lager oder ohne Schreibzugriff arbeitet die
  Strichliste wie bisher, ohne Bestand - mit dem Grund in der Verwaltung. Fehlt nur ein Recht in Dolibarr, wird trotzdem
  vorgemerkt (ohne Anzeige und ohne Sperre bei 0); „Erneut senden“ holt die Buchungen nach, sobald das Recht da ist.
- **Jeder Strich bucht eine Lagerbewegung** (−1), Zurücknehmen bucht zurück (+1). Das ändert die Regel „die Strichliste
  liest Dolibarr nur“ - aber nur für Lagerbewegungen; Rechnung und Barverkauf bleiben bei Stufe 2 (#2633).
- **Bei 0** ist das Getränk am Terminal und am Handy gesperrt („Ausverkauft“); die Verwaltung trägt trotzdem nach.
  Terminal und Handy sehen ab 5 Stück „Nur noch X“, die Verwaltung den genauen Stand.

**Ausgangs-Warteschlange** (``event_tally_stock_moves``, eine Zeile je Buchung): Der Strich ist sofort gespeichert, das
Terminal wartet nie auf Dolibarr. Ein Job (``push``) bucht je Zeile genau einmal:

- Er übernimmt eine Zeile mit einer Frist (``lease_until``) - zwei Läufe gleichzeitig bekommen nie dieselbe; stirbt ein Lauf,
  übernimmt nach der Frist der nächste.
- Die Bewegung trägt die Kennung des Strichs als Code (``inventorycode``: ``LSW-STRICH-<Strich>``, Rücknahme mit
  ``-ZURUECK``). War schon ein Versuch (Antwort verloren, Lauf abgestürzt), sieht der Job vor dem Senden in Dolibarr nach, ob
  es die Bewegung schon gibt - sonst bucht er.
- Ist Dolibarr nicht erreichbar, wartet die Zeile und kommt mit wachsendem Abstand wieder dran; lehnt Dolibarr ab (kein
  Recht, zu wenig Bestand) oder klappt es nach ``AUTO_TRIES`` Versuchen nicht, ist sie „fehlgeschlagen“ - sichtbar in der
  Verwaltung mit „Erneut senden“.
- Zurücknehmen bucht die Gegenbewegung nur, wenn der Strich gebucht war: war er noch nicht dran, fallen beide aus der
  Warteschlange; war ein Versuch unklar, wird erst nachgesehen.

**Angezeigt** wird der Dolibarr-Stand (kurz zwischengespeichert, ``stock_levels`` an der Strichliste) minus die Buchungen,
die noch nicht in Dolibarr angekommen sind bzw. erst nach dem Lesen ankamen. Ein Strich, der gerade unterwegs ist, kann
dabei kurz doppelt abgezogen sein - nie zu viel angezeigt. Ob das letzte Stück noch geht, entscheidet derselbe Stand unter
der Sperre der Strichliste: von zwei gleichzeitigen Tipps bekommt es nur einer.

**Immer aktuell** (Nachtrag 30.11.): Öffnet jemand eine Ansicht mit Bestand (Verwaltung, Kasse, Terminal, Handy, App) und
ist der Stand älter als ``STOCK_TTL``, wird er frisch gelesen (``fresh_on_open``) - höchstens ``OPEN_WAIT_SECONDS``
abgewartet, sonst antwortet die Ansicht mit dem alten Stand und das Lesen läuft zu Ende. Gleichzeitige Aufrufe lesen nur
einmal (Marke ``stock_reading_until``). Der Job liest ab 24 h vor Beginn bis zum Ende des Zeitfensters nach.

In Dolibarr steht kein Name: der Code und „Strichliste: <Event>“ als Text.
"""
from __future__ import annotations

import asyncio
import logging
import re
from datetime import timedelta

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from models import new_id, now_utc
from services.log_safe import log_safe

logger = logging.getLogger("tls.events.tally.stock")

# Ab so wenigen Stück zeigen Terminal und Handy „Nur noch X“.
LOW_STOCK = 5
# So lange gilt ein gelesener Lagerstand - danach liest ihn das Öffnen einer Ansicht bzw. der Job neu.
STOCK_TTL = timedelta(seconds=60)
# Höchstens so lange wartet ein Lesen des Lagerstands (alle Getränke zusammen).
READ_WAIT_SECONDS = 10.0
# Beim Öffnen einer Ansicht wartet die Antwort höchstens so lange auf frisches Lesen - danach kommt der alte Stand, und
# das Lesen läuft im Hintergrund zu Ende.
OPEN_WAIT_SECONDS = 2.5
# So lange gehört das Nachlesen einer Strichliste einem Aufruf (Marke ``stock_reading_until``): gleichzeitige Aufrufe lesen
# nicht noch einmal. Klappt das Lesen nicht (Dolibarr weg), versucht es erst nach dieser Frist der nächste.
READING_LEASE = timedelta(seconds=READ_WAIT_SECONDS + 5)
# So lange gehört eine Zeile dem Lauf, der sie übernommen hat.
LEASE = timedelta(seconds=90)
# So oft versucht der Job von selbst, wenn Dolibarr nicht erreichbar ist - danach „fehlgeschlagen“.
AUTO_TRIES = 6
BACKOFF_SECONDS = (30, 60, 120, 300, 600)
BATCH = 200
# Abgleich Strich ↔ Buchung: nur Striche aus diesem Zeitfenster, frühestens so lange nach dem Tipp (der vormerkt gerade).
RECONCILE_WINDOW = timedelta(hours=24)
RECONCILE_GRACE = timedelta(seconds=60)
RECONCILE_BATCH = 1000
# Vermerke am Strich (im selben Schreibvorgang wie Strich bzw. Rücknahme): Abbuchung bzw. Rücknahme noch nicht vorgemerkt.
OUT_OPEN, BACK_OPEN = "stock_out_open", "stock_back_open"
# „Erneut senden“ wartet höchstens so lange auf Dolibarr; was dann noch offen ist, holt der Job nach.
RESEND_WAIT_SECONDS = 20.0
CODE_PREFIX = "LSW-STRICH-"
BACK_SUFFIX = "-ZURUECK"
LABEL_MAX = 120

OUT, BACK = "out", "back"
PENDING, SENDING, DONE, FAILED, CANCELLED = "pending", "sending", "done", "failed", "cancelled"
OPEN_STATES = (PENDING, SENDING, FAILED)
STATE_LABELS = {PENDING: "wartet", SENDING: "wird gebucht", DONE: "gebucht", FAILED: "fehlgeschlagen", CANCELLED: "entfällt"}
DIRECTION_LABELS = {OUT: "Abbuchen −1", BACK: "Zurückbuchen +1"}
# Diese Antworten sind endgültig - nochmal senden ändert nichts, bis jemand in Dolibarr etwas ändert.
DEFINITE_KINDS = {"bad_request", "unauthorized", "forbidden", "not_found", "conflict", "module_off"}
# Dolibarr ist gar nicht erreichbar (kein Fehlertext von Dolibarr selbst): der Lauf hört nach der ersten Zeile auf.
NETWORK_KINDS = {"timeout", "unavailable", "refused", "dns", "tls"}
# Dolibarrs Fehler für chargen-/seriennummernpflichtige Produkte - als Schlüssel oder übersetzt (en/de/fr).
LOT_REQUIRED = re.compile(r"requiringbatch|lot/serial|lot/série|chargen|seriennummer")

REASON_TEXTS = {
    "no_warehouse": "Kein Lager gewählt – die Strichliste zählt ohne Bestand.",
    "not_connected": "Dolibarr ist nicht eingerichtet – die Strichliste zählt ohne Bestand.",
    "no_write": ("Schreiben in Dolibarr ist aus (Einstellungen → Dolibarr: Modus „live“ und Schreibzugriff) – die Strichliste "
                 "zählt ohne Bestand und bucht nichts im Lager."),
    "read_forbidden": ("Dolibarr gibt den Lagerstand nicht heraus – dem Website-Benutzer in Dolibarr fehlt das Recht "
                       "„Warenlager und Lagerbestände einsehen“ (Modul Lager). Bis dahin gibt es keine Bestandsanzeige und "
                       "keine Sperre bei 0; jeder Strich wird aber weiter für das Lager vorgemerkt. Nach dem Ergänzen "
                       "„Bestand neu lesen“ und, falls Buchungen fehlgeschlagen sind, „Erneut senden“."),
    "write_forbidden": ("Dolibarr nimmt keine Lagerbewegungen an – dem Website-Benutzer in Dolibarr fehlt das Recht "
                        "„Warenlager erstellen/bearbeiten“ (Modul Lager; Dolibarrs Schnittstelle verlangt es für "
                        "Lagerbewegungen). Bis dahin gibt es keine Bestandsanzeige und keine Sperre bei 0; jeder Strich wird "
                        "aber weiter vorgemerkt und seine Buchung scheitert sichtbar. Nach dem Ergänzen holt „Erneut "
                        "senden“ alle nach."),
}
# Fehlt nur ein Recht, wird trotzdem vorgemerkt (Entscheidung Review #2655) - Sperre und Anzeige fallen weg, die Buchungen
# scheitern sichtbar und „Erneut senden“ holt sie nach, sobald das Recht da ist.
ISSUES = ("read_forbidden", "write_forbidden")


class SoldOut(Exception):
    """Das Getränk ist am Terminal und am Handy ausverkauft."""


class _NetworkStop(Exception):
    """Dolibarr ist nicht erreichbar - ``push`` hört nach der ersten solchen Zeile auf."""

    def __init__(self, kind: str, outcome: str):
        super().__init__(kind)
        self.kind = kind
        self.outcome = outcome


def _iso(moment) -> str:
    return moment.isoformat()


def warehouse_of(doc: dict | None) -> int | None:
    try:
        value = int((doc or {}).get("stock_warehouse_id") or 0)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def tracked(drink: dict) -> bool:
    """Nur Getränke aus Dolibarr haben einen Bestand - eigene Einträge zählen ohne."""
    return drink.get("source") == "dolibarr" and bool(drink.get("product_id"))


def _cache_key(warehouse_id: int, product_id: int) -> str:
    return f"{int(warehouse_id)}:{int(product_id)}"


def _products(doc: dict | None) -> list[int]:
    return sorted({int(drink["product_id"]) for drink in (doc or {}).get("drinks") or [] if tracked(drink)})


def is_stale(doc: dict | None, now) -> bool:
    """Ob ein Getränk der Strichliste einen Stand hat, der älter als ``STOCK_TTL`` ist (oder noch gar keinen) - ohne Lager
    oder ohne Getränke aus Dolibarr nie. Liest nichts aus der Datenbank."""
    warehouse_id = warehouse_of(doc)
    products = _products(doc)
    if not warehouse_id or not products:
        return False
    cache = (doc or {}).get("stock_levels") or {}
    limit = _iso(now - STOCK_TTL)
    return any(str((cache.get(_cache_key(warehouse_id, pid)) or {}).get("read_at") or "") <= limit for pid in products)

# ---------------------------------------------------------------- Stand

async def state(db, doc: dict | None, settings: dict | None = None) -> dict:
    """Ob die Strichliste gerade mit Bestand arbeitet - und wenn nicht, warum (für die Verwaltung)."""
    from services.dolibarr_client import load_settings, write_capable

    doc = doc or {}
    warehouse_id = warehouse_of(doc)
    reason = None
    if not warehouse_id:
        reason = "no_warehouse"
    else:
        settings = settings if settings is not None else await load_settings(db)
        if settings.get("mode") == "off":
            reason = "not_connected"
        elif not write_capable(settings):
            reason = "no_write"
        elif doc.get("stock_issue") in ISSUES:
            reason = doc["stock_issue"]
    return {"warehouse_id": warehouse_id, "warehouse_label": doc.get("stock_warehouse_label") or "", "active": reason is None,
            "reason": reason, "reason_text": REASON_TEXTS.get(reason or "", "")}


async def levels(db, doc: dict | None) -> dict[int, dict]:
    """Der Stand je Produkt im gewählten Lager: gelesen (``qty``), verfügbar (gelesen minus noch nicht Angekommenes),
    offene und fehlgeschlagene Buchungen. Ohne Lager leer."""
    doc = doc or {}
    warehouse_id = warehouse_of(doc)
    products = sorted({int(drink["product_id"]) for drink in doc.get("drinks") or [] if tracked(drink)})
    if not warehouse_id or not products:
        return {}
    cache = doc.get("stock_levels") or {}
    reads = [entry.get("read_at") for entry in (cache.get(_cache_key(warehouse_id, pid)) or {} for pid in products) if entry.get("read_at")]
    either = [{"state": {"$in": list(OPEN_STATES)}}]
    if reads:
        either.append({"state": DONE, "done_at": {"$gt": min(reads)}})
    rows = await db.event_tally_stock_moves.find(
        {"warehouse_id": warehouse_id, "product_id": {"$in": products}, "$or": either},
        {"_id": 0, "product_id": 1, "qty": 1, "state": 1, "done_at": 1},
    ).to_list(50000)
    out = {}
    for product_id in products:
        entry = cache.get(_cache_key(warehouse_id, product_id)) or {}
        read_at = entry.get("read_at")
        qty = int(entry["qty"]) if read_at and entry.get("qty") is not None else None
        delta = pending = failed = 0
        for row in rows:
            if int(row.get("product_id") or 0) != product_id:
                continue
            if row.get("state") == DONE:
                # Gebucht, aber nach dem Lesen - im gelesenen Stand fehlt es noch.
                if read_at and str(row.get("done_at") or "") > read_at:
                    delta += int(row.get("qty") or 0)
                continue
            delta += int(row.get("qty") or 0)
            if row.get("state") == FAILED:
                failed += 1
            else:
                pending += 1
        out[product_id] = {"qty": qty, "available": None if qty is None else qty + delta, "pending": pending, "failed": failed,
                           "read_at": read_at}
    return out


def public_fields(level: dict | None) -> dict:
    """Für Terminal und Handy: ausverkauft ja/nein und - erst ab ``LOW_STOCK`` - wie viele noch da sind."""
    available = (level or {}).get("available")
    if available is None:
        return {"sold_out": False, "stock_left": None}
    return {"sold_out": available <= 0, "stock_left": max(available, 0) if available <= LOW_STOCK else None}


async def public_levels(db, doc: dict | None) -> dict[int, dict]:
    """Der Stand je Produkt für Terminal und Handy - leer, solange die Strichliste ohne Bestand arbeitet."""
    if not warehouse_of(doc) or not (await state(db, doc))["active"]:
        return {}
    return await levels(db, doc)


# ---------------------------------------------------------------- Lager wählen, Bestand lesen

def _warehouse_view(row: dict) -> dict | None:
    try:
        warehouse_id = int(row.get("id") or 0)
    except (TypeError, ValueError):
        return None
    # 0 = geschlossen; 1 = offen, 2 = offen nur intern - beide nimmt die Strichliste.
    if warehouse_id < 1 or str(row.get("statut", row.get("status", "1"))) == "0":
        return None
    label = str(row.get("ref") or row.get("label") or row.get("libelle") or f"Lager {warehouse_id}").strip()
    return {"id": warehouse_id, "label": label[:80], "place": str(row.get("lieu") or "").strip()[:80]}


async def warehouses(db) -> dict:
    """Die offenen Lager aus dem Dolibarr des Vereins zur Auswahl - oder warum es keine gibt."""
    from services.dolibarr_client import DolibarrClient, DolibarrError, load_settings

    settings = await load_settings(db)
    if settings.get("mode") == "off":
        return {"available": False, "reason": "not_connected", "reason_text": REASON_TEXTS["not_connected"], "warehouses": []}
    try:
        rows = await asyncio.wait_for(DolibarrClient(settings).warehouses(), timeout=READ_WAIT_SECONDS)
    except asyncio.TimeoutError:
        return {"available": False, "reason": "timeout", "reason_text": "Dolibarr antwortet gerade zu langsam – später noch einmal.",
                "warehouses": []}
    except DolibarrError as exc:
        if exc.kind in ("forbidden", "unauthorized"):
            return {"available": False, "reason": "read_forbidden",
                    "reason_text": "Dolibarr gibt die Lager nicht heraus – dem Website-Benutzer fehlt das Recht „Warenlager und Lagerbestände einsehen“ (Modul Lager).",
                    "warehouses": []}
        return {"available": False, "reason": exc.kind, "reason_text": f"Dolibarr ist gerade nicht erreichbar ({exc.text}).",
                "warehouses": []}
    found = [view for view in (_warehouse_view(row) for row in rows) if view]
    found.sort(key=lambda row: (row["label"].lower(), row["id"]))
    return {"available": True, "reason": None, "reason_text": "" if found else "In Dolibarr gibt es noch kein offenes Lager.",
            "warehouses": found}


class StockError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


async def set_warehouse(db, event: dict, me: dict, warehouse_id: int | None) -> None:
    """Das Lager der Strichliste wählen (oder ``None``: ohne Bestand). Geprüft gegen die Lager aus Dolibarr; danach wird
    der Bestand gleich gelesen. Offene Buchungen behalten ihr Lager."""
    now = _iso(now_utc())
    if warehouse_id in (None, 0):
        fields = {"stock_warehouse_id": None, "stock_warehouse_label": "", "stock_issue": None}
        label = ""
    else:
        offer = await warehouses(db)
        if not offer["available"]:
            raise StockError(409, offer["reason_text"] or "Die Lager aus Dolibarr ließen sich nicht lesen.")
        row = next((item for item in offer["warehouses"] if item["id"] == int(warehouse_id)), None)
        if not row:
            raise StockError(400, "Dieses Lager gibt es in Dolibarr nicht (oder es ist geschlossen).")
        label = row["label"]
        fields = {"stock_warehouse_id": row["id"], "stock_warehouse_label": label, "stock_issue": None}
    # Nur die Felder des Lagers - nie Getränke oder Schalter (wie Review #2634 S1).
    await db.event_tallies.update_one({"event_id": event["id"]}, {"$set": {**fields, "updated_at": now, "updated_by": me["id"]},
                                                                  "$setOnInsert": {"id": new_id(), "event_id": event["id"], "created_at": now}},
                                      upsert=True)
    await db.audit_logs.insert_one({"id": new_id(), "action": "event.tally.warehouse", "actor_id": me["id"], "target_id": event["id"],
                                    "data": {"warehouse_id": fields["stock_warehouse_id"], "label": label}, "created_at": now})
    if fields["stock_warehouse_id"]:
        await refresh(db, event["id"])


async def refresh(db, event_id: str, *, only_stale: bool = False) -> None:
    """Den Lagerstand der Getränke aus Dolibarr lesen und zwischenspeichern. ``only_stale``: nur, was älter als
    ``STOCK_TTL`` ist (der Job). Ohne Recht wird das als Grund vermerkt; ist Dolibarr weg, bleibt der alte Stand."""
    from services.dolibarr_client import DolibarrClient, DolibarrError, load_settings

    doc = await db.event_tallies.find_one({"event_id": event_id}, {"_id": 0}) or {}
    warehouse_id = warehouse_of(doc)
    products = _products(doc)
    settings = await load_settings(db)
    if not warehouse_id or not products or settings.get("mode") == "off":
        return
    try:
        client = DolibarrClient(settings)
    except DolibarrError:
        return
    cache = doc.get("stock_levels") or {}
    limit = _iso(now_utc() - STOCK_TTL)
    sets: dict = {}

    async def read_all() -> None:
        for product_id in products:
            key = _cache_key(warehouse_id, product_id)
            if only_stale and str((cache.get(key) or {}).get("read_at") or "") > limit:
                continue
            # Der Zeitpunkt vor dem Lesen: was danach gebucht wird, zieht die Anzeige noch ab (lieber einmal zu wenig).
            read_at = _iso(now_utc())
            try:
                qty = await client.product_stock(product_id, warehouse_id)
            except DolibarrError as exc:
                # Ohne Recht gilt das für alle Getränke - der ganze Lauf hört auf. Alles andere (gelöscht, 5xx, Netz) trifft
                # nur dieses Getränk: es behält seinen alten Stand, die anderen werden weiter gelesen.
                if exc.kind in ("forbidden", "unauthorized"):
                    raise
                logger.info("Strichliste %s: Lagerstand von Produkt %s nicht lesbar (%s)", log_safe(event_id),
                            log_safe(product_id), log_safe(exc.kind))
                continue
            sets[f"stock_levels.{key}"] = {"qty": int(round(qty)), "read_at": read_at}

    issue = doc.get("stock_issue")
    try:
        await asyncio.wait_for(read_all(), timeout=READ_WAIT_SECONDS)
    except asyncio.TimeoutError:
        logger.info("Strichliste %s: Lagerstand nicht rechtzeitig gelesen", log_safe(event_id))
    except DolibarrError as exc:
        issue = "read_forbidden"
        logger.info("Strichliste %s: Lagerstand nicht lesbar (%s)", log_safe(event_id), log_safe(exc.kind))
    else:
        if issue == "read_forbidden":
            issue = None
    if sets:
        sets["stock_read_at"] = _iso(now_utc())
    if issue != doc.get("stock_issue"):
        sets["stock_issue"] = issue
    if sets:
        await db.event_tallies.update_one({"event_id": event_id}, {"$set": sets})


async def _claim_read(db, event_id: str) -> bool:
    """Das Nachlesen dieser Strichliste übernehmen - atomar über die Marke ``stock_reading_until``: von gleichzeitigen
    Aufrufen (mehrere Worker, Job) bekommt es genau einer. Die Marke läuft nach ``READING_LEASE`` ab; bis dahin ist der
    Stand frisch (oder Dolibarr war nicht erreichbar - dann fragt erst der nächste nach der Frist wieder)."""
    now = now_utc()
    result = await db.event_tallies.update_one(
        {"event_id": event_id, "$or": [{"stock_reading_until": None}, {"stock_reading_until": {"$lte": _iso(now)}}]},
        {"$set": {"stock_reading_until": _iso(now + READING_LEASE)}})
    return bool(result.modified_count)


# Laufende Lesevorgänge, die eine Ansicht nicht abgewartet hat - gehalten, bis sie fertig sind.
_reading: set[asyncio.Task] = set()


async def _read_in_background(db, event_id: str) -> None:
    try:
        await refresh(db, event_id, only_stale=True)
    except Exception:  # noqa: BLE001 - die Ansicht ist längst beantwortet; der nächste Aufruf versucht es wieder
        logger.exception("Strichliste %s: Lagerstand beim Öffnen nicht gelesen", log_safe(event_id))


async def fresh_on_open(db, doc: dict | None, *, wait: float | None = None) -> dict | None:
    """Beim Öffnen einer Ansicht mit Bestand (Verwaltung, Kasse, Terminal, Handy, App): ist der Stand älter als
    ``STOCK_TTL``, wird er jetzt gelesen - genau einmal, auch bei vielen gleichzeitigen Aufrufen. Gewartet wird höchstens
    ``OPEN_WAIT_SECONDS``; dann antwortet die Ansicht mit dem alten Stand, und das Lesen läuft zu Ende. Ist Dolibarr nicht
    erreichbar oder fehlt ein Recht, bleibt der alte Stand mit seinem Hinweis. Gibt die (womöglich neu gelesene) Strichliste
    zurück."""
    if not doc or not is_stale(doc, now_utc()):
        return doc
    event_id = doc["event_id"]
    if not await _claim_read(db, event_id):
        return doc
    task = asyncio.create_task(_read_in_background(db, event_id))
    _reading.add(task)
    task.add_done_callback(_reading.discard)
    try:
        await asyncio.wait_for(asyncio.shield(task), timeout=OPEN_WAIT_SECONDS if wait is None else wait)
    except asyncio.TimeoutError:
        logger.info("Strichliste %s: Lagerstand noch nicht gelesen - Antwort mit dem alten Stand", log_safe(event_id))
        return doc
    return await db.event_tallies.find_one({"event_id": event_id}, {"_id": 0}) or doc


# ---------------------------------------------------------------- In die Warteschlange (unter der Sperre der Strichliste)

async def plan_mark(db, doc: dict, drink: dict, *, admin: bool) -> dict | None:
    """Vor dem Strich, unter der Sperre: bucht dieser Strich im Lager - und ist noch etwas da? Am Terminal und am Handy
    wirft ein leerer Bestand ``SoldOut``; die Verwaltung darf trotzdem. ``None``: ohne Bestand wie bisher. Fehlt nur ein
    Recht in Dolibarr, wird trotzdem vorgemerkt - ohne Sperre. Der Plan nennt die Dolibarr-Installation (``instance``)."""
    from services.dolibarr_client import instance_key, load_settings

    if not tracked(drink):
        return None
    settings = await load_settings(db)
    current = await state(db, doc, settings)
    if not current["active"] and current["reason"] not in ISSUES:
        return None
    if current["active"] and not admin:
        level = (await levels(db, doc)).get(int(drink["product_id"])) or {}
        if level.get("available") is not None and level["available"] <= 0:
            raise SoldOut()
    return {"warehouse_id": current["warehouse_id"], "product_id": int(drink["product_id"]), "instance": instance_key(settings)}


def _move(event: dict, mark: dict, plan: dict, direction: str, now: str) -> dict:
    code = f"{CODE_PREFIX}{mark['id']}" + (BACK_SUFFIX if direction == BACK else "")
    return {"id": new_id(), "event_id": event["id"], "mark_id": mark["id"], "direction": direction, "qty": -1 if direction == OUT else 1,
            "product_id": int(plan["product_id"]), "warehouse_id": int(plan["warehouse_id"]), "drink_name": mark.get("drink_name") or "",
            # Die Dolibarr-Installation, in der gebucht werden soll (wie die anderen Dolibarr-Sammlungen): nie in eine andere.
            "instance": plan.get("instance"),
            "code": code, "label": f"Strichliste: {event.get('name') or 'Event'}"[:LABEL_MAX],
            "state": PENDING, "attempts": 0, "round_tries": 0, "next_try_at": None, "lease_until": None, "claim": None,
            "mark_revoked": False, "created_at": now, "updated_at": now, "done_at": None, "dolibarr_id": None,
            "error_kind": None, "error_text": ""}


async def queue_mark(db, event: dict, mark: dict, plan: dict) -> None:
    """Die Abbuchung (−1) eines eben gesetzten Strichs vormerken - der Job bucht sie. Danach ist der Vermerk
    ``stock_out_open`` am Strich weg: der Abgleich muss ihn nicht mehr ansehen."""
    try:
        await db.event_tally_stock_moves.insert_one(_move(event, mark, plan, OUT, mark.get("created_at") or _iso(now_utc())))
    except DuplicateKeyError:
        # Der Abgleich war schneller (langsamer Prozess) - je Strich gibt es höchstens eine Abbuchung.
        logger.info("Strichliste %s: Abbuchung schon vorgemerkt", log_safe(event["id"]))
    await db.event_tally_marks.update_one({"id": mark["id"]}, {"$unset": {OUT_OPEN: ""}})


async def queue_revoke(db, event: dict, mark: dict) -> bool:
    """Ein Strich wurde zurückgenommen: war er noch nicht dran, fällt seine Abbuchung weg (nichts zu buchen). Sonst kommt die
    Gegenbewegung (+1) dazu - der Job bucht sie erst, wenn die Abbuchung sicher gebucht ist. Danach ist der Vermerk
    ``stock_back_open`` weg - außer die Abbuchung fehlt noch, ist aber vermerkt (``stock_out_open``, ein Abgleich merkt sie
    vielleicht gerade vor): dann sieht der nächste Abgleich wieder nach. Gibt zurück, ob es eine Abbuchung gab."""
    handled = await _queue_revoke(db, event, mark)
    if handled or not mark.get(OUT_OPEN):
        await db.event_tally_marks.update_one({"id": mark["id"], BACK_OPEN: {"$exists": True}}, {"$unset": {BACK_OPEN: ""}})
    return handled


async def _queue_revoke(db, event: dict, mark: dict) -> bool:
    moves = db.event_tally_stock_moves
    out = await moves.find_one({"mark_id": mark["id"], "direction": OUT}, {"_id": 0})
    if not out:
        return False
    if out.get("state") == CANCELLED:
        return True
    now = _iso(now_utc())
    result = await moves.update_one({"id": out["id"], "state": PENDING, "attempts": 0},
                                    {"$set": {"state": CANCELLED, "mark_revoked": True, "updated_at": now,
                                              "error_text": "Zurückgenommen, bevor gebucht wurde – nichts zu buchen."}})
    if result.modified_count:
        return True
    # Schon versucht (oder fehlgeschlagen): erst nachsehen, ob gebucht wurde - nie mehr neu abbuchen.
    await moves.update_one({"id": out["id"], "state": FAILED}, {"$set": {"state": PENDING, "next_try_at": None, "round_tries": 0}})
    await moves.update_one({"id": out["id"]}, {"$set": {"mark_revoked": True, "updated_at": now}})
    if await moves.find_one({"mark_id": mark["id"], "direction": BACK}, {"_id": 0, "id": 1}):
        return True
    try:
        await moves.insert_one(_move(event, mark, {"product_id": out["product_id"], "warehouse_id": out["warehouse_id"],
                                                   "instance": out.get("instance")}, BACK, now))
    except DuplicateKeyError:
        # Je Strich gibt es höchstens eine Rückbuchung (eindeutiger Index) - die erste zählt.
        logger.info("Strichliste %s: Rückbuchung schon vorgemerkt", log_safe(event["id"]))
    return True


async def _open_marks(db, flag: str, moment: str, since: str, until: str) -> list[dict]:
    """Striche mit offenem Vermerk ``flag`` im Zeitfenster, älteste zuerst - über den Teilindex nur die mit offener Arbeit."""
    return await db.event_tally_marks.find({flag: True, moment: {"$gte": since, "$lte": until}}, {"_id": 0, "id": 1, "event_id": 1}) \
        .sort([(moment, 1)]).to_list(RECONCILE_BATCH)


async def reconcile(db) -> dict:
    """Strich und Buchung abgleichen (Review #2655): beide werden nicht in einem Schreibvorgang geschrieben. Stirbt der
    Prozess dazwischen, holt der Job nach - mit dem Plan, den der Strich selbst trägt (``stock_plan``):

    - ein Strich, dessen Abbuchung nie vorgemerkt wurde (Vermerk ``stock_out_open``), bekommt sie (``queue_mark``) - außer
      er ist inzwischen zurückgenommen: dann entfällt sie ganz (frisch gelesen, keine −1 und +1 für nichts);
    - ein zurückgenommener Strich, dessen Rücknahme nie ganz vorgemerkt wurde (``stock_back_open``), bekommt
      ``queue_revoke``.

    Beide Vermerke schreibt die Strichliste im selben Schreibvorgang wie den Strich bzw. die Rücknahme; das Vormerken löscht
    sie. Gelesen werden also nur Striche mit offener Arbeit (Teilindex), nie die erledigten - auch bei großen Events findet
    der Abgleich einen neuen Fall sofort. Idempotent; nur Striche aus ``RECONCILE_WINDOW`` und erst nach
    ``RECONCILE_GRACE`` (ein Tipp, der gerade vormerkt, ist kein Absturz)."""
    now = now_utc()
    since, until = _iso(now - RECONCILE_WINDOW), _iso(now - RECONCILE_GRACE)
    counts = {"queued": 0, "revoked": 0}
    fresh = await _open_marks(db, OUT_OPEN, "created_at", since, until)
    revoked = await _open_marks(db, BACK_OPEN, "revoked_at", since, until)
    if not fresh and not revoked:
        return counts
    event_ids = sorted({mark["event_id"] for mark in fresh + revoked})
    events = {event["id"]: event for event in await db.events.find({"id": {"$in": event_ids}}, {"_id": 0, "id": 1, "name": 1})
              .to_list(len(event_ids))}
    for row in fresh:
        mark = await db.event_tally_marks.find_one({"id": row["id"]}, {"_id": 0})
        if not mark or not mark.get(OUT_OPEN):
            continue   # inzwischen vorgemerkt
        if mark.get("revoked_at") or await db.event_tally_stock_moves.find_one({"mark_id": mark["id"], "direction": OUT}, {"_id": 1}):
            # Zurückgenommen, bevor die Abbuchung vorgemerkt war: nichts zu buchen. Oder schon da (Absturz nach dem Vormerken).
            await db.event_tally_marks.update_one({"id": mark["id"]}, {"$unset": {OUT_OPEN: ""}})
            continue
        await queue_mark(db, events.get(mark["event_id"]) or {"id": mark["event_id"]}, mark, mark["stock_plan"])
        counts["queued"] += 1
    for row in revoked:
        mark = await db.event_tally_marks.find_one({"id": row["id"]}, {"_id": 0})
        if not mark or not mark.get(BACK_OPEN):
            continue
        if await queue_revoke(db, events.get(mark["event_id"]) or {"id": mark["event_id"]}, mark):
            counts["revoked"] += 1
    if counts["queued"] or counts["revoked"]:
        logger.info("Strichliste: Abgleich hat %s Abbuchungen und %s Rücknahmen nachgeholt", counts["queued"], counts["revoked"])
    return counts


# ---------------------------------------------------------------- Der Job

def _claimable(now: str) -> list[dict]:
    return [{"state": PENDING, "next_try_at": None}, {"state": PENDING, "next_try_at": {"$lte": now}},
            {"state": SENDING, "lease_until": {"$lt": now}}]


async def _set_issue(db, event_id: str, issue: str | None, *, only_if: str | None = None) -> None:
    query = {"event_id": event_id}
    if only_if:
        query["stock_issue"] = only_if
    await db.event_tallies.update_one(query, {"$set": {"stock_issue": issue}})


def _failure_text(exc, step: str, code: str = "") -> tuple[bool, str]:
    """(endgültig?, Satz für die Verwaltung) - nie der Antworttext von Dolibarr."""
    message = str((exc.server_detail or {}).get("message") or "").lower()
    if exc.kind in ("forbidden", "unauthorized"):
        if step == "check":
            return True, "Nachsehen in Dolibarr ging nicht – dem Website-Benutzer fehlt das Recht „Warenlager und Lagerbestände einsehen“."
        return True, ("Dolibarr nimmt die Lagerbewegung nicht an – dem Website-Benutzer fehlt das Recht „Warenlager "
                      "erstellen/bearbeiten“ (Modul Lager).")
    if step == "check" and (exc.kind in DEFINITE_KINDS or exc.kind == "invalid_response"):
        # Unklar, ob die Bewegung schon da ist (404 ohne Fehlertext, Zeilen ohne Code, keine Liste): nie noch einmal buchen.
        return True, (f"Nachsehen in Dolibarr brachte keine eindeutige Antwort – damit nichts doppelt gebucht wird, wurde nicht "
                      f"noch einmal gesendet. Bitte in Dolibarr unter Lagerbewegungen nach dem Code {code} sehen.")
    if step == "check" and exc.status == 503 and "stock movement list" in message:
        # „Error when retrieve stock movement list“: Dolibarr hat beim Auflisten selbst einen Fehler - kein Bestandsproblem.
        return False, ("Dolibarr konnte die Lagerbewegungen zum Nachsehen nicht auflisten (Fehler in Dolibarr) – damit "
                       "nichts doppelt gebucht wird, wird erst gesendet, wenn das Nachsehen klappt; es wird wiederholt.")
    if exc.status == 503 and "stock movement" in message and LOT_REQUIRED.search(message):
        # ErrorTryToMakeMoveOnProductRequiringBatchData (übersetzt oder als Schlüssel): die Strichliste kennt keine Charge.
        return True, ("Dolibarr lehnt die Buchung ab – das Getränk ist in Dolibarr chargen- bzw. seriennummernpflichtig, und "
                      "die Strichliste kennt keine Charge. In Dolibarr beim Produkt die Chargen-/Seriennummernpflicht "
                      "abschalten, dann „Erneut senden“.")
    if exc.status == 503 and "stock movement" in message:
        return True, ("Dolibarr lehnt die Buchung ab – meist zu wenig Bestand im Lager. Ware in Dolibarr einbuchen, dann "
                      "„Erneut senden“.")
    if exc.kind in DEFINITE_KINDS:
        return True, f"Dolibarr lehnt die Buchung ab ({exc.text})."
    return False, f"Dolibarr ist gerade nicht erreichbar ({exc.text}) – die Buchung wird nachgeholt."


async def _process(db, client, move: dict, instance: str) -> str:
    """Eine übernommene Zeile buchen - oder nachsehen, ob sie schon gebucht ist. Gibt das Ergebnis zurück. ``instance``: die
    Dolibarr-Installation der Anbindung jetzt - Zeilen einer anderen werden nie gesendet."""
    from services.dolibarr_client import DolibarrError

    moves = db.event_tally_stock_moves
    tried_before = int(move.get("attempts") or 0) > 1

    async def finish(fields: dict) -> None:
        # Nur, wenn die Zeile noch diesem Lauf gehört - ein abgelöster Lauf überschreibt nichts.
        await moves.update_one({"id": move["id"], "claim": move["claim"]},
                               {"$set": {**fields, "lease_until": None, "claim": None, "updated_at": _iso(now_utc())}})

    async def done(dolibarr_id) -> str:
        await finish({"state": DONE, "done_at": _iso(now_utc()), "dolibarr_id": str(dolibarr_id or ""), "error_kind": None,
                      "error_text": "", "next_try_at": None})
        await _set_issue(db, move["event_id"], None, only_if="write_forbidden")
        return "done"

    async def cancel(text: str) -> str:
        await finish({"state": CANCELLED, "error_kind": None, "error_text": text, "next_try_at": None})
        return "cancelled"

    step = "check"
    try:
        if move["direction"] == BACK:
            out = await moves.find_one({"mark_id": move["mark_id"], "direction": OUT}, {"_id": 0, "state": 1})
            if not out or out.get("state") == CANCELLED:
                return await cancel("Die Abbuchung kam nie in Dolibarr an – nichts zurückzubuchen.")
        if move.get("instance") != instance:
            # Vorgemerkt für eine andere Dolibarr-Installation (die Anbindung wurde seither umgestellt): nie hierher senden.
            await finish({"state": FAILED, "error_kind": "other_instance", "next_try_at": None, "error_text": (
                "Vorgemerkt für eine andere Dolibarr-Installation – die Anbindung wurde seither auf einen anderen Dolibarr "
                "umgestellt. Diese Buchung wird nicht gesendet; bei Bedarf in Dolibarr von Hand buchen.")})
            return "failed"
        found = await client.stock_movements_by_code(move["code"]) if tried_before else []
        if found:
            return await done(found[0].get("id"))
        if move["direction"] == OUT and move.get("mark_revoked"):
            # Zurückgenommen und (nachgesehen) nie angekommen: nichts buchen.
            return await cancel("Zurückgenommen – die Abbuchung kam nie in Dolibarr an, nichts zu buchen.")
        step = "book"
        created = await client.create_stock_movement(product_id=move["product_id"], warehouse_id=move["warehouse_id"],
                                                     qty=move["qty"], code=move["code"], label=move.get("label") or "")
        return await done(created)
    except DolibarrError as exc:
        definite, text = _failure_text(exc, step, move["code"])
        if exc.kind in ("forbidden", "unauthorized"):
            await _set_issue(db, move["event_id"], "read_forbidden" if step == "check" else "write_forbidden")
        tries = int(move.get("round_tries") or 0)
        logger.info("Strichliste %s: Lagerbewegung %s nicht gebucht (%s)", log_safe(move["event_id"]), log_safe(move["code"]),
                    log_safe(exc.kind))
        if definite or tries >= AUTO_TRIES:
            if not definite:
                text = f"{text.split(' – ')[0]} – {tries} Versuche ohne Erfolg. Bitte „Erneut senden“."
            await finish({"state": FAILED, "error_kind": exc.kind, "error_text": text, "next_try_at": None})
            outcome = "failed"
        else:
            pause = BACKOFF_SECONDS[min(max(tries - 1, 0), len(BACKOFF_SECONDS) - 1)]
            await finish({"state": PENDING, "error_kind": exc.kind, "error_text": text,
                          "next_try_at": _iso(now_utc() + timedelta(seconds=pause))})
            outcome = "waiting"
        if exc.kind in NETWORK_KINDS and exc.server_detail is None:
            # Dolibarr ist gar nicht erreichbar - der Lauf hört auf (``push``), die übrigen Zeilen bleiben unberührt.
            raise _NetworkStop(exc.kind, outcome) from exc
        return outcome


async def push(db, *, event_id: str | None = None, limit: int = BATCH) -> dict:
    """Der Job: offene Buchungen nach Dolibarr bringen - je Zeile genau einmal. Ohne Schreibzugriff bleibt alles liegen."""
    from services.dolibarr_client import DolibarrClient, DolibarrError, instance_key, load_settings, write_capable

    counts = {"done": 0, "waiting": 0, "failed": 0, "cancelled": 0, "stopped": None}
    settings = await load_settings(db)
    if not write_capable(settings):
        return counts
    moves = db.event_tally_stock_moves
    now = _iso(now_utc())
    query: dict = {"$or": _claimable(now)}
    if event_id:
        query["event_id"] = event_id
    candidates = await moves.find(query, {"_id": 0, "id": 1, "direction": 1, "mark_id": 1}).sort([("created_at", 1)]).to_list(limit)
    if not candidates:
        return counts
    try:
        client = DolibarrClient(settings)
    except DolibarrError:
        return counts
    instance = instance_key(settings)
    for candidate in candidates:
        if candidate["direction"] == BACK:
            out = await moves.find_one({"mark_id": candidate["mark_id"], "direction": OUT}, {"_id": 0, "state": 1})
            # Zurückbuchen erst, wenn die Abbuchung sicher entschieden ist (gebucht oder entfallen).
            if out and out.get("state") not in (DONE, CANCELLED):
                continue
        claim_now, token = now_utc(), new_id()
        fields = {"state": SENDING, "lease_until": _iso(claim_now + LEASE), "claim": token, "last_try_at": _iso(claim_now)}
        # Bedingt übernehmen: nur eine von zwei gleichzeitigen Übernahmen trifft. Zurück kommt die Zeile vor der Übernahme
        # (danach passt sie nicht mehr zum Filter) - Stand nach der Übernahme wird hier nachgerechnet.
        before = await moves.find_one_and_update(
            {"id": candidate["id"], "$or": _claimable(_iso(claim_now))},
            {"$set": fields, "$inc": {"attempts": 1, "round_tries": 1}},
            projection={"_id": 0}, return_document=ReturnDocument.BEFORE,
        )
        if not before:
            continue
        claimed = {**before, **fields, "attempts": int(before.get("attempts") or 0) + 1,
                   "round_tries": int(before.get("round_tries") or 0) + 1}
        try:
            counts[await _process(db, client, claimed, instance)] += 1
        except _NetworkStop as stop:
            # Notbremse wie ``_stop_for`` bei den Teilnahmen: nach dem ersten Netzfehler nicht weiter gegen die Wand.
            counts[stop.outcome] += 1
            counts["stopped"] = stop.kind
            logger.info("Strichliste: Lagerbuchungen angehalten, Dolibarr nicht erreichbar (%s)", log_safe(stop.kind))
            break
    return counts


async def resend(db, event: dict, me: dict) -> dict:
    """„Erneut senden“: fehlgeschlagene Buchungen dieses Events wieder in die Warteschlange - vorher wird jeweils
    nachgesehen, ob es sie schon gibt. Ein vermerktes fehlendes Recht zum Buchen gilt als behoben, bis Dolibarr wieder
    ablehnt. Gewartet wird kurz; was dann noch offen ist, holt der Job nach."""
    now = _iso(now_utc())
    result = await db.event_tally_stock_moves.update_many(
        {"event_id": event["id"], "state": FAILED},
        {"$set": {"state": PENDING, "next_try_at": None, "round_tries": 0, "resent_at": now, "resent_by": me["id"], "updated_at": now}})
    await _set_issue(db, event["id"], None, only_if="write_forbidden")
    await db.audit_logs.insert_one({"id": new_id(), "action": "event.tally.stock_resend", "actor_id": me["id"], "target_id": event["id"],
                                    "data": {"count": int(getattr(result, "modified_count", 0) or 0)}, "created_at": now})
    try:
        counts = await asyncio.wait_for(push(db, event_id=event["id"]), timeout=RESEND_WAIT_SECONDS)
    except asyncio.TimeoutError:
        counts = {}
    await refresh(db, event["id"])
    return counts


async def job(db, *, is_open=None) -> dict:
    """Der Zeitjob: Buchungen schicken, dann den Lagerstand offener Strichlisten nachlesen, wenn er älter als ``STOCK_TTL``
    ist. ``is_open(event, jetzt)``: nur Events, deren Bestand gerade gebraucht wird (``event_tally.stock_job`` gibt es mit -
    kein Import nach oben). Liest gerade eine Ansicht (Marke ``stock_reading_until``), liest der Job nicht noch einmal. Hält
    die Notbremse das Buchen an (``stopped``), wird trotzdem nachgelesen - das Lesen hat seine eigene Zeitgrenze. Vorher
    gleicht er Striche und Buchungen ab (``reconcile``). ``read``: so viele Strichlisten wurden neu gelesen."""
    reconciled = await reconcile(db)
    counts = {**await push(db), "reconciled": reconciled}
    docs = await db.event_tallies.find({"enabled": True, "closed_at": None, "stock_warehouse_id": {"$gt": 0}},
                                       {"_id": 0}).to_list(50)
    ids = [doc["event_id"] for doc in docs]
    events = {event["id"]: event for event in await db.events.find(
        {"id": {"$in": ids}}, {"_id": 0, "id": 1, "start_date": 1, "end_date": 1}).to_list(len(ids))} if ids else {}
    now = now_utc()
    read = 0
    for doc in docs:
        event = events.get(doc["event_id"])
        if not event or (is_open is not None and not is_open(event, now)) or not is_stale(doc, now):
            continue
        if await _claim_read(db, event["id"]):
            await refresh(db, event["id"], only_stale=True)
            read += 1
    return {**counts, "read": read}


# ---------------------------------------------------------------- Ansichten

def move_view(move: dict) -> dict:
    return {"id": move["id"], "mark_id": move.get("mark_id"), "direction": move.get("direction"),
            "direction_label": DIRECTION_LABELS.get(move.get("direction"), ""), "drink_name": move.get("drink_name") or "",
            "state": move.get("state"), "state_label": STATE_LABELS.get(move.get("state"), ""), "attempts": int(move.get("attempts") or 0),
            "error_text": move.get("error_text") or "", "created_at": move.get("created_at"), "last_try_at": move.get("last_try_at"),
            "next_try_at": move.get("next_try_at")}


async def admin_fields(db, event_id: str, doc: dict | None) -> dict:
    """Für die Verwaltung und die Kasse: Lager, Stand, ob mit Bestand gezählt wird (sonst warum), offene und
    fehlgeschlagene Buchungen - die letzten 50 mit Grund."""
    current = await state(db, doc)
    rows = await db.event_tally_stock_moves.find({"event_id": event_id, "state": {"$in": list(OPEN_STATES)}}, {"_id": 0}) \
        .sort([("created_at", -1)]).to_list(500)
    return {**current, "read_at": (doc or {}).get("stock_read_at"), "low_stock": LOW_STOCK,
            "pending": len([row for row in rows if row.get("state") != FAILED]),
            "failed": len([row for row in rows if row.get("state") == FAILED]),
            "moves": [move_view(row) for row in rows[:50]]}


async def overview_counts(db, event_ids: list[str]) -> dict[str, dict]:
    """Offene und fehlgeschlagene Buchungen je Event - für den Überblick der Kasse."""
    out: dict[str, dict] = {}
    if not event_ids:
        return out
    async for row in db.event_tally_stock_moves.find({"event_id": {"$in": event_ids}, "state": {"$in": list(OPEN_STATES)}},
                                                     {"_id": 0, "event_id": 1, "state": 1}):
        entry = out.setdefault(row["event_id"], {"stock_pending": 0, "stock_failed": 0})
        entry["stock_failed" if row.get("state") == FAILED else "stock_pending"] += 1
    return out


async def forget_event(db, event_id: str) -> None:
    await db.event_tally_stock_moves.delete_many({"event_id": event_id})
