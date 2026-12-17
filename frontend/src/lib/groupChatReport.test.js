import { canReportGroupMessage, groupMessageAuthorId, groupReportPayload } from "./groupChatReport";

// Melden im Gruppen-Chat (#2640): dieselbe Form wie die App - der Server liest Kennung und Wortlaut aus dem Text
// (backend/services/report_context.py, split_details).

test("Text mit Kennung und Wortlaut, ohne message_id", () => {
  const payload = groupReportPayload({ id: "m1", user_id: "u2", message: "  böse Worte  " }, "  Beleidigung im Chat ");
  expect(payload).toEqual({
    target_user_id: "u2",
    category: "other",
    details: "Beleidigung im Chat\n\nGemeldete Nachricht (m1): „böse Worte“",
    message_id: null,
  });
});

test("ohne Text (Sticker, Anhang) nur die Kennung; langer Text gekürzt", () => {
  expect(groupReportPayload({ id: "m2", author: { id: "u3" } }, "Spam-Sticker").details).toBe("Spam-Sticker\n\nGemeldete Nachricht: m2");
  const long = groupReportPayload({ id: "m3", user_id: "u2", message: "x".repeat(400) }, "zu viel");
  expect(long.details).toContain(`(m3): „${"x".repeat(300)}“`);
  expect(long.details).not.toContain("x".repeat(301));
});

test("melden lässt sich nur eine fremde, vorhandene Nachricht und nur angemeldet", () => {
  const me = { id: "u1" };
  expect(canReportGroupMessage({ id: "m1", user_id: "u2" }, me)).toBe(true);
  expect(canReportGroupMessage({ id: "m1", user_id: "u1" }, me)).toBe(false);
  expect(canReportGroupMessage({ id: "m1", user_id: "u2" }, null)).toBe(false);
  expect(canReportGroupMessage({ id: "m1", user_id: "u2", deleted_at: "2026-12-01T10:00:00Z" }, me)).toBe(false);
  expect(canReportGroupMessage({ id: "m1" }, me)).toBe(false);
  expect(groupMessageAuthorId({ author: { id: "u9" } })).toBe("u9");
});
