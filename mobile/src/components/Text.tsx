import React from "react";
import { StyleSheet, Text as RNText, type TextProps } from "react-native";
import { mergeRefs, useRoomProbe } from "../seasons/useRoom";
import { colors, typeScale } from "../theme";

// Schrift der App. Solange eine Saison Deko an Karten hängt, meldet sich jede Zeile für die Platzprüfung (#1295) -
// Netze, Fledermäuse, Ketten und Wimpel liegen dann nie über Überschriften, Augenbrauen oder Text.

type Props = TextProps & { ref?: React.Ref<RNText> };

function ProbedText({ style, base, ...props }: Props & { base: object }) {
  const probe = useRoomProbe("text");
  return (
    <RNText
      {...props}
      ref={probe ? mergeRefs(props.ref, probe.ref) : props.ref}
      onTextLayout={probe ? (event) => {
        probe.onTextLayout?.(event);
        props.onTextLayout?.(event);
      } : props.onTextLayout}
      style={[base, style]}
    />
  );
}

export function Title(props: Props) {
  return <ProbedText {...props} base={textStyles.title} />;
}

export function Heading(props: Props) {
  return <ProbedText {...props} base={textStyles.heading} />;
}

export function Body(props: Props) {
  return <ProbedText {...props} base={textStyles.body} />;
}

export function Muted(props: Props) {
  return <ProbedText {...props} base={textStyles.muted} />;
}

/** Kurze Schilder, Kürzel und Spaltenköpfe (#2597) - die kleinste Stufe, 12 Punkte. */
export function Label(props: Props) {
  return <ProbedText {...props} base={textStyles.label} />;
}

/** Die Grundschriften, etwa für Bausteine mit eigenem Text (Hochzählen, #1969). */
export const textStyles = StyleSheet.create({
  title: {
    color: colors.white,
    fontSize: typeScale.title,
    fontWeight: "800",
    letterSpacing: 0,
  },
  heading: {
    color: colors.white,
    fontSize: typeScale.heading,
    fontWeight: "800",
    letterSpacing: 0,
  },
  body: {
    color: colors.white,
    fontSize: typeScale.body,
    lineHeight: 24,
    letterSpacing: 0,
  },
  muted: {
    color: colors.muted,
    fontSize: typeScale.muted,
    lineHeight: 20,
    letterSpacing: 0,
  },
  label: {
    color: colors.muted,
    fontSize: typeScale.label,
    lineHeight: 16,
    fontWeight: "700",
    letterSpacing: 0,
  },
});
