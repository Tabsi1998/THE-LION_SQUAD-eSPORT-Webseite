import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// Mail-Warteschlange (#1361): je Zeile nur die Aktion, die zum Stand passt - „Nochmal versuchen“ nur bei
// Fehlgeschlagenem, „Löschen“ unter „Mehr“. Stand, Vorlage und Fehler auf Deutsch, keine Rohwerte.

const { MailQueueSection } = await import("./MailQueueSection");
const { mailErrorSentence, mailTemplateLabel, queueActions, queueDetail } = await import("../shared");

const JOBS = [
  { id: "m-failed", to_masked: "a***@example.test", subject: "Deine Anmeldung", template_key: "registration_received", template_label: "Turnier: Anmeldung eingegangen",
    status: "failed", attempts: 5, last_error: "(550, b'5.1.1 user unknown')", created_at: "2026-10-08T07:00:00+00:00", next_attempt_at: "2026-10-08T07:40:00+00:00" },
  { id: "m-sent", to_masked: "b***@example.test", subject: "Dein Gewinn", template_key: "prize_ready", status: "sent", attempts: 1, sent_at: "2026-10-08T17:00:00+00:00",
    created_at: "2026-10-08T16:59:00+00:00" },
  { id: "m-pending", to_masked: "c***@example.test", subject: "Willkommen", template_key: "registration", status: "pending", attempts: 0, next_attempt_at: "2026-10-08T18:00:00+00:00",
    created_at: "2026-10-08T17:59:00+00:00" },
  { id: "m-sending", to_masked: "d***@example.test", subject: "Erinnerung", template_key: "match_reminder", status: "sending", attempts: 0, created_at: "2026-10-08T17:58:00+00:00" },
];

function renderSection(overrides = {}) {
  const props = {
    queue: JOBS, filteredQueue: JOBS, queueStats: { due_pending: 1, stale_sending: 0 }, queueFilter: "", setQueueFilter: vi.fn(),
    queueCounts: { pending: 1, sending: 1, sent: 1, failed: 1, skipped: 0 }, processQueueNow: vi.fn(), recoverQueue: vi.fn(), retryFailedQueue: vi.fn(),
    cleanupQueue: vi.fn(), retryJob: vi.fn(), deleteJob: vi.fn(), ...overrides,
  };
  render(<MailQueueSection {...props} />);
  return props;
}

test("je Stand nur die passende Aktion", () => {
  expect(queueActions({ status: "failed" })).toEqual({ retry: true, remove: true });
  expect(queueActions({ status: "sent" })).toEqual({ retry: false, remove: true });
  expect(queueActions({ status: "pending" })).toEqual({ retry: false, remove: true });
  expect(queueActions({ status: "skipped" })).toEqual({ retry: false, remove: true });
  expect(queueActions({ status: "sending" })).toEqual({ retry: false, remove: false });
});

test("Fehler als Satz, Vorlage mit Namen", () => {
  expect(mailErrorSentence("(550, b'5.1.1 user unknown')")).toBe("Postfach unbekannt – die Adresse gibt es beim Empfänger nicht.");
  expect(mailErrorSentence("Resend API key not configured")).toBe("Der Mailversand ist noch nicht eingerichtet – unter Verbindungen nachsehen.");
  expect(mailErrorSentence("SMTP Login ist aktiv, aber Benutzer oder Passwort fehlt.")).toMatch(/^Die Anmeldung beim Mail-Anbieter hat nicht geklappt/);
  expect(mailErrorSentence("Versand deaktiviert")).toBe("Der Mailversand war ausgeschaltet.");
  expect(mailErrorSentence("something odd")).toBe("Der Versand hat nicht geklappt.");
  expect(mailErrorSentence("")).toBe("");
  expect(mailTemplateLabel({ template_key: "unbekannte_vorlage" })).toBe("Mail");
  expect(mailTemplateLabel({ template_key: "x", template_label: "Konto gesperrt" })).toBe("Konto gesperrt");
  const when = () => "8.10. 19:00";
  expect(queueDetail(JOBS[0], when)).toBe("Postfach unbekannt – die Adresse gibt es beim Empfänger nicht. Aufgegeben nach 5 Versuchen.");
  expect(queueDetail(JOBS[1], when)).toBe("Gesendet am 8.10. 19:00.");
  expect(queueDetail({ ...JOBS[2], last_error: "timed out" }, when)).toBe("Nächster Versuch 8.10. 19:00. Zuletzt: Der Mailserver hat nicht rechtzeitig geantwortet.");
});

