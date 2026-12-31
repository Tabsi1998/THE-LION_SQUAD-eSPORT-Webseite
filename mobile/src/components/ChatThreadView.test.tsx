import React from "react";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import * as ImagePicker from "expo-image-picker";
import { ChatThreadView } from "./ChatThreadView";
import { viennaDay, viennaTime } from "../lib/vienna";

// Der gemeinsame Chat der App (Direktnachricht, Team, Turnier). Geprüft wird,
// was man am Gerät nicht sieht: dass Bilder mit der Anmeldung geladen werden -
// ohne sie liefert der Server private Anhänge nicht aus - und dass beim Senden
// genau die fertig hochgeladenen Anhänge mitgehen.

// Der erste Fall lädt den ganzen Chat-Baum (RichText, Anhänge, Navigation) zum
// ersten Mal. Unter Node 20, wie im CI-Job der App, dauerte das über die
// Standardgrenze von 5 s - ein Zeitproblem, kein Fehler im Chat.
jest.setTimeout(20_000);

const mockGet = jest.fn();
const mockPost = jest.fn();

jest.mock("../lib/api", () => ({
  api: {
    get: (...args: unknown[]) => mockGet(...args),
    post: (...args: unknown[]) => mockPost(...args),
  },
  errorMessage: (_error: unknown, fallback: string) => fallback,
}));
jest.mock("../auth/AuthContext", () => ({ useAuth: () => ({ accessToken: "token-1" }) }));
jest.mock("../realtime/LiveChangesProvider", () => ({ useLiveRefresh: () => undefined }));
jest.mock("react-native-keyboard-controller", () => {
  const { View } = jest.requireActual("react-native");
  return { KeyboardAvoidingView: View };
});
jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));
// expo-asset liegt verschachtelt unter node_modules/expo. Metro findet es beim
// Bündeln der App (expo export läuft durch), Jest mit Node-Auflösung nicht.
// Icons sind hier ohnehin nicht Gegenstand des Tests.
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
// Bilder aus der Tastatur (#239): das native Modul gibt es nur auf dem Gerät; hier zählt, dass der Chat
// sich für sein Eingabefeld anmeldet und ein gemeldetes Bild wie ein ausgewähltes behandelt.
const mockAcceptKeyboardImages = jest.fn();
jest.mock("../../modules/keyboard-image-input", () => ({
  keyboardImagesSupported: true,
  acceptKeyboardImages: (...args: unknown[]) => mockAcceptKeyboardImages(...args),
}));

type ImageSource = { uri: string; headers?: Record<string, string> };

const existing = {
  id: "m-1",
  user_id: "u-2",
  message: "Schaut euch das an",
  attachments: [{ id: "att-old", kind: "image", url: "/api/chat-attachments/att-old" }],
  author: { id: "u-2", display_name: "Mitspieler" },
};

async function renderChat() {
  await render(
    <ChatThreadView
      currentUserId="u-1"
      emptyTitle="Noch keine Teamnachrichten"
      listUrl="/teams/t-1/chat"
      postUrl="/teams/t-1/chat"
    />,
  );
  await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/teams/t-1/chat"));
}

function attachmentSource(id: string): ImageSource {
  const element = screen.getByTestId(`chat-attachment-image-${id}`) as unknown as { props: { source: ImageSource } };
  return element.props.source;
}

async function flush() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

const stickerCatalog = {
  packs: [
    {
      id: "fluent-esports",
      name: "eSports & Party",
      builtin: true,
      stickers: [
        { id: "fluent-trophy", pack_id: "fluent-esports", name: "Pokal", keywords: ["sieg"], url: "/api/stickers/files/fluent/trophy.png" },
        { id: "fluent-fire", pack_id: "fluent-esports", name: "Feuer", keywords: ["heiß"], url: "/api/stickers/files/fluent/fire.png" },
      ],
    },
  ],
};

// Feste Antwortobjekte wie bisher mit mockResolvedValue: jede Abfrage liefert
// dasselbe Array, so wie React es beim erneuten Laden als unverändert erkennt.
const chatResponse = { data: [existing] };
const stickerResponse = { data: stickerCatalog };

