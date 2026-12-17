// Warenkorb im Kopf (#3100): Zähler am Symbol, Seitenleiste mit Menge, Größe und Entfernen. Der Server bleibt die
// Wahrheit - jede Änderung geht als ganze Liste an PUT /api/shop/cart, die Antwort (mit Preisen) ersetzt den Stand hier.
// Hier wird nie ein Preis gerechnet; der Browser schickt nur Variante, Menge und Gamertag.

const listeners = new Set();
let current = null;

/** Der zuletzt bekannte Warenkorb (Antwort des Servers) - `null`, solange keiner geladen ist. */
export function currentCart() {
  return current;
}

/** Ein neuer Stand vom Server: Symbol und Seitenleiste zeigen ihn sofort. `open` klappt die Seitenleiste auf. */
export function publishCart(cart, { open = false } = {}) {
  current = cart || null;
  for (const listener of listeners) listener(current, { open });
}

export function subscribeCart(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

// Darf diese Person den Shop sehen (#3134)? Das sagt `/api/nav` (Feld `shop`); bis die Antwort da ist `null`. Der
// Warenkorb im Kopf fragt erst bei `true` - ohne Zugang gäbe GET /api/shop/cart auf jeder Seite eine 404.
const accessListeners = new Set();
let access = null;

export function currentShopAccess() {
  return access;
}

/** Ein Menü ohne Feld `shop` (älterer Server) zählt als Zugang: dann entscheidet wie bisher die Antwort des Warenkorbs. */
export function publishShopAccess(value) {
  access = value === false ? false : value == null ? null : true;
  for (const listener of accessListeners) listener(access);
}

export function shopAccessFromNav(data) {
  return data && typeof data === "object" && !Array.isArray(data) && data.shop === false ? false : true;
}

export function subscribeShopAccess(listener) {
  accessListeners.add(listener);
  return () => accessListeners.delete(listener);
}

/** Wie viele Stück im Warenkorb liegen - auch Positionen, die gerade nicht bestellbar sind, zählen mit. */
export function cartCount(cart) {
  return (cart?.items || []).reduce((sum, row) => sum + (Number(row.quantity) || 0), 0);
}

/** Die Positionen, wie der Server sie annimmt. */
export function cartItems(cart) {
  return (cart?.items || []).map((row) => ({ variant_id: row.variant_id, quantity: row.quantity, gamertag: row.gamertag || null }));
}

function clamp(quantity, max) {
  return Math.max(1, Math.min(max, Math.round(Number(quantity) || 1)));
}

/** Neue Menge einer Position (1 bis `max`). */
export function withQuantity(cart, position, quantity, max = 20) {
  return cartItems(cart).map((row, index) => (index + 1 === position ? { ...row, quantity: clamp(quantity, max) } : row));
}

/** Position entfernen. */
export function withoutLine(cart, position) {
  return cartItems(cart).filter((_, index) => index + 1 !== position);
}

/**
 * Andere Größe (= andere Variante) einer Position. Liegt dieselbe Variante mit demselben Gamertag schon im Warenkorb,
 * zählen beide zusammen (höchstens `max`) - wie beim Hineinlegen auf der Produktseite.
 */
export function withVariant(cart, position, variantId, max = 20) {
  const rows = cartItems(cart);
  const moved = rows[position - 1];
  if (!moved || moved.variant_id === variantId) return rows;
  const rest = rows.filter((_, index) => index + 1 !== position);
  const same = rest.find((row) => row.variant_id === variantId && row.gamertag === moved.gamertag);
  if (same) {
    same.quantity = clamp(same.quantity + moved.quantity, max);
    return rest;
  }
  return rows.map((row, index) => (index + 1 === position ? { ...row, variant_id: variantId } : row));
}
