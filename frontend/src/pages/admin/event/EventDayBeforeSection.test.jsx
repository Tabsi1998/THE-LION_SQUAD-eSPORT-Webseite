import { dayBeforeToForm, formToDayBefore } from "./EventDayBeforeSection";

// Erinnerung am Tag vorher (#1676): Maske und Server sprechen dieselbe Form; leere Packlisten fallen weg.
test("aus der gespeicherten Einstellung wird die Maske und wieder zurück", () => {
  const saved = { enabled: true, message: "Bis morgen!", arrival: "Parken im Hof", packing: [{ game_id: "g1", items: ["Controller", "Headset"] }] };
  const form = dayBeforeToForm(saved);
  expect(form.packing[0].items_text).toBe("Controller\nHeadset");
  expect(formToDayBefore(form)).toEqual(saved);
});

test("leere Zeilen und Spiele ohne Zeilen fallen weg, ganz leer heißt null", () => {
  const form = { enabled: true, message: " ", arrival: "", packing: [{ game_id: "g1", items_text: "Lenkrad\n\n " }, { game_id: "", items_text: "x" }, { game_id: "g2", items_text: "" }] };
  expect(formToDayBefore(form)).toEqual({ enabled: true, message: "", arrival: "", packing: [{ game_id: "g1", items: ["Lenkrad"] }] });
  expect(formToDayBefore(dayBeforeToForm(null))).toBeNull();
});
