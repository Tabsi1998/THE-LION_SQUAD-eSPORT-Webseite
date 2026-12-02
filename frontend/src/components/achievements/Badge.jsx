import { useId, useRef } from "react";
import { Motif, hasMotif } from "./badgeArt";
import { isMedalMaterial, lookFor, rankNotches } from "./materials";
import { MedalArt } from "./Medal";
import { useScene } from "./scenes";
import { LegendMedal, PlaqueMedal, SealMedal, SecretMedal } from "./scenes/SceneArt";
import { useInView } from "./useInView";
import { AchievementIcon } from "@/components/tls/AchievementIcon";
import { useReducedMotion } from "@/hooks/useLiveChanges";
import "./badge.css";

// Erfolge II (E8, #618): das Abzeichen. Ein rundes Emblem in einem der neun Materialien, das Motiv der
// Gruppe als Relief in der Fläche, der Rand ohne Kerben (Rang nur im Namen), Legendär mit Löwenkopf im Rand,
// Geheim violett mit Schleier (das Fragezeichen nur in der Zeremonie). Nicht erreichte Stufen: Silhouette mit Fortschrittsring.
// Seit „Erfolge neu, Stufe 1“ (#2739) sind Holz bis Diamant Medaillen mit eigenen Details je Material (Medal.jsx), der
// Diamant ein Brillant ohne runden Rahmen. Seit Stufe 3 (#2741) hat jeder geheime Erfolg seine Szene und jeder legendäre sein
// Wappen (scenes/), ein ungefundener geheimer zeigt das Siegel; ohne Eintrag im Register bleiben die Ebenen unten (ClassicArt).
// Alles SVG und CSS, kein WebGL; Bewegung nur bei „animate“, nur solange das Abzeichen zu sehen ist und nie bei
// reduzierter Bewegung.

const SIZES = { xs: 24, sm: 32, md: 40, lg: 56, xl: 96, hero: 160 };

function polar(cx, cy, r, deg) {
  const rad = ((deg - 90) * Math.PI) / 180;
  return [cx + r * Math.cos(rad), cy + r * Math.sin(rad)];
}

function arcPath(cx, cy, r, from, to) {
  const [sx, sy] = polar(cx, cy, r, from);
  const [ex, ey] = polar(cx, cy, r, to);
  const large = to - from > 180 ? 1 : 0;
  return `M ${sx.toFixed(2)} ${sy.toFixed(2)} A ${r} ${r} 0 ${large} 1 ${ex.toFixed(2)} ${ey.toFixed(2)}`;
}

// Löwenkopf im Rand (Legendär): eine kleine Prägung oben, aus Bögen - kein Bild, keine Schrift.
function LionCrest({ color, accent }) {
  return (
    <g data-lion-crest transform="translate(50 9.5) scale(0.62)">
      <path d="M-11 -2 C-13 -9 -8 -12 -4 -9 C-2 -12 2 -12 4 -9 C8 -12 13 -9 11 -2 C13 3 10 8 6 9 L-6 9 C-10 8 -13 3 -11 -2 Z" fill={color} />
      <path d="M-6 -3 C-4 -5 -1 -5 0 -3 C1 -5 4 -5 6 -3" stroke={accent} strokeWidth="1.6" fill="none" strokeLinecap="round" />
      <path d="M-4 3 L0 6 L4 3" stroke={accent} strokeWidth="1.4" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="-3.2" cy="-0.5" r="1.1" fill={accent} />
      <circle cx="3.2" cy="-0.5" r="1.1" fill={accent} />
    </g>
  );
}

// Geheim: der Schleier in der Fläche. Holz bis Diamant zeichnen ihre Oberflächen seit #2739 in Medal.jsx.
function Texture({ kind, id, look }) {
  if (kind === "veil") {
    return (
      <g data-texture="veil" clipPath={`url(#${id}-disc)`} fill={look.dark} opacity="0.55">
        <path d="M0 62 C 20 50, 40 74, 60 60 S 90 52, 100 64 L100 100 L0 100 Z" />
      </g>
    );
  }
  return null;
}

