import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { EventSites } from "./EventSites";
import { EventSiteChoice } from "./EventSiteChoice";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

vi.mock("@/lib/api", () => ({ api: { put: vi.fn() }, formatApiError: (detail) => detail || "" }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

// Der Ablauf auf der Event-Seite (#2636): Zeit, Ort, Plan - abgesagt durchgestrichen mit Grund, die Abstimmung beim Standort.

const PLAN = (key, label, name, extra = {}) => ({ key, label, name, address_line: "", current: false, cancelled: false, ...extra });
const EVENT = {
  id: "ev-1",
  own_registration: { skipped_locations: ["rodeln"] },
  polls: [{ id: "p1", question: "Wo rodeln wir?", location_key: "rodeln", status: "open", max_choices: 1, options: [{ code: "plan-a", label: "Plan A" }],
    cancelled_options: [{ code: "plan-b", label: "Plan B", reason: "Lift zu" }], rights: [], can_vote: false, reason: "location_skipped",
    reason_text: "Zu diesem Standort kommst du laut deiner Anmeldung nicht.", result: null, result_hidden: false, closes_at: null }],
  locations: [
    { key: "rodeln", label: "Rodeln", name: "Rodeln", start_date: "2030-12-31T13:00:00Z", end_date: "2030-12-31T16:00:00Z", has_plans: true, cancelled: false,
      decided: false, current_plan: "plan-a", place_name: "Rodelbahn Hochegg", address_line: "Hocheggweg 1, 6410 Telfs", poll_id: "p1",
      plans: [PLAN("plan-a", "Plan A", "Rodelbahn Hochegg", { current: true }), PLAN("plan-b", "Plan B", "Gaisalm", { cancelled: true, cancel_reason: "Lift zu" })] },
    { key: "party", label: "Silvesterparty", name: "Silvesterparty", start_date: "2030-12-31T18:00:00Z", end_date: "2031-01-01T01:00:00Z", has_plans: false,
      cancelled: false, place_name: "Silvesterparty", address_line: "Dorfstraße 1, 6410 Telfs", plans: [] },
  ],
};

test("Standorte als Ablauf: offener Plan, abgesagter Plan, Abstimmung beim Standort", () => {
  render(<MemoryRouter><EventSites event={EVENT} /></MemoryRouter>);
  const rodeln = screen.getByTestId("event-site-rodeln");
  expect(within(rodeln).getByTestId("event-site-rodeln-state")).toHaveTextContent("Plan A · noch offen");
  expect(within(rodeln).getByTestId("event-site-rodeln-time")).toHaveTextContent("14:00 – 17:00");
  expect(within(rodeln).getByTestId("event-site-rodeln-plan-plan-a")).toHaveAttribute("data-current", "1");
  expect(within(rodeln).getByTestId("event-site-rodeln-plan-plan-b")).toHaveTextContent("Lift zu");
  expect(within(rodeln).getByTestId("event-poll-p1")).toBeInTheDocument();
  expect(within(rodeln).getByTestId("event-poll-p1-cancelled")).toHaveTextContent("Plan B – abgesagt: Lift zu");
  expect(within(rodeln).getByTestId("event-site-rodeln-skipped")).toBeInTheDocument();
  expect(within(screen.getByTestId("event-site-party")).queryByTestId("event-site-party-state")).toBeNull();
});

test("abgesagter Standort: durchgestrichen mit Grund, keine Abstimmung", () => {
  const event = { ...EVENT, locations: [{ ...EVENT.locations[0], cancelled: true, cancel_reason: "Alle Pläne abgesagt: zu wenig Schnee" }, EVENT.locations[1]] };
  render(<MemoryRouter><EventSites event={event} /></MemoryRouter>);
  const rodeln = screen.getByTestId("event-site-rodeln");
  expect(rodeln).toHaveAttribute("data-cancelled", "1");
  expect(within(rodeln).getByTestId("event-site-rodeln-reason")).toHaveTextContent("Fällt aus: zu wenig Schnee");
  expect(within(rodeln).queryByTestId("event-poll-p1")).toBeNull();
});

function Choice() {
  const [skipped, setSkipped] = useState([]);
  return <><EventSiteChoice event={EVENT} skipped={skipped} onChange={setSkipped} /><output data-testid="out">{skipped.join(",")}</output></>;
}

test("„komme nur zu …“: abwählen geht, der letzte Standort bleibt", async () => {
  const user = userEvent.setup();
  render(<Choice />);
  await user.click(screen.getByTestId("event-site-choice-rodeln"));
  expect(screen.getByTestId("out")).toHaveTextContent("rodeln");
  expect(screen.getByTestId("event-site-choice-party")).toBeDisabled();
  await user.click(screen.getByTestId("event-site-choice-rodeln"));
  expect(screen.getByTestId("out")).toHaveTextContent("");
});

test("ein Standort: keine Auswahl", () => {
  const { container } = render(<EventSiteChoice event={{ locations: [EVENT.locations[1]] }} skipped={[]} onChange={() => {}} />);
  expect(container).toBeEmptyDOMElement();
});
