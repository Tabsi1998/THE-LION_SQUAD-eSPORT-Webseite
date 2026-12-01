import { Link } from "react-router-dom";
import { Crown, Lock } from "lucide-react";
import { resolveMediaUrl } from "@/lib/api";
import { MascotBadge } from "@/components/tls/Logo";
import { bandBackground, teamColorHex, TEAM_COLORS } from "@/lib/teamColors";
import { initials, orderedFaces, ROLE_SHORT_LABELS } from "@/lib/teamPage";
import { GuestBadge } from "@/components/tls/league/GuestBadge";
import { BreakableName } from "@/components/tls/BreakableName";

// Wappen-Kopf der Team-Seite (#1347, Design-Idee 34): oben ein Band in der Team-Farbe als dunkler Verlauf mit
// Löwen-Anschnitt, mittig das Team-Logo, darunter Name, Kürzel, Spiel und Level in einer Zeile. Die Mitglieder stehen
// als Reihe von Gesichtern mit Rolle darunter, du mit Ecken-Klammern. Keine Krone über dem Logo, kein Riesen-Schriftzug -
// die Platz-1-Krone der Team-Rangliste bleibt als kleines goldenes Zeichen neben dem Level (Gold = Ehre).
// Band: Handy 120 px, Tablet 140 px, PC 160 px über die Containerbreite; Logo am Handy 72 px, sonst 96 px.

function faceTone(name) {
  // Fester Ton je Name (FNV-1a), damit nicht alle Gesichter ohne Bild dieselbe Farbe haben.
  let hash = 2166136261;
  for (const ch of String(name || "")) {
    hash ^= ch.charCodeAt(0);
    hash = Math.imul(hash, 16777619) >>> 0;
  }
  return TEAM_COLORS[hash % TEAM_COLORS.length].hex;
}

export function TeamCrest({ team, hex }) {
  return (
    <div
      className="w-[72px] h-[72px] md:w-24 md:h-24 shrink-0 rounded-[10px] overflow-hidden bg-[#0A0A0A] flex items-center justify-center shadow-xl shadow-black/60"
      style={{ border: `2px solid ${hex}` }}
      data-testid="team-crest"
    >
      {team.logo_url ? (
        <img src={resolveMediaUrl(team.logo_url)} alt={team.name} className="w-full h-full object-cover" />
      ) : (
        <span className="tls-type-section" style={{ color: hex }} data-testid="team-crest-placeholder">{team.tag || initials(team.name)}</span>
      )}
    </div>
  );
}

function YouCorners() {
  // Ecken-Klammern (#1316): dieselben Winkel wie überall bei „du“ (tls-you, styles/system.css) - um das runde Bild ohne
  // Fläche (tls-you--plain), 5 px außerhalb.
  return <span aria-hidden="true" className="tls-you tls-you--plain pointer-events-none absolute inset-0" data-testid="team-face-you" />;
}