export function Badge({
  material,
  level,
  rank,
  art,
  icon,
  earned = true,
  percent = 0,
  size = "md",
  animate = false,
  special = false,
  negative = false,
  title,
  className = "",
  testId,
  scene,
  year,
  awardYear,
}) {
  // React-IDs tragen Doppelpunkte oder Guillemets - in url(#…) nur Buchstaben, Ziffern, Strich.
  const id = `b${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const ref = useRef(null);
  const look = lookFor(material, level, { special, negative });
  const px = typeof size === "number" ? size : SIZES[size] || SIZES.md;
  const notches = rankNotches(rank, look.key);
  const locked = !earned;
  const progress = Math.max(0, Math.min(100, Number(percent || 0)));
  // Erst das Motiv der Gruppe (art), dann ein Verwandter des Symbols (icon), zuletzt das Lucide-Symbol selbst.
  const motifKey = hasMotif(art) ? art : icon;
  // Stufe 3 (#2741): geheim gefunden → eigene Szene, legendär → eigenes Wappen (nur über die neutrale Kennung scene_id),
  // geheim noch nicht gefunden → das Siegel. Ohne Szene im Register bleibt das alte Abzeichen (ClassicArt).
  // Teil B: Negativ und Fun (`negative`) sind Blechplaketten mit eigener Szene - ihre Stufen tragen noch ihr altes Material
  // (Bronze, alte Vergaben Geheim). Eine Plakette gibt es nur erreicht, nie als Silhouette. Geladen wird ein Baustein nur,
  // wenn diese Medaille ihn zeigt - eine Gold-Stufe einer legendären Gruppe lädt das Wappen nicht.
  const sceneKind = locked ? null : negative ? "negative" : look.key === "hidden" ? "secret" : look.key === "legendary" ? "legendary" : null;
  const sceneEntry = useScene(sceneKind ? scene : null, sceneKind);
  const plaque = sceneEntry?.kind === "negative";
  const medal = isMedalMaterial(look.key) && !plaque;
  const sealed = locked && look.key === "hidden";
  // Bewegung nur, solange man die Medaille sieht, und nie bei „Bewegung reduzieren“ (#2739).
  const reduced = useReducedMotion();
  // Das Siegel bewegt sich erst beim Überfahren oder Antippen (scenes.css, .tls-badge--seal).
  const wantsMotion = animate && !locked && !reduced;
  const moving = useInView(ref, wantsMotion);
  const classes = [
    "tls-badge",
    `tls-badge--${look.key}`,
    medal ? "tls-badge--medal" : "",
    sceneEntry || sealed ? "tls-badge--scene" : "",
    sealed ? "tls-badge--seal" : "",
    plaque ? "tls-badge--plaque" : "",
    // Unter 64 px bewegt sich nur der Glanz (Review #2739) - viele kleine Medaillen auf einer Seite bleiben flüssig.
    (medal || sceneEntry || sealed) && px < 64 ? "tls-badge--small" : "",
    locked ? "tls-badge--locked" : "tls-badge--earned",
    moving ? "tls-badge--animate" : "",
    className,
  ].filter(Boolean).join(" ");

  return (
    <svg
      ref={ref}
      viewBox="0 0 100 100"
      width={px}
      height={px}
      className={classes}
      role="img"
      aria-label={title || (plaque ? "Plakette" : "") || `${look.name}${notches ? ` ${["", "I", "II", "III", "IV", "V", "VI", "VII"][notches]}` : ""}`}
      data-testid={testId}
      data-material={look.key}
      data-rank={(!plaque && notches) || undefined}
      data-locked={locked ? "true" : undefined}
      data-shape={medal && look.key === "diamond" ? "gem" : medal ? "coin" : sealed ? "seal" : plaque ? "plaque" : sceneEntry ? sceneEntry.kind : undefined}
      data-scene={sceneEntry?.id}
      style={{ "--badge-rim": look.rim, "--badge-glow": look.glow, "--badge-light": look.light }}
    >
      {plaque
        ? <PlaqueMedal uid={id} scene={sceneEntry} />
        : medal
        ? <MedalArt id={id} material={look.key} locked={locked} art={motifKey} icon={icon || art} progress={progress} small={px <= 56} />
        : sealed
          ? <SealMedal uid={id} />
          : sceneEntry?.kind === "secret"
            ? <SecretMedal uid={id} scene={sceneEntry} />
            : sceneEntry
              ? <LegendMedal uid={id} crest={sceneEntry} year={year} awardYear={awardYear} />
              : <ClassicArt id={id} look={look} locked={locked} motifKey={motifKey} icon={icon} art={art} progress={progress} />}
    </svg>
  );
}

// Legendär und Geheim (E8, #618) - bleiben bis „Erfolge neu, Stufe 3“ (#2739) so, wie sie sind.
function ClassicArt({ id, look, locked, motifKey, icon, art, progress }) {
  const inkColor = locked ? "rgba(255,255,255,0.28)" : look.ink;
  return (
    <>
      <defs>
        <radialGradient id={`${id}-disc-fill`} cx="38%" cy="32%" r="75%">
          <stop offset="0%" stopColor={locked ? "#2A2A2E" : look.light} stopOpacity={locked ? 1 : 0.95} />
          <stop offset="45%" stopColor={locked ? "#1B1B1F" : look.base} />
          <stop offset="100%" stopColor={locked ? "#0F0F12" : look.dark} />
        </radialGradient>
        <linearGradient id={`${id}-rim`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor={locked ? "#3A3A40" : look.light} />
          <stop offset="50%" stopColor={locked ? "#26262B" : look.rim} />
          <stop offset="100%" stopColor={locked ? "#141417" : look.dark} />
        </linearGradient>
        <clipPath id={`${id}-disc`}><circle cx="50" cy="50" r="38" /></clipPath>
        <filter id={`${id}-relief`} x="-20%" y="-20%" width="140%" height="140%">
          <feOffset in="SourceAlpha" dx="0.9" dy="1.1" result="down" />
          <feFlood floodColor={look.dark} floodOpacity={locked ? 0.4 : 0.85} result="dark" />
          <feComposite in="dark" in2="down" operator="in" result="shadow" />
          <feOffset in="SourceAlpha" dx="-0.7" dy="-0.8" result="up" />
          <feFlood floodColor="#ffffff" floodOpacity={locked ? 0.05 : 0.45} result="lightc" />
          <feComposite in="lightc" in2="up" operator="in" result="highlight" />
          <feMerge>
            <feMergeNode in="shadow" />
            <feMergeNode in="highlight" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      {/* Schein hinter dem Abzeichen (nur erreicht) */}
      {!locked && <circle className="tls-badge__glow" cx="50" cy="50" r="46" fill={look.glow} opacity="0.12" />}

      {/* Rand */}
      <circle cx="50" cy="50" r="46" fill={`url(#${id}-rim)`} />
      <circle cx="50" cy="50" r="46" fill="none" stroke={locked ? "rgba(255,255,255,0.12)" : look.dark} strokeWidth="1" />
      {locked && <circle cx="50" cy="50" r="43" fill="none" stroke="rgba(255,255,255,0.14)" strokeWidth="1" strokeDasharray="3 3" />}

      {/* Fläche */}
      <circle cx="50" cy="50" r="38" fill={`url(#${id}-disc-fill)`} />
      {!locked && <Texture kind={look.texture} id={id} look={look} />}
      {!locked && <circle cx="50" cy="50" r="38" fill="none" stroke={look.light} strokeOpacity="0.35" strokeWidth="1" />}
      {!locked && <circle cx="50" cy="50" r="35" fill="none" stroke={look.dark} strokeOpacity="0.5" strokeWidth="0.8" />}

      {/* Motiv als Relief */}
      <g className="tls-badge__motif" filter={locked ? undefined : `url(#${id}-relief)`} color={inkColor}>
        {hasMotif(motifKey)
          ? <Motif art={motifKey} x={26} y={26} size={48} />
          : <foreignObject x="30" y="30" width="40" height="40"><AchievementIcon name={icon || art} fallback="trophy" style={{ width: 40, height: 40, color: inkColor }} /></foreignObject>}
      </g>

      {/* Bewegte Flammen bei Legendär (CSS steuert die Bewegung) */}
      {!locked && look.motion === "flame" && (
        <g className="tls-badge__flames" fill={look.accent || look.light} opacity="0.85">
          <path d="M18 74 c-2 -6 1 -9 3 -12 c0 4 3 5 3 9 c2 -3 1 -6 1 -8 c4 4 4 10 -1 13 c-3 2 -5 1 -6 -2z" />
          <path d="M79 72 c-2 -6 1 -9 3 -12 c0 4 3 5 3 9 c2 -3 1 -6 1 -8 c4 4 4 10 -1 13 c-3 2 -5 1 -6 -2z" />
        </g>
      )}
      {/* Geheim: ein gefundener Erfolg trägt nie ein Fragezeichen - weder in Listen noch im Erfolg der Woche, sonst sah er
          aus, als wäre er noch verborgen. In der Verleihung kommt er aus dem Rauch (ceremony/stages.jsx). */}

      {/* Wappen */}
      {!locked && look.key === "legendary" && <LionCrest color={look.dark} accent={look.accent || look.light} />}

      {/* Fortschrittsring auf der Silhouette */}
      {locked && progress > 0 && (
        <path data-progress={progress} d={arcPath(50, 50, 43, 0, Math.max(2, (progress / 100) * 359.9))} fill="none" stroke="var(--badge-rim)" strokeWidth="2.6" strokeLinecap="round" opacity="0.9" />
      )}
    </>
  );
}

export { SIZES as BADGE_SIZES };
