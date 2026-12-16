"""Sponsoring-Bericht und Verlängerungsangebot je Sponsor (#2723).

Ein PDF je Sponsor, das der Vorstand selbst verschickt (kein Mailversand aus der Website):

- **Eckdaten:** Stufe, Laufzeit (aus Dolibarr ``laufzeit_von/bis``, #2694), Betrag aus der Dolibarr-Leistung der Stufe
  (``SPO-BRONZE`` …, eigener Betrag möglich) und die Ansprechperson.
- **Leistungsnachweis:** was die Website selbst weiß, im Zeitraum des Berichts und nur bis heute - Events, deren Seite
  das Logo zeigt (dieselbe Regel wie ``event_routes._attach_event_sponsors``), Turniere, deren PDFs das Logo tragen,
  „präsentiert von“ je Runde (``round_sponsors``), die Plätze auf Website, App, Mails, PDFs und TV nach den heutigen Haken
  des Sponsors (als Eigenschaft, nicht gezählt - ob die TV-Ansicht lief oder ein PDF gedruckt wurde, hält niemand fest). Gezählte Aufrufe gibt es nicht (Reichweite folgt in #1955) - wo die Website nichts weiß,
  steht nichts. Dazu eigene Ergänzungen je Sponsor (``sponsor_report_items``: Tag, optional Event, Text).
- **Vereinszahlen:** dieselben wie unter „Sponsor werden“ (``sponsoring_routes.counted_numbers``) und eigene Zahlen.
- **Angebot:** nächste Laufzeit (Ende + 1 Tag bis Ende + 1 Jahr), Paket und Preis aus der Dolibarr-Leistung, auf Wunsch
  die nächsthöhere Stufe, ein persönlicher Text. Die Leistungen je Stufe sind die von „Sponsor werden“ - eine Quelle.

Je Sponsor steht ein Entwurf in ``sponsor_reports`` (Zeitraum, Auswahl, Texte, Beträge), damit der Bericht später
genauso wieder entsteht. Die Preise der Leistungen liest die Website höchstens stündlich und hält den letzten Stand in
``dolibarr_public`` (``sponsor_prices``) - ist Dolibarr aus oder weg, gilt der letzte Stand bzw. der eigene Betrag.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from models import now_utc
from services import sponsor_images, sponsor_report_reach, sponsor_utils
from services.date_text import as_utc, format_official_date, vienna_day

REPORTS = "sponsor_reports"
ITEMS = "sponsor_report_items"
PRICES_COLLECTION = "dolibarr_public"
PRICES_ID = "sponsor_prices"
PRICES_MAX_AGE = timedelta(hours=1)
PRICES_ERROR_PAUSE = timedelta(minutes=10)

TIER_LABELS = {"main": "Hauptsponsor", "platinum": "Platin", "gold": "Gold", "silver": "Silber", "bronze": "Bronze"}
# Von unten nach oben: „beinhaltet alle Leistungen aus …“ und die nächsthöhere Stufe als Vorschlag.
TIER_ASC = ("bronze", "silver", "gold", "platinum", "main")
# Die Leistungen in Dolibarr je Stufe; der Hauptsponsor wird einzeln vereinbart.
TIER_PRODUCTS = {"bronze": "SPO-BRONZE", "silver": "SPO-SILBER", "gold": "SPO-GOLD", "platinum": "SPO-PLATIN", "main": "SPO-INDIVIDUELL"}
PRODUCT_PREFIX = "SPO-"

ITEM_TEXT_MAX = 300
PERSONAL_TEXT_MAX = 2000
NUMBERS_MAX = 6
EXCLUDED_MAX = 1000
AMOUNT_MAX = 1_000_000
# Wie viele Sponsoren der Fuß eines Turnier-PDFs (hochkant) und eine Mail zeigen - wer dahinter steht, erscheint dort nicht.
PDF_FOOTER_SLOTS = 6
MAIL_SLOTS = 3
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})


# ---------------------------------------------------------------- Tage, Beträge, Texte

def now_moment() -> datetime:
    """Jetzt (UTC) - eigene Funktion, damit Tests die Uhr stellen können."""
    return now_utc()


def today() -> date:
    """Der heutige Wiener Tag."""
    return vienna_day(now_moment()) or datetime.now(timezone.utc).date()


# Was als Event bzw. Turnier zählt - für den Leistungsnachweis und die Vereinszahlen von „Sponsor werden“ gleich (Review
# #2723): nur öffentliche Events (eine Seite nur für Mitglieder sieht kein Kunde des Sponsors, und die Vereinszahlen stehen
# öffentlich), öffentliche Turniere ohne Liga-Staffeln (docs/LIGA.md, Abschnitt 7), nie Entwürfe oder Abgesagtes - und erst,
# wenn es begonnen hat.
COUNTED_EVENTS = {"status": {"$nin": ["draft", "cancelled"]}, "visibility": {"$in": [None, "public"]}}
COUNTED_TOURNAMENTS = {"status": {"$nin": ["draft", "cancelled"]}, "is_public": {"$ne": False}, "league_context": None}


def started(value, now: datetime) -> bool:
    """Hat es begonnen? Verglichen als Zeitpunkt - ein Text mit Wiener Zone („…T11:30+01:00“) sortiert anders als UTC."""
    moment = as_utc(value)
    return bool(moment) and moment <= now


def parse_day(value) -> date | None:
    """Ein Tag „JJJJ-MM-TT“ (auch mit Uhrzeit dahinter) - ``None`` ohne gültigen Wert."""
    text = str(value or "").strip()
    if not text:
        return None
    if _DAY.match(text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None
    return vienna_day(text)


def day_text(value) -> str:
    """Amtlich „23.05.2026“ - auf PDFs erlaubt (docs/entwicklung/design-system.md)."""
    day = parse_day(value)
    return format_official_date(day.isoformat()) if day else ""


def range_text(start, end) -> str:
    first, last = day_text(start), day_text(end)
    if first and last:
        return f"{first} – {last}"
    if first:
        return f"ab {first}"
    if last:
        return f"bis {last}"
    return ""


def euro(amount) -> str:
    """„1.000 €“, „350,50 €“ - leer ohne Betrag."""
    if amount is None:
        return ""
    cents = round(float(amount) * 100)
    whole, rest = divmod(cents, 100)
    text = f"{whole:,}".replace(",", ".")
    return f"{text} €" if rest == 0 else f"{text},{rest:02d} €"


def number_text(value: int) -> str:
    return f"{int(value):,}".replace(",", ".")


def _as_amount(value) -> float | None:
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return round(number, 2) if 0 < number <= AMOUNT_MAX else None


def tier_of(sponsor: dict) -> str:
    tier = str(sponsor.get("tier") or "").strip()
    return tier if tier in TIER_LABELS else "bronze"


def filename(sponsor_name: str, year: int) -> str:
    """``Sponsoring-<Sponsor>-<Jahr>.pdf`` - Umlaute ausgeschrieben, sonst nur Buchstaben, Ziffern und Bindestriche."""
    plain = str(sponsor_name or "").translate(_UMLAUTS)
    safe = re.sub(r"[^A-Za-z0-9]+", "-", plain).strip("-")[:80] or "Sponsor"
    return f"Sponsoring-{safe}-{year}.pdf"


# ---------------------------------------------------------------- Vorgaben

def sponsor_since(sponsor: dict) -> date | None:
    """Ab wann es den Sponsor gibt: der Beginn der Laufzeit, sonst der Tag, an dem er auf der Website angelegt wurde. Davor
    kann kein Logo zu sehen gewesen sein - der Bericht zählt frühestens ab hier (Review #2723)."""
    return parse_day(sponsor.get("contract_start")) or vienna_day(sponsor.get("created_at"))


def default_period(sponsor: dict, now: date) -> tuple[date, date]:
    """Zeitraum des Berichts: die Laufzeit des Sponsors, ohne Ende bis heute. Ohne Laufzeit-Beginn ab dem Tag, an dem der
    Sponsor angelegt wurde; weiß die Website auch das nicht (alte Einträge), das letzte Jahr."""
    since, end = sponsor_since(sponsor), parse_day(sponsor.get("contract_end")) or now
    start = since if since and since <= end else _one_year_before(end)
    return start, end


def effective_period(sponsor: dict, draft: dict, now: date) -> tuple[date, date]:
    """Der Zeitraum, der wirklich zählt: der gewählte (sonst die Vorgabe), aber nie vor dem Sponsor selbst."""
    default_start, default_end = default_period(sponsor, now)
    start = parse_day(draft.get("period_start")) or default_start
    end = parse_day(draft.get("period_end")) or default_end
    since = sponsor_since(sponsor)
    if since and start < since <= end:
        start = since
    return start, end


def _one_year_before(end: date) -> date:
    try:
        return end.replace(year=end.year - 1) + timedelta(days=1)
    except ValueError:  # 29. Februar
        return date(end.year - 1, 3, 1)


def _one_year_after(end: date) -> date:
    try:
        return end.replace(year=end.year + 1)
    except ValueError:  # 29. Februar
        return date(end.year + 1, 2, 28)


def next_term(sponsor: dict) -> tuple[date | None, date | None]:
    """Die nächste Laufzeit: der Tag nach dem Ende bis ein Jahr nach dem Ende. Ohne Ende bleibt sie offen."""
    end = parse_day(sponsor.get("contract_end"))
    if not end:
        return None, None
    return end + timedelta(days=1), _one_year_after(end)


def default_draft(sponsor: dict, offer: dict, now: date) -> dict:
    start, end = default_period(sponsor, now)
    offer_start, offer_end = next_term(sponsor)
    return {
        "period_start": start.isoformat(), "period_end": end.isoformat(), "excluded": [],
        "auto_numbers": list(offer.get("auto_numbers") or []) or ["members", "discord", "events_year", "tournaments_year"],
        "numbers": [dict(row) for row in offer.get("numbers") or []][:NUMBERS_MAX],
        "current_amount": None, "offer_tier": tier_of(sponsor), "offer_amount": None,
        "offer_start": offer_start.isoformat() if offer_start else None, "offer_end": offer_end.isoformat() if offer_end else None,
        "upgrade": True, "upgrade_amount": None, "personal_text": "", "info_only": False,
    }


def clean_draft(body: dict, auto_keys) -> dict:
    """Was gespeichert wird: Tage als „JJJJ-MM-TT“ oder ``None``, Auswahl als Kennungen, Beträge über 0, Texte gekürzt."""
    def day(key):
        parsed = parse_day(body.get(key))
        return parsed.isoformat() if parsed else None

    numbers = []
    for row in body.get("numbers") or []:
        value, label = str((row or {}).get("value") or "").strip()[:12], str((row or {}).get("label") or "").strip()[:40]
        if value and label:
            numbers.append({"value": value, "label": label})
    excluded = []
    for key in body.get("excluded") or []:
        text = str(key or "").strip()[:160]
        if text and text not in excluded:
            excluded.append(text)
    tier = str(body.get("offer_tier") or "").strip()
    return {
        "period_start": day("period_start"), "period_end": day("period_end"), "excluded": excluded[:EXCLUDED_MAX],
        "auto_numbers": [key for key in auto_keys if key in set(body.get("auto_numbers") or [])],
        "numbers": numbers[:NUMBERS_MAX],
        "current_amount": _as_amount(body.get("current_amount")),
        "offer_tier": tier if tier in TIER_LABELS else None,
        "offer_amount": _as_amount(body.get("offer_amount")),
        "offer_start": day("offer_start"), "offer_end": day("offer_end"),
        "upgrade": body.get("upgrade") is not False,
        "upgrade_amount": _as_amount(body.get("upgrade_amount")),
        "personal_text": str(body.get("personal_text") or "").strip()[:PERSONAL_TEXT_MAX],
        # Nur Auskunft (#3122): ohne Betrag, Paket und Angebot - etwa als Zwischenbericht mitten in der Laufzeit.
        "info_only": body.get("info_only") is True,
    }


def period_problem(draft: dict) -> str | None:
    if draft.get("period_start") and draft.get("period_end") and draft["period_start"] > draft["period_end"]:
        return "Der Zeitraum des Berichts endet vor seinem Beginn."
    if draft.get("offer_start") and draft.get("offer_end") and draft["offer_start"] > draft["offer_end"]:
        return "Die nächste Laufzeit endet vor ihrem Beginn."
    return None


# ---------------------------------------------------------------- Leistungen je Stufe (Quelle: „Sponsor werden“)

def benefits_for(benefits: list[dict], tier: str) -> dict:
    """Die Leistungen einer Stufe wie in der Paketbeschreibung: „beinhaltet alle Leistungen aus Bronze & Silber“, darunter
    nur, was dazukommt, nach Bereich gruppiert. Eine tiefere Stufe zählt nur mit, wenn wirklich alle ihre Leistungen dabei
    sind - sonst stehen alle Leistungen einzeln da."""
    own = [row for row in benefits if tier in (row.get("tiers") or [])]
    position = TIER_ASC.index(tier) if tier in TIER_ASC else 0
    included: list[str] = []
    covered: set[int] = set()
    own_ids = {id(row) for row in own}
    for lower in reversed(TIER_ASC[:position]):
        rows = [row for row in benefits if lower in (row.get("tiers") or [])]
        if not rows:
            continue
        if not all(id(row) in own_ids for row in rows):
            break
        included.insert(0, lower)
        covered.update(id(row) for row in rows)
    groups: list[dict] = []
    for row in own:
        if id(row) in covered:
            continue
        name = str(row.get("group") or "").strip()
        bucket = next((entry for entry in groups if entry["group"] == name), None)
        if bucket is None:
            bucket = {"group": name, "items": []}
            groups.append(bucket)
        bucket["items"].append(str(row.get("label") or "").strip())
    return {"includes": [TIER_LABELS[key] for key in included], "groups": groups, "count": len(own)}


def includes_text(labels: list[str]) -> str:
    if not labels:
        return ""
    joined = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " & " + labels[-1]
    return f"beinhaltet alle Leistungen aus {joined}"


def upgrade_tier(tier: str, benefits: list[dict], prices: dict) -> str | None:
    """Die nächsthöhere Stufe, die etwas zu bieten hat: Leistungen unter „Sponsor werden“ oder einen Preis aus Dolibarr."""
    if tier not in TIER_ASC:
        return None
    for higher in TIER_ASC[TIER_ASC.index(tier) + 1:]:
        if any(higher in (row.get("tiers") or []) for row in benefits) or (prices.get(higher) or {}).get("amount"):
            return higher
    return None


# ---------------------------------------------------------------- Preise aus Dolibarr

def _price_rows(products: list[dict]) -> dict:
    """Die Leistungen ``SPO-…`` je Stufe: Bruttopreis (``price_ttc``, sonst ``price``) und Steuersatz. Nicht mehr
    verkaufte Leistungen (``status`` 0) zählen nicht."""
    by_ref = {}
    for row in products or []:
        if not isinstance(row, dict):
            continue
        ref = str(row.get("ref") or "").strip().upper()
        if not ref.startswith(PRODUCT_PREFIX) or str(row.get("status", "1")).strip() == "0":
            continue
        amount = _as_amount(row.get("price_ttc")) or _as_amount(row.get("price"))
        try:
            vat = float(str(row.get("tva_tx") or 0).strip() or 0)
        except ValueError:
            vat = 0.0
        by_ref[ref] = {"ref": ref, "label": str(row.get("label") or "").strip(), "amount": amount, "vat": round(vat, 2)}
    return {tier: by_ref[ref] for tier, ref in TIER_PRODUCTS.items() if ref in by_ref}


async def prices(db, *, force: bool = False) -> dict:
    """Preise der Stufen aus Dolibarr - höchstens stündlich gelesen, sonst der letzte Stand. Ein Fehler lässt den Stand stehen,
    danach fragt die Website zehn Minuten nicht nach; ``force`` (Knopf „Preise neu lesen“) fragt immer."""
    from services.dolibarr_client import DolibarrClient, DolibarrError, load_settings

    state = await db[PRICES_COLLECTION].find_one({"id": PRICES_ID}, {"_id": 0}) or {}
    settings = await load_settings(db)
    connected = settings.get("mode") != "off"
    fetched, failed = _parse_moment(state.get("fetched_at")), _parse_moment(state.get("error_at"))
    # Nach einem Fehler eine Pause: sonst wartete jeder Abruf und jede Vorschau erneut auf die Zeitüberschreitung.
    paused = bool(state.get("error") and failed and now_utc() - failed < PRICES_ERROR_PAUSE)
    if connected and (force or (not paused and (not fetched or now_utc() - fetched > PRICES_MAX_AGE))):
        stamp = now_utc().isoformat()
        try:
            products = await DolibarrClient(settings).services(limit=200)
        except DolibarrError as exc:
            state = {**state, "error": exc.kind, "error_at": stamp}
            await db[PRICES_COLLECTION].update_one({"id": PRICES_ID}, {"$set": {"error": exc.kind, "error_at": stamp},
                                                                      "$setOnInsert": {"id": PRICES_ID}}, upsert=True)
        else:
            state = {"id": PRICES_ID, "by_tier": _price_rows(products), "fetched_at": stamp}
            await db[PRICES_COLLECTION].update_one({"id": PRICES_ID}, {"$set": state, "$unset": {"error": "", "error_at": ""}}, upsert=True)
    return {"connected": connected, "fetched_at": state.get("fetched_at"), "error": state.get("error"),
            "by_tier": state.get("by_tier") or {}}


def _parse_moment(value) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- Leistungsnachweis

def _in_range(day: date | None, start: date, end: date) -> bool:
    return bool(day) and start <= day <= end


def _shows_at_event(sponsor: dict, event: dict) -> bool:
    """Dieselbe Regel wie die Event-Seite (``event_routes._attach_event_sponsors``)."""
    if event.get("owned_by_club") is False or event.get("show_sponsors") is False:
        return False
    if sponsor.get("is_active") is False or not sponsor_utils.shows(sponsor, "show_on_events"):
        return False
    chosen = [sid for sid in event.get("sponsor_ids") or [] if sid]
    if chosen:
        return sponsor.get("id") in chosen
    own = sponsor.get("event_ids") or []
    return not own or event.get("id") in own


def _mail_flag(row: dict) -> bool:
    """Wie ``email_service._email_sponsor_block``: Haken „E-Mails“ (ohne gesetzten Haken die Vorgabe der Stufe) und ein Logo."""
    return sponsor_utils.shows(row, "show_in_emails") and bool(sponsor_images.pick(row, "logo", "light")[0])


async def _rank(db, sponsor: dict, query: dict, order, keep=None) -> int | None:
    """Platz des Sponsors in einer Liste, wie PDF-Fuß und Mail sie ziehen - ``None``, wenn er nicht darin steht."""
    rows = [row for row in await db.sponsors.find(query, {"_id": 0}).to_list(500) if keep is None or keep(row)]
    rows.sort(key=order)
    ids = [row.get("id") for row in rows]
    return ids.index(sponsor.get("id")) if sponsor.get("id") in ids else None


async def placements(db, sponsor: dict, now: date) -> list[dict]:
    """Wo das Logo nach den heutigen Haken steht - als Eigenschaft, nicht gezählt. Fehlt ein Haken (etwa bei einem Sponsor,
    den der Dolibarr-Abgleich angelegt hat), gilt wie auf Website und TV die Vorgabe der Stufe (``sponsor_utils``)."""
    from services import tv_display

    if sponsor.get("is_active") is False:
        return []
    flags = sponsor_utils.effective_placements(sponsor)
    # Startseite, Fußzeile, Event-Seiten und TV zeigen einen Sponsor nur mit Logo; Sponsorenseite und PDFs dann den Namen.
    on_screen = has_logo(sponsor)
    mark = "Logo" if on_screen else "Namen"
    lines = [{"key": "web:sponsors", "group": "web",
              "text": f"Sponsorenseite der Website mit {mark}" + (" und Link" if sponsor.get("link") else "") + " und in der LionsAPP unter „Sponsoren“"}]
    if flags["show_on_home"] and on_screen:
        lines.append({"key": "web:home", "group": "web", "text": "Logo auf der Startseite der Website"})
    if flags["show_on_footer"] and on_screen:
        lines.append({"key": "web:footer", "group": "web", "text": "Logo in der Fußzeile jeder Seite der Website"})
    if _mail_flag(sponsor):
        # Wie ``email_service._email_sponsor_block``: laufende Verträge nach Stufe, Reihenfolge und Name (#2929). Der Sponsor
        # selbst zählt auch nach seinem Ende mit - der Bericht schaut auf seine Laufzeit zurück.
        rank = await _rank(db, sponsor, {"is_active": {"$ne": False}}, sponsor_utils.tier_sort_key,
                           lambda row: _mail_flag(row) and (row.get("id") == sponsor.get("id") or _contract_running(row, now)))
        if rank is not None and rank < MAIL_SLOTS:
            lines.append({"key": "web:emails", "group": "web", "text": "Logo in den E-Mails des Vereins (Block „Unterstützt von“)"})
    if flags["show_on_pdf"]:
        # Wie ``export_routes._pdf_sponsors``: laufende Verträge nach Stufe, Reihenfolge und Name. Der Sponsor selbst zählt auch
        # nach seinem Ende mit - der Bericht schaut auf seine Laufzeit zurück.
        rank = await _rank(db, sponsor, {"is_active": {"$ne": False}, "show_on_pdf": {"$ne": False}}, sponsor_utils.tier_sort_key,
                           lambda row: sponsor_utils.shows(row, "show_on_pdf") and (row.get("id") == sponsor.get("id") or _contract_running(row, now)))
        if rank is not None and rank < PDF_FOOTER_SLOTS:
            word = "Logo" if sponsor_images.pick(sponsor, "logo", "light")[0] else "Name"
            lines.append({"key": "pdf", "group": "pdf",
                          "text": f"{word} im Fuß der Turnier-PDFs: Teilnehmer- und Check-in-Listen, Spielpläne, Ranglisten, Urkunden und Aushänge"})
    if flags["show_on_tv"] and on_screen:
        tv = tv_display.merge(await db.settings.find_one({"id": tv_display.SETTINGS_ID}, {"_id": 0}) or {})
        if tv.get("sponsor_moment"):
            lines.append({"key": "tv:moment", "group": "tv", "text": "Logo im Sponsor-Moment auf TV und Beamer, wenn bei Turnieren und Events die TV-Ansicht läuft"})
        if tv.get("sponsor_ticker"):
            lines.append({"key": "tv:ticker", "group": "tv", "text": "Logo im Laufband der TV-Ansicht"})
    return lines


def has_logo(sponsor: dict) -> bool:
    """Hat der Sponsor ein Logo für Website, App und TV (dunkler Grund, sonst helle Fassung oder Upload)?"""
    return bool(sponsor_images.pick(sponsor, "logo", "dark")[0])


def _contract_running(sponsor: dict, now: date) -> bool:
    start, end = parse_day(sponsor.get("contract_start")), parse_day(sponsor.get("contract_end"))
    return not ((start and start > now) or (end and end < now))


async def proof(db, sponsor: dict, start: date, end: date, now: date) -> dict:
    """Was im Zeitraum war - nur bis heute, nichts Geplantes. Jede Zeile trägt eine Kennung (``key``) zum Abwählen."""
    from services import tv_display

    until = min(end, now)
    moment = now_moment()
    on_screen = has_logo(sponsor)
    events = []
    async for row in db.events.find(COUNTED_EVENTS, {"_id": 0, "id": 1, "name": 1, "start_date": 1, "end_date": 1, "owned_by_club": 1,
                                                     "show_sponsors": 1, "sponsor_ids": 1}):
        day = vienna_day(row.get("start_date"))
        # Die Event-Seite zeigt Sponsoren nur mit Logo.
        if on_screen and _in_range(day, start, until) and started(row.get("start_date"), moment) and _shows_at_event(sponsor, row):
            events.append({"key": f"event:{row['id']}", "id": row["id"], "name": str(row.get("name") or "Event").strip(), "day": day.isoformat()})
    events.sort(key=lambda row: (row["day"], row["name"]))

    places = await placements(db, sponsor, now)
    on_pdf = any(row["key"] == "pdf" for row in places)
    tournaments = []
    if on_pdf:
        # Turniere zählen hier über ihre PDFs; die Bildzeit am TV steht seit #1955 unter „reach“. Wie die Vereinszahlen
        # (``COUNTED_TOURNAMENTS``): öffentliche Turniere ohne Liga-Staffeln, die begonnen haben.
        async for row in db.tournaments.find(COUNTED_TOURNAMENTS, {"_id": 0, "id": 1, "title": 1, "start_date": 1, "created_at": 1}):
            when = row.get("start_date") or row.get("created_at")
            day = vienna_day(when)
            if _in_range(day, start, until) and started(when, moment):
                tournaments.append({"key": f"tournament:{row['id']}", "id": row["id"], "name": str(row.get("title") or "Turnier").strip(), "day": day.isoformat()})
        tournaments.sort(key=lambda row: (row["day"], row["name"]))

    rounds = []
    tv = tv_display.merge(await db.settings.find_one({"id": tv_display.SETTINGS_ID}, {"_id": 0}) or {})
    if tv.get("sponsor_presented") and sponsor.get("id") and on_screen:
        async for row in db.tournaments.find({"round_sponsors.sponsor_id": sponsor["id"], "status": {"$nin": ["draft", "cancelled"]}},
                                             {"_id": 0, "id": 1, "title": 1, "start_date": 1, "created_at": 1, "league_context": 1, "round_sponsors": 1}):
            when = row.get("start_date") or row.get("created_at")
            day = vienna_day(when)
            numbers = sorted({int(item.get("round") or 0) for item in row.get("round_sponsors") or []
                              if isinstance(item, dict) and item.get("sponsor_id") == sponsor["id"] and int(item.get("round") or 0) > 0})
            if not numbers or not _in_range(day, start, until) or not started(when, moment):
                continue
            word = ("Spielwoche", "Spielwochen") if row.get("league_context") else ("Runde", "Runden")
            listed = str(numbers[0]) if len(numbers) == 1 else ", ".join(str(n) for n in numbers[:-1]) + f" und {numbers[-1]}"
            title = str(row.get("title") or "Turnier").strip()
            rounds.append({"key": f"round:{row['id']}", "id": row["id"], "day": day.isoformat(), "name": title,
                           "text": f"{title}: {word[0] if len(numbers) == 1 else word[1]} {listed} „präsentiert von“ auf TV und Beamer"})
        rounds.sort(key=lambda row: (row["day"], row["name"]))
    since = sponsor_since(sponsor)
    # Reichweite (#1955): Klicks auf das Logo und Bildzeit am TV - nur echte, gemessene Zahlen.
    reach = await sponsor_report_reach.collect(db, sponsor, start, until)
    return {"start": start.isoformat(), "end": end.isoformat(), "until": until.isoformat(), "since": since.isoformat() if since else None,
            "events": events, "tournaments": tournaments, "rounds": rounds, "placements": places, "reach": reach}


async def event_choices(db, limit: int = 3000) -> list[dict]:
    """Events für den Bezug einer eigenen Ergänzung: alle außer Entwürfen, Abgesagtem und internen - neueste zuerst. Die
    Verwaltung filtert nach Zeitraum und Name (vorher nur die neuesten 48 aus der Event-Liste, Review #2723)."""
    rows = await db.events.find({"status": {"$nin": ["draft", "cancelled"]}, "visibility": {"$ne": "internal"}},
                                {"_id": 0, "id": 1, "name": 1, "start_date": 1}).to_list(limit)
    out = []
    for row in rows:
        day = vienna_day(row.get("start_date"))
        out.append({"id": row["id"], "name": str(row.get("name") or "Event").strip(), "day": day.isoformat() if day else None})
    out.sort(key=lambda row: (row["day"] or "", row["name"]), reverse=True)
    return out


async def items_of(db, sponsor_id: str, start: date | None = None, end: date | None = None) -> list[dict]:
    """Die eigenen Ergänzungen eines Sponsors, nach Tag - mit dem heutigen Namen des Events und ob sie im Zeitraum liegen."""
    rows = await db[ITEMS].find({"sponsor_id": sponsor_id}, {"_id": 0}).to_list(1000)
    event_ids = sorted({row.get("event_id") for row in rows if row.get("event_id")})
    names = {}
    if event_ids:
        async for event in db.events.find({"id": {"$in": event_ids}}, {"_id": 0, "id": 1, "name": 1}):
            names[event["id"]] = str(event.get("name") or "").strip()
    out = []
    for row in rows:
        day = parse_day(row.get("day"))
        out.append({"id": row["id"], "day": row.get("day"), "event_id": row.get("event_id") or None,
                    "event_name": names.get(row.get("event_id") or "", ""), "text": row.get("text") or "",
                    "in_period": bool(day and start and end and start <= day <= end)})
    out.sort(key=lambda row: (row["day"] or "", row["text"]))
    return out


# ---------------------------------------------------------------- Vereinsdaten

async def club_info(db) -> dict:
    """Name, Anschrift, ZVR, Kontakt - aus Dolibarr, wo es einen Stand gibt, sonst aus den Vereinsdaten von Hand. Nichts
    Erfundenes: Was fehlt, bleibt leer."""
    from services import club_facts
    from services.public_site_settings import build_public_legal_settings, public_email, public_text

    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0}) or {}
    state = await club_facts.snapshot(db)
    organization = state.get("organization") if isinstance(state.get("organization"), dict) else None
    overlay = club_facts.legal_overlay(organization, None, fetched_at=state.get("fetched_at")) if organization else {}
    legal = build_public_legal_settings(branding, overlay)
    place = " ".join(part for part in (legal.get("postal_code"), legal.get("city")) if part)
    domain = public_text(branding.get("domain")).replace("https://", "").replace("http://", "").strip("/")
    url = public_text((organization or {}).get("url")).replace("https://", "").replace("http://", "").strip("/")
    return {
        "name": legal.get("legal_name") or public_text(branding.get("club_name")),
        "address": [line for line in (legal.get("street_address"), place) if line],
        "zvr": legal.get("zvr_number") or "",
        "email": public_email((organization or {}).get("email")) or legal.get("contact_email") or "",
        "phone": legal.get("phone") or "",
        "web": domain or url,
        "source": "dolibarr" if organization else "manual",
    }


