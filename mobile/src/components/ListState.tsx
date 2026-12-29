import React, { useEffect, useRef, useState } from "react";
import { Ionicons } from "@expo/vector-icons";
import { LionArt, type LionArtKind } from "./LionArt";
import axios from "axios";
import { ActivityIndicator, Animated, Easing, StyleSheet, View } from "react-native";
import { offlineLabel, useNetwork } from "../lib/network";
import { InvalidIdError } from "../lib/apiIds";
import { colors, radius } from "../theme";
import { Button } from "./Button";
import { useReduceMotion } from "./FadeIn";
import { Body, Muted } from "./Text";

// Zustände einer Liste oder Seite (#1152): leer, Fehler und offline sehen verschieden aus. Leer sagt, was der nächste
// Schritt ist, und hat einen Knopf dafür (oder sagt, warum es keinen gibt); ein Ladefehler hat „Nochmal versuchen“ und
// sagt nie „nichts da“; ohne Netz steht oben in jedem Screen die schmale Leiste „Offline · Stand 14:05“, und der zuletzt
// geladene Stand bleibt stehen. Die Platzhalter beim Laden stehen still, wenn „Bewegung reduzieren“ an ist.

export function LoadingState({ label = "Lade Daten ..." }: { label?: string }) {
  return (
    <View style={styles.center}>
      <ActivityIndicator color={colors.cyan} />
      <Muted>{label}</Muted>
    </View>
  );
}

type EmptyTone = "cyan" | "gold" | "danger";
export type StateAction = { label: string; onPress: () => void; testID?: string };

export function EmptyState({
  detail,
  art = "sleep",
  title,
  action,
  secondaryAction,
  testID,
}: {
  detail?: string;
  /** Von früher: das Symbol - der Löwe ersetzt es (#1325), der Wert wird nicht mehr gezeigt. */
  icon?: keyof typeof Ionicons.glyphMap;
  /** Welcher Löwe (#1325): sleep (noch nichts da), search (nichts gefunden), offline. */
  art?: LionArtKind;
  title: string;
  /** Von früher: die Farbe des Symbols - mit dem Löwen ohne Wirkung. */
  tone?: EmptyTone;
  /** Der nächste Schritt - genau ein wichtiger Knopf. */
  action?: StateAction | null;
  /** Ein zweiter, leiser Weg (etwa „Beitrittscode eingeben“). */
  secondaryAction?: StateAction | null;
  testID?: string;
}) {
  return (
    <View style={styles.center} testID={testID}>
      {/* Der Löwe wie im Web (#1325): schläft, sucht oder hat den Stecker in der Hand. */}
      <LionArt art={art} size={96} />
      <Body style={styles.emptyTitle} accessibilityRole="header">{title}</Body>
      {detail ? <Muted style={styles.detail}>{detail}</Muted> : null}
      {action || secondaryAction ? (
        <View style={styles.actions}>
          {action ? <Button label={action.label} onPress={action.onPress} testID={action.testID} style={styles.action} /> : null}
          {secondaryAction ? <Button label={secondaryAction.label} variant="secondary" onPress={secondaryAction.onPress} testID={secondaryAction.testID} style={styles.action} /> : null}
        </View>
      ) : null}
    </View>
  );
}

/** Was beim Laden schiefging - entscheidet, was der Fehlerzustand sagt. */
export type LoadProblem = {
  kind: "offline" | "notFound" | "denied" | "error";
  message: string;
  /** Der Server hat 410 gesagt (#2164): das gab es, ist aber zurückgezogen - `message` ist sein Hinweistext. */
  gone?: boolean;
  /** 410 mit neuer Adresse (#2025): eine Team-Liga-Saison steht jetzt als Referenz - nur `/references/<id>`. */
  movedTo?: string;
};

/** Die neue Adresse aus `detail.moved_to` - nur eine Referenz der eigenen Website, nie eine fremde Adresse. */
function movedTarget(detail: unknown): string | undefined {
  const target = detail && typeof detail === "object" ? (detail as { moved_to?: unknown }).moved_to : undefined;
  return typeof target === "string" && /^\/references\/[A-Za-z0-9_-]+$/.test(target) ? target : undefined;
}

