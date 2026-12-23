// @vitest-environment node
import { readFileSync } from "node:fs";
import vm from "node:vm";
import { describe, expect, test, vi } from "vitest";

const source = readFileSync(new URL("../../public/service-worker.js", import.meta.url), "utf8");

function worker(fetchResult = vi.fn()) {
  const handlers = {};
  const cache = { match: vi.fn(), put: vi.fn(), keys: vi.fn(async () => []), addAll: vi.fn() };
  const caches = {
    open: vi.fn(async () => cache),
    keys: vi.fn(async () => ["tls-static-v1", "tls-static-build-new", "unrelated-cache"]),
    delete: vi.fn(async () => true),
  };
  const self = { location: { origin: "https://club.example" },
    addEventListener: (name, handler) => { handlers[name] = handler; },
    clients: { claim: vi.fn() }, skipWaiting: vi.fn(),
  };
  vm.runInNewContext(source.replace("__TLS_BUILD_ID__", "build-new"), { self, caches, fetch: fetchResult, URL, Response });
  return { handlers, cache, caches, fetchResult };
}

describe("production service worker", () => {
  test("never intercepts authentication API or non-GET requests", () => {
    const runtime = worker();
    for (const request of [
      { url: "https://club.example/api/auth/me", method: "GET", mode: "cors" },
      { url: "https://club.example/verify-email", method: "POST", mode: "navigate" },
    ]) {
      const respondWith = vi.fn();
      runtime.handlers.fetch({ request, respondWith });
      expect(respondWith).not.toHaveBeenCalled();
    }
  });
  test("verification navigation fetches fresh HTML without persisting token URLs", async () => {
    const runtime = worker(vi.fn(async () => new Response("fresh")));
    const request = { url: "https://club.example/verify-email?token=private", method: "GET", mode: "navigate" };
    let response;
    runtime.handlers.fetch({ request, respondWith: (result) => { response = result; } });
    expect(await (await response).text()).toBe("fresh");
    expect(runtime.fetchResult).toHaveBeenCalledWith(request, { cache: "no-store" });
    expect(runtime.caches.open).not.toHaveBeenCalled();
  });
  test("offline verification displays a connection error instead of stale application HTML", async () => {
    const runtime = worker(vi.fn(async () => { throw new Error("offline"); }));
    let response;
    runtime.handlers.fetch({ request: { url: "https://club.example/verify-email", method: "GET", mode: "navigate" }, respondWith: (result) => { response = result; } });
    expect((await response).status).toBe(503);
    expect(await (await response).text()).toContain("Keine Verbindung");
    expect(runtime.cache.match).not.toHaveBeenCalled();
  });
  test("offline on a member page shows the stored member card image with its date (#1256)", async () => {
    const stored = {
      "/__tls/member-card.json": new Response(JSON.stringify({ saved_at: "2026-10-07T16:05:00.000Z" })),
      "/__tls/member-card.png": new Response("png", { headers: { "Content-Type": "image/png" } }),
    };
    const runtime = worker(vi.fn(async () => { throw new Error("offline"); }));
    runtime.cache.match.mockImplementation(async (key) => stored[key]?.clone());
    let response;
    runtime.handlers.fetch({ request: { url: "https://club.example/members/membership", method: "GET", mode: "navigate" }, respondWith: (result) => { response = result; } });
    const html = await (await response).text();
    expect(html).toContain("Keine Verbindung");
    expect(html).toContain('src="/__tls/member-card.png"');
    expect(html).toContain("Stand: 7.10.2026");
    expect(runtime.caches.open).toHaveBeenCalledWith("tls-member-card");

    let image;
    runtime.handlers.fetch({ request: { url: "https://club.example/__tls/member-card.png", method: "GET", mode: "no-cors", destination: "image" }, respondWith: (result) => { image = result; } });
    expect(await (await image).text()).toBe("png");
  });
  test("offline without a stored card only explains the missing connection", async () => {
    const runtime = worker(vi.fn(async () => { throw new Error("offline"); }));
    runtime.cache.match.mockResolvedValue(undefined);
    let response;
    runtime.handlers.fetch({ request: { url: "https://club.example/members/area", method: "GET", mode: "navigate" }, respondWith: (result) => { response = result; } });
    const html = await (await response).text();
    expect(html).toContain("Keine Verbindung");
    expect(html).not.toContain("member-card.png");
  });
  // #3024: Startseite statt Baustein (SPA-Rückfall eines Servers) darf nie als Skript im Cache landen.
  function assetResponse(contentType) {
    const response = { ok: true, status: 200, type: "basic", headers: new Headers({ "Content-Type": contentType }) };
    response.clone = () => response;
    return response;
  }
  test.each([
    ["text/javascript", true],
    ["text/html; charset=utf-8", false],
  ])("ein Baustein mit %s kommt in den Cache: %s", async (contentType, cached) => {
    const runtime = worker(vi.fn(async () => assetResponse(contentType)));
    runtime.cache.match.mockResolvedValue(undefined);
    let response;
    runtime.handlers.fetch({ request: { url: "https://club.example/assets/EventsPage-abc.js", method: "GET", mode: "cors", destination: "script" }, respondWith: (result) => { response = result; } });
    await response;
    expect(runtime.cache.put).toHaveBeenCalledTimes(cached ? 1 : 0);
  });
  test("activation deletes only obsolete TLS cache versions", async () => {
    const runtime = worker();
    let activation;
    runtime.handlers.activate({ waitUntil: (result) => { activation = result; } });
    await activation;
    expect(runtime.caches.delete.mock.calls).toEqual([["tls-static-v1"]]);
  });
});

