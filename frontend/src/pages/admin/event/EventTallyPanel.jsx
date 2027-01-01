import { useCallback, useEffect, useRef, useState } from "react";
import { Boxes, ChevronDown, ChevronUp, Copy, Download, ImageOff, ImageUp, Lock, LockOpen, MonitorSmartphone, Plus, RefreshCw, RotateCw, Search, Trash2, TriangleAlert, Undo2, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useConfirm, usePrompt } from "@/components/tls/ConfirmDialog";
import { DrinkImage } from "@/components/tls/DrinkImage";
import { StatusChip } from "@/components/tls/StatusChip";
import { TallySale } from "./TallySale";
import { TallySettle } from "./TallySettle";
import { formatWhen } from "@/lib/datetime";
import {
  TALLY_REFRESH_MS, TERMINAL_SEARCH_FROM, accountParts, afterPayment, amountCents, cashOf, euro, filterGuests, forgetTaps, listChip, newTapId, normalizeAdminTally, normalizeName, payChip, paymentLine,
  priceInputError, readAgo, refusedByServer, tallyError, tapFor,
} from "@/lib/eventTally";
import { useVisibleRefresh } from "@/hooks/useVisibleRefresh";

// Getränke-Strichliste am Event (#2616) in der Verwaltung: an/aus, Getränke aus Dolibarr (oder gekennzeichnet von Hand),
// Terminals, Summen je Person mit „bezahlt“, Striche einsehen und korrigieren, abschließen und CSV. Alles hier wirkt
// sofort - nicht erst mit „Speichern“ der Maske. Bezahlt wird vor Ort; die Kasse bucht das Abgehakte als Barverkauf in Dolibarr (#2633).
// Bilder der Getränke (#2634): aus Dolibarr beim Hinzufügen bzw. „neu übernehmen“, bei eigenen Einträgen per Upload; ein
// Problem mit dem Bild steht als Hinweis am Getränk - das Getränk kommt trotzdem.

const input = "w-full bg-surface-0 border border-white/10 focus:border-event px-3 py-2 rounded-sm tls-type-small min-h-11";
const labelClass = "block tls-type-label text-white/45 mb-1";

/** Steht der Betrag auf einer Rechnung oder der nächsten Liste (#3328), ist er hier nicht kassiert - kein Haken. */
const isSettled = (guest) => guest.invoiced_cents > 0 || guest.moved_cents > 0;
const canTick = (guest) => guest.balance_cents > 0 || (guest.pay_status === "paid" && cashOf(guest) > 0 && !isSettled(guest));

function reasonCheck(value) {
  return String(value || "").trim().length >= 3 ? "" : "Bitte einen Grund mit mindestens 3 Zeichen.";
}

/** Bild eines Getränks in der Verwaltung (#2634) und klein bei den Strichen (auch in der Kasse). */
const ADMIN_DRINK_IMAGE = 44;
const MARK_IMAGE = 28;
// Fehlt in Dolibarr nur ein Recht, werden die Striche trotzdem vorgemerkt - „Erneut senden“ holt sie nach (#2655).
const RIGHT_MISSING = ["read_forbidden", "write_forbidden"];
const IMAGE_ACCEPT = "image/png,image/webp";
// Die Vorgabe für die Bilder (Handbuch 3.14) - dieselbe in Dolibarr und beim Hochladen.
const IMAGE_RULE = "Bild: PNG oder WebP mit durchsichtigem Hintergrund, quadratisch 512 × 512 px, höchstens 1 MB.";

function imageLine(drink) {
  if (!drink.image_url) return drink.source === "dolibarr" ? "ohne Bild" : "ohne Bild – optional hochladen";
  const from = drink.image_source === "upload" ? "Bild hochgeladen" : `Bild aus Dolibarr${drink.image_file ? ` (${drink.image_file})` : ""}`;
  return drink.image_taken_at ? `${from} am ${formatWhen(drink.image_taken_at, { relative: false })}` : from;
}

