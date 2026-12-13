"""Version vergleichen (#1707): eine frühere Fassung des Produktaufbaus gegen die aktuelle.

Abgelegt werden die Fassungen in ``shop_catalog.save_setup`` (jede Änderung am Aufbau oder Stand) und beim Übernehmen
der Preise (``shop_products.accept_prices``) - immer der Stand *davor*. ``compare`` ist rein und nennt, was sich an
Flächen, Ebenen und Motiven, Angebot, Preisen und Stand geändert hat, als kurze deutsche Sätze je Gruppe. Bestellungen
hängen nicht daran: sie frieren ihre Druckdateien und Motiv-Fassungen selbst ein (``shop_orders``).
"""
from __future__ import annotations

from typing import Any

from services import shop_catalog, shop_colors
from services import shop_print_templates as templates
from services.shop_pricing import euro

GROUPS = {"areas": "Flächen", "layers": "Ebenen und Motive", "offer": "Angebot", "prices": "Preise",
          "status": "Stand"}
CAUSES = {"layout": "Aufbau (Schritt 3)", "offer": "Angebot (Schritt 2)", "prices": "Preise übernommen",
          "status": "Stand geändert", "setup": "Printful-Produkt (Schritt 1)"}
MODES = {"layout": "Motiv und Position", "upload": "Fertige Druckdatei als Hintergrund"}
SURFACES = {"garment": "wie die Shirtfarbe", "light": "hell", "dark": "dunkel"}
KINDS = {"motif": "Motiv", "gamertag": "Gamertag", "member_number": "Vereinsnummer", "text": "Fester Text"}
VARIANTS = {"light": "hell", "dark": "dunkel"}
# Ebenenfelder in cm: Name im Satz. Die Reihenfolge ist die der Sätze.
CM_FIELDS = (("width_cm", "Breite"), ("offset_x_cm", "Versatz waagrecht"), ("offset_y_cm", "Versatz senkrecht"),
             ("text_height_cm", "Texthöhe"), ("max_width_cm", "Höchstbreite"), ("min_text_height_cm", "Mindesthöhe"),
             ("outline_cm", "Kontur"))


def _cm(value: Any) -> str:
    if value is None:
        return "Vorgabe"
    number = round(float(value), 2)
    return f"{templates._number(number, 2)} cm"


def _quoted(value: Any) -> str:
    return f"„{value}“" if value not in (None, "") else "–"


def _change(group: str, text: str) -> dict:
    return {"group": group, "text": text}


class _Names:
    """Bezeichnungen für Flächen, Vorgaben, Motive und Farben - alles mit Rückfall auf die Kennung."""

    def __init__(self, product: dict | None, presets: list[dict], motifs: dict[str, str]):
        self.product = product
        self.presets = {item["key"]: item.get("label") or item["key"] for item in presets}
        self.motifs = motifs

    def area(self, key: Any) -> str:
        return templates.placement_label(str(key or ""))

    def preset(self, key: Any) -> str:
        return self.presets.get(key, str(key or "–"))

    def motif(self, key: Any) -> str:
        return _quoted(self.motifs.get(key, key) if key else None)

    def color(self, name: Any) -> str:
        return shop_colors.label(self.product, name)

    def layer(self, index: int, layer: dict) -> str:
        kind = KINDS.get(layer.get("kind"), "Ebene")
        if layer.get("kind") == "motif":
            kind += f" {self.motif((layer.get('motif') or {}).get('key'))}"
        elif layer.get("kind") == "text" and layer.get("text"):
            kind += f" {_quoted(layer.get('text'))}"
        return f"Ebene {index + 1} ({kind})"


