import { dissolveSentence, INVITE_PARAM, outcomeLabel, recentLine, sameTeamName, teamFieldsProblem, upcomingLine } from "./teamPage";

// Team-Seite (#1191): dieselben Zeilen wie im Web.

test("letzte Spiele: Ergebnis mit Gegner, bei Durchgängen der Platz", () => {
  expect(recentLine({ match_id: "m", kind: "duel", score: "3:1", opponent: "Pixelpiraten", outcome: "win" })).toBe("3:1 gegen Pixelpiraten");
  expect(recentLine({ match_id: "m", kind: "duel", score: null, opponent: "Team Kaktus", outcome: "loss", forfeit: true })).toBe("Verloren gegen Team Kaktus (kampflos)");
  expect(recentLine({ match_id: "m", kind: "heat", rank: 2, field: 6 })).toBe("Platz 2 von 6");
  expect(outcomeLabel({ match_id: "m", kind: "duel", outcome: "win" })).toBe("Sieg");
  expect(outcomeLabel({ match_id: "m", kind: "duel", outcome: "loss" })).toBe("Niederlage");
  expect(outcomeLabel({ match_id: "m", kind: "heat", rank: 1 })).toBe("Platz 1");
});

test("kommende Turniere: Event, Tag und Uhrzeit in Wien", () => {
  const line = upcomingLine({ registration_id: "r", tournament: { event_name: "Herbst-LAN", start_date: "2026-10-17T14:00:00Z" } });
  expect(line).toContain("Herbst-LAN");
  // Die eine Schreibweise (#1307): „Sa 17. Oktober · 16:00“ (das Jahr nur außerhalb von 2026).
  expect(line).toContain("Sa 17. Oktober");
  expect(line).toContain(" · 16:00");
  expect(INVITE_PARAM).toBe("einladung");
});

test("Team auflösen (#1274): derselbe Satz wie im Web; der Name zählt ohne Groß/klein", () => {
  expect(dissolveSentence({ member_count: 5, chat_messages: 12, withdraw: [{ title: "Herbst-Cup" }] }))
    .toBe("Alle 5 Mitglieder verlieren das Team, der Team-Chat mit 12 Nachrichten ist nicht mehr erreichbar und die Anmeldung für „Herbst-Cup“ wird zurückgezogen. Fertige Turniere und Auszeichnungen bleiben.");
  // Wiederherstellen (#2128, Nachzug #2173): die Vorschau nennt die Tage - ältere Server ohne Feld bleiben beim kurzen Satz.
  expect(dissolveSentence({ member_count: 1, chat_messages: 0, withdraw: [], restore_days: 30 }))
    .toBe("Das Mitglied verliert das Team und der Team-Chat ist nicht mehr erreichbar. Fertige Turniere und Auszeichnungen bleiben. 30 Tage lang lässt sich das Team wiederherstellen (zurückgezogene Anmeldungen bleiben zurückgezogen), danach ist es endgültig weg.");
  expect(dissolveSentence({ member_count: 1 })).not.toContain("wird gelöscht");
  expect(sameTeamName({ name: "Lions Rocket" }, "  lions   ROCKET ")).toBe(true);
  expect(sameTeamName({ name: "Lions Rocket" }, "Lions")).toBe(false);
});

// Wie der Server (_team_label, #2128 TM11): Ein älterer, unveränderter Wert bleibt gültig - geprüft wird nur, was sich ändert.
test("Team-Grenzen: ein unveränderter Altwert sperrt nicht, ein geänderter schon", () => {
  const old = { name: "L", tag: "X" };
  expect(teamFieldsProblem(" L ", "X", old)).toBeNull();
  expect(teamFieldsProblem("L", "Y", old)).toBe("Kürzel: 2 bis 8 Zeichen.");
  expect(teamFieldsProblem("M", "X", old)).toBe("Name: 2 bis 60 Zeichen.");
  expect(teamFieldsProblem("L", "X")).toBe("Name: 2 bis 60 Zeichen.");
});
