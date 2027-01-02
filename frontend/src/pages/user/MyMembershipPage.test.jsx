import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Feste Uhr (#1307): die Datums-Texte lassen das laufende Jahr weg und sagen „heute“/„morgen“.
runAtTestClock();

// „Meine Mitgliedschaft“ (#295): Beitragskarte aus der Mitgliederverwaltung – und
// für ein Konto ohne Zuordnung der Weg, sie beim Vorstand anzufragen.

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
const confirmMock = vi.fn(async () => true);

vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => detail || "Fehler", formatMemberSince: () => "1.1.2023" }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ user: { display_name: "Paula" } }) }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => confirmMock }));
const invalidation = { reload: null };
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: (callback, resources = []) => { if (resources.includes("users")) invalidation.reload = callback; } }));
vi.mock("sonner", () => ({ toast: toastMock }));

const { default: MyMembershipPage, ConsentsCard } = await import("./MyMembershipPage");
const membership = {
  member_status: "active", membership_type: "ordinary", member_number: "12", member_since: "2023-01-01",
  // Käme vom Server je wieder eine interne Notiz mit, zeigt die Seite sie trotzdem nicht (#345).
  notes: "intern: zahlt spät",
  history: [{ at: "2026-09-21T10:00:00+00:00", from_status: "none", to_status: "active", source: "dolibarr", notes: "intern" }],
};

beforeEach(() => vi.clearAllMocks());

const renderPage = () => render(<MemoryRouter><MyMembershipPage /></MemoryRouter>);
// Die Einwilligungen stehen seit „Mein Bereich“ (#2059) unter Datenschutz → Einwilligungen - dieselbe Karte.
const renderConsents = () => render(<MemoryRouter><ConsentsCard /></MemoryRouter>);

test("mit bestätigter Zuordnung steht der Beitragsstand samt Stand-Datum da", async () => {
  apiMock.get.mockResolvedValue({ data: { membership, is_active_member: true, dolibarr: {
    connected: true, led_by_dolibarr: true, as_of: "2026-09-21T10:00:00+00:00", stale: false, paid_until: "2025-12-31", membership_ends: null,
    functions: [{ label: "Kassier:in", since: "2026-03-01" }],
    fee: { required: true, status: "due", next_due: "2026-01-01", amount: 50, currency: "EUR", discount: { kind: "none", label: "" }, payer: "self" },
    link: { status: "verified" },
  } } });
  renderPage();
  const card = await screen.findByTestId("membership-fee-card");
  expect(card).toHaveTextContent("fällig");
  expect(card).toHaveTextContent("Nächster Beitrag seit Do 1. Jänner offen");
  expect(card).toHaveTextContent("Funktion im Verein: Kassier:in");
  expect(card).toHaveTextContent("Stand aus der Mitgliederverwaltung vom");
  expect(screen.queryByTestId("membership-link-card")).toBeNull();
});

