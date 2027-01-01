"""Das Getränkekonto hinter der Strichliste (#3328): was nach einem Event übrig bleibt, geht auf die nächste Liste.

Entscheidung des Obmanns (01.01.2027): Guthaben und kleine offene Beträge von Personen **mit Website-Konto** wandern mit -
nur für Getränke, nie für Mitgliedsbeitrag oder Startgeld.

**Kein eigener Kontostand**: Jede Bewegung ist eine Zeile bei den Zahlungen des Events (``event_tally_payments.entries``) mit
einer Art (``kind``). Der Stand ist immer die Summe dieser Zeilen über alle Events - er kann nie von den Listen abweichen,
und ein Abbruch mittendrin hinterlässt nichts Halbes:

- ohne ``kind``: bares Geld (negativ: ausgezahlt),
- ``carry_in``: vom Getränkekonto auf diese Liste (positiv: Guthaben, negativ: noch offen vom letzten Mal),
- ``carry_out``: von dieser Liste aufs Getränkekonto (negativ: Guthaben geht weg, positiv: Offenes geht weg),
- ``invoice``: Offenes steht jetzt auf einer Rechnung in Dolibarr (positiv).

So ergibt die Summe aller Zeilen minus Striche weiter den Stand des Gasts auf dieser Liste.

Ein Blatt: rechnet und liest, kennt weder Liste noch Rechnung (``event_tally``, ``event_tally_settle`` nutzen es beide).
"""
from __future__ import annotations

from models import new_id
from services.mutation_lock import mutation_lock

CARRY_IN, CARRY_OUT, INVOICE = "carry_in", "carry_out", "invoice"
CARRY = (CARRY_IN, CARRY_OUT)
KIND_LABELS = {CARRY_IN: "vom letzten Mal", CARRY_OUT: "auf die nächste Liste", INVOICE: "auf Rechnung"}
USER_PREFIX = "user:"
LOCK_WAIT = 3.0


def has_account(key: str) -> bool:
    """Nur Personen mit Website-Konto - Tür-Gäste und Begleitungen rechnen am Abend ab."""
    return str(key or "").startswith(USER_PREFIX)


def active(entries: list[dict] | None) -> list[dict]:
    return [entry for entry in entries or [] if not entry.get("revoked_at")]


def is_cash(entry: dict) -> bool:
    return not entry.get("kind")


def cash_cents(entries: list[dict] | None) -> int:
    """Was aus diesen Zeilen wirklich in der Kassa liegt."""
    return sum(int(entry.get("cents") or 0) for entry in active(entries) if is_cash(entry))


def moved(entries: list[dict] | None) -> dict[str, int]:
    """Die Bewegungen getrennt nach Richtung, alle als positive Beträge."""
    sums = {"cash": 0, "credit_in": 0, "debt_in": 0, "credit_out": 0, "debt_out": 0, "invoiced": 0}
    for entry in active(entries):
        cents, kind = int(entry.get("cents") or 0), entry.get("kind")
        if kind == CARRY_IN:
            sums["credit_in" if cents > 0 else "debt_in"] += abs(cents)
        elif kind == CARRY_OUT:
            sums["credit_out" if cents < 0 else "debt_out"] += abs(cents)
        elif kind == INVOICE:
            sums["invoiced"] += cents
        else:
            sums["cash"] += cents
    return sums


def covered_cents(total_cents: int, entries: list[dict] | None) -> int:
    """Wie viel der Getränke mit Geld gedeckt ist - bar hier oder Guthaben von früher. Genau das gehört in den Barverkauf:
    was auf einer Rechnung steht oder offen weiterwandert, nie."""
    sums = moved(entries)
    due = total_cents + sums["debt_in"] - sums["debt_out"] - sums["invoiced"]
    return max(0, min(due, sums["cash"] + sums["credit_in"] - sums["credit_out"]))


# ---------------------------------------------------------------- Offenes nach Steuersatz

def merge_parts(parts: list[dict]) -> list[dict]:
    """Offenes je Steuersatz: [{rate, cents}] - der Satz muss bis zur Rechnung mitwandern."""
    by_rate: dict[float, int] = {}
    for part in parts:
        rate = float(part.get("rate") or 0)
        by_rate[rate] = by_rate.get(rate, 0) + int(part.get("cents") or 0)
    return [{"rate": rate, "cents": cents} for rate, cents in sorted(by_rate.items()) if cents > 0]


