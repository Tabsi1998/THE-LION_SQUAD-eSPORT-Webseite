import React from "react";
import { fireEvent, render, screen } from "@testing-library/react-native";
import { StyleSheet } from "react-native";
import { RichText } from "./RichText";

// Inhalt aus News, Chat und Events (#997, #998): ein kaputter Verweis bleibt lesbarer Text und reißt die Ansicht nicht
// mit; ein Verweis auf fremde Herkunft öffnet nie einen Screen der App.

const mockOpenLink = jest.fn();
jest.mock("../lib/openLink", () => ({ openLink: (url: string) => mockOpenLink(url) }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("./MediaImage", () => ({ MediaImage: () => null }));
jest.mock("./ContentCard", () => ({ ContentCard: () => null }));

beforeEach(() => jest.clearAllMocks());

test("ungültige Prozentkodierung: kein Absturz beim Zeichnen, der Text bleibt sichtbar (#997)", async () => {
  const onOpenContent = jest.fn();
  const text = ["Vorher", "[[news:%]]", "/news/%", "[[event:%E0%A4%A]]", "Siehe [hier](/news/%C3%28) und weiter", "Nachher"].join("\n\n");
  await render(<RichText text={text} onOpenContent={onOpenContent} />);
  expect(screen.getByText("Vorher")).toBeTruthy();
  expect(screen.getByText("[[news:%]]")).toBeTruthy();
  expect(screen.getByText("/news/%")).toBeTruthy();
  expect(screen.getByText("[[event:%E0%A4%A]]")).toBeTruthy();
  expect(screen.getByText("Nachher")).toBeTruthy();
  // Der Link mit kaputter Kennung ist kein Screen; er geht an den gemeinsamen Link-Weg (der prüft die Herkunft).
  await fireEvent.press(screen.getByText("hier"));
  expect(onOpenContent).not.toHaveBeenCalled();
  expect(mockOpenLink).toHaveBeenCalledWith("/news/%C3%28");
});

test("gültige Verweise öffnen weiter ihren Screen", async () => {
  const onOpenContent = jest.fn();
  await render(<RichText text={"[[news:l%C3%B6wen-cup|Löwen-Cup]]\n\nMehr [im Beitrag](https://lionsquad.at/news/saisonstart)"} onOpenContent={onOpenContent} />);
  await fireEvent.press(screen.getByText("Löwen-Cup"));
  expect(onOpenContent).toHaveBeenLastCalledWith({ type: "news", id: "löwen-cup", label: "Löwen-Cup" });
  await fireEvent.press(screen.getByText("im Beitrag"));
  expect(onOpenContent).toHaveBeenLastCalledWith({ type: "news", id: "saisonstart" });
  expect(mockOpenLink).not.toHaveBeenCalled();
});

test("protokoll-relativer Fremdhost: kein Screen der App, sondern ein Link nach außen (#998)", async () => {
  const onOpenContent = jest.fn();
  await render(<RichText text={"//evil.example/news/external-article\n\nLies [das](//evil.example/news/external-article) und [jenes](//news/external-article)"} onOpenContent={onOpenContent} />);
  // Als eigener Absatz ist er nur Text - kein Verweis-Kasten.
  expect(screen.getByText("//evil.example/news/external-article")).toBeTruthy();
  await fireEvent.press(screen.getByText("das"));
  await fireEvent.press(screen.getByText("jenes"));
  expect(onOpenContent).not.toHaveBeenCalled();
  expect(mockOpenLink).toHaveBeenNthCalledWith(1, "https://evil.example/news/external-article");
  expect(mockOpenLink).toHaveBeenNthCalledWith(2, "https://news/external-article");
});

// Lesetext (#1308) wie im Web: Zwischentitel ohne Emoji, Listen mit Strich, Zitate mit Goldstrich, Lesebreite, „… →“.
test("Zwischentitel ohne führendes Emoji - im Chat (compact) bleibt der Text, wie er ist", async () => {
  const view = await render(<RichText text={"## 🚀 Noch mehr Highlights\n\nText 🎮 bleibt"} />);
  expect(screen.getByText("Noch mehr Highlights")).toBeTruthy();
  expect(screen.getByText("Text 🎮 bleibt")).toBeTruthy();
  await view.unmount();
  await render(<RichText compact text={"## 🚀 Hallo"} />);
  expect(screen.getByText("🚀 Hallo")).toBeTruthy();
});

test("Listen mit kurzem Strich, Nummern bleiben stehen; aufeinanderfolgende Zitat-Zeilen werden ein Zitat", async () => {
  await render(<RichText text={"- erster Punkt\n- zweiter Punkt\n\n1. Anmelden\n2. Spielen\n\n> Erste Zeile\n> zweite Zeile\n\n> Neues Zitat"} />);
  expect(screen.getAllByTestId("rich-list-dash")).toHaveLength(2);
  expect(screen.getAllByTestId("rich-list-number")).toHaveLength(2);
  expect(screen.getByText("2.", { includeHiddenElements: true })).toBeTruthy();
  const quotes = screen.getAllByTestId("rich-quote");
  expect(quotes).toHaveLength(2);
  expect(quotes[0]).toHaveTextContent("Erste Zeilezweite Zeile");
  expect(quotes[1]).toHaveTextContent("Neues Zitat");
});

test("Lesebreite: Textblöcke höchstens READ_WIDTH breit, im Chat nicht", async () => {
  const { READ_WIDTH } = jest.requireActual("./RichText");
  const view = await render(<RichText text={"## Zum Lesen"} />);
  expect(screen.getByText("Zum Lesen")).toHaveStyle({ maxWidth: READ_WIDTH });
  await view.unmount();
  await render(<RichText compact text={"## Im Chat"} />);
  expect(screen.getByText("Im Chat")).not.toHaveStyle({ maxWidth: READ_WIDTH });
});

test("ein Link allein im Absatz: „… →“, fremde Seite „↗“ - Pfeil wird nicht vorgelesen; Erwähnung und Link im Satz bleiben", async () => {
  const onOpenContent = jest.fn();
  await render(<RichText onOpenContent={onOpenContent} text={"[Zur Turnierseite](/tournaments/herbst-cup)\n\n[Zum Anbieter](https://example.org/info)\n\n[@paula](/u/paula)\n\nSiehe [hier](https://example.org) im Satz."} />);
  const links = screen.getAllByTestId("rich-more-link");
  expect(links).toHaveLength(2);
  expect(screen.getAllByTestId("rich-more-arrow", { includeHiddenElements: true }).map((node) => node.props.children)).toEqual(["→", "↗"]);
  expect(links[0].props.accessibilityLabel).toBe("Zur Turnierseite");
  expect(screen.getAllByTestId("rich-more-arrow", { includeHiddenElements: true })[0].props.importantForAccessibility).toBe("no");
  await fireEvent.press(links[0]);
  expect(onOpenContent).toHaveBeenCalledWith({ type: "tournament", id: "herbst-cup" });
  await fireEvent.press(links[1]);
  expect(mockOpenLink).toHaveBeenCalledWith("https://example.org/info");
  expect(screen.getByText("@paula")).toBeTruthy();
  expect(screen.getByText("hier")).toBeTruthy();
});
test("nummerierte Listen zählen nach der Stelle („1. 1. 1.“ wird 1., 2., 3.) und lesen die Nummer mit vor", async () => {
  await render(<RichText text={"1. Anmelden\n1. Abstimmen\n1. **Mitfeiern**\n\nDazwischen Text.\n\n1. Neue Liste"} />);
  expect(screen.getAllByText(/^\d\.$/, { includeHiddenElements: true }).map((node) => node.props.children.join(""))).toEqual(["1.", "2.", "3.", "1."]);
  expect(screen.getByLabelText("2. Abstimmen")).toBeTruthy();
  expect(screen.getByLabelText("3. Mitfeiern")).toBeTruthy();
});
// Tabellen und Fett im Link (#2939): wie im Web. Der News-Entwurf auf Knopfdruck (#1668) schreibt den Endstand so.
const ENDSTAND = [
  "## Endstand",
  "",
  "| Platz | Name | Punkte |",
  "| --- | --- | --- |",
  "| **1.** | [**Lena**](/members/lena) | **3** |",
  "| 2. | Noah | – |",
  "",
  "Fett: mit Mitgliedern von THE LION SQUAD - eSPORTS.",
].join("\n");

test("Tabelle aus dem News-Entwurf: Raster statt Zeilen mit „|“, je Zeile ein Screenreader-Text (#2939)", async () => {
  const onOpenContent = jest.fn();
  await render(<RichText text={ENDSTAND} onOpenContent={onOpenContent} />);
  const table = screen.getByTestId("rich-table");
  expect(table).toBeTruthy();
  expect(screen.queryByText(/\|/)).toBeNull();
  expect(screen.queryByText(/---/)).toBeNull();
  expect(screen.getByText("Platz")).toBeTruthy();
  expect(screen.getByText("Noah")).toBeTruthy();
  expect(screen.getByText("Fett: mit Mitgliedern von THE LION SQUAD - eSPORTS.")).toBeTruthy();
  // Je Zeile ein Eintrag für den Screenreader: Spaltenkopf und Wert, ohne Markdown-Zeichen.
  const rows = screen.getAllByTestId("rich-table-row");
  expect(rows).toHaveLength(2);
  expect(rows[0].props.accessibilityLabel).toBe("Platz: 1., Name: Lena, Punkte: 3");
  expect(rows[1].props.accessibilityLabel).toBe("Platz: 2., Name: Noah, Punkte: –");
  expect(screen.getByTestId("rich-table-head").props.accessibilityLabel).toBe("Tabelle: Platz, Name, Punkte");
  // Schmale Geräte: die Tabelle scrollt waagrecht, die Schrift wird nicht kleiner als 14.
  expect(screen.getByTestId("rich-table-scroll").props.horizontal).toBe(true);
  const cells = screen.getAllByTestId("rich-table-cell");
  expect(cells).toHaveLength(9);
  cells.forEach((cell) => expect(StyleSheet.flatten(cell.props.style).fontSize).toBeGreaterThanOrEqual(14));
  // Der Link in der Zelle öffnet das Profil, die Beschriftung steht ohne Sternchen.
  await fireEvent.press(screen.getByText("Lena"));
  expect(mockOpenLink).toHaveBeenCalledWith("/members/lena");
});

test("Zeilen mit „|“ ohne Trennzeile bleiben Text wie bisher (#2939)", async () => {
  await render(<RichText text={"| a | b |\n| c | d |"} />);
  expect(screen.queryByTestId("rich-table")).toBeNull();
  expect(screen.getByText("| a | b |")).toBeTruthy();
  expect(screen.getByText("| c | d |")).toBeTruthy();
});

test("Fett und kursiv in einer Link-Beschriftung ohne sichtbare Sternchen (#2939)", async () => {
  await render(<RichText text={"Sieger: [**Lena**](/members/lena) vor [*Noah*](/members/noah)\n\n[**Zum Profil**](/members/lena)"} />);
  expect(screen.queryByText(/\*/)).toBeNull();
  const bold = screen.getByText("Lena");
  expect([bold.props.style].flat(Infinity)).toEqual(expect.arrayContaining([expect.objectContaining({ fontWeight: "900" })]));
  const italic = screen.getByText("Noah");
  expect([italic.props.style].flat(Infinity)).toEqual(expect.arrayContaining([expect.objectContaining({ fontStyle: "italic" })]));
  await fireEvent.press(screen.getByText("Lena"));
  expect(mockOpenLink).toHaveBeenCalledWith("/members/lena");
  // Ein Link allein im Absatz: „Zum Profil →“, vorgelesen ohne Sternchen.
  expect(screen.getByTestId("rich-more-link").props.accessibilityLabel).toBe("Zum Profil");
});

test("Name mit gleich aussehendem „＠“ bleibt Text ohne Erwähnung (#2939)", async () => {
  const onOpenContent = jest.fn();
  await render(<RichText text={"| Platz | Team |\n| --- | --- |\n| 1. | ＠probe |\n\nGlückwunsch ＠probe"} onOpenContent={onOpenContent} />);
  await fireEvent.press(screen.getByText("＠probe"));
  await fireEvent.press(screen.getByText(/Glückwunsch/));
  expect(onOpenContent).not.toHaveBeenCalled();
  expect(mockOpenLink).not.toHaveBeenCalled();
  expect(screen.getByTestId("rich-table-row").props.accessibilityLabel).toBe("Platz: 1., Team: ＠probe");
});
