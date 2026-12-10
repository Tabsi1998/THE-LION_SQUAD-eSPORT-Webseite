import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Nichts abschneiden, Stufe 3 (#2719): Im Kasten „Konto“ des Vereinsprofils stehen Name, Benutzername und E-Mail ganz –
// beim verknüpften Konto und in den Suchtreffern. Sie brechen um (tls-wrap), nichts trägt eine Kürzung mit „…“.
// Nur erfundene Namen und Adressen.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_e, fallback) => fallback, resolveMediaUrl: (value) => value || "" }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));

const { AccountBox } = await import("./AccountBox");

const LONG_NAME = "Anna-Lena Maier-Hofstetter von Brandenstein-Zeppelin";
const LONG_USER = "xX_Weltmeisterschaftsqualifikant_Xx.Rudel";
const LONG_MAIL = "anna-lena.maier-hofstetter.brandenstein@beispielverein-probehausen.example";

function expectNoCut(root) {
  expect(root.querySelector(".truncate, [class*='line-clamp'], .text-ellipsis")).toBeNull();
}

test("verknüpftes Konto: Name, Benutzername und E-Mail stehen ganz", async () => {
  const account = { id: "u-1", username: LONG_USER, display_name: LONG_NAME, email: LONG_MAIL };
  await render(<MemoryRouter><AccountBox form={{ user_id: "u-1" }} set={vi.fn()} profile={{ id: "p-1", linked_account: account }} /></MemoryRouter>);
  const box = screen.getByTestId("club-member-account");
  expect(screen.getByTestId("club-member-account-name")).toHaveTextContent(LONG_NAME);
  expect(screen.getByTestId("club-member-account-name").className).toContain("tls-wrap--name");
  expect(box).toHaveTextContent(`@${LONG_USER} · ${LONG_MAIL}`);
  expect(box.querySelectorAll("wbr").length).toBeGreaterThan(0);
  expectNoCut(box);
});

test("Suchtreffer: Name, Benutzername, E-Mail und anderes Profil stehen ganz", async () => {
  apiMock.get.mockResolvedValue({ data: [
    { id: "u-1", username: LONG_USER, display_name: LONG_NAME, email: LONG_MAIL },
    { id: "u-2", username: "paula", display_name: "Paula", email: "paula@example.test" },
  ] });
  const profiles = [{ id: "p-2", user_id: "u-1", display_name: LONG_NAME }];
  await render(<MemoryRouter><AccountBox form={{ user_id: "" }} set={vi.fn()} profile={{ id: "p-1" }} profiles={profiles} /></MemoryRouter>);
  await fireEvent.change(screen.getByTestId("club-member-account-search"), { target: { value: "an" } });
  const results = await waitFor(() => screen.getByTestId("club-member-account-results"), { timeout: 2000 });
  expect(results).toHaveTextContent(LONG_NAME);
  expect(results).toHaveTextContent(`@${LONG_USER} · ${LONG_MAIL} · hat schon das Profil „${LONG_NAME}“`);
  expectNoCut(results);
});
