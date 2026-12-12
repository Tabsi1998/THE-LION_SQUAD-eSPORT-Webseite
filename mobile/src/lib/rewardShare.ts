import { Share } from "react-native";
import * as FileSystem from "expo-file-system/legacy";
import * as Sharing from "expo-sharing";
import { API_BASE_URL } from "../config";
import { resolveMediaUrl } from "./api";
import type { RewardAward } from "./leagueRewards";

// Teilen-Bild einer Belohnung (#2590; Web: components/tls/rewards/RewardShareButton.jsx, docs/LIGA.md F.4): Das Bild zeichnet der
// Server (/api/rewards/<id>/share.png) - nur, solange die Belohnung öffentlich sichtbar ist. Die App lädt es und öffnet das
// Teilen-Menü des Geräts; „Link teilen“ teilt die Seite des Turniers bzw. der Gesamtwertung. Dieselben Regeln wie im Web.

type ShareableAward = Pick<RewardAward, "id" | "reward" | "tournament"> & { url?: string | null };

const WEB_BASE_URL = API_BASE_URL.replace(/\/api\/?$/, "");

export function rewardImagePath(award: Pick<ShareableAward, "id">): string {
  return `/api/rewards/${encodeURIComponent(award.id)}/share.png`;
}

/** „meister-season-1.png“ aus dem Namen der Belohnung - ohne Umlaute und Sonderzeichen. */
export function rewardFileName(award?: Partial<ShareableAward> | null): string {
  const name = String(award?.reward?.name || "belohnung").toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return `${name || "belohnung"}.png`;
}

/** Eine Belohnung der Gesamtwertung ohne öffentlichen Link lässt sich nicht teilen - es gäbe keine Seite, auf die der Link führt. */
export function canShareReward(award?: Partial<ShareableAward> | null): boolean {
  if (!award) return false;
  return !(String(award.tournament?.id || "").startsWith("overall:") && !award.url);
}

/** Die Seite hinter der Belohnung: der Link des Servers (Gesamtwertung), sonst das Turnier. */
export function rewardShareLink(award?: Partial<ShareableAward> | null): string {
  if (award?.url) return `${WEB_BASE_URL}${award.url}`;
  const slug = award?.tournament?.slug || award?.tournament?.id;
  return slug ? `${WEB_BASE_URL}/tournaments/${encodeURIComponent(slug)}` : WEB_BASE_URL;
}

export function rewardShareText(award?: Partial<ShareableAward> | null): string {
  return [award?.reward?.name, award?.reward?.art?.season, award?.reward?.art?.division, "THE LION SQUAD - eSPORTS"].filter(Boolean).join(" · ");
}

/** Link mit Text ins Teilen-Menü. Abbrechen ist kein Fehler. */
export async function shareRewardLink(award: ShareableAward): Promise<"shared" | "failed"> {
  const url = rewardShareLink(award);
  try {
    await Share.share({ message: `${rewardShareText(award)} ${url}`.trim(), url, title: award.reward?.name || undefined });
    return "shared";
  } catch {
    return "failed";
  }
}

/** Das Bild laden und ins Teilen-Menü geben - geht das auf dem Gerät nicht, wenigstens den Link. Ist die Belohnung nicht (mehr)
 * öffentlich, antwortet der Server 404: dann „failed“. */
export async function shareRewardImage(award: ShareableAward): Promise<"shared" | "failed"> {
  try {
    if (!(await Sharing.isAvailableAsync())) return shareRewardLink(award);
    const download = await FileSystem.downloadAsync(resolveMediaUrl(rewardImagePath(award)), `${FileSystem.cacheDirectory}${rewardFileName(award)}`);
    if (download.status && download.status !== 200) return "failed";
    await Sharing.shareAsync(download.uri, { mimeType: "image/png", UTI: "public.png", dialogTitle: award.reward?.name || "Belohnung teilen" });
    return "shared";
  } catch {
    return "failed";
  }
}
