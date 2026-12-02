import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";

const apiMock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/lib/api", async (original) => ({ ...(await original()), api: apiMock }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

import { StaffelRestoreSheet } from "./StaffelRestoreSheet";

const STAFFEL = { id: "t1", status: "cancelled", league_context: { season_id: "s1", staffel: "A" } };
const PLAN = {
  tournament_id: "t1", name: "Staffel A", season_id: "s1", cancelled: true, restored: false, resume: false, can_restore: true, problems: [],
  kind: "team", status: "live", guessed: false, cancel_reason: "Zu wenige Teams", cancelled_at: "2026-11-02T10:00:00+00:00",
  registrations: 4, removed: 0, people: 12, matches: { fixed: 6, open: 5 },
  hints: ["Spielwochen und Termine sind die von vorher – prüf im Reiter „Spielplan“, ob du offene Spiele verschieben musst."],
};

beforeEach(() => vi.clearAllMocks());

test("Staffel: Absage zurücknehmen (#2766) - Vorschau mit Stand, Spielen, Hinweisen und Pflichtgrund", async () => {
  apiMock.get.mockResolvedValue({ data: PLAN });
  apiMock.post.mockResolvedValue({ data: { ok: true, already: false, status: "live", notified: 12, hints: [] } });
  const onDone = vi.fn();
  render(<StaffelRestoreSheet tournament={STAFFEL} name="Liga 1 · Staffel A" onClose={() => {}} onDone={onDone} />);

  expect(await screen.findByTestId("staffel-restore-plan")).toBeInTheDocument();
  expect(apiMock.get).toHaveBeenCalledWith("/admin/leagues/staffeln/t1/restore-plan");
  expect(screen.getByTestId("staffel-restore-status")).toHaveTextContent("„Spielbetrieb“ wie vor der Absage");
  expect(screen.getByTestId("staffel-restore-matches")).toHaveTextContent("6 Spiele und Ergebnisse bleiben");
  expect(screen.getByTestId("staffel-restore-registrations")).toHaveTextContent("4 Co-Teams sind wieder dabei");
  expect(screen.getByTestId("staffel-restore-people")).toHaveTextContent("12 Personen bekommen genau eine Nachricht");
  expect(screen.getByTestId("staffel-restore-hints")).toHaveTextContent("Spielwochen und Termine");
  const confirm = screen.getByTestId("staffel-restore-confirm");
  expect(confirm).toBeDisabled();

  fireEvent.change(screen.getByTestId("staffel-restore-reason"), { target: { value: "Zwei Teams sind nachgekommen" } });
  expect(confirm).toBeEnabled();
  fireEvent.click(confirm);

  await waitFor(() => expect(onDone).toHaveBeenCalledWith(expect.objectContaining({ status: "live" })));
  expect(apiMock.post).toHaveBeenCalledWith("/admin/leagues/staffeln/t1/restore", { reason: "Zwei Teams sind nachgekommen" });
});

test("Season abgesagt: kein Knopf, der Text sagt, dass zuerst die Season zurückkommt", async () => {
  const text = "Die Season ist abgesagt – nimm zuerst auf der Season-Seite die Absage der Season zurück. Danach holst du diese Staffel hier einzeln zurück.";
  apiMock.get.mockResolvedValue({ data: { ...PLAN, can_restore: false, problems: [text] } });
  render(<StaffelRestoreSheet tournament={STAFFEL} name="Staffel A" onClose={() => {}} />);

  expect(await screen.findByTestId("staffel-restore-blocked")).toHaveTextContent("Zurücknehmen geht nicht");
  expect(screen.getByTestId("staffel-restore-blocked")).toHaveTextContent("zuerst auf der Season-Seite");
  expect(screen.queryByTestId("staffel-restore-confirm")).toBeNull();
});

test("Altdaten ohne festgehaltenen Stand: die Vorschau sagt es", async () => {
  apiMock.get.mockResolvedValue({ data: { ...PLAN, status: "draft", guessed: true, matches: { fixed: 0, open: 0 },
    hints: ["Der Stand von vor der Absage ist nicht festgehalten – die Staffel kommt als „Vor dem Start“ zurück. Prüf sie danach."] } });
  render(<StaffelRestoreSheet tournament={STAFFEL} name="Staffel A" onClose={() => {}} />);

  expect(await screen.findByTestId("staffel-restore-status")).toHaveTextContent("nicht festgehalten");
  expect(screen.getByTestId("staffel-restore-matches")).toHaveTextContent("Vorschau des Spielplans");
  expect(screen.getByTestId("staffel-restore-hints")).toHaveTextContent("nicht festgehalten");
});

test("Abgebrochenes Zurücknehmen: „Zurücknehmen fortsetzen“ ohne Stand-Zeilen", async () => {
  apiMock.get.mockResolvedValue({ data: { ...PLAN, cancelled: false, resume: true, status: "live",
    hints: ["Ein früheres Zurücknehmen ist nicht ganz durchgelaufen – …"] } });
  render(<StaffelRestoreSheet tournament={{ ...STAFFEL, status: "live" }} name="Staffel A" onClose={() => {}} />);

  expect(await screen.findByTestId("staffel-restore-plan")).toBeInTheDocument();
  expect(screen.getByTestId("staffel-restore-confirm")).toHaveTextContent("Zurücknehmen fortsetzen");
  expect(screen.queryByTestId("staffel-restore-status")).toBeNull();
  expect(screen.getByTestId("staffel-restore-people")).toBeInTheDocument();
});
