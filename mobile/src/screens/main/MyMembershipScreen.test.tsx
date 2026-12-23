import React from "react";
import { Alert } from "react-native";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { MyMembershipScreen } from "./MyMembershipScreen";
import { useTestClock } from "../../testClock";

useTestClock();

// Meine Mitgliedschaft (#339): Stand aus der Mitgliederverwaltung, Zuordnung anfragen. Die Belege
// selbst liegen seit #320 unter „Meine Rechnungen“ (seit #2059 in Einstellungen → Rechnungen & Unterlagen) - hier der Stand
// und ein Knopf dorthin. Die Einwilligungen stehen an einem Ort: Einstellungen → Datenschutz.

const mockGet = jest.fn();
const mockPost = jest.fn();
const mockPut = jest.fn();
const mockDelete = jest.fn();
const mockOpenInvoice = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), post: (...args: unknown[]) => mockPost(...args), put: (...args: unknown[]) => mockPut(...args), delete: (...args: unknown[]) => mockDelete(...args) },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
}));
jest.mock("../../lib/memberDocuments", () => ({ openInvoice: (...args: unknown[]) => mockOpenInvoice(...args) }));
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ user: { id: "u-1" }, accessToken: "tok-1" }) }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
const mockNavigateToUrl = jest.fn((_url: string) => true);
jest.mock("../../navigation/rootNavigation", () => ({ navigateToUrl: (url: string) => mockNavigateToUrl(url) }));

const navigate = jest.fn();
const navigation = { navigate } as never;
const route = { key: "m", name: "MyMembership" } as never;

const ledByDolibarr = {
  membership: { member_number: "TLS-0007", member_since: "2024-03-01", member_status: "active", membership_type: "ordinary" },
  is_active_member: true,
  dolibarr: {
    connected: true, led_by_dolibarr: true, as_of: "2026-09-22T08:00:00Z", stale: false, member_ref: "M-0007", type_label: "Ordentliches Mitglied",
    paid_until: "2026-12-31", fee: { required: true, status: "paid", amount: 20, currency: "EUR" }, functions: [{ label: "Kassier:in", since: "2026-01-01" }], link: { status: "verified" },
  },
};

const invoices = {
  connected: true, available: true, as_of: "2026-09-22T08:00:00Z", currency: "EUR",
  invoices: [
    { key: "k1", ref: "RE-2026/0007", type: "standard", type_label: "Rechnung", date: "2026-09-01", total: 20, remaining: 20, status: "open", status_label: "offen", overdue: false, is_fee: true, can_pay: true },
    { key: "k0", ref: "RE-2025/0003", type: "standard", type_label: "Rechnung", date: "2025-09-01", total: 20, remaining: 0, status: "paid", status_label: "bezahlt", is_fee: true, can_pay: false },
  ],
  summary: { count: 2, open_count: 1, open_total: 20, overdue_count: 0 },
};

beforeEach(() => {
  jest.clearAllMocks();
  mockGet.mockImplementation((path: string) => {
    if (path === "/membership/me") return Promise.resolve({ data: ledByDolibarr });
    if (path === "/account/invoices") return Promise.resolve({ data: invoices });
    return Promise.reject(new Error("nope"));
  });
  mockOpenInvoice.mockResolvedValue(undefined);
});

test("Beitrag, Nummer, Funktion und der Stand der Belege; die Rechnungen selbst stehen im Profil (#1150)", async () => {
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Aktives Mitglied")).toBeTruthy());

  expect(screen.getByText("M-0007")).toBeTruthy();
  expect(screen.getByText("bezahlt")).toBeTruthy();
  expect(screen.getByText("Bezahlt bis 31.12.2026")).toBeTruthy();
  expect(screen.getByText(/Funktion: Kassier:in/)).toBeTruthy();
  expect(screen.queryByTestId("membership-link")).toBeNull();

  expect(screen.getByText(/1 offen/)).toBeTruthy();
  expect(screen.queryByText("Rechnung RE-2026/0007")).toBeNull();
  // Jedes Thema an genau einem Ort (#1150): die Rechnungen stehen in Mein Bereich - der Knopf führt über die Adresse dorthin.
  expect(screen.getByTestId("membership-invoices-hint")).toHaveTextContent(/in den Einstellungen unter „Rechnungen & Unterlagen“/);
  await fireEvent.press(screen.getByTestId("membership-invoices-link"));
  expect(mockNavigateToUrl).toHaveBeenLastCalledWith("/mein-bereich/rechnungen");

  await fireEvent.press(screen.getByTestId("membership-card-link"));
  expect(navigate).toHaveBeenCalledWith("MemberCard");
});