// Browser-Benachrichtigungen (#1163): anzeigen, Tipp öffnet die richtige Seite - nur auf dieser Website, nie als HTML.
function pushWorker({ windows = [], maxActions = 2, fetch = vi.fn(), cookieStore } = {}) {
  const handlers = {};
  const shown = [];
  const clients = {
    matchAll: vi.fn(async () => windows),
    openWindow: vi.fn(async (url) => ({ url })),
    claim: vi.fn(),
  };
  const self = {
    location: { origin: "https://club.example" },
    addEventListener: (name, handler) => { handlers[name] = handler; },
    clients,
    skipWaiting: vi.fn(),
    Notification: { maxActions },
    registration: { showNotification: vi.fn(async (title, options) => { shown.push({ title, options }); }) },
    cookieStore,
  };
  vm.runInNewContext(source.replace("__TLS_BUILD_ID__", "build-new"), { self, caches: {}, clients, fetch, URL, Response });
  const push = async (data) => {
    let waiting;
    handlers.push({ data: data === undefined ? null : { json: () => (typeof data === "string" ? JSON.parse(data) : data) }, waitUntil: (p) => { waiting = p; } });
    await waiting;
    return shown.at(-1);
  };
  const click = async (notification, action = "") => {
    let waiting;
    const close = vi.fn();
    handlers.notificationclick({ action, notification: { ...notification, close }, waitUntil: (p) => { waiting = p; } });
    await waiting;
    return close;
  };
  return { push, click, clients, shown };
}

