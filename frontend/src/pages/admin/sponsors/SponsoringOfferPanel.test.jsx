import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Sponsor werden pflegen (#1254): Zahlen (gezählt oder eingetragen), Stufen, Leistungen je Stufe; Speichern schickt nur
// Vollständiges, Leistungen nur mit den gezeigten Stufen.

const apiMock = { get: vi.fn(), put: vi.fn(), post: vi.fn(), delete: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => detail || "" }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { SponsoringOfferPanel, formToOffer, offerToForm } = await import("./SponsoringOfferPanel");

const ADMIN = {
  intro: "Danke!", numbers: [{ value: "2.400", label: "Besuche im Monat" }], auto_numbers: ["members"], tiers: ["gold", "silver", "bronze"],
  benefits: [{ label: "Logo im Laufband", tiers: ["gold", "silver", "bronze"] }], pdf_key: "", pdf_name: "",
  counted: { members: 42, discord: 214, events_year: 3, tournaments_year: 5 }, auto_labels: { members: "Mitglieder", discord: "im Discord", events_year: "Events im letzten Jahr", tournaments_year: "Turniere im letzten Jahr" },
  all_tiers: ["main", "platinum", "gold", "silver", "bronze"],
};

test("lädt, ändert und speichert: gezählte Zahl dazu, neue Leistung nur für Gold", async () => {
  apiMock.get.mockResolvedValue({ data: ADMIN });
  apiMock.put.mockResolvedValue({ data: ADMIN });
  render(<MemoryRouter><SponsoringOfferPanel /></MemoryRouter>);
  expect(await screen.findByTestId("sponsoring-auto-discord")).not.toBeChecked();
  expect(screen.getByTestId("sponsoring-offer-panel")).toHaveTextContent("im Discord (214)");
  fireEvent.click(screen.getByTestId("sponsoring-auto-discord"));
  fireEvent.click(screen.getByTestId("sponsoring-benefit-add"));
  fireEvent.change(screen.getByTestId("sponsoring-benefit-label-1"), { target: { value: "Logo auf TV und Beamer" } });
  fireEvent.click(screen.getByRole("checkbox", { name: "Logo auf TV und Beamer: Silber" }));
  fireEvent.click(screen.getByRole("checkbox", { name: "Logo auf TV und Beamer: Bronze" }));
  fireEvent.click(screen.getByTestId("sponsoring-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledTimes(1));
  const [url, payload] = apiMock.put.mock.calls[0];
  expect(url).toBe("/sponsoring/offer/admin");
  expect(payload.auto_numbers).toEqual(["members", "discord"]);
  expect(payload.benefits).toEqual([{ label: "Logo im Laufband", tiers: ["gold", "silver", "bronze"] }, { label: "Logo auf TV und Beamer", tiers: ["gold"] }]);
});

// Bereich je Leistung (#2723): gliedert den Sponsoring-Bericht; eine neue Leistung übernimmt den Bereich der letzten.
test("Bereich je Leistung: gespeichert, wenn eingetragen; neue Zeile übernimmt den letzten Bereich", async () => {
  apiMock.get.mockResolvedValue({ data: { ...ADMIN, benefits: [{ label: "Logo im Laufband", group: "Website", tiers: ["gold"] }] } });
  apiMock.put.mockReset();
  apiMock.put.mockResolvedValue({ data: ADMIN });
  render(<MemoryRouter><SponsoringOfferPanel /></MemoryRouter>);
  expect(await screen.findByTestId("sponsoring-benefit-group-0")).toHaveValue("Website");
  fireEvent.click(screen.getByTestId("sponsoring-benefit-add"));
  expect(screen.getByTestId("sponsoring-benefit-group-1")).toHaveValue("Website");
  fireEvent.change(screen.getByTestId("sponsoring-benefit-group-1"), { target: { value: " Social Media " } });
  fireEvent.change(screen.getByTestId("sponsoring-benefit-label-1"), { target: { value: "Story im Monat" } });
  fireEvent.click(screen.getByTestId("sponsoring-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledTimes(1));
  expect(apiMock.put.mock.calls[0][1].benefits).toEqual([
    { label: "Logo im Laufband", group: "Website", tiers: ["gold"] },
    { label: "Story im Monat", group: "Social Media", tiers: ["gold", "silver", "bronze"] },
  ]);
});

test("Formular-Umwandlung: unvollständige Zahlen und leere Leistungen fallen weg", () => {
  const form = offerToForm({ tiers: ["gold"], benefits: [{ label: "A", tiers: ["gold", "silver"] }] });
  expect(formToOffer({ ...form, numbers: [{ value: "1", label: "" }], benefits: [...form.benefits, { label: " ", tiers: [] }] })).toEqual({
    intro: "", numbers: [], auto_numbers: [], tiers: ["gold"], benefits: [{ label: "A", tiers: ["gold"] }],
  });
});

// Sponsoring-Pakete (#2930): ohne gepflegte Leistungen setzt ein Knopf die Pakete ein - mit Platin; gespeichert wird erst
// mit „Speichern“. Sind schon Leistungen da, gibt es den Knopf nicht (nichts wird überschrieben).
test("Pakete einsetzen: leere Liste bekommt die Leistungen der vier Stufen, Speichern schickt sie", async () => {
  const { packageBenefits } = await import("@/lib/sponsoringPackages");
  apiMock.get.mockResolvedValue({ data: { ...ADMIN, tiers: ["gold", "silver", "bronze"], benefits: [] } });
  apiMock.put.mockReset();
  apiMock.put.mockResolvedValue({ data: ADMIN });
  render(<MemoryRouter><SponsoringOfferPanel /></MemoryRouter>);
  fireEvent.click(await screen.findByTestId("sponsoring-benefits-packages"));
  expect(screen.getByTestId("sponsoring-tier-platinum")).toBeChecked();
  expect(screen.getByTestId("sponsoring-benefit-label-0")).toHaveValue("Logo inkl. Verlinkung auf der Sponsoring-Seite");
  expect(screen.queryByTestId("sponsoring-benefits-packages")).toBeNull();
  expect(apiMock.put).not.toHaveBeenCalled();
  fireEvent.click(screen.getByTestId("sponsoring-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledTimes(1));
  const payload = apiMock.put.mock.calls[0][1];
  expect(payload.tiers).toEqual(["platinum", "gold", "silver", "bronze"]);
  expect(payload.benefits).toEqual(packageBenefits());
});

test("mit gepflegten Leistungen kein Knopf; ohne gespeicherte Stufen gelten die vier der Pakete", async () => {
  apiMock.get.mockResolvedValue({ data: ADMIN });
  render(<MemoryRouter><SponsoringOfferPanel /></MemoryRouter>);
  await screen.findByTestId("sponsoring-benefit-label-0");
  expect(screen.queryByTestId("sponsoring-benefits-packages")).toBeNull();
  expect(offerToForm({}).tiers).toEqual(["platinum", "gold", "silver", "bronze"]);
});
