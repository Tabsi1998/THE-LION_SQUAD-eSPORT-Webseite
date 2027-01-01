import React from "react";
import { StyleSheet } from "react-native";
import { render, screen, waitFor } from "@testing-library/react-native";
import { NewsScreen } from "./NewsScreen";

// Farb-Rollen in den News (#1305), wie NewsPage im Web: die Kategorie in ihrer Farbe (Turniere Cyan, Events Violett,
// Verein Gold, alles andere Grau - kein Rot mehr), „TOP“ für angepinnte Beiträge weiß, Fehler beim Laden orange.

const mockGet = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args) },
  errorMessage: (_error: unknown, fallback: string) => fallback,
  responseFromCache: () => false,
}));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("../../components/MediaImage", () => ({ MediaImage: () => null }));
jest.mock("../../seasons/anchors", () => ({ SeasonPerch: () => null }));

const navigation = { navigate: jest.fn() } as never;
const route = { key: "news", name: "NewsList" } as never;

const color = (testID: string) => StyleSheet.flatten(screen.getByTestId(testID).props.style).color;

beforeEach(() => jest.clearAllMocks());

test("Kategorie in der Farbe ihrer Art, angepinnt weiß", async () => {
  mockGet.mockResolvedValue({
    data: [
      { id: "p", title: "Oben", category: "tournaments", pinned: true, banner_url: "/p.jpg" },
      { id: "e", title: "LAN", category: "events", banner_url: "/e.jpg" },
      { id: "c", title: "Versammlung", category: "club", banner_url: "/c.jpg" },
      { id: "a", title: "Hinweis", category: "announcement", banner_url: "/a.jpg" },
    ],
  });
  await render(<NewsScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("news-category-a")).toBeTruthy());
  expect(color("news-category-p")).toBe("#23AAE1");
  expect(color("news-category-e")).toBe("#9F7AEA");
  expect(color("news-category-c")).toBe("#FFD700");
  expect(color("news-category-a")).toBe("#8E8E99");
  expect(color("news-pinned")).toBe("#FFFFFF");
});

test("Fehler beim Laden in Orange, nicht in Rot", async () => {
  mockGet.mockRejectedValue(new Error("weg"));
  await render(<NewsScreen navigation={navigation} route={route} />);
  const message = await screen.findByText("News konnten nicht geladen werden.");
  expect(StyleSheet.flatten(message.props.style).color).toBe("#FF9F43");
});

const flat = (testID: string) => StyleSheet.flatten(screen.getByTestId(testID).props.style);

test("Gewählt „Alle“ ist Cyan, nur „Verein“ und „Intern“ sind Gold", async () => {
  mockGet.mockResolvedValue({
    data: [
      { id: "m", title: "Nur für uns", category: "club", visibility: "members", banner_url: "/m.jpg" },
      { id: "o", title: "Für alle", category: "tournaments", banner_url: "/o.jpg" },
    ],
  });
  await render(<NewsScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("news-scope-all")).toBeTruthy());
  const all = flat("news-scope-all");
  expect(all.borderColor).toBe("rgba(35, 170, 225, 0.4)");
  expect(all.backgroundColor).not.toMatch(/255, 215, 0/);
  expect(flat("news-scope-all-text").color).toBe("#23AAE1");
  expect(flat("news-internal").color).toBe("#FFD700");
  expect(flat("news-internal").borderColor).toBe("rgba(255, 215, 0, 0.4)");
});

test("Gewählt „Verein“ ist Gold", async () => {
  mockGet.mockResolvedValue({ data: [{ id: "m", title: "Nur für uns", category: "club", visibility: "members", banner_url: "/m.jpg" }] });
  await render(<NewsScreen navigation={navigation} route={{ key: "news", name: "NewsList", params: { scope: "club" } } as never} />);
  await waitFor(() => expect(screen.getByTestId("news-scope-club")).toBeTruthy());
  expect(flat("news-scope-club").borderColor).toBe("rgba(255, 215, 0, 0.4)");
  expect(flat("news-scope-club-text").color).toBe("#FFD700");
  expect(flat("news-scope-all").borderColor).not.toMatch(/35, 170, 225/);
});
