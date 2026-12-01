import { Motif, hasMotif } from "./badgeArt";
import { MEDAL_TONES } from "./materials";
import { AchievementIcon } from "@/components/tls/AchievementIcon";

// Erfolge neu, Stufe 1 (#2739): die Medaillen Holz bis Diamant wie in der abgenommenen Demo vom 01.12.2026.
//   Holz     Maserung, wackelt beim Hover          Eisen    gebürstet, Nieten blitzen nacheinander
//   Bronze   Patina-Flecken, langsamer Glanz       Silber   Glanzlauf
//   Gold     Glanz und funkelnde Sterne            Platin   Lichtbögen in Vereinsblau kreisen um den Rand
//   Diamant  Brillant (Krone, Rundiste, Spitze) ohne runden Rahmen, Facetten blitzen, Prisma, das Motiv im Stein
// Offene Stufen sind graue Silhouetten derselben Form mit Fortschrittsbogen. Gezeichnet wird nur SVG; bewegt wird
// über CSS (badge.css, nur mit .tls-badge--animate). Ohne Bewegung stehen Sterne und Nieten still, Glanz fehlt.

const COIN_FX = {
  wood: { texture: "grain" },
  iron: { texture: "brushed", rivets: true },
  bronze: { texture: "patina", sheen: "slow" },
  silver: { sheen: "normal" },
  gold: { sheen: "gold", glints: true },
  platinum: { sheen: "normal", glints: true, arcs: true },
};

// Brillant: Krone oben (7 Dreiecke), Rundiste bei y=34, Pavillon bis zur Spitze (5 Dreiecke).
export const GEM_OUTLINE = "6,34 30,12 70,12 94,34 50,94";
const GEM_FACETS = [
  [[6, 34], [30, 12], [20, 34]], [[30, 12], [20, 34], [40, 34]], [[30, 12], [50, 12], [40, 34]], [[50, 12], [40, 34], [60, 34]],
  [[50, 12], [70, 12], [60, 34]], [[70, 12], [60, 34], [80, 34]], [[70, 12], [94, 34], [80, 34]],
  [[6, 34], [20, 34], [50, 94]], [[20, 34], [40, 34], [50, 94]], [[40, 34], [60, 34], [50, 94]], [[60, 34], [80, 34], [50, 94]],
  [[80, 34], [94, 34], [50, 94]],
].map((facet) => facet.map((point) => point.join(",")).join(" "));
const GEM_SHADES = ["#e8fbff", "#9fdcef", "#ffffff", "#bdeefa", "#ffffff", "#8fd3ea", "#d9f7ff", "#6fc0dc", "#c9f3ff", "#ffffff", "#9fdcef", "#5fb2d0"];
const GEM_HUES = ["#ff7a7a", "#ffd36b", "#8cff9b", "#6be3ff", "#8f8bff", "#ff8bf0", "#ffd36b", "#6be3ff", "#ff7a7a", "#8cff9b", "#8f8bff", "#ff8bf0"];
// Das zweite Prisma ist um drei Farben weitergedreht - beide blenden ineinander, statt einen Filter zu animieren.
const GEM_HUES_TURNED = GEM_HUES.map((_, i) => GEM_HUES[(i + 3) % GEM_HUES.length]);
// Die Tafel in der Mitte: der Umriss des Steins, um (50|44) auf 56 % verkleinert. Darauf sitzt die Gravur.
export const GEM_TABLE = "25.4,38.4 38.8,26.1 61.2,26.1 74.6,38.4 50,72";
export const GEM_ENGRAVING = "#0b3a4c";
// Jede Gruppe mischt Krone und Pavillon, damit es über den ganzen Stein verteilt blitzt.
const GEM_FLASH_GROUPS = [[0, 3, 7, 10], [1, 5, 8, 11], [2, 4, 6, 9]];
const GEM_LOCKED = ["#34383e", "#2a2d32", "#3a3e45", "#2c2f34", "#363a40", "#25282c", "#30343a", "#222428", "#2e3136", "#383c42", "#272a2f", "#1f2125"];

const RIVET_ANGLES = [0, 45, 90, 135, 180, 225, 270, 315];

function at(deg, r) {
  const rad = (deg * Math.PI) / 180;
  return [50 + r * Math.cos(rad), 50 + r * Math.sin(rad)];
}

function starPath(x, y, r) {
  const k = r * 0.22;
  return `M${x} ${y - r}L${x + k} ${y - k}L${x + r} ${y}L${x + k} ${y + k}L${x} ${y + r}L${x - k} ${y + k}L${x - r} ${y}L${x - k} ${y - k}Z`;
}

