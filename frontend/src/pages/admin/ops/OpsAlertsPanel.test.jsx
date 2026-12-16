import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// Alarme (#517): Regeln je Ereignisart, Empfänger, Sperrfrist, Aufbewahrung, Testalarm, Verlauf.

const apiMock = { get: vi.fn(), put: vi.fn(), post: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => String(detail || "Fehler") }));
vi.mock("sonner", () => ({ toast: toastMock }));

const { OpsAlertsPanel } = await import("./OpsAlertsPanel");

const VIEW = {
  settings: { emails: ["vorstand@example.test"], cooldown_minutes: 60, rules: { check_red: { discord: true, email: false }, mail_failed: { discord: true, email: false } }, retention_days: { email_logs: 90, audit_logs: 730 } },
  kinds: [
    { key: "check_red", label: "Auto-Check rot", hint: "Eine Prüfung steht auf rot.", email_allowed: true },
    { key: "mail_failed", label: "Mail nicht zustellbar", hint: "Endgültig fehlgeschlagen.", email_allowed: false },
  ],
  recent: [{ id: "a1", kind: "check_red", title: "Betrieb: Datenbank ist rot", description: "keine Antwort", channels: ["discord"], at: "2026-09-25T10:00:00+00:00" }],
};

beforeEach(() => {
  vi.clearAllMocks();
  apiMock.get.mockResolvedValue({ data: VIEW });
});

test("zeigt Regeln, Empfänger und Verlauf; Speichern schickt alles, Mail bei Versandfehler bleibt gesperrt", async () => {
  apiMock.put.mockResolvedValue({ data: { ...VIEW.settings, emails: ["vorstand@example.test", "kassier@example.test"], rules: { ...VIEW.settings.rules, check_red: { discord: true, email: true } } } });
  const user = userEvent.setup();
  render(<OpsAlertsPanel />);
  expect(await screen.findByTestId("ops-alerts")).toBeInTheDocument();
  expect(screen.getByTestId("ops-alert-recent")).toHaveTextContent("Betrieb: Datenbank ist rot");
  expect(screen.getByTestId("ops-alert-mail_failed-email")).toBeDisabled();
  await user.click(screen.getByTestId("ops-alert-check_red-email"));
  await user.type(screen.getByTestId("ops-alert-emails"), ", kassier@example.test");
  await user.clear(screen.getByTestId("ops-retention-email_logs"));
  await user.type(screen.getByTestId("ops-retention-email_logs"), "30");
  await user.click(screen.getByTestId("ops-alert-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/ops/alerts", expect.objectContaining({
    emails: "vorstand@example.test, kassier@example.test", cooldown_minutes: 60,
    rules: expect.objectContaining({ check_red: { discord: true, email: true } }), retention_days: { email_logs: 30, audit_logs: 730 },
  })));
  await waitFor(() => expect(toastMock.success).toHaveBeenCalledWith("Alarme gespeichert."));
  expect(screen.getByTestId("ops-alert-emails")).toHaveValue("vorstand@example.test, kassier@example.test");
});

// #2080: ein dauerhaft roter Check erinnert nach so vielen Stunden erneut - Vorgabe 24, 0 = aus.
test("die Erinnerung bei Dauer-Rot ist einstellbar und wird mitgespeichert", async () => {
  apiMock.get.mockResolvedValue({ data: { ...VIEW, settings: { ...VIEW.settings, red_reminder_hours: 24 } } });
  apiMock.put.mockResolvedValue({ data: { ...VIEW.settings, red_reminder_hours: 0 } });
  const user = userEvent.setup();
  render(<OpsAlertsPanel />);
  const field = await screen.findByTestId("ops-alert-red-reminder");
  expect(field).toHaveValue(24);
  await user.clear(field);
  await user.type(field, "0");
  await user.click(screen.getByTestId("ops-alert-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/ops/alerts", expect.objectContaining({ red_reminder_hours: 0 })));
});

