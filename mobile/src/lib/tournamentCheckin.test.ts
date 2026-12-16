import {
  applyAnswer, approvePath, checkinCounterText, checkinCounts, checkinFilter, checkinMatches, checkinStatusText, checkinSummary,
  memberGroups, onsiteChip, placementMessage, shownStatus, tournamentFullMessage, type CheckinRow,
} from "./tournamentCheckin";

// Check-in vor Ort (#1161, #2393): dieselben Regeln wie im Web (frontend/src/lib/tournamentCheckin.test.js). Namen erfunden.

const row = (id: string, status: string, extra: Partial<CheckinRow> = {}): CheckinRow => ({ id, name: id, status, ...extra });

test("ß und ss finden einander, Akzente und Groß/klein egal, auch in Team-Mitgliedern", () => {
  expect(checkinMatches(row("Jonas Weißensteiner", "approved"), "weissen")).toBe(true);
  expect(checkinMatches(row("Jonas Weissensteiner", "approved"), "weißen")).toBe(true);
  expect(checkinMatches(row("GROSSE LÖWEN", "approved"), "große löwen")).toBe(true);
  expect(checkinMatches(row("Team", "approved", { members: [{ id: "a", name: "Strauß Maximilian" }] }), "strauss")).toBe(true);
  expect(checkinMatches(row("Jonas", "approved"), "weiss")).toBe(false);
  expect(checkinMatches(row("Zoë Ångström", "approved"), "zoe angst")).toBe(true);
  expect(checkinMatches(row("Zoë Ångström", "approved"), "zoe berta")).toBe(false);
  expect(checkinMatches(row("Zoë Ångström", "approved"), "   ")).toBe(true);
  expect(checkinMatches(row("Falke", "approved", { team_tag: "TLS", ingame_name: "NeonFalke" }), "tls neon")).toBe(true);
});

test("der Zähler rechnet aus dem angezeigten Stand - ein Tipp zählt sofort", () => {
  const rows = [row("a", "approved"), row("b", "checked_in"), row("c", "no_show"), row("d", "pending", { fee: "open" }), row("e", "approved", { fee: "onsite" })];
  expect(checkinCounts(rows)).toEqual({ total: 5, present: 1, noShow: 1, missing: 3, feeOpen: 1, feeOnsite: 1 });
  const pending = { a: "checked_in" as const };
  expect(shownStatus(rows[0], pending)).toBe("checked_in");
  expect(checkinCounts(rows, pending).present).toBe(2);
  expect(checkinCounterText(checkinCounts(rows, pending))).toBe("2 von 5 da");
  expect(checkinSummary(checkinCounts(rows, pending))).toBe("2 fehlen noch · 1 nicht erschienen · 1 Startgeld offen · 1 zahlt vor Ort");
  expect(checkinSummary(checkinCounts([row("x", "checked_in")]))).toBe("Alle da.");
  expect(checkinSummary(checkinCounts([]))).toBe("");
});

test("Filter: „Fehlen noch“ sind bestätigt und ausstehend, „Da“ nur eingecheckt", () => {
  expect(checkinFilter(row("a", "approved"), "missing")).toBe(true);
  expect(checkinFilter(row("a", "pending"), "missing")).toBe(true);
  expect(checkinFilter(row("a", "no_show"), "missing")).toBe(false);
  expect(checkinFilter(row("a", "approved"), "missing", { a: "checked_in" })).toBe(false);
  expect(checkinFilter(row("a", "checked_in"), "present")).toBe(true);
  expect(checkinFilter(row("a", "no_show"), "all")).toBe(true);
});

test("Meldungen nach dem Tipp - mit den Namen der Nachrücker", () => {
  expect(checkinStatusText("checked_in", {})).toBe("Check-in gesetzt.");
  expect(checkinStatusText("approved", {})).toBe("Check-in zurückgenommen.");
  expect(checkinStatusText("no_show", {})).toBe("Nicht erschienen gesetzt.");
  expect(checkinStatusText("no_show", { waitlist_moved_up: ["w1", "w2"], waitlist_moved_up_names: ["Berta Blitz", "Kurt Komet"] }))
    .toBe("Nicht erschienen gesetzt – Nachrücker: Berta Blitz, Kurt Komet.");
  // Fehlt ein Name, nur die Zahl - nie ein halber Satz.
  expect(checkinStatusText("no_show", { waitlist_moved_up: ["w1"], waitlist_moved_up_names: [null] }))
    .toBe("Nicht erschienen gesetzt – 1 Person rückt von der Warteliste nach.");
});

test("Platz im Baum nach dem Check-in-Ende", () => {
  expect(placementMessage(null)).toBeNull();
  expect(placementMessage({ ok: false })).toEqual({ tone: "warning", text: "Im Turnierbaum ist kein Platz frei." });
  expect(placementMessage({ ok: true, kind: "bye" })?.text).toMatch(/Freilos/);
  expect(placementMessage({ ok: true, kind: "no_show" })?.text).toBe("Rückt auf den Platz einer Person „Nicht erschienen“ nach.");
});

test("„Turnier ist voll“ erkennt nur die 409 mit dem Code des Servers", () => {
  expect(tournamentFullMessage({ response: { status: 409, data: { detail: { code: "tournament_full", message: "16 von 16 Plätzen belegt." } } } })).toBe("16 von 16 Plätzen belegt.");
  expect(tournamentFullMessage({ response: { status: 409, data: { detail: "Eine Turnieraktion wird bereits verarbeitet." } } })).toBe("");
  expect(tournamentFullMessage({ response: { status: 400, data: { detail: { code: "tournament_full" } } } })).toBe("");
  expect(tournamentFullMessage(new Error("Netz"))).toBe("");
});

test("Startgeld vor Ort, Aufstellung und Freigabe-Link", () => {
  expect(onsiteChip({ fee: "onsite", fee_cents: 1500 })).toBe("Zahlt vor Ort · 15,00 €");
  expect(onsiteChip({ fee: "paid", fee_cents: 1500, fee_method: "card" })).toBe("Bezahlt mit Karte · 15,00 €");
  expect(onsiteChip({ fee: "open" })).toBe("");
  const members = [{ id: "1", name: "A", role: "starter" as const }, { id: "2", name: "B", role: "substitute" as const }];
  expect(memberGroups({ members, lineup_set: true }).map((group) => group.label)).toEqual(["Spielt", "Ersatz"]);
  expect(memberGroups({ members, lineup_set: false })).toEqual([{ key: "member", label: "", members }]);
  expect(approvePath("t 1")).toBe("/admin/tournaments/t%201?tab=participants");
});

test("die Antwort des Servers übernimmt die Zeile", () => {
  const board = { rows: [row("a", "approved"), row("b", "checked_in", { checked_in: true, checked_in_at: "2026-12-15T09:00:00Z" })] };
  const after = applyAnswer(board, "a", "checked_in", { status: "checked_in", checked_in_at: "2026-12-15T09:05:00Z" });
  expect(after?.rows?.[0]).toMatchObject({ status: "checked_in", checked_in: true, checked_in_at: "2026-12-15T09:05:00Z" });
  expect(applyAnswer(after, "b", "approved", {})?.rows?.[1]).toMatchObject({ status: "approved", checked_in: false, checked_in_at: null });
  expect(applyAnswer(null, "a", "approved", {})).toBeNull();
});
