import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { CHAT_FULLSCREEN_ATTR } from "@/pages/user/messages/useChatFullscreen";

// Gruppen-Chats (#2640): gemeinsame Ansicht für Team-, Turnier- und Match-Chat - am Handy als Vollbild, fremde
// Nachrichten lassen sich melden. Erfundene Daten, keine echten Personen.

const apiMock = { get: vi.fn(async () => ({ data: [] })), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_e, fallback) => fallback, resolveMediaUrl: (v) => v || "" }));
const promptState = { prompt: vi.fn() };
vi.mock("@/components/tls/ConfirmDialog", () => ({ useOptionalPrompt: () => promptState.prompt }));
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("sonner", () => ({ toast: toastMock }));

const { GroupChat } = await import("./GroupChat");

const ME = { id: "u-1", username: "neonfalke" };
const MESSAGES = [
  { id: "m-1", user_id: "u-2", author: { display_name: "PixelPanther" }, message: "Lobby steht" },
  { id: "m-2", user_id: "u-1", author: { display_name: "NeonFalke" }, message: "Bin da" },
];
const attachments = { drafts: [], remove: () => {}, addFiles: () => {}, onPaste: () => {}, canSend: (text) => Boolean(String(text || "").trim()), attachmentIds: [] };

let query;
function screenWidth(small) {
  query = new globalThis.EventTarget();
  query.matches = small;
  window.matchMedia = vi.fn(() => query);
}

function show(props = {}) {
  return render(
    <MemoryRouter>
      <GroupChat testId="team-chat" title="Team-Chat" subtitle="Lions Rocket" user={ME} messages={MESSAGES} text="" onTextChange={() => {}} onSend={vi.fn()} attachments={attachments} {...props} />
    </MemoryRouter>,
  );
}

const marked = () => document.documentElement.hasAttribute(CHAT_FULLSCREEN_ATTR);

beforeEach(() => {
  apiMock.post.mockReset();
  promptState.prompt = vi.fn();
  toastMock.success.mockReset();
  toastMock.error.mockReset();
});

afterEach(() => {
  delete window.matchMedia;
});

test("am Handy: Antippen der Eingabe öffnet das Vollbild, Zurück führt auf die Seite und gibt alles frei", () => {
  screenWidth(true);
  const view = show();
  const shell = screen.getByTestId("team-chat-composer").parentElement;
  expect(shell.hasAttribute("data-fullscreen")).toBe(false);
  expect(marked()).toBe(false);

  fireEvent.focus(screen.getByTestId("team-chat").querySelector("textarea"));
  expect(shell).toHaveAttribute("data-fullscreen", "1");
  expect(shell).toHaveClass("tls-chat-shell");
  expect(shell).toHaveAttribute("role", "dialog");
  expect(marked()).toBe(true);
  expect(screen.getByTestId("team-chat-header")).toHaveTextContent("Lions Rocket");

  fireEvent.click(screen.getByTestId("team-chat-back"));
  expect(shell.hasAttribute("data-fullscreen")).toBe(false);
  expect(marked()).toBe(false);
  view.unmount();
});

test("am Handy: der Knopf neben der Überschrift öffnet, Esc schließt; Verlassen der Seite räumt auf", () => {
  screenWidth(true);
  const view = show();
  fireEvent.click(screen.getByTestId("team-chat-expand"));
  expect(marked()).toBe(true);
  fireEvent.keyDown(screen.getByTestId("team-chat-header"), { key: "Escape" });
  expect(marked()).toBe(false);

  fireEvent.click(screen.getByTestId("team-chat-expand"));
  expect(marked()).toBe(true);
  view.unmount();
  expect(marked()).toBe(false);
});

test("Drehen ins Breitformat schließt das Vollbild, und es springt danach nicht von selbst wieder auf", async () => {
  screenWidth(true);
  const view = show();
  fireEvent.click(screen.getByTestId("team-chat-expand"));
  expect(marked()).toBe(true);
  query.matches = false;
  fireEvent(query, new Event("change"));
  await waitFor(() => expect(marked()).toBe(false));
  query.matches = true;
  fireEvent(query, new Event("change"));
  expect(marked()).toBe(false);
  view.unmount();
});

