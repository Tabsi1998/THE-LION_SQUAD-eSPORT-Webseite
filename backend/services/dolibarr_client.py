"""Der eine Weg zu Dolibarr (#316): Einstellungen, HTTP, Fehler, Fähigkeiten.

Mitgliedschaft (#295), Vereinsfunktionen (#297), später Rechnungen (#296) und
Abrechnung (#314) sprechen alle über diese Schicht - keine zweite
Konfiguration, kein zweiter HTTP-Client.

Regeln, die hier durchgesetzt werden:
- Der API-Schlüssel steht nur im Header `DOLAPIKEY` und nie in einer Meldung.
- Es gibt keine freie Adresse: jede Methode baut ihren festen Pfad selbst.
  Kein Proxy, kein Pfad aus einer Anfrage des Browsers, keine Weiterleitungen.
- HTTPS ist Pflicht; `http://` nur für eine als Test markierte Instanz.
- Fehler sind maskiert: Art und HTTP-Status, nie der Antworttext (er kann
  Personendaten tragen).
- Wiederholt wird nur Lesen, höchstens zweimal, mit kurzer Pause.
"""
from __future__ import annotations

import asyncio
import logging
import re
import socket
import ssl
from urllib.parse import quote, urlsplit

import httpx

from database import get_db
from services.secret_store import decrypt_secret

logger = logging.getLogger("tls.dolibarr")

SETTINGS_ID = "dolibarr"
MODES = ("off", "preview", "live")
ENVIRONMENTS = ("test", "production")
TIMEOUT_SECONDS = 10.0
ACCOUNT_TIMEOUT_SECONDS = 5.0   # Bankkonto für den Zahlungs-QR-Code (#1244)
RETRY_PAUSES = (0.5, 1.5)
RETRY_STATUS = {502, 503, 504}
PAGE_LIMIT = 100

ERROR_TEXTS = {
    "not_configured": "Adresse oder API-Schlüssel fehlt",
    "key_unreadable": "Der gespeicherte API-Schlüssel lässt sich nicht entschlüsseln – neu eintragen",
    "bad_url": "Die Adresse ist nicht zulässig (https, ohne Zugangsdaten, ohne Abfrage)",
    "bad_request": "Dolibarr lehnt die Anfrage ab (400)",
    "unauthorized": "Dolibarr kennt den API-Schlüssel nicht (401)",
    "forbidden": "Dem API-Benutzer fehlt ein Recht im Modul Vereine (403)",
    "members_forbidden": "Dem API-Benutzer fehlt ein Recht im Modul Mitglieder (403)",
    "not_found": "Nicht gefunden (404)",
    "conflict": "Mehrere Mitglieder passen (409)",
    "module_off": "Das Modul Vereine ist in Dolibarr deaktiviert (501)",
    "unavailable": "Dolibarr ist nicht erreichbar",
    "invalid_response": "Unter dieser Adresse antwortet etwas, aber nicht die Dolibarr-API (z. B. eine Anmeldeseite) – Adresse prüfen",
    # Warum es nicht klappt (#345) - ohne Adresse, Schlüssel oder Antworttext preiszugeben.
    "dns": "Diese Adresse gibt es nicht – bitte auf Tippfehler im Namen prüfen",
    "tls": "Das Zertifikat der Adresse wird nicht akzeptiert (abgelaufen, selbst signiert oder auf einen anderen Namen ausgestellt)",
    "timeout": "Der Server antwortet nicht rechtzeitig – läuft Dolibarr, und ist es vom Webserver aus erreichbar? "
               "Steht Dolibarr im selben Heimnetz wie der Webserver, braucht das Backend den Host-Eintrag in "
               "docker-compose.override.yml (UPDATE.md) – nach einem Update fehlt er, wenn er vorher direkt in docker-compose.yml stand",
    "refused": "Der Server nimmt unter dieser Adresse keine Verbindung an (falscher Port, Firewall, Dienst gestoppt)",
    "redirect": "Dolibarr leitet um – die Adresse genau so eintragen, wie sie im Browser nach dem Laden steht (https, mit Unterordner)",
    "api_missing": "Unter dieser Adresse gibt es keine Dolibarr-API: In Dolibarr das Modul „API REST“ aktivieren; liegt Dolibarr in einem Unterordner, gehört er in die Adresse",
    "vereine_missing": "Dolibarr antwortet, aber das Modul „Vereine“ bietet hier keine Schnittstelle an – Modul aktivieren und aktualisieren",
    # Eine Datei über der Grenze des Aufrufers (#2634, Bilder der Getränke) - abgebrochen, bevor sie ganz gelesen ist.
    "too_large": "Die Datei aus Dolibarr ist größer als erlaubt",
}
NO_RETRY_KINDS = {"dns", "tls", "refused", "redirect"}
STATUS_KINDS = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found", 409: "conflict", 501: "module_off"}

# Was das Vereinsmodul heute liefert (API-Version 1) und worauf die Website
# wartet. Die wartenden Fähigkeiten werden nie vorausgesetzt (#330).
CAPABILITIES_V1 = {
    "member_summary": True,
    "member_lookup": True,
    "members_changed_since": True,
    "member_functions": True,
    "member_invoices": True,
    "board": True,
    "organization": True,
    "membership_fees": True,
    "webhook_member_changed": True,
    "verified_identities": True,    # dolibarr-vereine#153 - seit Vereine 0.11: identities/claim, me/*
    "change_feed": True,            # dolibarr-vereine#154 - seit 0.8.0-beta; die Website liest Abstimmungen und Versammlungen (#844)
    "signed_webhooks": True,        # dolibarr-vereine#155 - seit 0.8.0-beta; Empfänger der Website: services/vereine_webhooks (#1540)
    "documents": True,              # dolibarr-vereine#157 - seit Vereine 0.11: me/documents, documents
}

# Nur für Tests: ein httpx-Transport statt des Netzes.
_transport = None


def network_error_kind(exc: BaseException) -> str:
    """Art des Netzfehlers aus der Ursachenkette - nie deren Text."""
    seen = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, socket.gaierror):
            return "dns"
        if isinstance(current, ssl.SSLError):
            return "tls"
        if isinstance(current, ConnectionRefusedError):
            return "refused"
        current = current.__cause__ or current.__context__
    if isinstance(exc, httpx.TimeoutException):
        return "timeout"
    text = str(exc).lower()
    if "getaddrinfo" in text or "name or service not known" in text or "name resolution" in text or "nodename nor servname" in text:
        return "dns"
    if "certificate" in text or "ssl" in text:
        return "tls"
    if "refused" in text:
        return "refused"
    return "unavailable"


class DolibarrError(Exception):
    def __init__(self, kind: str, status: int | None = None, detail: dict | None = None, *, server_detail: dict | None = None):
        self.kind = kind if kind in ERROR_TEXTS else "invalid_response"
        self.status = status
        # Was das Modul zum Fehler sagt (`error.message`, bei 400 auch `error.field`) - für Sätze mit Feldname.
        self.detail = detail if isinstance(detail, dict) else None
        # Was Dolibarr bei einer 5xx-Antwort selbst dazu sagt (#2655: 503 „Error when create stock movement“). Eigenes Feld,
        # damit sich ``detail`` für alle anderen (Rechnungen, Gutschriften) nicht ändert - nur für den Aufrufer, nie ins Log.
        self.server_detail = server_detail if isinstance(server_detail, dict) else None
        super().__init__(self.text)

    @property
    def text(self) -> str:
        return ERROR_TEXTS[self.kind]


def _error_detail(response) -> dict | None:
    """`error` aus der Antwort des Moduls, wenn es eins gibt - für Sätze mit Feldname (400: `error.field`)."""
    try:
        body = response.json()
    except ValueError:
        return None
    return body.get("error") if isinstance(body, dict) and isinstance(body.get("error"), dict) else None


