import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Mitgliederverzeichnis (#410): kein Alter mehr als „Level“, Initialen ohne Foto, Mitglieder sehen
// „Mein Eintrag“ statt „Mitglied werden“.

const apiMock = { get: vi.fn() };
const authState = { isClubMember: false };
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (value) => value || "" }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => authState }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));

const { default: MembersDirectoryPage, memberInitials, anonymousText } = await import("./MembersDirectoryPage");

const MEMBERS = [
  { id: "p1", slug: "paula", display_name: "Paula Beispiel", gamertag: "PaulaGG", role_title: "Mitglied", games: ["F1 25"], platforms: ["PC"], age: 24, level: 24, source: "member", linked_account: { username: "paula", achievement_level: { level: 7 } } },
  { id: "p2", slug: "otto", display_name: "Otto Obmann", photo_url: "/uploads/otto.png", role_title: "Obmann", games: [], platforms: [] },
];

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.get.mockResolvedValue({ data: MEMBERS });
  authState.isClubMember = false;
});

test("Karten ohne Alter, Initialen ohne Foto, Konto-Level bleibt", async () => {
  render(<MemoryRouter><MembersDirectoryPage /></MemoryRouter>);
  const card = await screen.findByTestId("member-card-paula");
  expect(card).toHaveTextContent("PaulaGG");
  expect(card).not.toHaveTextContent("Level 24");
  expect(card).toHaveTextContent("Konto-Level 7");
  expect(screen.getByTestId("member-card-initials-paula")).toHaveTextContent("PB");
  expect(screen.queryByTestId("member-card-initials-otto")).toBeNull();
  expect(screen.getByTestId("members-join-cta")).toBeInTheDocument();
});

test("Mitglieder sehen den Weg zu ihrem eigenen Eintrag", async () => {
  authState.isClubMember = true;
  render(<MemoryRouter><MembersDirectoryPage /></MemoryRouter>);
  await screen.findByTestId("member-card-paula");
  expect(screen.getByTestId("members-own-entry")).toHaveAttribute("href", "/einstellungen/mitgliedschaft");
  expect(screen.queryByTestId("members-join-cta")).toBeNull();
});

test("Initialen", () => {
  expect(memberInitials({ display_name: "Paula Beispiel" })).toBe("PB");
  expect(memberInitials({ gamertag: "tabsi" })).toBe("TA");
});

// Lange Überschriften (#1218): „Vereinsmitglieder“ trennt am Handy mit Bindestrich statt mitten im Wort.
test("die Überschrift trägt eine weiche Trennstelle", async () => {
  render(<MemoryRouter><MembersDirectoryPage /></MemoryRouter>);
  await screen.findByTestId("member-card-paula");
  expect(screen.getByTestId("members-heading").textContent).toBe("Vereins\u00ADmitglieder");
});

// #2412: kommt die Liste nicht, steht ein Ladefehler mit „Nochmal versuchen“ da - nicht „noch nichts da“.
test("Mitglieder: Ladefehler mit „Nochmal versuchen“, danach die Liste", async () => {
  apiMock.get.mockRejectedValueOnce({ response: { status: 500 } });
  render(<MemoryRouter><MembersDirectoryPage /></MemoryRouter>);
  expect(await screen.findByTestId("public-error-state")).toBeInTheDocument();
  fireEvent.click(screen.getByTestId("public-error-retry"));
  expect(await screen.findByTestId("member-card-paula")).toBeInTheDocument();
});

// #1536: Mitglieder ohne Zustimmung zur Nennung stehen nur als Zahl da - ohne Namen und Bild, nicht verlinkt.
test("anonyme Mitglieder erscheinen als Figuren mit Zahl, ohne Namen", async () => {
  apiMock.get.mockImplementation(async (url) => ({ data: url === "/membership/count" ? { members: 5, listed: 2, anonymous: 3 } : MEMBERS }));
  render(<MemoryRouter><MembersDirectoryPage /></MemoryRouter>);
  const block = await screen.findByTestId("members-anonymous");
  expect(block).toHaveTextContent("Dazu 3 weitere Mitglieder ohne Namen und Bild – sie haben der Nennung hier nicht zugestimmt.");
  expect(block.querySelectorAll("a, img")).toHaveLength(0);
  expect(screen.getByTestId("member-card-paula")).toBeInTheDocument();
});

test("nur anonyme Mitglieder: statt „noch niemand“ steht die Zahl da", async () => {
  apiMock.get.mockImplementation(async (url) => ({ data: url === "/membership/count" ? { anonymous: 1 } : [] }));
  render(<MemoryRouter><MembersDirectoryPage /></MemoryRouter>);
  expect(await screen.findByTestId("members-anonymous")).toHaveTextContent("1 Mitglied ohne Namen und Bild – es hat der Nennung hier nicht zugestimmt.");
  expect(screen.queryByText("Noch keine öffentlichen Mitglieder")).toBeNull();
});

test("ohne anonyme Zahl bleibt die Seite wie bisher", async () => {
  render(<MemoryRouter><MembersDirectoryPage /></MemoryRouter>);
  await screen.findByTestId("member-card-paula");
  expect(screen.queryByTestId("members-anonymous")).toBeNull();
  expect(anonymousText(30, true)).toBe("Dazu 30 weitere Mitglieder ohne Namen und Bild – sie haben der Nennung hier nicht zugestimmt.");
});
