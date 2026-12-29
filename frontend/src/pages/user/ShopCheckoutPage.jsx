import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, formatRequestError } from "@/lib/api";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { formatCents } from "@/lib/billing";
import CheckoutMockups from "./CheckoutMockups";
import {
  BILLING_FIELDS, EMPTY_BILLING, EMPTY_SHIPPING, SHIPPING_FIELDS, addressProblems, deliveryText, forgetOrderKey, orderBody, orderKey, pendingOrderKey, shippingFrom,
} from "@/lib/shopCheckout";

// Kasse des Shops (#1714): Rechnungs- und Lieferanschrift (nur Österreich), Vorschau des gedruckten Texts bestätigen,
// Bedingungen akzeptieren, zahlungspflichtig bestellen. Positionen und Preise kommen vom Server aus dem eigenen Warenkorb;
// derselbe Bestellschlüssel bei Doppelklick und Reload verhindert eine zweite Bestellung, und nach einem Reload führt die
// Kasse zur schon angelegten Bestellung. Den Gesamtbetrag samt Versand rechnet die Seite, sobald die Lieferanschrift
// stimmt, und zeigt ihn direkt über „Zahlungspflichtig bestellen“ (§ 8 FAGG); der Server bestellt nur zu diesem Betrag.
// Positionen mit Gamertag zeigen das Mockup von Printful mit dem eigenen Namen (#1710) – ohne bestellt der Server nicht.

const QUOTE_DELAY_MS = 400;

const INPUT = "w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm";

function AddressFields({ prefix, fields, value, problems, onChange }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {fields.map((field) => (
        <label key={field.key} className={field.key === "street" || field.key === "name" || field.key === "recipient" ? "block sm:col-span-2" : "block"}>
          <span className="block tls-type-label text-white/60 mb-1">{field.label}</span>
          <input
            value={value[field.key] || ""}
            onChange={(event) => onChange({ ...value, [field.key]: event.target.value })}
            autoComplete={field.autoComplete}
            maxLength={field.max}
            aria-invalid={Boolean(problems[field.key])}
            data-testid={`checkout-${prefix}-${field.key}`}
            className={INPUT}
          />
          {problems[field.key] ? <span role="alert" className="mt-1 block tls-type-small text-warn">{problems[field.key]}</span> : null}
        </label>
      ))}
      <div className="block">
        <span className="block tls-type-label text-white/60 mb-1">Land</span>
        <p className="py-2 tls-type-body text-white/80" data-testid={`checkout-${prefix}-country`}>Österreich</p>
      </div>
    </div>
  );
}

function CartLines({ items }) {
  return (
    <ul className="divide-y divide-white/10" data-testid="checkout-cart">
      {items.map((row) => (
        <li key={row.position} className="flex items-start justify-between gap-4 py-3">
          <div className="min-w-0">
            <p className="tls-type-body text-white">{row.quantity} × {row.product_title}</p>
            <p className="tls-type-small text-quiet">{row.variant_display || row.variant_label}{row.gamertag ? ` · Gamertag „${row.gamertag}“` : ""}</p>
            {row.problem ? <p className="tls-type-small text-warn">{row.problem}</p> : null}
          </div>
          <span className="tls-type-body text-white/80 whitespace-nowrap">{row.line_total_cents != null ? formatCents(row.line_total_cents) : "–"}</span>
        </li>
      ))}
    </ul>
  );
}

