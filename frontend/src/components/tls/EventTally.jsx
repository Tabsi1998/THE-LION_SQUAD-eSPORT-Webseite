import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Beer, Coins, Undo2 } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { DrinkImage } from "@/components/tls/DrinkImage";
import { StatusChip } from "@/components/tls/StatusChip";
import { formatWhen } from "@/lib/datetime";
import { TALLY_REFRESH_MS, euro, forgetTaps, listChip, payChip, paymentLine, refusedByServer, stockHint, sumLine, tallyError, tapFor } from "@/lib/eventTally";
import { CashTiles } from "@/components/tls/TallyCash";
import { SoldOutStamp, StockLeft } from "@/components/tls/TallyStock";
import { useVisibleRefresh } from "@/hooks/useVisibleRefresh";
import "@/components/tls/tally.css";

// Getränke-Strichliste am Event (#2616) auf der Event-Seite: die Getränke mit Preis für alle; wer angemeldet ist, setzt
// hier seine Striche selbst, sieht seine Summe und nimmt eigene Striche zurück, bis die Liste abgeschlossen ist. Bezahlt
// wird vor Ort, auf Vertrauen: Geld in die Kassa werfen und den Betrag hier antippen (oder die Verwaltung hakt ab). Fremde Summen stehen nirgends. Jeder Tipp trägt eine Kennung: ein Doppeltipp
// zählt einmal. Jedes Getränk zeigt sein Bild (#2634), ohne Bild ein ruhiges Glas-Symbol. Mit Bestand aus dem
// Dolibarr-Lager (#2655): ab 5 Stück „Nur noch X“, bei 0 der Stempel „Ausverkauft“ - die Kachel nimmt dann keinen Tipp.

/** Bild eines Getränks am Handy (#2634): Auswahl 48 px, eigene Striche 32 px. */
const DRINK_IMAGE = 48;
const MARK_IMAGE = 32;

function DrinkButton({ drink, onTap, busy, flash, disabled }) {
  // Bestand (#2655): ab 5 „Nur noch X“, bei 0 der Stempel - dann nicht tippbar.
  const stock = stockHint(drink);
  return (
    <button type="button" onClick={() => onTap(drink)} disabled={disabled || stock.soldOut}
      className={`tally-press${flash ? " tally-flash" : ""} tally-tile relative overflow-hidden min-h-14 w-full rounded-sm px-3 py-2 flex items-center gap-3 text-left${stock.soldOut ? " tally-tile--sold-out" : " disabled:opacity-40"}`}
      aria-label={stock.soldOut ? `${drink.name}, ${euro(drink.price_cents)} – ausverkauft` : undefined}
      data-sold-out={stock.soldOut ? "true" : undefined} data-testid={`event-tally-drink-${drink.id}`} aria-busy={busy || undefined}>
      <DrinkImage src={drink.image_url} size={DRINK_IMAGE} testId={`event-tally-drink-image-${drink.id}`} />
      <span className="min-w-0 grow flex flex-col">
        <span className="tls-type-card break-words">{drink.name}</span>
        <StockLeft hint={stock} className="tls-type-small" testId={`event-tally-drink-left-${drink.id}`} />
      </span>
      <span className="tls-type-small text-white/70 tabular-nums shrink-0">{euro(drink.price_cents)}</span>
      {stock.soldOut ? <SoldOutStamp size="sm" testId={`event-tally-drink-stamp-${drink.id}`} /> : null}
    </button>
  );
}

