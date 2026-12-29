import { useState } from "react";
import { resolveMediaUrl } from "@/lib/api";
import { LevelAvatarFrame } from "@/components/tls/LevelAvatarFrame";
import { LazyImg } from "@/components/tls/LazyImg";

/**
 * Löwen-Rahmen unter 40 px (#2753, #2755) für Kopf, Seitenleiste und Chatliste: der Ring in Rangfarbe mit Level-Zahl
 * aus LevelAvatarFrame, darin das Profilbild oder die Initialen. Ohne bekanntes Level (`level` fehlt) bleibt es beim
 * Rang 1 - so sieht der Rahmen überall gleich aus, auch bevor der Stand geladen ist.
 * Ohne Bild steht nur der erste Buchstabe im Ring, etwas nach links oben: zwei Buchstaben in 14 px passen nicht in
 * 28 px, und unten rechts deckt die Level-Zahl ab. Kleiner als 12 px darf Schrift nicht werden (styles/type.test.js).
 */
export function LoewenRing({ avatarUrl = "", name = "", level, prestige = 0, px = 32, eager = false, className = "", testId }) {
  const [failed, setFailed] = useState(false);
  const url = avatarUrl && !failed ? resolveMediaUrl(avatarUrl) : "";
  const initial = (name || "T").slice(0, 1).toUpperCase();
  return (
    <LevelAvatarFrame size="ring" ringPx={px} level={level || 1} prestige={prestige || 0} className={className} testId={testId}>
      {url ? (
        <LazyImg src={url} widths={[160]} sizes={`${px}px`} loading={eager ? "eager" : "lazy"} alt="" className="w-full h-full object-cover" onError={() => setFailed(true)} />
      ) : (
        <span className="w-full h-full inline-flex items-center justify-center pr-[18%] pb-[18%] tls-type-small font-black text-brand" aria-hidden="true">{initial}</span>
      )}
    </LevelAvatarFrame>
  );
}
