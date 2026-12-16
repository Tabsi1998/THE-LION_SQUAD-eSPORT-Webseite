import { render, screen, waitFor } from "@testing-library/react";

// Vorschau des Druckbilds (#3100, #3133): schon gezeichnete Bilder kommen aus dem Speicher der Seite - aber nur, solange
// der Stempel des Servers (Konto, Produktstand, Vereinsnummer) gleich bleibt. Erfundene Daten.

const apiMock = { post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));

const { PrintPreview } = await import("./ShopProductExtras");

const AREAS = [{ key: "front", label: "Vorderseite", gamertag: true, number: false }];

beforeEach(() => {
  apiMock.post.mockReset();
  apiMock.post.mockResolvedValue({ data: new Blob(["png"], { type: "image/png" }) });
  let count = 0;
  vi.spyOn(URL, "createObjectURL").mockImplementation(() => `blob:bild-${++count}`);
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
});

async function show(stamp, gamertag = "Testloewe") {
  const view = render(<PrintPreview slug="trikot" areas={AREAS} color="Black" gamertag={gamertag} stamp={stamp} onResult={() => {}} />);
  await waitFor(() => expect(screen.getByTestId("shop-preview-image-front")).toBeInTheDocument(), { timeout: 2000 });
  const src = screen.getByTestId("shop-preview-image-front").getAttribute("src");
  view.unmount();
  return src;
}

test("gleicher Stempel: das Bild kommt aus dem Speicher, ohne neue Anfrage", async () => {
  const first = await show("stempel-gleich");
  const again = await show("stempel-gleich");
  expect(again).toBe(first);
  expect(apiMock.post).toHaveBeenCalledTimes(1);
});

test("neuer Stempel nach Konto- oder Produktwechsel: das Bild wird neu gezeichnet", async () => {
  const before = await show("konto-a");
  const after = await show("konto-b");
  expect(after).not.toBe(before);
  expect(apiMock.post).toHaveBeenCalledTimes(2);
});
