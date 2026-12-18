import { useState } from "react";
import { ChevronLeft, ChevronRight, FileDown, MonitorSmartphone, ShieldCheck } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";
import { INPUT_CLASS } from "@/components/tls/FormFields";

// Druck-PDFs (#2781): Flyer, Plakat und Stations-Aufsteller druckfertig für die Druckerei (3 mm Beschnitt, CMYK,
// Schriften eingebettet). „Prüfen“ baut alle Fassungen und sagt vorher, was im Druck schwach wird – zu kleines Bild,
// zu kleiner QR-Code, ein QR-Code, der sich nicht lesen lässt, keine Sponsoren. Teil 2: Vorschau als Bild (PNG, eine
// Seite im Endformat) und die Bildschirm-PDF (RGB, ohne Beschnitt) für Mail und Social.

export const EVENT_PRINTS = [
  { key: "flyer-a6", label: "Flyer A6", path: "flyer.pdf?format=a6", preview: "flyer.png?format=a6", pages: 2, aspect: 148 / 105 },
  { key: "flyer-a5", label: "Flyer A5", path: "flyer.pdf?format=a5", preview: "flyer.png?format=a5", pages: 2, aspect: 210 / 148 },
  { key: "poster-a3", label: "Plakat A3", path: "poster.pdf?format=a3", preview: "poster.png?format=a3", pages: 1, aspect: 420 / 297 },
  { key: "poster-a2", label: "Plakat A2", path: "poster.pdf?format=a2", preview: "poster.png?format=a2", pages: 1, aspect: 594 / 420 },
];

export const TOURNAMENT_PRINTS = [
  { key: "poster-a3", label: "Plakat A3", path: "poster.pdf?format=a3", preview: "poster.png?format=a3", pages: 1, aspect: 420 / 297 },
  { key: "poster-a2", label: "Plakat A2", path: "poster.pdf?format=a2", preview: "poster.png?format=a2", pages: 1, aspect: 594 / 420 },
  // Eine Seite je Station - die Zahl reicht die Seite herein (``stationCount``).
  { key: "stations", label: "Stations-Aufsteller A4 quer", path: "stations.pdf", preview: "stations.png", pages: null, aspect: 210 / 297 },
];

const PREVIEW_WIDTH = 600;

function withQuery(path, params) {
  const query = new URLSearchParams(params).toString();
  return query ? `${path}${path.includes("?") ? "&" : "?"}${query}` : path;
}

export function screenPath(item) {
  return withQuery(item.path, { screen: "true" });
}

export function previewPath(item, page, version = 0) {
  return withQuery(item.preview, { page: String(page), ...(version ? { v: String(version) } : {}) });
}

function pageLabel(item, page) {
  if (item.key === "stations") return `Aufsteller ${page}`;
  if (item.pages === 2) return page === 1 ? "Vorderseite" : "Rückseite";
  return "";
}

export function printBase(kind, id) {
  return `/exports/${kind === "event" ? "events" : "tournaments"}/${encodeURIComponent(id)}/print`;
}

// Die Downloads sind echte Links (die Sitzung reist als Cookie mit) - auf dieselbe Adresse wie der API-Client.
function apiRoot() {
  return String(api?.defaults?.baseURL || "/api").replace(/\/+$/, "");
}