def skip_parts(parts: list[dict], skip_cents: int) -> list[dict]:
    """Was von ``parts`` bleibt, wenn die ersten ``skip_cents`` schon gedeckt sind."""
    left, out = max(0, int(skip_cents)), []
    for part in parts:
        cents = int(part["cents"])
        used = min(left, cents)
        left -= used
        if cents > used:
            out.append({**part, "cents": cents - used})
    return out


def debt_parts(entries: list[dict] | None) -> list[dict]:
    """Das Offene, das vom letzten Mal auf dieser Liste steht - je Steuersatz."""
    return merge_parts([part for entry in active(entries) if entry.get("kind") == CARRY_IN and int(entry.get("cents") or 0) < 0
                        for part in entry.get("parts") or [{"rate": 0, "cents": -int(entry["cents"])}]])


# ---------------------------------------------------------------- Stand

def _state(rows: list[dict]) -> dict:
    """Stand aus den Übertrag-Zeilen einer Person: ``cents`` positiv = Guthaben, negativ = offen."""
    entries = sorted((entry for entry in rows), key=lambda entry: (str(entry.get("paid_at") or ""), entry.get("kind") == CARRY_OUT))
    cents = -sum(int(entry.get("cents") or 0) for entry in entries)
    parts: list[dict] = []
    for entry in entries:
        if entry.get("kind") == CARRY_IN:
            parts = []   # es geht immer der ganze Stand mit
        elif int(entry.get("cents") or 0) > 0:
            parts += entry.get("parts") or [{"rate": 0, "cents": int(entry["cents"])}]
    parts = merge_parts(parts)
    if cents >= 0:
        return {"cents": cents, "parts": []}
    extra = sum(part["cents"] for part in parts) + cents
    parts = skip_parts(parts, extra)
    missing = -cents - sum(part["cents"] for part in parts)
    return {"cents": cents, "parts": merge_parts(parts + [{"rate": 0, "cents": missing}])}


async def states(db, keys: list[str] | None = None) -> dict[str, dict]:
    """Der Stand je Person (nur, wer einen hat). Ohne ``keys`` alle."""
    wanted = None if keys is None else sorted({key for key in keys if has_account(key)})
    if wanted is not None and not wanted:
        return {}
    query: dict = {"entries.kind": {"$in": list(CARRY)}}
    if wanted is not None:
        query["guest_key"] = {"$in": wanted}
    rows: dict[str, list[dict]] = {}
    async for row in db.event_tally_payments.find(query, {"_id": 0, "guest_key": 1, "entries": 1}):
        rows.setdefault(row["guest_key"], []).extend(entry for entry in active(row.get("entries")) if entry.get("kind") in CARRY)
    found = {key: _state(entries) for key, entries in rows.items()}
    return {key: state for key, state in found.items() if state["cents"]}


async def cents_of(db, key: str) -> int:
    return (await states(db, [key])).get(key, {}).get("cents", 0)


def lock(db, key: str):
    """Je Person nacheinander: zwei Listen zugleich können denselben Stand nie doppelt holen. Immer erst die Sperre der Liste,
    dann diese - nie umgekehrt."""
    return mutation_lock(db, f"event_tally_account:{key}", wait_seconds=LOCK_WAIT)


def sale_lock(db, event_id: str, wait_seconds: float = 0):
    """Eine Buchung je Event zur selben Zeit. Auch das Abrechnen und Zahlungen auf einer abgeschlossenen Liste (#3328) nehmen sie:
    solange der Beleg entsteht, wandert kein Guthaben weiter. Immer vor der Sperre der Liste."""
    return mutation_lock(db, f"event_tally_sale:{event_id}", wait_seconds=wait_seconds)


def entry_in(state: dict, now: str) -> dict:
    """Die Zeile, mit der der ganze Stand auf eine Liste kommt."""
    return {"id": new_id(), "kind": CARRY_IN, "cents": state["cents"], "paid_at": now, "paid_by": None, "parts": state["parts"],
            "revoked_at": None, "revoked_by": None, "revoke_reason": ""}


def entry_out(balance_cents: int, parts: list[dict], now: str, actor_id: str | None) -> dict:
    """Die Zeile, mit der ein Rest aufs Getränkekonto geht: ``balance_cents`` positiv = offen, negativ = Guthaben."""
    return {"id": new_id(), "kind": CARRY_OUT, "cents": balance_cents, "paid_at": now, "paid_by": actor_id,
            "parts": merge_parts(parts) if balance_cents > 0 else [], "revoked_at": None, "revoked_by": None, "revoke_reason": ""}
