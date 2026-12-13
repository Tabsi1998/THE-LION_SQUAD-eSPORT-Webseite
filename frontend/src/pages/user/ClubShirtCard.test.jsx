import { fireEvent, render, screen, waitFor } from "@testing-library/react";

// Vereins-T-Shirt beim Erstbeitritt (#2963): Stand in Worten, Größe nachtragen. Ohne Eintrag keine Karte.

const apiMock = { get: vi.fn(), put: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => detail || "" }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { default: ClubShirtCard, clubShirtLine } = await import("./ClubShirtCard");

beforeEach(() => vi.clearAllMocks());

test("Größe fehlt: nachtragen, danach bestellt", async () => {
  apiMock.get.mockResolvedValue({ data: { club_shirt: { status: "waiting_size", size: null, sizes: ["M", "L"], can_set_size: true } } });
  apiMock.put.mockResolvedValue({ data: { club_shirt: { status: "ordered", size: "L", sizes: [], can_set_size: false } } });
  render(<ClubShirtCard />);
  expect(await screen.findByTestId("membership-shirt-state")).toHaveTextContent("Sag uns noch deine T-Shirt-Größe");
  fireEvent.change(screen.getByTestId("membership-shirt-size"), { target: { value: "L" } });
  fireEvent.click(screen.getByTestId("membership-shirt-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/membership/club-shirt/size", { size: "L" }));
  expect(await screen.findByTestId("membership-shirt-state")).toHaveTextContent("in L ist bestellt");
  expect(screen.queryByTestId("membership-shirt-form")).toBeNull();
});

test("ohne Eintrag keine Karte", async () => {
  apiMock.get.mockResolvedValue({ data: { club_shirt: null } });
  const { container } = render(<ClubShirtCard />);
  await waitFor(() => expect(apiMock.get).toHaveBeenCalled());
  expect(container).toBeEmptyDOMElement();
});

test("Sätze je Stand", () => {
  expect(clubShirtLine({ status: "waiting_payment", size: "M" })).toBe("Sobald dein erster Beitrag bezahlt ist, bestellen wir dein Vereins-T-Shirt in M.");
  expect(clubShirtLine({ status: "stopped" })).toContain("keine Bestellung");
  expect(clubShirtLine(null)).toBe("");
});
