import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { createCeremonyQueue } from "../../achievements/ceremony/queue";
import { RewardMomentHost } from "./RewardMomentHost";

// Teilen in der Zeremonie (#2590, wie RewardMoment.jsx im Web): die erste Belohnung des Pakets als Bild oder Link teilen - nicht bei
// einer Gesamtwertung ohne öffentliche Seite; geht es schief, sagt die Karte, was stattdessen geht.

const mockGet = jest.fn();
const mockPost = jest.fn();
const mockShareImage = jest.fn();
const mockShareLink = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), post: (...args: unknown[]) => mockPost(...args) },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
  resolveMediaUrl: (url: string) => url,
}));
jest.mock("../../lib/rewardShare", () => ({
  ...jest.requireActual("../../lib/rewardShare"),
  shareRewardImage: (...args: unknown[]) => mockShareImage(...args),
  shareRewardLink: (...args: unknown[]) => mockShareLink(...args),
}));
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ user: { id: "u1" } }) }));
jest.mock("../../lib/openLink", () => ({ openLink: jest.fn(() => "browser") }));
jest.mock("../MediaImage", () => ({ MediaImage: () => null }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const reward = (id: string, extra: Record<string, unknown> = {}) => ({
  id, kind: "trophy", rank: 1, rank_label: "1. Platz", updated_at: "2026-11-12", tournament: { id: "t1", slug: "cod" },
  reward: { kind: "medal", kind_label: "Medaille", name: `Gold ${id}`, art: { season: "Season 1", place: "1. Platz", metal: "gold" } }, ...extra,
});

beforeEach(() => {
  jest.clearAllMocks();
  mockPost.mockResolvedValue({ data: {} });
});

const show = async (rewards: unknown[]) => {
  mockGet.mockImplementation((path: string) => Promise.resolve({ data: path === "/me/rewards/unseen" ? { rewards } : {} }));
  await render(<RewardMomentHost queue={createCeremonyQueue()} />);
  await waitFor(() => expect(screen.getByTestId("reward-moment")).toBeTruthy());
};

test("Bild und Link der ersten Belohnung teilen", async () => {
  mockShareImage.mockResolvedValue("shared");
  mockShareLink.mockResolvedValue("shared");
  await show([reward("a"), reward("b")]);
  await fireEvent.press(screen.getByTestId("reward-moment-share-image"));
  await waitFor(() => expect(mockShareImage).toHaveBeenCalledWith(expect.objectContaining({ id: "a" })));
  await fireEvent.press(screen.getByTestId("reward-moment-share-link"));
  await waitFor(() => expect(mockShareLink).toHaveBeenCalledWith(expect.objectContaining({ id: "a" })));
  expect(screen.queryByTestId("reward-moment-share-error")).toBeNull();
});

test("geht das Bild nicht, steht ein Hinweis da", async () => {
  mockShareImage.mockResolvedValue("failed");
  await show([reward("a")]);
  await fireEvent.press(screen.getByTestId("reward-moment-share-image"));
  await waitFor(() => expect(screen.getByTestId("reward-moment-share-error")).toHaveTextContent("Teilen ging nicht – teile stattdessen den Link."));
});

test("Gesamtwertung ohne öffentliche Seite: keine Teilen-Knöpfe", async () => {
  await show([reward("a", { tournament: { id: "overall:cod" } })]);
  expect(screen.queryByTestId("reward-moment-share-image")).toBeNull();
  expect(screen.queryByTestId("reward-moment-share-link")).toBeNull();
});
