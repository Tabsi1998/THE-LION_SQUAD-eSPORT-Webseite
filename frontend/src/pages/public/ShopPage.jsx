import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { formatCents } from "@/lib/billing";
import { problemKind } from "@/lib/loadProblem";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { PublicEmptyState, PublicErrorState } from "@/components/tls/PublicEmptyState";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { LazyImg } from "@/components/tls/LazyImg";
import { imageAlt } from "@/lib/shopGallery";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

// Vereinsshop (#1712): die Liste. Welche Produkte und welcher Preis, entscheidet der Server je Stufe und Mitgliedschaft
// (GET /api/shop/products) - Mitgliederprodukte kommen bei Gästen gar nicht erst an. Ohne Shop-Zugang 404: dann sagt die
// Seite nur, dass es den Shop gerade nicht gibt.

export function ColorDots({ colors, max = 8 }) {
  if (!colors?.length) return null;
  const shown = colors.slice(0, max);
  const names = colors.map((entry) => entry.label).join(", ");
  return (
    <p className="flex flex-wrap items-center gap-1.5" aria-label={`Farben: ${names}`}>
      {shown.map((entry) => (
        <span key={entry.label} aria-hidden="true" title={entry.label}
          className="h-4 w-4 rounded-full border border-white/30" style={{ backgroundColor: entry.code || "transparent" }} />
      ))}
      {colors.length > max ? <span aria-hidden="true" className="tls-type-small text-quiet">+{colors.length - max}</span> : null}
    </p>
  );
}

// Das Titelbild (#1710/#1712): ein fester quadratischer Rahmen (kein Springen beim Laden), die ersten drei sofort, der
// Rest erst beim Scrollen.
function ProductCard({ product, memberPrice, eager }) {
  return (
    <li className="min-w-0">
      <Link to={`/shop/${encodeURIComponent(product.slug)}`} data-testid={`shop-product-${product.slug}`}
        className="tls-card group flex h-full min-w-0 flex-col gap-3 rounded-sm border border-white/10 bg-[#111] p-5">
        {product.image?.src ? (
          <div className="-mx-5 -mt-5 aspect-square overflow-hidden rounded-t-sm bg-[#0d0d0d]">
            <LazyImg src={product.image.src} srcSet={product.image.srcset} alt={imageAlt(product.image, product.title)}
              sizes="(min-width: 1024px) 22rem, (min-width: 640px) 46vw, 92vw" priority={eager}
              width={product.image.width || undefined} height={product.image.height || undefined}
              className="h-full w-full object-contain" data-testid={`shop-cover-${product.slug}`} />
          </div>
        ) : null}
        <div className="flex flex-wrap items-center gap-2">
          {product.members_only ? <span className="tls-type-label text-brand">Nur für Mitglieder</span> : null}
          {product.personalization?.gamertag ? <span className="tls-type-label text-white/60">Mit Gamertag</span> : null}
        </div>
        <h2 className="tls-type-heading text-white break-words [hyphens:auto]">{product.title}</h2>
        {product.teaser ? <p className="tls-type-small text-white/65 break-words">{product.teaser}</p> : null}
        <ColorDots colors={product.colors} />
        <p className="mt-auto tls-type-body text-white" data-testid={`shop-price-${product.slug}`}>
          {product.price_from_cents != null ? (
            <>
              <span className="text-white/60">ab </span><strong>{formatCents(product.price_from_cents)}</strong>
              {memberPrice ? <span className="ml-2 tls-type-label text-brand">{memberPrice}</span> : null}
            </>
          ) : <span className="text-white/60">Gerade nicht lieferbar</span>}
        </p>
      </Link>
    </li>
  );
}

export default function ShopPage() {
  const [state, setState] = useState({ loading: true, data: null, problem: "" });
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

  const products = state.data?.products || [];
  return (
    <PublicLayout>
      <main className="tls-container tls-section" data-testid="shop-page">
        <span className="tls-type-label text-brand">Vereinsshop</span>
        <h1 className="tls-type-title mt-2"><ShortCaps>Shop</ShortCaps></h1>
        <p className="mt-3 max-w-2xl tls-type-body text-white/65">
          Gedruckt wird erst auf Bestellung. Preise inkl. Steuer, zzgl. Versand - den genauen Betrag siehst du an der Kasse.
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
            <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" data-testid="shop-products">
              {products.map((product, index) => <ProductCard key={product.slug} product={product} memberPrice={state.data.price_label} eager={index < 3} />)}
            </ul>
          ) : null}
          {state.data && !state.data.signed_in && products.length ? (
            <p className="mt-6 tls-type-small text-white/65" data-testid="shop-account-hint">
              Bestellen geht nur mit Konto. <Link to="/login?next=/shop" className="text-brand underline">Anmelden</Link>
            </p>
          ) : null}
        </div>
      </main>
    </PublicLayout>
  );
}
