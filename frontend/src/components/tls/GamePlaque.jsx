import { plaqueLook } from "@/lib/gamePlaque";

/**
 * Spiel-Plakette (#1317): das Kürzel des Spiels auf seiner Farbe - in Listen, Kalender, Profil, Dashboard und auf Karten
 * gleich. Größen 20, 24, 34 und 44 px, Ecken 6 px, Verlauf zu einem dunkleren Ton, feine helle Innenlinie. Für
 * Vorleseprogramme der volle Spielname; steht der Name schon daneben (`decorative`), schweigt die Plakette.
 */
export function GamePlaque({ game, size = 24, decorative = false, className = "", testId }) {
  if (!game) return null;
  const look = plaqueLook(game, size);
  const a11y = decorative ? { "aria-hidden": true } : { role: "img", "aria-label": look.name, title: look.name };
  return (
    <span
      {...a11y}
      data-testid={testId}
      data-size={look.size}
      data-ink={look.ink}
      data-color={look.color}
      className={`tls-plaque inline-flex shrink-0 select-none items-center justify-center whitespace-nowrap font-extrabold leading-none ${className}`}
      style={{
        height: look.size,
        minWidth: look.size,
        paddingInline: Math.round(look.size / 8),
        borderRadius: look.radius,
        background: `linear-gradient(135deg, ${look.color} 0%, ${look.end} 100%)`,
        color: look.inkColor,
        fontSize: look.fontSize,
        letterSpacing: "0.02em",
        boxShadow: "inset 0 0 0 1px rgba(255, 255, 255, 0.18)",
      }}
    >
      {look.label}
    </span>
  );
}

/** Plakette mit Namen in einer Pille (Profil, Filter): der Name steht als Text, die Plakette ist Schmuck. */
export function GamePlaquePill({ game, size = 20, className = "", testId }) {
  if (!game) return null;
  const look = plaqueLook(game, size);
  return (
    <span data-testid={testId} className={`inline-flex min-w-0 max-w-full items-center gap-1.5 rounded-full border border-white/10 bg-white/5 py-0.5 pl-0.5 pr-2.5 tls-type-small ${className}`}>
      <GamePlaque game={game} size={size} decorative />
      <span className="tls-wrap min-w-0">{look.name}</span>
    </span>
  );
}