def clean_base_url(value: str | None, *, environment: str = "production") -> str:
    """Geprüfte Basis-Adresse ohne Schrägstrich am Ende, sonst DolibarrError."""
    raw = str(value or "").strip()
    if not raw:
        raise DolibarrError("not_configured")
    parts = urlsplit(raw)
    if parts.scheme not in ("https", "http") or not parts.hostname:
        raise DolibarrError("bad_url")
    if parts.scheme == "http" and environment != "test":
        raise DolibarrError("bad_url")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise DolibarrError("bad_url")
    path = re.sub(r"/+$", "", parts.path or "")
    path = re.sub(r"/api/index\.php$", "", path)
    if not re.fullmatch(r"(/[A-Za-z0-9._~-]+)*", path):
        raise DolibarrError("bad_url")
    host = parts.hostname if ":" not in parts.hostname else f"[{parts.hostname}]"
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{host}{port}{path}"


async def load_settings(db=None) -> dict:
    db = db if db is not None else get_db()
    doc = await db.settings.find_one({"id": SETTINGS_ID}, {"_id": 0}) or {}
    doc.setdefault("mode", "off")
    doc.setdefault("environment", "production")
    doc.setdefault("instance", "")
    doc.setdefault("entity", 1)
    if doc["mode"] not in MODES:
        doc["mode"] = "off"
    return doc


def write_capable(settings: dict | None) -> bool:
    """Schreibzugriff (Rechnungen, Geschäftspartner) nur im Modus „live“ und mit bewusst gesetztem
    Schalter (#316). Entscheidung des Betreibers vom 22.09.: **ein** Website-Benutzer in Dolibarr
    mit allen nötigen Rechten - der Schalter ist die Sicherung; ein eigener Schreib-Schlüssel
    bleibt möglich, ist aber nicht Pflicht."""
    if not settings or settings.get("mode") != "live" or not settings.get("write_enabled"):
        return False
    return bool(settings.get("write_api_key") or settings.get("api_key"))


def instance_key(settings: dict) -> str:
    """Kennung der Installation. Nummern zweier Installationen sind nie dasselbe Mitglied."""
    return f"{str(settings.get('instance') or '').strip() or 'default'}:{int(settings.get('entity') or 1)}"


def capabilities_for(status: dict | None) -> dict:
    if not status or int(status.get("api_version") or 0) < 1:
        return {name: False for name in CAPABILITIES_V1}
    return dict(CAPABILITIES_V1)


async def _read_limited(cli: httpx.AsyncClient, request: httpx.Request, max_bytes: int) -> httpx.Response:
    """Die Antwort lesen, aber nie mehr als ``max_bytes`` (#2634): eine angekündigte Länge darüber bricht vor dem ersten
    Byte ab, sonst zählt jedes gelesene Stück mit. Gepackte Antworten nimmt dieser Weg nicht an - ausgepackt wären sie
    beliebig groß.

    Eine Fehlerantwort (404, 503 …) bleibt ihr Fehler, auch gepackt oder überlang (Review #2634): ihr Text wird höchstens
    bis zur Grenze gelesen, nie ausgepackt - die Fehlerart kommt aus dem Status wie sonst."""
    response = await cli.send(request, stream=True)
    ok = response.status_code == 200
    headers = response.headers
    try:
        encoding = str(response.headers.get("Content-Encoding") or "identity").strip().lower()
        if encoding != "identity":
            if ok:
                raise DolibarrError("invalid_response", response.status_code)
            headers = httpx.Headers([(name, value) for name, value in response.headers.items()
                                     if name.lower() not in ("content-encoding", "content-length")])
        declared = str(response.headers.get("Content-Length") or "").strip()
        if ok and declared.isdigit() and int(declared) > max_bytes:
            raise DolibarrError("too_large", response.status_code)
        body = bytearray()
        if response.is_stream_consumed:
            # Schon im Speicher (ein Transport ohne Netz, etwa im Test) - die Grenze gilt trotzdem.
            body.extend(response.content)
        else:
            async for chunk in response.aiter_raw():
                body.extend(chunk)
                if len(body) > max_bytes:
                    break
        if len(body) > max_bytes:
            if ok:
                raise DolibarrError("too_large", response.status_code)
            del body[max_bytes:]
            headers = httpx.Headers([(name, value) for name, value in headers.items() if name.lower() != "content-length"])
    finally:
        await response.aclose()
    return httpx.Response(response.status_code, headers=headers, content=bytes(body), request=request)


def _as_id(data) -> int:
    """Dolibarr antwortet auf POST mit der neuen Kennung - als Zahl, manchmal als Text."""
    try:
        value = int(data if not isinstance(data, dict) else data.get("id"))
    except (TypeError, ValueError) as exc:
        raise DolibarrError("invalid_response", 200) from exc
    if value < 1:
        raise DolibarrError("invalid_response", 200)
    return value


