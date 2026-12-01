import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// Die Frage nach Browser-Benachrichtigungen (#1163, #1208): erscheint auf Zuruf (nach einer Anmeldung), erst mit der eigenen
// Erklärung (Aufruf, Check-in, Ergebnis), wartet, solange der Abo-Hinweis offen ist. „Ja, rufen“ holt erst dann die Frage
// des Browsers; „Später“ fragt bei der nächsten Anmeldung wieder.

const authState = { user: { id: "u1" } };
vi.mock("@/context/AuthContext", () => ({ useOptionalAuth: () => authState }));
const enableMock = vi.fn();
const syncMock = vi.fn(async () => "skipped");
vi.mock("@/lib/webPush", async (importOriginal) => {
  const actual = await importOriginal();
  return { ...actual, enableWebPush: (...args) => enableMock(...args), syncWebPush: (...args) => syncMock(...args) };
});
vi.mock("@/lib/api", () => ({ api: { get: vi.fn(async () => ({ data: { enabled: false } })), post: vi.fn() } }));

const { WebPushHost, loadWebPushHint } = await import("./WebPushHost");
const { WEB_PUSH_EYEBROW, WEB_PUSH_TITLE } = await import("./WebPushHint");
const { WEB_PUSH_EVENT } = await import("@/lib/webPush");
const { CALENDAR_HINT_CLOSED_EVENT, CALENDAR_HINT_EVENT } = await import("@/lib/calendarHint");

const CONFIG = { enabled: true, public_key: "BQQ" };
// Der Kasten lädt erst mit der ersten Frage (#2650) - hier vorab, damit er wie beim zweiten Mal sofort steht.
beforeAll(() => loadWebPushHint());

const ask = (mode = "ask", reason = "own") => act(() => { window.dispatchEvent(new CustomEvent(WEB_PUSH_EVENT, { detail: { mode, config: CONFIG, reason } })); });

beforeEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
  enableMock.mockReset();
  authState.user = { id: "u1" };
});

test("erscheint erst auf Zuruf und ruft den Browser nur nach einem Klick", async () => {
  enableMock.mockResolvedValue({ ok: true });
  render(<WebPushHost />);
  expect(screen.queryByTestId("web-push-hint")).toBeNull();
  ask();
  const hint = screen.getByTestId("web-push-hint");
  expect(hint).toHaveTextContent(WEB_PUSH_TITLE);
  expect(WEB_PUSH_TITLE).toBe("Sollen wir dich rufen, wenn du dran bist?");
  for (const title of ["Aufruf", "Check-in", "Ergebnis"]) expect(screen.getByTestId(`web-push-hint-line-${title}`)).toBeInTheDocument();
  expect(screen.getByTestId("web-push-hint-allow")).toHaveTextContent("Ja, rufen");
  expect(screen.getByTestId("web-push-hint-later")).toHaveTextContent("Später");
  expect(hint.className).toContain("tls-push-hint");
  expect(enableMock).not.toHaveBeenCalled();
  await userEvent.click(screen.getByTestId("web-push-hint-allow"));
  expect(enableMock).toHaveBeenCalledWith({ id: "u1" }, CONFIG);
  expect(screen.queryByTestId("web-push-hint")).toBeNull();
});

test("„Später“ schließt ohne Frage des Browsers - bei der nächsten Anmeldung kommt die Erklärung wieder", async () => {
  render(<WebPushHost />);
  ask();
  await userEvent.click(screen.getByTestId("web-push-hint-later"));
  expect(screen.queryByTestId("web-push-hint")).toBeNull();
  expect(enableMock).not.toHaveBeenCalled();
  expect(window.localStorage.getItem("tls-web-push-ask")).toBe("later");
  ask();
  expect(screen.getByTestId("web-push-hint")).toBeInTheDocument();
});

test("Tippflächen mindestens 44 Pixel", () => {
  render(<WebPushHost />);
  ask();
  for (const id of ["web-push-hint-allow", "web-push-hint-later"]) expect(screen.getByTestId(id).className).toContain("min-h-[44px]");
  expect(screen.getByTestId("web-push-hint-close").className).toContain("w-11 h-11");
});

test("wartet, solange der Abo-Hinweis offen ist", () => {
  render(<WebPushHost />);
  act(() => { window.dispatchEvent(new CustomEvent(CALENDAR_HINT_EVENT)); });
  ask();
  expect(screen.queryByTestId("web-push-hint")).toBeNull();
  act(() => { window.dispatchEvent(new CustomEvent(CALENDAR_HINT_CLOSED_EVENT)); });
  expect(screen.getByTestId("web-push-hint")).toBeInTheDocument();
});

test("wartet, solange der Rundgang läuft (#2690) - und hält ihn auf, solange sie steht", async () => {
  const { PUSH_OVERLAY, TOUR_OVERLAY, claimOverlay, overlayHeld, releaseOverlay } = await import("@/lib/overlayGate");
  render(<WebPushHost />);
  act(() => claimOverlay(TOUR_OVERLAY));
  ask();
  expect(screen.queryByTestId("web-push-hint")).toBeNull();
  act(() => releaseOverlay(TOUR_OVERLAY));
  expect(screen.getByTestId("web-push-hint")).toBeInTheDocument();
  expect(overlayHeld(PUSH_OVERLAY)).toBe(true);
  await userEvent.click(screen.getByTestId("web-push-hint-later"));
  expect(overlayHeld(PUSH_OVERLAY)).toBe(false);
});

test("am iPhone ohne Home-Bildschirm steht, wie es geht - ohne Frage des Browsers", async () => {
  render(<WebPushHost />);
  ask("ios-hint");
  expect(screen.getByTestId("web-push-hint")).toHaveTextContent("Zum Home-Bildschirm");
  expect(screen.queryByTestId("web-push-hint-allow")).toBeNull();
  await userEvent.click(screen.getByTestId("web-push-hint-ok"));
  expect(window.localStorage.getItem("tls-web-push-ask")).toBe("ios-seen");
});

test("ohne Konto keine Frage", () => {
  authState.user = null;
  render(<WebPushHost />);
  ask();
  expect(screen.queryByTestId("web-push-hint")).toBeNull();
});

test("die Zeile über der Frage nennt den Anlass: eigene Anmeldung oder das Team (#1208)", () => {
  render(<WebPushHost />);
  ask();
  expect(screen.getByTestId("web-push-hint-eyebrow")).toHaveTextContent(WEB_PUSH_EYEBROW.own);
  ask("ask", "team");
  expect(screen.getByTestId("web-push-hint-eyebrow")).toHaveTextContent("Dein Team ist angemeldet");
});

test("Kontowechsel: eine offene Frage von Konto A erscheint nicht bei Konto B (#1208)", () => {
  const view = render(<WebPushHost />);
  ask();
  expect(screen.getByTestId("web-push-hint")).toBeInTheDocument();
  authState.user = null;
  view.rerender(<WebPushHost />);
  expect(screen.queryByTestId("web-push-hint")).toBeNull();
  authState.user = { id: "u2" };
  view.rerender(<WebPushHost />);
  expect(screen.queryByTestId("web-push-hint")).toBeNull();
});
