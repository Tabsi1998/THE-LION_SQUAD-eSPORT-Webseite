// Steuerregeln des Shops (#1701): das Ergebnis der steuerlichen Klärung mit der Vereinsbuchhaltung als Einstellung -
// Steuerprofil für Versand und Zusatzkosten, Pflichttext auf jeder Shop-Rechnung und die jährliche Umsatzgrenze, ab der
// die Seite warnt. Keine Sätze, keine Beträge im Code; jede Bestellung friert Profil und Text beim Bestellen ein.
// Die Regeln selbst stehen in docs/ABRECHNUNG.md (Abschnitt „Steuerliche Klärung des Shops“).
import { useState } from "react";
import { Scale } from "lucide-react";
import { api } from "@/lib/api";
import { formatCents, parseEuro } from "@/lib/billing";
import { ReasonedButton } from "./ShopReasonedButton";

const BASE = "/admin/shop/config";

function limitFromInput(text) {
  if (!String(text ?? "").trim()) return null;
  const cents = parseEuro(text);
  return cents === null ? Number.NaN : cents;
}

function limitToInput(cents) {
  return cents === null || cents === undefined ? "" : (cents / 100).toFixed(2).replace(".", ",");
}

export function RevenueWarning({ revenue }) {
  if (!revenue?.warning) return null;
  return (
    <div role="alert" className={`border rounded-sm p-3 tls-type-small max-w-4xl mt-4 ${revenue.reached ? "border-warn bg-warn/20" : "border-warn/40 bg-warn/10"}`}
      data-testid="shop-revenue-warning">
      {revenue.warning} Umsatz {revenue.year}: {formatCents(revenue.total_cents)} von {formatCents(revenue.limit_cents)}.
    </div>
  );
}

export function ShopTaxRules({ data, busy, run, Section }) {
  const { config } = data;
  const profiles = data.tax_profiles || [];
  const revenue = data.revenue;
  const noteLimit = data.limits?.invoice_tax_note ?? 300;
  const [profile, setProfile] = useState(config.shipping_tax_profile ?? "");
  const [note, setNote] = useState(config.invoice_tax_note ?? "");
  const [limit, setLimit] = useState(limitToInput(config.revenue_limit_cents));
  const limitCents = limitFromInput(limit);
  const valid = (limitCents === null || (Number.isInteger(limitCents) && limitCents >= 1))
    && note.trim().length <= noteLimit;
  // Wie der Server (clean_tax_note): Leerräume zusammengelegt - sonst bliebe der Knopf nach dem Speichern stehen.
  const cleanNote = note.split(/\s+/).filter(Boolean).join(" ");
  const changed = (profile || null) !== (config.shipping_tax_profile ?? null)
    || cleanNote !== (config.invoice_tax_note ?? "")
    || limitCents !== (config.revenue_limit_cents ?? null);

  return (
    <Section title="Steuerregeln (#1701)" icon={Scale} testId="shop-tax-rules">
      <p className="tls-type-small text-white/65">
        Was die Vereinsbuchhaltung schriftlich entschieden hat. Gilt für neue Bestellungen; bestehende behalten ihren Stand.
        „Steuer geklärt“ lässt sich erst freigeben, wenn das Steuerprofil gesetzt und unter Rechnungsangaben „Steuersätze geprüft“ bestätigt ist
        ({config.tax_rates_confirmed ? "bestätigt" : "noch nicht bestätigt"}).
      </p>
      {config.tax_cleared && !config.tax_rates_confirmed && (
        <p role="alert" className="tls-type-small text-warn" data-testid="shop-tax-stale">
          „Steuer geklärt“ ist freigegeben, aber „Steuersätze geprüft“ ist nicht mehr bestätigt. Bitte mit dem Kassier klären.
        </p>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1 tls-type-small">
          <span className="text-white/60">Steuerprofil für Versand und Zusatzkosten</span>
          <select value={profile} onChange={(event) => setProfile(event.target.value)} disabled={!!busy}
            className="min-h-10 bg-black/40 border border-white/15 rounded-sm px-3 text-sm focus:border-brand outline-none" data-testid="shop-tax-profile">
            <option value="">offen – noch nicht entschieden</option>
            {profiles.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 tls-type-small">
          <span className="text-white/60">Umsatzgrenze im Jahr (Warnung, leer = keine)</span>
          <input value={limit} onChange={(event) => setLimit(event.target.value)} inputMode="decimal" disabled={!!busy}
            aria-invalid={valid ? undefined : "true"}
            className="min-h-10 bg-black/40 border border-white/15 rounded-sm px-3 text-sm focus:border-brand outline-none" data-testid="shop-revenue-limit" />
        </label>
        <label className="flex flex-col gap-1 tls-type-small sm:col-span-2">
          <span className="text-white/60">Pflichttext auf jeder Shop-Rechnung (leer = keiner)</span>
          <input value={note} onChange={(event) => setNote(event.target.value)} maxLength={noteLimit} disabled={!!busy}
            className="min-h-10 bg-black/40 border border-white/15 rounded-sm px-3 text-sm focus:border-brand outline-none" data-testid="shop-tax-note" />
        </label>
      </div>
      {revenue && (
        <p className="tls-type-small text-white/55" data-testid="shop-revenue">
          Shop-Umsatz {revenue.year}: {formatCents(revenue.total_cents)}
          {revenue.limit_cents ? ` von ${formatCents(revenue.limit_cents)} (${revenue.percent} %)` : " – keine Grenze gesetzt"}
        </p>
      )}
      {changed && (
        <ReasonedButton id="shop-tax-rules-save" label="Steuerregeln speichern" busy={busy === "tax-rules"} required
          disabled={!valid} blockedHint="Umsatzgrenze als Betrag in Euro angeben oder leer lassen."
          onSubmit={(reason) => run("tax-rules", () => api.patch(BASE, {
            shipping_tax_profile: profile || null, invoice_tax_note: cleanNote, revenue_limit_cents: limitCents, reason,
          }), "Steuerregeln gespeichert.")} />
      )}
    </Section>
  );
}