test("der Testalarm nennt die Wege - und sagt, wenn keiner eingerichtet ist", async () => {
  apiMock.post.mockResolvedValueOnce({ data: { sent: true, channels: ["discord", "email"], emails: ["vorstand@example.test"] } });
  const user = userEvent.setup();
  render(<OpsAlertsPanel />);
  await screen.findByTestId("ops-alerts");
  await user.click(screen.getByTestId("ops-alert-test"));
  await waitFor(() => expect(toastMock.success).toHaveBeenCalledWith("Testalarm raus per Discord und E-Mail."));
  apiMock.post.mockResolvedValueOnce({ data: { sent: false, channels: [], emails: [] } });
  await user.click(screen.getByTestId("ops-alert-test"));
  await waitFor(() => expect(toastMock.error).toHaveBeenCalledWith(expect.stringContaining("Kein Weg eingerichtet")));
});

// #1657: Häufung, Tageszusammenfassung und Erreichbarkeit haben einstellbare Schwellen; Fehlergruppen eine Frist.
test("Schwellen des Fehler-Sammlers und die Frist der Fehlergruppen werden mitgespeichert", async () => {
  const settings = { ...VIEW.settings, retention_days: { ...VIEW.settings.retention_days, ops_errors: 30 }, spike_threshold: 20, spike_window_minutes: 10, daily_summary_hour: 8, reach_fail_threshold: 2, dolibarr_fail_threshold: 3 };
  apiMock.get.mockResolvedValue({ data: { ...VIEW, settings } });
  apiMock.put.mockResolvedValue({ data: settings });
  const user = userEvent.setup();
  render(<OpsAlertsPanel />);
  const spike = await screen.findByTestId("ops-alert-spike-threshold");
  expect(spike).toHaveValue(20);
  expect(screen.getByTestId("ops-alert-spike-window")).toHaveValue(10);
  expect(screen.getByTestId("ops-alert-daily-hour")).toHaveValue(8);
  expect(screen.getByTestId("ops-alert-reach-fails")).toHaveValue(2);
  // #3123: der Dolibarr-Alarm wartet auf so viele gescheiterte Abgleiche in Folge.
  expect(screen.getByTestId("ops-alert-dolibarr-fails")).toHaveValue(3);
  expect(screen.getByTestId("ops-retention-ops_errors")).toHaveValue(30);
  await user.clear(spike);
  await user.type(spike, "50");
  await user.clear(screen.getByTestId("ops-retention-ops_errors"));
  await user.type(screen.getByTestId("ops-retention-ops_errors"), "14");
  await user.click(screen.getByTestId("ops-alert-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/ops/alerts", expect.objectContaining({
    spike_threshold: 50, spike_window_minutes: 10, daily_summary_hour: 8, reach_fail_threshold: 2, dolibarr_fail_threshold: 3,
    retention_days: expect.objectContaining({ ops_errors: 14 }),
  })));
});

// #1657 (Fabian, 24.11.): Sammler für Website und App mit Schalter, ab Werk aus; Obergrenze, Bremse, Hysterese.
test("Schalter für den Sammler, Obergrenze, Bremse und Wiederkehr werden mitgespeichert", async () => {
  const settings = { ...VIEW.settings, client_errors_enabled: false, client_group_cap: 200, alert_hourly_cap: 10, reach_recover_threshold: 2 };
  apiMock.get.mockResolvedValue({ data: { ...VIEW, settings } });
  apiMock.put.mockResolvedValue({ data: { ...settings, client_errors_enabled: true } });
  const user = userEvent.setup();
  render(<OpsAlertsPanel />);
  const toggle = await screen.findByTestId("ops-alert-client-errors");
  expect(toggle).not.toBeChecked();
  expect(screen.getByText(/Fehler aus Website und App sammeln/)).toBeInTheDocument();
  expect(screen.getByTestId("ops-alert-client-cap")).toHaveValue(200);
  expect(screen.getByTestId("ops-alert-hourly-cap")).toHaveValue(10);
  expect(screen.getByTestId("ops-alert-reach-recover")).toHaveValue(2);
  await user.click(toggle);
  await user.click(screen.getByTestId("ops-alert-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/ops/alerts", expect.objectContaining({
    client_errors_enabled: true, client_group_cap: 200, alert_hourly_cap: 10, reach_recover_threshold: 2,
  })));
});