def club_line(club: dict) -> str:
    """Eine Zeile für den Fuß jeder Seite: Name · Anschrift · ZVR."""
    parts = [club.get("name") or "", ", ".join(club.get("address") or [])]
    if club.get("zvr"):
        parts.append(f"ZVR {club['zvr']}")
    return " · ".join(part for part in parts if part)


# ---------------------------------------------------------------- Das Dokument

def _numbers(draft: dict, counted: dict, labels: dict) -> list[dict]:
    rows = [{"value": number_text(counted[key]), "label": labels[key]} for key in draft.get("auto_numbers") or []
            if key in labels and counted.get(key)]
    return rows + [dict(row) for row in draft.get("numbers") or []]


def _package(tier: str | None, amount, benefits: list[dict], prices: dict) -> dict | None:
    if not tier:
        return None
    listing = benefits_for(benefits, tier)
    price = (prices.get(tier) or {})
    return {"tier": tier, "label": TIER_LABELS[tier], "amount": amount, "amount_text": euro(amount) or "Preis nach Vereinbarung",
            "vat": price.get("vat") if amount is not None and amount == price.get("amount") else None,
            "includes": includes_text(listing["includes"]), "groups": listing["groups"]}


def document(*, sponsor: dict, draft: dict, proof_data: dict, items: list[dict], counted: dict, labels: dict, benefits: list[dict],
             price_state: dict, club: dict, now: date, club_reach: list[str] | None = None) -> dict:
    """Alles, was ins PDF kommt - fertige Texte, ohne Datenbank. Abgewähltes (``excluded``) fehlt. ``club_reach`` sind die Sätze
    zur Reichweite des Vereins (``sponsor_report_club.lines``). Mit ``info_only`` fehlen Betrag und Angebot ganz (#3122)."""
    info_only = bool(draft.get("info_only"))
    excluded = set(draft.get("excluded") or [])
    keep = [row for row in proof_data.get("placements") or [] if row["key"] not in excluded]
    by_tier = price_state.get("by_tier") or {}
    tier = tier_of(sponsor)
    current = draft.get("current_amount") if draft.get("current_amount") is not None else (by_tier.get(tier) or {}).get("amount")
    contact = [part for part in (sponsor.get("contact_name"), sponsor.get("contact_email"), sponsor.get("contact_phone")) if part]
    facts = [{"label": "Stufe", "value": TIER_LABELS[tier]}]
    term = range_text(sponsor.get("contract_start"), sponsor.get("contract_end"))
    if term:
        facts.append({"label": "Laufzeit", "value": term})
    if current is not None and not info_only:
        facts.append({"label": "Betrag", "value": euro(current)})
    if contact:
        facts.append({"label": "Ansprechperson", "value": "\n".join(str(part).strip() for part in contact)})

    offer_tier = draft.get("offer_tier") or tier
    offer_amount = draft.get("offer_amount") if draft.get("offer_amount") is not None else (by_tier.get(offer_tier) or {}).get("amount")
    upgrade = upgrade_tier(offer_tier, benefits, by_tier) if draft.get("upgrade") else None
    upgrade_amount = None
    if upgrade:
        upgrade_amount = draft.get("upgrade_amount") if draft.get("upgrade_amount") is not None else (by_tier.get(upgrade) or {}).get("amount")
    offer_year = (parse_day(draft.get("offer_start")) or parse_day(draft.get("period_end")) or now).year
    report_year = (parse_day(draft.get("period_end")) or now).year
    chosen_items = [row for row in items if row["in_period"] and f"item:{row['id']}" not in excluded]
    return {
        "title": f"Sponsoring-Bericht {report_year}",
        "filename": filename(sponsor.get("name") or "", offer_year),
        "stand": day_text(now.isoformat()),
        "sponsor": {"name": str(sponsor.get("name") or "").strip(), "logo_url": sponsor.get("pdf_logo_url") or "", "tier": tier,
                    "tier_label": TIER_LABELS[tier]},
        "period": range_text(draft.get("period_start"), draft.get("period_end")),
        "facts": facts,
        "club": {**club, "line": club_line(club)},
        "proof": {
            "until": day_text(proof_data.get("until")),
            "web": [row["text"] for row in keep if row["group"] == "web"],
            "pdf": [row["text"] for row in keep if row["group"] == "pdf"],
            "tv": [row["text"] for row in proof_data.get("rounds") or [] if row["key"] not in excluded] + [row["text"] for row in keep if row["group"] == "tv"],
            "events": [{"day": day_text(row["day"]), "name": row["name"]} for row in proof_data.get("events") or [] if row["key"] not in excluded],
            # Turniere hängen am PDF-Platz: ohne ihn (oder abgewählt) tragen ihre PDFs das Logo nicht.
            "tournaments": [{"day": day_text(row["day"]), "name": row["name"]} for row in proof_data.get("tournaments") or []
                            if row["key"] not in excluded and "pdf" not in excluded],
            "items": [{"day": day_text(row["day"]), "event": row.get("event_name") or "", "text": row["text"]} for row in chosen_items],
            "reach": sponsor_report_reach.lines(proof_data.get("reach"), excluded),
        },
        "club_reach": list(club_reach or []),
        "numbers": _numbers(draft, counted, labels),
        "info_only": info_only,
        "offer": None if info_only else {
            "term": range_text(draft.get("offer_start"), draft.get("offer_end")),
            "personal_text": draft.get("personal_text") or "",
            "package": _package(offer_tier, offer_amount, benefits, by_tier),
            "upgrade": _package(upgrade, upgrade_amount, benefits, by_tier) if upgrade else None,
        },
    }
