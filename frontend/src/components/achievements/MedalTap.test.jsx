import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MedalTap } from "./MedalTap";

// Die Antipp-Fläche (#2763): Button mit „<Name> feiern“, Tastatur, Ziehen feiert nicht, offene Stufen bleiben still.

const original = { matchMedia: window.matchMedia, animate: window.Element.prototype.animate };
const GOLD = { code: "matches_played_5", name: "Spielmacher V", material: "gold", rank: 5 };

function prefer(reduce) {
  window.matchMedia = (query) => ({ matches: reduce && String(query).includes("reduce"), media: query, addEventListener() {}, removeEventListener() {} });
}

function renderTap(props = {}) {
  return render(<MedalTap award={GOLD} testId="tap" {...props}><svg className="tls-badge" /></MedalTap>);
}

beforeEach(() => {
  window.Element.prototype.animate = vi.fn(() => ({ onfinish: null, cancel() {} }));
  prefer(false);
});

afterEach(() => {
  window.matchMedia = original.matchMedia;
  window.Element.prototype.animate = original.animate;
  document.querySelectorAll(".tls-medal-burst").forEach((layer) => layer.remove());
});

test("Antippen feiert die Medaille in der Ebene über der Seite", async () => {
  renderTap();
  const button = screen.getByRole("button", { name: "Spielmacher V feiern" });
  expect(button).toHaveClass("tls-medal-tap");
  await userEvent.click(button);
  expect(document.body.querySelectorAll(":scope > .tls-medal-burst")).toHaveLength(1);
});

test("per Tastatur: Tab, dann Enter bzw. Leertaste", async () => {
  const user = userEvent.setup();
  renderTap();
  await user.tab();
  expect(screen.getByTestId("tap")).toHaveFocus();
  await user.keyboard("{Enter}");
  expect(document.querySelectorAll(".tls-medal-burst")).toHaveLength(1);
  document.querySelectorAll(".tls-medal-burst").forEach((layer) => layer.remove());
  // Dieselbe Medaille spielt erst nach ihrer Ebene wieder (Doppelklick-Sperre) - eine zweite prüft die Leertaste.
  render(<MedalTap award={{ ...GOLD, code: "b", name: "Zweite" }} testId="tap-2"><svg className="tls-badge" /></MedalTap>);
  screen.getByTestId("tap-2").focus();
  await user.keyboard(" ");
  expect(document.querySelectorAll(".tls-medal-burst")).toHaveLength(1);
});

test("offene Stufen und ungefundene Geheime: kein Button, keine Animation", () => {
  const { rerender } = renderTap({ award: { ...GOLD, earned: false } });
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.getByTestId("tap")).toHaveAttribute("data-still", "true");
  fireEvent.click(screen.getByTestId("tap"));
  rerender(<MedalTap award={{ name: "Geheim", material: "hidden", found: false }} testId="tap"><svg className="tls-badge" /></MedalTap>);
  expect(screen.queryByRole("button")).toBeNull();
  fireEvent.click(screen.getByTestId("tap"));
  expect(document.querySelector(".tls-medal-burst")).toBeNull();
});

test("Ziehen ist kein Antippen: wer den Zeiger weiter als ein paar Pixel bewegt, feiert nicht", () => {
  renderTap();
  const button = screen.getByTestId("tap");
  fireEvent.pointerDown(button, { clientX: 10, clientY: 10 });
  fireEvent.click(button, { clientX: 10, clientY: 60, detail: 1 });
  expect(document.querySelector(".tls-medal-burst")).toBeNull();
  // Kleines Zittern beim Tippen zählt nicht als Ziehen.
  fireEvent.pointerDown(button, { clientX: 10, clientY: 10 });
  fireEvent.click(button, { clientX: 13, clientY: 12, detail: 1 });
  expect(document.querySelectorAll(".tls-medal-burst")).toHaveLength(1);
});

test("ein abgebrochener Zeiger (Scrollen am Handy) vergisst den Start; kein title-Tooltip (Review #2763)", () => {
  renderTap();
  const button = screen.getByTestId("tap");
  expect(button).not.toHaveAttribute("title");
  fireEvent.pointerDown(button, { clientX: 10, clientY: 10 });
  fireEvent.pointerCancel(button);
  // Der nächste Klick ohne eigenes pointerdown (Tastatur, Hilfstechnik) feiert - der alte Start zählt nicht mehr.
  fireEvent.click(button, { clientX: 200, clientY: 300, detail: 1 });
  expect(document.querySelectorAll(".tls-medal-burst")).toHaveLength(1);
});

test("der Aufrufer kann sperren (`suppress`), etwa solange eine Karte gezogen wird", () => {
  const suppress = vi.fn(() => true);
  renderTap({ suppress });
  fireEvent.click(screen.getByTestId("tap"));
  expect(suppress).toHaveBeenCalled();
  expect(document.querySelector(".tls-medal-burst")).toBeNull();
});

test("bei „Bewegung reduzieren“ nur ein kurzes Aufleuchten, keine Ebene", () => {
  prefer(true);
  renderTap();
  fireEvent.click(screen.getByTestId("tap"));
  expect(document.querySelector(".tls-medal-burst")).toBeNull();
  expect(window.Element.prototype.animate).toHaveBeenCalledTimes(1);
  expect(window.Element.prototype.animate.mock.calls[0][0][1].filter).toBe("brightness(1.6)");
});
