import { describe, expect, test } from "vitest";
import { asInstant } from "@/lib/vienna";
import { toForm, toPayload } from "./seasonForm";

// Hin und zurück (#1568, Nachprüfung): Der Server speichert jeden Zeitpunkt als UTC mit Zone (date_text.to_utc_iso). Der
// Tag im Formular muss danach derselbe sein - auch nach mehrmaligem Speichern, im Sommer wie im Winter, in jeder Zone.
const stored = (sent) => (sent ? asInstant(sent).toISOString().replace(".000Z", "+00:00") : null);

function saveAndReload(form) {
  const payload = toPayload(form);
  return toForm({ ...payload, start_date: stored(payload.start_date), end_date: stored(payload.end_date) });
}

describe.each([
  ["Sommer", "2026-07-04", "2026-08-31"],
  ["Winter", "2026-01-01", "2026-12-31"],
])("Wertung im %s", (_season, start, end) => {
  test("Start und Ende bleiben nach dem Speichern dieselben Tage - auch beim dritten Mal", () => {
    let form = toForm({ name: "Wertung" });
    form = { ...form, start_date: start, end_date: end };
    for (let round = 0; round < 3; round += 1) {
      form = saveAndReload(form);
      expect(form.start_date).toBe(start);
      expect(form.end_date).toBe(end);
    }
  });
});

test("ältere Werte ohne Zone und reine Tage zeigen ihren Tag", () => {
  expect(toForm({ start_date: "2026-07-04T00:00:00", end_date: "2026-12-31T23:59:59" })).toMatchObject({ start_date: "2026-07-04", end_date: "2026-12-31" });
  expect(toForm({ start_date: "2026-07-04" }).start_date).toBe("2026-07-04");
  expect(toForm({}).start_date).toBe("");
});
