import React from "react";
import { AccessibilityInfo, Text } from "react-native";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { AxiosError, AxiosHeaders } from "axios";

// Zustände (#1152): leer mit nächstem Schritt, Fehler mit „Nochmal versuchen“ (nie „nichts da“), ohne Netz die Leiste
// „Offline · Stand 14:05“ - sie kommt und geht mit dem Netz; Platzhalter stehen mit „Bewegung reduzieren“ still.

jest.mock("@expo/vector-icons", () => {
  return { Ionicons: () => null };
});

const { EmptyState, ErrorState, OfflineBar, PartialLoadNotice, SkeletonCard, loadProblem } = require("./ListState");
const network = require("../lib/network");

function axiosError(status?: number, detail?: string) {
  const error = new AxiosError("kaputt", status ? "ERR_BAD_RESPONSE" : "ERR_NETWORK");
  if (status) {
    error.response = { status, data: detail ? { detail } : {}, statusText: "", headers: {}, config: { headers: new AxiosHeaders() } };
  }
  return error;
}

afterEach(() => {
  network.resetNetwork();
});

test("leer: Titel, warum, und genau der nächste Schritt als Knopf (dazu ein leiser zweiter Weg)", async () => {
  const discover = jest.fn();
  const code = jest.fn();
  await render(
    <EmptyState title="Noch kein Team" detail="Teams entstehen über eine Einladung." action={{ label: "Teams entdecken", onPress: discover, testID: "go" }} secondaryAction={{ label: "Join-Code eingeben", onPress: code, testID: "code" }} />,
  );
  expect(screen.getByText("Noch kein Team")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("go"));
  await fireEvent.press(screen.getByTestId("code"));
  expect(discover).toHaveBeenCalledTimes(1);
  expect(code).toHaveBeenCalledTimes(1);
});

test("Fehler: je nach Art eigener Text - ohne Netz und bei Fehlern „Nochmal versuchen“, bei „nicht gefunden“ der Text der Seite", async () => {
  expect(loadProblem(axiosError()).kind).toBe("offline");
  expect(loadProblem(axiosError(404)).kind).toBe("notFound");
  expect(loadProblem(axiosError(403, "Nur für Mitglieder.")).kind).toBe("denied");
  expect(loadProblem(axiosError(500)).kind).toBe("error");
  expect(loadProblem(new Error("x")).kind).toBe("error");

  const retry = jest.fn();
  await render(<ErrorState problem={loadProblem(axiosError())} title="Event nicht gefunden" onRetry={retry} />);
  expect(screen.getByText("Ohne Netz")).toBeTruthy();
  expect(screen.queryByText("Event nicht gefunden")).toBeNull();
  await fireEvent.press(screen.getByTestId("error-state-retry"));
  expect(retry).toHaveBeenCalledTimes(1);
  await screen.unmount();

  await render(<ErrorState problem={loadProblem(axiosError(500))} title="Event nicht gefunden" onRetry={retry} />);
  expect(screen.getByText("Laden hat nicht geklappt")).toBeTruthy();
  expect(screen.getByTestId("error-state-retry")).toBeTruthy();
  await screen.unmount();

  await render(<ErrorState problem={loadProblem(axiosError(404))} title="Event nicht gefunden" detail="Dieses Event ist nicht sichtbar." onRetry={retry} />);
  expect(screen.getByText("Event nicht gefunden")).toBeTruthy();
  expect(screen.queryByTestId("error-state-retry")).toBeNull();
  await screen.unmount();

  await render(<ErrorState problem={loadProblem(axiosError(403, "Nur für Mitglieder."))} onRetry={retry} />);
  expect(screen.getByText("Nur für Mitglieder.")).toBeTruthy();
});