export function PrintPdfPanel({ kind, id, items, testId = "print-pdfs", version = 0, stationCount = 0, settingsHint = false }) {
  const base = printBase(kind, id);
  const [check, setCheck] = useState(null);
  const [previewKey, setPreviewKey] = useState("");
  const [page, setPage] = useState(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function runCheck() {
    setBusy(true);
    setError("");
    try {
      const { data } = await api.get(`${base}/check`);
      setCheck(data);
    } catch (err) {
      setError(formatRequestError(err, "Die Prüfung ging nicht."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3" data-testid={testId}>
      <p className="tls-type-small text-white/60">
        Druckfertig für die Druckerei: Endformat plus 3 mm Beschnitt, CMYK, Schriften eingebettet.{" "}
        {settingsHint
          ? "Bild, Texte und Sponsoren kommen aus den Druck-Einstellungen, sonst aus den Angaben oben – erst speichern, dann herunterladen."
          : "Bild, Texte und Sponsoren kommen aus den Angaben oben – erst speichern, dann herunterladen."}
      </p>
      <div className="flex flex-wrap gap-2">
        {items.map((item) => (
          <a
            key={item.key}
            href={`${apiRoot()}${base}/${item.path}`}
            target="_blank"
            rel="noreferrer"
            data-testid={`${testId}-${item.key}`}
            className="tls-btn tls-btn--secondary inline-flex items-center gap-1.5 rounded-sm px-3 py-2 tls-type-label"
          >
            <FileDown className="w-3.5 h-3.5" aria-hidden="true" /> {item.label}
          </a>
        ))}
        <button
          type="button"
          onClick={runCheck}
          disabled={busy}
          data-testid={`${testId}-check`}
          className="tls-btn tls-btn--quiet inline-flex items-center gap-1.5 rounded-sm px-3 py-2 tls-type-label disabled:opacity-50"
        >
          <ShieldCheck className="w-3.5 h-3.5" aria-hidden="true" /> {busy ? "Prüfe …" : "Druck prüfen"}
        </button>
      </div>
      <PrintPreview base={`${apiRoot()}${base}`} items={items} testId={testId} version={version}
        stationCount={stationCount} selected={previewKey} page={page}
        onSelect={(key) => { setPreviewKey(key); setPage(1); }} onPage={setPage} />
      {error && <p role="alert" className="tls-type-small text-live" data-testid={`${testId}-error`}>{error}</p>}
      {check && (
        <div className="space-y-2 border border-white/10 rounded-sm p-3" role="status" data-testid={`${testId}-result`}>
          {check.warnings.length === 0 ? (
            <p className="tls-type-small text-ok" data-testid={`${testId}-ok`}>Alle Fassungen sind druckfertig.</p>
          ) : (
            <ul className="space-y-1" data-testid={`${testId}-warnings`}>
              {check.warnings.map((warning) => (
                <li key={warning} className="tls-type-small text-warn wrap-break-word">{warning}</li>
              ))}
            </ul>
          )}
          {check.hints.length > 0 && (
            <ul className="space-y-1" data-testid={`${testId}-hints`}>
              {check.hints.map((hint) => <li key={hint} className="tls-type-small text-white/60 wrap-break-word">{hint}</li>)}
            </ul>
          )}
          {check.sponsors.length > 0 && (
            <p className="tls-type-small text-white/60 wrap-break-word" data-testid={`${testId}-sponsors`}>
              Sponsoren auf dem Druck: {check.sponsors.join(", ")}
            </p>
          )}
          <p className="tls-type-small text-white/45 break-all" data-testid={`${testId}-qr`}>
            {check.qr_ok === false ? "QR-Code prüfen – " : check.qr_ok ? "QR-Code gelesen, führt zu " : "QR-Code führt zu "}{check.url}
          </p>
        </div>
      )}
    </div>
  );
}

function PrintPreview({ base, items, testId, version, stationCount, selected, page, onSelect, onPage }) {
  const item = items.find((entry) => entry.key === selected && entry.preview);
  const pages = item ? (item.pages ?? Math.max(stationCount, 1)) : 0;
  const label = item ? pageLabel(item, page) : "";
  return (
    <div className="space-y-2" data-testid={`${testId}-preview`}>
      <div className="flex flex-wrap items-end gap-2">
        <label className="block min-w-0">
          <span className="tls-type-label text-white/60 block mb-1">Vorschau</span>
          <select value={selected} onChange={(event) => onSelect(event.target.value)} className={INPUT_CLASS}
            data-testid={`${testId}-preview-select`}>
            <option value="">Keine Vorschau</option>
            {items.filter((entry) => entry.preview).map((entry) => <option key={entry.key} value={entry.key}>{entry.label}</option>)}
          </select>
        </label>
        {item && (
          <a href={`${base}/${screenPath(item)}`} target="_blank" rel="noreferrer" data-testid={`${testId}-screen`}
            className="tls-btn tls-btn--quiet inline-flex items-center gap-1.5 rounded-sm px-3 py-2 tls-type-label">
            <MonitorSmartphone className="w-3.5 h-3.5" aria-hidden="true" /> Bildschirm-PDF (Mail, Social)
          </a>
        )}
      </div>
      {item && (
        <figure className="space-y-2">
          <img
            key={`${item.key}-${page}-${version}`}
            src={`${base}/${previewPath(item, page, version)}`}
            alt={`Vorschau ${item.label}${label ? `, ${label}` : ""}`}
            width={PREVIEW_WIDTH}
            height={Math.round(PREVIEW_WIDTH * item.aspect)}
            loading="lazy"
            data-testid={`${testId}-preview-image`}
            className="w-full max-w-sm h-auto rounded-sm border border-white/10 bg-[#0A0A0A]"
          />
          {pages > 1 && (
            <figcaption className="flex items-center gap-2">
              <button type="button" onClick={() => onPage(Math.max(1, page - 1))} disabled={page <= 1}
                aria-label="Vorherige Seite" data-testid={`${testId}-preview-prev`}
                className="tls-btn tls-btn--quiet inline-flex items-center rounded-sm px-2 py-1.5 disabled:opacity-40">
                <ChevronLeft className="w-4 h-4" aria-hidden="true" />
              </button>
              <span className="tls-type-small text-white/60 tabular-nums" data-testid={`${testId}-preview-page`}>
                Seite {page} von {pages}{label ? ` · ${label}` : ""}
              </span>
              <button type="button" onClick={() => onPage(Math.min(pages, page + 1))} disabled={page >= pages}
                aria-label="Nächste Seite" data-testid={`${testId}-preview-next`}
                className="tls-btn tls-btn--quiet inline-flex items-center rounded-sm px-2 py-1.5 disabled:opacity-40">
                <ChevronRight className="w-4 h-4" aria-hidden="true" />
              </button>
            </figcaption>
          )}
        </figure>
      )}
    </div>
  );
}