test("ohne Zuordnung lässt sie sich anfragen – bestätigt wird sie vom Vorstand", async () => {
  const user = userEvent.setup();
  apiMock.get.mockResolvedValue({ data: { membership: null, is_active_member: false, dolibarr: { connected: true, led_by_dolibarr: false, link: null } } });
  apiMock.post.mockResolvedValue({ data: { status: "requested" } });
  renderPage();
  expect(await screen.findByTestId("membership-link-card")).toHaveTextContent("eine Mitgliedsnummer allein reicht dafür nicht");
  await user.type(screen.getByTestId("membership-link-ref"), " 12 ");
  await user.click(screen.getByTestId("membership-link-request"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/membership/dolibarr/link-request", { member_ref: "12" }));
});

test("der Eintrag im Verzeichnis ist nur Anzeige: mit Einwilligung mit Namen, ohne anonym (#1536)", async () => {
  const me = { membership, is_active_member: true, dolibarr: null };
  let directory = { eligible: true, listed: true, blocked: false, editorial: true, slug: "paula", follows_consent: true, consent_state: "given", anonymous: false, entry: { display_name: "Paula", gamertag: "paula", photo_url: "", bio: "", games: [], platforms: [] } };
  apiMock.get.mockImplementation(async (url) => ({ data: url === "/membership/me/directory" ? directory : me }));
  const { unmount } = renderPage();
  expect(await screen.findByTestId("membership-directory-status")).toHaveTextContent("Du stehst mit Namen und Foto im Mitgliederverzeichnis.");
  expect(screen.getByTestId("membership-directory-link")).toHaveAttribute("href", "/members/paula");
  expect(screen.getByTestId("membership-directory-source")).toHaveTextContent("Gesteuert über deine Einwilligungen. Bio, Foto und Funktion pflegt der Vorstand.");
  // Kein Schalter und kein Formular mehr: das Mitglied trägt sich nicht selbst ein oder aus.
  expect(screen.queryByTestId("membership-directory-switch")).toBeNull();
  expect(screen.queryByTestId("membership-directory-form")).toBeNull();
  unmount();

  directory = { ...directory, listed: false, slug: null, consent_state: "none", anonymous: true };
  renderPage();
  expect(await screen.findByTestId("membership-directory-status")).toHaveTextContent("nur anonym, ohne Namen und Bild");
  expect(screen.queryByTestId("membership-directory-link")).toBeNull();
  expect(screen.getByTestId("membership-directory-consents")).toHaveAttribute("href", "/einstellungen/datenschutz?tab=einwilligungen");
  expect(apiMock.put).not.toHaveBeenCalled();
});

test("eingewilligt, aber offline: kein Text über anonym und kein Weg zu den Einwilligungen (#1536)", async () => {
  const me = { membership, is_active_member: true, dolibarr: null };
  const directory = { eligible: true, listed: false, blocked: false, editorial: true, slug: null, follows_consent: true, consent_state: "given", anonymous: false, entry: { display_name: "Paula", gamertag: "paula", photo_url: "", bio: "", games: [], platforms: [] } };
  apiMock.get.mockImplementation(async (url) => ({ data: url === "/membership/me/directory" ? directory : me }));
  renderPage();
  expect(await screen.findByTestId("membership-directory-status")).toHaveTextContent("Dein Eintrag ist gerade offline.");
  expect(screen.getByTestId("membership-directory-status")).not.toHaveTextContent("anonym");
  expect(screen.queryByTestId("membership-directory-consents")).toBeNull();
});

test("Einwilligungen aus der Mitgliederverwaltung: Stand, Zustimmen nur nach dem Lesen, Widerruf sofort (#329)", async () => {
  const user = userEvent.setup();
  const me = { membership, is_active_member: true, dolibarr: { connected: true, led_by_dolibarr: true, as_of: "2026-09-21T10:00:00+00:00", stale: false, functions: [], fee: { required: false, status: "not_required" }, link: { status: "verified" } } };
  let consents = [
    { code: "fotos", label: "Fotos auf der Website", state: "given", version: 1, current_version: 2, moment: "2026-01-10T10:00:00+01:00", can_give: true, can_withdraw: true, text: "Fotos von Veranstaltungen dürfen erscheinen.", text_changed: true },
    { code: "newsletter", label: "Newsletter", state: "none", version: 0, current_version: 1, moment: null, can_give: true, can_withdraw: false, text: "Ich möchte den Newsletter bekommen.", text_changed: false },
  ];
  apiMock.get.mockImplementation(async (url) => ({ data: url === "/membership/me/consents" ? { available: true, consents } : url === "/membership/me/directory" ? { eligible: false } : me }));
  apiMock.put.mockResolvedValue({ data: { eligible: false } });
  apiMock.post.mockImplementation(async (url, body) => {
    consents = consents.map((row) => (row.code === body.code ? { ...row, state: body.decision, version: body.decision === "given" ? body.version : row.version, can_give: body.decision !== "given", can_withdraw: body.decision === "given", text_changed: false } : row));
    return { data: { ok: true, result: { code: body.code, state: body.decision, version: body.version || 0, recorded: true }, consents } };
  });
  renderConsents();
  const card = await screen.findByTestId("membership-consents-card");
  expect(card).toHaveTextContent("Meine Einwilligungen");
  expect(screen.getByTestId("consent-state-fotos")).toHaveTextContent("Zugestimmt");
  expect(screen.getByTestId("consent-changed-fotos")).toBeInTheDocument();
  expect(screen.getByTestId("consent-state-newsletter")).toHaveTextContent("Noch nicht entschieden");
  expect(screen.queryByTestId("consent-give-newsletter")).toBeNull();

  await user.click(screen.getByTestId("consent-open-newsletter"));
  expect(screen.getByTestId("consent-text-newsletter")).toHaveTextContent("Ich möchte den Newsletter bekommen.");
  await user.click(screen.getByTestId("consent-give-newsletter"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/membership/me/consents", { code: "newsletter", decision: "given", version: 1 }));
  expect(await screen.findByTestId("consent-withdraw-newsletter")).toBeInTheDocument();
  expect(screen.getByTestId("consent-state-newsletter")).toHaveTextContent("Zugestimmt");

  await user.click(screen.getByTestId("consent-withdraw-fotos"));
  await waitFor(() => expect(apiMock.post).toHaveBeenLastCalledWith("/membership/me/consents", { code: "fotos", decision: "withdrawn" }));
  expect(await screen.findByText("Widerruf gespeichert.", { exact: false }).catch(() => null) || screen.getByTestId("consent-state-fotos")).toBeTruthy();
  expect(screen.getByTestId("consent-state-fotos")).toHaveTextContent("Widerrufen");
  expect(screen.queryByTestId("consent-changed-fotos")).toBeNull();
  expect(toastMock.success).toHaveBeenCalledWith("Widerruf gespeichert.");
});

const ledMe = { membership, is_active_member: true, dolibarr: { connected: true, led_by_dolibarr: true, as_of: "2026-09-21T10:00:00+00:00", stale: false, functions: [], fee: { required: false, status: "not_required" }, link: { status: "verified" } } };

test("Einwilligungen (#1537): der Text der zugestimmten Fassung bleibt lesbar, bei neuer Fassung stehen beide da", async () => {
  const user = userEvent.setup();
  const consents = [
    { code: "newsletter", label: "Newsletter", state: "given", version: 3, current_version: 3, moment: "2026-01-10T10:00:00+01:00", can_give: false, can_withdraw: true, text: "Newsletter, Fassung 3.", given_text: "Newsletter, Fassung 3.", text_changed: false },
    { code: "fotos", label: "Fotos", state: "given", version: 1, current_version: 2, moment: "2026-01-10T10:00:00+01:00", can_give: true, can_withdraw: true, text: "Fotos, Fassung 2.", given_text: "Fotos, Fassung 1.", text_changed: true },
    { code: "spiel", label: "Spielberichte", state: "given", version: 1, current_version: 2, moment: "2026-01-10T10:00:00+01:00", can_give: true, can_withdraw: true, text: "Spielberichte, Fassung 2.", given_text: null, text_changed: true },
  ];
  apiMock.get.mockImplementation(async (url) => ({ data: url === "/membership/me/consents" ? { available: true, consents } : url === "/membership/me/directory" ? { eligible: false } : ledMe }));
  renderConsents();
  const card = await screen.findByTestId("membership-consents-card");
  // Solange das Modul kein Pflicht-Kennzeichen liefert, sagt die Karte nichts über Pflicht oder Freiwilligkeit.
  expect(card).not.toHaveTextContent(/freiwillig|Pflicht/i);

  // Erteilt, keine neue Fassung: kein Zustimmen, aber der Text ist lesbar.
  expect(screen.queryByTestId("consent-give-newsletter")).toBeNull();
  await user.click(screen.getByTestId("consent-open-newsletter"));
  expect(screen.getByTestId("consent-given-text-newsletter")).toHaveTextContent("Newsletter, Fassung 3.");
  expect(screen.queryByTestId("consent-give-newsletter")).toBeNull();

  // Neue Fassung: die zugestimmte und die neue nebeneinander.
  await user.click(screen.getByTestId("consent-open-fotos"));
  expect(screen.getByTestId("consent-given-text-fotos")).toHaveTextContent("Fotos, Fassung 1.");
  expect(screen.getByTestId("consent-given-text-fotos")).toHaveTextContent("Fassung 1");
  expect(screen.getByTestId("consent-current-text-fotos")).toHaveTextContent("Fotos, Fassung 2.");
  expect(screen.getByTestId("consent-give-fotos")).toBeInTheDocument();

  // Die alte Fassung kennt die Website nicht: das steht da, und die aktuelle.
  await user.click(screen.getByTestId("consent-open-spiel"));
  expect(screen.getByTestId("consent-given-missing-spiel")).toHaveTextContent(/^Den Text der Fassung vom Sa 10\. Jänner, der du zugestimmt hast, haben wir nicht\. Aktuelle Fassung:$/);
  expect(screen.getByTestId("consent-current-text-spiel")).toHaveTextContent("Spielberichte, Fassung 2.");
});

test("Einwilligungen (Codex-Prüfung #1547): auch „Ich stimme zu“ fragt nach – Abbrechen schickt nichts", async () => {
  const user = userEvent.setup();
  const consents = [{ code: "fotos", label: "Fotos", state: "none", version: 0, current_version: 2, moment: null, can_give: true, can_withdraw: false, text: "Fotos, Fassung 2.", given_text: null, text_changed: false }];
  apiMock.get.mockImplementation(async (url) => ({ data: url === "/membership/me/consents" ? { available: true, consents } : url === "/membership/me/directory" ? { eligible: false } : ledMe }));
  apiMock.post.mockResolvedValue({ data: { ok: true, result: { code: "fotos", state: "given", version: 2, recorded: true }, consents: [{ ...consents[0], state: "given", version: 2, can_give: false, can_withdraw: true, given_text: "Fotos, Fassung 2." }] } });
  renderConsents();
  await user.click(await screen.findByTestId("consent-open-fotos"));
  confirmMock.mockResolvedValueOnce(false);
  await user.click(screen.getByTestId("consent-give-fotos"));
  expect(confirmMock).toHaveBeenCalledWith(expect.objectContaining({ title: "„Fotos“ zustimmen?", confirmLabel: "Zustimmen" }));
  expect(apiMock.post).not.toHaveBeenCalled();
  expect(screen.getByTestId("consent-state-fotos")).toHaveTextContent("Noch nicht entschieden");

  await user.click(screen.getByTestId("consent-give-fotos"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/membership/me/consents", { code: "fotos", decision: "given", version: 2 }));
  expect(confirmMock).toHaveBeenCalledTimes(2);
});

test("Einwilligungen (#1537): antwortet die Mitgliederverwaltung nicht, steht das da – mit „Nochmal versuchen“", async () => {
  const user = userEvent.setup();
  let answer = { available: false, reason: "unavailable", text: "Die Mitgliederverwaltung antwortet gerade nicht (nicht erreichbar)." };
  apiMock.get.mockImplementation(async (url) => ({ data: url === "/membership/me/consents" ? answer : url === "/membership/me/directory" ? { eligible: false } : ledMe }));
  renderConsents();
  const card = await screen.findByTestId("membership-consents-card");
  expect(screen.getByTestId("consents-error")).toHaveTextContent("nicht geladen");
  expect(screen.getByTestId("consents-error")).toHaveTextContent("antwortet gerade nicht");

  answer = { available: true, consents: [{ code: "fotos", label: "Fotos", state: "none", version: 0, current_version: 1, moment: null, can_give: true, can_withdraw: false, text: "Fotos.", given_text: null, text_changed: false }] };
  await user.click(screen.getByTestId("consents-retry"));
  expect(await screen.findByTestId("consent-fotos")).toBeInTheDocument();
  expect(card).toBeInTheDocument();
  expect(screen.queryByTestId("consents-error")).toBeNull();
});

test("Einwilligungen (#1537): ein Netzfehler ist ein Fehler, keine verschwundene Karte; ohne Zuordnung bleibt sie weg", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/membership/me/consents") throw new Error("Network Error");
    return { data: url === "/membership/me/directory" ? { eligible: false } : ledMe };
  });
  const { unmount } = renderConsents();
  expect(await screen.findByTestId("consents-error")).toHaveTextContent("nicht geladen");
  unmount();

  apiMock.get.mockImplementation(async (url) => ({ data: url === "/membership/me/consents" ? { available: false, reason: "not_linked" } : url === "/membership/me/directory" ? { eligible: false } : ledMe }));
  renderConsents();
  await screen.findByTestId("membership-fee-card").catch(() => null);
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/membership/me/consents"));
  expect(screen.queryByTestId("membership-consents-card")).toBeNull();
});

test("ein gesperrter Eintrag zeigt nur den Hinweis", async () => {
  const me = { membership, is_active_member: true, dolibarr: null };
  const directory = { eligible: true, listed: false, blocked: true, editorial: false, slug: "paula", entry: { display_name: "Paula", gamertag: "paula", games: [], platforms: [], bio: "" } };
  apiMock.get.mockImplementation(async (url) => ({ data: url === "/membership/me/directory" ? directory : me }));
  renderPage();
  expect(await screen.findByTestId("membership-directory-blocked")).toHaveTextContent("gesperrt");
  expect(screen.queryByTestId("membership-directory-switch")).toBeNull();
});

test("ist Dolibarr nicht angebunden, bleibt die Seite wie bisher", async () => {
  apiMock.get.mockResolvedValue({ data: { membership, is_active_member: true, dolibarr: null } });
  renderPage();
  await waitFor(() => expect(screen.getAllByText("Aktives Mitglied").length).toBeGreaterThan(0));
  expect(screen.queryByText(/zahlt spät/)).toBeNull();
  expect(screen.queryByText(/„intern/)).toBeNull();
  expect(screen.getByText("aus der Mitgliederverwaltung übernommen")).toBeInTheDocument();
  expect(screen.queryByTestId("membership-fee-card")).toBeNull();
  expect(screen.queryByTestId("membership-link-card")).toBeNull();
});

test("Vereinsakte (#324): mit dem Einladungscode wird das Konto gebunden, danach steht der Stand da", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/membership/me/identity") return { data: { available: true, status: "none", capabilities: [] } };
    return { data: { membership, is_active_member: true, dolibarr: { connected: true, led_by_dolibarr: false, link: { status: "verified" } } } };
  });
  apiMock.post.mockResolvedValue({ data: { available: true, status: "bound", capabilities: ["documents"], capability_labels: ["Dokumente"], linked_at: "2026-09-24T10:00:00Z" } });
  const user = userEvent.setup();
  renderPage();
  expect(await screen.findByTestId("membership-identity-hint")).toHaveTextContent("Einladungscode vom Vorstand");
  expect(screen.getByTestId("membership-identity-claim")).toBeDisabled();
  await user.type(screen.getByTestId("membership-identity-code"), " LION-1234 ");
  await user.click(screen.getByTestId("membership-identity-claim"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/membership/me/identity", { code: "LION-1234" }));
  expect(await screen.findByTestId("membership-identity-bound")).toHaveTextContent("Dokumente");
  expect(screen.getByTestId("membership-identity-documents")).toHaveAttribute("href", "/einstellungen/verein/dokumente");
  expect(toastMock.success).toHaveBeenCalled();
});

test("Vereinsakte (#324): ein falscher Code zeigt die Antwort des Servers, widerrufen bleibt der Weg offen", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/membership/me/identity") return { data: { available: true, status: "revoked", capabilities: [], revoked_at: "2026-09-24T12:00:00Z" } };
    return { data: { membership, is_active_member: true, dolibarr: { connected: true, led_by_dolibarr: false, link: { status: "verified" } } } };
  });
  apiMock.post.mockRejectedValue({ response: { data: { detail: "Der Code passt nicht." } } });
  const user = userEvent.setup();
  renderPage();
  expect(await screen.findByTestId("membership-identity-hint")).toHaveTextContent("widerrufen");
  await user.type(screen.getByTestId("membership-identity-code"), "FALSCH");
  await user.click(screen.getByTestId("membership-identity-claim"));
  await waitFor(() => expect(toastMock.error).toHaveBeenCalledWith("Der Code passt nicht."));
  expect(screen.getByTestId("membership-identity-form")).toBeInTheDocument();
});

