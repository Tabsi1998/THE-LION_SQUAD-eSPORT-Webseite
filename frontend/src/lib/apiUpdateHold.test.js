import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AxiosError } from "axios";

// Schreib-Anfrage-Schutz (#3024, QA TAB-681): Solange in lib/api.js ein POST/PUT/PATCH/DELETE läuft, lädt die Website
// keine neue Version - auch nicht beim Seitenwechsel. Danach, nach einem Fehler und nach der Wiederholung mit erneuertem
// Token ist der Halt wieder frei. Geprüft mit einer echten Steuerung aus lib/autoUpdate.js statt mit einem Zähler.
const control = vi.hoisted(() => ({ current: null }));
vi.mock("./autoUpdate", async (importOriginal) => {
  const actual = await importOriginal();
  return { ...actual, holdUpdate: () => control.current.holdUpdate() };
});

const { createAutoUpdate } = await import("./autoUpdate");
const { api, uploadApi } = await import("./api");

function deferredAdapter() {
  const calls = [];
  const adapter = (config) =>
    new Promise((resolve, reject) => {
      calls.push({
        config,
        ok: (data = {}) => resolve({ data, status: 200, statusText: "OK", headers: {}, config }),
        fail: (status) =>
          reject(new AxiosError(`Request failed with status code ${status}`, "ERR_BAD_RESPONSE", config, null, {
            status, data: { detail: "nein" }, headers: {}, config,
          })),
      });
    });
  return { adapter, calls };
}

const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

let reload;
let originalAdapter;

beforeEach(() => {
  reload = vi.fn();
  control.current = createAutoUpdate({ storage: null, defaultReload: reload });
  originalAdapter = api.defaults.adapter;
});

afterEach(() => {
  api.defaults.adapter = originalAdapter;
});

/** Eine neue Version ist da und die Person wechselt die Seite - der sicherste Moment zum Neuladen. */
function updateAndNavigate() {
  control.current.updateAvailable();
  control.current.noteNavigation();
}

describe("Schreib-Anfrage hält das Neuladen an (#3024)", () => {
  it("lädt nicht, solange ein POST läuft, und erst nach der Antwort beim Seitenwechsel", async () => {
    const { adapter, calls } = deferredAdapter();
    const saving = api.post("/contact", { name: "x" }, { adapter });
    await flush();
    expect(calls).toHaveLength(1);

    updateAndNavigate();
    expect(reload).not.toHaveBeenCalled();

    calls[0].ok();
    await saving;
    control.current.noteNavigation();
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("GET hält nichts an", async () => {
    const { adapter, calls } = deferredAdapter();
    const loading = api.get("/news", { adapter });
    await flush();
    updateAndNavigate();
    expect(reload).toHaveBeenCalledTimes(1);
    calls[0].ok([]);
    await loading;
  });

  it("gibt den Halt auch nach einem Fehler frei", async () => {
    const { adapter, calls } = deferredAdapter();
    const saving = api.put("/users/me", {}, { adapter }).catch((error) => error);
    await flush();
    updateAndNavigate();
    expect(reload).not.toHaveBeenCalled();

    calls[0].fail(500);
    expect((await saving).response.status).toBe(500);
    control.current.noteNavigation();
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("hält auch Uploads an", async () => {
    const { adapter, calls } = deferredAdapter();
    const uploading = uploadApi.post("/uploads", new FormData(), { adapter });
    await flush();
    updateAndNavigate();
    expect(reload).not.toHaveBeenCalled();
    calls[0].ok({ url: "/uploads/a.png" });
    await uploading;
    control.current.noteNavigation();
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("hält über die Token-Erneuerung und die Wiederholung hinweg genau einmal - und gibt danach frei", async () => {
    const { adapter, calls } = deferredAdapter();
    // Die Erneuerung (/auth/refresh) läuft ohne eigenen Adapter über den Standard des Clients.
    api.defaults.adapter = adapter;
    const saving = api.patch("/users/me", { bio: "x" });
    await flush();
    updateAndNavigate();
    expect(reload).not.toHaveBeenCalled();

    calls[0].fail(401);
    await flush();
    expect(calls[1].config.url).toBe("/auth/refresh");
    control.current.noteNavigation();
    expect(reload).not.toHaveBeenCalled();

    calls[1].ok({});
    await flush();
    expect(calls[2].config.url).toBe("/users/me");
    control.current.noteNavigation();
    expect(reload).not.toHaveBeenCalled();

    calls[2].ok({ bio: "x" });
    await saving;
    control.current.noteNavigation();
    expect(reload).toHaveBeenCalledTimes(1);
  });
});