def _layer_changes(where: str, index: int, old: dict, new: dict, names: _Names) -> list[str]:
    head = f"{where}, {names.layer(index, new)}"
    if old.get("kind") != new.get("kind"):
        return [f"{where}, Ebene {index + 1}: {KINDS.get(old.get('kind'), 'Ebene')} → "
                f"{KINDS.get(new.get('kind'), 'Ebene')}"]
    out = []
    old_motif, new_motif = old.get("motif") or {}, new.get("motif") or {}
    if old_motif.get("key") != new_motif.get("key"):
        out.append(f"{where}, Ebene {index + 1}: Motiv {names.motif(old_motif.get('key'))} → "
                   f"{names.motif(new_motif.get('key'))}")
    old_by, new_by = old_motif.get("by_color") or {}, new_motif.get("by_color") or {}
    for color in sorted(set(old_by) | set(new_by), key=str.casefold):
        if old_by.get(color) != new_by.get(color):
            out.append(f"{head}: Ausnahme für {names.color(color)} {names.motif(old_by.get(color))} → "
                       f"{names.motif(new_by.get(color))}")
    if old.get("preset") != new.get("preset"):
        out.append(f"{head}: Position „{names.preset(old.get('preset'))}“ → „{names.preset(new.get('preset'))}“")
    for field, label in CM_FIELDS:
        before, after = old.get(field), new.get(field)
        if field.startswith("offset_"):
            before, after = before or 0.0, after or 0.0
        if before != after and not (before is not None and after is not None and abs(before - after) < 0.005):
            out.append(f"{head}: {label} {_cm(before)} → {_cm(after)}")
    for field, label in (("text", "Text"), ("font", "Schrift"), ("ink", "Farbe"), ("outline_ink", "Konturfarbe")):
        if old.get(field) != new.get(field):
            out.append(f"{head}: {label} {_quoted(old.get(field)) if old.get(field) else 'automatisch'} → "
                       f"{_quoted(new.get(field)) if new.get(field) else 'automatisch'}")
    if old.get("variant") != new.get("variant"):
        out.append(f"{head}: Fassung {VARIANTS.get(old.get('variant'), 'automatisch')} → "
                   f"{VARIANTS.get(new.get('variant'), 'automatisch')}")
    return out


def _area_changes(old_rows: list[dict], new_rows: list[dict], names: _Names) -> list[dict]:
    out: list[dict] = []
    old_by = {row.get("key"): row for row in old_rows or []}
    new_by = {row.get("key"): row for row in new_rows or []}
    for key in new_by:
        if key not in old_by:
            layers = new_by[key].get("layers") or []
            out.append(_change("areas", f"Fläche „{names.area(key)}“ neu"
                                        f"{f' mit {len(layers)} Ebene(n)' if layers else ''}"))
    for key in old_by:
        if key not in new_by:
            out.append(_change("areas", f"Fläche „{names.area(key)}“ entfernt"))
    for key in new_by:
        if key not in old_by:
            continue
        old, new = old_by[key], new_by[key]
        where = f"„{names.area(key)}“"
        old_mode, new_mode = old.get("mode") or "layout", new.get("mode") or "layout"
        if old_mode != new_mode:
            out.append(_change("areas", f"{where}: {MODES.get(old_mode, old_mode)} → {MODES.get(new_mode, new_mode)}"))
        old_layers, new_layers = old.get("layers") or [], new.get("layers") or []
        for index in range(max(len(old_layers), len(new_layers))):
            if index >= len(old_layers):
                out.append(_change("layers", f"{where}: {names.layer(index, new_layers[index])} neu"))
            elif index >= len(new_layers):
                out.append(_change("layers", f"{where}: {names.layer(index, old_layers[index])} entfernt"))
            else:
                out += [_change("layers", text)
                        for text in _layer_changes(where, index, old_layers[index], new_layers[index], names)]
    return out


def _offer_changes(old: dict, new: dict, names: _Names) -> list[dict]:
    out = []
    if old.get("printful_product_id") != new.get("printful_product_id"):
        out.append(_change("offer", f"Printful-Produkt {old.get('printful_product_id') or '–'} → "
                                    f"{new.get('printful_product_id') or '–'}"))
    if old.get("technique") != new.get("technique"):
        out.append(_change("offer", f"Technik {templates.technique_label(old.get('technique')) or '–'} → "
                                    f"{templates.technique_label(new.get('technique')) or '–'}"))
    old_offer, new_offer = old.get("offer") or {}, new.get("offer") or {}
    for field, label, show in (("colors", "Farbe", names.color), ("sizes", "Größe", shop_colors.size_label)):
        before, after = list(old_offer.get(field) or []), list(new_offer.get(field) or [])
        added = [item for item in after if item not in before]
        removed = [item for item in before if item not in after]
        if added:
            out.append(_change("offer", f"{label} neu: {', '.join(show(item) for item in added)}"))
        if removed:
            out.append(_change("offer", f"{label} nicht mehr angeboten: {', '.join(show(item) for item in removed)}"))
    if old.get("included_placement") != new.get("included_placement"):
        out.append(_change("areas", "Fläche im Grundpreis "
                                    f"{_quoted(names.area(old['included_placement'])) if old.get('included_placement') else '–'}"
                                    f" → {_quoted(names.area(new['included_placement'])) if new.get('included_placement') else '–'}"))
    old_surface, new_surface = old.get("print_surface") or "garment", new.get("print_surface") or "garment"
    if old_surface != new_surface:
        out.append(_change("areas", f"Untergrund gilt als {SURFACES.get(old_surface)} → {SURFACES.get(new_surface)}"))
    return out


