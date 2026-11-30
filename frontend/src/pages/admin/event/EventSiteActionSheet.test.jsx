import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";

const apiMock = { post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (err, fallback) => err?.response?.data?.detail || fallback }));

const { EventSiteActionSheet } = await import("./EventSiteActionSheet");
const { EventLocationsSection } = await import("@/components/tls/EventLocationsSection");

// Absagen mit Vorschau (#2636): erst der Grund, dann was sich ändert und der Text, den die Leitung anpassen kann.

const SITE = { key: "rodeln", label: "Rodeln", plans: [] };
const PLAN = { key: "plan-c", label: "Plan C", name: "Kühtai" };
const PREVIEW = {
  preview: true, message: "Rodeln fällt aus: zu wenig Schnee. Wir starten am Do 31. Dez · 19:00 – Silvesterparty.", must_notify: true, can_notify: true,
  recipients: 3, voters: 0, dropped: true, reopened: false, site: "Rodeln", round: 4,
  changes: { time_changed: true, start_before: "2030-12-31T13:00:00Z", start_after: "2030-12-31T18:00:00Z", place_changed: true, where_after: "Silvesterparty" },
};

beforeEach(() => vi.clearAllMocks());

test("Plan absagen: Grund, Vorschau mit Pflicht-Nachricht, eigener Text geht mit", async () => {
  apiMock.post.mockImplementation(async (_url, body) => ({ data: body.dry_run ? PREVIEW : { changed: true, dropped: true, notice: { notified: 3 } } }));
  const done = vi.fn();
  render(<EventSiteActionSheet eventId="ev-1" action="cancel_plan" site={SITE} plan={PLAN} onClose={() => {}} onDone={done} />);
  fireEvent.click(screen.getByTestId("event-site-action-confirm"));
  expect(await screen.findByTestId("event-site-action-problem")).toHaveTextContent("Grund");
  fireEvent.change(screen.getByTestId("event-site-action-reason"), { target: { value: "zu wenig Schnee" } });
  fireEvent.click(screen.getByTestId("event-site-action-confirm"));
  await screen.findByTestId("event-site-action-preview");
  expect(apiMock.post).toHaveBeenCalledWith("/admin/events/ev-1/sites/action", { action: "cancel_plan", location_key: "rodeln", plan_key: "plan-c", reason: "zu wenig Schnee", dry_run: true });
  expect(screen.getByTestId("event-site-action-changes")).toHaveTextContent("Rodeln fällt weg.");
  expect(screen.getByTestId("event-site-action-must")).toHaveTextContent("die 3 Angemeldeten");
  expect(screen.getByTestId("event-site-action-message")).toHaveValue(PREVIEW.message);
  expect(screen.queryByTestId("event-site-action-notify")).toBeNull();
  fireEvent.change(screen.getByTestId("event-site-action-message"), { target: { value: "Rodeln fällt aus, wir starten um 19 Uhr im Vereinsheim." } });
  expect(screen.getByTestId("event-site-action-confirm")).toHaveTextContent("Plan absagen und informieren");
  fireEvent.click(screen.getByTestId("event-site-action-confirm"));
  await waitFor(() => expect(done).toHaveBeenCalled());
  expect(apiMock.post).toHaveBeenLastCalledWith("/admin/events/ev-1/sites/action", {
    action: "cancel_plan", location_key: "rodeln", plan_key: "plan-c", reason: "zu wenig Schnee",
    message: "Rodeln fällt aus, wir starten um 19 Uhr im Vereinsheim.", notify: true, expected_round: 4,
  });
});

test("Festlegen ohne neue Zeit: die Nachricht ist eine Frage", async () => {
  apiMock.post.mockResolvedValue({ data: { ...PREVIEW, must_notify: false, dropped: false, changes: { time_changed: false }, message: "Rodeln: Plan C (Kühtai) gilt." } });
  render(<EventSiteActionSheet eventId="ev-1" action="choose_plan" site={SITE} plan={PLAN} onClose={() => {}} onDone={() => {}} />);
  const notify = await screen.findByTestId("event-site-action-notify");
  expect(screen.queryByTestId("event-site-action-message")).toBeNull();
  fireEvent.click(notify);
  expect(screen.getByTestId("event-site-action-message")).toHaveValue("Rodeln: Plan C (Kühtai) gilt.");
});