function Glint({ x, y, r, step }) {
  return <path className="tls-badge__glint" style={{ "--i": step }} d={starPath(x, y, r)} fill="#fff" />;
}

function MedalMotif({ art, icon, color, x, y, size, strokeWidth, className, opacity }) {
  if (hasMotif(art)) return <Motif art={art} x={x} y={y} size={size} color={color} strokeWidth={strokeWidth} className={className} opacity={opacity} />;
  return (
    <foreignObject x={x + size * 0.1} y={y + size * 0.1} width={size * 0.8} height={size * 0.8} className={className} opacity={opacity}>
      <AchievementIcon name={icon || art} fallback="trophy" style={{ width: "100%", height: "100%", color }} />
    </foreignObject>
  );
}

// Kerben im Rand: eine je Rang, gleichmäßig über den oberen Bogen verteilt (wie bisher; auch für Legendär und Geheim).
export function Notches({ count, color }) {
  if (!count) return null;
  const spread = Math.min(120, 22 * (count - 1));
  const start = -90 - spread / 2;
  return (
    <g data-notches={count} stroke={color} strokeWidth="2.4" strokeLinecap="round">
      {Array.from({ length: count }, (_, i) => {
        const deg = start + (count === 1 ? 0 : (spread / (count - 1)) * i);
        const [x1, y1] = at(deg, 40.5);
        const [x2, y2] = at(deg, 46.5);
        return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} />;
      })}
    </g>
  );
}

