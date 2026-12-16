import { Share } from "react-native";

// Teilen-Bild einer Belohnung (#2590, Web: components/tls/rewards/RewardShareButton.jsx): das Bild zeichnet der Server, die App lädt
// es und öffnet das Teilen-Menü; der Link führt zur Seite des Turniers bzw. der Gesamtwertung.

const mockFs = { cacheDirectory: "file:///cache/", downloadAsync: jest.fn() };
const mockSharing = { isAvailableAsync: jest.fn(), shareAsync: jest.fn() };
jest.mock("expo-file-system/legacy", () => mockFs);
jest.mock("expo-sharing", () => mockSharing);
jest.mock("./api", () => ({ resolveMediaUrl: (value?: string | null) => (value ? `https://verein.example${value}` : "") }));
jest.mock("../config", () => ({ API_BASE_URL: "https://verein.example/api" }));

// eslint-disable-next-line @typescript-eslint/no-require-imports
const { canShareReward, rewardFileName, rewardImagePath, rewardShareLink, rewardShareText, shareRewardImage, shareRewardLink } = require("./rewardShare");

const AWARD = {
  id: "aw 1", kind: "trophy", rank_label: "1. Platz", tournament: { id: "t1", slug: "cod-liga-season-1" },
  reward: { name: "Meister Ölberg", art: { season: "Season 1", division: "Liga 1" } },
};

beforeEach(() => {
  mockFs.downloadAsync.mockReset();
  mockSharing.isAvailableAsync.mockReset();
  mockSharing.shareAsync.mockReset();
});

test("Pfad, Dateiname, Link und Text wie im Web", () => {
  expect(rewardImagePath(AWARD)).toBe("/api/rewards/aw%201/share.png");
  expect(rewardFileName(AWARD)).toBe("meister-olberg.png");
  expect(rewardFileName({ reward: { name: "!!!" } })).toBe("belohnung.png");
  expect(rewardFileName({})).toBe("belohnung.png");
  expect(rewardShareLink(AWARD)).toBe("https://verein.example/tournaments/cod-liga-season-1");
  expect(rewardShareLink({ ...AWARD, url: "/liga/cod/gesamt" })).toBe("https://verein.example/liga/cod/gesamt");
  expect(rewardShareLink({ id: "x" })).toBe("https://verein.example");
  expect(rewardShareText(AWARD)).toBe("Meister Ölberg · Season 1 · Liga 1 · THE LION SQUAD - eSPORTS");
});

test("Gesamtwertung ohne öffentliche Seite lässt sich nicht teilen", () => {
  expect(canShareReward(AWARD)).toBe(true);
  expect(canShareReward({ ...AWARD, tournament: { id: "overall:cod" } })).toBe(false);
  expect(canShareReward({ ...AWARD, tournament: { id: "overall:cod" }, url: "/liga/cod/gesamt" })).toBe(true);
  expect(canShareReward(null)).toBe(false);
});

test("„Bild teilen“ lädt das Bild des Servers und öffnet das Teilen-Menü - Fehler und 404 sind „failed“", async () => {
  mockSharing.isAvailableAsync.mockResolvedValue(true);
  mockFs.downloadAsync.mockResolvedValue({ uri: "file:///cache/meister-olberg.png", status: 200 });
  expect(await shareRewardImage(AWARD)).toBe("shared");
  expect(mockFs.downloadAsync).toHaveBeenCalledWith("https://verein.example/api/rewards/aw%201/share.png", "file:///cache/meister-olberg.png");
  expect(mockSharing.shareAsync).toHaveBeenCalledWith("file:///cache/meister-olberg.png", { mimeType: "image/png", UTI: "public.png", dialogTitle: "Meister Ölberg" });
  mockFs.downloadAsync.mockResolvedValue({ uri: "file:///cache/x.png", status: 404 });
  expect(await shareRewardImage(AWARD)).toBe("failed");
  mockFs.downloadAsync.mockRejectedValue(new Error("offline"));
  expect(await shareRewardImage(AWARD)).toBe("failed");
});

test("ohne Teilen-Menü für Dateien teilt es den Link mit Text", async () => {
  mockSharing.isAvailableAsync.mockResolvedValue(false);
  const share = jest.spyOn(Share, "share").mockResolvedValue({ action: "sharedAction" } as never);
  expect(await shareRewardImage(AWARD)).toBe("shared");
  expect(mockFs.downloadAsync).not.toHaveBeenCalled();
  expect((share.mock.calls[0][0] as { message: string }).message).toBe("Meister Ölberg · Season 1 · Liga 1 · THE LION SQUAD - eSPORTS https://verein.example/tournaments/cod-liga-season-1");
  share.mockRejectedValueOnce(new Error("nein"));
  expect(await shareRewardLink(AWARD)).toBe("failed");
  share.mockRestore();
});