beforeEach(() => {
  jest.clearAllMocks();
  mockAcceptKeyboardImages.mockImplementation(() => () => {});
  mockGet.mockImplementation(async (url: string) => (url === "/stickers" ? stickerResponse : chatResponse));
});

afterEach(async () => {
  // Der Chat scrollt nach dem Senden verzögert ans Ende (setTimeout 50 ms, dann
  // requestAnimationFrame). Diese Timer müssen durch sein, bevor Jest die
  // Umgebung abbaut - sonst meldet Jest nach allen grünen Tests einen Fehler.
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 150));
  });
});

test("der Chat lädt beim Öffnen einmal - auch wenn jede Antwort ein neues Array ist", async () => {
  // Wie ein echter Server: jede Abfrage liefert neue Objekte.
  mockGet.mockImplementation(async () => ({ data: [{ ...existing }] }));
  await renderChat();
  await flush();
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 200));
  });

  expect(mockGet.mock.calls.filter(([url]) => url === "/teams/t-1/chat")).toHaveLength(1);
});

test("Nachrichten zeigen die Uhrzeit, und kurz aufeinanderfolgende teilen sich den Kopf", async () => {
  // Heute um diese Uhrzeit in Wien - als Zeitpunkt mit Zone, egal wo der Prüfrechner steht und ob Sommerzeit ist.
  const today = (hour: number, minute: number) => {
    const clock = `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
    const moments = ["+02:00", "+01:00"].map((offset) => new Date(`${viennaDay(new Date())}T${clock}:00${offset}`));
    return (moments.find((moment) => viennaTime(moment, { hour: "2-digit", minute: "2-digit" }) === clock) as Date).toISOString();
  };
  mockGet.mockImplementation(async (url: string) => (url === "/stickers" ? stickerResponse : {
    data: [
      { id: "g-1", user_id: "u-2", message: "Erste", created_at: today(10, 0), author: { id: "u-2", display_name: "Mitspieler" } },
      { id: "g-2", user_id: "u-2", message: "Zweite, gleich danach", created_at: today(10, 2), author: { id: "u-2", display_name: "Mitspieler" } },
      { id: "g-3", user_id: "u-1", message: "Antwort", created_at: today(10, 3) },
    ],
  }));
  await renderChat();

  await waitFor(() => expect(screen.getByText("Antwort")).toBeTruthy());
  // Zwei Nachrichten von "Mitspieler" innerhalb von fünf Minuten: ein Kopf.
  expect(screen.getAllByText("Mitspieler")).toHaveLength(1);
  expect(screen.getByText("10:00")).toBeTruthy();
  expect(screen.queryByText("10:02")).toBeNull();
  expect(screen.getByText("10:03")).toBeTruthy();
});

test("Bilder im Verlauf laden mit Anmeldung und in der kleinen Fassung", async () => {
  await renderChat();

  await waitFor(() => expect(screen.getByTestId("chat-attachment-image-att-old")).toBeTruthy());
  const source = attachmentSource("att-old");
  expect(source.uri).toMatch(/\/api\/chat-attachments\/att-old\?w=800$/);
  expect(source.headers).toEqual({ Authorization: "Bearer token-1" });
});

test("ein ausgewähltes Bild wird hochgeladen und mit der Nachricht gesendet", async () => {
  jest.mocked(ImagePicker.launchImageLibraryAsync).mockResolvedValueOnce({
    canceled: false,
    assets: [{ uri: "file:///aufstellung.jpg", mimeType: "image/jpeg", fileName: "aufstellung.jpg", fileSize: 2048, width: 10, height: 10 }],
  } as never);
  mockPost.mockImplementation(async (url: string) => {
    if (url === "/chat-attachments") {
      return { data: { id: "att-new", kind: "image", url: "/api/chat-attachments/att-new" } };
    }
    return { data: { id: "m-2", user_id: "u-1", message: "", attachments: [{ id: "att-new", kind: "image", url: "/api/chat-attachments/att-new" }] } };
  });
  await renderChat();

  await act(async () => {
    fireEvent.press(screen.getByLabelText("Bild oder Video anhängen"));
  });
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith(
    "/chat-attachments",
    expect.anything(),
    expect.objectContaining({ timeout: 120000 }),
  ));
  await flush();

  await act(async () => {
    fireEvent.press(screen.getByText("Senden"));
  });

  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/teams/t-1/chat", { message: "", attachment_ids: ["att-new"] }));
  await waitFor(() => expect(screen.queryByTestId("chat-attachment-drafts")).toBeNull());
});

test("ein Sticker geht mit einem Tipp in den Chat - nur mit seiner Kennung", async () => {
  mockPost.mockResolvedValue({
    data: { id: "m-3", user_id: "u-1", message: "", attachments: [], sticker: stickerCatalog.packs[0].stickers[0] },
  });
  await renderChat();

  await act(async () => {
    fireEvent.press(screen.getByLabelText("Sticker"));
  });
  await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/stickers"));
  fireEvent.changeText(screen.getByTestId("chat-sticker-search"), "sieg");
  await waitFor(() => expect(screen.queryByLabelText("Sticker Feuer senden")).toBeNull());

  await act(async () => {
    fireEvent.press(screen.getByLabelText("Sticker Pokal senden"));
  });

  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/teams/t-1/chat", { sticker_id: "fluent-trophy" }));
  const sticker = await screen.findByTestId("chat-message-sticker");
  const source = (sticker as unknown as { props: { source: ImageSource } }).props.source;
  expect(source.uri).toMatch(/\/api\/stickers\/files\/fluent\/trophy\.png$/);
  expect(source.headers).toBeUndefined();
});

test("ein GIF aus der Tastatur wird wie ein Anhang hochgeladen - als GIF - und geht mit der Nachricht (#239)", async () => {
  mockPost.mockImplementation(async (url: string) => {
    if (url === "/chat-attachments") {
      return { data: { id: "att-gif", kind: "image", mime: "image/gif", url: "/api/chat-attachments/att-gif" } };
    }
    return { data: { id: "m-4", user_id: "u-1", message: "", attachments: [{ id: "att-gif", kind: "image", url: "/api/chat-attachments/att-gif" }] } };
  });
  // Was in den Upload geht, hält ein FormData-Ersatz fest - der echte ist in Jest nicht auslesbar.
  class RecordingFormData {
    parts: Array<{ field: string; value: unknown }> = [];
    append(field: string, value: unknown) {
      this.parts.push({ field, value });
    }
  }
  const realFormData = globalThis.FormData;
  (globalThis as unknown as { FormData: unknown }).FormData = RecordingFormData;
  // Jest vergibt keine nativen Tags; der Ersatz gibt nur für ein vorhandenes Feld eine Zahl.
  const nodeHandle = jest
    .spyOn(jest.requireActual<typeof import("react-native")>("react-native"), "findNodeHandle")
    .mockImplementation((ref) => (ref ? 41 : null));
  try {
  await renderChat();
  await screen.findByPlaceholderText("Nachricht schreiben ...");

  // Der Chat meldet sein Eingabefeld beim nativen Modul an - erst wenn es da ist und mit seinem
  // Tag. Mit null hängt das echte Modul nie an (#1013).
  await waitFor(() => expect(mockAcceptKeyboardImages).toHaveBeenCalledWith(41, expect.any(Function), expect.any(Function)));
  expect(mockAcceptKeyboardImages.mock.calls.every(([viewTag]) => viewTag === 41)).toBe(true);
  const onImage = mockAcceptKeyboardImages.mock.calls.at(-1)?.[1] as (image: unknown) => void;

  // ... und die Tastatur liefert ein GIF, das im App-Cache liegt.
  await act(async () => {
    onImage({ viewTag: 7, uri: "file:///cache/keyboard-images/x.gif", mimeType: "image/gif", fileName: "lustig.gif", fileSize: 512 });
  });
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/chat-attachments", expect.anything(), expect.objectContaining({ timeout: 120000 })));
  const form = mockPost.mock.calls.find((call) => call[0] === "/chat-attachments")?.[1] as RecordingFormData;
  expect(form.parts[0]).toEqual({ field: "file", value: { uri: "file:///cache/keyboard-images/x.gif", name: "lustig.gif", type: "image/gif" } });
  await flush();

  await act(async () => {
    fireEvent.press(screen.getByText("Senden"));
  });
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/teams/t-1/chat", { message: "", attachment_ids: ["att-gif"] }));
  } finally {
    (globalThis as unknown as { FormData: unknown }).FormData = realFormData;
    nodeHandle.mockRestore();
  }
});

test("ein Tastaturbild, das nicht übernommen werden kann, bringt eine Meldung an der Eingabezeile (#1013)", async () => {
  const nodeHandle = jest
    .spyOn(jest.requireActual<typeof import("react-native")>("react-native"), "findNodeHandle")
    .mockImplementation((ref) => (ref ? 41 : null));
  try {
    await renderChat();
    await screen.findByPlaceholderText("Nachricht schreiben ...");
    // Nur ein Abo mit dem echten Tag des Feldes kann eine Ablehnung des Moduls überhaupt empfangen.
    await waitFor(() => expect(mockAcceptKeyboardImages).toHaveBeenCalledWith(41, expect.any(Function), expect.any(Function)));
    const onRejected = mockAcceptKeyboardImages.mock.calls.at(-1)?.[2] as () => void;

    await act(async () => {
      onRejected();
    });
    // Die Meldung steht in der Anhangleiste und bleibt dort, auch wenn der Chat still nachlädt.
    const drafts = screen.getByTestId("chat-attachment-drafts");
    expect(within(drafts).getByText("Das Bild der Tastatur geht hier nicht – nur GIF, PNG, JPEG oder WebP bis 25 MB.")).toBeTruthy();
    expect(mockPost).not.toHaveBeenCalledWith("/chat-attachments", expect.anything(), expect.anything());
    // Mit der Meldung allein geht nichts raus.
    await fireEvent.press(screen.getByText("Senden"));
    expect(mockPost).not.toHaveBeenCalledWith("/teams/t-1/chat", expect.anything());

    // Wegtippen räumt sie weg.
    await fireEvent.press(within(drafts).getByLabelText("Tastaturbild entfernen"));
    expect(screen.queryByTestId("chat-attachment-drafts")).toBeNull();
  } finally {
    nodeHandle.mockRestore();
  }
});

test("lange auf eine fremde Nachricht drücken meldet sie - eigene nicht (#414)", async () => {
  const onReportMessage = jest.fn();
  mockGet.mockImplementation(async (url: string) => (url === "/stickers" ? stickerResponse : {
    data: [
      { id: "g-1", user_id: "u-2", message: "Fremd", author: { id: "u-2", display_name: "Mitspieler" } },
      { id: "g-2", user_id: "u-1", message: "Eigen" },
    ],
  }));
  await render(
    <ChatThreadView currentUserId="u-1" emptyTitle="Leer" listUrl="/teams/t-1/chat" postUrl="/teams/t-1/chat" onReportMessage={onReportMessage} />,
  );
  await waitFor(() => expect(screen.getByText("Fremd")).toBeTruthy());

  await fireEvent(screen.getByTestId("chat-message-g-1"), "longPress");
  expect(onReportMessage).toHaveBeenCalledWith(expect.objectContaining({ id: "g-1", user_id: "u-2" }));
  await fireEvent(screen.getByTestId("chat-message-g-2"), "longPress");
  expect(onReportMessage).toHaveBeenCalledTimes(1);
});

test("zeigt „wird geprüft“ nur bei zurückgehaltenen Nachrichten (#417)", async () => {
  mockGet.mockImplementation(async (url: string) => (url === "/stickers" ? stickerResponse : {
    data: [
      { ...existing, id: "m-held", user_id: "u-1", message: "so eine sch31sse", attachments: [], author: { id: "u-1", display_name: "Ich" }, moderation: { state: "held" } },
      { ...existing, id: "m-ok", attachments: [], moderation: { state: "flagged" } },
    ],
  }));
  await renderChat();
  await waitFor(() => expect(screen.getByTestId("chat-moderation-m-held")).toBeTruthy());
  expect(screen.getByText("Wird geprüft – nur du siehst diese Nachricht")).toBeTruthy();
  expect(screen.queryByTestId("chat-moderation-m-ok")).toBeNull();
});
