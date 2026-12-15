import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, ShoppingBag } from "lucide-react";
import { api } from "@/lib/api";
import { formatCents } from "@/lib/billing";
import { problemKind } from "@/lib/loadProblem";
import { badgesOf, filterChips, filterProducts, SORTS, STUDIO, sortProducts } from "@/lib/shopStorefront";
import { imageAlt } from "@/lib/shopGallery";
import { LazyImg } from "@/components/tls/LazyImg";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { PublicEmptyState, PublicErrorState } from "@/components/tls/PublicEmptyState";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

// Vereinsshop (#1712): die Liste. Welche Produkte und welcher Preis, entscheidet der Server je Stufe und Mitgliedschaft
// (GET /api/shop/products) - Mitgliederprodukte kommen bei Gästen gar nicht erst an. Ohne Shop-Zugang 404: dann sagt die
// Seite nur, dass es den Shop gerade nicht gibt.
// Aussehen nach dem Entwurf (#3100, docs/entwicklung/shop-design-3100.md): Raster 2/3/4 Spalten, Bild 4:5 auf hellem
// Studio-Grund, keine Rahmen um die Karte, Abzeichen oben links, mit der Maus das zweite Bild (Rückseite), Filter-Chips
// nur aus den echten Produkten und Sortieren.

const BADGE = {
  honor: "bg-honor text-[#1A1400]",
  dark: "bg-[#0A0A0A] text-white",
};

export function ColorDots({ colors, max = 4 }) {
  if (!colors?.length) return null;
  const names = colors.map((entry) => entry.label).join(", ");
  return (
    <p className="flex shrink-0 items-center gap-1.5" aria-label={`Farben: ${names}`}>
      {colors.slice(0, max).map((entry, index) => (
        <span key={entry.label} aria-hidden="true" title={entry.label}
          className={`h-3.5 w-3.5 rounded-full border border-white/40 ${index >= 3 ? "hidden sm:inline-block" : "inline-block"}`}
          style={{ backgroundColor: entry.code || "transparent" }} />
      ))}
      {colors.length > 3 ? (
        <span aria-hidden="true" className="tls-type-small text-white/60">
          <span className="sm:hidden">+{colors.length - 3}</span>
          {colors.length > max ? <span className="hidden sm:inline">+{colors.length - max}</span> : null}
        </span>
      ) : null}
    </p>
  );
}

function ProductCard({ product, memberPrice, priority }) {
  const badges = badgesOf(product);
  const hover = product.hover_image?.src ? product.hover_image : null;
  const sizes = "(min-width: 1280px) 22rem, (min-width: 1024px) 30vw, 46vw";
  return (
    <li className="min-w-0">
      <Link to={`/shop/${encodeURIComponent(product.slug)}`} data-testid={`shop-product-${product.slug}`}
        className="tls-card group flex h-full min-w-0 flex-col gap-3 rounded-sm outline-none">
        <div className="relative aspect-[4/5] overflow-hidden rounded-sm ring-1 ring-transparent transition-shadow duration-fast group-hover:ring-brand/70 group-focus-visible:ring-brand/70"
          style={{ background: STUDIO }} data-testid={`shop-image-${product.slug}`}>
          {product.image?.src ? (
            <LazyImg src={product.image.src} srcSet={product.image.srcset} alt={imageAlt(product.image, product.title)} sizes={sizes}
              width={product.image.width || undefined} height={product.image.height || undefined} priority={priority}
              data-testid={`shop-cover-${product.slug}`}
              className={`absolute inset-0 h-full w-full object-contain transition-opacity duration-fast ${hover ? "group-hover:opacity-0" : ""}`} />
          ) : (
            <div className="absolute inset-0 flex items-center justify-center"><ShoppingBag aria-hidden="true" className="h-12 w-12 text-black/15" /></div>
          )}
          {hover ? (
            <LazyImg src={hover.src} srcSet={hover.srcset} alt="" sizes={sizes} width={hover.width} height={hover.height}
              data-testid={`shop-hover-image-${product.slug}`}
              className="absolute inset-0 h-full w-full object-contain opacity-0 transition-opacity duration-fast group-hover:opacity-100" />
          ) : null}
          {badges.length ? (
            <div className="absolute left-3 top-3 flex flex-col items-start gap-1.5">
              {badges.map((badge) => (
                <span key={badge.key} className={`rounded-[2px] px-2 py-1 tls-type-label leading-none ${BADGE[badge.tone]}`} data-testid={`shop-badge-${badge.key}`}>{badge.label}</span>
              ))}
            </div>
          ) : null}
          <span aria-hidden="true" className="pointer-events-none absolute inset-x-3 bottom-3 hidden translate-y-2 rounded-sm bg-[#0A0A0A]/85 py-2 text-center tls-type-label text-white opacity-0 transition duration-fast group-hover:translate-y-0 group-hover:opacity-100 lg:block motion-reduce:transition-none">
            Ansehen
          </span>
        </div>
        <div className="min-w-0 space-y-1">
          {product.category?.label ? <p className="tls-type-label text-white/50">{product.category.label}</p> : null}
          <h2 className="tls-type-card leading-snug text-white [text-wrap:balance] [hyphens:auto]">{product.title}</h2>
          <div className="flex items-end justify-between gap-3">
            <p className="min-w-0 text-white" data-testid={`shop-price-${product.slug}`}>
              {product.price_from_cents != null ? (
                <>
                  <span className="tls-type-small text-white/60">ab </span>
                  <strong className="tls-type-num text-lg">{formatCents(product.price_from_cents)}</strong>
                  {memberPrice ? <span className="block tls-type-small text-honor">{memberPrice}</span> : null}
                </>
              ) : <span className="tls-type-small text-white/60">Gerade nicht lieferbar</span>}
            </p>
            <ColorDots colors={product.colors} />
          </div>
        </div>
      </Link>
    </li>
  );
}