/** Wenn der Server bei 410 keinen Text mitschickt: ruhig, ohne Fehler. */
const GONE_TITLE = "Zurückgezogen";
const GONE_DETAIL = "Das wurde zurückgezogen und ist nicht mehr zu sehen.";

/** Aus einem Fehler des API-Clients: kein Netz, nicht gefunden (404) oder zurückgezogen (410), nicht erlaubt (401/403) oder etwas anderes. */
export function loadProblem(error: unknown): LoadProblem {
  // Eine Kennung, die nicht in einen API-Pfad taugt (#1000), gibt es nicht - kein Abruf, sondern „nicht gefunden“.
  if (error instanceof InvalidIdError) return { kind: "notFound", message: "" };
  if (axios.isAxiosError(error)) {
    const status = error.response?.status;
    const detail = error.response?.data?.detail;
    // Text oder (seit #2025) ein Objekt mit `message`.
    const raw = typeof detail === "string" ? detail : detail && typeof detail === "object" ? (detail as { message?: unknown }).message : "";
    const message = typeof raw === "string" ? raw : "";
    if (!error.response) return { kind: "offline", message };
    if (status === 404) return { kind: "notFound", message };
    // Zurückgezogen (#2164): wie „nicht gefunden“ ohne Nochmal versuchen, aber mit dem Hinweis des Servers.
    if (status === 410) {
      const movedTo = movedTarget(detail);
      return { kind: "notFound", message: message.trim(), gone: true, ...(movedTo ? { movedTo } : {}) };
    }
    if (status === 401 || status === 403) return { kind: "denied", message };
    return { kind: "error", message };
  }
  return { kind: "error", message: error instanceof Error ? error.message : "" };
}

const PROBLEM_TEXT: Record<LoadProblem["kind"], { title: string; detail: string; art: LionArtKind }> = {
  offline: { title: "Ohne Netz", detail: "Sobald dein Handy wieder Netz hat, lädt es hier weiter. Nichts ist verloren.", art: "offline" },
  notFound: { title: "Nicht gefunden", detail: "Das gibt es nicht (mehr) oder es ist nicht sichtbar.", art: "search" },
  denied: { title: "Nicht freigegeben", detail: "Das sehen nur Mitglieder oder die zuständige Leitung.", art: "sleep" },
  error: { title: "Laden hat nicht geklappt", detail: "Da ist uns ein Kabel rausgerutscht - das liegt an der Verbindung oder am Server, nicht an dir.", art: "offline" },
};

/**
 * Ein Ladefehler - nie „nichts da“. Mit `problem` (aus `loadProblem`) sagt er, was los ist: ohne Netz und bei
 * anderen Fehlern mit „Nochmal versuchen“, bei „nicht gefunden“ der Text der Seite (`title`/`detail`), bei „zurückgezogen“
 * (410) der Hinweis des Servers (sonst `goneDetail` oder ein ruhiger Rückfalltext), nie mit „Nochmal versuchen“. Ohne `problem`
 * zeigt er `title` und `detail` wie bisher.
 */
export function ErrorState({
  title,
  detail,
  goneTitle,
  goneDetail,
  problem = null,
  onRetry,
  action,
  testID = "error-state",
}: {
  title?: string;
  detail?: string;
  /** Titel und Rückfalltext, wenn die Sache zurückgezogen ist (410) - etwa „Beitrag zurückgezogen“. */
  goneTitle?: string;
  goneDetail?: string;
  problem?: LoadProblem | null;
  onRetry?: (() => void) | null;
  /** Statt „Nochmal versuchen“ ein anderer Weg (etwa bei „nicht gefunden“ zur Übersicht). */
  action?: StateAction | null;
  testID?: string;
}) {
  const kind = problem?.kind || "error";
  const known = PROBLEM_TEXT[kind];
  const pageText = !problem || kind === "notFound" || kind === "denied";
  const gone = Boolean(problem?.gone);
  const shownTitle = gone ? goneTitle || GONE_TITLE : (pageText && title) || known.title;
  const shownDetail = gone ? problem?.message || goneDetail || GONE_DETAIL : (pageText && detail) || (kind === "denied" && problem?.message) || known.detail;
  const retry = onRetry && (kind === "offline" || kind === "error") ? onRetry : null;
  return (
    <View style={styles.center} testID={testID} data-kind={problem ? kind : undefined} accessibilityLiveRegion="polite">
      <LionArt art={known.art} size={96} />
      <Body style={styles.emptyTitle} accessibilityRole="header">{shownTitle}</Body>
      <Muted style={styles.detail}>{shownDetail}</Muted>
      {retry ? <Button label="Nochmal versuchen" icon="refresh" arrow={false} onPress={retry} testID={`${testID}-retry`} style={styles.action} /> : null}
      {!retry && action ? <Button label={action.label} variant="secondary" onPress={action.onPress} testID={action.testID} style={styles.action} /> : null}
    </View>
  );
}

