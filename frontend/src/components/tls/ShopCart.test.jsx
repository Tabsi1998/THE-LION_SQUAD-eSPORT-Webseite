import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";

const apiMock = vi.hoisted(() => ({ get: vi.fn(), put: vi.fn() }));
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_exc, fallback) => fallback, resolveMediaUrl: (url) => url }));

const { ShopCartButton } = await import("./ShopCart");
const { publishCart, publishShopAccess } = await import("@/lib/shopCart");

// Warenkorb oben rechts (#3100): Zähler, Seitenleiste, Menge, Größe, entfernen - die Liste geht ganz an den Server.
const LINE = {
  position: 1, variant_id: "v-m", quantity: 2, gamertag: null, orderable: true, line_total_cents: 4980,
  product_title: "Vereinsmitgliedershirt", product_slug: "vereinsshirt", variant_label: "Black / M", variant_display: "Schwarz / M",
  size_choices: [{ variant_id: "v-m", label: "M", orderable: true }, { variant_id: "v-l", label: "L", orderable: true }],
};
const CART = { items: [LINE], items_total_cents: 4980, all_orderable: true, notices: [], limits: { max_quantity: 20 } };

function show(path = "/shop") {
  return render(<MemoryRouter initialEntries={[path]}><ShopCartButton signedIn /></MemoryRouter>);
}

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.put.mockReset();
  publishCart(null);
  publishShopAccess(true);
});

test("ohne Shop-Zugang laut Menü fragt der Kopf nicht nach dem Warenkorb (#3134)", async () => {
  apiMock.get.mockResolvedValue({ data: CART });
  publishShopAccess(false);
  const { unmount } = show();
  await Promise.resolve();
  expect(apiMock.get).not.toHaveBeenCalled();
  expect(screen.queryByTestId("shop-cart-button")).toBeNull();
  unmount();
});

test("Zähler zeigt die Stückzahl, die Seitenleiste deutsche Varianten", async () => {
  apiMock.get.mockResolvedValue({ data: CART });
  show();
  expect(await screen.findByTestId("shop-cart-count")).toHaveTextContent("2");
  await userEvent.click(screen.getByRole("button", { name: "Warenkorb, 2 Artikel" }));
  expect(await screen.findByRole("dialog", { name: "Warenkorb" })).toBeInTheDocument();
  expect(screen.getByTestId("shop-cart-variant-1")).toHaveTextContent("Schwarz / M");
  expect(screen.getByTestId("shop-cart-total")).toHaveTextContent("49,80");
});

test("Menge, Größe und entfernen schicken die ganze Liste ohne Preis an den Server", async () => {
  apiMock.get.mockResolvedValue({ data: CART });
  apiMock.put.mockImplementation(async (_url, { items }) => ({ data: { ...CART, items: items.map((row, index) => ({ ...LINE, ...row, position: index + 1 })) } }));
  publishCart(CART); // der Stand ist schon geladen - die Seite lädt ihn je Sitzung nur einmal
  show();
  await userEvent.click(await screen.findByTestId("shop-cart-button"));

  await userEvent.click(await screen.findByTestId("shop-cart-plus-1"));
  expect(apiMock.put).toHaveBeenLastCalledWith("/shop/cart", { items: [{ variant_id: "v-m", quantity: 3, gamertag: null }] });
  await waitFor(() => expect(screen.getByTestId("shop-cart-quantity-1")).toHaveTextContent("3"));
  expect(screen.getByTestId("shop-cart-count")).toHaveTextContent("3");

  await userEvent.selectOptions(screen.getByTestId("shop-cart-size-1"), "v-l");
  expect(apiMock.put).toHaveBeenLastCalledWith("/shop/cart", { items: [{ variant_id: "v-l", quantity: 3, gamertag: null }] });

  await waitFor(() => expect(screen.getByTestId("shop-cart-remove-1")).toBeEnabled());
  await userEvent.click(screen.getByTestId("shop-cart-remove-1"));
  expect(apiMock.put).toHaveBeenLastCalledWith("/shop/cart", { items: [] });
  expect(await screen.findByTestId("shop-cart-empty")).toBeInTheDocument();
});

test("außerhalb des Shops nur mit Inhalt", async () => {
  publishCart({ ...CART, items: [] });
  const { unmount } = show("/news");
  expect(screen.queryByTestId("shop-cart-button")).toBeNull();
  unmount();
  publishCart(null);
});

// Zuletzt: der geladene Stand bleibt für die Sitzung (Modul-Merker), wie im Browser.
test("erst wenn das Menü den Zugang meldet, lädt der Warenkorb (#3134)", async () => {
  apiMock.get.mockResolvedValue({ data: CART });
  publishShopAccess(false); // vergisst den in dieser Sitzung geladenen Stand
  show().unmount();
  publishShopAccess(null);
  show();
  await Promise.resolve();
  expect(apiMock.get).not.toHaveBeenCalled();
  act(() => publishShopAccess(true));
  expect(await screen.findByTestId("shop-cart-count")).toHaveTextContent("2");
  expect(apiMock.get).toHaveBeenCalledWith("/shop/cart");
});
