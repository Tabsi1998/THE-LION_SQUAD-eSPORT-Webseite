import { describe, expect, test } from "vitest";
import { asInstant } from "@/lib/vienna";
import { albumForm, albumPayload } from "./albumForm";

// Hin und zurück (#1568, Nachprüfung): Der Server speichert „Aufgenommen am“ als UTC mit Zone (date_text.to_utc_iso). Der
// Tag im Formular muss danach derselbe sein - auch nach mehrmaligem Speichern, im Sommer wie im Winter, in jeder Zone.
const stored = (sent) => (sent ? asInstant(sent).toISOString().replace(".000Z", "+00:00") : null);

describe.each([["Sommer", "2026-07-04"], ["Winter", "2026-01-01"]])("Album im %s", (_season, day) => {
  test("„Aufgenommen am“ bleibt nach dem Speichern derselbe Tag - auch beim dritten Mal", () => {
    let form = { ...albumForm({ title: "Turniertag" }), taken_at: day };
    for (let round = 0; round < 3; round += 1) {
      const payload = albumPayload(form);
      form = albumForm({ ...payload, taken_at: stored(payload.taken_at) });
      expect(form.taken_at).toBe(day);
    }
  });
});

test("ohne Tag bleibt das Feld leer, ein Altwert ohne Zone zeigt seinen Tag", () => {
  expect(albumPayload({ ...albumForm({}), taken_at: "" }).taken_at).toBeNull();
  expect(albumForm({ taken_at: "2026-08-01T00:00:00" }).taken_at).toBe("2026-08-01");
});