/**
 * Ein Teil kam nicht (#1001, #1152): der Rest bleibt stehen, das Fehlende behält den letzten Stand - eine Zeile sagt
 * es und bietet „Nochmal versuchen“ an.
 */
export function PartialLoadNotice({ problem, onRetry, testID = "partial-load" }: { problem: LoadProblem; onRetry: () => void; testID?: string }) {
  const offline = problem.kind === "offline";
  return (
    <View style={styles.partial} testID={testID} accessibilityLiveRegion="polite">
      <Ionicons name={offline ? "cloud-offline-outline" : "alert-circle-outline"} color={colors.gold} size={16} />
      <Muted style={styles.partialText}>{offline ? "Ohne Netz – manches ist vom letzten Laden." : "Nicht alles geladen – manches ist vom letzten Laden."}</Muted>
      <Button compact variant="secondary" label="Nochmal" accessibilityLabel="Nochmal versuchen" onPress={onRetry} testID={`${testID}-retry`} />
    </View>
  );
}

/**
 * Die schmale Leiste oben in jedem Screen (#1152): „Offline · Stand 14:05 · zum Aktualisieren ziehen“, solange das Netz
 * fehlt. Der Stand ist die Zeit der gezeigten Daten (lib/network.ts). Verschwindet von selbst, wenn das Netz wieder da ist.
 */
export function OfflineBar() {
  const { offline, stand } = useNetwork();
  if (!offline) return null;
  const label = offlineLabel(stand);
  return (
    <View style={styles.bar} testID="offline-bar" accessibilityRole="text" accessibilityLiveRegion="polite" accessibilityLabel={`${label}. Zum Aktualisieren nach unten ziehen.`}>
      <LionArt art="offline" size={24} color={colors.gold} />
      <Muted style={styles.barText} numberOfLines={2}>{label} · zum Aktualisieren ziehen</Muted>
    </View>
  );
}

/** Früher eine Karte je Screen - jetzt sagt das die Leiste oben; bleibt für Hinweise, die nicht das Netz betreffen. */
export function OfflineNotice({
  detail = "Du siehst gespeicherte Daten. Ziehe zum Aktualisieren, sobald dein Netz wieder stabil ist.",
  title = "Offline-Modus",
}: {
  detail?: string;
  title?: string;
}) {
  return (
    <View style={styles.notice}>
      <LionArt art="offline" size={40} />
      <View style={styles.noticeText}>
        <Body style={styles.noticeTitle}>{title}</Body>
        <Muted>{detail}</Muted>
      </View>
    </View>
  );
}

/**
 * SkeletonCard – Platzhalter für Listeneinträge während des Ladens. Ein zarter Schimmer wandert langsam darüber (#1679,
 * wie im Web): nur ein Band per translateX auf dem nativen Treiber, die Karte selbst bleibt fest - Höhe und Breite
 * stehen von Anfang an, nichts springt. Mit „Bewegung reduzieren“ fehlt der Schimmer.
 * Verwendung: <SkeletonCard hasImage /> oder <SkeletonCard lines={2} />
 */
export const SHIMMER_MS = 2200;

