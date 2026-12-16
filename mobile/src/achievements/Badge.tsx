import React, { useId, useRef } from "react";
import { View } from "react-native";
import Svg, { Circle, ClipPath, Defs, G, LinearGradient, Path, RadialGradient, Stop } from "react-native-svg";
import { type Look, isMedalMaterial, lookFor, resolveArt } from "./badgeArt";
import { MedalArt, type MedalMotionLevel, arcPath } from "./Medal";
import { useMedalMotion } from "./medalMotion";
import { Motif } from "./Motif";
import { type SceneKind, badgeSceneFor } from "./scenes";
// Teil B (#2742): Wappen und geheime Szenen melden sich beim Laden im Register an (SceneArt.tsx).
import { SealArt } from "./SceneArt";

// Erfolge II (E13, #623) und „Erfolge neu, Stufe 4“ (#2742): das Abzeichen in der App - wie Badge.jsx im Web.
// Holz bis Diamant sind Medaillen mit eigenen Details je Material (Medal.tsx), der Diamant ein Brillant ohne runden
// Rahmen; Legendär (rot mit Löwenkopf) und Geheim (violett mit Schleier) bleiben bis Teil B das runde Emblem. Am Rand gibt
// es keine Kerben mehr - die Stufe steht nur als Material im Namen („Gold“). Nicht erreichte Stufen: Silhouette mit
// Fortschrittsbogen. Bewegung nur mit `animate`, nur solange die Medaille zu sehen ist (medalMotion.ts) und nie bei
// „Bewegung reduzieren“; unter 64 px läuft nur der Glanz. Teil B hängt Szenen und Wappen je `scene` ein (scenes.ts):
// seit B1 hat jeder legendäre Erfolg sein eigenes Wappen, seit B2 jeder gefundene geheime seine Szene; ein noch nicht
// gefundener geheimer ist ein Siegel, das sich nur angetippt (`awake`) ein paar Sekunden bewegt (SceneArt.tsx).

export const BADGE_SIZES = { xs: 24, sm: 32, md: 40, lg: 56, xl: 96, hero: 160 } as const;
export type BadgeSize = keyof typeof BADGE_SIZES | number;
// Lichtschein und Flammen des Wappens reichen über den Rand (im Web overflow: visible): das <Svg> wird um BLEED größer
// gezeichnet und mit negativem Rand wieder auf die Größe der Medaille gebracht - das Layout bleibt gleich.
const BLEED = 10;
// Motiv ohne eigenes Bild (z. B. eine im Admin angelegte Gruppe ohne Motiv): ein Pokal.
const FALLBACK_MOTIF = "champion";

export { Motif } from "./Motif";
export { arcPath } from "./Medal";

function LionCrest({ color, accent }: { color: string; accent: string }) {
  return (
    <G transform="translate(50 9.5) scale(0.62)" testID="badge-lion-crest">
      <Path d="M-11 -2 C-13 -9 -8 -12 -4 -9 C-2 -12 2 -12 4 -9 C8 -12 13 -9 11 -2 C13 3 10 8 6 9 L-6 9 C-10 8 -13 3 -11 -2 Z" fill={color} />
      <Path d="M-6 -3 C-4 -5 -1 -5 0 -3 C1 -5 4 -5 6 -3" stroke={accent} strokeWidth={1.6} fill="none" strokeLinecap="round" />
      <Path d="M-4 3 L0 6 L4 3" stroke={accent} strokeWidth={1.4} fill="none" strokeLinecap="round" strokeLinejoin="round" />
      <Circle cx={-3.2} cy={-0.5} r={1.1} fill={accent} />
      <Circle cx={3.2} cy={-0.5} r={1.1} fill={accent} />
    </G>
  );
}

