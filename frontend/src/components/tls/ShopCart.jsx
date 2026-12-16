import { Suspense, useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { ShoppingBag } from "lucide-react";
import { api } from "@/lib/api";
import { lazyPage } from "@/lib/chunkReload";
import { cartCount, currentCart, publishCart, subscribeCart } from "@/lib/shopCart";

// Die Seitenleiste lädt erst beim Öffnen nach (Start-Bundle, #936).
const ShopCartSheet = lazyPage(() => import("@/components/tls/ShopCartSheet"));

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
      {open ? <Suspense fallback={null}><ShopCartSheet cart={cart} onClose={() => setOpen(false)} /></Suspense> : null}
    </>
  );
}
