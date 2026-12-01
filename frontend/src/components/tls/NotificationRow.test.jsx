import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { NotificationRow, notificationBadge } from "./NotificationRow";

// Eine Zeile im Postfach (#255): Titel, Vorschau, Zeit - bei einem Erfolgs-Paket (#622) zusätzlich das Abzeichen des
// wertvollsten Materials. Andere Meldungen bleiben, wie sie sind.

const base = { id: "n1", title: "3 neue Erfolge", body: "darunter Gold: Champion III · +120 Punkte", created_at: "2026-10-08T18:00:00Z", read: false, count: 1, target: "/profile?tab=achievements" };

test("ein Erfolgs-Paket zeigt das Abzeichen des wertvollsten Materials", () => {
  const bundle = { ...base, kind: "achievement", meta: { top: { name: "Champion III", material: "gold", level: 3, rank: 3, art: null, icon: "trophy" } } };
  expect(notificationBadge(bundle)).toEqual(bundle.meta.top);
  render(<MemoryRouter><NotificationRow bundle={bundle} /></MemoryRouter>);
  expect(screen.getByTestId("notification-row-badge-n1")).toBeInTheDocument();
  expect(screen.getByText("3 neue Erfolge")).toBeInTheDocument();
});

describe("die Medaille in der Glocke antippen (#2763)", () => {
  const original = { matchMedia: window.matchMedia, animate: window.Element.prototype.animate };
  const bundle = { ...base, kind: "achievement", meta: { top: { name: "Champion III", material: "gold", level: 3, rank: 3, art: null, icon: "trophy" } } };
  beforeEach(() => {
    window.Element.prototype.animate = vi.fn(() => ({ onfinish: null, cancel() {} }));
    window.matchMedia = (query) => ({ matches: false, media: query, addEventListener() {}, removeEventListener() {} });
  });
  afterEach(() => {
    window.matchMedia = original.matchMedia;
    window.Element.prototype.animate = original.animate;
    document.querySelectorAll(".tls-medal-burst").forEach((layer) => layer.remove());
  });

  test("die Medaille ist ein eigener Button über der Zeile - kein Button im Link, die Zeile bleibt ein Link", () => {
    const opened = vi.fn();
    render(<MemoryRouter><NotificationRow bundle={bundle} onOpen={opened} /></MemoryRouter>);
    const medal = screen.getByRole("button", { name: "Champion III feiern" });
    expect(medal.closest("a")).toBeNull();
    const link = screen.getByRole("link", { name: "3 neue Erfolge" });
    expect(link).toHaveAttribute("href", "/profile?tab=achievements");
    // Der Link überspannt die ganze Zeile (after:absolute inset-0); die Medaille liegt darüber.
    expect(link.className).toContain("after:absolute");
    expect(medal.className).toContain("z-[1]");
    fireEvent.click(medal);
    expect(opened).not.toHaveBeenCalled();
    expect(document.querySelector(".tls-medal-burst[data-material='gold']")).not.toBeNull();
    fireEvent.click(link);
    expect(opened).toHaveBeenCalledWith(bundle);
  });

  test("bei 24 bzw. 32 px wächst nur die Tippfläche auf 44 px, das Layout bleibt", () => {
    const { rerender } = render(<MemoryRouter><NotificationRow bundle={bundle} compact /></MemoryRouter>);
    expect(screen.getByTestId("notification-row-medal-n1")).toHaveClass("-m-2.5");
    rerender(<MemoryRouter><NotificationRow bundle={bundle} /></MemoryRouter>);
    expect(screen.getByTestId("notification-row-medal-n1")).toHaveClass("-m-1.5");
  });
});

test("andere Meldungen und alte Erfolgs-Meldungen ohne Material bleiben ohne Abzeichen", () => {
  expect(notificationBadge({ ...base, kind: "direct_message", meta: { top: { material: "gold" } } })).toBeNull();
  expect(notificationBadge({ ...base, kind: "achievement", meta: { awards: [] } })).toBeNull();
  render(<MemoryRouter><NotificationRow bundle={{ ...base, kind: "direct_message", meta: {} }} /></MemoryRouter>);
  expect(screen.queryByTestId("notification-row-badge-n1")).toBeNull();
});
