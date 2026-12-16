from services import sponsor_images

# Stufen und wo ein Sponsor erscheint - eine Quelle für Sponsorenseite, Startseite, Fußzeile, TV, Event-Seiten, PDFs, Mails und
# den Sponsoring-Bericht (#2723). Ein Haken, der am Sponsor fehlt (``None``, etwa bei einem frisch aus Dolibarr angelegten
# Sponsor), gilt nach der Vorgabe seiner Stufe. ``show_on_stream`` (#2783) steuert das Stream-System des Vereins (Twitch/YouTube)
# und ist in keiner Stufe vorbelegt: neue Sponsoren starten ohne, bestehende haben bei der Migration ihren TV-Haken übernommen.
TIER_ORDER = {"main": 0, "platinum": 1, "gold": 2, "silver": 3, "bronze": 4}
LEGACY_TIER_MAP = {"supporter": "bronze", "partner": "bronze"}
PLACEMENT_FIELDS = ("show_on_home", "show_on_footer", "show_on_events", "show_on_tv", "show_on_pdf", "show_in_emails", "show_on_stream")
TIER_PLACEMENT_DEFAULTS = {
    "main": {"show_on_home": True, "show_on_footer": True, "show_on_events": False, "show_on_tv": True, "show_on_pdf": True, "show_in_emails": True, "show_on_stream": False},
    "platinum": {"show_on_home": False, "show_on_footer": True, "show_on_events": False, "show_on_tv": True, "show_on_pdf": False, "show_in_emails": False, "show_on_stream": False},
    "gold": {"show_on_home": False, "show_on_footer": True, "show_on_events": False, "show_on_tv": False, "show_on_pdf": False, "show_in_emails": False, "show_on_stream": False},
    "silver": {"show_on_home": False, "show_on_footer": True, "show_on_events": False, "show_on_tv": False, "show_on_pdf": False, "show_in_emails": False, "show_on_stream": False},
    "bronze": {"show_on_home": False, "show_on_footer": False, "show_on_events": False, "show_on_tv": False, "show_on_pdf": False, "show_in_emails": False, "show_on_stream": False},
}


def normalize_tier(tier: str | None) -> str:
    """Alte Stufen auf die fünf heutigen, ohne Stufe Bronze."""
    if not tier:
        return "bronze"
    return LEGACY_TIER_MAP.get(tier, tier if tier in TIER_ORDER else "bronze")


def effective_placements(sponsor: dict) -> dict[str, bool]:
    """Wo der Sponsor erscheint: gesetzte Haken, für fehlende die Vorgabe seiner Stufe."""
    defaults = TIER_PLACEMENT_DEFAULTS[normalize_tier(sponsor.get("tier"))]
    return {field: bool(defaults[field] if sponsor.get(field) is None else sponsor.get(field)) for field in PLACEMENT_FIELDS}


def shows(sponsor: dict, field: str) -> bool:
    return effective_placements(sponsor)[field]


def tier_sort_key(sponsor: dict) -> tuple:
    """Reihenfolge wie auf Website und PDFs: Stufe, Reihenfolge, Name."""
    return TIER_ORDER.get(normalize_tier(sponsor.get("tier")), 99), sponsor.get("order_index") or 0, sponsor.get("name") or ""


def contract_running(sponsor: dict, today: str) -> bool:
    """Läuft der Vertrag am Tag ``today`` (ISO, Wiener Tag)? Ohne Beginn oder Ende gilt die Seite als offen."""
    start = str(sponsor.get("contract_start") or "").strip()[:10]
    end = str(sponsor.get("contract_end") or "").strip()[:10]
    return not ((start and start > today) or (end and end < today))


def sponsor_public_key(sponsor: dict) -> str:
    logo = str(sponsor_images.pick(sponsor, "logo")[0] or "").strip().lower()
    if logo:
        return f"logo:{logo}"
    sid = str(sponsor.get("id") or "").strip().lower()
    if sid:
        return f"id:{sid}"
    return f"name:{str(sponsor.get('name') or '').strip().lower()}|link:{str(sponsor.get('link') or '').strip().lower()}"


# Was nie öffentlich wird (#405): Ansprechpartner, Kontaktdaten, Notizen, Dolibarr-Verweise, Laufzeit im
# Detail - öffentlich ist nur, seit wann (und bis wann) eine Firma dabei ist.
PRIVATE_SPONSOR_FIELDS = frozenset({
    "contact_name", "contact_email", "contact_phone", "internal_notes", "dolibarr_id", "dolibarr_seen_at",
    "dolibarr_gone_at", "contract_start", "contract_end", "contract_status", "created_at", "updated_at",
    # Weiße Logo-Fassung (#1321) ist zurückgenommen: alte Felder in der Datenbank gehen nicht mehr hinaus.
    "logo_mono_url", "logo_transparent",
})
LEGACY_LOGO_FIELDS = ("logo_mono_url", "logo_transparent")


def drop_legacy_logo_fields(doc: dict) -> dict:
    """Alte Felder der weißen Logo-Fassung (#1321) aus einer Antwort nehmen."""
    for key in LEGACY_LOGO_FIELDS:
        doc.pop(key, None)
    return doc


def public_sponsor_view(sponsor: dict) -> dict:
    """Öffentliche Sicht: Logo und Banner sind die für dunklen Hintergrund (#880) - die Rohdaten aus Dolibarr bleiben intern."""
    view = {key: value for key, value in sponsor_images.apply(sponsor, "dark").items() if key not in PRIVATE_SPONSOR_FIELDS}
    start = str(sponsor.get("contract_start") or "")[:4]
    end = str(sponsor.get("contract_end") or "")[:4]
    view["since_year"] = int(start) if start.isdigit() else None
    view["until_year"] = int(end) if end.isdigit() else None
    return view


def dedupe_public_sponsors(sponsors: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out: list[dict] = []
    for sponsor in sponsors:
        key = sponsor_public_key(sponsor)
        if key in seen:
            continue
        seen.add(key)
        out.append(public_sponsor_view(sponsor))
    return out