/** Legendär und Geheim (E8, #618): das runde Emblem mit Relief ohne SVG-Filter - bis Teil B unverändert, ohne Kerben. */
function ClassicArt({ id, look, locked, motif, px, progress }: { id: string; look: Look; locked: boolean; motif: string; px: number; progress: number }) {
  const ink = locked ? "rgba(255,255,255,0.28)" : look.ink;
  const clip = `url(#${id}-disc)`;
  const relief = !locked && px >= 64;
  return (
    <>
      {!locked && (
        <Defs>
          <RadialGradient id={`${id}-disc-fill`} cx="38%" cy="32%" r="75%">
            <Stop offset="0%" stopColor={look.light} stopOpacity={0.95} />
            <Stop offset="45%" stopColor={look.base} />
            <Stop offset="100%" stopColor={look.dark} />
          </RadialGradient>
          <LinearGradient id={`${id}-rim`} x1="0" y1="0" x2="1" y2="1">
            <Stop offset="0%" stopColor={look.light} />
            <Stop offset="50%" stopColor={look.rim} />
            <Stop offset="100%" stopColor={look.dark} />
          </LinearGradient>
          <ClipPath id={`${id}-disc`}><Circle cx={50} cy={50} r={38} /></ClipPath>
        </Defs>
      )}
      {!locked && <Circle cx={50} cy={50} r={46} fill={look.glow} opacity={0.12} />}
      <Circle cx={50} cy={50} r={46} fill={locked ? "#26262B" : `url(#${id}-rim)`} stroke={locked ? "rgba(255,255,255,0.12)" : look.dark} strokeWidth={1} />
      {locked && <Circle cx={50} cy={50} r={43} fill="none" stroke="rgba(255,255,255,0.14)" strokeWidth={1} strokeDasharray="3 3" />}
      <Circle cx={50} cy={50} r={38} fill={locked ? "#18181C" : `url(#${id}-disc-fill)`} />
      {!locked && look.texture === "veil" && (
        <G clipPath={clip} fill={look.dark} opacity={0.55}>
          <Path d="M0 62 C 20 50, 40 74, 60 60 S 90 52, 100 64 L100 100 L0 100 Z" />
        </G>
      )}
      {!locked && <Circle cx={50} cy={50} r={38} fill="none" stroke={look.light} strokeOpacity={0.35} strokeWidth={1} />}
      {!locked && <Circle cx={50} cy={50} r={35} fill="none" stroke={look.dark} strokeOpacity={0.5} strokeWidth={0.8} />}
      {/* Motiv als Relief: Schatten unten rechts, Licht oben links, darüber das Motiv - erst ab 64 px. */}
      {relief && (
        <G opacity={0.85} transform="translate(0.9 1.1)">
          <Motif art={motif} x={26} y={26} size={48} color={look.dark} />
        </G>
      )}
      {relief && (
        <G opacity={0.45} transform="translate(-0.7 -0.8)">
          <Motif art={motif} x={26} y={26} size={48} color="#FFFFFF" />
        </G>
      )}
      <G testID="badge-motif">
        <Motif art={motif} x={26} y={26} size={48} color={ink} />
      </G>
      {!locked && look.motion === "flame" && (
        <G fill={look.accent || look.light} opacity={0.85}>
          <Path d="M18 74 c-2 -6 1 -9 3 -12 c0 4 3 5 3 9 c2 -3 1 -6 1 -8 c4 4 4 10 -1 13 c-3 2 -5 1 -6 -2z" />
          <Path d="M79 72 c-2 -6 1 -9 3 -12 c0 4 3 5 3 9 c2 -3 1 -6 1 -8 c4 4 4 10 -1 13 c-3 2 -5 1 -6 -2z" />
        </G>
      )}
      {!locked && look.key === "legendary" && <LionCrest color={look.dark} accent={look.accent || look.light} />}
      {locked && progress > 0 && (
        <Path testID="badge-progress" d={arcPath(50, 50, 43, 0, Math.max(2, (progress / 100) * 359.9))} fill="none" stroke={look.rim} strokeWidth={2.6} strokeLinecap="round" opacity={0.9} />
      )}
    </>
  );
}