test("Tabelle und Karten: nur die fehlgeschlagene Mail hat „Nochmal versuchen“, Stand auf Deutsch", async () => {
  const user = userEvent.setup();
  const props = renderSection();
  const table = screen.getByTestId("queue-table");
  expect(within(table).getAllByRole("button", { name: /Nochmal versuchen/ })).toHaveLength(1);
  expect(screen.getByTestId("queue-retry-m-failed")).toBeInTheDocument();
  for (const id of ["m-sent", "m-pending", "m-sending"]) {
    expect(screen.queryByTestId(`queue-retry-${id}`)).toBeNull();
    expect(screen.queryByTestId(`queue-card-retry-${id}`)).toBeNull();
  }
  expect(screen.queryByTestId("queue-more-m-sending")).toBeNull();
  expect(screen.getByTestId("queue-state-m-failed")).toHaveTextContent("Fehlgeschlagen");
  expect(screen.getByTestId("queue-state-m-sent")).toHaveTextContent("Gesendet");
  expect(screen.getByTestId("queue-state-m-pending")).toHaveTextContent("Wartet");
  expect(screen.getByTestId("queue-state-m-sending")).toHaveTextContent("Wird gesendet");
  expect(screen.getByTestId("queue-detail-m-failed")).toHaveTextContent("Postfach unbekannt");
  expect(table).toHaveTextContent("Turnier: Anmeldung eingegangen");
  expect(table).not.toHaveTextContent(/\b(failed|sent|pending|sending|prize_ready)\b/);
  expect(within(screen.getByTestId("queue-filter")).getAllByRole("option").map((option) => option.textContent))
    .toEqual(["Alle", "Wartet", "Wird gesendet", "Gesendet", "Fehlgeschlagen", "Übersprungen"]);
  expect(screen.getByTestId("queue-recover")).toHaveTextContent("Hängende Mails neu anstoßen");
  expect(screen.getByTestId("queue-retry-failed")).toHaveTextContent("Alle fehlgeschlagenen nochmal versuchen");

  await user.click(screen.getByTestId("queue-retry-m-failed"));
  expect(props.retryJob).toHaveBeenCalledWith("m-failed");
  expect(screen.queryByTestId("queue-delete-m-sent")).toBeNull();
  await user.click(screen.getByTestId("queue-more-m-sent"));
  await user.click(screen.getByTestId("queue-delete-m-sent"));
  expect(props.deleteJob).toHaveBeenCalledWith(JOBS[1]);
  expect(screen.getByTestId("queue-card-retry-m-failed")).toBeInTheDocument();
});

test("leere Liste und Filter ohne Treffer sagen es in einem Satz", () => {
  renderSection({ queue: [], filteredQueue: [] });
  expect(screen.getByTestId("queue-empty")).toHaveTextContent("Die Warteschlange ist leer.");
});

