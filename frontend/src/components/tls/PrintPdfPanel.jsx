import { useState } from "react";
import { FileDown, ShieldCheck } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";

// Druck-PDFs (#2781): Flyer, Plakat und Stations-Aufsteller druckfertig für die Druckerei (3 mm Beschnitt, CMYK,
// Schriften eingebettet). „Prüfen“ baut alle Fassungen und sagt vorher, was im Druck schwach wird – zu kleines Bild,
// zu kleiner QR-Code, keine Sponsoren.

export const EVENT_PRINTS = [
  { key: "flyer-a6", label: "Flyer A6", path: "flyer.pdf?format=a6" },
  { key: "flyer-a5", label: "Flyer A5", path: "flyer.pdf?format=a5" },
  { key: "poster-a3", label: "Plakat A3", path: "poster.pdf?format=a3" },
  { key: "poster-a2", label: "Plakat A2", path: "poster.pdf?format=a2" },
];

export const TOURNAMENT_PRINTS = [
  { key: "poster-a3", label: "Plakat A3", path: "poster.pdf?format=a3" },
  { key: "poster-a2", label: "Plakat A2", path: "poster.pdf?format=a2" },
  { key: "stations", label: "Stations-Aufsteller A4 quer", path: "stations.pdf" },
];

export function printBase(kind, id) {
  return `/exports/${kind === "event" ? "events" : "tournaments"}/${encodeURIComponent(id)}/print`;
}

// Die Downloads sind echte Links (die Sitzung reist als Cookie mit) - auf dieselbe Adresse wie der API-Client.
function apiRoot() {
  return String(api?.defaults?.baseURL || "/api").replace(/\/+$/, "");
}

export function PrintPdfPanel({ kind, id, items, testId = "print-pdfs" }) {
  const base = printBase(kind, id);
  const [check, setCheck] = useState(null);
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
        Druckfertig für die Druckerei: Endformat plus 3 mm Beschnitt, CMYK, Schriften eingebettet. Bild, Texte und
        Sponsoren kommen aus den Angaben oben – erst speichern, dann herunterladen.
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
      {error && <p role="alert" className="tls-type-small text-live" data-testid={`${testId}-error`}>{error}</p>}
      {check && (
        <div className="space-y-2 border border-white/10 rounded-sm p-3" role="status" data-testid={`${testId}-result`}>
          {check.warnings.length === 0 ? (
            <p className="tls-type-small text-ok" data-testid={`${testId}-ok`}>Alle Fassungen sind druckfertig.</p>
          ) : (
            <ul className="space-y-1" data-testid={`${testId}-warnings`}>
              {check.warnings.map((warning) => (
                <li key={warning} className="tls-type-small text-warn break-words">{warning}</li>
              ))}
            </ul>
          )}
          {check.hints.length > 0 && (
            <ul className="space-y-1" data-testid={`${testId}-hints`}>
              {check.hints.map((hint) => <li key={hint} className="tls-type-small text-white/60 break-words">{hint}</li>)}
            </ul>
          )}
          {check.sponsors.length > 0 && (
            <p className="tls-type-small text-white/60 break-words" data-testid={`${testId}-sponsors`}>
              Sponsoren auf dem Druck: {check.sponsors.join(", ")}
            </p>
          )}
          <p className="tls-type-small text-white/45 break-all">QR-Code führt zu {check.url}</p>
        </div>
      )}
    </div>
  );
}