export type BadgeProps = {
  material?: string | null;
  level?: number | null;
  /** Rang 1–9 - seit #2756 ohne Kerben; bleibt für Aufrufer, die ihn mitgeben. */
  rank?: number | null;
  art?: string | null;
  icon?: string | null;
  earned?: boolean;
  percent?: number;
  size?: BadgeSize;
  negative?: boolean;
  /** Bewegung je Material (Glanz, Sterne, Nieten, Bögen, Prisma) - nur wo die Medaille im Mittelpunkt steht. */
  animate?: boolean;
  /** Die Medaille im Mittelpunkt der Verleihung: bewegt sich ohne Fenster-Messung und ohne einen der vier Plätze. */
  featured?: boolean;
  /** Schmuck neben einem Namen (Sammel-Verleihung): kein eigenes Label für Vorleser, der Name steht daneben. */
  decorative?: boolean;
  /** Siegel (offener geheimer Erfolg) wurde angetippt: Runen kreisen und das Fragezeichen pulsiert, solange es wach ist. */
  awake?: boolean;
  /** Neutrale Kennung der Gruppe für eigene Szenen und Wappen (Teil B, scenes.ts) - wie sceneProps im Web. */
  scene?: string | null;
  /** Jahr der Saison für das Band eines Wappens (`band_year`). */
  year?: string | number | null;
  /** Jahr der Vergabe nach Wiener Uhr. */
  awardYear?: string | null;
  title?: string;
  testID?: string;
};

// memo: in langen Listen zeichnet ein Abzeichen nur neu, wenn sich seine Angaben ändern.
export const Badge = React.memo(function Badge({ material, level, art, icon, earned = true, percent = 0, size = "md", negative = false, animate = false, featured = false, decorative = false, awake = false, scene = null, year = null, awardYear = null, title, testID }: BadgeProps) {
  const frame = useRef<View>(null);
  // IDs für Verläufe und Ausschnitt: nur Buchstaben und Ziffern (react-native-svg sucht sie per url(#…)).
  const id = `b${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const look = lookFor(material, level, { negative });
  const px = typeof size === "number" ? size : BADGE_SIZES[size] || BADGE_SIZES.md;
  const locked = !earned;
  const progress = Math.max(0, Math.min(100, Number(percent || 0)));
  const motif = resolveArt(art) || resolveArt(icon) || FALLBACK_MOTIF;
  const medal = isMedalMaterial(look.key);
  const sceneKind: SceneKind | null = locked ? null : negative ? "negative" : look.key === "hidden" ? "secret" : look.key === "legendary" ? "legendary" : null;
  const Scene = badgeSceneFor(sceneKind, scene);
  const sealed = locked && look.key === "hidden";
  // Bewegung nur, solange die Medaille im Fenster steht und einer der vier Plätze frei ist (Review #2742). Das Siegel
  // bewegt sich nur angetippt - dann ohne Fenster-Messung, es liegt ja gerade unter dem Finger.
  const wantsMotion = sealed ? Boolean(awake) : Boolean(animate) && !locked && (medal || Boolean(Scene));
  const moving = useMedalMotion(wantsMotion, { ref: frame, featured: featured || sealed });
  const motion: MedalMotionLevel = !moving ? "none" : px < 64 ? "sheen" : "full";
  const label = title || `${look.name}${locked ? ", noch nicht erreicht" : ""}`;

  const a11y = decorative
    ? { accessible: false, accessibilityElementsHidden: true, importantForAccessibility: "no-hide-descendants" as const }
    : { accessibilityRole: "image" as const, accessibilityLabel: label };
  const bleed = Scene && sceneKind === "legendary" ? BLEED : 0;
  const outer = (px * (100 + 2 * bleed)) / 100;
  const medalSvg = (
    <Svg
      viewBox={bleed ? `${-bleed} ${-bleed} ${100 + 2 * bleed} ${100 + 2 * bleed}` : "0 0 100 100"}
      width={outer}
      height={outer}
      style={bleed ? { margin: -(outer - px) / 2 } : undefined}
      {...a11y}
      testID={testID}
    >
      {Scene && scene ? (
        <Scene uid={id} sceneId={scene} size={px} motion={motion} year={year} awardYear={awardYear} />
      ) : sealed ? (
        <SealArt uid={id} motion={motion} />
      ) : medal ? (
        <MedalArt id={id} material={look.key} locked={locked} art={motif} progress={progress} motion={motion} small={px <= 56} />
      ) : (
        <ClassicArt id={id} look={look} locked={locked} motif={motif} px={px} progress={progress} />
      )}
    </Svg>
  );
  // Eine bewegte Medaille misst ihre Lage im Fenster über eine eigene Ansicht; stille Medaillen bleiben ein nacktes <Svg>.
  if (!animate || featured) return medalSvg;
  return <View ref={frame} collapsable={false} style={{ width: px, height: px }}>{medalSvg}</View>;
});