test("nicht zugeordnet: Zuordnung anfragen, danach „Anfrage eingegangen“", async () => {
  mockGet.mockImplementation((path: string) => {
    if (path === "/membership/me") return Promise.resolve({ data: { membership: null, is_active_member: false, dolibarr: { connected: true, led_by_dolibarr: false, link: null } } });
    if (path === "/account/invoices") return Promise.resolve({ data: { connected: false, available: true, invoices: [], summary: { count: 0, open_count: 0, open_total: 0, overdue_count: 0 } } });
    return Promise.reject(new Error("nope"));
  });
  mockPost.mockResolvedValue({ data: { status: "requested" } });
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-link")).toBeTruthy());
  expect(screen.getByText("Keine Mitgliedschaft")).toBeTruthy();
  expect(screen.getByTestId("membership-invoices-hint")).toBeTruthy();

  await fireEvent.changeText(screen.getByTestId("membership-link-ref"), "M-0042");
  await fireEvent.press(screen.getByText("Zuordnung anfragen"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/membership/dolibarr/link-request", { member_ref: "M-0042" }));
  await waitFor(() => expect(screen.getByTestId("membership-link-requested")).toBeTruthy());
});

// Vereinsakte (#324 Teil 1) und eigene Daten/Austritt (#329 Teil 2) in der App - dieselben Routen wie im Web.
const SELF = {
  available: true, changeable: ["address", "zip", "town", "country_code", "phone", "phone_mobile", "email"],
  profile: { member_id: 12, ref: "12", firstname: "Paula", lastname: "Beispiel", birth: "1990-05-04", address: "Teststraße 1", zip: "6410", town: "Testdorf", country_code: "AT",
    phone: "", phone_mobile: "+43 660 0000000", email: "paula@example.test", member_type: "Ordentliches Mitglied", status: "active", version: "v1", direct: ["phone", "phone_mobile"], exit: null },
  requests: [{ external_id: "web-change-1", kind: "change", changes: { address: "Neue Gasse 2" }, status: "received", status_label: "beim Vorstand" }],
};

function mockAkte(identity: object | null, self: object | null, website: object | null = null) {
  mockGet.mockImplementation((path: string) => {
    if (path === "/membership/me") return Promise.resolve({ data: ledByDolibarr });
    if (path === "/account/invoices") return Promise.resolve({ data: invoices });
    if (path === "/membership/me/identity") return identity ? Promise.resolve({ data: identity }) : Promise.reject(new Error("nope"));
    if (path === "/membership/me/self-service") return self ? Promise.resolve({ data: self }) : Promise.reject(new Error("nope"));
    if (path === "/membership/me/website-profile") return website ? Promise.resolve({ data: website }) : Promise.reject(new Error("nope"));
    return Promise.reject(new Error("nope"));
  });
}

test("Vereinsakte: ohne Bindung der Code, danach der Stand", async () => {
  mockAkte({ available: true, status: "none", capabilities: [] }, null);
  mockPost.mockResolvedValue({ data: { available: true, status: "bound", capabilities: ["documents"] } });
  const alert = jest.spyOn(Alert, "alert").mockImplementation(() => undefined);
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-identity")).toBeTruthy());
  expect(screen.queryByTestId("membership-self")).toBeNull();
  await fireEvent.changeText(screen.getByTestId("membership-identity-code"), " LION-1234 ");
  await fireEvent.press(screen.getByTestId("membership-identity-claim"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/membership/me/identity", { code: "LION-1234" }));
  expect(alert).toHaveBeenCalledWith("Verbunden", expect.stringContaining("Vereinsdokumente"));
  alert.mockRestore();
});

test("Vereinsakte (#531): über die Mitgliedsnummer verbunden – kein Code nötig", async () => {
  mockAkte({ available: true, status: "bound", via: "member", member_ref: "12", linked: true, capabilities: ["documents", "profile"], capability_labels: [], right_missing: false }, null);
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-identity-bound")).toBeTruthy());
  expect(screen.getByText(/Mitgliedsnummer 12 verbunden/)).toBeTruthy();
  expect(screen.queryByTestId("membership-identity-code")).toBeNull();
});

test("Meine Daten: nur Geändertes geht mit dem Stand raus; Eingereichtes steht darunter", async () => {
  mockAkte({ available: true, status: "bound", capabilities: ["documents", "profile"], capability_labels: ["Dokumente", "eigene Daten"], linked_at: "2026-09-24T10:00:00Z" }, SELF);
  mockPost.mockResolvedValue({ data: { status: "applied" } });
  const alert = jest.spyOn(Alert, "alert").mockImplementation(() => undefined);
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-self")).toBeTruthy());
  expect(screen.getByTestId("membership-identity-bound")).toBeTruthy();
  expect(screen.getByText(/Paula Beispiel · Ordentliches Mitglied · Nr. 12/)).toBeTruthy();
  expect(screen.getByTestId("membership-self-request-web-change-1")).toBeTruthy();
  expect(screen.getByText("Änderung: Straße und Hausnummer: Neue Gasse 2")).toBeTruthy();
  await fireEvent.changeText(screen.getByTestId("membership-self-field-phone_mobile"), "+43 660 1234567");
  await fireEvent.press(screen.getByTestId("membership-self-save"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/membership/me/self-service/changes", { version: "v1", changes: { phone_mobile: "+43 660 1234567" } }));
  expect(alert).toHaveBeenCalledWith("Übernommen", "Deine Daten sind aktuell.");
  alert.mockRestore();
});

test("Meine Daten (#329): mit der einmaligen Freigabe gilt die nächste Änderung sofort, auch die E-Mail", async () => {
  const bound = { available: true, status: "bound", capabilities: ["documents", "profile"], capability_labels: ["Dokumente", "eigene Daten"], linked_at: "2026-09-24T10:00:00Z" };
  mockAkte(bound, SELF);
  const first = await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-self")).toBeTruthy());
  expect(screen.queryByTestId("membership-self-once")).toBeNull();
  expect(screen.getByText(/Eine neue E-Mail-Adresse braucht den Vorstand\./)).toBeTruthy();
  await first.unmount();

  mockAkte(bound, { ...SELF, profile: { ...SELF.profile, direct_once: true } });
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-self-once")).toBeTruthy());
  expect(screen.queryByText(/braucht den Vorstand/)).toBeNull();
});

test("Austritt: erst die Rückfrage, dann die Erklärung; geplant heißt nur noch der Stand", async () => {
  mockAkte({ available: true, status: "bound", capabilities: ["profile"] }, SELF);
  mockPost.mockResolvedValue({ data: { kind: "exit", last_day: "2026-12-31", wished_too_early: true } });
  const alert = jest.spyOn(Alert, "alert").mockImplementation((title, message, buttons) => {
    const go = Array.isArray(buttons) ? buttons.find((b) => b.text === "Austritt erklären") : undefined;
    if (go?.onPress) go.onPress();
  });
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-self-exit")).toBeTruthy());
  await fireEvent.changeText(screen.getByTestId("membership-self-exit-date"), "2026-10-01");
  await fireEvent.press(screen.getByTestId("membership-self-exit-button"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/membership/me/self-service/exit", { wished_last_day: "2026-10-01" }));
  expect(alert).toHaveBeenCalledWith("Austritt eingegangen", expect.stringContaining("Wunschdatum lag vor der Kündigungsfrist"));
  alert.mockRestore();

  mockAkte({ available: true, status: "bound", capabilities: ["profile"] }, { ...SELF, profile: { ...SELF.profile, exit: { status: "planned", notice_day: "2026-09-24", last_day: "2026-12-31" } } });
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-self-exit-planned")).toBeTruthy());
  expect(screen.getByText("Austritt geplant: letzter Tag der Mitgliedschaft 31.12.2026 (Eingang 24.09.2026).")).toBeTruthy();
});

test("Mein Website-Profil (#260, Vereine 1.2): Felder des Vereins, nur Geändertes geht raus", async () => {
  const fields = [
    { code: "gamertag", label: "Gamertag", type: "text", editable: true, value: "LionKing", max_length: 40 },
    { code: "hauptspiel", label: "Hauptspiel", type: "select", editable: true, value: "tft", options: [{ code: "tft", label: "TFT" }, { code: "rl", label: "Rocket League" }] },
    { code: "dabei_seit", label: "Dabei seit", type: "date", editable: false, value: "2023-01-01" },
  ];
  const website = { available: true, consent: "profil", given: true, fields };
  mockAkte({ available: true, status: "bound", capabilities: ["documents", "profile"] }, null, website);
  mockPut.mockResolvedValue({ data: website });
  const alert = jest.spyOn(Alert, "alert").mockImplementation(() => undefined);
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-website")).toBeTruthy());
  expect(screen.getByTestId("membership-website-state")).toHaveTextContent(/zeigt dieses Profil/);
  expect(screen.getByTestId("membership-website-dabei_seit")).toHaveTextContent("2023-01-01");
  await fireEvent.changeText(screen.getByTestId("membership-website-gamertag"), "LionQueen");
  await fireEvent.press(screen.getByTestId("membership-website-hauptspiel-rl"));
  await fireEvent.press(screen.getByTestId("membership-website-save"));
  await waitFor(() => expect(mockPut).toHaveBeenCalledWith("/membership/me/website-profile", { fields: { gamertag: "LionQueen", hauptspiel: "rl" } }));
  expect(alert).toHaveBeenCalledWith("Gespeichert", expect.any(String));
  alert.mockRestore();
});

test("Einwilligungen (#1537, #2059): an einem Ort - Mitgliedschaft und Website-Profil führen nach Datenschutz → Einwilligungen", async () => {
  const website = { available: true, consent: "profil", given: false, fields: [] };
  const consents = { available: true, consents: [{ code: "profil", label: "Nennung im Mitgliederverzeichnis", state: "none", version: 0, current_version: 1,
    moment: null, can_give: true, can_withdraw: false, text: "Ich bin mit der Nennung einverstanden.", given_text: null, text_changed: false }] };
  mockGet.mockImplementation((path: string) => {
    if (path === "/membership/me") return Promise.resolve({ data: ledByDolibarr });
    if (path === "/membership/me/website-profile") return Promise.resolve({ data: website });
    if (path === "/membership/me/consents") return Promise.resolve({ data: consents });
    return Promise.reject(new Error("nope"));
  });
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-consents-link")).toBeTruthy());
  // Kein zweiter Abschnitt hier - die Karte steht in Datenschutz.
  expect(screen.queryByTestId("membership-consents")).toBeNull();
  expect(mockGet).not.toHaveBeenCalledWith("/membership/me/consents");
  expect(screen.getByTestId("membership-website-state")).toHaveTextContent(/Datenschutz → Einwilligungen/);
  await fireEvent.press(screen.getByTestId("membership-website-to-consents"));
  expect(mockNavigateToUrl).toHaveBeenLastCalledWith("/mein-bereich/datenschutz?tab=einwilligungen");
  await fireEvent.press(screen.getByTestId("membership-consents-link"));
  expect(mockNavigateToUrl).toHaveBeenCalledTimes(2);
});

test("Mein Bereich (#2059): ein Ziel rollt zur Stelle - Wunschnummer, Meine Daten, Austritt", async () => {
  mockGet.mockImplementation((path: string) => {
    if (path === "/membership/me") return Promise.resolve({ data: ledByDolibarr });
    return Promise.reject(new Error("nope"));
  });
  await render(<MyMembershipScreen navigation={navigation} route={{ key: "m", name: "MyMembership", params: { ziel: "nummer" } } as never} />);
  await waitFor(() => expect(screen.getByTestId("mb-nummer")).toBeTruthy());
  expect(screen.getByTestId("mb-status")).toBeTruthy();
  expect(screen.getByTestId("mb-beitrag")).toBeTruthy();
});

test("Meine Nummer (#2050): steht im eigenen Mitgliederbereich, gleich unter dem Mitgliedsstatus", async () => {
  mockGet.mockImplementation((path: string) => {
    if (path === "/membership/me") return Promise.resolve({ data: ledByDolibarr });
    if (path === "/membership/me/jersey-number") {
      return Promise.resolve({ data: { available: true, number: 12, can_choose: false, set_by: "member", chosen_at: "2026-10-26T10:00:00+00:00",
        free_count: 0, free_numbers: [], range: { min: 0, max: 99 }, reserved: [], dolibarr: { state: "ok", text: "" }, open_request: null, requests: [] } });
    }
    return Promise.reject(new Error("nope"));
  });
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("jersey-number")).toHaveTextContent("12"));
  expect(mockGet).toHaveBeenCalledWith("/membership/me/jersey-number");
  expect(screen.getByTestId("jersey-ask")).toBeTruthy();
});

// Eigene Mitgliedschaft ohne Dolibarr (#2173 Teil 2, wie im Web aus #2125): Nummer öffentlich, Austritt mit Rücknahme, Antrag zurückziehen.
const websiteMember = (extra: object = {}) => ({
  membership: { member_number: "TLS-0042", member_since: "2025-01-10", member_status: "active", membership_type: "ordinary", show_member_number_publicly: false, ...extra },
  is_active_member: true,
  dolibarr: { connected: false, led_by_dolibarr: false },
});

function mockWebsiteMember(membership: object, application: object | null = null) {
  mockGet.mockImplementation((path: string) => {
    if (path === "/membership/me") return Promise.resolve({ data: membership });
    if (path === "/membership/apply/me") return Promise.resolve({ data: application });
    return Promise.reject(new Error("nope"));
  });
}

function pressInAlert(label: string) {
  return jest.spyOn(Alert, "alert").mockImplementation((_title, _message, buttons) => {
    const go = Array.isArray(buttons) ? buttons.find((b) => b.text === label) : undefined;
    if (go?.onPress) go.onPress();
  });
}

test("Mitgliedsnummer öffentlich: der Schalter speichert die eigene Wahl, Standard ist aus", async () => {
  mockWebsiteMember(websiteMember());
  mockPut.mockResolvedValue({ data: { show_member_number_publicly: true } });
  const alert = pressInAlert("");
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-number-card")).toBeTruthy());
  const toggle = screen.getByLabelText("Mitgliedsnummer öffentlich zeigen");
  expect(toggle.props.value).toBe(false);
  await fireEvent(toggle, "valueChange", true);
  await waitFor(() => expect(mockPut).toHaveBeenCalledWith("/membership/me/number-visibility", { public: true }));
  expect(alert).toHaveBeenCalledWith("Gespeichert", "Deine Mitgliedsnummer steht jetzt auf deinem öffentlichen Profil.");
  alert.mockRestore();
});

test("ohne Mitgliedsnummer gibt es keinen Schalter", async () => {
  mockWebsiteMember({ ...websiteMember(), membership: { ...websiteMember().membership, member_number: null } });
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-status")).toBeTruthy());
  expect(screen.queryByTestId("membership-number-card")).toBeNull();
});

test("Austritt ohne Dolibarr: Rückfrage, Erklärung an den Vorstand, danach zurücknehmbar", async () => {
  mockWebsiteMember(websiteMember());
  mockPost.mockResolvedValue({ data: { exit_request: { declared_at: "2026-12-09T10:00:00Z", wished_last_day: "2026-12-31" } } });
  const alert = pressInAlert("Austritt erklären");
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-exit-card")).toBeTruthy());
  // Gegenprobe: der Weg über Dolibarr („Meine Daten“) ist hier nicht da.
  expect(screen.queryByTestId("membership-self-exit")).toBeNull();
  await fireEvent.changeText(screen.getByTestId("membership-exit-date"), "2026-12-31");
  await fireEvent.press(screen.getByTestId("membership-exit-button"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/membership/me/exit", { wished_last_day: "2026-12-31" }));
  expect(alert).toHaveBeenCalledWith("Austritt aus dem Verein erklären?", expect.stringContaining("bis dahin kannst du die Erklärung zurücknehmen"), expect.any(Array));
  alert.mockRestore();

  mockWebsiteMember(websiteMember({ exit_request: { declared_at: "2026-12-09T10:00:00Z", wished_last_day: "2026-12-31" } }));
  mockDelete.mockResolvedValue({ data: {} });
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-exit-declared")).toHaveTextContent(/Austritt erklärt am Mi 9\. Dezember, Wunschtermin Do 31\. Dezember\./));
  await fireEvent.press(screen.getByTestId("membership-exit-withdraw"));
  await waitFor(() => expect(mockDelete).toHaveBeenCalledWith("/membership/me/exit"));
});

test("Mitgliedschaft über Dolibarr: kein einfacher Austritt (er geht über „Meine Daten“)", async () => {
  mockGet.mockImplementation((path: string) => (path === "/membership/me" ? Promise.resolve({ data: ledByDolibarr }) : Promise.reject(new Error("nope"))));
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-status")).toBeTruthy());
  expect(screen.queryByTestId("membership-exit-card")).toBeNull();
});

test("offener Antrag: Stand und „Zurückziehen“ nach Rückfrage; entschiedene Anträge ohne Knopf", async () => {
  const none = { membership: null, is_active_member: false, dolibarr: { connected: false, led_by_dolibarr: false } };
  mockWebsiteMember(none, { id: "a-1", status: "pending", created_at: "2026-12-02T10:00:00Z", coupled: false });
  mockPost.mockResolvedValue({ data: { id: "a-1", status: "withdrawn" } });
  const alert = pressInAlert("Zurückziehen");
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-application-pending")).toBeTruthy());
  expect(screen.getByText("Antrag eingegangen")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("membership-application-withdraw"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/membership/apply/withdraw"));
  alert.mockRestore();

  mockWebsiteMember(none, { id: "a-1", status: "rejected" });
  await render(<MyMembershipScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("membership-status")).toBeTruthy());
  expect(screen.queryByTestId("membership-application-withdraw")).toBeNull();
});
