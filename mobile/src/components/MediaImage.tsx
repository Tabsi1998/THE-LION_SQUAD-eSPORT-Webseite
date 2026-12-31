import React, { useEffect, useMemo, useState } from "react";
import { Image, PixelRatio, StyleSheet, View, type ImageResizeMode, type ImageStyle, type LayoutChangeEvent, type StyleProp, type ViewStyle } from "react-native";
import { resolveMediaUrl } from "../lib/api";
import { sizedUpload } from "../lib/gallery";
import { colors } from "../theme";

export type UploadWidth = 160 | 320 | 400 | 800 | 1600;

/** Die vorgehaltenen Breiten des Servers - 160 und 320 seit #1227 für Profilbilder, Logos und kleine Kacheln. */
export const UPLOAD_WIDTHS: UploadWidth[] = [160, 320, 400, 800, 1600];

/** Die kleinste vorgehaltene Fassung, die die gezeichnete Breite in Gerätepixeln abdeckt (#219, #1227). */
export function widthForLayout(layoutWidth: number, pixelRatio: number = PixelRatio.get()): UploadWidth {
  const px = Math.ceil(layoutWidth * pixelRatio);
  return UPLOAD_WIDTHS.find((width) => px <= width) ?? 1600;
}

/**
 * Bild aus den Uploads in passender Breite: Ohne `width` misst die Hülle sich selbst und lädt
 * die kleinste Fassung, die die Fläche in Gerätepixeln füllt - ein Profilbild bekommt 160 oder
 * 320, eine Kachel 400, eine Karte 800, ein Kopfbild 1600 statt immer des Originals (#219, #1227).
 * Fremde Adressen bleiben, wie sie sind. Lädt das Bild nicht, steht der Rückfall da.
 */
export function MediaImage({
  uri,
  fallback,
  style,
  imageStyle,
  resizeMode = "cover",
  width,
  onFallbackChange,
}: {
  uri?: string | null;
  fallback?: React.ReactNode;
  style?: StyleProp<ViewStyle>;
  imageStyle?: StyleProp<ImageStyle>;
  resizeMode?: ImageResizeMode;
  /** Feste Fassung statt Messen - etwa wenn die Adresse schon eine Breite trägt. */
  width?: UploadWidth;
  /**
   * Meldet, ob gerade der Rückfall steht - vor dem Messen oder weil das Bild nicht geladen hat -, damit die Karte nichts
   * doppelt zeigt (#1317).
   */
  onFallbackChange?: (showing: boolean) => void;
}) {
  const [layoutWidth, setLayoutWidth] = useState<number | null>(null);
  const chosen = width ?? (layoutWidth == null ? null : widthForLayout(layoutWidth));
  const sourceUrl = useMemo(() => (chosen == null ? "" : resolveMediaUrl(sizedUpload(uri, chosen))), [uri, chosen]);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [sourceUrl]);

  const showingFallback = !sourceUrl || failed;
  useEffect(() => {
    onFallbackChange?.(showingFallback);
    // Nur der Stand zählt; eine neue Rückruf-Funktion je Zeichnen meldet nichts neu.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [showingFallback]);

  const onLayout = (event: LayoutChangeEvent) => {
    const measured = event.nativeEvent.layout.width;
    // Die erste sinnvolle Breite zählt; ein späteres Umbrechen lädt nicht neu.
    if (measured > 0) setLayoutWidth((previous) => previous ?? measured);
  };

  return (
    <View style={[styles.shell, style]} onLayout={width ? undefined : onLayout} testID="media-image-shell">
      {!showingFallback ? (
        <Image
          source={{ uri: sourceUrl }}
          style={[StyleSheet.absoluteFill, imageStyle]}
          resizeMode={resizeMode}
          onError={() => setFailed(true)}
          testID="media-image"
        />
      ) : (
        fallback
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  shell: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.06)",
    borderColor: colors.border,
    borderWidth: 1,
    justifyContent: "center",
    overflow: "hidden",
  },
});