def _price_changes(old: list[dict], new: list[dict], product: dict | None) -> list[dict]:
    def label(row: dict) -> str:
        return shop_colors.variant_label(product, row)

    def money(cents: Any) -> str:
        return euro(cents) if isinstance(cents, int) else "kein Preis"

    before = {row.get("label"): row for row in old or []}
    after = {row.get("label"): row for row in new or []}
    out = []
    for key, row in after.items():
        if key in before and before[key].get("price_cents") != row.get("price_cents"):
            out.append(_change("prices", f"{label(row)}: {money(before[key].get('price_cents'))} → "
                                         f"{money(row.get('price_cents'))}"))
        elif key not in before:
            out.append(_change("prices", f"{label(row)} neu: {money(row.get('price_cents'))}"))
    for key, row in before.items():
        if key not in after:
            out.append(_change("prices", f"{label(row)} nicht mehr angeboten (war {money(row.get('price_cents'))})"))
    return out


def compare(before: dict, after: dict, *, product: dict | None = None, presets: list[dict] | None = None,
            motifs: dict[str, str] | None = None) -> list[dict]:
    """Was sich von ``before`` zu ``after`` geändert hat (beides Fassungen aus ``shop_catalog.version_snapshot``):
    je Änderung Gruppe (``GROUPS``) und Satz. Gleiche Fassungen ergeben eine leere Liste."""
    names = _Names(product, presets or [], motifs or {})
    old, new = before.get("setup") or {}, after.get("setup") or {}
    out = _area_changes(old.get("placements") or [], new.get("placements") or [], names)
    out += _offer_changes(old, new, names)
    out += _price_changes(before.get("prices") or [], after.get("prices") or [], product)
    if old.get("status") != new.get("status"):
        out.append(_change("status", f"{shop_catalog.STATUS_LABELS.get(old.get('status'), '–')} → "
                                     f"{shop_catalog.STATUS_LABELS.get(new.get('status'), '–')}"))
    order = list(GROUPS)
    return sorted(out, key=lambda item: order.index(item["group"]))


async def _motif_titles(db) -> dict[str, str]:
    rows = await db.shop_design_profiles.find({}, {"_id": 0, "design_key": 1, "title": 1}).to_list(500)
    return {row["design_key"]: row.get("title") or row["design_key"] for row in rows}


async def versions_view(db, product_id: str, *, against: str | None = None) -> dict:
    """Frühere Fassungen eines Produkts und der Vergleich einer davon (Vorgabe: die letzte) mit der aktuellen."""
    product = await shop_catalog.get_product(db, product_id)
    if not product:
        raise LookupError("Produkt nicht gefunden.")
    versions = await shop_catalog.product_versions(db, product_id)
    listed = [{"id": row["id"], "version": row.get("version"), "replaced_at": row.get("replaced_at"),
               "cause": row.get("cause"), "cause_label": CAUSES.get(row.get("cause"), "Änderung")}
              for row in versions]
    current = await shop_catalog.version_snapshot(db, product)
    out = {"current": {"version": product.get("version", 1), "updated_at": product.get("updated_at")},
           "versions": listed, "groups": GROUPS, "against": None, "changes": []}
    if not versions:
        return out
    chosen = next((row for row in versions if row["id"] == against), None) if against else versions[0]
    if chosen is None:
        raise LookupError("Diese Fassung gibt es nicht (mehr).")
    presets = (await templates.load_presets(db))["presets"]
    out["against"] = chosen["id"]
    out["changes"] = compare(chosen, current, product=product, presets=presets, motifs=await _motif_titles(db))
    return out
