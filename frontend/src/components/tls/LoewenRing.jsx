import { useState } from "react";
import { resolveMediaUrl } from "@/lib/api";
import { LevelAvatarFrame } from "@/components/tls/LevelAvatarFrame";
import { LazyImg } from "@/components/tls/LazyImg";
import { RING_LIMIT } from "@/lib/loewenRang";

/**
 * Löwen-Rahmen unter 40 px (#2753, #2755) für Kopf, Seitenleiste und Chatliste: der Ring in Rangfarbe mit Level-Zahl
 * aus LevelAvatarFrame, darin das Profilbild oder der Anfangsbuchstabe des Namens.
 * Ohne bekanntes Level (`level` fehlt, etwa vor dem ersten /auth/me oder bei einem privaten Profil) steht ein neutraler
 * Ring ohne Zahl da - kein erfundenes „Level 1“.
 * Ohne Bild steht nur der erste Buchstabe im Ring, mit Level etwas nach links oben: zwei Buchstaben in 14 px passen
 * nicht in 28 px, und unten rechts deckt die Level-Zahl ab. Kleiner als 12 px darf Schrift nicht werden (styles/type.test.js).
 */
export function LoewenRing({ avatarUrl = "", name = "", level, prestige = 0, px = 32, eager = false, className = "", testId }) {
  const [failed, setFailed] = useState(false);
  const url = avatarUrl && !failed ? resolveMediaUrl(avatarUrl) : "";
  const initial = (name || "T").slice(0, 1).toUpperCase();
  const known = Number(level) >= 1;
  const inner = url ? (
    <LazyImg src={url} widths={[160]} sizes={`${px}px`} loading={eager ? "eager" : "lazy"} alt="" className="w-full h-full object-cover" onError={() => setFailed(true)} />
  ) : (
    <span className={`w-full h-full inline-flex items-center justify-center ${known ? "pr-[18%] pb-[18%]" : ""} tls-type-small font-black text-brand`} aria-hidden="true">{initial}</span>
  );
  if (!known) {
    const side = Math.max(12, Math.min(RING_LIMIT - 1, Math.round(Number(px) || 32)));
    return (
      <span className={`tls-lvr ${className}`.trim()} style={{ "--lvr-s": `${side}px`, "--lvr-rc": "rgba(255, 255, 255, 0.15)" }} data-level="" data-testid={testId} aria-hidden="true">
        <span className="tls-lvr-photo">{inner}</span>
      </span>
    );
  }
  return (
    <LevelAvatarFrame size="ring" ringPx={px} level={level} prestige={prestige || 0} className={className} testId={testId}>
      {inner}
    </LevelAvatarFrame>
  );
}
