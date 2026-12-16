import { galleryImages, galleryKey, imageAlt, pickActive, stepIndex, viewsOf, zoomOrigin } from "./shopGallery";

const img = (id, color, view, extra = {}) => ({ id, color, view, view_label: { front: "Vorne", back: "Hinten", left: "Links" }[view], src: `/x/${id}/960.webp`, ...extra });

const IMAGES = [
  img("schwarz-vorne", "black", "front", { cover: true }),
  img("schwarz-hinten", "black", "back"),
  img("weiss-vorne", "white", "front"),
  img("weiss-hinten", "white", "back"),
  img("foto", null, null),
];

test("je Farbe nur ihre Bilder und die neutralen, in der Reihenfolge des Servers", () => {
  expect(galleryImages(IMAGES, "black").images.map((row) => row.id)).toEqual(["schwarz-vorne", "schwarz-hinten", "foto"]);
  expect(galleryImages(IMAGES, "white").images.map((row) => row.id)).toEqual(["weiss-vorne", "weiss-hinten", "foto"]);
  expect(galleryImages(IMAGES, null).images).toHaveLength(5);
});

test("ohne Bild der Farbe und ohne neutrales: alle Bilder, gekennzeichnet als andere Farbe", () => {
  const only = [img("a", "black", "front"), img("b", "white", "front")];
  expect(galleryImages(only, "red")).toEqual({ images: only, otherColor: true });
  expect(galleryImages([], "red")).toEqual({ images: [], otherColor: false });
  expect(galleryImages([{ id: "kaputt", color: "red" }], "red").images).toEqual([]);
});

test("beim Farbwechsel bleibt die Ansicht: hinten bleibt hinten", () => {
  const white = galleryImages(IMAGES, "white").images;
  expect(pickActive(white, { id: "schwarz-hinten", view: "back" }).id).toBe("weiss-hinten");
  expect(pickActive(white, { id: "weiss-vorne", view: "front" }).id).toBe("weiss-vorne");
  expect(pickActive(white, { view: "left" }).id).toBe("weiss-vorne");
  expect(pickActive([], { view: "front" })).toBeNull();
});

test("Ansichten: vorne und hinten zuerst, je einmal", () => {
  const rows = [img("l", "black", "left"), img("h", "black", "back"), img("v", "black", "front"), img("v2", "white", "front")];
  expect(viewsOf(rows)).toEqual([{ view: "front", label: "Vorne" }, { view: "back", label: "Hinten" }, { view: "left", label: "Links" }]);
});

test("Blättern läuft rundherum, Tasten wie in jeder Galerie", () => {
  expect(stepIndex(0, -1, 3)).toBe(2);
  expect(stepIndex(2, 1, 3)).toBe(0);
  expect(stepIndex(0, 1, 0)).toBe(-1);
  expect(galleryKey("ArrowLeft")).toBe("prev");
  expect(galleryKey("End")).toBe("last");
  expect(galleryKey("Enter")).toBeNull();
});

test("die Lupe zeigt auf den Punkt unter dem Zeiger, ohne Fläche auf die Mitte", () => {
  const rect = { left: 100, top: 50, width: 200, height: 400 };
  expect(zoomOrigin(rect, 150, 150)).toEqual({ x: 25, y: 25 });
  expect(zoomOrigin(rect, 0, 999)).toEqual({ x: 0, y: 100 });
  expect(zoomOrigin(null, 1, 2)).toEqual({ x: 50, y: 50 });
});

test("Alt-Text: der aus dem Admin, sonst Titel, Farbe und Ansicht", () => {
  expect(imageAlt({ alt: " Shirt vorne " }, "Shirt")).toBe("Shirt vorne");
  expect(imageAlt({ alt: "", color_label: "Schwarz", view_label: "Hinten" }, "Shirt")).toBe("Shirt, Schwarz, Hinten");
  expect(imageAlt(null, "")).toBe("Produkt");
});
