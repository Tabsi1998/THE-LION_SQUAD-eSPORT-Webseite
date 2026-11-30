import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CreditCard, Eye, FileText } from "lucide-react";
import { toast } from "sonner";
import { api, formatRequestError } from "@/lib/api";
import { gemeinsamLaden, istVerworfen } from "@/lib/gemeinsamLaden";
import { useOptionalAuth } from "@/context/AuthContext";
import { DocumentViewer } from "@/components/tls/DocumentViewer";
import { SkeletonTable } from "@/components/tls/Skeleton";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { TransferLines, TransferQr } from "@/components/tls/InvoiceTransfer";
import { amountLine, dueLine, filterInvoices, invoiceLine, isOpenInvoice, outageText, sourceFilters, sourceLine, splitInvoices, STATE_FILTERS, STATUS_TONES, summaryText } from "@/lib/invoices";

// Meine Rechnungen (#296, #320): eigene Belege aus Dolibarr – offen oben, Archiv darunter, PDF im
// gemeinsamen Betrachter (#325), bezahlen über Dolibarrs Zahlungsseite; der Server prüft im Moment
// des Klicks. Für alle Konten: Nicht-Mitglieder sehen ihre Event- und Turnierrechnungen, jeder Beleg
// trägt seinen Vorgang, Filter nach Quelle und Stand gibt es ab zwei Quellen. Rechnungen gehören zum
// Konto, nicht zum Vereinsbereich (Entscheidung des Betreibers vom 23.09.): dieselbe Tafel steht im
// Profil-Reiter „Rechnungen“ und auf /account/invoices. „Deine Rechnung ist da“ (#841) verlinkt mit
// `?invoice=d-…`: der Beleg öffnet sich gleich im Betrachter, einmal - beim Schließen verschwindet der Zusatz. Offene Rechnungen
// tragen seit #1244 die Angaben für eine Überweisung (Kopieren) und einen Zahlungs-QR-Code für die Banking-App.

// Der Weg zum Kassier (#2131): Kontaktformular mit Thema und Betreff vorbelegt.
const INVOICE_QUESTION = `/contact?topic=invoice&subject=${encodeURIComponent("Frage zu meiner Rechnung")}`;

const TONE_CLASSES = {
  info: "border-[#29B6E8]/50 text-[#29B6E8]",
  warn: "border-warn/60 text-warn",
  ok: "border-ok/40 text-ok",
  muted: "border-white/15 text-white/50",
};

export function InvoicesPanel() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [viewing, setViewing] = useState(null);
  const [source, setSource] = useState("all");
  const [state, setState] = useState("all");
  const [searchParams, setSearchParams] = useSearchParams();
  const wanted = searchParams.get("invoice") || "";
  const opened = useRef("");
  const konto = useOptionalAuth()?.user?.id || "";

  const load = useCallback((event) => {
    // Dieselbe Anfrage wie „Zu tun“ im Rahmen von Mein Bereich (#2059) - nach einer Änderung frisch. Geteilt nur
    // innerhalb des Kontos; die verworfene Antwort eines vorigen Kontos zeigt nichts an.
    gemeinsamLaden("/account/invoices", { frisch: Boolean(event), konto }).then(({ data: result }) => { setData(result); setError(""); })
      .catch((err) => { if (!istVerworfen(err)) setError(formatRequestError(err, "Rechnungen konnten nicht geladen werden.")); });
  }, [konto]);
  useEffect(() => { load(); }, [load]);
  useApiInvalidation(load, ["membership", "account/invoices"]);

  // Aus der Meldung „Deine Rechnung ist da“: den genannten Beleg öffnen, sobald die Liste da ist.
  useEffect(() => {
    if (!wanted || opened.current === wanted || !data?.invoices) return;
    const row = data.invoices.find((item) => item.key === wanted);
    if (!row) return;
    opened.current = wanted;
    setViewing(row);
  }, [wanted, data]);

  const closeViewer = () => {
    setViewing(null);
    if (!wanted) return;
    const next = new URLSearchParams(searchParams);
    next.delete("invoice");
    setSearchParams(next, { replace: true });
  };

  const pay = async (row) => {
    // Der Server prüft im Moment des Klicks (eigener Beleg, noch offen, zulässiges Ziel) und nennt das Ziel.
    try {
      const { data: result } = await api.post(`/account/invoices/${row.key}/pay`);
      if (result?.url) window.location.assign(result.url);
      else toast.error("Die Zahlungsseite konnte nicht geöffnet werden.");
    } catch (err) {
      toast.error(formatRequestError(err, "Bezahlen ist gerade nicht möglich."));
      load();
    }
  };

  const sources = sourceFilters(data);
  const groups = splitInvoices(filterInvoices(data?.invoices, source, state));
  const currency = data?.currency || "EUR";
  const outage = outageText(data);

  return (
    <div data-testid="invoices-panel">
      {error && <div className="mt-6 border border-warn/40 bg-warn/10 rounded-sm p-4 tls-type-small" data-testid="invoices-error">{error}</div>}
      {!data && !error && <SkeletonTable rows={4} columns={4} className="mt-6" label="Lade Belege" />}
      {data && (
        <>
          <div className="mt-6 border border-white/10 bg-[#121212] rounded-sm p-5 tls-type-small text-white/80" data-testid="invoices-summary">{summaryText(data)}</div>
          {outage && <div className="mt-3 border border-warn/40 bg-warn/10 rounded-sm p-4 tls-type-small text-white/80" data-testid="invoices-outage">{outage}</div>}
          {(sources.length > 0 || (data.invoices || []).length > 1) && (
            <div className="mt-5 flex flex-wrap items-center gap-2" data-testid="invoices-filters">
              {sources.map((item) => <Chip key={item.key} active={source === item.key} onClick={() => setSource(item.key)} testId={`invoices-source-${item.key}`}>{item.label}</Chip>)}
              {sources.length > 0 && <span className="w-px h-5 bg-white/10 mx-1" aria-hidden="true" />}
              {STATE_FILTERS.map((item) => <Chip key={item.key} active={state === item.key} onClick={() => setState(item.key)} testId={`invoices-state-${item.key}`}>{item.label}</Chip>)}
            </div>
          )}
          {groups.open.length === 0 && groups.archive.length === 0 && (data.invoices || []).length > 0 && (
            <div className="mt-6 tls-type-small text-white/50" data-testid="invoices-filter-empty">Nichts in dieser Auswahl – ändere den Filter oben.</div>
          )}

          {groups.open.length > 0 && (
            <div className="mt-8">
              <h2 className="tls-type-section mb-3">Offen</h2>
              <div className="space-y-3">{groups.open.map((row) => <InvoiceRow key={row.key} row={row} currency={currency} onView={setViewing} onPay={pay} qr={data.payment_qr === true} />)}</div>
            </div>
          )}
          {groups.archive.length > 0 && (
            <div className="mt-8">
              <h2 className="tls-type-section mb-3">Archiv</h2>
              <div className="space-y-3">{groups.archive.map((row) => <InvoiceRow key={row.key} row={row} currency={currency} onView={setViewing} onPay={pay} qr={data.payment_qr === true} />)}</div>
            </div>
          )}
          <p className="mt-8 tls-type-small text-quiet" data-testid="invoices-help">
            Rechnungen kommen aus der Mitgliederverwaltung des Vereins. Stimmt etwas nicht?{" "}
            <Link to={INVOICE_QUESTION} className="text-[#29B6E8] hover:underline" data-testid="invoices-contact">Schreib dem Kassier</Link>.
          </p>
        </>
      )}
      {viewing && (
        <DocumentViewer
          path={`/account/invoices/${viewing.key}/pdf`}
          downloadPath={`/account/invoices/${viewing.key}/pdf?download=1`}
          title={`${viewing.type_label} ${viewing.ref}`}
          subtitle={amountLine(viewing, currency)}
          onClose={closeViewer}
        />
      )}
    </div>
  );
}