function Chips({ chips, value, onChange }) {
  if (!chips.length) return null;
  return (
    <div className="tls-swipe -mx-4 px-4 sm:mx-0 sm:px-0" role="group" aria-label="Filtern" data-testid="shop-filters">
      <div className="flex w-max gap-2">
        {chips.map((chip) => (
          <button key={chip.key} type="button" aria-pressed={value === chip.key} onClick={() => onChange(chip.key)}
            data-testid={`shop-filter-${chip.key}`}
            className={`tls-hit min-h-10 whitespace-nowrap rounded-full px-4 tls-type-small font-semibold transition-colors duration-fast ${
              value === chip.key ? "bg-white text-[#0A0A0A]" : "border border-white/15 text-white/80 hover:border-white/40 hover:text-white"}`}>
            {chip.label}
          </button>
        ))}
      </div>
    </div>
  );
}

export default function ShopPage() {
  const [state, setState] = useState({ loading: true, data: null, problem: "" });
  const [filter, setFilter] = useState("all");
  const [sort, setSort] = useState("popular");
  useDocumentTitle("Vereinsshop", "Merchandise von THE LION SQUAD - eSPORTS, gedruckt auf Bestellung.", { robots: "noindex, follow" });

  const load = useCallback(() => {
    let live = true;
    setState((prev) => ({ ...prev, loading: true, problem: "" }));
    api.get("/shop/products")
      .then(({ data }) => { if (live) setState({ loading: false, data, problem: "" }); })
      .catch((exc) => { if (live) setState({ loading: false, data: null, problem: problemKind(exc) }); });
    return () => { live = false; };
  }, []);
  useEffect(() => load(), [load]);

  const products = useMemo(() => state.data?.products || [], [state.data]);
  const chips = useMemo(() => filterChips(products), [products]);
  const shown = useMemo(() => sortProducts(filterProducts(products, filter), sort), [products, filter, sort]);
  return (
    <PublicLayout>
      <main className="tls-container tls-section" data-testid="shop-page">
        <span className="tls-type-label text-brand">Vereinsshop</span>
        <h1 className="tls-type-title mt-2">Trag den Löwen.</h1>
        <p className="mt-3 max-w-2xl tls-type-body text-white/70">
          Offizielle Kollektion von THE LION SQUAD - eSPORTS. Jedes Stück wird für dich gedruckt, auf Wunsch mit deinem Gamertag.
          Preise inkl. Steuer, zzgl. Versand - den genauen Betrag siehst du an der Kasse.
        </p>
        <div className="mt-8">
          {state.loading ? <p className="tls-type-body text-white/60" role="status">Lade den Shop …</p> : null}
          {state.problem === "notFound" ? (
            <PublicEmptyState title="Den Shop gibt es gerade nicht" description="Schau später wieder vorbei." primaryAction={{ label: "Zur Startseite", to: "/" }} />
          ) : null}
          {state.problem && state.problem !== "notFound" ? <PublicErrorState kind={state.problem} onRetry={load} /> : null}
          {state.data && !products.length ? (
            <PublicEmptyState title="Noch keine Produkte" description="Hier gibt es bald Shirts und mehr vom Verein." />
          ) : null}
          {products.length ? (
            <>
              <div className="mb-8 flex flex-wrap items-center justify-between gap-4 border-t border-white/10 pt-6">
                <div className="min-w-0 flex-1"><Chips chips={chips} value={filter} onChange={setFilter} /></div>
                <label className="relative inline-flex items-center gap-2 tls-type-small text-white/60">
                  Sortieren:
                  <select value={sort} onChange={(event) => setSort(event.target.value)} data-testid="shop-sort"
                    className="min-h-10 appearance-none rounded-sm border border-white/15 bg-[#0A0A0A] py-2 pl-3 pr-8 font-semibold text-white">
                    {SORTS.map((entry) => <option key={entry.key} value={entry.key}>{entry.label}</option>)}
                  </select>
                  <ChevronDown aria-hidden="true" className="pointer-events-none absolute right-2 h-4 w-4 text-white/60" />
                </label>
              </div>
              <ul className="grid grid-cols-2 gap-x-3 gap-y-8 lg:grid-cols-3 lg:gap-x-6 xl:grid-cols-4" data-testid="shop-products">
                {shown.map((product, index) => (
                  <ProductCard key={product.slug} product={product} memberPrice={state.data.price_label} priority={index < 3} />
                ))}
              </ul>
            </>
          ) : null}
          {state.data && !state.data.signed_in && products.length ? (
            <p className="mt-8 tls-type-small text-white/65" data-testid="shop-account-hint">
              Bestellen geht nur mit Konto. <Link to="/login?next=/shop" className="text-brand underline">Anmelden</Link>
            </p>
          ) : null}
        </div>
      </main>
    </PublicLayout>
  );
}
