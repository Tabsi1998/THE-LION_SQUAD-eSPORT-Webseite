import { useEffect, useRef } from "react";
import { LionArt } from "@/components/tls/LionArt";
import { Badge } from "../Badge";
import { MATERIAL_LOOKS } from "../materials";
import { playMedalBurst } from "../medalBurst";
import { useScene } from "../scenes";
import { viennaYear } from "../scenes/band";
import { CrestEmblem } from "../scenes/SceneArt";
import { IMPACTS, impactAt } from "./select";

// Erfolge neu, Stufe 2 (#2740): wie eine Medaille auf die Bühne kommt - wie in der abgenommenen Demo vom 01.12.2026.
// Holz bis Diamant schlagen ein, jede Stufe größer (IMPACTS in select.js): Fall, Stauchen beim Aufsetzen, Bodenwellen,
// Rütteln, Lichtblitz und beim Aufsetzen die Teilchen der Medaille (medalBurst.js, in der Bühne statt über der Seite).
// Legendär: zwei Banner rollen von ihrer Stange ab und schwingen aus, das Wappen auf dem Tuch, dann schlägt die Medaille
// ein. Geheim: die Medaille kommt aus dem Rauch. Bewegt wird nur transform und opacity, alles als CSS-Animation
// (ceremony.css) - sie läuft weiter, auch wenn die Seite gerade beschäftigt ist. Bei „Bewegung reduzieren“ blendet die
// Medaille nur ein, ohne Teilchen.

// Stufe 3 (#2741): Geheim kommt mit seiner eigenen Szene aus dem Rauch, Legendär schlägt mit seinem Wappen ein - über die
// neutrale Kennung der Gruppe (scene_id). Ablauf, Warteschlange und „gesehen“ bleiben unberührt.
export function StageBadge({ tier, material, size = 200, animate = true }) {
  return (
    <Badge
      material={material} rank={tier?.rank} level={tier?.level} art={tier?.art} icon={tier?.icon} size={size} animate={animate}
      title={tier?.name} testId="ceremony-badge" scene={tier?.scene_id} year={tier?.band_year} awardYear={viennaYear(tier?.earned_at)}
    />
  );
}

// Beim Aufsetzen: die Teilchen der Medaille, in der Bühne (über ihr liegt nichts, das sie verdeckt).
function useImpactBurst(medalRef, hostRef, material, { reduced, calm, delay }) {
  useEffect(() => {
    if (reduced) return undefined;
    const timer = setTimeout(() => {
      playMedalBurst(medalRef.current, material, { host: hostRef?.current || null, move: false, calm });
    }, delay);
    return () => clearTimeout(timer);
  }, [medalRef, hostRef, material, reduced, calm, delay]);
}

/** Holz bis Diamant: der Einschlag. */
function ImpactStage({ tier, material, reduced, hostRef }) {
  const medalRef = useRef(null);
  const impact = IMPACTS[material] || IMPACTS.wood;
  const hit = impactAt(material);
  useImpactBurst(medalRef, hostRef, material, { reduced, calm: impact.calm, delay: hit });
  const style = {
    "--fall": `${impact.fall}vh`,
    "--sq": impact.squash,
    "--drop": `${impact.drop}ms`,
    "--hit": `${hit}ms`,
    "--shake": `${impact.shake}px`,
    "--flash": impact.flash,
  };
  return (
    <div className="tls-ceremony__entrance" data-testid="ceremony-impact" data-entrance="impact" data-step={impact.step} style={style}>
      {!reduced && impact.flash > 0 && <span className="tls-ceremony__hitflash" data-testid="ceremony-hitflash" aria-hidden="true" />}
      <div className={reduced ? "tls-ceremony__still" : "tls-ceremony__shake"}>
        {!reduced && impact.glow && <span className="tls-ceremony__glow" aria-hidden="true" />}
        <div ref={medalRef} className={`tls-ceremony__medal ${reduced ? "tls-ceremony__fade" : "tls-ceremony__drop"}`}>
          <StageBadge tier={tier} material={material} animate={!reduced} />
        </div>
        {!reduced && Array.from({ length: impact.rings }, (_, i) => (
          <span key={i} className="tls-ceremony__ring" style={{ "--i": i }} data-testid="ceremony-ring" aria-hidden="true" />
        ))}
      </div>
    </div>
  );
}