class DolibarrClient:
    def __init__(self, settings: dict):
        self.settings = settings
        self.base_url = clean_base_url(settings.get("base_url"), environment=settings.get("environment") or "production")
        try:
            self._key = decrypt_secret(settings.get("api_key"))
        except RuntimeError as exc:
            raise DolibarrError("key_unreadable") from exc
        if not self._key:
            raise DolibarrError("not_configured")
        # Schreiben mit eigenem Schlüssel, wenn einer hinterlegt ist - sonst mit dem des Website-Benutzers.
        try:
            self._write_key = decrypt_secret(settings.get("write_api_key")) or self._key
        except RuntimeError as exc:
            raise DolibarrError("key_unreadable") from exc

    @classmethod
    async def from_db(cls, db=None) -> "DolibarrClient":
        return cls(await load_settings(db))

    async def _get(self, path: str, params: dict | None = None):
        return await self._request("GET", path, params=params)

    async def _send(self, method: str, path: str, payload: dict | None = None):
        """Schreibender Aufruf mit dem Schreib-Schlüssel - **ohne Wiederholung**: ein zweites
        POST /invoices wäre eine zweite Rechnung. Wer wiederholt, prüft vorher (ref_ext)."""
        return await self._request(method, path, payload=payload, key=self._write_key, retries=0)

    async def _request(self, method: str, path: str, *, params: dict | None = None, payload: dict | None = None,
                       key: str | None = None, retries: int | None = None, max_bytes: int | None = None,
                       timeout: float | None = None):
        """``max_bytes``: höchstens so viele Bytes der Antwort lesen (#2634) - für Dateien von einem fremden Server. Darüber
        bricht der Abruf ab (``too_large``), bevor die Antwort ganz im Speicher ist; ohne Kompression, damit gelesen wird,
        was ankommt. ``timeout``: eigene Zeitgrenze statt ``TIMEOUT_SECONDS`` (#1244, kurzer Kontoabruf)."""
        url = f"{self.base_url}/api/index.php{path}"
        headers = {"DOLAPIKEY": key or self._key, "Accept": "application/json"}
        attempts = (len(RETRY_PAUSES) if retries is None else retries) + 1
        last_kind, last_status, last_detail = "unavailable", None, None
        for attempt in range(attempts):
            try:
                async with httpx.AsyncClient(timeout=timeout or TIMEOUT_SECONDS, follow_redirects=False, transport=_transport) as cli:
                    if max_bytes is None:
                        response = await cli.request(method, url, params=params, json=payload, headers=headers)
                    else:
                        response = await _read_limited(cli, cli.build_request(method, url, params=params, json=payload,
                                                                              headers={**headers, "Accept-Encoding": "identity"}), max_bytes)
            except httpx.HTTPError as exc:
                last_kind, last_status = network_error_kind(exc), None
                logger.warning("[dolibarr] %s nicht erreichbar: %s (%s)", path, type(exc).__name__, last_kind)
                if last_kind in NO_RETRY_KINDS:
                    break
            else:
                if response.status_code == 200:
                    try:
                        return response.json()
                    except ValueError as exc:
                        raise DolibarrError("invalid_response", 200) from exc
                if response.status_code in STATUS_KINDS:
                    raise DolibarrError(STATUS_KINDS[response.status_code], response.status_code, _error_detail(response))
                if 300 <= response.status_code < 400:
                    raise DolibarrError("redirect", response.status_code)
                logger.warning("[dolibarr] %s antwortet mit %s", path, response.status_code)
                last_kind, last_status = "unavailable", response.status_code
                # Was Dolibarr selbst dazu sagt (#2655: 503 „Error when create stock movement“) - nur für den Aufrufer, nie ins Log.
                last_detail = _error_detail(response)
                if response.status_code not in RETRY_STATUS:
                    break
            if attempt < attempts - 1:
                await asyncio.sleep(RETRY_PAUSES[min(attempt, len(RETRY_PAUSES) - 1)])
        raise DolibarrError(last_kind, last_status, server_detail=last_detail if last_status else None)

    # ------------------------------------------------ Kern-API: Geschäftspartner, Rechnungen (#316, #317)
    # Dolibarrs eigene REST-API (Module „Drittparteien“, „Rechnungen“, „Mitglieder“, „Produkte“).
    # Feste Pfade, feste Felder - kein Durchreichen von Aufrufen aus dem Browser.

    async def thirdparty(self, thirdparty_id: int) -> dict:
        data = await self._get(f"/thirdparties/{int(thirdparty_id)}")
        if not isinstance(data, dict) or "id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def thirdparties_by_email(self, email: str) -> list[dict]:
        """Alle Geschäftspartner mit dieser E-Mail - zum Erkennen von Doppelanlagen, nie zum stillen Zuordnen."""
        clean = str(email or "").strip().replace("'", "")
        if not clean:
            return []
        try:
            data = await self._get("/thirdparties", {"sqlfilters": f"(t.email:=:'{clean}')", "limit": 20})
        except DolibarrError as exc:
            if exc.kind == "not_found":   # Dolibarr antwortet 404 auf eine leere Liste
                return []
            raise
        return data if isinstance(data, list) else []

    async def thirdparties_by_name(self, name: str) -> list[dict]:
        """Geschäftspartner mit genau diesem Namen (#2633, „Barverkauf Getränke“)."""
        clean = str(name or "").strip().replace("'", "")
        if not clean:
            return []
        try:
            data = await self._get("/thirdparties", {"sqlfilters": f"(t.nom:=:'{clean}')", "limit": 20})
        except DolibarrError as exc:
            if exc.kind == "not_found" and exc.detail is not None:
                return []
            raise
        return [row for row in data if isinstance(row, dict) and str(row.get("name") or "").casefold() == clean.casefold()] \
            if isinstance(data, list) else []

    async def create_thirdparty(self, *, name: str, email: str | None, note: str, address: str = "", zip: str = "",
                                town: str = "") -> int:
        """Ein neuer Kunde. Anschrift nur, wenn sie bekannt ist (Shop, #1717); das Land setzt die Finanzverwaltung."""
        payload = {"name": name[:120], "email": email or "", "client": 1, "code_client": "-1", "note_private": note[:500],
                   **{key: value for key, value in (("address", address[:255]), ("zip", zip[:25]), ("town", town[:80])) if value}}
        data = await self._send("POST", "/thirdparties", payload)
        return _as_id(data)

    async def categories(self, kind: str = "customer") -> list[dict]:
        """Kategorien eines Typs (Kunde = Geschäftspartner) als flache Liste mit `fk_parent` - für
        Sponsoren und Partner (#405): Kategorie „Sponsor“, Unterkategorien = Stufe."""
        rows = await self._rows("/categories", {"type": kind, "sortfield": "t.label", "sortorder": "ASC", "limit": 200})
        if rows is None:
            raise DolibarrError("forbidden", 403)
        return rows

    async def thirdparties_in_category(self, category_id: int) -> list[dict]:
        """Alle Geschäftspartner einer Kategorie, seitenweise; Dolibarr antwortet 404 auf eine leere Liste."""
        rows: list[dict] = []
        for page in range(20):
            chunk = await self._rows("/thirdparties", {"category": int(category_id), "sortfield": "t.rowid", "sortorder": "ASC", "limit": PAGE_LIMIT, "page": page})
            if chunk is None:
                raise DolibarrError("forbidden", 403)
            rows.extend(chunk)
            if len(chunk) < PAGE_LIMIT:
                break
        return rows

    async def core_member(self, member_id: int) -> dict:
        """Das Mitglied aus Dolibarrs Mitgliedermodul - wegen `fk_soc`, dem verknüpften Geschäftspartner."""
        data = await self._get(f"/members/{int(member_id)}")
        if not isinstance(data, dict):
            raise DolibarrError("invalid_response", 200)
        return data

    async def core_members_page(self, page: int) -> list[dict]:
        """Eine Seite aller Mitglieder aus Dolibarrs Mitgliedermodul, mit ergänzenden Attributen (#2034).
        Dolibarr antwortet 404 auf eine leere Seite."""
        rows = await self._rows("/members", {"sortfield": "t.rowid", "sortorder": "ASC", "limit": PAGE_LIMIT, "page": int(page)})
        if rows is None:
            raise DolibarrError("forbidden", 403)
        return rows

    async def set_member_extrafield(self, member_id: int, code: str, value) -> dict:
        """Ein ergänzendes Attribut beim Mitglied schreiben (#2034) - fester Pfad, ein festes Feld, ohne Wiederholung.
        Dolibarr lässt ein nicht angelegtes Attribut still weg; wer sicher sein will, liest danach nach."""
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", str(code or "")):
            raise DolibarrError("bad_request", 400)
        data = await self._send("PUT", f"/members/{int(member_id)}", {"array_options": {f"options_{code}": value}})
        return data if isinstance(data, dict) else {}

    async def product(self, product_id: int) -> dict:
        data = await self._get(f"/products/{int(product_id)}")
        if not isinstance(data, dict) or "id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def product_by_ref(self, ref: str) -> dict | None:
        """Ein Produkt nach Referenz (``GET /products/ref/<ref>``) - None, wenn es keines gibt (#3035). Nur lesen.

        „Gibt es nicht“ heißt nur: 404 **mit** Dolibarr-Fehlertext. Ein 404 ohne Fehlertext (Proxy, falsche Adresse) oder eine
        Antwort ohne Produkt bleibt ein Fehler - sonst legte der Aufrufer ein zweites Produkt an (wie ``product_stock``)."""
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", str(ref or "")):
            raise DolibarrError("bad_request", 400)
        try:
            data = await self._get(f"/products/ref/{ref}")
        except DolibarrError as exc:
            if exc.kind == "not_found" and exc.detail is not None:
                return None
            raise
        if not isinstance(data, dict) or "id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def create_product(self, payload: dict) -> int:
        """Legt ein Produkt an (#3035) - braucht „Produkte erstellen/ändern“. Ohne Wiederholung: vorher ``product_by_ref``."""
        return _as_id(await self._send("POST", "/products", payload))

    async def update_product(self, product_id: int, payload: dict) -> dict:
        """Ändert Felder eines Produkts (#3035). Löschen gibt es hier bewusst nicht - nur ``status`` 0 (nicht verkaufbar)."""
        data = await self._send("PUT", f"/products/{int(product_id)}", payload)
        return data if isinstance(data, dict) else {}

    async def product_documents(self, product_id: int) -> list[dict]:
        """Die „Verknüpften Dateien“ eines Produkts (#2634): ``GET /documents?modulepart=product&id=…``, nach Namen. Dolibarr
        antwortet 404, wenn es keine gibt - dann eine leere Liste. Nur lesen."""
        try:
            data = await self._get("/documents", {"modulepart": "product", "id": int(product_id), "sortfield": "name", "sortorder": "asc"})
        except DolibarrError as exc:
            if exc.kind == "not_found":
                return []
            raise
        return [row for row in data if isinstance(row, dict)] if isinstance(data, list) else []

    async def product_document(self, original_file: str, *, max_bytes: int) -> dict:
        """Eine Datei eines Produkts (#2634): ``GET /documents/download?modulepart=product&original_file=<Ordner>/<Datei>``,
        base64 wie bei den Belegen. Höchstens ``max_bytes`` werden gelesen. Nur Zeichen eines Datei- und Ordnernamens."""
        parts = str(original_file or "").split("/")
        if len(parts) != 2 or not all(re.fullmatch(r"[^\\/\x00-\x1f]{1,200}", part) and part not in (".", "..") for part in parts):
            raise DolibarrError("bad_request", 400)
        data = await self._request("GET", "/documents/download", params={"modulepart": "product", "original_file": "/".join(parts)},
                                   max_bytes=max_bytes)
        if not isinstance(data, dict) or "content" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def products(self, *, mode: int | None = None, category: int | None = None, max_rows: int = 1000) -> tuple[list[dict], bool]:
        """Produkte seitenweise, nach Namen - Waren (``mode`` 1), Leistungen (2) oder alle einer Kategorie (``category``).
        Für die Getränke der Strichliste (#2616). Gibt (Zeilen, vollständig) zurück: höchstens ``max_rows``, dann ist die
        Liste abgeschnitten. Dolibarr antwortet 404 auf eine leere Seite."""
        params: dict = {"sortfield": "t.label", "sortorder": "ASC", "limit": PAGE_LIMIT}
        if mode is not None:
            params["mode"] = int(mode)
        if category is not None:
            params["category"] = int(category)
        rows: list[dict] = []
        for page in range(max(1, -(-int(max_rows) // PAGE_LIMIT))):
            chunk = await self._rows("/products", {**params, "page": page})
            if chunk is None:
                raise DolibarrError("forbidden", 403)
            rows.extend(chunk)
            if len(chunk) < PAGE_LIMIT:
                return rows, True
        return rows[:max_rows], False

    async def services(self, *, limit: int = 100) -> list[dict]:
        """Verkaufbare Leistungen (Dienstleistungen) - zum Auswählen im Event, statt Nummern zu tippen."""
        try:
            data = await self._get("/products", {"mode": 2, "sortfield": "t.label", "sortorder": "ASC", "limit": int(limit)})
        except DolibarrError as exc:
            if exc.kind == "not_found":   # leere Liste
                return []
            raise
        return data if isinstance(data, list) else []

    async def invoice(self, invoice_id: int) -> dict:
        data = await self._get(f"/invoices/{int(invoice_id)}")
        if not isinstance(data, dict) or "id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def invoices_by_ref_ext(self, ref_ext: str) -> list[dict]:
        """Gibt es den Beleg zu diesem Auftrag schon? Der Schutz vor Doppelrechnungen nach einem Abbruch."""
        clean = str(ref_ext or "").replace("'", "")
        try:
            data = await self._get("/invoices", {"sqlfilters": f"(t.ref_ext:=:'{clean}')", "limit": 5})
        except DolibarrError as exc:
            if exc.kind == "not_found":
                return []
            raise
        return data if isinstance(data, list) else []

    async def invoice_payments(self, invoice_id: int) -> list[dict]:
        """Die in Dolibarr gebuchten Zahlungen eines Belegs (#321) - Betrag, Tag, Art. Nur lesen."""
        try:
            data = await self._get(f"/invoices/{int(invoice_id)}/payments")
        except DolibarrError as exc:
            if exc.kind == "not_found":
                return []
            raise
        return [row for row in data if isinstance(row, dict)] if isinstance(data, list) else []

    async def credit_notes_of(self, invoice_id: int) -> list[dict]:
        """Gutschriften, die in Dolibarr auf diesen Beleg verweisen (`fk_facture_source`, Art 2). „Keine gefunden“ sagt Dolibarr
        mit 404 und Fehlertext; ein 404 ohne Text (die Seite eines Proxys davor) beweist nichts und ist ein Lesefehler (#2250)."""
        try:
            data = await self._get("/invoices", {"sqlfilters": f"(t.fk_facture_source:=:{int(invoice_id)})", "limit": 20})
        except DolibarrError as exc:
            if exc.kind == "not_found" and exc.detail is not None:
                return []
            raise
        return [row for row in data if isinstance(row, dict) and str(row.get("type")) == "2"] if isinstance(data, list) else []

    @staticmethod
    def _invoice_file(ref: str) -> str:
        """`<Nummer>/<Nummer>.pdf` - so legt Dolibarr das Hauptdokument eines Belegs ab. Nur Zeichen einer Belegnummer."""
        clean = "".join(ch for ch in str(ref or "") if ch.isalnum() or ch in "._-")
        if not clean:
            raise DolibarrError("not_found", 404)
        return f"{clean}/{clean}.pdf"

    async def invoice_document(self, ref: str) -> dict:
        """Das PDF eines Belegs über Dolibarrs Dokument-API (#320) - für Belege ohne Mitglied.

        Der Download liegt unter `GET /documents/download` (#840): `GET /documents` ist die Dateiliste eines Objekts und
        verlangt `id` oder `ref` - ohne antwortet Dolibarr mit 400. Fehlt die Datei, kommt 404.
        Ob der Beleg der Person gehört, hat der Aufrufer vorher entschieden; hier zählt nur die Nummer."""
        data = await self._get("/documents/download", {"modulepart": "facture", "original_file": self._invoice_file(ref)})
        if not isinstance(data, dict) or "content" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def build_invoice_pdf(self, ref: str, *, template: str = "", lang: str = "") -> dict:
        """Das PDF eines Belegs in Dolibarr erzeugen (#840): `PUT /documents/builddoc`.

        Die Oberfläche baut es beim Freigeben selbst, die Schnittstelle nicht. Leere Vorlage = die des Belegs (sonst die
        Vorgabe für Rechnungen), leere Sprache = die des Website-Benutzers in Dolibarr. Braucht „Rechnungen
        erstellen/bearbeiten“. Erneut aufgerufen, baut Dolibarr dieselbe Datei neu - kein zweiter Beleg. Die Antwort
        enthält das erzeugte PDF wie der Download."""
        payload = {"modulepart": "facture", "original_file": self._invoice_file(ref), "doctemplate": str(template or ""), "langcode": str(lang or "")}
        data = await self._send("PUT", "/documents/builddoc", payload)
        if not isinstance(data, dict) or "content" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def create_invoice(self, payload: dict) -> int:
        data = await self._send("POST", "/invoices", payload)
        return _as_id(data)

    # ------------------------------------------------ Konditionen (#370): Wörterbücher und Konten
    async def _rows(self, path: str, params: dict) -> list[dict] | None:
        """Eine Liste - oder None, wenn der Website-Benutzer sie nicht lesen darf (dann Nummer tippen)."""
        try:
            data = await self._get(path, params)
        except DolibarrError as exc:
            if exc.kind == "not_found":
                return []
            if exc.kind in ("forbidden", "unauthorized"):
                return None
            raise
        return [row for row in data if isinstance(row, dict)] if isinstance(data, list) else []

    async def payment_terms(self) -> list[dict] | None:
        return await self._rows("/setup/dictionary/payment_terms", {"sortfield": "sortorder", "sortorder": "ASC", "limit": 100, "active": 1})

    async def payment_types(self) -> list[dict] | None:
        return await self._rows("/setup/dictionary/payment_types", {"sortfield": "id", "sortorder": "ASC", "limit": 100, "active": 1})

    async def bank_accounts(self) -> list[dict] | None:
        return await self._rows("/bankaccounts", {"sortfield": "t.rowid", "sortorder": "ASC", "limit": 100})

    async def bank_lines(self, account_id: int, start, end) -> list[dict] | None:
        """Die Bewegungen eines Bankkontos zwischen zwei Tagen (Vorstands-Dashboard, #1694) - nur lesen, Recht „Bankkonten
        einsehen“. Die Tage kommen als ``date`` aus der Website, nie aus dem Browser. Der Filter nennt ``dateo`` ohne
        Kurznamen: Bis Dolibarr 20 liest ``getLines`` ``llx_bank`` ohne Alias ``t``, neuere Versionen mit - ohne Präfix
        geht beides."""
        filters = f"(dateo:>=:'{start.isoformat()}') and (dateo:<=:'{end.isoformat()}')"
        return await self._rows(f"/bankaccounts/{int(account_id)}/lines", {"sqlfilters": filters})

    async def bank_line_links(self, account_id: int, line_id: int) -> list[dict] | None:
        """Die Verknüpfungen einer Kontobewegung (#1694). Eine Umbuchung zwischen zwei Konten verknüpft Dolibarr beidseitig
        mit Art ``banktransfert``; ``url_id`` ist die Gegenbuchung. Anders als ``_rows`` heißt 404 hier „unbekannt“ (None):
        Ältere Dolibarr-Versionen kennen den Endpunkt nicht - eine leere Liste hieße sonst „sicher keine Umbuchung“."""
        try:
            data = await self._get(f"/bankaccounts/{int(account_id)}/lines/{int(line_id)}/links", {})
        except DolibarrError as exc:
            if exc.kind in ("not_found", "forbidden", "unauthorized"):
                return None
            raise
        return [row for row in data if isinstance(row, dict)] if isinstance(data, list) else []

    async def bank_account(self, account_id: int) -> dict:
        """Ein Bankkonto mit Kontoinhaber, IBAN und BIC (#1244) - nur lesen, Recht „Bankkonten einsehen“. Ohne
        Wiederholung und mit kurzer Wartezeit: Es hängt an der Rechnungsliste, die soll eine gestörte Antwort nicht aufhalten."""
        data = await self._request("GET", f"/bankaccounts/{int(account_id)}", retries=0, timeout=ACCOUNT_TIMEOUT_SECONDS)
        if not isinstance(data, dict) or "id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def validate_invoice(self, invoice_id: int) -> dict:
        data = await self._send("POST", f"/invoices/{int(invoice_id)}/validate", {"idwarehouse": 0, "notrigger": 0})
        return data if isinstance(data, dict) else {}

    async def add_invoice_payment(self, invoice_id: int, payload: dict) -> int:
        """Eine Zahlung auf einen freigegebenen Beleg (#2633) - Dolibarr bucht den ganzen offenen Rest. Ohne Wiederholung;
        wer erneut versucht, liest vorher die Zahlungen."""
        return _as_id(await self._send("POST", f"/invoices/{int(invoice_id)}/payments", payload))

    # ------------------------------------------------ Lager (#2655): Bestand der Getränke-Strichliste
    # Lesen braucht „Warenlager und Lagerbestände einsehen“ (dazu „Produkte/Leistungen einsehen“), Buchen über die
    # Schnittstelle „Warenlager erstellen/bearbeiten“ (``POST /stockmovements`` prüft ``stock->creer``, nicht das Recht für
    # Lagerbewegungen). Geschrieben wird nur eine Lagerbewegung je Strich bzw. Rücknahme - mit dem Schreib-Schlüssel, ohne
    # Wiederholung; wer erneut sendet, sieht vorher über den Code nach.

    async def warehouses(self) -> list[dict]:
        """Alle Lager, nach Namen. Ohne Recht 403 (``forbidden``), Dolibarr antwortet 404 auf eine leere Liste."""
        rows = await self._rows("/warehouses", {"sortfield": "t.ref", "sortorder": "ASC", "limit": 100})
        if rows is None:
            raise DolibarrError("forbidden", 403)
        return rows

    async def product_stock(self, product_id: int, warehouse_id: int) -> float:
        """Der Lagerstand eines Produkts in einem Lager (``real``). Dolibarr löscht die Lagerzeile, sobald der Stand 0 ist
        (``MouvementStock::_create``); dann antworten Versionen bis 19 mit 404 „No stock found“, ab 20 mit
        ``{"stock_warehouses": []}`` - beides ist 0. Ein 404 ohne Fehlertext von Dolibarr (Proxy, falsche Adresse) ist
        **kein** Bestand 0, sondern bleibt ``not_found``; ebenso ein unbekanntes Produkt („Product not found“)."""
        try:
            data = await self._get(f"/products/{int(product_id)}/stock", {"selected_warehouse_id": int(warehouse_id)})
        except DolibarrError as exc:
            message = str((exc.detail or {}).get("message") or "").lower()
            if exc.kind == "not_found" and exc.detail is not None and "product" not in message:
                return 0.0
            raise
        rows = data.get("stock_warehouses") if isinstance(data, dict) else None
        if rows == []:
            # PHP schreibt ein leeres Feld als Liste: keine Lagerzeile in diesem Lager.
            return 0.0
        if not isinstance(rows, dict):
            raise DolibarrError("invalid_response", 200)
        row = rows.get(str(int(warehouse_id)))
        if not isinstance(row, dict):
            return 0.0
        try:
            return float(row.get("real") or 0)
        except (TypeError, ValueError) as exc:
            raise DolibarrError("invalid_response", 200) from exc

    async def stock_movements_by_code(self, code: str) -> list[dict]:
        """Gibt es die Lagerbewegung mit diesem Code schon? Der Schutz vor Doppelbuchungen nach einer verlorenen Antwort.

        „Nicht da“ heißt nur: eine leere Liste (Dolibarr ab 20) oder 404 **mit** Dolibarr-Fehlertext (bis 19, „No stock
        movement found“) - wie ``_draft_is_gone`` bei den Rechnungen. Alles Unklare (404 ohne Fehlertext, keine Liste, Zeilen
        ohne oder mit fremdem Code - der Filter wurde dann nicht angewandt) ist ``invalid_response``/``not_found``: der
        Aufrufer bucht dann nie ein zweites Mal."""
        clean = re.sub(r"[^A-Za-z0-9_-]", "", str(code or ""))
        if not clean:
            raise DolibarrError("invalid_response")
        try:
            data = await self._get("/stockmovements", {"sqlfilters": f"(t.inventorycode:=:'{clean}')", "limit": 5})
        except DolibarrError as exc:
            if exc.kind == "not_found" and exc.detail is not None:
                return []
            raise
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        if any(not isinstance(row, dict) or str(row.get("inventorycode") or "").casefold() != clean.casefold() for row in data):
            raise DolibarrError("invalid_response", 200)
        return data

    async def create_stock_movement(self, *, product_id: int, warehouse_id: int, qty: int, code: str, label: str) -> int:
        """Eine Lagerbewegung buchen: ``qty`` −1 nimmt ab, +1 legt zurück. Der Code macht sie wiederfindbar."""
        payload = {"product_id": int(product_id), "warehouse_id": int(warehouse_id), "qty": int(qty),
                   "movementcode": re.sub(r"[^A-Za-z0-9_-]", "", str(code or ""))[:120], "movementlabel": str(label or "")[:120]}
        return _as_id(await self._send("POST", "/stockmovements", payload))

    # ------------------------------------------------ feste Lesewege
    async def status(self) -> dict:
        try:
            data = await self._get("/vereine/status")
        except DolibarrError as exc:
            if exc.kind != "not_found":
                raise
            # 404 auf dem Status-Weg heißt nie „kein Mitglied“. Gibt es die API überhaupt?
            raise DolibarrError(await self._why_no_status(), 404) from exc
        if not isinstance(data, dict) or "api_version" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def _why_no_status(self) -> str:
        """Fehlt Dolibarrs API ganz - oder nur die Schnittstelle des Vereinsmoduls?"""
        try:
            await self._get("/status")
        except DolibarrError as exc:
            # Dolibarrs eigener Status-Weg braucht Rechte, die der Website-Benutzer nicht hat:
            # 401/403 beweisen, dass die API da ist.
            return "vereine_missing" if exc.kind in ("unauthorized", "forbidden") else "api_missing"
        return "vereine_missing"

    # ------------------------------------------------ Beitrittsantrag (#328)
    async def application_form(self) -> dict:
        """Welche Felder der Antrag verlangt - Pflichtfelder und eigene Felder des Vereins."""
        data = await self._get("/vereine/applicationform")
        if not isinstance(data, dict) or "required" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def membership_fees(self) -> list[dict]:
        """Mitgliedsarten mit Beitrag, wie „Mitglied werden“ sie zeigt."""
        data = await self._get("/vereine/membershipfees")
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def consent_texts(self) -> list[dict]:
        """Die Einwilligungstexte in ihrer neuesten Version - direkt vor dem Formular lesen."""
        data = await self._get("/vereine/consents")
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def submit_application(self, payload: dict) -> dict:
        """Ohne Wiederholung durch den Client: die external_id macht ein zweites Senden ungefährlich,
        aber das entscheidet der Aufrufer (Job), nicht eine stille Schleife."""
        data = await self._send("POST", "/vereine/applications", payload)
        if not isinstance(data, dict) or "id" not in data or "status" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def application_state(self, external_id: str) -> dict:
        data = await self._get(f"/vereine/applications/{quote(str(external_id), safe='')}")
        if not isinstance(data, dict) or "status" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def withdraw_application(self, external_id: str) -> dict:
        data = await self._send("POST", f"/vereine/applications/{quote(str(external_id), safe='')}/withdraw", {})
        if not isinstance(data, dict) or "status" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    # ------------------------------------------------ Einwilligungen (#329)
    async def member_consents(self, member_id: int) -> list[dict]:
        """Der Stand je Zweck für dieses Mitglied - mit erteilter und aktueller Textversion."""
        data = await self._get(f"/vereine/members/{int(member_id)}/consents")
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def my_consents(self, who: dict) -> list[dict]:
        """Die eigenen Einwilligungen über die Bindung oder die Mitgliedsnummer (#1537) - das Modul prüft selbst, für
        wen die Website spricht. Dasselbe Format wie `member_consents`; entschieden wird nur über `decide_consent`."""
        data = await self._get("/vereine/me/consents", dict(who))
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def decide_consent(self, member_id: int, payload: dict) -> dict:
        """Zustimmen oder widerrufen - ohne Wiederholung durch den Client; die `reference` macht den
        Auftrag wiederholbar, falls der Aufrufer es noch einmal versucht."""
        data = await self._send("POST", f"/vereine/members/{int(member_id)}/consents", payload)
        if not isinstance(data, dict) or "state" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def organization(self) -> dict:
        """Der Verein für Impressum und Vereinsseite (#326): Name, ZVR, Behörde, Anschrift, Kontakt, Gründung, Zweck."""
        data = await self._get("/vereine/organization")
        if not isinstance(data, dict) or "name" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def board(self) -> list[dict]:
        """Funktionen mit heutigen Inhabern; Namen nur, wo die Website sie zeigen darf (sonst null)."""
        data = await self._get("/vereine/board")
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def statutes(self) -> dict:
        """Die Statuten, wie der Verein sie im Modul für die Öffentlichkeit freigibt (#326 Teil 3): Stand,
        geltende Fassung und alle beschlossenen Fassungen - nie der Entwurf. Ein älteres Modul antwortet 404."""
        data = await self._get("/vereine/statutes")
        if not isinstance(data, dict) or "state" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def statute_pdf(self, version_id: int) -> dict:
        """Das PDF einer freigegebenen Fassung, base64 mit Prüfsumme - unbekannte Fassungen antworten 404."""
        data = await self._get(f"/vereine/statutes/{int(version_id)}/pdf")
        if not isinstance(data, dict) or "content" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    # ------------------------------------------------ Persönlicher Zugriff (#324): Bindung je Person, Dokumente
    async def claim_identity(self, subject: str, code: str) -> dict:
        """Einladungscode einlösen - bindet die Kennung der Website (die Konto-ID) an das Mitglied. Ohne
        Wiederholung: ein Code gilt genau einmal, ein zweiter Versuch hieße „schon eingelöst“."""
        data = await self._request("POST", "/vereine/identities/claim", params={"subject": subject, "code": code}, key=self._write_key, retries=0)
        if not isinstance(data, dict) or "subject" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def identity(self, subject: str) -> dict:
        """Die Bindung der Person: Mitglied oder Antrag, Fähigkeiten, Nachweis."""
        data = await self._get("/vereine/identities/me", {"subject": subject})
        if not isinstance(data, dict) or "subject" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    # `who` sagt, für wen die Website spricht: {"subject": …} über die Bindung per Einladungscode oder ab
    # Vereine 1.4.0 {"member_id": …} über die bestätigte Zuordnung (#531) - das Modul prüft beides selbst.
    async def my_documents(self, who: dict) -> list[dict]:
        """Was der Verein für diese Person veröffentlicht hat - das Modul prüft die Bindung selbst."""
        data = await self._get("/vereine/me/documents", dict(who))
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def my_document_pdf(self, who: dict, document_id: int, revision: int | None = None) -> dict:
        params: dict = dict(who)
        if revision:
            params["revision"] = int(revision)
        data = await self._get(f"/vereine/me/documents/{int(document_id)}/pdf", params)
        if not isinstance(data, dict) or "content" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    # Dokumente als Datei (#849, Vereine ab 1.3.0): dieselben Bytes wie `…/pdf`, ohne base64.
    FILE_STATUSES = (200, 206, 304, 416)
    FILE_HEADERS = ("ETag", "Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Content-Disposition")
    FORWARD_HEADERS = ("If-None-Match", "Range", "If-Range")

    async def document_file(self, document_id: int, who: dict | None = None, *, revision: int | None = None, conditional: dict | None = None) -> dict:
        """Ein Dokument als Datei: `me/documents/{id}/file` mit `who`, sonst das öffentliche. Reicht `If-None-Match`,
        `Range` und `If-Range` durch; Antwort mit Status (200, 206, 304, 416), Bytes und den Kopfzeilen der Datei
        (ETag = Prüfsumme aus dem Katalog). Wer die Datei bekommen darf, prüft das Modul vor jedem Byte und vor einem
        304 - Fehler kommen wie immer als DolibarrError."""
        path = f"/vereine/me/documents/{int(document_id)}/file" if who else f"/vereine/documents/{int(document_id)}/file"
        params: dict = dict(who or {})
        if revision:
            params["revision"] = int(revision)
        return await self._file_get(path, params, conditional, accept="application/pdf, application/json")

    async def _file_get(self, path: str, params: dict | None, conditional: dict | None, *, accept: str) -> dict:
        """Eine Datei holen (Dokumente #849, Partnerbilder #880): Status 200, 206, 304 oder 416 mit Bytes und Kopfzeilen;
        Fehler wie immer als DolibarrError, mit denselben Wiederholungen wie die JSON-Wege."""
        forward = {name: str(value) for name, value in (conditional or {}).items() if name in self.FORWARD_HEADERS and value}
        url = f"{self.base_url}/api/index.php{path}"
        headers = {"DOLAPIKEY": self._key, "Accept": accept, **forward}
        attempts = len(RETRY_PAUSES) + 1
        last_kind, last_status = "unavailable", None
        for attempt in range(attempts):
            try:
                async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=False, transport=_transport) as cli:
                    response = await cli.get(url, params=params or None, headers=headers)
            except httpx.HTTPError as exc:
                last_kind, last_status = network_error_kind(exc), None
                logger.warning("[dolibarr] %s nicht erreichbar: %s (%s)", path, type(exc).__name__, last_kind)
                if last_kind in NO_RETRY_KINDS:
                    break
            else:
                if response.status_code in self.FILE_STATUSES:
                    return {"status": response.status_code, "content": response.content if response.status_code in (200, 206) else b"",
                            "headers": {name: response.headers.get(name) for name in self.FILE_HEADERS if response.headers.get(name)}}
                if response.status_code in STATUS_KINDS:
                    raise DolibarrError(STATUS_KINDS[response.status_code], response.status_code, _error_detail(response))
                if 300 <= response.status_code < 400:
                    raise DolibarrError("redirect", response.status_code)
                logger.warning("[dolibarr] %s antwortet mit %s", path, response.status_code)
                last_kind, last_status = "unavailable", response.status_code
                if response.status_code not in RETRY_STATUS:
                    break
            if attempt < attempts - 1:
                await asyncio.sleep(RETRY_PAUSES[min(attempt, len(RETRY_PAUSES) - 1)])
        raise DolibarrError(last_kind, last_status)

    async def partners(self) -> list[dict]:
        """Partner und Sponsoren für die Website mit ihren Bildern (#880, Vereine 1.9.0) - nie Kontaktdaten."""
        data = await self._get("/vereine/partners")
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def partner_image(self, partner_id: int, kind: str, variant: str, *, etag: str | None = None) -> dict:
        """Ein Bild eines Partners als Datei (#880): Logo oder Banner, hell oder dunkel; ETag = Prüfsumme."""
        if kind not in ("logo", "banner") or variant not in ("light", "dark"):
            raise DolibarrError("bad_request", 400)
        conditional = {"If-None-Match": f'"{etag}"'} if etag else None
        return await self._file_get(f"/vereine/partners/{int(partner_id)}/images/{kind}/{variant}", None, conditional,
                                    accept="image/png, image/jpeg, image/webp, application/json")

    async def public_documents(self) -> list[dict]:
        """Was der Verein für die Öffentlichkeit veröffentlicht hat - ohne Bindung."""
        data = await self._get("/vereine/documents")
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def public_document_pdf(self, document_id: int, revision: int | None = None) -> dict:
        params: dict = {"revision": int(revision)} if revision else {}
        data = await self._get(f"/vereine/documents/{int(document_id)}/pdf", params or None)
        if not isinstance(data, dict) or "content" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    # ------------------------------------------------ Eigene Daten und Austritt (#329 Teil 2), über die Bindung
    async def my_profile(self, who: dict) -> dict:
        """Die eigenen Daten der Person mit `version` (Stand der Kontaktdaten) und `direct` (sofort übernommen)."""
        data = await self._get("/vereine/me/profile", dict(who))
        if not isinstance(data, dict) or "version" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def my_profile_requests(self, who: dict) -> list[dict]:
        """Eigene Änderungswünsche und Kündigung mit Stand - nie die Notizen des Vorstands."""
        data = await self._get("/vereine/me/profile/changes", dict(who))
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def request_profile_change(self, who: dict, payload: dict) -> dict:
        """Kontaktdaten ändern lassen - mit `external_id` wiederholbar, ohne Wiederholung durch den Client."""
        data = await self._request("POST", "/vereine/me/profile/changes", params=dict(who), payload=payload, key=self._write_key, retries=0)
        if not isinstance(data, dict) or "external_id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def request_exit(self, who: dict, payload: dict) -> dict:
        """Den Austritt erklären; den letzten Tag ergibt die Kündigungsregel des Vereins, nie die Website."""
        data = await self._request("POST", "/vereine/me/exit", params=dict(who), payload=payload, key=self._write_key, retries=0)
        if not isinstance(data, dict) or "external_id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    # ------------------------------------------------ Versammlungen und Abstimmungen (#327), über die Bindung
    async def my_meetings(self, who: dict) -> list[dict]:
        """Sitzungen, zu denen die Person eingeladen ist (Fähigkeit meetings) - nie eine nur wegen der Mitgliedschaft."""
        data = await self._get("/vereine/me/meetings", dict(who))
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def respond_meeting(self, who: dict, meeting_id: int, payload: dict) -> dict:
        """Zu- oder Absage; die Sitzung danach."""
        data = await self._request("PUT", f"/vereine/me/meetings/{int(meeting_id)}/response", params=dict(who), payload=payload, key=self._write_key, retries=0)
        if not isinstance(data, dict) or "id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def submit_motion(self, who: dict, meeting_id: int, payload: dict) -> dict:
        """Antrag zur Tagesordnung - mit `external_id` wiederholbar."""
        data = await self._request("POST", f"/vereine/me/meetings/{int(meeting_id)}/motions", params=dict(who), payload=payload, key=self._write_key, retries=0)
        if not isinstance(data, dict) or "external_id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def my_ballots(self, who: dict) -> list[dict]:
        """Abstimmungen der Versammlungen mit Einladung, ab der Freigabe (Fähigkeit votes)."""
        data = await self._get("/vereine/me/ballots", dict(who))
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def cast_vote(self, who: dict, ballot_id: int, payload: dict) -> dict:
        """Eine Stimme mit einem Stimmrecht - dieselbe `external_id` ist dieselbe Stimme; nie wiederholt."""
        data = await self._request("POST", f"/vereine/me/ballots/{int(ballot_id)}/votes", params=dict(who), payload=payload, key=self._write_key, retries=0)
        if not isinstance(data, dict) or "id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    # ------------------------------------------------ Einlass bei der Generalversammlung (#845, Vereine ab 1.7)
    async def admit(self, meeting_id: int, member_id: int, who: dict, *, external_id: str) -> dict:
        """„Anwesend“ im Namen des Vorstandsmitglieds ``who``. Dieselbe Kennung gibt dieselbe Antwort - darum darf
        ein abgebrochener Aufruf wiederholt werden."""
        data = await self._request("PUT", f"/vereine/meetings/{int(meeting_id)}/attendance/{int(member_id)}", params=dict(who),
                                   payload={"external_id": external_id}, key=self._write_key)
        if not isinstance(data, dict) or "state" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def admit_undo(self, meeting_id: int, member_id: int, who: dict, *, external_id: str, reason: str) -> dict:
        """Einlass zurücknehmen, mit Grund - steht in Dolibarr auf der Sitzung."""
        data = await self._request("DELETE", f"/vereine/meetings/{int(meeting_id)}/attendance/{int(member_id)}",
                                   params={**dict(who), "external_id": external_id, "reason": reason}, key=self._write_key)
        if not isinstance(data, dict) or "state" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    # ------------------------------------------------ Veranstaltungen und Helferdienste (#331), über die Bindung
    async def my_events(self, who: dict) -> list[dict]:
        """Veranstaltungen ab heute mit Helferdiensten und eigenem Stand (Fähigkeit events)."""
        data = await self._get("/vereine/me/events", dict(who))
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def request_shift(self, who: dict, event_id: int, shift_id: int) -> dict:
        """Helferdienst anfragen - der Vorstand bestätigt in Dolibarr; nochmal anfragen ändert nichts."""
        data = await self._request("PUT", f"/vereine/me/events/{int(event_id)}/shifts/{int(shift_id)}", params=dict(who), key=self._write_key, retries=0)
        if not isinstance(data, dict) or "id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def withdraw_shift(self, who: dict, event_id: int, shift_id: int) -> dict:
        """Eine noch nicht bestätigte Anfrage zurückziehen."""
        data = await self._request("DELETE", f"/vereine/me/events/{int(event_id)}/shifts/{int(shift_id)}", params=dict(who), key=self._write_key, retries=0)
        if not isinstance(data, dict) or "id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def my_statutes(self, who: dict) -> dict:
        """Die Statuten, wie der Verein sie für Mitglieder freigibt - über die Bindung (Fähigkeit `documents`)."""
        data = await self._get("/vereine/me/statutes", dict(who))
        if not isinstance(data, dict) or "state" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def my_statute_pdf(self, who: dict, version_id: int) -> dict:
        data = await self._get(f"/vereine/me/statutes/{int(version_id)}/pdf", dict(who))
        if not isinstance(data, dict) or "content" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    # ------------------------------------------------ Teilnahmen in der Akte (#847, Vereine ab 1.8), Recht „Teilnahmen erfassen“
    async def report_participation(self, member_id: int, payload: dict) -> dict:
        """Eine Teilnahme melden. Dieselbe `external_id` mit demselben Inhalt ist derselbe Eintrag; anderer Inhalt: 409."""
        data = await self._request("POST", f"/vereine/members/{int(member_id)}/participations", payload=payload, key=self._write_key, retries=0)
        if not isinstance(data, dict) or "external_id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def withdraw_participation(self, member_id: int, external_id: str) -> dict:
        """Eine eigene Meldung zurücknehmen - 404, wenn es sie nicht (mehr) gibt."""
        data = await self._request("DELETE", f"/vereine/members/{int(member_id)}/participations/{quote(str(external_id), safe='')}",
                                   key=self._write_key, retries=0)
        if not isinstance(data, dict) or "deleted" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    # ------------------------------------------------ Website-Profil je Mitglied (#255, Vereine ab 1.1)
    async def member_profile(self, member_id: int) -> dict:
        """Was der Verein in Dolibarr am Website-Profil pflegt - nur mit der dort gewählten Einwilligung
        (`given`), sonst nur deren Name."""
        data = await self._get(f"/vereine/members/{int(member_id)}/profile")
        if not isinstance(data, dict) or "given" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def member_photo(self, member_id: int) -> dict:
        """Das Foto der Mitgliedskarte, base64 mit Prüfsumme - 404 ohne Einwilligung oder Foto."""
        data = await self._get(f"/vereine/members/{int(member_id)}/photo")
        if not isinstance(data, dict) or "content" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    # ------------------------------------------------ Konten in der Akte (#846), Fähigkeit accounts
    async def my_accounts(self, who: dict) -> list[dict]:
        """Die Konten der Person: jedes Netzwerk, das der Verein abfragt (`asked`), und jedes mit einem Namen."""
        data = await self._get("/vereine/me/accounts", dict(who))
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def put_my_account(self, who: dict, network: str, payload: dict) -> list[dict]:
        """Name setzen; `confirmed: true` heißt: die Website hat das Konto beim Netzwerk geprüft. Antwort: die Konten danach."""
        data = await self._request("PUT", f"/vereine/me/accounts/{quote(str(network), safe='')}", params=dict(who), payload=payload, key=self._write_key, retries=0)
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def delete_my_account(self, who: dict, network: str) -> list[dict]:
        """Name und Bestätigung entfernen. Antwort: die Konten danach."""
        data = await self._request("DELETE", f"/vereine/me/accounts/{quote(str(network), safe='')}", params=dict(who), key=self._write_key, retries=0)
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    # ------------------------------------------------ Eigenes Website-Profil (#260, Vereine ab 1.2), über die Bindung
    async def my_website_profile(self, who: dict) -> dict:
        """Gamertag, Kurztext, Spiele und Plattformen, wie die Person sie selbst pflegt - plus die Einwilligung."""
        data = await self._get("/vereine/me/website-profile", dict(who))
        if not isinstance(data, dict) or "given" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def put_website_profile(self, who: dict, payload: dict) -> dict:
        """Nur die gesendeten Felder ändern sich; zu lange Werte weist das Modul ab (400)."""
        data = await self._request("PUT", "/vereine/me/website-profile", params=dict(who), payload=payload, key=self._write_key, retries=0)
        if not isinstance(data, dict) or "given" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def member_summary(self, member_id: int) -> dict:
        data = await self._get(f"/vereine/members/{int(member_id)}/summary")
        if not isinstance(data, dict) or "id" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    # ------------------------------------------------ Ehrungen (#848, Vereine ab 1.8)
    async def member_honours(self, member_id: int) -> list[dict]:
        """Nur die Ehrungen, die der Verein veröffentlichen lässt, neueste zuerst - ohne interne Notiz."""
        data = await self._get(f"/vereine/members/{int(member_id)}/honours")
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def my_honours(self, who: dict) -> list[dict]:
        """Alle eigenen Ehrungen mit `publishable` - über die Bindung (Fähigkeit `record`) oder die Mitgliedsnummer."""
        data = await self._get("/vereine/me/honours", dict(who))
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def my_participations(self, who: dict) -> list[dict]:
        """Die eigenen Teilnahmen samt bestätigten Helferdiensten, neueste zuerst (#906) - dieselbe Fähigkeit `record`."""
        data = await self._get("/vereine/me/participations", dict(who))
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return [row for row in data if isinstance(row, dict)]

    async def changes(self, cursor: str = "", *, types: str = "", limit: int = 100) -> dict:
        """Der Änderungsfeed (Recht „Änderungsfeed verfolgen“): nur Art, Kennung, Zustand und Zeitpunkt, nie Inhalte."""
        params: dict = {"limit": max(1, min(int(limit), 500))}
        if cursor:
            params["cursor"] = cursor
        if types:
            params["types"] = types
        data = await self._get("/vereine/changes", params)
        if not isinstance(data, dict) or not isinstance(data.get("events"), list):
            raise DolibarrError("invalid_response", 200)
        return data

    async def lookup_by_email(self, email: str) -> dict:
        return await self._get("/vereine/members/lookup", {"email": str(email or "").strip()})

    async def lookup_by_ref(self, ref: str) -> dict:
        return await self._get("/vereine/members/lookup", {"ref": str(ref or "").strip()})

    async def member_invoices(self, member_id: int, *, page: int = 0) -> list[dict]:
        """Freigegebene Rechnungen des Geschäftspartners des Mitglieds, neueste zuerst (#296)."""
        data = await self._get(f"/vereine/members/{int(member_id)}/invoices", {"limit": PAGE_LIMIT, "page": int(page)})
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return data

    async def member_invoice_pdf(self, member_id: int, invoice_id: int) -> dict:
        """Das PDF einer eigenen Rechnung, base64 - fremde und Entwürfe antworten 404 (#296)."""
        data = await self._get(f"/vereine/members/{int(member_id)}/invoices/{int(invoice_id)}/pdf")
        if not isinstance(data, dict) or "content" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    # ------------------------------------------------ Eigene Rechnungen über die Bindung (#324, Vereine ab 1.4.0)
    async def my_invoices(self, who: dict, *, page: int = 0) -> list[dict]:
        """Die Rechnungen der Person selbst - über die Bindung (Fähigkeit „Rechnungen“) oder die Mitgliedsnummer."""
        data = await self._get("/vereine/me/invoices", {**who, "limit": PAGE_LIMIT, "page": int(page)})
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return data

    async def my_invoice_pdf(self, who: dict, invoice_id: int) -> dict:
        data = await self._get(f"/vereine/me/invoices/{int(invoice_id)}/pdf", dict(who))
        if not isinstance(data, dict) or "content" not in data:
            raise DolibarrError("invalid_response", 200)
        return data

    async def members_page(self, *, page: int, changed_since: str | None = None) -> list[dict]:
        params: dict = {"limit": PAGE_LIMIT, "page": int(page)}
        if changed_since:
            params["changed_since"] = changed_since
        data = await self._get("/vereine/members", params)
        if not isinstance(data, list):
            raise DolibarrError("invalid_response", 200)
        return data
