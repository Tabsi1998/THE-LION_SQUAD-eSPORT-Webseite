import React from "react";
import { Circle, Ellipse, G, Path, Rect } from "react-native-svg";
import { MOTIFS, type MotifPart } from "./badgeArt.generated";
import { resolveArt } from "./badgeArt";

// Erfolge II (E13, #623): das Motiv einer Gruppe im 64er-Raster, aus den Daten des Webs (badgeArt.generated.ts).
// Seit Stufe 4 (#2742) mit eigener Strichstärke und Deckkraft wie Motif im Web - der Brillant graviert dicker.

function MotifParts({ parts }: { parts: MotifPart[] }) {
  return (
    <>
      {parts.map(([tag, attrs], i) => {
        if (tag === "circle") return <Circle key={i} {...attrs} />;
        if (tag === "rect") return <Rect key={i} {...attrs} />;
        if (tag === "ellipse") return <Ellipse key={i} {...attrs} />;
        return <Path key={i} {...(attrs as { d: string })} />;
      })}
    </>
  );
}

/** Ein Motiv im 64er-Raster, an (x, y) in der Größe size - Striche in der Farbe „color“. */
export function Motif({ art, x = 0, y = 0, size = 64, color, strokeWidth = 4, opacity }: { art: string; x?: number; y?: number; size?: number; color: string; strokeWidth?: number; opacity?: number }) {
  const key = resolveArt(art);
  if (!key) return null;
  return (
    <G transform={`translate(${x} ${y}) scale(${size / 64})`} color={color} fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" opacity={opacity}>
      <MotifParts parts={MOTIFS[key]} />
    </G>
  );
}
