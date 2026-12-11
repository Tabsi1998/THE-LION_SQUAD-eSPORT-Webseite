import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { ParticipantAddForm } from "./ParticipantAddForm";
import { collectsOnsite } from "@/lib/onsiteFees";

vi.mock("@/components/tls/PersonPicker", () => ({ PersonPicker: () => <div data-testid="participant-add-user" /> }));

const form = { team_id: "", display_name: "", ingame_name: "", discord: "", status: "approved", seed: "", replace_registration_id: "", collect_fee_onsite: true };
const onsite = { id: "t1", team_mode: "solo", billing: { enabled: true, payment_mode: "onsite", positions: [{ key: "a", amount_cents: 1500 }] } };

function show(tournament, person = null) {
  return render(<ParticipantAddForm form={form} tournament={tournament} person={person} onPerson={() => {}} teams={[]} noShowRegistrations={[]} onChange={() => {}} onSubmit={() => {}} />);
}

describe("Teilnehmer hinzufügen: Startgeld vor Ort (#2903)", () => {
  it("bietet für eine Person mit Konto an, das Startgeld vor Ort zu kassieren", () => {
    show(onsite, { id: "u1", display_name: "Nina" });
    expect(screen.getByTestId("participant-add-fee-onsite")).toBeChecked();
    expect(screen.queryByTestId("participant-add-fee-none")).toBeNull();
  });

  it("sagt bei einem manuellen Gast, dass kein Startgeld geführt wird", () => {
    show(onsite);
    expect(screen.queryByTestId("participant-add-fee-onsite")).toBeNull();
    expect(screen.getByTestId("participant-add-fee-none")).toHaveTextContent("kein Startgeld");
  });

  it("zeigt bei Rechnung vorab nichts davon", () => {
    show({ ...onsite, billing: { ...onsite.billing, payment_mode: "invoice" } }, { id: "u1" });
    expect(screen.queryByTestId("participant-add-fee")).toBeNull();
    expect(screen.queryByTestId("participant-add-fee-none")).toBeNull();
  });

  it("kassiert nur, wenn das Turnier vor Ort kassiert", () => {
    const paid = { enabled: true, positions: [{ key: "a", amount_cents: 1500 }] };
    expect(collectsOnsite({ billing: { ...paid, payment_mode: "onsite" } })).toBe(true);
    expect(collectsOnsite({ billing: { ...paid, payment_mode: "choice" } })).toBe(true);
    expect(collectsOnsite({ billing: { ...paid, payment_mode: "invoice" } })).toBe(false);
    expect(collectsOnsite({ billing: { enabled: true, positions: [], payment_mode: "onsite" } })).toBe(false);
    expect(collectsOnsite({ event_id: "e1", billing: { ...paid, payment_mode: "onsite", included_in_event: true } })).toBe(false);
    expect(collectsOnsite(null)).toBe(false);
  });
});