describe("Browser-Benachrichtigungen im Service Worker (#1163)", () => {
  test("zeigt Titel, Text, Symbol und merkt sich das Ziel", async () => {
    const runtime = pushWorker();
    const shown = await runtime.push({ title: "Check-in offen", body: "Bis 18:00", url: "/tournaments/cup", tag: "n1",
      actions: [{ action: "checkin", title: "Jetzt einchecken", url: "/tournaments/cup#checkin" }] });
    expect(shown.title).toBe("Check-in offen");
    expect(shown.options.body).toBe("Bis 18:00");
    expect(shown.options.icon).toBe("/assets/brand/tls-favicon.png");
    expect(shown.options.tag).toBe("n1");
    expect(shown.options.data.url).toBe("/tournaments/cup");
    expect(shown.options.actions).toEqual([{ action: "checkin", title: "Jetzt einchecken" }]);
    expect(shown.options.data.actions.checkin).toBe("/tournaments/cup#checkin");
  });

  test("fremde Ziele werden zum Postfach, Text bleibt Text", async () => {
    const runtime = pushWorker();
    const shown = await runtime.push({ title: "<img src=x onerror=alert(1)>", url: "https://evil.example/x",
      actions: [{ action: "go", title: "Los", url: "javascript:alert(1)" }] });
    expect(shown.title).toBe("<img src=x onerror=alert(1)>");
    expect(shown.options.data.url).toBe("/notifications");
    expect(shown.options.data.actions.go).toBe("/notifications");
  });

  test("ohne lesbaren Inhalt kommt eine schlichte Meldung, ohne Knopf-Unterstützung keine Knöpfe", async () => {
    const empty = await pushWorker().push(undefined);
    expect(empty.title).toBe("THE LION SQUAD - eSPORTS");
    expect(empty.options.data.url).toBe("/notifications");
    const broken = await pushWorker().push("{kaputt");
    expect(broken.title).toBe("THE LION SQUAD - eSPORTS");
    const noButtons = await pushWorker({ maxActions: 0 }).push({ title: "x", url: "/a", actions: [{ action: "a", title: "A", url: "/a" }] });
    expect(noButtons.options.actions).toBeUndefined();
  });

  test("ein Tipp fokussiert den Tab, der die Seite schon zeigt", async () => {
    const tab = { url: "https://club.example/matches/m1", focus: vi.fn(async () => tab) };
    const other = { url: "https://club.example/", focus: vi.fn() };
    const runtime = pushWorker({ windows: [other, tab] });
    const close = await runtime.click({ data: { url: "/matches/m1", actions: {} } });
    expect(close).toHaveBeenCalled();
    expect(tab.focus).toHaveBeenCalled();
    expect(other.focus).not.toHaveBeenCalled();
    expect(runtime.clients.openWindow).not.toHaveBeenCalled();
  });

  test("sonst öffnet ein Tipp die Seite neu; ein Knopf öffnet sein eigenes Ziel", async () => {
    const runtime = pushWorker({ windows: [{ url: "https://club.example/", focus: vi.fn() }] });
    await runtime.click({ data: { url: "/messages/max", actions: {} } });
    expect(runtime.clients.openWindow).toHaveBeenLastCalledWith("https://club.example/messages/max");
    await runtime.click({ data: { url: "/tournaments/cup", actions: { checkin: "/tournaments/cup#checkin" } } }, "checkin");
    expect(runtime.clients.openWindow).toHaveBeenLastCalledWith("https://club.example/tournaments/cup#checkin");
  });

  test("öffnet nie eine fremde Adresse", async () => {
    const runtime = pushWorker();
    await runtime.click({ data: { url: "https://evil.example/", actions: {} } });
    expect(runtime.clients.openWindow).toHaveBeenLastCalledWith("https://club.example/notifications");
  });
});