/** Die Strichliste eines Events - nichts, wenn das Event keine hat. */
export function EventTally({ event, accessToken = "", now }) {
  const confirm = useConfirm();
  const [tally, setTally] = useState(event?.tally || null);
  const [busy, setBusy] = useState("");
  const [flash, setFlash] = useState("");
  const [bump, setBump] = useState(0);
  const [message, setMessage] = useState("");
  // Eine Kennung je Getränk, bis der Strich angekommen ist: tippt jemand noch einmal, bevor die Antwort da ist, zählt es einmal.
  const pending = useRef({});
  // Zählt eigene Striche und Rücknahmen: ein Nachladen, das vorher losgeschickt wurde, überschreibt sie nicht.
  const changes = useRef(0);
  useEffect(() => { setTally(event?.tally || null); }, [event?.tally]);
  const eventId = event?.id;

  const reload = useCallback(async () => {
    const at = changes.current;
    try {
      const { data } = await api.get(`/events/${eventId}/tally`, accessToken ? { params: { access: accessToken } } : undefined);
      if (data?.enabled && changes.current === at) setTally(data);
    } catch {
      // Bleibt, wie es ist - die Meldung steht schon da.
    }
  }, [eventId, accessToken]);
  // Bestand (#2655) und eigene Striche bleiben aktuell, solange die Seite sichtbar ist - bis die Liste zu ist.
  useVisibleRefresh(reload, TALLY_REFRESH_MS, { enabled: Boolean(tally?.enabled) && tally.status !== "closed" && tally.window !== "after" });
  if (!tally?.enabled) return null;

  const params = accessToken ? { params: { access: accessToken } } : undefined;
  const own = tally.guests?.[0] || null;
  const chip = listChip(tally.status);

  const tap = async (drink) => {
    if (busy || stockHint(drink).soldOut) return;
    const tapId = tapFor(pending.current, drink.id);
    setBusy(drink.id);
    setMessage("");
    changes.current += 1;
    try {
      const { data } = await api.post(`/events/${event.id}/tally/marks`, { drink_id: drink.id, tap_id: tapId }, params);
      forgetTaps(pending.current, drink.id);
      if (data?.tally) setTally(data.tally);
      if (data?.duplicate) {
        // Der Tipp war schon angekommen (Antwort ging vorher verloren) - kein zweiter Strich.
        toast.info(`${drink.name} war schon eingetragen.`);
        return;
      }
      setFlash(drink.id);
      setBump((value) => value + 1);
      window.setTimeout(() => setFlash((current) => (current === drink.id ? "" : current)), 900);
      toast.success(`${drink.name} eingetragen.`);
    } catch (err) {
      // Mit Antwort des Servers ist der Tipp entschieden - der nächste ist ein neuer. Ohne Verbindung gilt die Kennung
      // noch eine Minute: ein schneller zweiter Versuch zählt einmal, ein späterer Tipp ist ein neuer Strich.
      if (err?.response) forgetTaps(pending.current, drink.id);
      setMessage(tallyError(err, "Der Strich ist nicht angekommen – bitte noch einmal tippen."));
      // Abgelehnt (etwa ausverkauft, #2655): den Stand neu holen, damit der Stempel gleich dasteht.
      if (err?.response?.status === 409) reload();
    } finally {
      setBusy("");
    }
  };

  const pay = async (cents) => {
    if (busy) return false;
    const slot = `cash|${cents}`;
    const tapId = tapFor(pending.current, slot);
    setBusy(slot);
    setMessage("");
    changes.current += 1;
    try {
      const { data } = await api.post(`/events/${event.id}/tally/payments`, { cents, tap_id: tapId }, params);
      forgetTaps(pending.current, slot);
      if (data?.tally) setTally(data.tally);
      setBump((value) => value + 1);
      if (data?.duplicate) toast.info(`${euro(cents)} waren schon eingetragen.`);
      else toast.success(`${euro(cents)} eingetragen, danke!`);
      return true;
    } catch (err) {
      if (refusedByServer(err)) forgetTaps(pending.current, slot);
      setMessage(tallyError(err, "Der Betrag ist vielleicht nicht angekommen – bitte denselben Betrag noch einmal tippen."));
      if (err?.response?.status === 409) reload();
      return false;
    } finally {
      setBusy("");
    }
  };

  const revokePayment = async (payment) => {
    const ok = await confirm({
      title: "Zahlung zurücknehmen?",
      description: `${euro(payment.cents)} zählen dann nicht mehr als bezahlt. Nimm das Geld auch wieder aus der Kassa.`,
      confirmLabel: "Zurücknehmen",
      cancelLabel: "Behalten",
      tone: "info",
    });
    if (!ok) return;
    setBusy(`revoke-${payment.id}`);
    setMessage("");
    changes.current += 1;
    try {
      const { data } = await api.post(`/events/${event.id}/tally/payments/${payment.id}/revoke`, {}, params);
      if (data?.tally) setTally(data.tally);
      setBump((value) => value + 1);
      toast.success("Zahlung zurückgenommen.");
    } catch (err) {
      setMessage(tallyError(err, "Zurücknehmen hat nicht geklappt – bitte noch einmal versuchen."));
    } finally {
      setBusy("");
    }
  };

  const revoke = async (mark) => {
    const ok = await confirm({
      title: "Strich zurücknehmen?",
      description: `${mark.drink_name} (${euro(mark.price_cents)}) von ${formatWhen(mark.created_at, { now: now || new Date() })} kommt von deiner Liste.`,
      confirmLabel: "Zurücknehmen",
      cancelLabel: "Behalten",
      tone: "info",
    });
    if (!ok) return;
    setBusy(`revoke-${mark.id}`);
    setMessage("");
    changes.current += 1;
    try {
      const { data } = await api.post(`/events/${event.id}/tally/marks/${mark.id}/revoke`, {}, params);
      if (data?.tally) setTally(data.tally);
      setBump((value) => value + 1);
      toast.success("Strich zurückgenommen.");
    } catch (err) {
      setMessage(tallyError(err, "Zurücknehmen hat nicht geklappt – bitte noch einmal versuchen."));
    } finally {
      setBusy("");
    }
  };

  const chipPay = own ? payChip(own) : null;
  return (
    <section data-testid="event-tally" className="min-w-0">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="tls-type-section inline-flex items-center gap-2">
          <Beer className="w-5 h-5 text-event" aria-hidden="true" /> Getränke-Strichliste
        </h2>
        <StatusChip kind={chip.kind} label={chip.label} testId="event-tally-status" />
      </div>
      <p className="mb-4 tls-type-small text-white/60 max-w-2xl">
        Bezahlt wird vor Ort in die Kassa. Deine Striche und deine Summe siehst nur du – am Terminal im Vereinsheim geht es auch.
      </p>

      {own ? (
        <div className="mb-4 border border-white/10 bg-surface-1 rounded-sm p-4 flex flex-wrap items-center justify-between gap-3" data-testid="event-tally-own">
          <div className="min-w-0">
            <div className="tls-type-label text-white/45">Deine Summe</div>
            <div key={bump} className="tally-bump tls-type-title tls-type-num text-white" data-testid="event-tally-total">{euro(own.total_cents)}</div>
            <div className="tls-type-small text-white/60" data-testid="event-tally-sumline">{sumLine(own)}</div>
          </div>
          <StatusChip kind={chipPay.kind} variant={chipPay.variant} label={chipPay.label} testId="event-tally-pay" />
        </div>
      ) : null}

      {tally.drinks?.length ? (
        <ul className="grid gap-2 sm:grid-cols-2" aria-label="Getränke">
          {tally.drinks.map((drink) => (
            <li key={drink.id} className="min-w-0">
              {tally.can_mark ? (
                <DrinkButton drink={drink} onTap={tap} busy={busy === drink.id} flash={flash === drink.id} disabled={Boolean(busy)} />
              ) : (
                <div className={`relative overflow-hidden min-h-14 border border-white/10 rounded-sm px-3 py-2 flex items-center gap-3${stockHint(drink).soldOut ? " tally-tile--sold-out" : ""}`} data-testid={`event-tally-drink-${drink.id}`}>
                  <DrinkImage src={drink.image_url} size={DRINK_IMAGE} testId={`event-tally-drink-image-${drink.id}`} />
                  <span className="min-w-0 grow flex flex-col">
                    <span className="tls-type-label text-white/85 break-words">{drink.name}</span>
                    <StockLeft hint={stockHint(drink)} className="tls-type-small" testId={`event-tally-drink-left-${drink.id}`} />
                  </span>
                  <span className="tls-type-small text-white/60 tabular-nums shrink-0">{euro(drink.price_cents)}</span>
                  {stockHint(drink).soldOut ? <SoldOutStamp size="sm" testId={`event-tally-drink-stamp-${drink.id}`} /> : null}
                </div>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="tls-type-small text-white/60">Noch keine Getränke auf der Liste.</p>
      )}
      {tally.can_mark ? <p className="mt-2 tls-type-small text-quiet">Tippen setzt einen Strich für dich.</p> : null}

      {tally.can_mark && own ? (
        <details className="mt-4 border border-white/10 rounded-sm" data-testid="event-tally-cash">
          <summary className="tally-press min-h-14 px-4 flex items-center gap-3 cursor-pointer tls-type-card" data-testid="event-tally-cash-open">
            <Coins className="w-5 h-5 text-event shrink-0" aria-hidden="true" /> Geld eingeworfen? Hier eintragen
          </summary>
          <div className="px-4 pb-4 space-y-3">
            <p className="tls-type-small text-white/60">Tipp an, wie viel du in die Kassa geworfen hast. Mehr als offen bleibt dein Guthaben.</p>
            <CashTiles balanceCents={own.balance_cents} busy={Boolean(busy)} onPay={pay} testId="event-tally-pay-in" />
          </div>
        </details>
      ) : null}

      {!tally.can_mark && tally.reason_text ? (
        <p className="mt-3 tls-type-small text-white/60" data-testid="event-tally-reason">
          {tally.reason_text}
          {tally.reason === "login" ? <> <Link to={`/login?next=${encodeURIComponent(typeof window !== "undefined" ? window.location.pathname : "/")}`} className="font-bold text-brand hover:underline underline-offset-4">Anmelden</Link></> : null}
        </p>
      ) : null}
      {tally.status === "closed" ? <p className="mt-3 tls-type-small text-white/60" data-testid="event-tally-closed">Die Liste ist abgeschlossen – neue Striche und Zurücknehmen gehen nicht mehr.</p> : null}
      {tally.status !== "closed" && tally.window && tally.window !== "open" && tally.window_text ? (
        <p className="mt-3 tls-type-small text-white/60" data-testid="event-tally-window">{tally.window_text}</p>
      ) : null}
      {own?.marks?.some((mark) => !mark.can_revoke) && tally.can_mark ? (
        <p className="mt-3 tls-type-small text-quiet" data-testid="event-tally-revoke-hint">Striche vom Terminal und von der Verwaltung korrigiert die Verwaltung.</p>
      ) : null}
      {message ? <p className="mt-3 tls-type-small text-warn" role="status" data-testid="event-tally-message">{message}</p> : null}

      {own?.marks?.length ? (
        <div className="mt-5">
          <h3 className="tls-type-label text-white/45 mb-2">Deine Striche</h3>
          <ul className="divide-y divide-white/10 border border-white/10 rounded-sm" data-testid="event-tally-marks">
            {own.marks.map((mark) => (
              <li key={mark.id} className="flex items-center gap-3 px-3 py-2 min-w-0">
                <DrinkImage src={mark.drink_image_url} size={MARK_IMAGE} />
                <div className="min-w-0 grow">
                  <div className="tls-type-small text-white/85 break-words">{mark.drink_name} · <span className="tabular-nums">{euro(mark.price_cents)}</span></div>
                  <div className="tls-type-small text-quiet">{formatWhen(mark.created_at, { now: now || new Date() })}{mark.via_label ? ` · ${mark.via_label}` : ""}</div>
                </div>
                {mark.can_revoke ? (
                  <button type="button" onClick={() => revoke(mark)} disabled={Boolean(busy)}
                    className="tally-press tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label shrink-0 disabled:opacity-40"
                    data-testid={`event-tally-revoke-${mark.id}`} aria-label={`${mark.drink_name} zurücknehmen`}>
                    <Undo2 className="w-4 h-4" aria-hidden="true" /> <span className="hidden sm:inline">Zurücknehmen</span>
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {own?.invoiced_cents > 0 ? (
        <p className="mt-4 tls-type-small text-white/85" data-testid="event-tally-invoice">
          {euro(own.invoiced_cents)} stehen auf deiner Rechnung{own.invoice?.ref ? ` ${own.invoice.ref} (${own.invoice.label})` : ""}. <Link to="/einstellungen/rechnungen" className="font-bold text-brand hover:underline underline-offset-4">Zu deinen Rechnungen</Link>
        </p>
      ) : null}
      {own?.account_cents ? (
        <p className="mt-4 tls-type-small text-white/85" data-testid="event-tally-account">
          {own.account_cents > 0 ? `Dein Guthaben von ${euro(own.account_cents)} zählt automatisch auf der nächsten Strichliste.` : `${euro(-own.account_cents)} sind noch offen und stehen auf deiner nächsten Strichliste.`}
        </p>
      ) : null}

      {own?.payments?.length ? (
        <div className="mt-5">
          <h3 className="tls-type-label text-white/45 mb-2">Deine Zahlungen</h3>
          <ul className="divide-y divide-white/10 border border-white/10 rounded-sm" data-testid="event-tally-payments">
            {own.payments.map((payment) => (
              <li key={payment.id} className="flex items-center gap-3 px-3 py-2 min-w-0">
                <div className="min-w-0 grow">
                  <div className="tls-type-small text-white/85"><span className="tabular-nums">{paymentLine(payment)}</span></div>
                  <div className="tls-type-small text-quiet">{formatWhen(payment.paid_at, { now: now || new Date() })}{payment.kind && payment.kind !== "cash" ? "" : ` · ${payment.via_label}`}</div>
                </div>
                {payment.can_revoke ? (
                  <button type="button" onClick={() => revokePayment(payment)} disabled={Boolean(busy)}
                    className="tally-press tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label shrink-0 disabled:opacity-40"
                    data-testid={`event-tally-payment-revoke-${payment.id}`} aria-label={`Zahlung über ${euro(payment.cents)} zurücknehmen`}>
                    <Undo2 className="w-4 h-4" aria-hidden="true" /> <span className="hidden sm:inline">Zurücknehmen</span>
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

export default EventTally;
