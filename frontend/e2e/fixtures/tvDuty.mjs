// Testdaten für den TV „Wer ist gerade wo“ (#2635, Stufe 4): so, wie GET /api/events/{event}/display/dienst antwortet.
// Namen sind erfunden. `worst`: sechs Bereiche mit langen Namen, langen Orten und vollen Listen (break-ui).

const person = (name, field, clock) => ({ name, [field]: clock });

export function dutyBoard({ worst = false, areas: count = 3 } = {}) {
  const base = [
    { id: "a-bar", name: "Bar", color: "#4FD1C5", place: "Foyer links", location: "Stadthalle", contact_name: "Dora Kontakt",
      now: [person("Anna Beispiel", "end", "16:00"), person("Ben Muster", "end", "16:00")], breaks: [person("Cleo Probe", "end", "14:30")],
      next: [person("Emil Neu", "start", "16:00")] },
    { id: "a-kassa", name: "Kassa", color: "#F6AD55", place: "", location: null, contact_name: null, now: [], breaks: [],
      next: [person("Fritz Später", "start", "15:00")] },
    { id: "a-auf", name: "Aufbau", color: null, place: "", location: null, contact_name: null, now: [], breaks: [], next: [] },
  ];
  const long = "Maximilian-Alexander von Hohenzollern-Sigmaringen";
  const wide = "WWWWWWWWWWWWW_MMMMMMMMMMMMMM.WWWWWWWWWWW";
  const many = (field, clock) => [long, wide, "Aleksandra Wiśniewska-Kowalczyk", "Lena 🏎️💨", "Jo", "Ö", "Fahrer 7"].map((name) => person(name, field, clock));
  const areas = worst
    ? Array.from({ length: count }, (_, index) => ({
      id: `a-${index}`, name: index % 2 ? "Turnierleitung Bühne und Streaming-Technik" : `Einlass ${index + 1}`, color: "#9F7AEA",
      place: "Haupteingang Nord neben der Garderobe im Erdgeschoss", location: "Messezentrum Wels Halle 20",
      contact_name: long, now: many("end", "16:00"), breaks: many("end", "14:30").slice(0, 2), next: many("start", "16:00"),
    }))
    : base.slice(0, count);
  return {
    event: { id: "e-1", name: worst ? "Gamers Heaven 2026 · Frühjahrsmesse mit LAN und Turnieren" : "Herbstfest", slug: "herbstfest" },
    cancelled: false, now: "2026-12-12T13:10:00+00:00", areas,
    next_change_at: "2026-12-12T13:30:00+00:00", next_start_at: "2026-12-12T14:00:00+00:00",
  };
}
