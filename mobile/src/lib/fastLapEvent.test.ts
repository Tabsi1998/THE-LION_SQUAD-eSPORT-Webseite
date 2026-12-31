import {
  attemptLabel,
  canDriveAgain,
  driverFromRow,
  keypadInput,
  newlyOnTrack,
  queueRowLine,
  rowsOnTrack,
  sameDriver,
  timePreview,
} from "./fastLapEvent";

// Fast Lap vor Ort in der App (#1637): dieselben Fälle wie frontend/src/lib/fastLapEvent.test.js.
const type = (keys: string[]) => keys.reduce((text, key) => keypadInput(text, key), "");

test("Ziffernblock baut eine Zeit aus Ziffern, Doppelpunkt und Komma", () => {
  expect(type(["1", ":", "2", "4", ",", "5", "8", "7"])).toBe("1:24,587");
  expect(type(["8", "4", ",", "5"])).toBe("84,5");
});

test("Ziffernblock nimmt jedes Trennzeichen nur einmal, nie am Anfang, höchstens drei Nachkommastellen", () => {
  expect(type([":", "1"])).toBe("1");
  expect(type(["1", ":", ":", "2"])).toBe("1:2");
  expect(type(["1", ",", "2", ",", "3"])).toBe("1,23");
  expect(type(["1", ",", "2", ":", "3"])).toBe("1,23");
  expect(type(["1", ",", "2", "3", "4", "5"])).toBe("1,234");
  expect(keypadInput("84", ".")).toBe("84,");
  expect(keypadInput("84", "x")).toBe("84");
});

test("Ziffernblock löscht rückwärts und ganz", () => {
  expect(keypadInput("1:24", "back")).toBe("1:2");
  expect(keypadInput("", "back")).toBe("");
  expect(keypadInput("1:24", "clear")).toBe("");
});

test("Vorschau zeigt die gelesene Zeit mit Komma oder „nicht lesbar“", () => {
  expect(timePreview("84,587")).toEqual({ ms: 84587, text: "1:24,587", ok: true });
  expect(timePreview("1:75")).toEqual({ ms: null, text: "nicht lesbar", ok: false });
  expect(timePreview("")).toEqual({ ms: null, text: "", ok: false });
});

test("Versuche: der laufende Versuch, ohne Grenze nur die Zahl", () => {
  expect(attemptLabel(1, 3)).toBe("Versuch 2 von 3");
  expect(attemptLabel(3, 3)).toBe("Alle 3 Versuche gefahren");
  expect(attemptLabel(1, 1)).toBe("Versuch gefahren");
  expect(attemptLabel(6, null)).toBe("Versuch 7");
  expect(canDriveAgain(2, 3)).toBe(true);
  expect(canDriveAgain(3, 3)).toBe(false);
  expect(canDriveAgain(50, null)).toBe(true);
});

test("Fahrer aus der Liste: Konto oder Gast, ohne Kennung (öffentliche Fassung) keiner", () => {
  expect(driverFromRow({ id: "q1", user_id: "u1", display_name: "Lena" })).toEqual({ id: "u1", name: "Lena", kind: "user" });
  expect(driverFromRow({ id: "q2", guest_id: "g1", display_name: "Max" })).toEqual({ id: "g1", name: "Max", kind: "guest" });
  expect(driverFromRow({ id: "q3", display_name: "Lena" })).toBeNull();
  expect(sameDriver({ id: "q2", guest_id: "g1" }, { id: "g1", name: "Max", kind: "guest" })).toBe(true);
  expect(sameDriver({ id: "q1", user_id: "g1" }, { id: "g1", name: "Max", kind: "guest" })).toBe(false);
});

test("Liste je Strecke, Zeile mit Station und Versuch", () => {
  const rows = [{ id: "a", track_id: "t1" }, { id: "b", track_id: "t2" }, { id: "c" }];
  expect(rowsOnTrack(rows, "t1").map((row) => row.id)).toEqual(["a", "c"]);
  expect(rowsOnTrack(rows, null)).toHaveLength(3);
  expect(queueRowLine({ id: "a", station: "Simulator 1", attempts_used: 1 }, 3)).toBe("Simulator 1 · Versuch 2 von 3");
  expect(queueRowLine({ id: "a", attempts_used: 0 }, null)).toBe("Versuch 1");
});

test("Neu am Start: beim ersten Stand niemand, danach nur, wer dazukam", () => {
  expect(newlyOnTrack(null, [{ id: "a" }])).toEqual([]);
  expect(newlyOnTrack(["a"], [{ id: "a" }, { id: "b" }])).toEqual(["b"]);
  expect(newlyOnTrack(["a", "b"], [{ id: "b" }])).toEqual([]);
});
