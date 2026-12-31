import { Link } from "react-router-dom";
import { PhaseBadge } from "./PhaseBadge";
import { ArrowRight, Calendar, Users, Trophy } from "lucide-react";
import { getRegistrationState } from "@/lib/datetime";
import { formatTournamentDisplay } from "@/lib/tournamentLabels";
import { statusKind } from "@/lib/statusKinds";
import { LazyImg } from "@/components/tls/LazyImg";
import { When } from "@/components/tls/When";
import { CrossplayChip, PlatformNames } from "@/components/tls/Crossplay";
import { platformLine, platformsOf } from "@/lib/platforms";
import { titleParts } from "@/lib/tournamentTitle";
import { shownSeats } from "@/lib/seats";

// Nach dem Ende sagt die Plakette oben, wie es ausging - „Anmeldung geschlossen“ wäre dort nur Lärm (#833).
const FINISHED = new Set(["completed", "results_published", "archived", "cancelled"]);

/** Was der Fuß der Karte anbietet (#833): ein Knopf - mitmachen, Ergebnisse oder ansehen. */
export function cardAction(tournament, registration) {
  if (registration.canRegister) return "Mitmachen";
  if (["completed", "results_published", "archived"].includes(tournament?.status)) return "Ergebnisse";
  return "Ansehen";
}

// Arten, deren Schild schon sagt, dass die Anmeldung vorbei ist (Check-in, läuft, wartet, vorbei, abgesagt).
const PAST_REGISTRATION = new Set(["checkin", "live", "waiting", "done", "cancelled"]);

/**
 * Die ruhige Zeile zur Anmeldung unter dem Titel (#1306): nur, was das Zustands-Schild oben nicht schon sagt - kein
 * zweites „ANMELDUNG OFFEN“ unter „Anmeldung offen“, keine geschlossene Anmeldung unter „Check-in offen“. Eine Frist
 * bleibt als Satz („Anmeldung bis …“), ebenso „öffnet am …“ oder „nur mit Einladung“. Sonst null.
 */
export function registrationLine(registration, chipKind) {
  if (!registration?.label) return null;
  if (registration.state === "open") {
    if (registration.label.includes(" offen bis ")) return registration.label.replace(" offen bis ", " bis ");
    return chipKind === "registration" ? null : registration.label;
  }
  if (registration.state === "closed" && PAST_REGISTRATION.has(chipKind)) return null;
  return registration.label;
}

/** Spiel-Kürzel und Plattform - der Trennpunkt nur, wenn es beides gibt (#833). Mehrere Plattformen kurz: „PC · PS5“ (#2679). */
export function gameLine(tournament) {
  const platform = platformLine(platformsOf(tournament));
  return [tournament?.game?.short_name, platform].map((part) => String(part || "").trim()).filter(Boolean);
}

