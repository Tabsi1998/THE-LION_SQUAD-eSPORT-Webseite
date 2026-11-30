import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { EventPartOf, EventSubEvents } from "./EventSubEvents";
import { formatWhen } from "@/lib/datetime";

// Unter-Events (#2663): Der Kasten „Dazu gehört“ zeigt, was der Server schickt - Titel, Zeit, Ort, Schild und Link; ohne
// Unter-Events gibt es nichts. Der Rückverweis „Teil von …“ steht nur mit einem Haupt-Event.

const LAN = {
  id: "ev-lan", slug: "aussteller-lan", name: "Aussteller-LAN nach der Messe mit einem sehr langen Namen, der umbrechen muss",
  visibility: "members", status: "scheduled", start_date: "2030-04-12T16:00:00+00:00", location: "Hallenkeller", city: "Innsbruck",
};

function renderIn(node) {
  return render(<MemoryRouter>{node}</MemoryRouter>);
}

describe("EventSubEvents", () => {
  it("zeigt nichts ohne Unter-Events", () => {
    const { container } = renderIn(<EventSubEvents items={undefined} />);
    expect(container).toBeEmptyDOMElement();
    renderIn(<EventSubEvents items={[]} />);
    expect(screen.queryByTestId("event-sub-events")).toBeNull();
  });

  it("zeigt Titel, Zeit, Ort, Schild und Link", () => {
    renderIn(<EventSubEvents items={[LAN, { id: "ev-runde", slug: "runde", name: "Vorstandsrunde", visibility: "internal" }]} />);
    const box = screen.getByTestId("event-sub-events");
    expect(within(box).getByRole("heading", { name: "Dazu gehört" })).toBeInTheDocument();
    const row = screen.getByTestId("event-sub-event-aussteller-lan");
    expect(row).toHaveTextContent(LAN.name);
    expect(row).toHaveTextContent("Nur Vereinsmitglieder");
    expect(row).toHaveTextContent("Hallenkeller, Innsbruck");
    // Die Ortszeit aus dem Zeitpunkt gerechnet - gleich in Wien und in UTC (CI).
    expect(row).toHaveTextContent(formatWhen(new Date(LAN.start_date)));
    expect(within(row).getByRole("link")).toHaveAttribute("href", "/events/aussteller-lan");
    expect(screen.getByTestId("event-sub-event-runde")).toHaveTextContent("Nur intern");
  });

  it("öffentliche Unter-Events tragen kein Schild", () => {
    renderIn(<EventSubEvents items={[{ ...LAN, visibility: "public" }]} />);
    expect(screen.queryByTestId("event-sub-event-visibility")).toBeNull();
  });

  it("nimmt den Speziallink nur mit, wenn das Unter-Event über ihn sichtbar ist", () => {
    renderIn(<EventSubEvents items={[{ ...LAN, access_link: { id: "l1" } }, { id: "ev-b", slug: "b", name: "B", visibility: "members" }]} accessToken="tok en" />);
    expect(within(screen.getByTestId("event-sub-event-aussteller-lan")).getByRole("link")).toHaveAttribute("href", "/events/aussteller-lan?access=tok%20en");
    expect(within(screen.getByTestId("event-sub-event-b")).getByRole("link")).toHaveAttribute("href", "/events/b");
  });
});

describe("EventPartOf", () => {
  it("verweist auf das Haupt-Event", () => {
    renderIn(<EventPartOf parent={{ id: "ev-messe", slug: "fruehjahrsmesse-2027", name: "Tiroler Frühjahrsmesse 2027" }} />);
    expect(screen.getByTestId("event-part-of")).toHaveTextContent("Teil von Tiroler Frühjahrsmesse 2027");
    expect(screen.getByTestId("event-part-of-link")).toHaveAttribute("href", "/events/fruehjahrsmesse-2027");
  });

  it("steht ohne Haupt-Event nicht da", () => {
    const { container } = renderIn(<EventPartOf parent={null} />);
    expect(container).toBeEmptyDOMElement();
  });
});