test("Vorschau: nur zu diesem Standort, Hinweis, Mindestanzahl sperrt, Grund danach änderbar (Review #2636)", async () => {
  apiMock.post.mockResolvedValue({ data: { ...PREVIEW, only_here: 2, hint: "Danach ist bei „Rodeln“ noch kein Plan festgelegt.",
    minimum_problem: "Die Frist der Mindestanzahl läge dann nicht mindestens eine Stunde vor dem neuen Beginn." } });
  render(<EventSiteActionSheet eventId="ev-1" action="cancel_site" site={SITE} onClose={() => {}} onDone={() => {}} />);
  fireEvent.change(screen.getByTestId("event-site-action-reason"), { target: { value: "Sturm" } });
  fireEvent.click(screen.getByTestId("event-site-action-confirm"));
  expect(await screen.findByTestId("event-site-action-only-here")).toHaveTextContent("2 Personen kommen nur zu diesem Standort");
  expect(screen.getByTestId("event-site-action-hint")).toHaveTextContent("noch kein Plan festgelegt");
  expect(screen.getByTestId("event-site-action-minimum")).toHaveTextContent("Frist der Mindestanzahl");
  expect(screen.getByTestId("event-site-action-confirm")).toBeDisabled();
  fireEvent.click(screen.getByTestId("event-site-action-edit-reason"));
  expect(screen.getByTestId("event-site-action-reason")).toBeEnabled();
  expect(screen.queryByTestId("event-site-action-preview")).toBeNull();
});

test("Fix oder Pläne: Pfeiltasten wechseln wie in einer Radiogruppe", async () => {
  const confirmDrop = vi.fn(async () => true);
  render(<Harness onAction={vi.fn()} confirmDrop={confirmDrop} />);
  const plans = screen.getByTestId("event-location-0-with-plans");
  expect(plans).toHaveAttribute("aria-checked", "true");
  expect(plans).toHaveAttribute("tabindex", "0");
  expect(screen.getByTestId("event-location-0-fixed")).toHaveAttribute("tabindex", "-1");
  fireEvent.keyDown(plans, { key: "ArrowLeft" });
  await waitFor(() => expect(screen.getByTestId("event-location-0-fixed")).toHaveAttribute("aria-checked", "true"));
  await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("event-location-0-fixed")));
  expect(confirmDrop).toHaveBeenCalledTimes(1);
  fireEvent.keyDown(screen.getByTestId("event-location-0-fixed"), { key: "ArrowRight" });
  await waitFor(() => expect(screen.getByTestId("event-location-0-with-plans")).toHaveAttribute("aria-checked", "true"));
});

test("„Fix“ verwirft Pläne mit Inhalt erst nach Rückfrage – „Pläne behalten“ lässt sie stehen (Klick und Pfeiltaste)", async () => {
  const confirmDrop = vi.fn(async () => false);
  render(<Harness onAction={vi.fn()} confirmDrop={confirmDrop} />);
  fireEvent.click(screen.getByTestId("event-location-0-fixed"));
  await waitFor(() => expect(confirmDrop).toHaveBeenCalledTimes(1));
  expect(screen.getByTestId("event-location-0-with-plans")).toHaveAttribute("aria-checked", "true");
  fireEvent.keyDown(screen.getByTestId("event-location-0-with-plans"), { key: "ArrowLeft" });
  await waitFor(() => expect(confirmDrop).toHaveBeenCalledTimes(2));
  expect(screen.getByTestId("event-location-0-plans")).toBeInTheDocument();
  // Leere Pläne (nur frisch umgeschaltet) gehen ohne Rückfrage.
  confirmDrop.mockClear();
  render(<Harness onAction={vi.fn()} confirmDrop={confirmDrop} empty />);
  const empty = screen.getAllByTestId("event-location-0-fixed")[1];
  fireEvent.click(empty);
  await waitFor(() => expect(screen.getAllByTestId("event-location-0-fixed")[1]).toHaveAttribute("aria-checked", "true"));
  expect(confirmDrop).not.toHaveBeenCalled();
});

