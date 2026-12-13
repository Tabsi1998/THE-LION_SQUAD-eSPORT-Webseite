import { fireEvent, render, screen, waitFor } from "@testing-library/react";

// Galerie je Produkt (#1710): Stand der Mockups je Farbe, erzeugen, Alt-Text Pflicht, Freigabe, Titelbild,
// Reihenfolge, Löschen und Foto-Upload. Erfundene Daten.

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("@/lib/api", () => ({
  api: apiMock,
  resolveMediaUrl: (url) => url,
  formatRequestError: (failure, fallback) => failure?.response?.data?.detail || fallback,
}));
vi.mock("sonner", () => ({ toast: toastMock }));

const { default: ShopGallery } = await import("./ShopGallery");

function image(id, extra = {}) {
  return {
    id, source: "mockup", color: "Black", color_label: "Schwarz", view: "front", view_label: "Vorne",
    alt: "Testshirt in Schwarz, Ansicht Vorne", cover: false, published: true, width: 1000, height: 1000,
    src: `/api/admin/shop/products/p1/images/${id}/960.webp`, srcset: `/api/admin/shop/products/p1/images/${id}/480.webp 480w`,
    position: 0, exists: true, ...extra,
  };
}

function overview(extra = {}) {
  return {
    colors: [
      { color: "Black", label: "Schwarz", state: "ok", detail: "Aktuell." },
      { color: "White", label: "Weiß", state: "failed", detail: "Fehlgeschlagen: Fehler beim Anbieter (502)" },
    ],
    check: { ok: false, state: "failed", detail: "Weiß: Fehlgeschlagen" }, jobs: [], tasks_per_minute: 2,
    images: [image("a", { cover: true }), image("b", { source: "photo", view: "back", view_label: "Hinten", alt: "Foto hinten" })],
    choices: { colors: [{ value: "Black", label: "Schwarz" }], views: [{ value: "front", label: "Vorne" }], alt_min: 3, alt_max: 200, max_photo_mb: 20 },
    ...extra,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  apiMock.get.mockResolvedValue({ data: overview() });
  for (const method of ["post", "put", "patch", "delete"]) apiMock[method].mockResolvedValue({ data: overview() });
});

test("zeigt den Stand je Farbe und fordert fehlende oder alle Mockups an", async () => {
  const changed = vi.fn();
  render(<ShopGallery productId="p1" onChanged={changed} />);
  expect(await screen.findByTestId("shop-mockup-color-White")).toHaveAttribute("data-state", "failed");
  expect(screen.getByTestId("shop-mockup-color-White")).toHaveTextContent("Fehler beim Anbieter");
  fireEvent.click(screen.getByTestId("shop-mockups-run"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/shop/products/p1/mockups", {}));
  fireEvent.click(screen.getByTestId("shop-mockups-force"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/shop/products/p1/mockups", { force: true }));
  expect(changed).toHaveBeenCalled();
});

test("Alt-Text ist Pflicht: leer lässt sich nicht speichern", async () => {
  render(<ShopGallery productId="p1" />);
  const input = await screen.findByTestId("shop-image-alt-b");
  fireEvent.change(input, { target: { value: "  " } });
  expect(screen.getByTestId("shop-image-alt-save-b")).toBeDisabled();
  expect(input).toHaveAttribute("aria-invalid", "true");
  fireEvent.change(input, { target: { value: "Foto hinten, Löwe groß" } });
  fireEvent.click(screen.getByTestId("shop-image-alt-save-b"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/admin/shop/products/p1/images/b", { alt: "Foto hinten, Löwe groß" }));
});

test("Freigabe, Titelbild, Reihenfolge und Löschen gehen an den Server", async () => {
  render(<ShopGallery productId="p1" />);
  fireEvent.click(await screen.findByTestId("shop-image-published-b"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/admin/shop/products/p1/images/b", { published: false }));
  expect(screen.getByTestId("shop-image-make-cover-a")).toBeDisabled();
  fireEvent.click(screen.getByTestId("shop-image-make-cover-b"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/shop/products/p1/images/b/cover", {}));
  expect(screen.getByTestId("shop-image-up-a")).toBeDisabled();
  fireEvent.click(screen.getByTestId("shop-image-up-b"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/shop/products/p1/images/order", { ids: ["b", "a"] }));
  fireEvent.click(screen.getByTestId("shop-image-delete-b"));
  await waitFor(() => expect(apiMock.delete).toHaveBeenCalledWith("/admin/shop/products/p1/images/b"));
});

test("Hochladen erst mit Datei und Alt-Text - die Meldung des Servers erscheint", async () => {
  apiMock.post.mockRejectedValueOnce({ response: { data: { detail: "Das Foto ist zu klein - mindestens 480 Pixel breit." } } });
  render(<ShopGallery productId="p1" />);
  const run = await screen.findByTestId("shop-image-upload-run");
  expect(run).toBeDisabled();
  const file = new File(["x"], "foto.jpg", { type: "image/jpeg" });
  fireEvent.change(screen.getByTestId("shop-image-file"), { target: { files: [file] } });
  expect(run).toBeDisabled();
  fireEvent.change(screen.getByTestId("shop-image-new-alt"), { target: { value: "Shirt getragen" } });
  fireEvent.change(screen.getByTestId("shop-image-new-color"), { target: { value: "Black" } });
  expect(run).not.toBeDisabled();
  fireEvent.click(run);
  await waitFor(() => expect(toastMock.error).toHaveBeenCalledWith("Das Foto ist zu klein - mindestens 480 Pixel breit."));
  const [url, form] = apiMock.post.mock.calls[0];
  expect(url).toBe("/admin/shop/product-images/upload");
  expect(form.get("alt")).toBe("Shirt getragen");
  expect(form.get("color")).toBe("Black");
  expect(form.get("product_id")).toBe("p1");
});

test("ohne Bilder ein Hinweis, bei Fehler die Meldung", async () => {
  apiMock.get.mockResolvedValueOnce({ data: overview({ images: [] }) });
  const { unmount } = render(<ShopGallery productId="p1" />);
  expect(await screen.findByTestId("shop-gallery-empty")).toBeInTheDocument();
  unmount();
  apiMock.get.mockRejectedValueOnce({ response: { data: { detail: "Produkt nicht gefunden." } } });
  render(<ShopGallery productId="p1" />);
  expect(await screen.findByTestId("shop-gallery-error")).toHaveTextContent("Produkt nicht gefunden.");
});
