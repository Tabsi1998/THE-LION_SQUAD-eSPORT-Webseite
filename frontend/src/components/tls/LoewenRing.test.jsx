import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Löwen-Rahmen überall gleich (#2753): Kopf, Seitenleiste der Einstellungen und Chatliste zeigen unter 40 px denselben
// Ring in Rangfarbe mit Level-Zahl - aus LevelAvatarFrame, nicht als eigene Kopie.

const authState = { user: null, logout: vi.fn(), isAdmin: false };
vi.mock("@/context/AuthContext", () => ({ useAuth: () => authState }));
vi.mock("@/lib/api", () => ({ resolveMediaUrl: (value) => value || "", api: { get: vi.fn() } }));

const { LoewenRing } = await import("./LoewenRing");
const { UserMenu } = await import("./UserMenu");

test("Ring mit Level-Zahl, Rangname und Bild", () => {
  render(<LoewenRing avatarUrl="/media/a.png" name="Lion Fan" level={42} prestige={1} px={28} testId="ring" />);
  const ring = screen.getByTestId("ring");
  expect(ring.className).toContain("tls-lvr");
  expect(ring.style.getPropertyValue("--lvr-s")).toBe("28px");
  expect(ring.querySelector(".tls-lvr-lvl")).toHaveTextContent("42");
  expect(ring.getAttribute("aria-label")).toBe("Level 42, Rang Schwingen, Prestige 1");
  const img = ring.querySelector("img");
  expect(img).not.toBeNull();
  expect(img.getAttribute("sizes")).toBe("28px");
});

test("ohne Bild der erste Buchstabe", () => {
  render(<LoewenRing name="kiwi" level={3} testId="ring" />);
  const ring = screen.getByTestId("ring");
  expect(ring.querySelector("img")).toBeNull();
  expect(ring.querySelector(".tls-lvr-photo")).toHaveTextContent(/^K$/);
  expect(ring.getAttribute("data-level")).toBe("3");
});

test("ohne bekanntes Level ein neutraler Ring ohne Zahl - kein erfundenes Level 1", () => {
  render(<LoewenRing name="kiwi" px={28} testId="ring" />);
  const ring = screen.getByTestId("ring");
  expect(ring.className).toContain("tls-lvr");
  expect(ring.style.getPropertyValue("--lvr-s")).toBe("28px");
  expect(ring.querySelector(".tls-lvr-lvl")).toBeNull();
  expect(ring.getAttribute("aria-label")).toBeNull();
  expect(ring.getAttribute("data-level")).toBe("");
  expect(ring.querySelector(".tls-lvr-photo")).toHaveTextContent(/^K$/);
});

test("Kopf: ohne Level in der Antwort kein Level 1", () => {
  authState.user = { id: "u-1", username: "lionfan", display_name: "Lion Fan" };
  render(<MemoryRouter><UserMenu /></MemoryRouter>);
  const ring = screen.getByTestId("nav-user-ring");
  expect(ring.querySelector(".tls-lvr-lvl")).toBeNull();
  expect(ring.getAttribute("aria-label")).toBeNull();
});

test("Kopf: das Benutzermenü trägt den Ring mit dem eigenen Level aus /auth/me", () => {
  authState.user = { id: "u-1", username: "lionfan", display_name: "Lion Fan", achievement_level: { level: 12, prestige: 0 } };
  render(<MemoryRouter><UserMenu /></MemoryRouter>);
  const ring = screen.getByTestId("nav-user-ring");
  expect(ring.className).toContain("tls-lvr");
  expect(ring.getAttribute("data-level")).toBe("12");
});