function Harness({ onAction, blocked = "", confirmDrop = null, empty = false }) {
  const blank = { key: "", name: "", address: "", postal_code: "", city: "", country: "Österreich", note: "", start_date: "", end_date: "", door_time: "" };
  const [value, setValue] = useState([{ key: "rodeln", name: "Rodeln", address: "", postal_code: "", city: "", country: "", start_date: "", end_date: "", door_time: "", max_participants: "", note: "",
    plans: [{ key: "plan-a", name: "Hochegg", address: "", postal_code: "", city: "Telfs", country: "", note: "", start_date: "", end_date: "", door_time: "" },
      { key: "plan-b", name: "Gaisalm", address: "", postal_code: "", city: "Telfs", country: "", note: "", start_date: "", end_date: "", door_time: "" }] }]);
  if (empty) return <EmptyHarness blank={blank} confirmDrop={confirmDrop} onAction={onAction} />;
  const sites = [{ key: "rodeln", label: "Rodeln", cancelled: false, has_plans: true, attendance: { people: 8, waitlist: 0 },
    plans: [{ key: "plan-a", label: "Plan A", current: true }, { key: "plan-b", label: "Plan B", cancelled: true, cancel_reason: "Lift zu" }] }];
  return <EventLocationsSection value={value} onChange={setValue} sites={sites} onAction={onAction} actionsBlocked={blocked} confirmDropPlans={confirmDrop} />;
}

function EmptyHarness({ blank, confirmDrop, onAction }) {
  const [value, setValue] = useState([{ key: "neu", name: "", address: "", postal_code: "", city: "", country: "", start_date: "", end_date: "", door_time: "",
    max_participants: "", note: "", plans: [blank, blank] }]);
  return <EventLocationsSection value={value} onChange={setValue} onAction={onAction} confirmDropPlans={confirmDrop} />;
}

test("Standortliste: Zustand, Zählung und Knöpfe je Plan", () => {
  const onAction = vi.fn();
  render(<Harness onAction={onAction} />);
  expect(screen.getByTestId("event-location-0-attendance")).toHaveTextContent("8 Personen");
  expect(screen.getByTestId("event-location-0-plan-1-state")).toHaveTextContent("Abgesagt");
  expect(screen.getByTestId("event-location-0-plan-1-reason")).toHaveTextContent("Lift zu");
  fireEvent.click(screen.getByTestId("event-location-0-plan-0-cancel"));
  expect(onAction).toHaveBeenCalledWith("cancel_plan", expect.objectContaining({ key: "rodeln" }), expect.objectContaining({ key: "plan-a" }));
  fireEvent.click(screen.getByTestId("event-location-0-plan-1-reopen"));
  expect(onAction).toHaveBeenLastCalledWith("reopen_plan", expect.objectContaining({ key: "rodeln" }), expect.objectContaining({ key: "plan-b" }));
  fireEvent.click(screen.getByTestId("event-location-0-cancel"));
  expect(onAction).toHaveBeenLastCalledWith("cancel_site", expect.objectContaining({ key: "rodeln" }));
});

test("ungespeicherte Änderungen: erst speichern", () => {
  render(<Harness onAction={vi.fn()} blocked="Erst speichern, dann absagen oder festlegen." />);
  expect(screen.getByTestId("event-sites-save-first")).toBeInTheDocument();
  expect(screen.queryByTestId("event-location-0-plan-0-cancel")).toBeNull();
  expect(screen.getByTestId("event-location-0-cancel")).toBeDisabled();
});