function InvoiceRow({ row, currency, onView, onPay, qr }) {
  // Zahlungs-QR-Code (#1244): nur mit Einstellung und lesbarem Vereinskonto nennt der Server `transfer` - sonst nur „Bezahlen“.
  const transfer = qr && isOpenInvoice(row) ? row.transfer : null;
  if (!transfer) return <InvoiceCard row={row} currency={currency} onView={onView} onPay={onPay} />;
  return (
    <div className="border border-white/10 rounded-sm bg-[#121212] p-4 flex flex-col sm:flex-row gap-4 sm:gap-6" data-testid={`invoice-${row.key}`}>
      <div className="flex-1 min-w-0">
        <InvoiceSummary row={row} currency={currency} onView={onView} onPay={onPay} />
        <TransferLines invoiceKey={row.key} transfer={transfer} />
      </div>
      <TransferQr invoiceKey={row.key} transfer={transfer} />
    </div>
  );
}

function InvoiceCard({ row, currency, onView, onPay }) {
  return (
    <div className="border border-white/10 rounded-sm bg-[#121212] p-4" data-testid={`invoice-${row.key}`}>
      <InvoiceSummary row={row} currency={currency} onView={onView} onPay={onPay} />
    </div>
  );
}

function InvoiceSummary({ row, currency, onView, onPay }) {
  const tone = TONE_CLASSES[STATUS_TONES[row.status] || "muted"];
  return (
    <div className="flex flex-col sm:flex-row sm:items-center gap-3">
      <div className="w-11 h-11 shrink-0 rounded-sm border border-white/10 flex items-center justify-center"><FileText className="w-5 h-5 text-white/60" /></div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="font-bold">{row.ref}</span>
          <span className={`tls-type-label px-2 py-0.5 border rounded-sm ${tone}`}>{row.status_label}</span>
        </div>
        <div className="tls-type-small text-white/55 mt-0.5">{invoiceLine(row)}</div>
        {sourceLine(row) && <div className="tls-type-small text-white/75 mt-0.5" data-testid={`invoice-source-${row.key}`}>{sourceLine(row)}</div>}
        <div className="tls-type-small text-white/85 mt-1">{amountLine(row, currency)}</div>
        {dueLine(row) && <div className="tls-type-small text-white/45">{dueLine(row)}</div>}
      </div>
      <div className="flex gap-2 shrink-0">
        <button type="button" onClick={() => onView(row)} data-testid={`invoice-view-${row.key}`} className="inline-flex items-center gap-2 px-3 py-2 border border-white/15 text-white/80 hover:text-white tls-type-label rounded-sm"><Eye className="w-3.5 h-3.5" /> Ansehen</button>
        {row.can_pay && (
          <button type="button" onClick={() => onPay(row)} data-testid={`invoice-pay-${row.key}`} className="inline-flex items-center gap-2 px-3 py-2 bg-brand text-black tls-type-label rounded-sm"><CreditCard className="w-3.5 h-3.5" /> Bezahlen</button>
        )}
      </div>
    </div>
  );
}

function Chip({ active, onClick, testId, children }) {
  return (
    <button type="button" onClick={onClick} data-testid={testId} aria-pressed={active} className={`px-3 py-1.5 border rounded-sm tls-type-label ${active ? "border-brand/60 text-brand bg-brand/10" : "border-white/15 text-white/55 hover:text-white"}`}>
      {children}
    </button>
  );
}