export function TeamFaces({ team, userId }) {
  const faces = orderedFaces(team);
  if (!faces.length) return null;
  return (
    <div className="w-full tls-swipe pb-0" data-testid="team-faces">
      <ul className="flex gap-3 sm:gap-4 w-max mx-auto px-2 py-2">
        {faces.map((face) => {
          const name = face.display_name || face.username || "Spieler";
          const mine = Boolean(userId && face.id === userId);
          return (
            <li key={face.id} className="tls-face shrink-0 text-center" data-testid={`team-face-${face.id}`}>
              <Link to={face.username ? `/u/${encodeURIComponent(face.username)}` : "#"} className="group flex w-full flex-col items-center gap-1.5" aria-label={`${name}, ${face.roleLabel}${mine ? " (du)" : ""}`}>
                <span className="relative inline-flex">
                  <span className="w-14 h-14 rounded-full overflow-hidden flex items-center justify-center tls-type-small font-black text-white ring-1 ring-white/15 group-hover:ring-[#29B6E8]/60 transition" style={face.avatar_url ? undefined : { backgroundColor: faceTone(name) }}>
                    {face.avatar_url ? <img src={resolveMediaUrl(face.avatar_url)} alt="" loading="lazy" className="w-full h-full object-cover" /> : initials(name)}
                  </span>
                  {mine ? <YouCorners /> : null}
                </span>
                {/* Name und Rolle stehen ganz da (#1314) und bleiben in ihrer Spalte (.tls-face, index.css) - vorher liefen
                    lange Namen und „Teamleitung“ in die Nachbarn. Ein langer Name kommt eine Stufe kleiner (12 px wie im
                    Turnierbaum) und trennt ein langes Wort mit Trennstrich; die Rolle steht in einer Zeile, in einer
                    schmalen Spalte als „Leitung“. */}
                <span className={`block w-full tls-wrap ${name.length > 12 ? "text-[length:var(--tls-type-label-size)] leading-tight" : "tls-type-small"} font-bold text-white/85`}><BreakableName>{name}</BreakableName></span>
                <span className={`tls-face__role block tls-type-label ${face.role === "player" ? "text-white/45" : "text-white/75"}`} title={face.roleLabel} data-testid={`team-face-role-${face.id}`}>
                  {ROLE_SHORT_LABELS[face.role] ? (
                    <>
                      <span className="tls-face__role-long">{face.roleLabel}</span>
                      <span className="tls-face__role-short">{ROLE_SHORT_LABELS[face.role]}</span>
                    </>
                  ) : face.roleLabel}
                </span>
                {mine ? <span className="tls-you-tag" data-testid={`team-face-you-tag-${face.id}`}>Du</span> : null}
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function TeamHeader({ team, header, levelInfo, userId, actions = null, children = null }) {
  const hex = header?.color_hex || teamColorHex(team.color);
  const game = header?.game;
  return (
    <section className="border-b border-white/10 pb-6" data-testid="team-header" data-color={header?.color || team.color || "cyan"}>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-6">
        <Link to="/teams" className="tls-type-label text-[#29B6E8] hover:text-white">← Teams</Link>
        {/* Mit eigenem Banner hat das Band dasselbe Format wie der Zuschnitt beim Hochladen (3:1), sonst schneidet object-cover
            oben und unten weg. Ohne Banner bleibt der flache Farbstreifen. */}
        <div className={`relative mt-3 ${team.banner_url ? "aspect-[3/1] w-full" : "h-[120px] md:h-[140px] lg:h-[160px]"} rounded-sm overflow-hidden border border-white/10`} style={{ background: bandBackground(hex) }} data-testid="team-band" data-banner={team.banner_url ? "true" : undefined}>
          {/* Eigenes Banner (#2328) statt Farbverlauf; unten leicht abgedunkelt, damit Wappen und Name lesbar bleiben. */}
          {team.banner_url ? (
            <>
              <img src={resolveMediaUrl(team.banner_url)} alt="" decoding="async" className="absolute inset-0 w-full h-full object-cover" data-testid="team-band-banner" />
              <span aria-hidden="true" className="absolute inset-0 bg-gradient-to-t from-black/45 via-transparent to-transparent pointer-events-none" />
            </>
          ) : (
            <MascotBadge className="absolute -right-8 top-1/2 -translate-y-1/2 h-[190%] w-auto opacity-[0.14] pointer-events-none select-none" />
          )}
        </div>
        <div className="relative -mt-9 md:-mt-12 flex flex-col items-center text-center">
          <TeamCrest team={team} hex={hex} />
          <h1 className="mt-3 tls-type-title leading-tight break-words max-w-full" data-testid="team-name">{team.name}</h1>
          <div className="mt-2 flex flex-wrap items-center justify-center gap-x-2 gap-y-1 tls-type-small text-white/65" data-testid="team-header-line">
            {team.tag ? <span className="font-bold tracking-wider">{team.tag}</span> : null}
            {/* Gastteam (#1665): von der Liga-Leitung bestätigt, nie aus der Mitgliedschaft. */}
            {team.guest_badge ? <GuestBadge badge={team.guest_badge} testId="team-guest-badge" /> : null}
            {team.is_public === false ? (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-sm border border-white/15 bg-white/[0.06] tls-type-small font-bold text-white/85" data-testid="team-private-chip">
                <Lock className="w-3 h-3" aria-hidden="true" /> Privat
              </span>
            ) : null}
            {game ? (
              <>
                <span aria-hidden="true">·</span>
                <span className="px-2 py-0.5 rounded-sm border border-white/15 bg-white/[0.06] tls-type-small font-bold text-white/85" data-testid="team-game-plaque">{game.name || game.short_name}</span>
              </>
            ) : null}
            {levelInfo ? (
              <>
                <span aria-hidden="true">·</span>
                <span className="inline-flex items-center gap-1" data-testid="team-header-level">
                  Level {levelInfo.level}
                  {levelInfo.crown === "gold" ? <Crown className="w-3.5 h-3.5 text-honor" aria-label="Punktebestes Team" data-testid="team-header-crown" /> : null}
                </span>
              </>
            ) : null}
          </div>
          {team.description ? <p className="mt-3 tls-type-body text-white/70 max-w-2xl">{team.description}</p> : null}
          {actions ? <div className="mt-4 flex flex-wrap justify-center gap-2" data-testid="team-header-actions">{actions}</div> : null}
          <div className="mt-5 w-full">
            <TeamFaces team={team} userId={userId} />
          </div>
          {children}
        </div>
      </div>
    </section>
  );
}

export default TeamHeader;
