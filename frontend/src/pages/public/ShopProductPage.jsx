import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, formatRequestError } from "@/lib/api";
import { formatCents } from "@/lib/billing";
import { problemKind } from "@/lib/loadProblem";
import {
  cartWithLine, chooseColor, colorsOf, hasLongWord, initialChoice, needsPrintConfirmation, pickVariant, printConfirmationKey, sizesOf,
} from "@/lib/shopStorefront";
import { publishCart } from "@/lib/shopCart";
import { useOptionalAuth } from "@/context/AuthContext";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { PublicEmptyState, PublicErrorState } from "@/components/tls/PublicEmptyState";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { PrintPreview, SizeChart } from "./ShopProductExtras";
import { ShopProductGallery } from "./ShopProductGallery";

// Produktseite des Vereinsshops (#1712): Farbe und Größe wählen (Radiogruppen, mit Pfeiltasten bedienbar), Preis vom
// Server - für Mitglieder als Mitgliederpreis gekennzeichnet -, Hinweise zu Lieferung, Personalisierung und Widerruf,
// dann „In den Warenkorb“ (nur mit Konto). Der Browser schickt Variante, Menge und Gamertag; den Preis rechnet der Server.
// Produkte, die jemand nicht sehen darf, liefert der Server gar nicht (404) - die Seite sagt dann „nicht gefunden“.
// Rest von #1712: Größentabelle (cm), der Gamertag aus dem Vereinsprofil als änderbarer Vorschlag, die Vorschau des
// Druckbilds je Fläche und die Bestätigung genau dieses Druckbilds vor „In den Warenkorb“. Dazu die Galerie aus den
// freigegebenen Fotos und Mockups (#1710): die Farbwahl wechselt die Bilder, Vorder- und Rückseite, Großansicht mit Lupe.

const CHIP = "inline-flex min-h-11 min-w-11 cursor-pointer items-center justify-center gap-2 rounded-sm border border-white/15 px-3 tls-type-small text-white has-[:checked]:border-brand has-[:checked]:text-brand has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-brand has-[:disabled]:cursor-not-allowed has-[:disabled]:opacity-40";
const INPUT = "w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm";