test("zurückgezogen (410): Hinweis des Servers ohne Nochmal versuchen, ohne Text ein ruhiger Rückfall; 404 und 500 bleiben wie sie waren", async () => {
  const retry = jest.fn();
  const withdrawn = "Dieser Beitrag wurde zurückgezogen. Alle aktuellen News findest du auf der News-Seite.";
  expect(loadProblem(axiosError(410, withdrawn))).toMatchObject({ kind: "notFound", gone: true, message: withdrawn });
  expect(loadProblem(axiosError(404, "Beitrag nicht gefunden.")).gone).toBeFalsy();

  await render(<ErrorState problem={loadProblem(axiosError(410, withdrawn))} title="Beitrag nicht gefunden" goneTitle="Beitrag zurückgezogen" detail="Dieser Beitrag ist nicht sichtbar." onRetry={retry} />);
  expect(screen.getByText("Beitrag zurückgezogen")).toBeTruthy();
  expect(screen.getByText(withdrawn)).toBeTruthy();
  expect(screen.queryByText("Beitrag nicht gefunden")).toBeNull();
  expect(screen.queryByText("Laden hat nicht geklappt")).toBeNull();
  expect(screen.queryByTestId("error-state-retry")).toBeNull();
  await screen.unmount();

  // Ohne Text vom Server: ruhiger Rückfalltext, auch ohne eigenen Titel der Seite.
  await render(<ErrorState problem={loadProblem(axiosError(410))} onRetry={retry} />);
  expect(screen.getByText("Zurückgezogen")).toBeTruthy();
  expect(screen.getByText("Das wurde zurückgezogen und ist nicht mehr zu sehen.")).toBeTruthy();
  expect(screen.queryByTestId("error-state-retry")).toBeNull();
  await screen.unmount();

  // 404 zeigt weiter den Text der Seite, 500 behält Nochmal versuchen.
  await render(<ErrorState problem={loadProblem(axiosError(404, "Beitrag nicht gefunden."))} title="Beitrag nicht gefunden" goneTitle="Beitrag zurückgezogen" detail="Dieser Beitrag ist nicht sichtbar." onRetry={retry} />);
  expect(screen.getByText("Dieser Beitrag ist nicht sichtbar.")).toBeTruthy();
  expect(screen.queryByText("Beitrag zurückgezogen")).toBeNull();
  await screen.unmount();
  await render(<ErrorState problem={loadProblem(axiosError(500, "kaputt"))} title="Beitrag nicht gefunden" onRetry={retry} />);
  expect(screen.getByText("Laden hat nicht geklappt")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("error-state-retry"));
  expect(retry).toHaveBeenCalledTimes(1);
});

test("Offline-Leiste: erscheint ohne Netz mit dem Stand der gezeigten Daten und verschwindet mit dem Netz", async () => {
  await render(<OfflineBar />);
  expect(screen.queryByTestId("offline-bar")).toBeNull();
  // 12:05 UTC = 14:05 in Wien (Sommerzeit). Die Uhr steht am selben Tag - ein Stand von heute zeigt nur die Uhrzeit (#1058).
  const stand = Date.UTC(2026, 9, 8, 12, 5);
  jest.useFakeTimers({ now: Date.UTC(2026, 9, 8, 15, 0), advanceTimers: true });
  await act(async () => {
    network.noteOffline(stand);
  });
  expect(screen.getByTestId("offline-bar")).toHaveTextContent("Offline · Stand 14:05 · zum Aktualisieren ziehen");
  // Ein älterer Stand aus dem Speicher gewinnt - die Leiste nennt den ältesten gezeigten.
  await act(async () => {
    network.noteOffline(stand - 60 * 60 * 1000);
  });
  expect(screen.getByTestId("offline-bar")).toHaveTextContent("Offline · Stand 13:05 · zum Aktualisieren ziehen");
  await act(async () => {
    network.noteFresh();
  });
  expect(screen.queryByTestId("offline-bar")).toBeNull();
  jest.useRealTimers();
});

test("Offline-Leiste: Daten von gestern tragen den Tag (#1058)", async () => {
  jest.useFakeTimers({ now: Date.UTC(2026, 9, 9, 8, 0), advanceTimers: true });
  await render(<OfflineBar />);
  await act(async () => {
    network.noteOffline(Date.UTC(2026, 9, 8, 12, 5));
  });
  expect(screen.getByTestId("offline-bar")).toHaveTextContent("Offline · Stand gestern 14:05 · zum Aktualisieren ziehen");
  await act(async () => {
    network.noteFresh();
  });
  jest.useRealTimers();
});

