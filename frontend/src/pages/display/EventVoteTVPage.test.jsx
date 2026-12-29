import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// TV der Live-Abstimmung (#1670): Balken live, bei einem Führungswechsel tauscht nur der Platz, am Ende der Gewinner - nur mit
// dem Anzeige-Schlüssel im Link.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (value) => value }));
vi.mock("@/components/tls/BrandedQRCode", () => ({ BrandedQRCode: ({ value }) => <span data-testid="branded-qr-code" data-value={value} /> }));
vi.mock("@/components/tls/Logo", () => ({ MascotBadge: () => <span data-testid="mascot" /> }));

const EventVoteTVPage = (await import("./EventVoteTVPage")).default;

const event = { id: "e-1", name: "Winterabend", slug: "winterabend" };

function board({ status = "open", counts = [["a", 1], ["b", 3]], outcome = "winner", winner = "b" } = {}) {
  return {
    event, waiting: 0, cancelled: false,
    poll: {
      id: "p-1", question: "Publikumsliebling", audience: "crowd_favourite", audience_label: "Publikumsliebling", status,
      result: { counts: counts.map(([code, count]) => ({ code, label: code === "a" ? "Anna" : "Ben", count })),
        valid: counts.reduce((sum, [, count]) => sum + count, 0), outcome, winner, winner_label: winner === "b" ? "Ben" : "Anna" },
    },
  };
}

function serve(answer) {
  apiMock.get.mockImplementation(async (url, options) => {
    if (url === "/tv/settings") return { data: { settings: {} } };
    if (url === "/events/winterabend/display/abstimmung") return answer(options);
    return { data: [] };
  });
}

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes><Route path="/display/event/:id/abstimmung" element={<EventVoteTVPage />} /></Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => apiMock.get.mockReset());

test("laufende Abstimmung: Balken je Antwort, Platz nach Stimmen, noch kein Gewinner", async () => {
  serve(() => ({ data: board() }));
  await renderAt("/display/event/winterabend/abstimmung?key=geheim");
  expect(await screen.findByTestId("event-vote-tv")).toHaveTextContent("Publikumsliebling");
  expect(apiMock.get).toHaveBeenCalledWith("/events/winterabend/display/abstimmung", { params: { key: "geheim" } });
  expect(screen.getByTestId("tv-vote-row-b").dataset.rank).toBe("0");
  expect(screen.getByTestId("tv-vote-row-a").dataset.rank).toBe("1");
  expect(screen.getByTestId("tv-vote-count-b")).toHaveTextContent("3");
  expect(screen.getByTestId("tv-vote-status")).toHaveTextContent("4 Stimmen bisher");
  expect(screen.queryByTestId("tv-vote-winner")).toBeNull();
  expect(screen.getByTestId("branded-qr-code").dataset.value).toMatch(/\/events\/winterabend$/);
});

test("beendet mit klarer Mehrheit: der Gewinner mit goldenem Moment", async () => {
  serve(() => ({ data: board({ status: "closed" }) }));
  await renderAt("/display/event/winterabend/abstimmung?key=geheim");
  expect(await screen.findByTestId("tv-vote-winner")).toHaveTextContent("Ben");
  expect(screen.getByTestId("tv-vote-row-b").className).toContain("tv-vote__row--winner");
  expect(screen.getByTestId("tv-vote-row-a").className).not.toContain("tv-vote__row--winner");
});

test("Gleichstand: kein Gewinner", async () => {
  serve(() => ({ data: board({ status: "closed", counts: [["a", 2], ["b", 2]], outcome: "tie", winner: "" }) }));
  await renderAt("/display/event/winterabend/abstimmung?key=geheim");
  expect(await screen.findByTestId("tv-vote-status")).toHaveTextContent("Gleichstand bei 4 Stimmen");
  expect(screen.queryByTestId("tv-vote-winner")).toBeNull();
});

test("noch nichts geöffnet: ein Satz statt Balken", async () => {
  serve(() => ({ data: { event, poll: null, waiting: 1, cancelled: false } }));
  await renderAt("/display/event/winterabend/abstimmung?key=geheim");
  expect(await screen.findByTestId("tv-vote-empty")).toHaveTextContent("Gleich geht die Abstimmung los");
});

test("ohne Schlüssel keine Abfrage, falscher Schlüssel „gilt nicht mehr“", async () => {
  serve(() => { throw Object.assign(new Error("nein"), { response: { status: 403, data: { detail: "Dieser TV-Link gilt nicht mehr." } } }); });
  await renderAt("/display/event/winterabend/abstimmung");
  expect(await screen.findByTestId("tv-key-refused")).toBeInTheDocument();
  expect(apiMock.get.mock.calls.filter(([url]) => url.includes("/display/abstimmung"))).toHaveLength(0);
  await renderAt("/display/event/winterabend/abstimmung?key=falsch");
  expect((await screen.findAllByTestId("tv-key-refused")).length).toBeGreaterThan(0);
});

test("lange Antworten stehen ganz da und brechen um, ab sieben Antworten eine Stufe kleiner", async () => {
  const long = "Der unglaubliche Rettungssprung in der letzten Sekunde der Verlängerung";
  const many = Array.from({ length: 7 }, (_, index) => ({ code: `o${index}`, label: index ? `Antwort ${index}` : long, count: index }));
  serve(() => ({ data: { ...board(), poll: { ...board().poll, result: { counts: many, valid: 21, outcome: "winner", winner: "o6" } } } }));
  await renderAt("/display/event/winterabend/abstimmung?key=geheim");
  const label = await screen.findByTestId("tv-vote-label-o0");
  expect(label).toHaveTextContent(long);
  expect(label.className).toContain("tls-wrap");
  expect(label.className).toContain("tv-t-info");
  expect(screen.getByTestId("tv-vote-list").className).toContain("tv-vote__list--many");
});