// #1418: Empfänger gekürzt, je Zeile „Adresse zeigen“ - erst dann steht die ganze Adresse da, und nur in dieser Zeile.
test("Adresse gekürzt; „Adresse zeigen“ holt die ganze Adresse dieser Zeile, „Verbergen“ kürzt wieder", async () => {
  const user = userEvent.setup();
  const revealRecipient = vi.fn().mockResolvedValue("anna.beispiel@example.test");
  renderSection({ revealRecipient, searchQueue: vi.fn() });
  expect(screen.getByTestId("queue-to-m-failed")).toHaveTextContent("a***@example.test");
  expect(document.body.innerHTML).not.toContain("anna.beispiel@example.test");

  await user.click(screen.getByTestId("queue-to-reveal-m-failed"));
  expect(revealRecipient).toHaveBeenCalledWith("m-failed");
  expect(screen.getByTestId("queue-to-m-failed")).toHaveTextContent("anna.beispiel@example.test");
  expect(screen.getByTestId("queue-to-m-sent")).toHaveTextContent("b***@example.test");

  await user.click(screen.getByTestId("queue-to-hide-m-failed"));
  expect(screen.getByTestId("queue-to-m-failed")).toHaveTextContent("a***@example.test");
  expect(document.body.innerHTML).not.toContain("anna.beispiel@example.test");
});

test("verweigert der Server das Zeigen, bleibt die Adresse gekürzt", async () => {
  const user = userEvent.setup();
  renderSection({ revealRecipient: vi.fn().mockResolvedValue(""), searchQueue: vi.fn() });
  await user.click(screen.getByTestId("queue-card-to-reveal-m-sent"));
  expect(screen.getByTestId("queue-card-to-m-sent")).toHaveTextContent("b***@example.test");
});

test("Suche nach Adresse: schickt den Begriff, „Suche leeren“ setzt zurück, ohne Treffer ein Satz", async () => {
  const user = userEvent.setup();
  const searchQueue = vi.fn();
  renderSection({ searchQueue, revealRecipient: vi.fn(), queue: [], filteredQueue: [], queueSearch: "anna@" });
  expect(screen.getByTestId("queue-empty")).toHaveTextContent("Keine Mail an diese Adresse.");
  const input = screen.getByTestId("queue-search-input");
  await user.clear(input);
  await user.type(input, "ben@example.test");
  await user.click(screen.getByTestId("queue-search-submit"));
  expect(searchQueue).toHaveBeenLastCalledWith("ben@example.test");
  await user.click(screen.getByTestId("queue-search-clear"));
  expect(searchQueue).toHaveBeenLastCalledWith("");
});

// Systemstatus (#1377): die Karte der Warteschlange nennt Wörter statt „pending · failed · sent“; Upload-Pfade „beschreibbar“ statt „OK/NO“.
vi.mock("../ImageMaintenancePanel", () => ({ ImageMaintenancePanel: () => null }));
const { SystemSection } = await import("./SystemSection");
const { queueSummary } = await import("../shared");

test("Warteschlange in einer Zeile: Zahlen mit Wörtern, fehlende Werte als 0, ohne Daten ein Strich", () => {
  expect(queueSummary({ pending: 2, failed: 1, sent: 40 })).toBe("2 wartend · 1 fehlgeschlagen · 40 gesendet");
  expect(queueSummary({})).toBe("0 wartend · 0 fehlgeschlagen · 0 gesendet");
  expect(queueSummary(null)).toBe("–");
});

test("Systemstatus zeigt die Warteschlange und die Upload-Pfade ohne Rohwerte", () => {
  render(<SystemSection load={() => {}} systemStatus={{ mail_queue: { pending: 3, failed: 0, sent: 12 }, uploads: { ok: true, checks: [{ label: "Bilder", ok: true, path: "/data/uploads" }, { label: "Videos", ok: false, path: "/data/videos" }] } }} />);
  const text = document.body.textContent;
  expect(text).toContain("Mail-Warteschlange");
  expect(text).toContain("3 wartend · 0 fehlgeschlagen · 12 gesendet");
  expect(text).toContain("Bilder: beschreibbar · Videos: nicht beschreibbar");
  for (const raw of ["pending", "failed", "sent ", "Mail-Queue", ": OK", ": NO"]) expect(text).not.toContain(raw);
});