export function TournamentCard({ tournament, index = 0 }) {
  const t = tournament;
  const registration = getRegistrationState(t, "Anmeldung");
  const finished = FINISHED.has(t.status);
  const regLine = finished ? null : registrationLine(registration, statusKind(t.public_phase?.state || t.status).kind);
  // Liga-Staffel (docs/LIGA.md): die Karte sagt „Liga · Staffel A“ statt des Formats.
  const formatLabel = t.league_label || formatTournamentDisplay(t);
  const line = gameLine(t);
  const platforms = platformsOf(t);
  const platformText = platformLine(platforms);
  const heading = titleParts(t, { gameShown: Boolean(t.game?.short_name) });
  const bg = t.banner_url || t.game?.cover_url ||
    "https://images.unsplash.com/photo-1542751371-adc38448a05e?w=1200";

  return (
    <Link
      to={`/tournaments/${t.slug || t.id}`}
      data-testid={`tournament-card-${t.slug}`}
      // Seitenübergang (#1678): die Karte wächst in den Turnierkopf (TournamentDetailPage, gleicher Schlüssel).
      data-vt-morph={`tournament-${t.slug || t.id}`}
      data-live={t.public_phase?.state === "live" ? "1" : undefined}
      className={`tls-card tls-reveal-item group relative block overflow-hidden rounded-sm border border-white/10 bg-[#18181B] ${t.public_phase?.state === "live" ? "tls-live-frame" : ""}`}
    >
      <div className="aspect-[16/9] relative overflow-hidden">
        <LazyImg
          src={bg}
          priority={index < 2}
          sizes="(min-width: 1024px) 33vw, (min-width: 768px) 50vw, 100vw"
          alt={t.title}
          className="absolute inset-0 w-full h-full object-cover opacity-90 group-hover:opacity-100 tls-card__media"
        />
        {/* Die Grafik bleibt sichtbar (#833): oben ein Schleier für die Plaketten, unten der Übergang in die Karte. */}
        <div className="absolute inset-x-0 top-0 h-16 bg-gradient-to-b from-black/60 to-transparent" />
        <div className="absolute inset-x-0 bottom-0 h-1/4 bg-gradient-to-t from-[#18181B]/90 to-transparent" />
        <div className="absolute top-3 inset-x-3 flex flex-col items-start gap-1.5 sm:flex-row sm:items-start sm:justify-between">
          {/* Zustands-Schild (#1306): bricht nie um; auf der Grafik mit dunkler Unterlage, der Countdown daneben. */}
          <PhaseBadge phase={t.public_phase} status={t.status} onMedia className="sm:max-w-[68%]" />
          {formatLabel && formatLabel !== "—" ? (
            <span className="max-w-full sm:max-w-[48%] tls-type-label text-brand bg-black/55 border border-brand/40 px-2 py-1 rounded-sm leading-tight break-words" data-testid="tournament-card-format">
              {formatLabel}
            </span>
          ) : null}
        </div>
      </div>
      <div className="p-4 md:p-5">
        {line.length ? (
          <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 mb-2" data-testid="tournament-card-game">
            {t.game?.short_name && (
              <span className="tls-type-small font-bold text-brand">
                {t.game.short_name}
              </span>
            )}
            {t.game?.short_name && platformText ? <span className="text-quiet tls-type-small" aria-hidden="true">·</span> : null}
            {platformText && <PlatformNames platforms={platforms} className="text-quiet tls-type-small" testId="tournament-card-platform" />}
            {/* Crossplay (#2679): mehr als eine Plattform - ruhiges Schild, nie Cyan. */}
            <CrossplayChip platforms={platforms} testId="tournament-card-crossplay" />
          </div>
        ) : null}
        {/* Zweiteiliger Titel (#1314, #1328): Event und Tag klein oben, darunter der Name - ganz, ohne „…“. Das Spiel
            steht schon als Kürzel darüber und fällt im Titel weg; ohne Kürzel bleibt es im Namen. */}
        <h3 className="tls-card__title text-white" data-testid="tournament-card-title">
          {heading.kicker ? <span className="block mb-1 tls-type-label text-white/60 tls-wrap" data-testid="tournament-card-kicker">{heading.kicker}</span> : null}
          {/* Leerzeichen zwischen den Teilen: vorgelesen „… Samstag Kleines Turnier“ statt „SamstagKleines“. */}
          {heading.kicker ? " " : null}
          <span className="block tls-type-card tls-wrap tls-wrap--title">{heading.name}</span>
        </h3>
        <div className="mt-3 flex flex-wrap items-center gap-3 tls-type-small text-white/60">
          {t.start_date && (
            <span className="inline-flex items-center gap-1">
              <Calendar className="w-3.5 h-3.5" />
              <When value={t.start_date} />
            </span>
          )}
          <span className="inline-flex items-center gap-1">
            <Users className="w-3.5 h-3.5" />
            {shownSeats(t.participant_count, t.max_participants)}/{t.max_participants}
          </span>
          {t.prize_pool && (
            <span className="inline-flex items-center gap-1 text-honor">
              <Trophy className="w-3.5 h-3.5" />
              Preise
            </span>
          )}
        </div>
        {regLine ? (
          <div className="mt-3 tls-type-small text-muted-text" data-testid="tournament-card-registration">
            {regLine}
          </div>
        ) : null}
        {/* Ein Knopf statt „Turnierdetails … Ansehen“ (#833). */}
        <div className="mt-4 flex items-center justify-end gap-3 border-t border-white/10 pt-3">
          <span className="inline-flex items-center gap-1.5 tls-type-label text-brand" data-testid="tournament-card-action">
            {cardAction(t, registration)} <ArrowRight className="tls-card__arrow w-3 h-3" />
          </span>
        </div>
      </div>
    </Link>
  );
}
