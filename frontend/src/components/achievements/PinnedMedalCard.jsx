import { useRef } from "react";
import { Badge } from "./Badge";
import { sceneProps } from "./scenes/band";
import { MATERIAL_LOOKS, MEDAL_TONES, medalTextColor } from "./materials";
import { MedalTap } from "./MedalTap";
import { stageLabel } from "./stage";
import { tapMaterial } from "./tap";
import { useInView } from "./useInView";
import { fullDay } from "@/components/tls/AchievementGroups";
import { useReducedMotion } from "@/hooks/useLiveChanges";
import "./pinned-medal.css";

// Angeheftete Erfolge wie in der abgenommenen Demo (#2763): Medaille (antippbar), Stufe („Gold“, ohne Zahl), Name und Datum.
// Legendär hebt sich ab: eigener Rahmen mit umlaufendem Lichtpunkt, Glut von unten, ein paar Funken, der Name im
// Flammen-Verlauf und eine größere Medaille - ohne Schriftzug „Legendär“ (weder auf der Medaille noch als Chip), ohne
// Strahlen und ohne Kerben. Geheim trägt sein Violett. Alle Farben kommen aus materials.js; Rahmen, Glut und Funken
// bewegen sich nur, solange die Karte zu sehen ist, und nie bei „Bewegung reduzieren“.
// Öffentliches Profil („Lieblingserfolge“) und eigenes Panel „Angeheftet“ nutzen dieselbe Karte; das Panel gibt Griff
// (`leading`), Lösen (`trailing`) und die Sperre beim Ziehen (`suppress`) mit.

const EMBERS = [
  { x: "8%", d: "0s" }, { x: "22%", d: "1.4s" }, { x: "37%", d: "0.6s" },
  { x: "55%", d: "2.1s" }, { x: "71%", d: "0.9s" }, { x: "88%", d: "1.8s" },
];

function cardStyle(material) {
  const look = MATERIAL_LOOKS[material] || MATERIAL_LOOKS.gold;
  const tone = MEDAL_TONES[material] || {};
  const flame = tone.flame || [];
  const ring = tone.ring || {};
  return {
    ...(flame.length ? { "--pin-flame-1": flame[0], "--pin-flame-2": flame[1], "--pin-flame-3": flame[2] } : {}),
    ...(ring.base ? { "--pin-ring": ring.base, "--pin-ring-hot": ring.hot, "--pin-ring-spark": ring.spark } : {}),
    "--pin-acc": MEDAL_TONES[material]?.base || look.rim,
    "--pin-rim": look.rim,
    "--pin-light": look.light,
    "--pin-dark": look.dark,
    "--pin-ink": look.ink,
    "--pin-accent": look.accent || look.light,
  };
}

export function PinnedMedalCard({ award, testId, leading = null, trailing = null, suppress = null, className = "" }) {
  const ref = useRef(null);
  const reduced = useReducedMotion();
  const material = tapMaterial(award);
  const legendary = material === "legendary";
  const live = useInView(ref, legendary && !reduced);
  const stage = stageLabel(award);
  const classes = ["tls-pinned", `tls-pinned--${material}`, legendary ? "tls-pinned--legendary" : "", live ? "is-live" : "", className].filter(Boolean).join(" ");
  return (
    <div ref={ref} className={classes} style={cardStyle(material)} data-testid={testId} data-material={material}>
      <div className="tls-pinned__inner">
        {legendary && (
          <span className="tls-pinned__fire" aria-hidden="true" data-testid={testId ? `${testId}-fire` : undefined}>
            {EMBERS.map((ember) => <i key={ember.x} style={{ left: ember.x, animationDelay: ember.d }} />)}
          </span>
        )}
        {leading}
        <MedalTap award={award} suppress={suppress} testId={testId ? `${testId}-medal` : undefined} className="tls-pinned__medal">
          <Badge material={award.material} level={award.level} rank={award.rank} art={award.art} icon={award.icon || award.group_icon} size={legendary ? 80 : 56} animate title={award.name} {...sceneProps(award)} />
        </MedalTap>
        <div className="tls-pinned__text min-w-0 flex-1">
          {/* Legendär trägt keinen Schriftzug (Fabian, 02.12.2026) - Rahmen, Glut und der Name in Flammen sagen es. */}
          {!legendary && <span className="tls-pinned__stage tls-type-label" style={{ color: medalTextColor(material) }} data-testid={testId ? `${testId}-stage` : undefined}>{stage}</span>}
          {legendary
            ? <div className="tls-pinned__name--legendary tls-type-card font-semibold">{award.name}</div>
            : <div className="font-semibold tls-wrap tls-type-small">{award.name}</div>}
          {award.earned_at && <div className="tls-type-label text-quiet tabular-nums" data-testid={testId ? `${testId}-date` : undefined}>{fullDay(award.earned_at)}</div>}
        </div>
        {trailing}
      </div>
    </div>
  );
}