export default function ShopCheckoutPage() {
  const navigate = useNavigate();
  const [state, setState] = useState({ loading: true, data: null, missing: false, error: "" });
  const [billing, setBilling] = useState(EMPTY_BILLING);
  const [shipping, setShipping] = useState(EMPTY_SHIPPING);
  const [separate, setSeparate] = useState(false);
  const [preview, setPreview] = useState(false);
  const [mockupsReady, setMockupsReady] = useState(false);
  const [terms, setTerms] = useState(false);
  const [consent, setConsent] = useState(() => new Set());
  const [shown, setShown] = useState(false);
  const [quote, setQuote] = useState(null);
  const [quoteState, setQuoteState] = useState("idle");
  const [requote, setRequote] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const sending = useRef(false);

  useEffect(() => {
    let live = true;
    const pending = pendingOrderKey();
    api.get("/shop/checkout", pending ? { params: { key: pending } } : undefined)
      .then(({ data }) => {
        if (!live) return;
        if (data.placed_order_id) {
          // Reload nach dem Absenden: die Bestellung gibt es schon - dorthin, nie ein zweites Mal bestellen.
          forgetOrderKey();
          navigate(`/shop/bestellung/${encodeURIComponent(data.placed_order_id)}`, { replace: true });
          return;
        }
        setState({ loading: false, data, missing: false, error: "" });
      })
      .catch((exc) => {
        if (!live) return;
        const status = exc?.response?.status;
        setState({ loading: false, data: null, missing: status === 404, error: status === 404 ? "" : formatRequestError(exc, "Die Kasse lässt sich gerade nicht laden.") });
      });
    return () => { live = false; };
  }, [navigate]);

  const billingProblems = useMemo(() => addressProblems(billing, BILLING_FIELDS), [billing]);
  const shippingProblems = useMemo(() => (separate ? addressProblems(shipping, SHIPPING_FIELDS) : {}), [separate, shipping]);
  const data = state.data;
  const cart = data?.cart;
  const previewItems = (cart?.items || []).filter((row) => data?.preview_positions?.includes(row.position));
  const numberPositions = data?.number_positions || [];
  const hasMockups = Boolean(data?.mockup_positions?.length);

  const hasCart = Boolean(cart?.items?.length);
  const shippingReady = hasCart && !Object.keys(addressProblems(shippingFrom(billing, shipping, separate), SHIPPING_FIELDS)).length;
  const shippingText = JSON.stringify(orderBody({ billing, shipping, separate }).shipping_address);
  const consentText = [...consent].sort((a, b) => a - b).join(",");

  // Der Gesamtbetrag rechnet sich von selbst, sobald die Lieferanschrift stimmt - kein freiwilliger Knopf.
  useEffect(() => {
    setQuote(null);
    if (!shippingReady) { setQuoteState("idle"); return undefined; }
    let live = true;
    setQuoteState("loading");
    const timer = setTimeout(async () => {
      try {
        const { data: answer } = await api.post("/shop/checkout/quote", {
          shipping_address: JSON.parse(shippingText), number_consent: consentText ? consentText.split(",").map(Number) : [],
        });
        if (live) { setQuote(answer); setQuoteState("ready"); }
      } catch (exc) {
        if (live) { setQuoteState("failed"); setError(formatRequestError(exc, "Der Betrag lässt sich gerade nicht berechnen.")); }
      }
    }, QUOTE_DELAY_MS);
    return () => { live = false; clearTimeout(timer); };
  }, [shippingReady, shippingText, consentText, requote]);

  const submit = async (event) => {
    event.preventDefault();
    setShown(true);
    setError("");
    if (Object.keys(billingProblems).length || Object.keys(shippingProblems).length) {
      setError("Bitte die Anschrift vervollständigen.");
      return;
    }
    if (hasMockups && !mockupsReady) { setError("Bitte warte auf die Vorschau mit deinem Gamertag."); return; }
    if (previewItems.length && !preview) { setError("Bitte den gedruckten Text bestätigen."); return; }
    if (numberPositions.some((position) => !consent.has(position))) { setError("Für den Druck der Vereinsnummer brauchen wir deine Einwilligung."); return; }
    if (!terms) { setError("Bitte die Bedingungen akzeptieren."); return; }
    if (!quote) { setError("Einen Moment – der Gesamtbetrag wird noch berechnet."); return; }
    // Ein zweiter Klick, solange der erste läuft, schickt nichts - und ein Reload nimmt denselben Schlüssel.
    if (sending.current) return;
    sending.current = true;
    setBusy(true);
    try {
      const body = orderBody({ key: orderKey(), billing, shipping, separate, termsVersion: data.terms.version, previewConfirmed: preview, numberConsent: consent, totalCents: quote.total_cents });
      const { data: answer } = await api.post("/shop/checkout/orders", body);
      forgetOrderKey();
      navigate(`/shop/bestellung/${encodeURIComponent(answer.order.id)}`, { replace: true, state: { order: answer.order } });
    } catch (exc) {
      const detail = String(exc?.response?.data?.detail || "");
      if (exc?.response?.status === 409 && /Gesamtbetrag/.test(detail)) setRequote((count) => count + 1);
      if (exc?.response?.status === 409 && /neu laden/.test(detail)) forgetOrderKey();
      setError(formatRequestError(exc, "Die Bestellung hat nicht geklappt. Bitte noch einmal versuchen."));
    } finally {
      sending.current = false;
      setBusy(false);
    }
  };

  return (
    <PublicLayout>
      <main className="tls-container tls-section" data-testid="shop-checkout">
        <div className="max-w-3xl">
          <span className="tls-type-label text-brand">Vereinsshop</span>
          <h1 className="tls-type-title mt-2"><ShortCaps>Kasse</ShortCaps></h1>
          {state.loading ? <p className="mt-6 tls-type-body text-white/60">Lade die Kasse …</p> : null}
          {state.missing ? <p className="mt-6 tls-type-body text-white/60" data-testid="checkout-missing">Den Shop gibt es gerade nicht.</p> : null}
          {state.error ? <p role="alert" className="mt-6 tls-type-body text-warn">{state.error}</p> : null}
          {cart && !cart.items.length ? (
            <p className="mt-6 tls-type-body text-white/60" data-testid="checkout-empty">Dein Warenkorb ist leer.</p>
          ) : null}
          {cart && cart.items.length ? (
            <form onSubmit={submit} noValidate className="mt-6 space-y-8">
              {cart.notices?.map((notice) => <p key={notice} role="status" className="tls-type-small text-warn">{notice}</p>)}
              <section aria-labelledby="checkout-cart-title">
                <h2 id="checkout-cart-title" className="tls-type-heading">Dein Warenkorb</h2>
                <CartLines items={cart.items} />
                <p className="mt-2 flex justify-between tls-type-body">
                  <span>Artikel</span><span data-testid="checkout-items-total">{formatCents(cart.items_total_cents)}</span>
                </p>
                <p className="tls-type-small text-quiet">{cart.note}</p>
              </section>

              <section aria-labelledby="checkout-billing-title" className="space-y-3">
                <h2 id="checkout-billing-title" className="tls-type-heading">Rechnungsanschrift</h2>
                <AddressFields prefix="billing" fields={BILLING_FIELDS} value={billing} problems={shown ? billingProblems : {}} onChange={(next) => { setBilling(next); setQuote(null); }} />
              </section>

              <section aria-labelledby="checkout-shipping-title" className="space-y-3">
                <h2 id="checkout-shipping-title" className="tls-type-heading">Lieferung</h2>
                <label className="flex items-center gap-2 tls-type-body">
                  <input type="checkbox" checked={separate} onChange={(event) => { setSeparate(event.target.checked); setQuote(null); }} data-testid="checkout-separate" />
                  An eine andere Anschrift oder einen anderen Empfänger liefern
                </label>
                {separate ? (
                  <AddressFields prefix="shipping" fields={SHIPPING_FIELDS} value={shipping} problems={shown ? shippingProblems : {}} onChange={(next) => { setShipping(next); setQuote(null); }} />
                ) : <p className="tls-type-small text-quiet">Wir liefern an die Rechnungsanschrift – nur innerhalb Österreichs.</p>}
              </section>

              {previewItems.length ? (
                <section aria-labelledby="checkout-preview-title" className="space-y-2">
                  <h2 id="checkout-preview-title" className="tls-type-heading">Vorschau prüfen</h2>
                  <p className="tls-type-small text-quiet">Personalisierte Artikel werden genau so gedruckt und lassen sich nicht umtauschen.</p>
                  {hasMockups ? <CheckoutMockups onReadyChange={setMockupsReady} /> : null}
                  <ul className="space-y-1" data-testid="checkout-preview">
                    {previewItems.map((row) => (
                      <li key={row.position} className="tls-type-body">
                        Position {row.position}: {row.product_title}{row.gamertag ? <> – Aufdruck <strong>„{row.gamertag}“</strong></> : null}
                        {numberPositions.includes(row.position) ? " – mit deiner Vereinsnummer" : null}
                      </li>
                    ))}
                  </ul>
                  <label className="flex items-start gap-2 tls-type-body">
                    <input type="checkbox" checked={preview} onChange={(event) => setPreview(event.target.checked)} data-testid="checkout-preview-ok" />
                    Ich habe den gedruckten Text geprüft – er stimmt so.
                  </label>
                </section>
              ) : null}

              {numberPositions.length ? (
                <section aria-labelledby="checkout-number-title" className="space-y-2">
                  <h2 id="checkout-number-title" className="tls-type-heading">Vereinsnummer</h2>
                  {numberPositions.map((position) => (
                    <label key={position} className="flex items-start gap-2 tls-type-body">
                      <input type="checkbox" checked={consent.has(position)} data-testid={`checkout-number-${position}`}
                        onChange={(event) => setConsent((before) => {
                          const next = new Set(before);
                          if (event.target.checked) next.add(position); else next.delete(position);
                          return next;
                        })} />
                      <span>Position {position}: {data.number_consent.text}</span>
                    </label>
                  ))}
                </section>
              ) : null}

              <section aria-labelledby="checkout-terms-title" className="space-y-2">
                <h2 id="checkout-terms-title" className="tls-type-heading">{data.terms.title}</h2>
                {data.terms.draft ? <p className="tls-type-label text-warn" data-testid="checkout-terms-draft">Entwurf</p> : null}
                <p className="tls-type-small text-white/70">{data.terms.text}</p>
                {data.terms.url ? <Link to={data.terms.url} className="tls-type-small text-brand underline">Bedingungen lesen</Link> : null}
                <label className="flex items-start gap-2 tls-type-body">
                  <input type="checkbox" checked={terms} onChange={(event) => setTerms(event.target.checked)} data-testid="checkout-terms" />
                  Ich akzeptiere die Bedingungen.
                </label>
              </section>

              <section aria-labelledby="checkout-pay-title" className="space-y-1">
                <h2 id="checkout-pay-title" className="tls-type-heading">Bezahlen</h2>
                <p className="tls-type-body">Per Überweisung, zahlbar innerhalb von {data.payment.due_days} Tagen. Die Bankdaten und den Verwendungszweck siehst du nach dem Bestellen.</p>
                <p className="tls-type-small text-quiet">{data.payment.note}</p>
              </section>

              <section aria-labelledby="checkout-total-title" aria-live="polite" className="border border-brand/25 bg-[#121212] rounded-sm p-4" data-testid="checkout-total">
                <h2 id="checkout-total-title" className="sr-only">Gesamtbetrag</h2>
                {quote ? (
                  <>
                  <dl className="space-y-1 tls-type-body">
                    <div className="flex justify-between"><dt>Artikel</dt><dd>{formatCents(quote.items_cents + (quote.markup_cents || 0))}</dd></div>
                    <div className="flex justify-between"><dt>Versand nach Österreich</dt><dd data-testid="checkout-shipping-total">{formatCents(quote.shipping_cents)}</dd></div>
                    {quote.fees_cents ? <div className="flex justify-between"><dt>Weitere Kosten</dt><dd>{formatCents(quote.fees_cents)}</dd></div> : null}
                    <div className="flex justify-between font-bold"><dt>Gesamtbetrag</dt><dd data-testid="checkout-quote-total">{formatCents(quote.total_cents)}</dd></div>
                  </dl>
                  {deliveryText(quote.delivery) ? (
                    <p className="mt-2 tls-type-small text-quiet" data-testid="checkout-delivery">Lieferung {deliveryText(quote.delivery)}, wenn deine Zahlung gleich eingeht (Schätzung von Printful).</p>
                  ) : null}
                  </>
                ) : (
                  <p className="tls-type-small text-quiet" data-testid="checkout-total-pending">
                    {quoteState === "loading" ? "Der Gesamtbetrag mit Versand wird berechnet …" : "Den Gesamtbetrag mit Versand siehst du hier, sobald die Lieferanschrift vollständig ist."}
                  </p>
                )}
              </section>
              {error ? <p role="alert" data-testid="checkout-error" className="tls-type-small text-warn">{error}</p> : null}
              <button type="submit" disabled={busy || !cart.all_orderable} data-testid="checkout-submit" className="tls-btn tls-btn--primary w-full py-3 font-black uppercase tracking-wider disabled:opacity-40">
                {busy ? "Bestelle …" : "Zahlungspflichtig bestellen"}
              </button>
            </form>
          ) : null}
        </div>
      </main>
    </PublicLayout>
  );
}