function DrinkRow({ drink, onChange, onRemove, onRefresh, onImage, busy }) {
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(drink.name);
  const [price, setPrice] = useState(euro(drink.price_cents).replace(" €", ""));
  const priceProblem = editing ? priceInputError(price) : "";
  const manual = drink.source !== "dolibarr";
  return (
    <li className="border border-white/10 rounded-sm p-3 space-y-2" data-testid={`tally-admin-drink-${drink.id}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 flex items-center gap-3">
          <DrinkImage src={drink.image_url} size={ADMIN_DRINK_IMAGE} testId={`tally-admin-drink-image-${drink.id}`} className={drink.active ? "" : "opacity-50"} />
          <div className="min-w-0">
            <div className={`tls-type-card break-words ${drink.active ? "" : "text-white/45 line-through"}`}>{drink.name} · <span className="tls-type-num">{euro(drink.price_cents)}</span></div>
            <div className="tls-type-small text-quiet">
              {drink.source === "dolibarr" ? `aus Dolibarr${drink.product_ref ? ` · ${drink.product_ref}` : ""}` : "eigener Eintrag (nicht aus Dolibarr)"}
              {drink.price_taken_at ? ` · Preis vom ${formatWhen(drink.price_taken_at, { relative: false })}` : ""}
              {` · ${drink.marks} ${drink.marks === 1 ? "Strich" : "Striche"}`}
            </div>
            <div className="tls-type-small text-quiet break-words" data-testid={`tally-admin-drink-image-line-${drink.id}`}>{imageLine(drink)}</div>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex min-h-11 items-center gap-2 tls-type-small">
            <input type="checkbox" checked={drink.active} disabled={busy} onChange={(ev) => onChange(drink, { active: ev.target.checked })} data-testid={`tally-admin-drink-active-${drink.id}`} /> aktiv
          </label>
          {drink.source === "dolibarr" ? (
            <button type="button" onClick={() => onRefresh(drink)} disabled={busy} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label disabled:opacity-40" data-testid={`tally-admin-drink-refresh-${drink.id}`}>
              <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" /> Aus Dolibarr neu übernehmen
            </button>
          ) : (
            <button type="button" onClick={() => setEditing((value) => !value)} disabled={busy} className="tls-btn tls-btn--quiet min-h-11 px-3 rounded-sm tls-type-label disabled:opacity-40">Ändern</button>
          )}
          {manual ? (
            <label className={`tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label cursor-pointer${busy ? " opacity-40 pointer-events-none" : ""}`}>
              <ImageUp className="w-3.5 h-3.5" aria-hidden="true" /> {drink.image_url ? "Bild ersetzen" : "Bild hochladen"}
              <input type="file" accept={IMAGE_ACCEPT} className="sr-only" disabled={busy} data-testid={`tally-admin-drink-upload-${drink.id}`}
                onChange={(ev) => { const file = ev.target.files?.[0]; ev.target.value = ""; if (file) onImage(drink, file); }} />
            </label>
          ) : null}
          {manual && drink.image_url ? (
            <button type="button" onClick={() => onImage(drink, null)} disabled={busy} className="tls-btn tls-btn--quiet min-h-11 min-w-11 inline-flex items-center justify-center rounded-sm disabled:opacity-40"
              aria-label={`Bild von ${drink.name} entfernen`} data-testid={`tally-admin-drink-image-remove-${drink.id}`}>
              <ImageOff className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
          ) : null}
          {drink.marks === 0 ? (
            <button type="button" onClick={() => onRemove(drink)} disabled={busy} className="tls-btn tls-btn--quiet min-h-11 min-w-11 inline-flex items-center justify-center rounded-sm disabled:opacity-40" aria-label={`${drink.name} entfernen`}>
              <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
          ) : null}
        </div>
      </div>
      {drink.image_issue_text ? (
        <p className="flex items-start gap-2 tls-type-small text-warn" data-testid={`tally-admin-drink-image-issue-${drink.id}`}>
          <TriangleAlert className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" /> {drink.image_issue_text}
        </p>
      ) : null}
      {drink.image_note_text ? <p className="tls-type-small text-quiet" data-testid={`tally-admin-drink-image-note-${drink.id}`}>{drink.image_note_text}</p> : null}
      {editing ? (
        <div className="grid gap-2 md:grid-cols-[1fr_10rem_auto] items-end">
          <label className="block"><span className={labelClass}>Name</span><input value={name} onChange={(ev) => setName(ev.target.value)} maxLength={80} className={input} /></label>
          <label className="block"><span className={labelClass}>Preis €</span><input value={price} onChange={(ev) => setPrice(ev.target.value)} inputMode="decimal" className={`${input} tabular-nums`} /></label>
          <button type="button" disabled={busy || Boolean(priceProblem) || name.trim().length < 2}
            onClick={async () => { if (await onChange(drink, { name: name.trim(), price: price.trim() })) setEditing(false); }}
            className="tls-btn tls-btn--primary min-h-11 px-4 rounded-sm tls-type-label disabled:opacity-40">Speichern</button>
          {priceProblem ? <p className="md:col-span-3 tls-type-small text-warn">{priceProblem}</p> : null}
          <p className="md:col-span-3 tls-type-small text-quiet">Gesetzte Striche behalten ihren Preis – der neue gilt ab dem nächsten Strich.</p>
        </div>
      ) : null}
    </li>
  );
}

/** Eine Zeile Bestand je Getränk (#2655) - genau, wie die Verwaltung ihn braucht. */
function stockLine(stock) {
  const parts = [stock.available === null || stock.available === undefined ? "noch nicht gelesen" : `verfügbar ${String(stock.available).replace("-", "−")}`];
  if (stock.qty !== null && stock.qty !== undefined) parts.push(`${stock.qty} in Dolibarr`);
  if (stock.pending) parts.push(`${stock.pending} offen`);
  if (stock.failed) parts.push(`${stock.failed} fehlgeschlagen`);
  return parts.join(" · ");
}

/** Bestand aus dem Dolibarr-Lager (#2655): Lager wählen (Turnierleitung), Stand je Getränk, offene und fehlgeschlagene
 *  Buchungen mit „Erneut senden“ (auch die Kasse). Ohne Lager oder Recht der Grund - die Strichliste zählt dann wie bisher. */
function StockSection({ base, tally, busy, run }) {
  const { stock } = tally;
  const canManage = tally.can_manage;
  const [picker, setPicker] = useState(null);
  const tracked = tally.drinks.filter((drink) => drink.stock);
  const openPicker = async () => {
    setPicker({ loading: true, warehouses: [] });
    try {
      const { data } = await api.get(`${base}/warehouses`);
      setPicker({ loading: false, available: data?.available === true, reason_text: data?.reason_text || "", warehouses: Array.isArray(data?.warehouses) ? data.warehouses : [] });
    } catch (err) {
      setPicker({ loading: false, available: false, reason_text: tallyError(err, "Die Lager aus Dolibarr ließen sich nicht lesen."), warehouses: [] });
    }
  };
  const choose = async (value) => {
    const warehouseId = value ? Number(value) : null;
    const done = await run(() => api.put(`${base}/warehouse`, { warehouse_id: warehouseId }), warehouseId ? "Lager gewählt – der Bestand ist gelesen." : "Ohne Bestand – die Strichliste zählt wie bisher.");
    if (done) setPicker(null);
  };
  return (
    <section className="space-y-3" data-testid="tally-admin-stock">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h4 className="tls-type-card inline-flex items-center gap-2"><Boxes className="w-4 h-4 text-event" aria-hidden="true" /> Bestand aus dem Dolibarr-Lager</h4>
        <div className="flex flex-wrap gap-2">
          {stock.warehouse_id ? (
            <button type="button" onClick={() => run(() => api.post(`${base}/stock/refresh`), "Bestand neu gelesen.")} disabled={busy}
              className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-admin-stock-refresh">
              <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" /> Bestand neu lesen
            </button>
          ) : null}
          {canManage ? (
            <button type="button" onClick={openPicker} disabled={busy}
              className="tls-btn tls-btn--quiet min-h-11 px-3 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-admin-stock-pick">
              {stock.warehouse_id ? "Lager ändern" : "Lager wählen"}
            </button>
          ) : null}
        </div>
      </div>
      {stock.active ? (
        <p className="tls-type-small text-white/85" data-testid="tally-admin-stock-state">
          Lager „{stock.warehouse_label}“ · jeder Strich bucht −1, Zurücknehmen +1{stock.read_at ? <> · <span data-testid="tally-admin-stock-read">gelesen {readAgo(stock.read_at)}</span></> : ""}.
          {" "}Terminal und Handy zeigen ab {stock.low_stock} Stück „Nur noch X“, bei 0 „Ausverkauft“ – du trägst trotzdem nach.
        </p>
      ) : stock.reason === "no_warehouse" ? (
        <p className="tls-type-small text-white/60" data-testid="tally-admin-stock-reason">
          {stock.reason_text || "Kein Lager gewählt – die Strichliste zählt ohne Bestand."} Mit Lager bucht jeder Strich eine Lagerbewegung in Dolibarr.
        </p>
      ) : (
        <p className="flex items-start gap-2 border border-warn/40 bg-warn/10 rounded-sm px-3 py-2 tls-type-small text-warn" data-testid="tally-admin-stock-reason">
          <TriangleAlert className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
          <span>{stock.warehouse_label ? `Lager „${stock.warehouse_label}“: ` : ""}{stock.reason_text}</span>
        </p>
      )}
      {picker ? (
        <div className="border border-white/10 rounded-sm p-3 space-y-2" data-testid="tally-admin-stock-picker">
          {picker.loading ? <p className="tls-type-small text-white/60">Lade die Lager aus Dolibarr …</p> : picker.available ? (
            <label className="block max-w-md"><span className={labelClass}>Lager in Dolibarr</span>
              <select value={stock.warehouse_id || ""} onChange={(ev) => choose(ev.target.value)} disabled={busy} className={input} data-testid="tally-admin-warehouse">
                <option value="">– ohne Bestand –</option>
                {picker.warehouses.map((row) => <option key={row.id} value={row.id}>{row.label}{row.place ? ` · ${row.place}` : ""}</option>)}
              </select>
            </label>
          ) : <p className="tls-type-small text-warn" data-testid="tally-admin-warehouse-off">{picker.reason_text}</p>}
          <p className="tls-type-small text-quiet">Der Website-Benutzer in Dolibarr braucht im Modul Lager „Warenlager und Lagerbestände einsehen“ und „Warenlager erstellen/bearbeiten“. Bestand haben nur Getränke aus Dolibarr – eigene Einträge zählen ohne.</p>
        </div>
      ) : null}
      {tracked.length ? (
        <ul className="divide-y divide-white/10 border border-white/10 rounded-sm">
          {tracked.map((drink) => (
            <li key={drink.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2" data-testid={`tally-admin-stock-drink-${drink.id}`}>
              <span className="min-w-0 flex items-center gap-3">
                <DrinkImage src={drink.image_url} size={MARK_IMAGE} />
                <span className="tls-type-small text-white/85 break-words">{drink.name}</span>
              </span>
              <span className={`tls-type-small tabular-nums ${drink.stock.available !== null && drink.stock.available <= 0 ? "text-warn" : "text-white/70"}`}>{stockLine(drink.stock)}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {stock.pending || stock.failed ? (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="tls-type-small text-white/85" data-testid="tally-admin-stock-counts">
              {stock.pending} {stock.pending === 1 ? "Buchung" : "Buchungen"} offen · {stock.failed} fehlgeschlagen
            </p>
            {stock.failed ? (
              <button type="button" onClick={() => run(() => api.post(`${base}/stock/resend`), "Erneut gesendet.")} disabled={busy || (!stock.active && !RIGHT_MISSING.includes(stock.reason))}
                className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-admin-stock-resend">
                <RotateCw className="w-3.5 h-3.5" aria-hidden="true" /> Fehlgeschlagene erneut senden
              </button>
            ) : null}
          </div>
          <ul className="divide-y divide-white/10 border border-white/10 rounded-sm" data-testid="tally-admin-stock-moves">
            {stock.moves.map((move) => (
              <li key={move.id} className="px-3 py-2">
                <div className="tls-type-small text-white/85 break-words">
                  {move.drink_name} · {move.direction_label} · <span className={move.state === "failed" ? "text-warn" : "text-white/70"}>{move.state_label}</span>
                  {" · "}{formatWhen(move.created_at)}
                </div>
                {move.error_text ? <div className="tls-type-small text-quiet break-words">{move.error_text}</div> : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

/** Glatte Beträge zum Antippen - was an der Bar als Schein auf den Tisch kommt. */
const NOTES = [1000, 2000, 5000];

/**
 * Enter im Eingabefeld löst nur diese Aktion aus. Kein eigenes <form>: die Strichliste steht auch im Event-Formular, und ein
 * Formular im Formular schickte das Event mit ab.
 */
const onEnter = (action) => (ev) => {
  if (ev.key !== "Enter") return;
  ev.preventDefault();
  action();
};

/** Kassieren mit freiem Betrag: zwischendurch, weniger oder mehr als offen. Mehr wird Guthaben, der Rest lässt sich auszahlen. */
function GuestCash({ detail, busy, onPayIn, onPayOut, testKey }) {
  // Nach dem Abrechnen liegt der Rest auf dem Getränkekonto (#3328) - kassieren und auszahlen geht hier trotzdem.
  const account = Number(detail.account_cents) || 0;
  const openCents = detail.balance_cents + Math.max(-account, 0);
  const creditCents = Math.max(detail.overpaid_cents + account, 0);
  const [amount, setAmount] = useState("");
  const cents = amountCents(amount);
  const fill = (value) => setAmount(euro(value).replace(/\s?€/, ""));
  const submit = async () => {
    if (!busy && cents && await onPayIn(cents)) setAmount("");
  };
  return (
    <div className="space-y-2 border border-white/10 rounded-sm p-3" data-testid={`tally-admin-cash-${testKey}`}>
      <div className="flex flex-wrap items-end gap-2">
        <label className="block w-32"><span className={labelClass}>Bar bekommen €</span>
          <input value={amount} onKeyDown={onEnter(submit)} onChange={(ev) => setAmount(ev.target.value)} inputMode="decimal" autoComplete="off" placeholder="z. B. 20" className={`${input} tabular-nums`} data-testid={`tally-admin-cash-amount-${testKey}`} />
        </label>
        {openCents > 0 ? (
          <button type="button" onClick={() => fill(openCents)} disabled={busy} className="tls-btn tls-btn--quiet min-h-11 px-3 rounded-sm tls-type-label tabular-nums disabled:opacity-40" data-testid={`tally-admin-cash-open-${testKey}`}>
            Offen {euro(openCents)}
          </button>
        ) : null}
        {NOTES.map((note) => (
          <button key={note} type="button" onClick={() => fill(note)} disabled={busy} className="tls-btn tls-btn--quiet min-h-11 px-3 rounded-sm tls-type-label tabular-nums disabled:opacity-40" data-testid={`tally-admin-cash-${note}-${testKey}`}>{note / 100} €</button>
        ))}
        <button type="button" onClick={submit} disabled={busy || !cents} className="tls-btn tls-btn--primary min-h-11 px-4 rounded-sm tls-type-label disabled:opacity-40" data-testid={`tally-admin-cash-in-${testKey}`}>Einnehmen</button>
      </div>
      <p className="tls-type-small text-quiet" role="status" data-testid={`tally-admin-cash-hint-${testKey}`}>
        {cents ? afterPayment(detail, cents) : amount.trim() ? "Betrag wie 20 oder 3,50 eingeben, höchstens 500 €." : "Eintragen, was in der Kassa bleibt (ohne Wechselgeld). Mehr als offen wird Guthaben für die nächsten Getränke."}
      </p>
      {creditCents > 0 ? (
        <button type="button" onClick={() => onPayOut(creditCents)} disabled={busy} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label disabled:opacity-40" data-testid={`tally-admin-cash-out-${testKey}`}>
          <Undo2 className="w-3.5 h-3.5" aria-hidden="true" /> Guthaben auszahlen: <span className="tabular-nums">{euro(creditCents)}</span>
        </button>
      ) : null}
    </div>
  );
}

/** Jemand kommt ohne Anmeldung dazu: Name eintragen, fertig - die Kachel steht beim nächsten Nachladen auch am Terminal. */
function AddGuest({ busy, onAdd }) {
  const [name, setName] = useState("");
  const clean = name.trim();
  const submit = async () => {
    if (!busy && clean.length >= 2 && await onAdd(clean)) setName("");
  };
  return (
    <div className="space-y-1" data-testid="tally-admin-guest-new">
      <div className="flex flex-wrap items-end gap-2">
        <label className="block grow min-w-48"><span className={labelClass}>Jemand ohne Anmeldung dazugekommen?</span>
          <input value={name} onKeyDown={onEnter(submit)} onChange={(ev) => setName(ev.target.value)} maxLength={80} autoComplete="off" className={input} placeholder="Name" data-testid="tally-admin-guest-name" />
        </label>
        <button type="button" onClick={submit} disabled={busy || clean.length < 2} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-admin-guest-add">
          <UserPlus className="w-3.5 h-3.5" aria-hidden="true" /> Person hinzufügen
        </button>
      </div>
      <p className="tls-type-small text-quiet">Bucht dann am Terminal unter dem eigenen Namen (dort nach höchstens 30 Sekunden) und zählt beim Event als anwesend.</p>
    </div>
  );
}

/** Zahlungen eines Gasts (#2633, Teil 3): jede Zahlung eine Zeile, neueste zuerst; Storno statt Löschen. */
function GuestPayments({ payments, busy, onRevoke, testKey }) {
  if (!payments.length) return null;
  return (
    <div className="space-y-2" data-testid={`tally-admin-payments-${testKey}`}>
      <h5 className="tls-type-label text-white/45">Zahlungen</h5>
      <ul className="divide-y divide-white/10 border border-white/10 rounded-sm">
        {payments.map((payment) => (
          <li key={payment.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2" data-testid={`tally-admin-payment-${payment.id}`}>
            <div className="min-w-0">
              <div className={`tls-type-small break-words ${payment.revoked_at ? "text-white/45 line-through" : "text-white/85"}`}>
                <span className="tabular-nums">{paymentLine(payment)}</span>
              </div>
              <div className="tls-type-small text-quiet break-words">
                {formatWhen(payment.paid_at)}{payment.paid_by_name ? ` · ${payment.paid_by_name}` : ""}
              </div>
              {payment.revoked_at ? (
                <div className="tls-type-small text-quiet break-words">
                  storniert {formatWhen(payment.revoked_at)}{payment.revoked_by_name ? ` · ${payment.revoked_by_name}` : ""}{payment.revoke_reason ? ` · Grund: ${payment.revoke_reason}` : ""}
                </div>
              ) : null}
            </div>
            {payment.can_revoke ? (
              <button type="button" onClick={() => onRevoke(payment)} disabled={busy} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label disabled:opacity-40" data-testid={`tally-admin-payment-revoke-${payment.id}`}>
                <Undo2 className="w-3.5 h-3.5" aria-hidden="true" /> Stornieren
              </button>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

function GuestMarks({ eventId, guest, drinks, closed, onChanged, canManage = true }) {
  const confirm = useConfirm();
  const prompt = usePrompt();
  const [detail, setDetail] = useState(null);
  const [drinkId, setDrinkId] = useState(drinks.find((drink) => drink.active)?.id || "");
  const [busy, setBusy] = useState(false);
  // Eine Kennung je Betrag, bis die Antwort da ist: ein Doppeltipp bucht nur einmal.
  const taps = useRef({});
  const base = `/admin/events/${eventId}/tally`;
  const key = encodeURIComponent(guest.key);
  useEffect(() => {
    api.get(`${base}/guests/${key}/marks`).then(({ data }) => setDetail(data)).catch((err) => toast.error(tallyError(err, "Striche konnten nicht geladen werden.")));
  }, [base, key]);

  const askReason = (title) => prompt({ title, description: "Die Liste ist abgeschlossen – jede Korrektur steht mit Grund im Protokoll.", label: "Grund",
    placeholder: "z. B. an der Bar doppelt eingetragen", required: true, multiline: false, validate: reasonCheck, confirmLabel: "Korrigieren" });

  const revoke = async (mark) => {
    let reason = "";
    if (closed) {
      reason = await askReason(`${mark.drink_name} zurücknehmen?`);
      if (!reason) return;
    } else if (!(await confirm({ title: "Strich zurücknehmen?", description: `${mark.drink_name} (${euro(mark.price_cents)}) bei ${guest.name}.`, confirmLabel: "Zurücknehmen", cancelLabel: "Behalten", tone: "info" }))) {
      return;
    }
    setBusy(true);
    try {
      const { data } = await api.post(`${base}/marks/${mark.id}/revoke`, { reason });
      setDetail(data);
      onChanged();
    } catch (err) {
      toast.error(tallyError(err, "Zurücknehmen hat nicht geklappt."));
    }
    setBusy(false);
  };

  const revokePayment = async (payment) => {
    const kind = { invoice: "Rechnung", carry_out: "Übertrag" }[payment.kind] || (payment.payout ? "Auszahlung" : "Zahlung");
    const what = `${kind} über ${euro(Math.abs(payment.cents))}`;
    const effect = { invoice: "Der Betrag ist dann hier wieder offen", carry_out: "Der Betrag steht dann wieder auf dieser Liste" }[payment.kind]
      || (payment.payout ? "Das Guthaben ist dann wieder da" : "Der Betrag zählt dann nicht mehr als bezahlt");
    const reason = await prompt({ title: `${what} stornieren?`, description: `Bei ${guest.name}. ${effect}. Die Zeile bleibt als storniert in der Liste und im Protokoll.`,
      label: "Grund (freiwillig)", placeholder: "z. B. falsch abgehakt", required: false, multiline: false, confirmLabel: "Stornieren" });
    if (reason === false) return;
    setBusy(true);
    try {
      const { data } = await api.post(`${base}/guests/${key}/payments/${encodeURIComponent(payment.id)}/revoke`, { reason: String(reason || "") });
      setDetail(data);
      onChanged();
      toast.success(`${what} storniert.`);
    } catch (err) {
      toast.error(tallyError(err, "Stornieren hat nicht geklappt."));
    }
    setBusy(false);
  };

  const bookCash = async (direction, cents, success) => {
    const slot = `${direction}|${cents}`;
    setBusy(true);
    let done = false;
    try {
      const { data } = await api.post(`${base}/guests/${key}/payments`, { direction, cents, tap_id: tapFor(taps.current, slot) });
      forgetTaps(taps.current, slot);
      setDetail(data);
      onChanged();
      toast.success(success);
      done = true;
    } catch (err) {
      // Nur eine klare Absage (4xx) gibt die Kennung frei. Bei Störung kann die Zahlung schon gebucht sein.
      if (refusedByServer(err)) forgetTaps(taps.current, slot);
      toast.error(tallyError(err, "Das hat nicht geklappt."));
    }
    setBusy(false);
    return done;
  };
  const payIn = (cents) => bookCash("in", cents, `${guest.name}: ${euro(cents)} eingenommen.`);
  const payOut = async (cents) => {
    const ok = await confirm({ title: `${euro(cents)} auszahlen?`, description: `${guest.name} bekommt das restliche Guthaben bar aus der Kassa zurück.`, confirmLabel: "Ausgezahlt", cancelLabel: "Zurück", tone: "info" });
    if (ok) await bookCash("out", cents, `${guest.name}: ${euro(cents)} ausgezahlt.`);
  };

  const add = async () => {
    const drink = drinks.find((item) => item.id === drinkId);
    if (!drink) return;
    let reason = "";
    if (closed) {
      reason = await askReason(`${drink.name} nachtragen?`);
      if (!reason) return;
    }
    setBusy(true);
    try {
      const { data } = await api.post(`${base}/guests/${key}/marks`, { drink_id: drink.id, reason, tap_id: newTapId() });
      setDetail(data);
      onChanged();
      toast.success(`${drink.name} bei ${guest.name} nachgetragen.`);
    } catch (err) {
      toast.error(tallyError(err, "Nachtragen hat nicht geklappt."));
    }
    setBusy(false);
  };

  if (!detail) return <p className="tls-type-small text-white/60 px-3 pb-3">Lade Striche …</p>;
  return (
    <div className="px-3 pb-3 space-y-3" data-testid={`tally-admin-marks-${guest.key}`}>
      <GuestCash detail={detail} busy={busy} onPayIn={payIn} onPayOut={payOut} testKey={guest.key} />
      <GuestPayments payments={detail.payments || []} busy={busy} onRevoke={revokePayment} testKey={guest.key} />
      {detail.marks.length ? (
        <ul className="divide-y divide-white/10 border border-white/10 rounded-sm">
          {detail.marks.map((mark) => (
            <li key={mark.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
              <div className="min-w-0 flex items-start gap-3">
              <DrinkImage src={mark.drink_image_url} size={MARK_IMAGE} className={mark.revoked_at ? "opacity-40" : ""} />
              <div className="min-w-0">
                <div className={`tls-type-small break-words ${mark.revoked_at ? "text-white/45 line-through" : "text-white/85"}`}>
                  {mark.drink_name} · <span className="tabular-nums">{euro(mark.price_cents)}</span>
                </div>
                <div className="tls-type-small text-quiet break-words">
                  {formatWhen(mark.created_at)} · {mark.via_label}{mark.device_label ? ` (${mark.device_label})` : ""}{mark.created_by_name && mark.via !== "terminal" ? ` · ${mark.created_by_name}` : ""}
                  {mark.note ? ` · Grund: ${mark.note}` : ""}
                </div>
                {mark.revoked_at ? (
                  <div className="tls-type-small text-quiet break-words">
                    zurückgenommen {formatWhen(mark.revoked_at)} · {mark.revoked_via_label}{mark.revoked_device_label ? ` (${mark.revoked_device_label})` : ""}{mark.revoked_by_name ? ` · ${mark.revoked_by_name}` : ""}{mark.revoke_reason ? ` · Grund: ${mark.revoke_reason}` : ""}
                  </div>
                ) : null}
              </div>
              </div>
              {!mark.revoked_at && canManage ? (
                <button type="button" onClick={() => revoke(mark)} disabled={busy} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label disabled:opacity-40" data-testid={`tally-admin-revoke-${mark.id}`}>
                  <Undo2 className="w-3.5 h-3.5" aria-hidden="true" /> Zurücknehmen
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : <p className="tls-type-small text-white/60">Noch keine Striche.</p>}
      {drinks.length && canManage ? (
        <div className="flex flex-wrap items-end gap-2">
          <label className="block min-w-48"><span className={labelClass}>Strich nachtragen</span>
            <select value={drinkId} onChange={(ev) => setDrinkId(ev.target.value)} className={input} data-testid={`tally-admin-add-drink-${guest.key}`}>
              {drinks.map((drink) => <option key={drink.id} value={drink.id}>{drink.name} · {euro(drink.price_cents)}{drink.active ? "" : " (inaktiv)"}</option>)}
            </select>
          </label>
          <button type="button" onClick={add} disabled={busy || !drinkId} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label disabled:opacity-40" data-testid={`tally-admin-add-${guest.key}`}>
            <Plus className="w-3.5 h-3.5" aria-hidden="true" /> Nachtragen
          </button>
        </div>
      ) : null}
    </div>
  );
}

export function EventTallyPanel({ eventId, showEvent = false }) {
  const confirm = useConfirm();
  const [tally, setTally] = useState(null);
  const [failed, setFailed] = useState("");
  const [products, setProducts] = useState(null);
  const [productId, setProductId] = useState("");
  const [productQuery, setProductQuery] = useState("");
  const [manual, setManual] = useState({ name: "", price: "", file: null });
  const [manualOpen, setManualOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState("");
  const [guestQuery, setGuestQuery] = useState("");
  const [terminalLabel, setTerminalLabel] = useState("");
  const [newTerminal, setNewTerminal] = useState(null);
  const base = `/admin/events/${eventId}/tally`;
  // Zählt eigene Änderungen: kommt ein Nachladen an, das vor einer Änderung losgeschickt wurde, gilt die Änderung.
  const changes = useRef(0);

  const load = useCallback(async () => {
    const at = changes.current;
    try {
      const { data } = await api.get(base);
      if (changes.current !== at) return;
      setTally(normalizeAdminTally(data));
      setFailed("");
    } catch (err) {
      setFailed(tallyError(err, "Die Strichliste konnte nicht geladen werden."));
    }
  }, [base]);
  useEffect(() => { load(); }, [load]);
  const enabled = Boolean(tally?.enabled);
  const manages = Boolean(tally?.can_manage);
  // Bestand und Summen bleiben aktuell, solange die Seite offen und sichtbar ist (#2655) - auch in der Kasse.
  useVisibleRefresh(load, TALLY_REFRESH_MS, { enabled: Boolean(tally) && !busy });
  useEffect(() => {
    if (!enabled || !manages || products) return;
    api.get(`${base}/products`).then(({ data }) => setProducts(data))
      .catch(() => setProducts({ available: false, reason_text: "Dolibarr ist gerade nicht erreichbar – Getränke gehen dann nur als eigener Eintrag.", products: [] }));
  }, [enabled, manages, products, base]);

  const run = async (action, success) => {
    setBusy(true);
    changes.current += 1;
    try {
      const { data } = await action();
      // Nur das Laden nennt ``can_book`` - Antworten auf Änderungen behalten den Stand.
      if (data && "drinks" in data) setTally((before) => ({ ...normalizeAdminTally(data), can_book: before?.can_book === true }));
      if (success) toast.success(success);
      // Das Getränk ist da, nur das Bild nicht (#2634): der Grund steht als Hinweis da und bleibt am Getränk stehen.
      if (data?.image_notice) toast.warning(data.image_notice);
      return data || true;
    } catch (err) {
      toast.error(tallyError(err, "Das hat nicht geklappt."));
      return false;
    } finally {
      setBusy(false);
    }
  };

  if (failed && !tally) return <p className="tls-type-small text-warn" data-testid="tally-admin-failed">{failed}</p>;
  if (!tally) return <p className="tls-type-small text-white/60">Lade die Strichliste …</p>;

  const closed = tally.status === "closed";
  const canManage = tally.can_manage;
  const chip = listChip(tally.status);
  const used = new Set(tally.drinks.map((drink) => drink.product_id).filter(Boolean));
  const offer = (products?.products || []).filter((item) => !used.has(item.id));
  const shownOffer = filterGuests(offer.map((item) => ({ ...item, name: `${item.label} ${item.ref || ""}` })), productQuery);
  const manualProblem = manual.name.trim().length < 2 ? "Name mit mindestens 2 Zeichen." : priceInputError(manual.price);
  const shownGuests = tally.guests.length >= TERMINAL_SEARCH_FROM ? filterGuests(tally.guests, guestQuery) : tally.guests;
  const showManual = manualOpen || (products && !products.available);

  const toggle = (value) => run(() => api.put(base, { enabled: value }), value ? "Strichliste ist an." : "Strichliste ist aus – Striche bleiben gespeichert.");
  const close = async () => {
    const ok = await confirm({ title: "Strichliste abschließen?", description: `Danach gehen keine neuen Striche und kein Zurücknehmen mehr – am Handy und am Terminal. Korrekturen macht nur noch die Verwaltung, mit Grund. Alle Terminal-Links werden dabei widerrufen. Offen sind ${euro(tally.totals.open_cents)}.${tally.totals.credit_cents > 0 ? ` Guthaben ist noch ${euro(tally.totals.credit_cents)} da.` : ""} Danach rechnet die Kasse unter „Abrechnen“ ab: Rechnung oder nächste Liste.`, confirmLabel: "Abschließen", cancelLabel: "Zurück" });
    if (ok) await run(() => api.post(`${base}/close`), "Die Strichliste ist abgeschlossen.");
  };
  const reopen = async () => {
    const ok = await confirm({ title: "Strichliste wieder öffnen?", description: "Dann gehen am Handy wieder Striche. Die Terminal-Links kommen nicht zurück – für ein Tablet einen neuen anlegen. Das steht im Protokoll.", confirmLabel: "Wieder öffnen", cancelLabel: "Zurück", tone: "info" });
    if (ok) await run(() => api.post(`${base}/reopen`), "Die Strichliste ist wieder offen.");
  };
  const addProduct = async () => {
    if (await run(() => api.post(`${base}/drinks`, { product_id: Number(productId) }), "Getränk aus Dolibarr aufgenommen.")) setProductId("");
  };
  const uploadImage = (drinkId, file) => {
    const body = new FormData();
    body.append("file", file);
    return api.post(`${base}/drinks/${drinkId}/image`, body, { headers: { "Content-Type": "multipart/form-data" } });
  };
  const addManual = async () => {
    const created = await run(() => api.post(`${base}/drinks`, { name: manual.name.trim(), price: manual.price.trim() }), "Getränk aufgenommen.");
    if (!created) return;
    const file = manual.file;
    setManual({ name: "", price: "", file: null });
    // Das Bild ist freiwillig: kommt es nicht durch, bleibt das Getränk - ohne Bild, mit dem Grund als Meldung.
    // Der Server nennt die Kennung des neuen Getränks (Review K2) - nie nach der Position in der Liste raten.
    if (file && created.drink_id) await run(() => uploadImage(created.drink_id, file), "Bild hochgeladen.");
  };
  const changeImage = (drink, file) => (file
    ? run(() => uploadImage(drink.id, file), "Bild hochgeladen.")
    : run(() => api.delete(`${base}/drinks/${drink.id}/image`), "Bild entfernt."));
  const changeDrink = (drink, patch) => run(() => api.patch(`${base}/drinks/${drink.id}`, patch));
  const refreshDrink = async (drink) => {
    const ok = await confirm({ title: "Aus Dolibarr neu übernehmen?", description: `Name, Preis und Bild von „${drink.name}“ kommen neu aus Dolibarr. Gesetzte Striche behalten ihren Preis.`, confirmLabel: "Übernehmen", cancelLabel: "Zurück", tone: "info" });
    if (ok) await run(() => api.patch(`${base}/drinks/${drink.id}`, { refresh: true }), "Aus Dolibarr übernommen.");
  };
  const removeDrink = async (drink) => {
    const ok = await confirm({ title: `${drink.name} entfernen?`, description: "Es hat noch keine Striche und verschwindet von der Liste.", confirmLabel: "Entfernen", cancelLabel: "Zurück" });
    if (ok) await run(() => api.delete(`${base}/drinks/${drink.id}`), "Entfernt.");
  };
  const addGuest = async (name) => {
    if (tally.guests.some((guest) => normalizeName(guest.name) === normalizeName(name))) {
      const ok = await confirm({ title: `${name} gibt es schon`, description: "Ist das eine andere Person mit demselben Namen? Am Terminal steht dann „an der Tür“ dabei.", confirmLabel: "Trotzdem hinzufügen", cancelLabel: "Zurück", tone: "info" });
      if (!ok) return false;
    }
    const added = await run(() => api.post(`${base}/guests`, { name }), `${name} ist dabei.`);
    if (added && added.guest_key) {
      setGuestQuery("");
      setOpen(added.guest_key);
    }
    return Boolean(added);
  };
  const setPaid = async (guest, paid) => {
    setBusy(true);
    // Der Haken steht sofort; die Zahlen kommen danach vom Server (auch, wenn es nicht geklappt hat).
    setTally((current) => ({ ...current, guests: current.guests.map((row) => (row.key === guest.key ? { ...row, pay_status: paid ? "paid" : "open" } : row)) }));
    try {
      await api.put(`${base}/guests/${encodeURIComponent(guest.key)}/paid`, paid ? { paid: true, amount_cents: guest.total_cents } : { paid: false });
      // „Haken weg“ storniert nur die letzte Zahlung (#2633, Teil 3) - frühere Teilzahlungen bleiben.
      toast.success(paid ? `${guest.name}: ${euro(guest.balance_cents)} bezahlt.` : `${guest.name}: letzte Zahlung storniert.`);
    } catch (err) {
      toast.error(tallyError(err, "Das hat nicht geklappt."));
    }
    await load();
    setBusy(false);
  };
  const createTerminal = async () => {
    setBusy(true);
    try {
      const { data } = await api.post(`${base}/terminals`, { label: terminalLabel.trim() });
      setNewTerminal({ ...data, url: `${window.location.origin}${data.path}` });
      setTerminalLabel("");
      await load();
    } catch (err) {
      toast.error(tallyError(err, "Das Terminal konnte nicht angelegt werden."));
    }
    setBusy(false);
  };
  const revokeTerminal = async (terminal) => {
    const ok = await confirm({ title: `${terminal.label} widerrufen?`, description: "Das Tablet mit diesem Link kann ab sofort keine Striche mehr setzen.", confirmLabel: "Widerrufen", cancelLabel: "Zurück" });
    if (ok) {
      await run(() => api.delete(`${base}/terminals/${terminal.id}`), "Widerrufen.");
      await load();
    }
  };
  const download = async (view) => {
    try {
      const { data: file } = await api.get(`${base}/export`, { params: { view }, responseType: "blob" });
      const url = URL.createObjectURL(file);
      const link = document.createElement("a");
      link.href = url;
      link.download = `strichliste${view === "marks" ? "-striche" : view === "payments" ? "-zahlungen" : ""}.csv`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      toast.error(tallyError(err, "Die CSV konnte nicht erstellt werden."));
    }
  };

  return (
    <div className="space-y-6" data-testid="tally-admin">
      {showEvent && tally.event ? <h2 className="tls-type-section break-words" data-testid="tally-admin-event">{tally.event.name}</h2> : null}
      <div className="flex flex-wrap items-center justify-between gap-3">
        {canManage ? (
          <label className="inline-flex min-h-11 items-center gap-2 tls-type-small">
            <input type="checkbox" checked={enabled} disabled={busy} onChange={(ev) => toggle(ev.target.checked)} data-testid="tally-admin-enabled" />
            Getränke-Strichliste bei diesem Event
          </label>
        ) : (
          <p className="tls-type-small text-white/60" data-testid="tally-admin-cashier">Kasse: Summen ansehen, kassieren, Guthaben auszahlen, CSV. Getränke und Terminals pflegt die Turnierleitung.</p>
        )}
        {enabled ? (
          <div className="flex flex-wrap items-center gap-2">
            <StatusChip kind={chip.kind} label={chip.label} testId="tally-admin-status" />
            {!canManage ? null : closed ? (
              <button type="button" onClick={reopen} disabled={busy} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-admin-reopen">
                <LockOpen className="w-3.5 h-3.5" aria-hidden="true" /> Wieder öffnen
              </button>
            ) : (
              <button type="button" onClick={close} disabled={busy} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-admin-close">
                <Lock className="w-3.5 h-3.5" aria-hidden="true" /> Liste abschließen
              </button>
            )}
          </div>
        ) : null}
      </div>
      {!enabled ? (
        <p className="tls-type-small text-white/60">Aus: Das Event bleibt, wie es ist. Eingeschaltet setzen Angemeldete am Handy oder am Terminal ihre Striche, bezahlt wird vor Ort.</p>
      ) : (
        <>
          {closed ? <p className="tls-type-small text-white/60" data-testid="tally-admin-closed">Abgeschlossen {formatWhen(tally.closed_at, { relative: false })}{tally.closed_by_name ? ` von ${tally.closed_by_name}` : ""}. Korrekturen gehen nur noch mit Grund.</p> : null}
          {!closed && tally.window !== "open" && tally.window_text ? (
            <p className="tls-type-small text-white/60" data-testid="tally-admin-window">{tally.window_text} Du korrigierst hier jederzeit.</p>
          ) : null}

          {/* Getränke */}
          {canManage ? (
          <section className="space-y-3" data-testid="tally-admin-drinks">
            <h4 className="tls-type-card">Getränke</h4>
            {tally.drinks.length ? (
              <ul className="space-y-2">
                {tally.drinks.map((drink) => <DrinkRow key={`${drink.id}-${drink.price_cents}-${drink.name}`} drink={drink} busy={busy} onChange={changeDrink} onRefresh={refreshDrink} onRemove={removeDrink} onImage={changeImage} />)}
              </ul>
            ) : <p className="tls-type-small text-white/60">Noch keine Getränke – unten aus Dolibarr wählen.</p>}
            {products === null ? <p className="tls-type-small text-white/60">Lade die Produkte aus Dolibarr …</p> : products.available ? (
              <div className="flex flex-wrap items-end gap-2">
                {/* Ohne Kategorie „Getränke“ kommen alle Waren - mit Suche, damit die Auswahl handlich bleibt. */}
                {products.source !== "category" ? (
                  <label className="block min-w-48"><span className={labelClass}>Suchen</span>
                    <input value={productQuery} onChange={(ev) => setProductQuery(ev.target.value)} className={input} placeholder="Bier" data-testid="tally-admin-product-search" />
                  </label>
                ) : null}
                <label className="block grow min-w-60"><span className={labelClass}>Aus Dolibarr hinzufügen</span>
                  <select value={productId} onChange={(ev) => setProductId(ev.target.value)} className={input} data-testid="tally-admin-product">
                    <option value="">– Produkt wählen –</option>
                    {shownOffer.map((item) => <option key={item.id} value={item.id}>{item.label} · {euro(item.amount_cents)}{item.kind === "service" ? " (Leistung)" : ""}</option>)}
                  </select>
                </label>
                <button type="button" onClick={addProduct} disabled={busy || !productId} className="tls-btn tls-btn--primary min-h-11 inline-flex items-center gap-2 px-4 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-admin-product-add">
                  <Plus className="w-3.5 h-3.5" aria-hidden="true" /> Hinzufügen
                </button>
                <p className="w-full tls-type-small text-quiet" data-testid="tally-admin-product-source">
                  {products.source === "category" ? `Aus der Dolibarr-Kategorie „${products.category_label}“.` : "Alle verkäuflichen Waren aus Dolibarr – mit einer Kategorie „Getränke“ in Dolibarr kommen nur deren Artikel."}
                  {products.source !== "category" && products.source_note ? ` ${products.source_note}` : ""}
                  {products.complete === false ? ` Es sind mehr als ${products.limit} Artikel – nicht alle stehen in der Auswahl.` : ""}
                  {!offer.length ? " Alle stehen schon auf der Liste." : ""}
                  {` Das erste Bild unter „Verknüpfte Dateien“ des Produkts kommt mit. ${IMAGE_RULE}`}
                </p>
              </div>
            ) : (
              <p className="flex items-start gap-2 border border-warn/40 bg-warn/10 rounded-sm px-3 py-2 tls-type-small text-warn" data-testid="tally-admin-dolibarr-off">
                <TriangleAlert className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" /> {products.reason_text}
              </p>
            )}
            {products?.available && !manualOpen ? (
              <button type="button" onClick={() => setManualOpen(true)} className="tls-btn tls-btn--quiet min-h-11 px-3 rounded-sm tls-type-label" data-testid="tally-admin-manual-open">Eigener Eintrag (ohne Dolibarr)</button>
            ) : null}
            {showManual ? (
              <div className="grid gap-2 md:grid-cols-[1fr_10rem_auto] items-end border border-white/10 rounded-sm p-3" data-testid="tally-admin-manual">
                <label className="block"><span className={labelClass}>Name (eigener Eintrag)</span>
                  <input value={manual.name} onChange={(ev) => setManual((value) => ({ ...value, name: ev.target.value }))} maxLength={80} className={input} placeholder="Glühwein" data-testid="tally-admin-manual-name" />
                </label>
                <label className="block"><span className={labelClass}>Preis €</span>
                  <input value={manual.price} onChange={(ev) => setManual((value) => ({ ...value, price: ev.target.value }))} inputMode="decimal" className={`${input} tabular-nums`} placeholder="3,50" data-testid="tally-admin-manual-price" />
                </label>
                <button type="button" onClick={addManual} disabled={busy || Boolean(manualProblem)} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-4 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-admin-manual-add">
                  <Plus className="w-3.5 h-3.5" aria-hidden="true" /> Hinzufügen
                </button>
                <label className="md:col-span-3 flex flex-wrap items-center gap-3">
                  <span className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label cursor-pointer">
                    <ImageUp className="w-3.5 h-3.5" aria-hidden="true" /> {manual.file ? "Anderes Bild" : "Bild wählen (freiwillig)"}
                  </span>
                  <input type="file" accept={IMAGE_ACCEPT} className="sr-only" data-testid="tally-admin-manual-image"
                    onChange={(ev) => { const file = ev.target.files?.[0] || null; ev.target.value = ""; setManual((value) => ({ ...value, file })); }} />
                  <span className="tls-type-small text-quiet break-all" data-testid="tally-admin-manual-image-name">{manual.file ? manual.file.name : "ohne Bild"}</span>
                </label>
                <p className="md:col-span-3 tls-type-small text-quiet">
                  Gekennzeichnet als „eigener Eintrag“ – für eine spätere Rechnung in Dolibarr fehlt dann das Produkt. {IMAGE_RULE}
                </p>
              </div>
            ) : null}
          </section>
          ) : null}

          {/* Bestand aus dem Dolibarr-Lager (#2655) - Verwaltung und Kasse. */}
          <StockSection base={base} tally={tally} busy={busy} run={run} />

          {/* Terminals */}
          {canManage ? (
          <section className="space-y-3" data-testid="tally-admin-terminals">
            <h4 className="tls-type-card inline-flex items-center gap-2"><MonitorSmartphone className="w-4 h-4 text-event" aria-hidden="true" /> Terminals vor Ort</h4>
            <p className="tls-type-small text-white/60">
              Ein Link je Tablet: Er zeigt die Namen der Angemeldeten (auch wenn die Teilnehmerliste nicht öffentlich ist) und die Getränke
              und setzt Striche – sonst nichts. Anlegen geht jederzeit; Striche nimmt er ab zwei Stunden vor Beginn bis zwölf Stunden nach dem Ende. Beim Abschließen der Liste werden alle Links widerrufen.
            </p>
            {tally.terminals.length ? (
              <ul className="divide-y divide-white/10 border border-white/10 rounded-sm">
                {tally.terminals.map((terminal) => (
                  <li key={terminal.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                    <div className="min-w-0">
                      <div className="tls-type-small text-white/85 break-words">{terminal.label}</div>
                      <div className="tls-type-small text-quiet">{terminal.last_used_at ? `zuletzt ${formatWhen(terminal.last_used_at)}` : "noch nicht benutzt"}</div>
                    </div>
                    <button type="button" onClick={() => revokeTerminal(terminal)} disabled={busy} className="tls-btn tls-btn--quiet min-h-11 px-3 rounded-sm tls-type-label disabled:opacity-40">Widerrufen</button>
                  </li>
                ))}
              </ul>
            ) : null}
            <div className="flex flex-wrap items-end gap-2">
              <label className="block grow min-w-48"><span className={labelClass}>Name des Tablets</span>
                <input value={terminalLabel} onChange={(ev) => setTerminalLabel(ev.target.value)} maxLength={60} className={input} placeholder="Tablet Bar" data-testid="tally-admin-terminal-label" />
              </label>
              <button type="button" onClick={createTerminal} disabled={busy} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-admin-terminal-create">
                <Plus className="w-3.5 h-3.5" aria-hidden="true" /> Terminal-Link anlegen
              </button>
            </div>
            {newTerminal ? (
              <div className="border border-event/40 rounded-sm p-3 space-y-2" data-testid="tally-admin-terminal-new">
                <p className="tls-type-small text-white/85">Link für „{newTerminal.label}“ – nur jetzt sichtbar. Am Tablet öffnen und als Lesezeichen speichern.</p>
                <div className="flex flex-wrap items-center gap-2">
                  <code className="grow min-w-0 break-all bg-surface-0 border border-white/10 rounded-sm px-3 py-2 tls-type-small" data-testid="tally-admin-terminal-url">{newTerminal.url}</code>
                  <button type="button" onClick={() => navigator.clipboard?.writeText(newTerminal.url).then(() => toast.success("Link kopiert."), () => toast.error("Kopieren ging nicht – bitte markieren."))}
                    className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label">
                    <Copy className="w-3.5 h-3.5" aria-hidden="true" /> Kopieren
                  </button>
                </div>
              </div>
            ) : null}
          </section>
          ) : null}

          {/* Summen */}
          <section className="space-y-3" data-testid="tally-admin-sums">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h4 className="tls-type-card">Summen je Person</h4>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => download("people")} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label" data-testid="tally-admin-export">
                  <Download className="w-3.5 h-3.5" aria-hidden="true" /> CSV je Person
                </button>
                <button type="button" onClick={() => download("marks")} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label" data-testid="tally-admin-export-marks">
                  <Download className="w-3.5 h-3.5" aria-hidden="true" /> CSV alle Striche
                </button>
                <button type="button" onClick={() => download("payments")} className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-2 px-3 rounded-sm tls-type-label" data-testid="tally-admin-export-payments">
                  <Download className="w-3.5 h-3.5" aria-hidden="true" /> CSV alle Zahlungen
                </button>
              </div>
            </div>
            <p className="tls-type-small text-white/85" data-testid="tally-admin-totals">
              Gesamt <span className="tls-type-num">{euro(tally.totals.total_cents)}</span> · bezahlt <span className="tls-type-num">{euro(tally.totals.paid_cents)}</span> · offen <span className="tls-type-num">{euro(tally.totals.open_cents)}</span>
              {` · ${tally.totals.marks} ${tally.totals.marks === 1 ? "Strich" : "Striche"} · ${tally.totals.open_guests} ${tally.totals.open_guests === 1 ? "Person" : "Personen"} offen`}
            </p>
            {tally.totals.invoiced_cents > 0 || tally.totals.moved_debt_cents > 0 || tally.totals.moved_credit_cents > 0 ? (
              <p className="tls-type-small text-white/85" data-testid="tally-admin-settled">
                {[tally.totals.invoiced_cents > 0 ? `auf Rechnung ${euro(tally.totals.invoiced_cents)}` : "",
                  tally.totals.moved_debt_cents > 0 ? `offen auf die nächste Liste ${euro(tally.totals.moved_debt_cents)}` : "",
                  tally.totals.moved_credit_cents > 0 ? `Guthaben auf die nächste Liste ${euro(tally.totals.moved_credit_cents)}` : ""].filter(Boolean).join(" · ")}
              </p>
            ) : null}
            {tally.totals.credit_cents > 0 ? (
              <p className="tls-type-small text-white/85" data-testid="tally-admin-credit">
                In der Kassa aus der Strichliste <span className="tls-type-num">{euro(tally.totals.cash_cents)}</span>, davon <span className="tls-type-num">{euro(tally.totals.credit_cents)}</span> Guthaben
                {` von ${tally.totals.credit_guests} ${tally.totals.credit_guests === 1 ? "Person" : "Personen"}`}
              </p>
            ) : null}
            {canManage && !closed ? <AddGuest busy={busy} onAdd={addGuest} /> : null}
            {tally.guests.length >= TERMINAL_SEARCH_FROM ? (
              <label className="relative block sm:max-w-xs">
                <span className="sr-only">Person suchen</span>
                <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-white/45" aria-hidden="true" />
                <input value={guestQuery} onKeyDown={onEnter(() => {})} onChange={(ev) => setGuestQuery(ev.target.value)} placeholder="Person suchen" className={`${input} pl-9`} data-testid="tally-admin-guest-search" />
              </label>
            ) : null}
            {tally.guests.length && !shownGuests.length ? <p className="tls-type-small text-white/60">Kein Name passt – Suche ändern.</p> : null}
            {shownGuests.length ? (
              <ul className="divide-y divide-white/10 border border-white/10 rounded-sm">
                {shownGuests.map((guest) => {
                  const pay = payChip(guest);
                  const expanded = open === guest.key;
                  return (
                    <li key={guest.key} data-testid={`tally-admin-guest-${guest.key}`}>
                      {/* Zwei Spalten: Text links (bricht um), Knöpfe rechts in fester Reihenfolge - in jeder Zeile gleich ausgerichtet. */}
                      <div className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto] items-center px-3 py-2">
                        <div className="min-w-0">
                          <div className="tls-type-small text-white/85 break-words">
                            {guest.name}{guest.tag ? ` (${guest.tag})` : ""}{guest.kind === "door" ? " · an der Tür" : ""}{guest.kind === "companion" && !guest.tag ? " · Begleitung" : ""}{!guest.registered ? " · nicht mehr angemeldet" : ""}
                          </div>
                          <div className="tls-type-small text-quiet">
                            {guest.count} {guest.count === 1 ? "Strich" : "Striche"} · <span className="tabular-nums">{euro(guest.total_cents)}</span>
                            {cashOf(guest) > 0 ? ` · bezahlt ${euro(cashOf(guest))}${guest.payment_count > 1 ? ` in ${guest.payment_count} Zahlungen` : ""}${guest.paid_by_name ? ` (${guest.payment_count > 1 ? "zuletzt " : ""}${guest.paid_by_name}, ${formatWhen(guest.paid_at)})` : ""}` : ""}
                            {accountParts(guest).map((part) => ` · ${part}`).join("")}
                            {guest.invoice?.ref ? ` (${guest.invoice.ref}, ${guest.invoice.label})` : guest.invoice ? ` (${guest.invoice.label})` : ""}
                            {guest.account_cents && guest.account_cents !== -guest.moved_cents ? ` · Getränkekonto ${euro(Math.abs(guest.account_cents))} ${guest.account_cents > 0 ? "Guthaben" : "offen"}` : ""}
                            {guest.balance_cents > 0 && (cashOf(guest) > 0 || guest.carry_cents) ? ` · offen ${euro(guest.balance_cents)}` : ""}
                            {guest.overpaid_cents > 0 ? ` · Guthaben ${euro(guest.overpaid_cents)}` : ""}
                            {guest.revoked_count > 0 ? ` · ${guest.revoked_count} zurückgenommen` : ""}
                          </div>
                        </div>
                        <div className="flex items-center gap-2 sm:justify-end">
                          <StatusChip kind={pay.kind} variant={pay.variant} label={pay.label} testId={`tally-admin-pay-${guest.key}`} />
                          <label className={`inline-flex min-h-11 items-center gap-2 tls-type-small${canTick(guest) ? "" : " opacity-40"}`}>
                            <input type="checkbox" checked={guest.pay_status === "paid" && !isSettled(guest)} disabled={busy || !canTick(guest)}
                              onChange={(ev) => setPaid(guest, ev.target.checked)} data-testid={`tally-admin-paid-${guest.key}`} /> bezahlt
                          </label>
                          <button type="button" onClick={() => setOpen(expanded ? "" : guest.key)} aria-expanded={expanded}
                            className="tls-btn tls-btn--quiet min-h-11 inline-flex items-center gap-1 px-3 rounded-sm tls-type-label" data-testid={`tally-admin-open-${guest.key}`}>
                            Kasse {expanded ? <ChevronUp className="w-3.5 h-3.5" aria-hidden="true" /> : <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />}
                          </button>
                        </div>
                      </div>
                      {expanded ? <GuestMarks eventId={eventId} guest={guest} drinks={tally.drinks} closed={closed} onChanged={load} canManage={canManage} /> : null}
                    </li>
                  );
                })}
              </ul>
            ) : null}
            {!tally.guests.length ? <p className="tls-type-small text-white/60">Noch niemand angemeldet.</p> : null}
          </section>

          {tally.can_book ? <TallySettle base={base} refresh={`${tally.status}:${tally.totals.total_cents}:${tally.totals.open_cents}:${tally.totals.credit_cents}`} onSettled={load} /> : null}
          {tally.can_book ? <TallySale base={base} refresh={`${tally.status}:${tally.totals.total_cents}:${tally.totals.paid_cents}:${tally.totals.open_cents}:${tally.totals.credit_cents}`} /> : null}
        </>
      )}
    </div>
  );
}

export default EventTallyPanel;