/** Legendär: die Medaille schlägt mit Wucht ein, während die Banner (LegendBanners) dahinter abrollen. */
function SlamStage({ tier, material, reduced, hostRef }) {
  const medalRef = useRef(null);
  const hit = impactAt(material);
  useImpactBurst(medalRef, hostRef, material, { reduced, calm: 1, delay: hit });
  return (
    <div className="tls-ceremony__entrance" data-testid="ceremony-slam" data-entrance="banners" style={{ "--hit": `${hit}ms`, "--shake": "7px" }}>
      <div className={reduced ? "tls-ceremony__still" : "tls-ceremony__shake"}>
        {!reduced && <span className="tls-ceremony__glow" aria-hidden="true" />}
        <div ref={medalRef} className={`tls-ceremony__medal ${reduced ? "tls-ceremony__fade" : "tls-ceremony__slam"}`}>
          <StageBadge tier={tier} material={material} animate={!reduced} />
        </div>
      </div>
    </div>
  );
}

const PUFFS = [[-70, 10, 120], [40, -20, 150], [-10, 30, 170], [70, 20, 110], [0, -10, 140]];

/** Geheim: Rauch zieht ab, darin wird die Medaille sichtbar. */
function RevealStage({ tier, material, reduced, hostRef }) {
  const medalRef = useRef(null);
  const hit = impactAt(material);
  useImpactBurst(medalRef, hostRef, material, { reduced, calm: 0.8, delay: hit });
  return (
    <div className="tls-ceremony__entrance" data-testid="ceremony-reveal" data-entrance="reveal">
      {!reduced && PUFFS.map(([x, y, size], i) => (
        <span key={i} className="tls-ceremony__smoke" style={{ "--i": i, width: size, height: size, left: `calc(50% + ${x}px - ${size / 2}px)`, top: `calc(50% + ${y}px - ${size / 2}px)` }} aria-hidden="true" />
      ))}
      <div ref={medalRef} className={`tls-ceremony__medal ${reduced ? "tls-ceremony__fade" : "tls-ceremony__reveal"}`}>
        <StageBadge tier={tier} material={material} animate={!reduced} />
      </div>
    </div>
  );
}

/** Der Auftritt der Medaille - je nach Material. */
export function MedalEntrance({ tier, material, reduced = false, hostRef = null }) {
  if (material === "legendary") return <SlamStage tier={tier} material={material} reduced={reduced} hostRef={hostRef} />;
  if (material === "hidden") return <RevealStage tier={tier} material={material} reduced={reduced} hostRef={hostRef} />;
  return <ImpactStage tier={tier} material={material} reduced={reduced} hostRef={hostRef} />;
}

function Banner({ side, crest }) {
  return (
    <div className={`tls-ceremony__banner tls-ceremony__banner--${side}`} data-testid={`ceremony-banner-${side}`}>
      <div className="tls-ceremony__banner-settle">
        <div className="tls-ceremony__banner-sway">
          <i className="tls-ceremony__rod" />
          <div className="tls-ceremony__cloth-mask">
            <div className="tls-ceremony__cloth">
              <span className="tls-ceremony__crest" data-testid="ceremony-crest" data-scene={crest?.id}>
                {crest ? <CrestEmblem crest={crest} size={72} /> : <LionArt art="plain" size={64} className="tls-ceremony__lion" />}
              </span>
            </div>
          </div>
          <i className="tls-ceremony__roll" />
        </div>
      </div>
    </div>
  );
}

/**
 * Legendär: zwei Banner an goldenen Stangen links und rechts. Die Stange kommt, das Tuch rollt nach unten ab (die Rolle
 * läuft an der Unterkante mit), dann schwingt es aus; das Wappen mit dem Vereinslöwen steht auf dem Tuch. Unten glüht
 * es. Die Farben kommen aus dem Material Legendär (materials.js). Bei „Bewegung reduzieren“ gibt es keine Banner.
 */
export function LegendBanners({ tier = null }) {
  const look = MATERIAL_LOOKS.legendary;
  // Das eigene Wappen auf dem Tuch (#2741) - ohne Wappen der Vereinslöwe.
  const crest = useScene(tier?.scene_id, "legendary");
  const style = { "--cloth-a": look.dark, "--cloth-b": look.base, "--cloth-c": look.light, "--trim": look.accent || look.light };
  return (
    <div className="tls-ceremony__banners" data-testid="ceremony-legendary-banner" style={style} aria-hidden="true">
      <Banner side="l" crest={crest} />
      <Banner side="r" crest={crest} />
      <span className="tls-ceremony__fire" />
    </div>
  );
}
