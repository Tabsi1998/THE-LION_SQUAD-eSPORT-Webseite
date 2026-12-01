import { useRef } from "react";
import { Badge } from "./Badge";
import { MATERIAL_LOOKS, MEDAL_TONES, medalTextColor } from "./materials";
import { MedalTap } from "./MedalTap";
import { stageLabel } from "./stage";
import { tapMaterial } from "./tap";
import { useInView } from "./useInView";
import { fullDay } from "@/components/tls/AchievementGroups";
import { useReducedMotion } from "@/hooks/useLiveChanges";
import "./pinned-medal.css";

// Angeheftete Erfolge wie in der abgenommenen Demo (#2763): Medaille (antippbar), Stufe („Gold V“), Name und Datum.
// Legendär hebt sich ab: eigener Rahmen in Flammenfarbe, Glut von unten, ein paar Funken und eine größere Medaille - ohne
// Schriftzug auf der Medaille, ohne Strahlen und ohne Kerben. Geheim trägt sein Violett. Alle Farben kommen aus
// materials.js; Glut und Funken bewegen sich nur, solange die Karte zu sehen ist, und nie bei „Bewegung reduzieren“.
// Öffentliches Profil („Lieblingserfolge“) und eigenes Panel „Angeheftet“ nutzen dieselbe Karte; das Panel gibt Griff
// (`leading`), Lösen (`trailing`) und die Sperre beim Ziehen (`suppress`) mit.

const EMBERS = [
  { x: "8%", d: "0s" }, { x: "22%", d: "1.4s" }, { x: "37%", d: "0.6s" },
  { x: "55%", d: "2.1s" }, { x: "71%", d: "0.9s" }, { x: "88%", d: "1.8s" },
];

function cardStyle(material) {
  const look = MATERIAL_LOOKS[material] || MATERIAL_LOOKS.gold;
  return {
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
          <span className="tls-pinned__fire" aria-hidden="true">
            {EMBERS.map((ember) => <i key={ember.x} style={{ left: ember.x, animationDelay: ember.d }} />)}
          </span>
        )}
        {leading}
        <MedalTap award={award} suppress={suppress} testId={testId ? `${testId}-medal` : undefined} className="tls-pinned__medal">
          <Badge material={award.material} level={award.level} rank={award.rank} art={award.art} icon={award.icon || award.group_icon} size={legendary ? 80 : 56} animate title={award.name} />
        </MedalTap>
        <div className="tls-pinned__text min-w-0 flex-1">
          <span className={`tls-pinned__stage tls-type-label ${legendary ? "tls-pinned__stage--legendary" : ""}`} style={legendary ? undefined : { color: medalTextColor(material) }} data-testid={testId ? `${testId}-stage` : undefined}>{stage}</span>
          <div className={`font-semibold tls-wrap ${legendary ? "tls-type-card" : "tls-type-small"}`}>{award.name}</div>
          {award.earned_at && <div className="tls-type-label text-quiet tabular-nums" data-testid={testId ? `${testId}-date` : undefined}>{fullDay(award.earned_at)}</div>}
        </div>
        {trailing}
      </div>
    </div>
  );
}
