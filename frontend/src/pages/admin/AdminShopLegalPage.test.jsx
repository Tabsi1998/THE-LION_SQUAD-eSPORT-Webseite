import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Shop-Rechtstexte (#1702): Vorschau des Entwurfs im Admin, gesetzt wie die Rechtsseiten. Erfundene Daten.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_e, fallback) => fallback }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("./ShopTabs", () => ({ default: () => null }));

const { default: AdminShopLegalPage } = await import("./AdminShopLegalPage");

const DOC = {
  page: "shop", title: "Shop-Bedingungen (Entwurf)", intro: "Bedingungen für Bestellungen.", version: "entwurf-test", draft: true,
  sections: [
    { id: "widerruf", title: "Widerruf", blocks: [{ type: "p", text: "**Personalisierte Artikel sind vom Widerruf ausgenommen.**", testid: "shop-withdrawal-personalized" }] },
    { id: "datenschutz-shop", title: "Datenschutz im Shop (Entwurf)", blocks: [{ type: "list", items: ["Lieferanschrift an Printful."] }] },
  ],
};

function show() {
  return render(<MemoryRouter><AdminShopLegalPage /></MemoryRouter>);
}

beforeEach(() => vi.clearAllMocks());

test("zeigt den Entwurf mit Hinweis, Fassung und Ankern für den Checkout", async () => {
  apiMock.get.mockResolvedValue({ data: DOC });
  show();
  expect(await screen.findByTestId("shop-legal-draft-banner")).toHaveTextContent("Entwurf");
  expect(screen.getByTestId("shop-legal-draft-banner")).toHaveTextContent("entwurf-test");
  expect(apiMock.get).toHaveBeenCalledWith("/admin/shop/legal");
  expect(screen.getByRole("heading", { name: "Shop-Bedingungen (Entwurf)" })).toBeInTheDocument();
  expect(screen.getByTestId("shop-withdrawal-personalized")).toHaveTextContent("vom Widerruf ausgenommen");
  expect(document.getElementById("widerruf")).not.toBeNull();
  expect(document.getElementById("datenschutz-shop")).not.toBeNull();
});

test("ohne Entwurf-Kennzeichen kein Hinweis", async () => {
  apiMock.get.mockResolvedValue({ data: { ...DOC, draft: false, title: "Shop-Bedingungen" } });
  show();
  expect(await screen.findByTestId("shop-legal")).toBeInTheDocument();
  expect(screen.queryByTestId("shop-legal-draft-banner")).toBeNull();
});

test("Fehler beim Laden wird angezeigt", async () => {
  apiMock.get.mockRejectedValue(new Error("nein"));
  show();
  expect(await screen.findByTestId("shop-legal-error")).toHaveTextContent("nicht laden");
});