export function SkeletonCard({ hasImage = true, lines = 3 }: { hasImage?: boolean; lines?: number }) {
  const reduce = useReduceMotion();
  const progress = useRef(new Animated.Value(0)).current;
  const [width, setWidth] = useState(0);

  useEffect(() => {
    if (reduce || width <= 0) {
      progress.setValue(0);
      return undefined;
    }
    const anim = Animated.loop(
      Animated.timing(progress, { toValue: 1, duration: SHIMMER_MS, easing: Easing.inOut(Easing.ease), useNativeDriver: true }),
    );
    anim.start();
    return () => anim.stop();
  }, [progress, reduce, width]);

  const translateX = progress.interpolate({ inputRange: [0, 1], outputRange: [-width, width] });

  return (
    <View
      style={skeletonStyles.card}
      testID="skeleton-card"
      data-still={reduce ? "1" : "0"}
      onLayout={(event) => setWidth(event.nativeEvent.layout.width)}
    >
      {hasImage && <View style={skeletonStyles.image} />}
      <View style={skeletonStyles.body}>
        {Array.from({ length: lines }).map((_, i) => (
          <View
            key={i}
            style={[
              skeletonStyles.line,
              i === 0 && skeletonStyles.lineTitle,
              i === lines - 1 && skeletonStyles.lineShort,
            ]}
          />
        ))}
      </View>
      {/* Erst mit gemessener Breite: vorher stünde das Band still links auf der Karte. */}
      {reduce || width <= 0 ? null : (
        <Animated.View
          pointerEvents="none"
          testID="skeleton-shimmer"
          style={[skeletonStyles.shimmer, { transform: [{ translateX }] }]}
        />
      )}
    </View>
  );
}

/**
 * SkeletonList – zeigt n SkeletonCards als Platzhalter.
 */
export function SkeletonList({ count = 4, hasImage = true }: { count?: number; hasImage?: boolean }) {
  const items = Array.from({ length: count });
  return (
    <View style={{ gap: 12, paddingTop: 8 }} accessibilityLabel="Lädt" accessibilityState={{ busy: true }}>
      {items.map((_, i) => (
        // eslint-disable-next-line react/no-array-index-key
        <React.Fragment key={i}>
          <SkeletonCard hasImage={hasImage} />
        </React.Fragment>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  center: {
    alignItems: "center",
    gap: 9,
    paddingHorizontal: 18,
    paddingVertical: 28,
  },
  emptyTitle: {
    fontWeight: "800",
    textAlign: "center",
  },
  detail: {
    textAlign: "center",
  },
  actions: {
    alignSelf: "stretch",
    gap: 8,
    marginTop: 6,
  },
  action: {
    alignSelf: "stretch",
  },
  partial: {
    alignItems: "center",
    borderColor: "rgba(255, 215, 0, 0.3)",
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 8,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  partialText: {
    color: colors.gold,
    flex: 1,
  },
  bar: {
    alignItems: "center",
    backgroundColor: "rgba(255, 215, 0, 0.1)",
    borderBottomColor: "rgba(255, 215, 0, 0.3)",
    borderBottomWidth: 1,
    flexDirection: "row",
    gap: 8,
    minHeight: 30,
    paddingHorizontal: 14,
    paddingVertical: 5,
  },
  barText: {
    color: colors.gold,
    flex: 1,
    fontWeight: "800",
  },
  notice: {
    alignItems: "center",
    backgroundColor: "rgba(255, 215, 0, 0.08)",
    borderColor: "rgba(255, 215, 0, 0.24)",
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 10,
    padding: 12,
  },
  noticeText: {
    flex: 1,
    gap: 2,
    minWidth: 0,
  },
  noticeTitle: {
    color: colors.gold,
    fontWeight: "900",
  },
});

const skeletonStyles = StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderWidth: 1,
    borderRadius: radius.lg,
    overflow: "hidden",
  },
  image: {
    backgroundColor: "rgba(255, 255, 255, 0.07)",
    height: 138,
    width: "100%",
  },
  body: {
    gap: 8,
    padding: 14,
  },
  line: {
    backgroundColor: "rgba(255, 255, 255, 0.08)",
    borderRadius: radius.sm,
    height: 12,
    width: "90%",
  },
  lineTitle: {
    height: 16,
    width: "75%",
  },
  lineShort: {
    width: "50%",
  },
  shimmer: {
    backgroundColor: "rgba(255, 255, 255, 0.05)",
    bottom: 0,
    left: 0,
    position: "absolute",
    top: 0,
    width: "60%",
  },
});