test("ohne bekannten Stand nur „Offline“; die Leiste hat einen Satz für den Vorleser", async () => {
  await render(<OfflineBar />);
  await act(async () => {
    network.noteOffline(null);
  });
  expect(screen.getByTestId("offline-bar")).toHaveTextContent("Offline · zum Aktualisieren ziehen");
  expect(screen.getByTestId("offline-bar").props.accessibilityLabel).toBe("Offline. Zum Aktualisieren nach unten ziehen.");
});

test("Teil-Fehler: eine Zeile mit „Nochmal“", async () => {
  const retry = jest.fn();
  await render(<PartialLoadNotice problem={{ kind: "error", message: "" }} onRetry={retry} />);
  expect(screen.getByText("Nicht alles geladen – manches ist vom letzten Laden.")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("partial-load-retry"));
  expect(retry).toHaveBeenCalledTimes(1);
});

test("Platzhalter: mit „Bewegung reduzieren“ still", async () => {
  const spy = jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockResolvedValue(true);
  await render(<><SkeletonCard /><Text>x</Text></>);
  await waitFor(() => expect(screen.getByTestId("skeleton-card").props["data-still"]).toBe("1"));
  spy.mockRestore();
});

test("Platzhalter (#1679): mit „Bewegung reduzieren“ ohne Schimmer", async () => {
  const spy = jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockResolvedValue(true);
  await render(<SkeletonCard />);
  await waitFor(() => expect(screen.getByTestId("skeleton-card").props["data-still"]).toBe("1"));
  expect(screen.queryByTestId("skeleton-shimmer")).toBeNull();
  spy.mockRestore();
});

test("Platzhalter (#1679): der Schimmer wandert nur per translateX, die Karte hält ihre Fläche fest", async () => {
  const spy = jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockResolvedValue(false);
  await render(<SkeletonCard hasImage lines={2} />);
  await waitFor(() => expect(screen.getByTestId("skeleton-card").props["data-still"]).toBe("0"));
  const card = screen.getByTestId("skeleton-card");
  // Vor dem Messen der Breite steht kein Band (es stünde sonst still links auf der Karte).
  expect(screen.queryByTestId("skeleton-shimmer")).toBeNull();
  await act(async () => {
    card.props.onLayout({ nativeEvent: { layout: { width: 300, height: 220, x: 0, y: 0 } } });
  });
  const style = [screen.getByTestId("skeleton-shimmer").props.style].flat(3).reduce((all, part) => ({ ...all, ...part }), {});
  expect(style.position).toBe("absolute");
  expect(Object.keys(style.transform[0])).toEqual(["translateX"]);
  // Die Karte selbst bewegt sich nicht und trägt keine Deckkraft-Animation mehr.
  expect([card.props.style].flat(3).some((part) => part && "opacity" in part)).toBe(false);
  expect([card.props.style].flat(3).some((part) => part && "transform" in part)).toBe(false);
  spy.mockRestore();
});

test("410 mit neuer Adresse (#2025): Text aus dem Objekt, nur eine Referenz der eigenen Website als Ziel", () => {
  const moved = (detail: unknown) => {
    const error = new AxiosError("weg", "ERR_BAD_RESPONSE");
    error.response = { status: 410, data: { detail }, statusText: "", headers: {}, config: { headers: new AxiosHeaders() } };
    return loadProblem(error);
  };
  expect(moved({ message: "Diese Saison steht jetzt als Referenz.", moved_to: "/references/ref-1" })).toEqual({
    kind: "notFound", gone: true, message: "Diese Saison steht jetzt als Referenz.", movedTo: "/references/ref-1" });
  expect(moved({ moved_to: "https://fremd.example/references/ref-1" }).movedTo).toBeUndefined();
  expect(moved({ moved_to: "/references/ref-1/../admin" }).movedTo).toBeUndefined();
  expect(moved("Zurückgezogen.").movedTo).toBeUndefined();
});