function CoinMedal({ id, material, locked, notches, art, icon, progress }) {
  const tone = locked ? MEDAL_TONES.locked : MEDAL_TONES[material];
  const fx = locked ? {} : COIN_FX[material] || {};
  return (
    <>
      <defs>
        <linearGradient id={`${id}-rim`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor={tone.light} />
          <stop offset="0.45" stopColor={tone.base} />
          <stop offset="1" stopColor={tone.dark} />
        </linearGradient>
        <radialGradient id={`${id}-face`} cx="0.38" cy="0.3" r="0.85">
          <stop offset="0" stopColor={tone.base} stopOpacity="0.55" />
          <stop offset="0.55" stopColor="#121316" />
          <stop offset="1" stopColor="#0b0c0e" />
        </radialGradient>
        {fx.sheen && <SheenGradient id={id} />}
        {fx.sheen && <clipPath id={`${id}-coin`}><circle cx="50" cy="50" r="46" /></clipPath>}
        {fx.texture === "grain" && (
          <pattern id={`${id}-grain`} width="100" height="7" patternUnits="userSpaceOnUse">
            <path d="M0 3.5 Q 25 1 50 3.5 T 100 3.5" fill="none" stroke="#2a1507" strokeOpacity="0.38" strokeWidth="1.1" />
          </pattern>
        )}
        {fx.texture === "brushed" && (
          <pattern id={`${id}-brushed`} width="4" height="2" patternUnits="userSpaceOnUse">
            <path d="M0 .5h4" stroke="#fff" strokeOpacity="0.07" strokeWidth="0.6" />
          </pattern>
        )}
      </defs>

      {/* Platin: Lichtbögen in Vereinsblau kreisen außen um den Rand */}
      {fx.arcs && (
        <g data-arcs>
          <g className="tls-badge__orbit">
            <circle cx="50" cy="50" r="49.5" fill="none" stroke="#9fe3ff" strokeWidth="1.6" strokeLinecap="round" pathLength="100" strokeDasharray="9 41" />
          </g>
          <g className="tls-badge__orbit tls-badge__orbit--slow">
            <circle cx="50" cy="50" r="49.5" fill="none" style={{ stroke: "var(--tls-brand, #23AAE1)" }} strokeWidth="1" pathLength="100" strokeDasharray="3 22" opacity="0.8" />
          </g>
        </g>
      )}

      <g className="tls-badge__body">
        <circle cx="50" cy="50" r="46" fill={`url(#${id}-rim)`} />
        {fx.texture === "grain" && <circle data-texture="grain" cx="50" cy="50" r="46" fill={`url(#${id}-grain)`} />}
        {fx.texture === "brushed" && <circle data-texture="brushed" cx="50" cy="50" r="46" fill={`url(#${id}-brushed)`} />}
        {fx.texture === "patina" && (
          <g data-texture="patina" fill="#4f8a76" opacity="0.35">
            <circle cx="20" cy="66" r="4" /><circle cx="26" cy="74" r="2.4" /><circle cx="80" cy="30" r="3" /><circle cx="74" cy="22" r="1.8" />
          </g>
        )}
        <circle cx="50" cy="50" r="40" fill="none" stroke={tone.dark} strokeOpacity="0.9" strokeWidth="1.5" />
        <circle cx="50" cy="50" r="36" fill={`url(#${id}-face)`} />
        <circle cx="50" cy="50" r="36" fill="none" stroke={tone.light} strokeOpacity={locked ? 0.12 : 0.35} strokeWidth="1" />
        <path d="M17 37 A 35 35 0 0 1 83 37" fill="none" stroke="#fff" strokeOpacity={locked ? 0.05 : 0.28} strokeWidth="1.4" />
        {fx.rivets && (
          <g data-rivets fill="#eef1f4">
            {RIVET_ANGLES.map((deg, i) => {
              const [cx, cy] = at(deg, 43);
              return <circle key={deg} className="tls-badge__rivet" style={{ "--i": i }} cx={cx} cy={cy} r="1.7" />;
            })}
          </g>
        )}
        <Notches count={notches} color={locked ? "rgba(255,255,255,0.22)" : tone.dark} />
        <g className="tls-badge__motif" color={locked ? tone.text : tone.light}>
          <MedalMotif art={art} icon={icon} color={locked ? tone.text : tone.light} x={29} y={29} size={42} />
        </g>
        {fx.sheen && (
          <g className="tls-badge__sheen" data-motion="sheen" data-sheen={fx.sheen} clipPath={`url(#${id}-coin)`} style={{ mixBlendMode: "screen" }}>
            <g transform="rotate(22 50 50)">
              <rect className="tls-badge__sheen-bar" x="0" y="-20" width="26" height="140" fill={`url(#${id}-sheen)`} opacity={fx.sheen === "slow" ? 0.5 : 0.9} />
            </g>
          </g>
        )}
        {fx.glints && (
          <g data-glints>
            <Glint x={84} y={18} r={7} step={0} />
            <Glint x={16} y={26} r={5} step={1} />
            <Glint x={86} y={80} r={5} step={2} />
          </g>
        )}
      </g>

      {locked && <ProgressRing progress={progress} />}
    </>
  );
}

function SheenGradient({ id }) {
  return (
    <linearGradient id={`${id}-sheen`} x1="0" x2="1">
      <stop offset="0" stopColor="#fff" stopOpacity="0" />
      <stop offset="0.5" stopColor="#fff" stopOpacity="0.55" />
      <stop offset="1" stopColor="#fff" stopOpacity="0" />
    </linearGradient>
  );
}

// Fortschrittsbogen um die Silhouette, im Vereinsblau; die Spur ist immer da, der Bogen ab 1 %.
function ProgressRing({ progress }) {
  if (!(progress > 0)) return null;
  return (
    <g data-progress-ring>
      <circle cx="50" cy="50" r="49" fill="none" stroke="rgba(255,255,255,0.09)" strokeWidth="2.4" />
      <circle
        data-progress={progress}
        cx="50" cy="50" r="49" fill="none" strokeWidth="2.6" strokeLinecap="round" pathLength="100"
        strokeDasharray={`${Math.max(1, progress)} 100`} transform="rotate(-90 50 50)" style={{ stroke: "var(--tls-brand, #23AAE1)" }}
      />
    </g>
  );
}

function GemMedal({ id, locked, art, icon, progress, small = false }) {
  const ringOutline = <polygon points={GEM_OUTLINE} transform="translate(50 50) scale(1.1) translate(-50 -50)" fill="none" strokeLinejoin="round" />;
  if (locked) {
    return (
      <>
        <g className="tls-badge__body" data-shape="gem">
          {GEM_FACETS.map((points, i) => <polygon key={points} points={points} fill={GEM_LOCKED[i]} />)}
          <line x1="6" y1="34" x2="94" y2="34" stroke="rgba(255,255,255,0.1)" strokeWidth="1" />
          <polygon points={GEM_OUTLINE} fill="none" stroke="rgba(255,255,255,0.16)" strokeWidth="1.3" strokeLinejoin="round" />
          <g className="tls-badge__motif" color={MEDAL_TONES.locked.text}>
            <MedalMotif art={art} icon={icon} color={MEDAL_TONES.locked.text} x={36} y={33} size={28} strokeWidth={6} />
          </g>
        </g>
        {progress > 0 && (
          <g data-progress-ring>
            <g stroke="rgba(255,255,255,0.09)" strokeWidth="2.2">{ringOutline}</g>
            <polygon
              data-progress={progress}
              points={GEM_OUTLINE} transform="translate(50 50) scale(1.1) translate(-50 -50)" fill="none" strokeWidth="2.4" strokeLinejoin="round" strokeLinecap="round"
              pathLength="100" strokeDasharray={`${Math.max(1, progress)} 100`} style={{ stroke: "var(--tls-brand, #23AAE1)" }}
            />
          </g>
        )}
      </>
    );
  }
  return (
    <>
      <defs>
        <SheenGradient id={id} />
        <clipPath id={`${id}-gem`}><polygon points={GEM_OUTLINE} /></clipPath>
      </defs>
      {/* Der Schein kommt als fester drop-shadow aus badge.css - kein Blur-Filter, der in jedem Bild neu rechnet (Review #2739). */}
      <g className="tls-badge__body" data-shape="gem" data-facets>
        {GEM_FACETS.map((points, i) => <polygon key={points} points={points} fill={GEM_SHADES[i]} />)}
        {/* Ab 64 px: Prisma und Facettenblitze. Kleiner würden sie nur hinter dem Motiv flimmern. */}
        {!small && (
          <>
            <g className="tls-badge__prism" opacity="0.3">
              {GEM_FACETS.map((points, i) => <polygon key={points} points={points} fill={GEM_HUES[i]} />)}
            </g>
            <g className="tls-badge__prism tls-badge__prism--turned" opacity="0.3">
              {GEM_FACETS.map((points, i) => <polygon key={points} points={points} fill={GEM_HUES_TURNED[i]} />)}
            </g>
            {/* Facettenblitze in drei Gruppen statt zwölf einzelner Animationen (Review #2739). */}
            {GEM_FLASH_GROUPS.map((group, g) => (
              <g key={g} className="tls-badge__facet" style={{ "--i": g }} fill="#fff">
                {group.map((i) => <polygon key={i} points={GEM_FACETS[i]} />)}
              </g>
            ))}
          </>
        )}
        <line x1="6" y1="34" x2="94" y2="34" stroke="#fff" strokeOpacity="0.9" strokeWidth="1" />
        <polygon points={GEM_OUTLINE} fill="none" stroke="#fff" strokeOpacity="0.9" strokeWidth="1.3" strokeLinejoin="round" />
        <g className="tls-badge__sheen" data-motion="sheen" data-sheen="gem" clipPath={`url(#${id}-gem)`}>
          <g transform="rotate(22 50 50)">
            <rect className="tls-badge__sheen-bar" x="0" y="-20" width="30" height="140" fill={`url(#${id}-sheen)`} />
          </g>
        </g>
        {/* Das Motiv sitzt im Stein (Review #2739): eine ruhige Tafel in der Mitte, darauf das Motiv als dunkle Gravur mit
            heller Kante. So lesen sich gefüllte Motive (Krone, Blitz) genauso wie gezeichnete - auch in kleinen Größen. */}
        <polygon data-gem-table points={GEM_TABLE} fill={MEDAL_TONES.diamond.base} fillOpacity="0.92" stroke="#fff" strokeOpacity="0.7" strokeWidth="0.8" strokeLinejoin="round" />
        <g className="tls-badge__motif" data-gem-motif>
          <MedalMotif art={art} icon={icon} color="#ffffff" x={33.6} y={28.7} size={34} strokeWidth={5} opacity={0.6} />
          <g data-engraving color={GEM_ENGRAVING}>
            <MedalMotif art={art} icon={icon} color={GEM_ENGRAVING} x={33} y={28} size={34} strokeWidth={5} />
          </g>
        </g>
        <g data-glints>
          <Glint x={92} y={14} r={7} step={0} />
          <Glint x={8} y={18} r={5} step={1} />
          <Glint x={78} y={70} r={5} step={2} />
        </g>
      </g>
    </>
  );
}

/** Die Ebenen einer Medaille (Holz bis Diamant) im 100er-Raster; das <svg> drumherum baut Badge.jsx. */
export function MedalArt({ id, material, locked, notches, art, icon, progress, small = false }) {
  if (material === "diamond") return <GemMedal id={id} locked={locked} art={art} icon={icon} progress={progress} small={small} />;
  return <CoinMedal id={id} material={material} locked={locked} notches={notches} art={art} icon={icon} progress={progress} />;
}
