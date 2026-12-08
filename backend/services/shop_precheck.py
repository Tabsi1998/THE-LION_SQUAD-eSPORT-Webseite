"""Vorab-Prüfung vor der Produktion (#1719).

Bevor eine Bestellung bei Printful kostenpflichtig bestätigt wird, prüft der Server mechanisch, ob Printful die
richtigen Dateien, Varianten, Anschrift und Beträge bekommt. Jede Regel liefert ``ok`` (bestanden), ``warn`` (Warnung,
jemand sollte hinsehen) oder ``error`` (Fehler - blockiert die Freigabe). Die Regeln:

- ``variant``: Die eingefrorene Printful-Variante gehört noch zur bestellten Variante (Größe, Farbe) und ist lieferbar.
- ``print_files``: Jede eingefrorene Druckdatei gibt es noch, mit derselben Prüfsumme, auf der Platte und öffentlich
  abrufbar (Printful holt sie per Adresse).
- ``personal``: Gamertag bzw. Vereinsnummer stecken in einer eigenen Datei genau dieser Position - und nur, wenn die
  Position einen Gamertag bzw. eine Nummer hat.
- ``address``: Die Lieferanschrift ist vollständig und liegt in einem Versandland (zum Start nur Österreich).
- ``price``: Printful schätzt neu; teurer als die Toleranz ist ein Fehler, nicht erreichbar eine Warnung
  (``shop_pricing.assess``). Ohne Anbieter bleibt die Regel offen (Warnung).
- ``printful_answer``: Nach dem Anlegen des Entwurfs - Printful meldet dieselbe Kennung, Varianten, Mengen, Flächen und
  Versandart, wie gesendet. Nennt Printful zu einer Position keine Fläche, ist das Design nicht bestätigt (#2196).

Das Ergebnis steht an der Bestellung (``precheck``: Zeitpunkt, Gesamtergebnis, Regeln) und als Ereignis
``order.precheck`` im Verlauf; die Prüfung ist beliebig wiederholbar. Die Freigabe (#1718) darf nur mit einem frischen,
bestandenen Ergebnis bestätigen (``passed_recently``).

Eine Regel abschalten kann nur der Superadmin, mit Grund (``shop_config.set_precheck_rule``). Eine abgeschaltete Regel
steht als ``off`` im Ergebnis und blockiert nicht. Anschriften, Gamertags und Nummern stehen nie im Ergebnis.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from models import now_utc
from services import shop_common, shop_config, shop_pricing, shop_print_files
from services.date_text import as_utc
from services.shop_common import ShopError
from services.shop_fulfillment import FulfillmentOrder, FulfillmentProvider
from services.shop_order_events import append_event

RULES = {
    "variant": "Printful-Variante passt zu Größe und Farbe",
    "print_files": "Druckdateien in der bestellten Fassung",
    "personal": "Gamertag und Vereinsnummer in der eigenen Datei",
    "address": "Lieferanschrift vollständig, Versandland",
    "price": "Kosten bei Printful innerhalb der Toleranz",
    "printful_answer": "Printful meldet, was gesendet wurde",
}
LEVELS = ("ok", "warn", "error", "off")
RESULT_LABELS = {"passed": "bestanden", "warning": "Warnung", "failed": "Fehler"}
SHIPPING_METHOD = "STANDARD"  # wie DraftOrder.shipping - die einzige Versandart des Shops
FRESH_MINUTES = 30


def _rule(key: str, level: str, detail: str) -> dict:
    return {"key": key, "label": RULES[key], "level": level, "detail": detail}


async def _variant(db, items: list[dict]) -> dict:
    problems, warnings = [], []
    for item in items:
        frozen = item.get("printful") or {}
        mapping = await db.shop_printful_variants.find_one({"variant_id": item.get("variant_id")}, {"_id": 0}) or {}
        position = f"Position {item.get('position')}"
        if not frozen.get("variant_id"):
            problems.append(f"{position}: keine Printful-Variante eingefroren")
        elif mapping.get("printful_variant_id") != frozen["variant_id"]:
            problems.append(f"{position}: Printful-Variante passt nicht mehr zu Größe und Farbe")
        elif mapping.get("in_stock") is False:
            problems.append(f"{position}: bei Printful nicht lieferbar")
        elif mapping.get("in_stock") is not True:
            warnings.append(f"{position}: Lieferbarkeit unbekannt")
    if problems:
        return _rule("variant", "error", "; ".join(problems))
    if warnings:
        return _rule("variant", "warn", "; ".join(warnings))
    return _rule("variant", "ok", "Alle Positionen passen und sind lieferbar.")


async def _print_files(db, items: list[dict]) -> dict:
    problems = []
    for item in items:
        position = f"Position {item.get('position')}"
        files = item.get("print_files") or []
        if not files:
            problems.append(f"{position}: keine Druckdatei eingefroren")
            continue
        for frozen in files:
            area = f"{position}, Fläche {frozen.get('placement')}"
            row = await db.shop_print_files.find_one({"id": frozen.get("file_id")}, {"_id": 0})
            if not row:
                problems.append(f"{area}: Datei fehlt")
            elif row.get("sha256") != frozen.get("sha256"):
                problems.append(f"{area}: Prüfsumme weicht ab")
            elif not shop_print_files.file_exists(row):
                problems.append(f"{area}: Datei nicht auf der Platte")
            elif row.get("public_disabled_at") or not shop_print_files.public_url(row):
                problems.append(f"{area}: Datei für Printful nicht abrufbar")
    if problems:
        return _rule("print_files", "error", "; ".join(problems))
    return _rule("print_files", "ok", "Alle Dateien vorhanden, Prüfsummen stimmen.")


async def _personal(db, items: list[dict]) -> dict:
    problems = []
    for item in items:
        position = f"Position {item.get('position')}"
        personal = [row for row in item.get("print_files") or [] if row.get("kind") == "personal"]
        name_files = [row["gamertag_file_id"] for row in personal if row.get("gamertag_file_id")]
        number_files = [row["number_file_id"] for row in personal if row.get("number_file_id")]
        for wanted, files, kind in ((bool(item.get("gamertag")), name_files, "Gamertag"),
                                    (item.get("print_number") is not None, number_files, "Vereinsnummer")):
            if files and not wanted:
                problems.append(f"{position}: {kind}-Datei, aber kein {kind} bestellt")
            for file_id in files:
                row = await db.shop_gamertag_files.find_one({"id": file_id}, {"_id": 0})
                if not row or row.get("file_deleted_at"):
                    problems.append(f"{position}: {kind}-Datei fehlt")
                elif row.get("order_item_id") != item.get("id"):
                    problems.append(f"{position}: {kind}-Datei gehört zu einer anderen Position")
        if (item.get("gamertag") or item.get("print_number") is not None) and not personal \
                and (item.get("print_files") or []):
            problems.append(f"{position}: Personalisierung ohne eigene Druckdatei")
    if problems:
        return _rule("personal", "error", "; ".join(problems))
    return _rule("personal", "ok", "Personalisierung passt zu den Positionen.")


def _address(order: dict) -> dict:
    address = order.get("shipping_address") or {}
    if order.get("anonymized_at") or address.get("anonymized"):
        return _rule("address", "error", "Die Lieferanschrift ist gelöscht (Kontolöschung).")
    try:
        shop_common.shipping_address({key: value for key, value in address.items() if key != "captured_at"})
        shop_config.check_shipping_country(str(address.get("country") or ""))
    except ShopError:
        # Bewusst ohne Wortlaut: die Meldung könnte Teile der Anschrift enthalten.
        return _rule("address", "error", "Die Lieferanschrift ist unvollständig oder liegt nicht in einem Versandland.")
    return _rule("address", "ok", "Vollständig, Versandland passt.")


async def _price(db, order: dict, items: list[dict], provider: FulfillmentProvider | None) -> dict:
    if provider is None:
        return _rule("price", "warn", "Ohne Printful-Zugang nicht geprüft.")
    check = await shop_pricing.assess(db, order, items, provider=provider)
    decision = check.get("decision")
    if decision == "release":
        bears = check.get("club_bears_cents") or 0
        detail = (f"Schätzung {shop_pricing.euro(check.get('estimate_cents'))}, eingefroren "
                  f"{shop_pricing.euro(check.get('frozen_cents'))}")
        return _rule("price", "warn" if bears else "ok",
                     detail + (f"; der Verein trägt {shop_pricing.euro(bears)}." if bears else "."))
    if decision == "hold":
        return _rule("price", "error", f"Teurer als die Toleranz: {shop_pricing.euro(check.get('difference_cents'))} "
                                       f"mehr (Toleranz {shop_pricing.euro(check.get('tolerance_cents'))}).")
    if decision == "retry":
        return _rule("price", "warn", "Printful gerade nicht erreichbar - erneut prüfen.")
    return _rule("price", "error", str(check.get("reason") or "Nicht schätzbar.")[:200])


def _printful_answer(order: dict, items: list[dict], answer: FulfillmentOrder) -> dict:
    problems = []
    if answer.external_id != order.get("printful_external_id"):
        problems.append("andere Kennung")
    if answer.status and answer.status != "draft":
        problems.append(f"Stand „{answer.status}“ statt Entwurf")
    if answer.shipping and answer.shipping != SHIPPING_METHOD:
        problems.append(f"Versandart „{answer.shipping}“ statt {SHIPPING_METHOD}")
    got = list(answer.items)
    if len(got) != len(items):
        problems.append(f"{len(got)} Positionen statt {len(items)}")
    for index, item in enumerate(items):
        position = f"Position {item.get('position')}"
        if index >= len(got):
            break
        line = got[index]
        if line.variant_id.value != (item.get("printful") or {}).get("variant_id"):
            problems.append(f"{position}: andere Variante")
        if line.quantity != item.get("quantity"):
            problems.append(f"{position}: andere Menge")
        if not line.placements:
            problems.append(f"{position}: keine Druckflächen gemeldet - Design nicht bestätigt")
            continue
        sent = {row.get("printful_placement") or row.get("placement") for row in item.get("print_files") or []}
        reported = {_base(place.placement) for place in line.placements}
        missing = sorted(key for key in sent if _base(key) not in reported)
        if missing:
            problems.append(f"{position}: Fläche fehlt ({', '.join(missing)})")
    if problems:
        return _rule("printful_answer", "error", "; ".join(problems))
    return _rule("printful_answer", "ok", "Kennung, Varianten, Mengen, Flächen und Versandart wie gesendet.")


def _base(placement: str) -> str:
    """Printful hängt die Technik teils an die Fläche an (``front_dtf``) - verglichen wird ohne Endung."""
    text = str(placement or "")
    for suffix in ("_dtf", "_dtg", "_embroidery", "_sublimation"):
        if text.endswith(suffix):
            return text[: -len(suffix)]
    return text


def summary(rules: list[dict]) -> str:
    levels = {rule["level"] for rule in rules}
    if "error" in levels:
        return "failed"
    if "warn" in levels:
        return "warning"
    return "passed"


async def run(db, order_id: str, *, provider: FulfillmentProvider | None = None,
              printful_answer: FulfillmentOrder | None = None, actor_id: str | None) -> dict:
    """Alle Regeln prüfen, das Ergebnis an der Bestellung speichern und als Ereignis anhängen. Schreibt nichts bei
    Printful und ändert den Stand der Bestellung nicht."""
    order = await db.shop_orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise LookupError("Bestellung nicht gefunden.")
    items = await db.shop_order_items.find({"order_id": order_id}, {"_id": 0}).sort("position", 1).to_list(50)
    off = (await shop_config.load(db)).get("precheck_off") or {}
    rules = [await _variant(db, items), await _print_files(db, items), await _personal(db, items), _address(order)]
    # Eine abgeschaltete Preisregel fragt Printful gar nicht erst.
    rules.append(await _price(db, order, items, provider) if "price" not in off else _rule("price", "off", ""))
    if printful_answer is not None:
        rules.append(_printful_answer(order, items, printful_answer))
    for rule in rules:
        if rule["key"] in off:
            rule.update(level="off", detail=f"Abgeschaltet: {off[rule['key']].get('reason') or 'ohne Grund'}")
    result = {"at": now_utc().isoformat(), "result": summary(rules), "rules": rules,
              "with_printful_answer": printful_answer is not None}
    await db.shop_orders.update_one({"id": order_id}, {"$set": {"precheck": result}})
    counts = {level: sum(1 for rule in rules if rule["level"] == level) for level in LEVELS}
    await append_event(db, order_id, "order.precheck", actor_id=actor_id,
                       data={"result": result["result"], "counts": counts,
                             "failed": [rule["key"] for rule in rules if rule["level"] == "error"]})
    return result


def passed_recently(order: dict, *, now=None, minutes: int = FRESH_MINUTES) -> bool:
    """Für die Freigabe (#1718): nur ein frisches, vollständig bestandenes Ergebnis zählt."""
    check = order.get("precheck") or {}
    stamp = as_utc(check.get("at"))
    now = now or now_utc()
    return bool(check.get("result") == "passed" and stamp and now - stamp <= timedelta(minutes=minutes))


def view(order: dict) -> dict | None:
    check = order.get("precheck")
    if not isinstance(check, dict):
        return None
    return {**check, "result_label": RESULT_LABELS.get(check.get("result"), check.get("result"))}


def known_rule(rule: Any) -> str:
    if rule not in RULES:
        raise ShopError("Unbekannte Regel der Vorab-Prüfung.")
    return str(rule)


async def set_rule(db, rule: Any, *, off: bool, actor: dict, is_superadmin: bool, reason: Any) -> dict:
    """Eine Regel ab- oder wieder einschalten - nur der Superadmin, immer mit Grund und im Protokoll."""
    key = known_rule(rule)
    if not is_superadmin:
        raise shop_config.ShopForbidden("Regeln der Vorab-Prüfung schaltet nur der Superadmin ab.")
    text = shop_common.clean_reason(reason, required=True)
    current = dict((await shop_config.load(db)).get("precheck_off") or {})
    if off:
        current[key] = {"by": actor["id"], "at": now_utc().isoformat(), "reason": text}
    else:
        current.pop(key, None)
    await shop_config._save(db, {"precheck_off": current}, actor_id=actor["id"])
    await shop_common.record_admin_action(db, "shop.precheck.rule", actor_id=actor["id"], target_id=key,
                                          reason=text, data={"rule": key, "off": bool(off)})
    return current
