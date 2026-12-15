import { useCallback, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Minus, Plus, ShoppingBag, Trash2 } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";
import { formatCents } from "@/lib/billing";
import { cartCount, currentCart, publishCart, subscribeCart, withQuantity, withVariant, withoutLine } from "@/lib/shopCart";
import { LazyImg } from "@/components/tls/LazyImg";
import { SideSheet } from "@/components/tls/SideSheet";

// Warenkorb oben rechts (#3100): Symbol mit Zähler im Kopf, dahinter die Seitenleiste - Menge ändern, Größe wechseln,
// entfernen, weiter zur Kasse. Nur mit Konto (einen Gastwarenkorb gibt es nicht). Das Symbol steht im Shop immer da,
// sonst nur, wenn etwas im Warenkorb liegt. Jede Änderung schickt die ganze Liste an den Server; Preise, Summe und
// Hinweise kommen aus seiner Antwort. Ohne Shop-Zugang (404) bleibt das Symbol weg.

let loaded = false;

export function ShopCartButton({ signedIn }) {
  const { pathname } = useLocation();
  const [cart, setCart] = useState(currentCart);
  const [open, setOpen] = useState(false);
  const [hidden, setHidden] = useState(false);

  useEffect(() => subscribeCart((next, { open: show }) => {
    setCart(next);
    if (show) setOpen(true);
  }), []);

  useEffect(() => {
    if (!signedIn) { loaded = false; if (currentCart()) publishCart(null); return; }
    if (loaded) return;
    loaded = true;
    api.get("/shop/cart")
      .then(({ data }) => publishCart(data))
      .catch((exc) => { if (exc?.response?.status === 404) setHidden(true); loaded = false; });
  }, [signedIn]);

  const count = cartCount(cart);
  const inShop = pathname === "/shop" || pathname.startsWith("/shop/");
  if (!signedIn || hidden || (!count && !inShop)) return null;
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        data-testid="shop-cart-button"
        className={`tls-hit relative w-10 h-10 inline-flex items-center justify-center border rounded-sm transition ${
          count ? "border-brand/50 text-brand bg-brand/10" : "border-white/10 text-white/70 hover:text-white hover:border-white/25"
        }`}
        aria-label={count ? `Warenkorb, ${count} Artikel` : "Warenkorb, leer"}
        aria-haspopup="dialog"
      >
        <ShoppingBag aria-hidden="true" className="w-4 h-4" />
        {count ? (
          <span data-testid="shop-cart-count" aria-hidden="true"
            className="absolute -top-1 -right-1 min-w-5 h-5 px-1 rounded-sm bg-brand text-[#0A0A0A] tls-type-small font-black inline-flex items-center justify-center">
            {count > 99 ? "99+" : count}
          </span>
        ) : null}
      </button>
      {open ? <ShopCartSheet cart={cart} onClose={() => setOpen(false)} /> : null}
    </>
  );
}