test("Tablet und PC: eingebettet wie bisher, Antippen der Eingabe ändert nichts", () => {
  screenWidth(false);
  const view = show();
  fireEvent.focus(screen.getByTestId("team-chat").querySelector("textarea"));
  fireEvent.click(screen.getByTestId("team-chat-expand"));
  expect(marked()).toBe(false);
  expect(screen.getByTestId("team-chat-composer").parentElement.hasAttribute("data-fullscreen")).toBe(false);
  view.unmount();
});

test("ein Hinweis statt des Chats (nicht angemeldet): kein Vollbild, keine Eingabe", () => {
  screenWidth(true);
  const view = show({ notice: "Melde dich an." });
  expect(screen.queryByTestId("team-chat-expand")).toBeNull();
  expect(screen.queryByTestId("team-chat-composer")).toBeNull();
  expect(screen.getByTestId("team-chat")).toHaveTextContent("Melde dich an.");
  view.unmount();
});

test("Melden: nur fremde Nachrichten; die Meldung geht in der Form der App an die Moderation", async () => {
  screenWidth(false);
  promptState.prompt = vi.fn(async () => "Spoiler ohne Warnung");
  apiMock.post.mockResolvedValue({ data: { ok: true } });
  const view = show();
  expect(screen.queryByTestId("team-chat-report-m-2")).toBeNull();
  const flag = screen.getByTestId("team-chat-report-m-1");
  expect(flag).toHaveAccessibleName("Nachricht von PixelPanther melden");
  fireEvent.click(flag);
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/moderation/reports", {
    target_user_id: "u-2",
    category: "other",
    details: "Spoiler ohne Warnung\n\nGemeldete Nachricht (m-1): „Lobby steht“",
    message_id: null,
  }));
  expect(toastMock.success).toHaveBeenCalled();
  view.unmount();
});

test("Melden abgebrochen oder zu kurz: nichts geht hinaus; ohne Rückfrage-Rahmen kein Fähnchen", async () => {
  screenWidth(false);
  promptState.prompt = vi.fn(async () => null);
  let view = show();
  fireEvent.click(screen.getByTestId("team-chat-report-m-1"));
  await waitFor(() => expect(promptState.prompt).toHaveBeenCalled());
  promptState.prompt.mockResolvedValueOnce("doof");
  fireEvent.click(screen.getByTestId("team-chat-report-m-1"));
  await waitFor(() => expect(promptState.prompt).toHaveBeenCalledTimes(2));
  expect(apiMock.post).not.toHaveBeenCalled();
  view.unmount();

  promptState.prompt = null;
  view = show();
  expect(screen.queryByTestId("team-chat-report-m-1")).toBeNull();
  view.unmount();
});

test("Senden mit Enter, Umschalt+Enter nicht; nur lesen: Fußzeile statt Eingabe", () => {
  screenWidth(false);
  const onSend = vi.fn();
  let view = show({ onSend, text: "Hallo" });
  const textarea = screen.getByTestId("team-chat").querySelector("textarea");
  fireEvent.keyDown(textarea, { key: "Enter", shiftKey: true });
  expect(onSend).not.toHaveBeenCalled();
  fireEvent.keyDown(textarea, { key: "Enter" });
  expect(onSend).toHaveBeenCalledTimes(1);
  view.unmount();

  view = show({ canWrite: false, footer: <span>Das Match ist beendet.</span> });
  expect(screen.queryByTestId("team-chat-composer")).toBeNull();
  expect(screen.getByTestId("team-chat")).toHaveTextContent("Das Match ist beendet.");
  view.unmount();
});

test("Prestige am Namen (#2755): der Chat zeigt Stern und Stufe, ohne Prestige bleibt der Name schlicht", () => {
  screenWidth(false);
  show({ messages: [
    { id: "m-3", user_id: "u-3", author: { display_name: "GoldGazelle", prestige: 4 }, message: "GG" },
    { id: "m-4", user_id: "u-4", author: { display_name: "StilleSeele" }, message: "Hallo" },
  ] });
  const legend = screen.getByTestId("team-chat-author-m-3");
  expect(legend).toHaveAttribute("data-prestige", "4");
  expect(legend).toHaveClass("tls-pname--p4");
  expect(legend).toHaveTextContent("GoldGazelle, Prestige 4");
  expect(legend.querySelector(".tls-pname__sigil")).not.toBeNull();
  const plain = screen.getByTestId("team-chat-author-m-4");
  expect(plain).not.toHaveAttribute("data-prestige");
  expect(plain).toHaveTextContent(/^StilleSeele$/);
});
