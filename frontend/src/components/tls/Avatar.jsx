import { Crown } from "lucide-react";
import { SizedImage } from "@/components/tls/SizedImage";
import { avatarInitials, avatarTone } from "@/lib/avatarPlaceholder";
import "./avatar.css";

/**
 * Profilbild oder Platzhalter, überall gleich (#1319): Foto, wenn `src` da ist (über SizedImage in passender Größe);
 * sonst zwei Buchstaben in Outfit 800 auf einem dunklen Verlauf in der Farbe des Kontos (`id`, ohne Konto aus `name`).
 * Rund, `size` 24, 32, 40, 48 oder 96 px; `fill` füllt die Fläche um sich (etwa das Foto im Level-Rahmen), die Schrift
 * wächst mit - `size` sagt dann, wie breit das Foto ungefähr gezeigt wird. `member` legt die kleine goldene Krone
 * unten rechts an - nur, wo die Mitgliedschaft schon sichtbar ist (wie im Vereinsverzeichnis und in der Spielerliste).
 * Fotos laden erst beim Hinscrollen; `priority` (oben im Bild, etwa das große Profilbild) oder `loading="eager"` (Chat-Kopf)
 * laden sofort.
 */
export function Avatar({ src, name, id, size = 40, fill = false, member = false, alt = "", className = "", testId, priority = false, loading }) {
  const tone = avatarTone({ id, name });
  const letters = avatarInitials(name);
  const fallback = (
    <span
      className="tls-avatar__letters"
      data-testid={testId ? `${testId}-initials` : "avatar-initials"}
      data-tone={tone.key}
      style={{ "--tls-avatar-ink": tone.ink, "--tls-avatar-from": tone.from, "--tls-avatar-to": tone.to }}
      aria-hidden={alt ? undefined : "true"}
      role={alt ? "img" : undefined}
      aria-label={alt || undefined}
    >
      {letters}
    </span>
  );
  return (
    <span
      className={`tls-avatar ${fill ? "tls-avatar--fill" : ""} ${className}`.trim()}
      style={fill ? undefined : { "--tls-avatar-size": `${size}px` }}
      data-testid={testId}
      data-member={member ? "1" : undefined}
    >
      {fill
        ? <SizedImage src={src} sizes={`${size}px`} alt={alt} priority={priority} loading={loading} className="tls-avatar__photo" fallback={fallback} />
        : <SizedImage src={src} size={size} round alt={alt} priority={priority} loading={loading} className="tls-avatar__photo" fallback={fallback} />}
      {member && (
        <span className="tls-avatar__crown" title="Vereinsmitglied" data-testid={testId ? `${testId}-crown` : "avatar-crown-member"}>
          <Crown aria-hidden="true" />
          <span className="sr-only">Vereinsmitglied</span>
        </span>
      )}
    </span>
  );
}