function Line({ cart, row, max, busy, onSave }) {
  const choices = row.size_choices || [];
  const label = row.variant_display || row.variant_label;
  return (
    <li className="flex gap-3 py-4" data-testid={`shop-cart-line-${row.position}`}>
      <div className="h-20 w-20 shrink-0 overflow-hidden rounded-sm border border-white/10 bg-[#161616]">
        {row.image?.src ? (
          <LazyImg src={row.image.src} srcSet={row.image.srcset} sizes="80px" width={80} height={80} alt={row.image.alt || ""}
            className="h-full w-full object-cover" />
        ) : <ShoppingBag aria-hidden="true" className="m-6 h-8 w-8 text-white/20" />}
      </div>
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            {row.product_slug ? (
              <Link to={`/shop/${encodeURIComponent(row.product_slug)}`} className="tls-type-body font-bold text-white hover:text-brand [hyphens:auto]" lang="de">
                {row.product_title}
              </Link>
            ) : <p className="tls-type-body font-bold text-white">{row.product_title || "Artikel"}</p>}
            {label ? <p className="tls-type-small text-white/60" data-testid={`shop-cart-variant-${row.position}`}>{label}</p> : null}
            {row.gamertag ? <p className="tls-type-small text-white/60">Gamertag „{row.gamertag}“</p> : null}
          </div>
          <span className="tls-type-body text-white/85 whitespace-nowrap">{row.line_total_cents != null ? formatCents(row.line_total_cents) : "–"}</span>
        </div>
        {row.problem ? <p className="tls-type-small text-warn">{row.problem}</p> : null}
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex items-center rounded-sm border border-white/15" role="group" aria-label="Menge">
            <button type="button" className="tls-hit inline-flex h-9 w-9 items-center justify-center text-white/80 hover:text-white disabled:opacity-40"
              aria-label="Eins weniger" disabled={busy || row.quantity <= 1} data-testid={`shop-cart-minus-${row.position}`}
              onClick={() => onSave(withQuantity(cart, row.position, row.quantity - 1, max))}>
              <Minus aria-hidden="true" className="h-4 w-4" />
            </button>
            <span className="min-w-8 text-center tls-type-body tabular-nums" aria-live="polite" data-testid={`shop-cart-quantity-${row.position}`}>{row.quantity}</span>
            <button type="button" className="tls-hit inline-flex h-9 w-9 items-center justify-center text-white/80 hover:text-white disabled:opacity-40"
              aria-label="Eins mehr" disabled={busy || row.quantity >= max} data-testid={`shop-cart-plus-${row.position}`}
              onClick={() => onSave(withQuantity(cart, row.position, row.quantity + 1, max))}>
              <Plus aria-hidden="true" className="h-4 w-4" />
            </button>
          </div>
          {choices.length > 1 ? (
            <label className="inline-flex items-center gap-2">
              <span className="sr-only">Größe</span>
              <select value={row.variant_id} disabled={busy} data-testid={`shop-cart-size-${row.position}`}
                onChange={(event) => onSave(withVariant(cart, row.position, event.target.value, max))}
                className="h-9 rounded-sm border border-white/15 bg-[#0A0A0A] px-2 tls-type-small text-white">
                {choices.map((choice) => (
                  <option key={choice.variant_id} value={choice.variant_id} disabled={!choice.orderable && choice.variant_id !== row.variant_id}>
                    Größe {choice.label}{choice.orderable ? "" : " (nicht lieferbar)"}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          <button type="button" className="tls-hit ml-auto inline-flex h-9 items-center gap-1.5 tls-type-small text-white/60 hover:text-warn disabled:opacity-40"
            disabled={busy} data-testid={`shop-cart-remove-${row.position}`}
            onClick={() => onSave(withoutLine(cart, row.position))}>
            <Trash2 aria-hidden="true" className="h-4 w-4" /> Entfernen
          </button>
        </div>
      </div>
    </li>
  );
}

export function ShopCartSheet({ cart, onClose }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const items = cart?.items || [];
  const max = cart?.limits?.max_quantity || 20;

  const save = useCallback(async (next) => {
    setBusy(true);
    setError("");
    try {
      const { data } = await api.put("/shop/cart", { items: next });
      publishCart(data);
    } catch (exc) {
      setError(formatRequestError(exc, "Das hat nicht geklappt. Bitte noch einmal versuchen."));
    } finally {
      setBusy(false);
    }
  }, []);

  const footer = items.length ? (
    <div className="w-full space-y-3">
      <div className="flex items-baseline justify-between gap-3">
        <span className="tls-type-label text-white/60">Zwischensumme</span>
        <strong className="tls-type-heading" data-testid="shop-cart-total">{formatCents(cart.items_total_cents || 0)}</strong>
      </div>
      {cart.note ? <p className="tls-type-small text-white/60">{cart.note}</p> : null}
      <Link to="/shop/kasse" onClick={onClose} data-testid="shop-cart-checkout"
        aria-disabled={!cart.all_orderable || undefined} tabIndex={cart.all_orderable ? undefined : -1}
        className={`tls-btn tls-btn--primary flex w-full min-h-11 items-center justify-center py-3 font-black uppercase tracking-wider ${cart.all_orderable ? "" : "pointer-events-none opacity-40"}`}>
        Zur Kasse
      </Link>
    </div>
  ) : null;

  return (
    <SideSheet title="Warenkorb" onClose={onClose} footer={footer} testId="shop-cart-sheet">
      {(cart?.notices || []).map((text) => <p key={text} className="tls-type-small text-warn">{text}</p>)}
      {items.length ? (
        <ul className="divide-y divide-white/10 -my-4" data-testid="shop-cart-lines">
          {items.map((row) => <Line key={`${row.position}-${row.variant_id}`} cart={cart} row={row} max={max} busy={busy} onSave={save} />)}
        </ul>
      ) : (
        <div className="space-y-3 py-6 text-center" data-testid="shop-cart-empty">
          <ShoppingBag aria-hidden="true" className="mx-auto h-10 w-10 text-white/25" />
          <p className="tls-type-body text-white/70">Dein Warenkorb ist leer.</p>
          <Link to="/shop" onClick={onClose} className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center px-4">Zum Shop</Link>
        </div>
      )}
      {!cart?.all_orderable && items.length ? (
        <p className="tls-type-small text-warn" data-testid="shop-cart-blocked">Entferne oder ändere die markierten Positionen, dann geht es zur Kasse.</p>
      ) : null}
      <div aria-live="polite">{error ? <p role="alert" className="tls-type-small text-warn">{error}</p> : null}</div>
    </SideSheet>
  );
}
