import { useState } from "react";
import { amountCents, euro } from "@/lib/eventTally";

// Selbst einzahlen an der Getränke-Strichliste, auf Vertrauen: Geld in die Kassa werfen, Betrag antippen. Dieselben Kacheln
// am Terminal (groß) und auf der Event-Seite am Handy. „Passend“ steht nur da, wenn etwas offen ist; alles darüber ist
// Guthaben für die nächsten Getränke. Ein Tipp bucht sofort - vertippt nimmt man es gleich danach zurück.

const AMOUNTS = [500, 1000, 2000, 5000];

export function CashTiles({ balanceCents = 0, busy, onPay, large = false, testId }) {
  const [own, setOwn] = useState("");
  const cents = amountCents(own);
  const tile = `tally-press tally-tile w-full rounded-sm px-3 flex flex-col items-center justify-center text-center disabled:opacity-40 ${large ? "min-h-28 py-4 gap-1" : "min-h-14 py-2"}`;
  const number = `${large ? "tls-type-title" : "tls-type-card"} tls-type-num`;
  const submit = async (ev) => {
    ev.preventDefault();
    if (cents && await onPay(cents)) setOwn("");
  };
  return (
    <div className="space-y-4" data-testid={testId}>
      {balanceCents > 0 ? (
        <button type="button" onClick={() => onPay(balanceCents)} disabled={busy} className={tile} data-testid={`${testId}-exact`}>
          <span className={number}>{euro(balanceCents)}</span>
          <span className={large ? "tls-type-card text-white/70" : "tls-type-small text-white/60"}>Passend – alles, was offen ist</span>
        </button>
      ) : null}
      <ul className={`grid gap-3 ${large ? "grid-cols-2 md:grid-cols-4" : "grid-cols-4"}`} aria-label="Beträge">
        {AMOUNTS.map((amount) => (
          <li key={amount}>
            <button type="button" onClick={() => onPay(amount)} disabled={busy} className={tile} data-testid={`${testId}-${amount}`}>
              <span className={number}>{amount / 100} €</span>
            </button>
          </li>
        ))}
      </ul>
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <label className={large ? "block w-56" : "block w-32"}>
          <span className="tls-type-label text-white/45 block mb-1">Anderer Betrag</span>
          <input value={own} onChange={(ev) => setOwn(ev.target.value)} inputMode="decimal" autoComplete="off" placeholder="z. B. 7,50"
            className={`w-full bg-surface-1 border border-white/10 focus:border-event rounded-sm px-3 tabular-nums ${large ? "min-h-16 tls-type-card" : "min-h-11 tls-type-small"}`} data-testid={`${testId}-own`} />
        </label>
        <button type="submit" disabled={busy || !cents} className={`tally-press tls-btn tls-btn--primary rounded-sm tls-type-label disabled:opacity-40 ${large ? "min-h-16 px-8" : "min-h-11 px-4"}`} data-testid={`${testId}-own-pay`}>Eintragen</button>
        {own.trim() && !cents ? <p className="w-full tls-type-small text-warn" role="status">Betrag wie 7,50 eingeben, höchstens 500 €.</p> : null}
      </form>
    </div>
  );
}
