import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";

const apiMock = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/lib/api", async (original) => ({ ...(await original()), api: apiMock }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

import { SeasonRestoreSheet } from "./SeasonRestoreSheet";

const SEASON = { id: "s2", name: "Season 2", status: "cancelled" };
const PLAN = {
  season_id: "s2", cancelled: true, restored: false, can_restore: true, problems: [], kind: "team", status: "draft",
  staffeln: [{ id: "t1", name: "Staffel A", status: "registration_open", guessed: false }],
  applications: 2, applications_by_status: { submitted: 1, in_review: 0, waitlist: 0, accepted: 1 }, kept_rejected: 0,
  registrations: 1, people: 4, teams: 2, predecessor: null, dates: "Neue Termine folgen.", dates_set: false,
  hints: ["Probe-Liga Season 1 hat inzwischen eine andere Folge-Season (Season 3)."],
};

beforeEach(() => vi.clearAllMocks());

test("Absage zurücknehmen (#2745): Vorschau mit Staffeln, Hinweisen und Pflichtgrund", async () => {
  apiMock.get.mockResolvedValue({ data: PLAN });
  apiMock.post.mockResolvedValue({ data: { ok: true, already: false, hints: PLAN.hints } });
  const onDone = vi.fn();
  render(<SeasonRestoreSheet season={SEASON} onClose={() => {}} onDone={onDone} />);

  expect(await screen.findByTestId("season-restore-plan")).toBeInTheDocument();
  expect(apiMock.get).toHaveBeenCalledWith("/admin/leagues/seasons/s2/restore-plan");
  expect(screen.getByTestId("season-restore-season")).toHaveTextContent("„Entwurf“");
  expect(screen.getByTestId("season-restore-staffel-t1")).toHaveTextContent("Staffel A");
  expect(screen.getByTestId("season-restore-staffel-t1")).toHaveTextContent("Anmeldung offen");
  expect(screen.getByTestId("season-restore-hints")).toHaveTextContent("Season 3");
  const confirm = screen.getByTestId("season-restore-confirm");
  expect(confirm).toBeDisabled();

  fireEvent.change(screen.getByTestId("season-restore-reason"), { target: { value: "Neuer Anlauf im Jänner" } });
  expect(confirm).toBeEnabled();
  fireEvent.click(confirm);

  await waitFor(() => expect(onDone).toHaveBeenCalledWith(expect.objectContaining({ hints: PLAN.hints })));
  expect(apiMock.post).toHaveBeenCalledWith("/admin/leagues/seasons/s2/restore", { reason: "Neuer Anlauf im Jänner" });
});

test("Nicht abgesagt: kein Knopf, der Grund steht da", async () => {
  apiMock.get.mockResolvedValue({ data: { ...PLAN, cancelled: false, restored: true, can_restore: false,
    problems: ["Diese Season ist nicht abgesagt – es gibt keine Absage zurückzunehmen."] } });
  render(<SeasonRestoreSheet season={SEASON} onClose={() => {}} />);

  expect(await screen.findByTestId("season-restore-blocked")).toHaveTextContent("Schon zurückgenommen");
  expect(screen.getByTestId("season-restore-blocked")).toHaveTextContent("nicht abgesagt");
  expect(screen.queryByTestId("season-restore-confirm")).toBeNull();
});

test("Abgebrochenes Zurücknehmen (Review #2745): das Blatt bietet „Zurücknehmen fortsetzen“ an", async () => {
  apiMock.get.mockResolvedValue({ data: { ...PLAN, cancelled: false, resume: true,
    hints: ["Ein früheres Zurücknehmen ist nicht ganz durchgelaufen – …"] } });
  render(<SeasonRestoreSheet season={{ ...SEASON, status: "draft" }} onClose={() => {}} />);

  expect(await screen.findByTestId("season-restore-plan")).toBeInTheDocument();
  expect(screen.getByTestId("season-restore-confirm")).toHaveTextContent("Zurücknehmen fortsetzen");
  expect(screen.getByTestId("season-restore-season")).toHaveTextContent("jetzt kommt der Rest");
  expect(screen.getByTestId("season-restore-hints")).toHaveTextContent("nicht ganz durchgelaufen");
});