// Check-in direkt aus der Browser-Meldung (#1165): ein Klick checkt ein, die Meldung sagt danach „Eingecheckt ✓“.
describe("Jetzt einchecken in der Browser-Meldung (#1165)", () => {
  const checkinPush = { title: "Check-in ist offen", body: "Cup: Check-in ist jetzt offen.", url: "/tournaments/cup", tag: "n7",
    actions: [{ action: "checkin", title: "Jetzt einchecken", url: "/tournaments/cup", checkin: "t-1", done: "Cup" }] };
  const csrf = { get: vi.fn(async () => ({ value: "tok%3D" })) };
  const reply = (status, body = {}) => ({ ok: status < 400, status, json: async () => body });

  test("ein Klick checkt ein und ersetzt die Meldung", async () => {
    const fetch = vi.fn(async () => reply(200, { ok: true, idempotent_replay: false }));
    const runtime = pushWorker({ fetch, cookieStore: csrf });
    const shown = await runtime.push(checkinPush);
    expect(shown.options.data.checkins.checkin).toEqual({ id: "t-1", done: "Cup" });
    await runtime.click(shown.options, "checkin");
    expect(fetch).toHaveBeenCalledWith("/api/tournaments/t-1/checkin",
      { method: "POST", credentials: "same-origin", headers: { "X-CSRF-Token": "tok=" } });
    const done = runtime.shown.at(-1);
    expect(done.title).toBe("Eingecheckt ✓");
    expect(done.options.body).toBe("Cup");
    expect(done.options.tag).toBe("n7");
    expect(done.options.actions).toBeUndefined();
    expect(runtime.clients.openWindow).not.toHaveBeenCalled();
  });

  test("schon eingecheckt ist auch eingecheckt", async () => {
    const runtime = pushWorker({ fetch: vi.fn(async () => reply(200, { ok: true, idempotent_replay: true })), cookieStore: csrf });
    const shown = await runtime.push(checkinPush);
    await runtime.click(shown.options, "checkin");
    expect(runtime.shown.at(-1).title).toBe("Eingecheckt ✓");
  });

  test("bei Fehler sagt die Meldung warum, ein Tipp öffnet die Turnierseite", async () => {
    const runtime = pushWorker({ fetch: vi.fn(async () => reply(409, { detail: "Der Check-in ist beendet – bitte bei der Turnierleitung melden." })), cookieStore: csrf });
    const shown = await runtime.push(checkinPush);
    await runtime.click(shown.options, "checkin");
    const failed = runtime.shown.at(-1);
    expect(failed.title).toBe("Check-in nicht möglich – tippen für Details");
    expect(failed.options.body).toBe("Der Check-in ist beendet – bitte bei der Turnierleitung melden.");
    await runtime.click(failed.options);
    expect(runtime.clients.openWindow).toHaveBeenLastCalledWith("https://club.example/tournaments/cup");
  });

  test("ohne Netz ebenso", async () => {
    const runtime = pushWorker({ fetch: vi.fn(async () => { throw new Error("offline"); }), cookieStore: csrf });
    const shown = await runtime.push(checkinPush);
    await runtime.click(shown.options, "checkin");
    expect(runtime.shown.at(-1).title).toBe("Check-in nicht möglich – tippen für Details");
  });

  test("abgelaufene Anmeldung öffnet die Turnierseite statt einer englischen Meldung", async () => {
    const runtime = pushWorker({ fetch: vi.fn(async () => reply(401, { detail: "Not authenticated" })), cookieStore: csrf });
    const shown = await runtime.push(checkinPush);
    await runtime.click(shown.options, "checkin");
    expect(runtime.shown.at(-1).title).toBe("Check-in ist offen");
    expect(runtime.clients.openWindow).toHaveBeenLastCalledWith("https://club.example/tournaments/cup");
  });

  test("ohne Grund vom Server nennt die Meldung einen deutschen Hinweis", async () => {
    const runtime = pushWorker({ fetch: vi.fn(async () => reply(500)), cookieStore: csrf });
    const shown = await runtime.push(checkinPush);
    await runtime.click(shown.options, "checkin");
    expect(runtime.shown.at(-1).options.body).toBe("Bitte auf der Turnierseite nachsehen.");
  });

  test("ohne cookieStore öffnet der Knopf die Turnierseite", async () => {
    const fetch = vi.fn();
    const runtime = pushWorker({ fetch });
    const shown = await runtime.push(checkinPush);
    await runtime.click(shown.options, "checkin");
    expect(fetch).not.toHaveBeenCalled();
    expect(runtime.clients.openWindow).toHaveBeenLastCalledWith("https://club.example/tournaments/cup");
  });

  test("eine seltsame Kennung checkt nicht ein", async () => {
    const fetch = vi.fn();
    const runtime = pushWorker({ fetch, cookieStore: csrf });
    const shown = await runtime.push({ ...checkinPush, actions: [{ ...checkinPush.actions[0], checkin: "../admin" }] });
    expect(shown.options.data.checkins).toEqual({});
    await runtime.click(shown.options, "checkin");
    expect(fetch).not.toHaveBeenCalled();
  });
});