function Choices({ legend, name, options, value, onChange, swatch = false }) {
  if (!options.length) return null;
  return (
    <fieldset className="space-y-2">
      <legend className="tls-type-label text-white/60">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map((option) => (
          <label key={option.value} className={CHIP} data-testid={`shop-${name}-${option.value}`}>
            <input type="radio" name={name} value={option.value} checked={value === option.value} disabled={!option.orderable}
              onChange={() => onChange(option.value)} className="sr-only" />
            {swatch ? <span aria-hidden="true" className="h-4 w-4 rounded-full border border-white/30" style={{ backgroundColor: option.code || "transparent" }} /> : null}
            <span>{option.label}{option.orderable ? "" : " (nicht lieferbar)"}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function Notes({ notes, personalized, signedIn }) {
  const rows = [
    ["Lieferung", notes.delivery],
    personalized ? ["Personalisierung", notes.personalization] : null,
    ["Widerruf", notes.withdrawal],
    signedIn ? null : ["Konto", notes.account],
  ].filter(Boolean);
  return (
    <dl className="space-y-3 border-t border-white/10 pt-6" data-testid="shop-notes">
      {rows.map(([title, text]) => (
        <div key={title}>
          <dt className="tls-type-label text-white/60">{title}</dt>
          <dd className="tls-type-small text-white/80">{text}</dd>
        </div>
      ))}
    </dl>
  );
}

export default function ShopProductPage() {
  const { slug } = useParams();
  const auth = useOptionalAuth();
  const [state, setState] = useState({ loading: true, data: null, problem: "" });
  const [choice, setChoice] = useState({ color: null, size: null });
  const [quantity, setQuantity] = useState(1);
  const [gamertag, setGamertag] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState({ ok: false, error: "" });
  const [confirmed, setConfirmed] = useState("");
  const [previewErrors, setPreviewErrors] = useState({});
  const onPreview = useCallback((key, error) => setPreviewErrors((prev) => (prev[key] === error ? prev : { ...prev, [key]: error })), []);

  const load = useCallback(() => {
    let live = true;
    setState((prev) => ({ ...prev, loading: true, problem: "" }));
    api.get(`/shop/products/${encodeURIComponent(slug)}`)
      .then(({ data }) => {
        if (!live) return;
        setState({ loading: false, data, problem: "" });
        setChoice(initialChoice(data.variants));
        setGamertag(data.gamertag_default || "");
      })
      .catch((exc) => { if (live) setState({ loading: false, data: null, problem: problemKind(exc) }); });
    return () => { live = false; };
  }, [slug]);
  useEffect(() => load(), [load]);

  const data = state.data;
  const product = data?.product;
  const variants = useMemo(() => data?.variants || [], [data]);
  useDocumentTitle(product ? `${product.title} – Vereinsshop` : "Vereinsshop", product?.description?.slice(0, 160) || "Merchandise von THE LION SQUAD - eSPORTS.", { robots: "noindex, follow" });

  const colors = useMemo(() => colorsOf(variants).map((entry) => ({ ...entry, value: entry.color })), [variants]);
  const sizes = useMemo(() => sizesOf(variants, choice.color).map((entry) => ({ ...entry, value: entry.size })), [variants, choice.color]);
  const variant = pickVariant(variants, choice);
  const signedIn = Boolean(data?.signed_in && auth?.user);
  const withGamertag = Boolean(product?.personalization?.gamertag && data?.buyer_kind === "member");
  const max = data?.max_quantity || 20;
  const areas = useMemo(() => (signedIn && data?.buyer_kind === "member" ? data?.preview_areas || [] : []), [signedIn, data]);
  const mustConfirm = withGamertag && needsPrintConfirmation(areas, gamertag);
  const confirmKey = printConfirmationKey(areas, choice.color, gamertag);
  const isConfirmed = !mustConfirm || confirmed === confirmKey;
  const previewBroken = mustConfirm && areas.some((area) => previewErrors[area.key]);
  const canAdd = Boolean(variant?.orderable) && isConfirmed && !previewBroken;

  const addToCart = async (event) => {
    event.preventDefault();
    if (!canAdd || busy) return;
    setBusy(true);
    setResult({ ok: false, error: "" });
    try {
      const { data: cart } = await api.get("/shop/cart");
      const items = cartWithLine(cart?.items, { variant_id: variant.id, quantity, gamertag: withGamertag ? gamertag : "" }, max);
      const { data: saved } = await api.put("/shop/cart", { items });
      // Zähler oben rechts zählt sofort mit, die Seitenleiste zeigt, was jetzt im Warenkorb liegt (#3100).
      publishCart(saved, { open: true });
      setResult({ ok: true, error: "" });
    } catch (exc) {
      setResult({ ok: false, error: formatRequestError(exc, "Das hat nicht geklappt. Bitte noch einmal versuchen.") });
    } finally {
      setBusy(false);
    }
  };

  return (
    <PublicLayout>
      <main className="tls-container tls-section" data-testid="shop-product-page">
        <nav aria-label="Brotkrumen" className="tls-type-small text-white/60">
          <Link to="/shop" className="text-brand underline-offset-4 hover:underline">Shop</Link>
          {product?.category?.label ? <span> › {product.category.label}</span> : null}
          {product ? <span className="text-white/85"> › {product.title}</span> : null}
        </nav>
        {state.loading ? <p className="mt-6 tls-type-body text-white/60" role="status">Lade das Produkt …</p> : null}
        {state.problem === "notFound" ? (
          <PublicEmptyState className="mt-6" art="search" title="Dieses Produkt gibt es nicht" description="Vielleicht ist es ausverkauft oder nicht mehr im Shop." primaryAction={{ label: "Zum Shop", to: "/shop" }} />
        ) : null}
        {state.problem && state.problem !== "notFound" ? <PublicErrorState className="mt-6" kind={state.problem} onRetry={load} /> : null}
        {product ? (
          <div className="mt-6 grid gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,32.5rem)]">
            <div className="min-w-0 space-y-6">
              {/* Galerie (#3067), im Aussehen nach dem Entwurf (#3100): Bilder aus der Produktverwaltung, je Farbe. */}
              <ShopProductGallery images={data.images} color={choice.color} title={product.title} />
              {areas.length && choice.color ? (
                <PrintPreview slug={product.slug} areas={areas} color={choice.color} gamertag={withGamertag ? gamertag : ""} onResult={onPreview} />
              ) : null}
            </div>
            <section aria-labelledby="shop-product-title" className="min-w-0 space-y-6">
              <div className="space-y-2">
                <p className="tls-type-label text-white/60">
                  {[product.category?.label, product.members_only ? "Nur für Mitglieder" : null].filter(Boolean).join(" · ")}
                </p>
                <h1 id="shop-product-title" className={`tls-type-title break-words [hyphens:auto] [text-wrap:balance] ${hasLongWord(product.title) ? "tls-title--long" : ""}`}>{product.title}</h1>
              </div>
            <form onSubmit={addToCart} className="min-w-0 space-y-6" aria-label="Bestellen" data-testid="shop-order-form">
              <p className="flex flex-wrap items-center gap-x-3 gap-y-1" data-testid="shop-product-price" aria-live="polite">
                <span className="tls-type-num text-3xl leading-none">{variant?.orderable && variant.price_cents != null ? formatCents(variant.price_cents) : "Gerade nicht lieferbar"}</span>
                {variant?.orderable && data.price_label ? <span className="rounded-[2px] bg-honor px-2 py-1 tls-type-label leading-none text-[#1A1400]" data-testid="shop-member-price">{data.price_label}</span> : null}
              </p>
              {variant?.price_note ? <p className="-mt-3 tls-type-small text-white/60">{variant.price_note}</p> : null}
              <Choices legend="Farbe" name="color" options={colors} value={choice.color} swatch
                onChange={(color) => setChoice((prev) => chooseColor(variants, prev, color))} />
              <Choices legend="Größe" name="size" options={sizes} value={choice.size}
                onChange={(size) => setChoice((prev) => ({ ...prev, size }))} />
              <SizeChart chart={data.size_chart} selected={sizes.find((entry) => entry.size === choice.size) || null} />
              {signedIn ? (
                <>
                  <label className="block max-w-[8rem]">
                    <span className="block tls-type-label text-white/60 mb-1">Menge</span>
                    <input type="number" min={1} max={max} value={quantity} className={INPUT} data-testid="shop-quantity"
                      onChange={(event) => setQuantity(Math.max(1, Math.min(max, Number(event.target.value) || 1)))} />
                  </label>
                  {withGamertag ? (
                    <label className="block">
                      <span className="block tls-type-label text-white/60 mb-1">Gamertag (optional)</span>
                      <input value={gamertag} maxLength={24} onChange={(event) => setGamertag(event.target.value)} className={INPUT}
                        autoComplete="off" data-testid="shop-gamertag" aria-describedby="shop-gamertag-hint" />
                      <span id="shop-gamertag-hint" className="mt-1 block tls-type-small text-white/60">
                        {data.gamertag_default ? "Aus deinem Vereinsprofil - du kannst ihn ändern. " : ""}Wird genau so gedruckt, wie in der Vorschau zu sehen.
                      </span>
                    </label>
                  ) : null}
                  {mustConfirm ? (
                    <label className="flex items-start gap-3 tls-type-small text-white/85" data-testid="shop-confirm-print">
                      <input type="checkbox" className="mt-1 h-5 w-5 shrink-0 accent-brand" checked={confirmed === confirmKey}
                        disabled={previewBroken} onChange={(event) => setConfirmed(event.target.checked ? confirmKey : "")} />
                      <span>Ich habe das Druckbild geprüft: „{gamertag.trim()}“ wird so gedruckt. Personalisierte Artikel sind vom Widerruf ausgenommen.</span>
                    </label>
                  ) : null}
                  <button type="submit" disabled={!canAdd || busy} data-testid="shop-add-to-cart"
                    className="tls-btn tls-btn--primary w-full min-h-11 py-3 font-black uppercase tracking-wider disabled:opacity-40">
                    {busy ? "Wird gelegt …" : "In den Warenkorb"}
                  </button>
                </>
              ) : (
                <Link to={`/login?next=/shop/${encodeURIComponent(product.slug)}`} data-testid="shop-login"
                  className="tls-btn tls-btn--primary flex w-full min-h-11 items-center justify-center py-3 font-black uppercase tracking-wider">
                  Anmelden zum Bestellen
                </Link>
              )}
              <div aria-live="polite">
                {result.ok ? (
                  <p className="tls-type-small text-ok" data-testid="shop-added">
                    Liegt im Warenkorb. <Link to="/shop/kasse" className="text-brand underline">Zur Kasse</Link>
                  </p>
                ) : null}
                {result.error ? <p role="alert" className="tls-type-small text-warn">{result.error}</p> : null}
              </div>
            </form>
              {product.description ? <p className="tls-type-body text-white/75 whitespace-pre-line break-words border-t border-white/10 pt-6">{product.description}</p> : null}
              <Notes notes={data.notes} personalized={product.personalization?.gamertag || product.personalization?.number} signedIn={signedIn} />
            </section>
          </div>
        ) : null}
      </main>
    </PublicLayout>
  );
}