test("Vereinsakte (#531): mit bestätigter Zuordnung und Modul 1.4.0 ist alles ohne Code verbunden", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/membership/me/identity") return { data: { available: true, status: "bound", via: "member", member_ref: "12", linked: true, capabilities: ["documents", "profile", "website"], capability_labels: ["Dokumente", "eigene Daten", "Website-Profil"], linked_at: "2026-09-24T10:00:00Z", right_missing: false } };
    return { data: { membership, is_active_member: true, dolibarr: { connected: true, led_by_dolibarr: false, link: { status: "verified" } } } };
  });
  renderPage();
  expect(await screen.findByTestId("membership-identity-bound")).toHaveTextContent("über deine Mitgliedsnummer 12");
  expect(screen.queryByTestId("membership-identity-form")).toBeNull();
  expect(screen.queryByTestId("membership-identity-right-missing")).toBeNull();
});

test("Vereinsakte (#531): fehlt dem API-Benutzer das Recht, steht es beim Mitglied; altes Modul lässt den Code offen", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/membership/me/identity") return { data: { available: true, status: "bound", via: "member", member_ref: "12", linked: true, capabilities: [], linked_at: "2026-09-24T10:00:00Z", right_missing: true } };
    return { data: { membership, is_active_member: true, dolibarr: { connected: true, led_by_dolibarr: false, link: { status: "verified" } } } };
  });
  renderPage();
  expect(await screen.findByTestId("membership-identity-right-missing")).toHaveTextContent("noch nicht im Namen der Mitglieder");

  apiMock.get.mockImplementation(async (url) => {
    if (url === "/membership/me/identity") return { data: { available: true, status: "none", linked: true, member_ref: "12", module_too_old: true, capabilities: [] } };
    return { data: { membership, is_active_member: true, dolibarr: { connected: true, led_by_dolibarr: false, link: { status: "verified" } } } };
  });
  renderPage();
  expect(await screen.findByText(/Vereinsmodul ab 1.4.0/)).toBeInTheDocument();
  expect(screen.getAllByTestId("membership-identity-form").length).toBeGreaterThan(0);
});

