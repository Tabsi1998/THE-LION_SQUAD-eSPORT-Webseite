import { act, render, screen } from "@testing-library/react";

// Der Kasten der Frage nach Browser-Benachrichtigungen lädt erst mit der ersten Frage (#2650): Der Start fordert ihn nicht
// an; bis er da ist, steht nichts (und Escape nimmt nichts weg), danach erscheint er.

vi.mock("@/context/AuthContext", () => ({ useOptionalAuth: () => ({ user: { id: "u1" } }) }));
vi.mock("@/lib/webPush", async (importOriginal) => ({ ...(await importOriginal()), syncWebPush: vi.fn(async () => "skipped") }));
vi.mock("@/lib/api", () => ({ api: { get: vi.fn(async () => ({ data: {} })), post: vi.fn() } }));

const gate = vi.hoisted(() => {
  let open;
  const promise = new Promise((resolve) => { open = resolve; });
  return { promise, open, requested: 0 };
});
vi.mock("./WebPushHint", async (importOriginal) => {
  gate.requested += 1;
  await gate.promise;
  return importOriginal();
});

const { WebPushHost } = await import("./WebPushHost");
const { WEB_PUSH_EVENT } = await import("@/lib/webPush");

test("erste Frage: Kasten lädt nach und erscheint dann", async () => {
  window.localStorage.clear();
  render(<WebPushHost />);
  expect(gate.requested).toBe(0);
  act(() => { window.dispatchEvent(new CustomEvent(WEB_PUSH_EVENT, { detail: { mode: "ask", reason: "own" } })); });
  expect(screen.queryByTestId("web-push-hint")).toBeNull();
  act(() => { window.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Escape" })); });
  expect(window.localStorage.getItem("tls-web-push-ask")).toBeNull();
  await act(async () => { gate.open(); });
  expect(await screen.findByTestId("web-push-hint")).toBeInTheDocument();
  expect(gate.requested).toBe(1);
});
