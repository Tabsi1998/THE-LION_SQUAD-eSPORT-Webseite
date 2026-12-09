"""Bausteine der Rechtsseiten (#545, #1702): Absatz, Liste, Begriff/Wert-Zeilen, freier Text, Abschnitt, Links und
die Anschrift des Vereins. Ein Blatt-Modul ohne Importe aus ``services`` - so können ``site_texts`` (Datenschutz,
Impressum, Nutzungsbedingungen) und ``shop_legal`` (Shop-Bedingungen) beide darauf bauen, ohne Import-Kreis."""
from __future__ import annotations


def p(text: str, testid: str | None = None) -> dict:
    return {"type": "p", "text": text, **({"testid": testid} if testid else {})}


def lst(items: list[str], testid: str | None = None) -> dict:
    return {"type": "list", "items": [item for item in items if item], **({"testid": testid} if testid else {})}


def info(rows: list[tuple[str, object]]) -> dict | None:
    """Begriff/Wert-Zeilen; leere Werte fallen weg. Mehrzeilige Werte kommen als Liste."""
    kept = []
    for label, value in rows:
        if isinstance(value, (list, tuple)):
            value = [str(line) for line in value if line]
            if not value:
                continue
        elif value is None or str(value).strip() == "":
            continue
        kept.append([label, value])
    return {"type": "info", "rows": kept} if kept else None


def textbox(text: object) -> dict | None:
    value = str(text or "").strip()
    return {"type": "text", "text": value} if value else None


def section(sid: str, title: str, *blocks: dict | None) -> dict | None:
    kept = [block for block in blocks if block]
    return {"id": sid, "title": title, "blocks": kept} if kept else None


def link(label: str, href: str) -> str:
    return f"[{label}]({href})"


def mail(email: object) -> str:
    value = str(email or "").strip()
    return link(value, f"mailto:{value}") if value else ""


def site(url: object) -> str:
    value = str(url or "").strip()
    return link(value, value) if value else ""


def address_lines(legal: dict) -> list[str]:
    return [line for line in [
        legal.get("street_address"),
        legal.get("address_extra"),
        " ".join(part for part in [legal.get("postal_code"), legal.get("city")] if part),
        ", ".join(part for part in [legal.get("state"), legal.get("country")] if part),
    ] if line]
