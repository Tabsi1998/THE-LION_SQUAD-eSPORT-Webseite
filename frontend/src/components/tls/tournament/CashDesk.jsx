import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Printer, Undo2 } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { centsFromInput, formatCents } from "@/lib/pricing";
import { formatClock } from "@/lib/datetime";
import { dayLabel, dayTotals, differenceText, methodLabel, receiptLabel, receiptLines } from "@/lib/onsiteFees";
import "./cashDesk.css";

// Kasse der Turnierleitung (#2869) im Reiter „Check-in“: wer heute vor Ort bezahlt hat (bar, Karte), was noch offen ist,
// Summen und der Kassenabschluss des Tages. Kassiert wird in der Zeile („Bar“, „Karte“), hier stehen Überblick, Quittung
// zum Drucken und „Zurücknehmen“ – das geht, solange kein Beleg in Dolibarr liegt und der Tag nicht abgeschlossen ist.

export function CashDesk({ tournamentId, title = "", reloadKey = 0, onChanged }) {
  const [cash, setCash] = useState(null);
  const [error, setError] = useState("");
  const [counted, setCounted] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [receipt, setReceipt] = useState(null);
  // Kassenabschluss (QA): erst fragen, dann abschließen; auch ein vergessener Tag lässt sich nachholen.
  const [confirming, setConfirming] = useState(false);
  const [closeDay, setCloseDay] = useState("");

  const load = useCallback(async () => {
    try {
      const { data } = await api.get(`/tournaments/${encodeURIComponent(tournamentId)}/lead/cash`);
      setCash(data);
      setError("");
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail) || "Die Kasse lässt sich gerade nicht laden.");
    }
  }, [tournamentId]);

  useEffect(() => { load(); }, [load, reloadKey]);

  if (error && !cash) return <p className="mt-4 tls-type-small text-warn" data-testid="cash-desk-error">{error}</p>;
  if (!cash) return null;

  const today = cash.today;
  const totals = dayTotals(cash, today);
  const todayPaid = (cash.paid || []).filter((row) => row.day === today);
  const closing = (cash.closings || []).find((row) => row.day === today);
  const countedCents = counted.trim() ? centsFromInput(counted) : null;
  // Offene Tage: vergangene mit Zahlungen ohne Abschluss, dazu heute.
  const openDays = [...(cash.days || []).filter((row) => !row.closed && row.day < today).map((row) => row.day), ...(closing ? [] : [today])];
  const chosenDay = openDays.includes(closeDay) ? closeDay : openDays[0] || "";
  const chosenTotals = dayTotals(cash, chosenDay);

  const undo = async (row) => {
    setBusy(true);
    try {
      await api.delete(`/tournaments/${encodeURIComponent(tournamentId)}/lead/cash/${row.registration_id}`);
      toast.success(`${row.name}: Zahlung zurückgenommen – wieder offen.`);
      await load();
      onChanged?.();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Das hat nicht geklappt.");
    } finally {
      setBusy(false);
    }
  };

  const close = async () => {
    if (counted.trim() && countedCents == null) {
      toast.error("Den gezählten Betrag bitte als Zahl eingeben, z. B. 45 oder 45,50.");
      return;
    }
    setBusy(true);
    try {
      const { data } = await api.post(`/tournaments/${encodeURIComponent(tournamentId)}/lead/cash-closing`, {
        day: chosenDay, counted_cash_cents: countedCents, note,
      });
      toast.success(`Kasse abgeschlossen. ${differenceText(data.difference_cents)}`.trim());
      setCounted("");
      setNote("");
      await load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Der Abschluss hat nicht geklappt.");
    } finally {
      setBusy(false);
      setConfirming(false);
    }
  };

  const print = () => {
    document.body.classList.add("tls-print-receipt");
    const done = () => {
      document.body.classList.remove("tls-print-receipt");
      window.removeEventListener("afterprint", done);
    };
    window.addEventListener("afterprint", done);
    window.print();
  };

  return (
    <section className="mt-6 rounded-sm border border-white/10 bg-surface-1 p-4" aria-labelledby="cash-desk-title" data-testid="cash-desk">
      <h2 id="cash-desk-title" className="tls-type-label text-white">Kasse · {dayLabel(today)}</h2>
      <dl className="mt-3 grid grid-cols-3 gap-2 text-center" data-testid="cash-desk-totals">
        <div className="rounded-sm bg-white/5 p-2"><dt className="tls-type-label text-white/55">Bar</dt><dd className="tls-type-num text-white" data-testid="cash-desk-cash">{formatCents(totals.cash_cents)}</dd></div>
        <div className="rounded-sm bg-white/5 p-2"><dt className="tls-type-label text-white/55">Karte</dt><dd className="tls-type-num text-white" data-testid="cash-desk-card">{formatCents(totals.card_cents)}</dd></div>
        <div className="rounded-sm bg-white/5 p-2"><dt className="tls-type-label text-white/55">Gesamt</dt><dd className="tls-type-num text-white" data-testid="cash-desk-total">{formatCents(totals.total_cents)}</dd></div>
      </dl>
      <p className="mt-2 tls-type-small text-white/55">
        {todayPaid.length} bezahlt heute · {(cash.open || []).length} noch offen
        {(cash.open || []).length ? ` (${formatCents((cash.open || []).reduce((sum, row) => sum + row.amount_cents, 0))})` : ""}
      </p>

      {todayPaid.length ? (
        <ul className="mt-3 divide-y divide-white/10" data-testid="cash-desk-paid">
          {todayPaid.map((row) => (
            <li key={row.registration_id} className="flex flex-wrap items-center gap-2 py-2" data-testid={`cash-desk-paid-${row.registration_id}`}>
              <div className="min-w-0 flex-1">
                <div className="font-bold text-white [overflow-wrap:anywhere]">{row.name}</div>
                <div className="tls-type-small text-white/55">
                  {formatCents(row.amount_cents, row.currency)} {methodLabel(row.method)} · {formatClock(row.paid_at)} · {row.recorded_by_name} · {receiptLabel(row.receipt)}{row.invoice_ref ? ` (${row.invoice_ref})` : ""}
                </div>
              </div>
              <button type="button" onClick={() => setReceipt(row)} className="tls-btn tls-btn--quiet tls-lead-tap inline-flex min-h-[44px] items-center gap-1.5 rounded-sm px-3 tls-type-label" data-testid={`cash-desk-receipt-${row.registration_id}`}>
                <Printer className="h-4 w-4" aria-hidden="true" /> Quittung
              </button>
              {row.can_undo ? (
                <button type="button" disabled={busy} onClick={() => undo(row)} className="tls-btn tls-btn--quiet tls-lead-tap inline-flex min-h-[44px] items-center gap-1.5 rounded-sm px-3 tls-type-label" data-testid={`cash-desk-undo-${row.registration_id}`}>
                  <Undo2 className="h-4 w-4" aria-hidden="true" /> Zurücknehmen
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}

      {receipt ? createPortal(
        // Nur für den Druck (QA): ein eigenes Blatt direkt unter <body> - die Seite selbst fällt beim Drucken ganz weg, keine Leerseiten.
        <div className="tls-receipt-print" aria-hidden="true">
          {receiptLines(receipt, { tournamentTitle: title }).map((line, index) => <p key={index}>{line}</p>)}
        </div>,
        document.body,
      ) : null}
      {receipt ? (
        <div className="tls-receipt mt-3 rounded-sm border border-white/15 bg-white/5 p-3" role="region" aria-label="Quittung" data-testid="cash-desk-receipt">
          {receiptLines(receipt, { tournamentTitle: title }).map((line, index) => (
            <p key={index} className={index < 2 ? "font-bold text-white" : "tls-type-small text-white/85"}>{line}</p>
          ))}
          <div className="tls-receipt-actions mt-3 flex flex-wrap justify-end gap-2">
            <button type="button" onClick={() => setReceipt(null)} className="tls-btn tls-btn--quiet tls-lead-tap min-h-[44px] rounded-sm px-4 tls-type-label">Schließen</button>
            <button type="button" onClick={print} className="tls-btn tls-btn--primary tls-lead-tap inline-flex min-h-[44px] items-center gap-1.5 rounded-sm px-4 tls-type-label" data-testid="cash-desk-print">
              <Printer className="h-4 w-4" aria-hidden="true" /> Drucken
            </button>
          </div>
        </div>
      ) : null}

      <div className="mt-4 border-t border-white/10 pt-3" data-testid="cash-desk-closing">
        {closing ? (
          <p className="mb-2 tls-type-small text-ok" data-testid="cash-desk-closed">
            Abgeschlossen um {formatClock(closing.closed_at)} von {closing.closed_by_name}: bar {formatCents(closing.cash_cents)}, Karte {formatCents(closing.card_cents)}
            {closing.counted_cash_cents != null ? ` · gezählt ${formatCents(closing.counted_cash_cents)} – ${differenceText(closing.difference_cents)}` : ""}
          </p>
        ) : null}
        {chosenDay && cash.can_close === false ? (
          <p className="tls-type-small text-quiet" data-testid="cash-desk-close-hint">Den Kassenabschluss macht die Turnierleitung dieses Turniers oder die Vereinsverwaltung.</p>
        ) : null}
        {chosenDay && cash.can_close !== false ? (
          <>
            <h3 className="tls-type-label text-white/80">Kassenabschluss</h3>
            {openDays.length > 1 ? (
              <label className="mt-2 block tls-type-small text-white/70">
                Tag
                <select value={chosenDay} onChange={(event) => { setCloseDay(event.target.value); setConfirming(false); }} className="mt-1 min-h-[44px] w-full rounded-sm border border-white/10 bg-surface-0 px-3 text-base text-white" data-testid="cash-desk-day">
                  {openDays.map((day) => <option key={day} value={day}>{dayLabel(day)}{day === today ? " (heute)" : " – noch offen"}</option>)}
                </select>
              </label>
            ) : null}
            <p className="mt-1 tls-type-small text-white/55">{dayLabel(chosenDay)}: bar {formatCents(chosenTotals.cash_cents)}, Karte {formatCents(chosenTotals.card_cents)}</p>
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              <label className="block tls-type-small text-white/70">
                Gezähltes Bargeld (€)
                <input type="text" inputMode="decimal" value={counted} onChange={(event) => setCounted(event.target.value)} placeholder={formatCents(chosenTotals.cash_cents).replace(" €", "")} className="mt-1 min-h-[44px] w-full rounded-sm border border-white/10 bg-surface-0 px-3 text-base text-white" data-testid="cash-desk-counted" />
              </label>
              <label className="block tls-type-small text-white/70">
                Notiz (freiwillig)
                <input type="text" maxLength={300} value={note} onChange={(event) => setNote(event.target.value)} className="mt-1 min-h-[44px] w-full rounded-sm border border-white/10 bg-surface-0 px-3 text-base text-white" data-testid="cash-desk-note" />
              </label>
            </div>
            {countedCents != null ? <p className="mt-1 tls-type-small text-white/60" data-testid="cash-desk-difference">{differenceText(countedCents - chosenTotals.cash_cents)}</p> : null}
            {confirming ? (
              <div role="alertdialog" aria-labelledby="cash-desk-confirm-text" className="mt-2 rounded-sm border border-warn/40 bg-warn/[0.07] p-3" data-testid="cash-desk-confirm">
                <p id="cash-desk-confirm-text" className="tls-type-small text-white/85">
                  Kasse für {dayLabel(chosenDay)} abschließen? Danach lässt sich an diesem Tag weder kassieren noch zurücknehmen – das geht nicht rückgängig.
                  {chosenTotals.count === 0 ? " An diesem Tag ist noch nichts kassiert." : ""}
                  {countedCents == null ? " Kein gezählter Bargeldbetrag eingetragen." : ""}
                </p>
                <div className="mt-2 flex flex-wrap justify-end gap-2">
                  <button type="button" onClick={() => setConfirming(false)} className="tls-btn tls-btn--quiet tls-lead-tap min-h-[44px] rounded-sm px-4 tls-type-label" data-testid="cash-desk-confirm-cancel">Abbrechen</button>
                  <button type="button" disabled={busy} onClick={close} className="tls-btn tls-btn--danger tls-lead-tap min-h-[44px] rounded-sm px-4 tls-type-label" data-testid="cash-desk-confirm-close">Ja, abschließen</button>
                </div>
              </div>
            ) : (
              <div className="mt-2 flex justify-end">
                <button type="button" disabled={busy} onClick={() => setConfirming(true)} className="tls-btn tls-btn--secondary tls-lead-tap min-h-[44px] rounded-sm px-4 tls-type-label" data-testid="cash-desk-close">Kasse abschließen</button>
              </div>
            )}
            <p className="mt-2 tls-type-small text-quiet">Nach dem Abschluss lässt sich an diesem Tag nichts mehr kassieren oder zurücknehmen. Die Belege kommen aus Dolibarr – je Person eine bezahlte Rechnung.</p>
          </>
        ) : null}
      </div>
    </section>
  );
}

export default CashDesk;