const SELF = {
  available: true, changeable: ["address", "zip", "town", "country_code", "phone", "phone_mobile", "email"], status_labels: {},
  profile: { member_id: 12, ref: "12", firstname: "Paula", lastname: "Beispiel", birth: "1990-05-04", address: "Teststraße 1", zip: "6410", town: "Testdorf", country_code: "AT",
    phone: "", phone_mobile: "+43 660 0000000", email: "paula@example.test", member_type: "Ordentliches Mitglied", status: "active", version: "v1", direct: ["phone", "phone_mobile"], exit: null },
  requests: [{ external_id: "web-change-1", kind: "change", changes: { address: "Neue Gasse 2" }, status: "received", status_label: "beim Vorstand", received_at: "2026-09-24T12:00:00Z" }],
};

function mockSelf(self) {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/membership/me/self-service") return { data: self };
    if (url === "/membership/me/identity") return { data: { available: true, status: "bound", capabilities: ["documents", "profile"], capability_labels: ["Dokumente", "eigene Daten"], linked_at: "2026-09-24T10:00:00Z" } };
    return { data: { membership, is_active_member: true, dolibarr: { connected: true, led_by_dolibarr: false, link: { status: "verified" } } } };
  });
}

test("Meine Daten (#329): nur geänderte Felder gehen mit dem gesehenen Stand raus, Eingereichtes steht darunter", async () => {
  mockSelf(SELF);
  apiMock.post.mockResolvedValue({ data: { external_id: "web-change-2", kind: "change", status: "applied", status_label: "übernommen", changes: { phone_mobile: "+43 660 1234567" } } });
  const user = userEvent.setup();
  renderPage();
  const card = await screen.findByTestId("membership-self-card");
  expect(screen.getByTestId("membership-self-identity")).toHaveTextContent("Paula Beispiel · Ordentliches Mitglied · Nr. 12");
  expect(card).toHaveTextContent("Telefon und Mobil übernimmt der Verein sofort");
  expect(screen.getByTestId("membership-self-request-web-change-1")).toHaveTextContent("Änderung: Straße und Hausnummer: Neue Gasse 2");
  expect(screen.getByTestId("membership-self-request-web-change-1")).toHaveTextContent("beim Vorstand");
  expect(screen.getByTestId("membership-self-save")).toBeDisabled();
  const mobile = screen.getByTestId("membership-self-field-phone_mobile");
  await user.clear(mobile);
  await user.type(mobile, "+43 660 1234567");
  await user.click(screen.getByTestId("membership-self-save"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/membership/me/self-service/changes", { version: "v1", changes: { phone_mobile: "+43 660 1234567" } }));
  await waitFor(() => expect(toastMock.success).toHaveBeenCalledWith("Übernommen – deine Daten sind aktuell."));
});

test("Austritt (#329): nach der Rückfrage geht die Erklärung raus, der letzte Tag kommt vom Verein", async () => {
  mockSelf(SELF);
  apiMock.post.mockResolvedValue({ data: { external_id: "web-exit-1", kind: "exit", status: "received", last_day: "2026-12-31", wished_too_early: true, notice_day: "2026-09-24" } });
  const user = userEvent.setup();
  renderPage();
  await screen.findByTestId("membership-self-exit");
  await user.click(screen.getByTestId("membership-self-exit-button"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/membership/me/self-service/exit", {}));
  await waitFor(() => expect(toastMock.success).toHaveBeenCalledWith(expect.stringContaining("Do 31. Dezember")));
  expect(toastMock.success).toHaveBeenCalledWith(expect.stringContaining("Wunschdatum lag vor der Kündigungsfrist"));
});

test("Meine Daten (#329): mit der einmaligen Freigabe gilt die nächste Änderung sofort, auch die E-Mail", async () => {
  mockSelf(SELF);
  const { unmount } = renderPage();
  const card = await screen.findByTestId("membership-self-card");
  expect(screen.queryByTestId("membership-self-once")).toBeNull();
  expect(card).toHaveTextContent("Eine neue E-Mail-Adresse braucht den Vorstand.");
  unmount();

  mockSelf({ ...SELF, profile: { ...SELF.profile, direct_once: true } });
  renderPage();
  expect(await screen.findByTestId("membership-self-once")).toHaveTextContent("Deine nächste Änderung gilt sofort – auch eine neue E-Mail-Adresse.");
  expect(screen.getByTestId("membership-self-card")).not.toHaveTextContent("braucht den Vorstand");
});

test("Austritt geplant: nur noch der Stand, kein Knopf", async () => {
  mockSelf({ ...SELF, profile: { ...SELF.profile, exit: { status: "planned", reason: "", notice_day: "2026-09-24", last_day: "2026-12-31" } } });
  renderPage();
  expect(await screen.findByTestId("membership-self-exit-planned")).toHaveTextContent("Austritt geplant: letzter Tag der Mitgliedschaft Do 31. Dezember");
  expect(screen.queryByTestId("membership-self-exit-button")).not.toBeInTheDocument();
});

test("Mein Website-Profil (#260, Vereine 1.2): Felder des Vereins, nur Geändertes geht raus, der Stand der Einwilligung steht dabei", async () => {
  const fields = [
    { code: "gamertag", label: "Gamertag", type: "text", editable: true, value: "LionKing", max_length: 40 },
    { code: "games", label: "Spiele", type: "text", editable: true, value: "TFT", max_length: 255 },
    { code: "hauptspiel", label: "Hauptspiel", type: "select", editable: true, value: "tft", options: [{ code: "tft", label: "TFT" }, { code: "rl", label: "Rocket League" }] },
    { code: "streamer", label: "Streamt", type: "boolean", editable: true, value: false },
    { code: "dabei_seit", label: "Dabei seit", type: "date", editable: false, value: "2023-01-01" },
  ];
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/membership/me/website-profile") return { data: { available: true, consent: "profil", given: false, fields } };
    return { data: { membership, is_active_member: true, dolibarr: { connected: true, led_by_dolibarr: false, link: { status: "verified" } } } };
  });
  apiMock.put.mockResolvedValue({ data: { available: true, consent: "profil", given: false, fields } });
  const user = userEvent.setup();
  renderPage();
  const card = await screen.findByTestId("membership-website-card");
  expect(screen.getByTestId("membership-website-state")).toHaveTextContent("erst, wenn du der Nennung zugestimmt hast");
  expect(screen.getByTestId("membership-website-gamertag")).toHaveValue("LionKing");
  expect(screen.getByTestId("membership-website-dabei_seit")).toHaveTextContent("2023-01-01");
  expect(screen.getByTestId("membership-website-save")).toBeDisabled();
  await user.type(screen.getByTestId("membership-website-games"), ", Rocket League");
  await user.selectOptions(screen.getByTestId("membership-website-hauptspiel"), "rl");
  await user.click(screen.getByTestId("membership-website-streamer"));
  await user.click(screen.getByTestId("membership-website-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/membership/me/website-profile", { fields: { games: "TFT, Rocket League", hauptspiel: "rl", streamer: true } }));
  await waitFor(() => expect(toastMock.success).toHaveBeenCalledWith("Website-Profil gespeichert."));
  expect(card).toBeInTheDocument();
});

test("ein Ladefehler beendet das Laden: Fehler mit „Nochmal versuchen“, danach die Seite (#983, #1152)", async () => {
  apiMock.get.mockRejectedValueOnce(Object.assign(new Error("boom"), { response: { status: 500 } }));
  renderPage();
  const error = await screen.findByTestId("public-error-state");
  expect(error).toHaveAttribute("data-kind", "error");
  expect(screen.getByText("Mitgliedschaft konnte nicht geladen werden")).toBeInTheDocument();
  apiMock.get.mockResolvedValue({ data: { membership: null, is_active_member: false, dolibarr: { connected: true, led_by_dolibarr: false, link: null } } });
  await userEvent.click(screen.getByTestId("public-error-retry"));
  await waitFor(() => expect(screen.queryByTestId("public-error-state")).toBeNull());
});

test("ein gescheitertes Nachladen lässt die Mitgliedschaft stehen und sagt es (#983)", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/membership/me") return { data: { membership: null, is_active_member: false, dolibarr: { connected: true, led_by_dolibarr: false, link: null } } };
    throw Object.assign(new Error("nicht da"), { response: { status: 404 } });
  });
  renderPage();
  await waitFor(() => expect(screen.queryByText("Lade Mitgliedschaft")).toBeNull());
  const before = document.body.textContent;
  apiMock.get.mockRejectedValue(Object.assign(new Error("boom"), { response: { status: 500 } }));
  await act(async () => { await invalidation.reload(); });
  expect(screen.getByTestId("load-stale")).toHaveTextContent("letzten Stand");
  expect(screen.queryByTestId("public-error-state")).toBeNull();
  expect(document.body.textContent.length).toBeGreaterThanOrEqual(before.length);
});

test("Mitgliedschaft (#2059): ohne Einwilligungen auf der Seite, dafür der Weg dorthin; Nummer, Beitrag und Meine Daten mit Anker", async () => {
  apiMock.get.mockImplementation(async (url) => ({ data: url === "/membership/me/consents" ? { available: true, consents: [] } : url === "/membership/me/directory" ? { eligible: false } : ledMe }));
  const { container } = renderPage();
  expect(await screen.findByTestId("membership-fee-card")).toHaveAttribute("id", "beitrag");
  expect(screen.queryByTestId("membership-consents-card")).toBeNull();
  expect(screen.getByTestId("membership-consents-link")).toHaveAttribute("href", "/einstellungen/datenschutz?tab=einwilligungen");
  expect(screen.getByTestId("membership-invoices-link")).toHaveAttribute("href", "/einstellungen/rechnungen");
  expect(container.querySelector("#nummer")).not.toBeNull();
  expect(apiMock.get).not.toHaveBeenCalledWith("/membership/me/consents");
});
