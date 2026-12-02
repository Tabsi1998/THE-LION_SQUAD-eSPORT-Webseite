/**
 * Achievement Groups View — Phase B v4, Erfolge II (#619).
 *
 * Renders achievement groups returned from /api/achievements/{me|user/:id}.
 * In profile-edit views it can show earned + locked tiers. Public profile views
 * pass earnedOnly so visitors see only achievements the user actually has.
 *
 * Secret negative/fun groups appear only after a user has earned at least one
 * tier. Locked negative tiers are never sent by the API.
 *
 * Seit #618 zeigen die Zeilen das Abzeichen (Material, Motiv; Silhouette mit Fortschrittsring).
 * Seit #619: Seltenheit je Gruppe und Stufe („4,2 % haben Diamant“), Sortierung nach Seltenheit,
 * die „?“-Karte mit dem Zähler für geheime Gruppen und die Vitrine „Für Vereinsmitglieder“;
 * im eigenen Profil Filter (Material, Status), das Anheften einzelner Stufen und „Teilen“ je Vergabe.
 */
import { useEffect, useRef, useState } from "react";
import { useScene } from "@/components/achievements/scenes";
import { viennaYear } from "@/components/achievements/scenes/band";
import { CrestEmblem } from "@/components/achievements/scenes/SceneArt";
import { Link } from "react-router-dom";
import { motion, AnimatePresence } from "framer-motion";
import { ChevronDown, CircleHelp, Pin, PinOff, Share2 } from "lucide-react";
import { AchievementIcon } from "@/components/tls/AchievementIcon";
import { Badge } from "@/components/achievements/Badge";
import { MATERIAL_LOOKS, MEDAL_TONES, lookFor, medalTextColor } from "@/components/achievements/materials";
import { MedalTap } from "@/components/achievements/MedalTap";
import { playAchievementTap, tapAward, tapLabel } from "@/components/achievements/tap";
import { useReducedMotion } from "@/hooks/useLiveChanges";
import { formatWhen } from "@/lib/datetime";
import { motionTransition } from "@/lib/motion";
import { viennaDay } from "@/lib/vienna";
import "./achievement-path.css";
import "./achievement-legend.css";

import { ROLE_COLORS } from "@/lib/categoryColors";
const LEVEL_META = {
  1: { name: "Bronze",   color: "#CD7F32" },
  2: { name: "Silber",   color: "#C0C0C0" },
  3: { name: "Gold",     color: ROLE_COLORS.honor },
  4: { name: "Platin",   color: "#23AAE1" },
  5: { name: "Legendär", color: "#FF3B30" },
};

// Aufklappen über zwei Spalten (#2739): die Karte gleitet in der mittleren Dauer in ihre neue Breite.
const CARD_LAYOUT = motionTransition("mid");

export const CATEGORY_META = {
  match:      { label: "Spielen",   icon: "swords",        accent: "#23AAE1", order: 1 },
  tournament: { label: "Turnier",   icon: "trophy",        accent: ROLE_COLORS.honor, order: 2 },
  fastlap:    { label: "Fast Lap",  icon: "flag",          accent: "#A855F7", order: 3 },
  season:     { label: "Saison",    icon: "calendar-check", accent: "#23AAE1", order: 3.5 },
  team:       { label: "Team",      icon: "users",         accent: ROLE_COLORS.ok, order: 4 },
  community:  { label: "Community", icon: "messages-square", accent: "#23AAE1", order: 5 },
  // Erfolge II (#611): Streaming & Content heißt jetzt Streaming & Creator, Fortschritt Profil & Konto.
  content:    { label: "Streaming & Creator", icon: "radio", accent: "#9146FF", order: 6 },
  creator:    { label: "Streaming & Creator", icon: "radio", accent: "#9146FF", order: 6 },
  progression:{ label: "Profil & Konto", icon: "user-check",  accent: ROLE_COLORS.ok, order: 7 },
  profile:    { label: "Profil & Konto", icon: "user-check",  accent: ROLE_COLORS.ok, order: 7 },
  club:       { label: "Verein",    icon: "crown",         accent: ROLE_COLORS.honor, order: 8 },
  special:    { label: "Besonders", icon: "sparkles",  accent: "#FF3B30", order: 9 },
  hidden:     { label: "Geheim",    icon: "ghost",   accent: "#A855F7", order: 9.5 },
  negative:   { label: "Geheim / Fun", icon: "alert-triangle", accent: "#FF3B30", order: 10 },
};

/** „1 Gruppe“, „2 Gruppen“ (#2739) - die Einzahl steht nie mehr als „1 Gruppen“ da. */
export function groupCountLabel(count) {
  const n = Number(count || 0);
  return `${n} ${n === 1 ? "Gruppe" : "Gruppen"}`;
}

// „4,2 %“ - deutsche Schreibweise, höchstens eine Nachkommastelle, kleine Werte bleiben lesbar.
export function formatPercent(value) {
  const n = Number(value || 0);
  if (n > 0 && n < 0.1) return "< 0,1 %";
  return `${n.toLocaleString("de-DE", { maximumFractionDigits: 1 })} %`;
}

/**
 * Der Stand einer Kategorie (#2339) aus ``category_progress`` vom Server - eine Rechnung für Erfolge-Seite und Profil
 * (Review N2): abgeschlossen, „x von y“ mit Prozent - oder null, wenn es dort nichts Erreichbares gibt. Nicht-Mitglieder
 * (``member`` false, Review N3) sehen beim Verein „Nur für Mitglieder“ - außer sie haben ihn schon abgeschlossen.
 */
export function categoryProgressSummary(progress, { key = null, member = true } = {}) {
  const total = Number(progress?.total || 0);
  if (!progress || total <= 0) return null;
  const earned = Math.min(Number(progress.earned || 0), total);
  const percent = (100 * earned) / total;
  const complete = Boolean(progress.complete) || earned >= total;
  if (key === "club" && member === false && !complete) {
    return { earned, total, percent: 0, complete: false, membersOnly: true, summary: "Nur für Mitglieder" };
  }
  return { earned, total, percent, complete, membersOnly: false, summary: complete ? "Abgeschlossen" : `${earned} von ${total} · ${formatPercent(Math.round(percent))}` };
}

// Das Abzeichen (E8, #618) in Listen: Material und Motiv aus dem Katalog, nicht erreichte Stufen als
// Silhouette mit Fortschrittsring; der Hover sagt, wie man es schafft.
function ListBadge({ tier, group, earned = true, size = "md", animate = false, percent = 0 }) {
  const howTo = !earned ? (tier?.how_to || group?.how_to || tier?.description || "") : "";
  return (
    <span className="inline-flex shrink-0" title={howTo ? `So schaffst du es: ${howTo}` : undefined} data-testid={tier?.code ? `badge-${tier.code}` : undefined}>
      <Badge
        material={tier?.material}
        level={tier?.level}
        rank={tier?.rank}
        art={group?.art || tier?.art}
        icon={tier?.icon || group?.icon}
        earned={earned}
        percent={percent}
        size={size}
        animate={animate}
        special={group?.is_special || group?.category === "special"}
        negative={Boolean(group?.is_negative)}
        title={tier?.name}
        scene={group?.scene_id || tier?.scene_id}
        year={tier?.band_year}
        awardYear={viennaYear(tier?.earned_at)}
      />
    </span>
  );
}

export { viennaYear };

const SPECIAL_ACCENTS = [
  "#FF3B30", "#9146FF", "#23AAE1", "#FFD700", "#00FF88", "#FF8A3D", "#E4405F",
];

function groupAccent(group) {
  if (group.category !== "special") return group.accent_color || "#23AAE1";
  const seed = String(group.code || group.name || "special").split("").reduce((sum, char) => sum + char.charCodeAt(0), 0);
  return group.accent_color && group.accent_color !== "#FF3B30"
    ? group.accent_color
    : SPECIAL_ACCENTS[seed % SPECIAL_ACCENTS.length];
}

// Die Farbe einer Stufe: die ihres Materials (Holz bis Diamant, Legendär, Geheim) - das alte Level kennt nur fünf Farben
// und machte gefundene Geheime (Level 5) rot wie Legendär.
function tierColor(tier) {
  return tier?.material_color || (LEVEL_META[tier?.level] || LEVEL_META[1]).color;
}

// Legendär (roter Schein): nur das Material Legendär - alte Stufen ohne Material ab Level 5, aber nie Geheimes.
export function isLegendaryTier(tier) {
  if (!tier) return false;
  if (tier.material) return tier.material === "legendary";
  return Number(tier.level) >= 5;
}

function levelLabel(level, group, tier) {
  if (tier?.level_name) return tier.level_name;
  if (Number(level) === 5) {
    if (group?.is_negative || group?.category === "negative") return "Geheim";
    if (group?.is_special || group?.category === "special") return "Sonderauszeichnung";
    return "Legendär";
  }
  return LEVEL_META[level]?.name || "?";
}

function groupRarity(rarity, group) {
  return rarity?.groups?.[group.code] || null;
}

// Nach Seltenheit: erst die Gruppen, deren höchste Stufe die wenigsten Leute haben - bei Gleichstand
// die mit weniger Leuten insgesamt, dann nach Name. Ohne Seltenheitsdaten bleibt die Katalogreihenfolge.
export function sortGroupsByRarity(groups, rarity) {
  return [...groups].sort((a, b) => {
    const ra = groupRarity(rarity, a);
    const rb = groupRarity(rarity, b);
    const pa = ra ? Number(ra.top?.percent ?? 0) : 101;
    const pb = rb ? Number(rb.top?.percent ?? 0) : 101;
    if (pa !== pb) return pa - pb;
    const ha = ra ? Number(ra.holders || 0) : Infinity;
    const hb = rb ? Number(rb.holders || 0) : Infinity;
    if (ha !== hb) return ha - hb;
    return String(a.name || "").localeCompare(String(b.name || ""), "de");
  });
}

export const STATUS_FILTERS = [
  ["all", "Alle"],
  ["earned", "Erreicht"],
  ["progress", "In Arbeit"],
  ["locked", "Gesperrt"],
  ["secret", "Geheim"],
];

// Status einer Stufe für den Filter im Profil: erreicht, in Arbeit (messbar und schon angefangen),
// gesperrt (noch nichts, von Hand oder geplant) - geheime Gruppen zählen als „geheim“.
export function tierStatus(tier, group) {
  if (group?.hidden) return "secret";
  if (tier.earned) return "earned";
  const measurable = !tier.manual_only && tier.condition_status !== "planned" && Number(tier.target || 0) > 0;
  if (measurable && Number(tier.current || 0) > 0) return "progress";
  return "locked";
}

export function applyTierFilters(groups, filters) {
  if (!filters) return groups;
  const material = filters.material || "";
  const status = filters.status && filters.status !== "all" ? filters.status : "";
  if (!material && !status) return groups;
  return groups
    .map((group) => ({
      ...group,
      tiers: (group.tiers || []).filter((tier) => (!material || tier.material === material) && (!status || tierStatus(tier, group) === status)),
    }))
    .filter((group) => group.tiers.length > 0);
}

export function AchievementGroupsView({
  groups = [],
  emptyText = "Noch keine Erfolge freigeschaltet.",
  earnedOnly = false,
  rarity = null,
  sortBy = "category",
  hidden = null,
  clubTeaser = false,
  categoryFilter = null,
  filters = null,
  pins = null,
  share = null,
}) {
  const byCategory = categoryFilter ? groups.filter((group) => group.category === categoryFilter) : groups;
  const filtered = applyTierFilters(byCategory, filters);
  const visibleGroups = earnedOnly
    ? filtered
        .map((group) => ({
          ...group,
          tiers: (group.tiers || []).filter((tier) => tier.earned),
          tier_count: (group.tiers || []).filter((tier) => tier.earned).length,
          earned_count: (group.tiers || []).filter((tier) => tier.earned).length,
        }))
        .filter((group) => group.tiers.length > 0)
    : filtered;
  const filtering = Boolean(filters && ((filters.material) || (filters.status && filters.status !== "all")));
  const showHiddenCard = Boolean(hidden && Number(hidden.total || 0) > 0 && !earnedOnly && (!categoryFilter || categoryFilter === "hidden") && (!filtering || filters.status === "secret"));

  if (!visibleGroups.length && !showHiddenCard) {
    return (
      <div className="border border-dashed border-white/10 rounded-sm p-12 text-center text-white/50" data-testid="achievements-empty">
        {emptyText}
      </div>
    );
  }

  if (sortBy === "rarity") {
    const ordered = sortGroupsByRarity(visibleGroups, rarity);
    return (
      <div className="space-y-4" data-testid="achievement-groups" data-sort="rarity">
        <div className="flex items-baseline justify-between">
          <h2 className="tls-type-section">Die seltensten zuerst</h2>
          <span className="tls-type-label text-quiet">{groupCountLabel(ordered.length)}</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 md:grid-flow-row-dense gap-3" data-testid="achievement-groups-grid">
          {ordered.map((g) => (isLegendGroup(g)
            ? <LegendCard key={g.code} group={g} rarity={rarity} pins={pins} share={!g.member_only ? share : null} />
            : <GroupCard key={g.code} group={g} earnedOnly={earnedOnly} filtered={filtering} rarity={rarity} pins={pins} share={share} />))}
          {showHiddenCard && <HiddenSummaryCard hidden={hidden} />}
        </div>
      </div>
    );
  }

  // Group by category, ordered by CATEGORY_META.order
  const byCat = {};
  for (const g of visibleGroups) (byCat[g.category] ||= []).push(g);
  if (showHiddenCard) byCat.hidden ||= [];
  const order = Object.keys(byCat).sort(
    (a, b) => (CATEGORY_META[a]?.order ?? 99) - (CATEGORY_META[b]?.order ?? 99)
  );

  return (
    <div className="space-y-10" data-testid="achievement-groups" data-sort="category">
      {order.filter(c => byCat[c]?.length || (c === "hidden" && showHiddenCard)).map((cat) => {
        const meta = CATEGORY_META[cat] || CATEGORY_META.special;
        const isClub = cat === "club";
        return (
          <section key={cat} data-testid={`achievement-category-${cat}`}>
            <div className="flex items-baseline justify-between mb-4 gap-3 flex-wrap">
              <div className="flex items-center gap-2 flex-wrap">
                <AchievementIcon name={meta.icon} fallback="trophy" className="w-4 h-4" style={{ color: meta.accent }} />
                <h2 className="tls-type-section">{meta.label}</h2>
                {isClub && clubTeaser && (
                  <span className="tls-type-label px-1.5 py-0.5 rounded-sm border border-honor/40 text-honor/90" data-testid="club-showcase-badge">
                    Für Vereinsmitglieder
                  </span>
                )}
              </div>
              <span className="tls-type-label text-quiet">
                {groupCountLabel(byCat[cat].length)}{cat === "hidden" && hidden ? ` · ${hidden.earned} von ${hidden.total} gefunden` : ""}
              </span>
            </div>
            {isClub && clubTeaser && <ClubShowcaseNote className="mb-4" />}
            <div className="grid grid-cols-1 md:grid-cols-2 md:grid-flow-row-dense gap-3" data-testid="achievement-groups-grid">
              {byCat[cat].map(g => (isLegendGroup(g)
                ? <LegendCard key={g.code} group={g} rarity={rarity} pins={pins} share={!g.member_only ? share : null} />
                : <GroupCard key={g.code} group={g} earnedOnly={earnedOnly} filtered={filtering} rarity={rarity} pins={pins} share={share} />))}
              {cat === "hidden" && showHiddenCard && <HiddenSummaryCard hidden={hidden} />}
            </div>
          </section>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Legendär (#2741): eine erreichte legendäre Gruppe steht als Banner-Karte da - wie in der abgenommenen Demo: große Medaille
// mit Wappen, ein umlaufender Rand in der Farbe des Wappens, Flammen und Glut am Boden, der Titel mit Verlauf. Bewegt wird
// nur über transform und opacity (achievement-legend.css), nur solange die Karte zu sehen ist, nie bei „Bewegung reduzieren“.

/** Eine Gruppe mit erreichter legendärer Stufe und eigenem Wappen - die zeigt die Banner-Karte. */
export function isLegendGroup(group) {
  if (!group?.scene_id || group.is_negative) return false;
  return (group.tiers || []).some((tier) => tier.earned && isLegendaryTier(tier));
}

const EMBERS = Array.from({ length: 9 }, (_, i) => i);

function LegendCard({ group, rarity = null, pins = null, share = null }) {
  const tier = (group.tiers || []).find((item) => item.earned && isLegendaryTier(item)) || group.tiers[0];
  const crest = useScene(group.scene_id, "legendary");
  const reduced = useReducedMotion();
  const ref = useRef(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const node = ref.current;
    const Observer = typeof window !== "undefined" ? window.IntersectionObserver : undefined;
    if (!node || typeof Observer !== "function") { setVisible(true); return undefined; }
    const observer = new Observer(([entry]) => setVisible(entry.isIntersecting), { rootMargin: "120px" });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  const glow = crest?.ray || "#FF6B5E";
  const flame = crest?.flames || ["#b3150c", "#ff5a2e", "#ffd27a"];
  const rare = groupRarity(rarity, group);
  const holders = Number(rare?.holders || 0);
  const retiredReason = group.retired ? (tier?.retired_reason || group.retired_reason) : null;
  return (
    <article
      ref={ref}
      className={`tls-legend md:col-span-2 ${visible && !reduced ? "is-live" : ""}`}
      style={{ "--lg": glow, "--lg-a": flame[0], "--lg-b": flame[1], "--lg-c": flame[2] }}
      data-testid={`achievement-legend-${group.code}`}
      data-scene={group.scene_id}
    >
      <span className="tls-legend__spin" aria-hidden="true" />
      <div className="tls-legend__card">
        <span className="tls-legend__fire" aria-hidden="true" />
        {/* Am PC trägt die rechte Seite das Wappen groß und leise - die Karte wirkt so nicht leer. */}
        {crest && <span className="tls-legend__watermark" aria-hidden="true" data-testid={`achievement-legend-watermark-${group.code}`}><CrestEmblem crest={crest} size={300} /></span>}
        <span className="tls-legend__embers" aria-hidden="true">
          {EMBERS.map((i) => <i key={i} style={{ "--i": i, left: `${8 + i * 10.5}%` }} />)}
        </span>
        <button
          type="button"
          className="tls-legend__medal tls-medal-hover"
          aria-label={`${tier?.name || group.name} feiern`}
          data-testid={`achievement-celebrate-${tier?.code}`}
          onClick={(event) => playAchievementTap(event.currentTarget, { ...tapAward(tier, group), scene_id: tier?.scene_id || group.scene_id })}
        >
          <ListBadge tier={tier} group={group} earned size={230} animate={visible} />
        </button>
        <div className="tls-legend__body min-w-0">
          <h3 className="tls-legend__title tls-wrap tls-wrap--title">{group.name}</h3>
          {group.description && <p className="tls-legend__text tls-wrap">{group.description}</p>}
          {tier?.reason_text && <p className="tls-legend__reason tls-wrap" data-testid={`achievement-reason-${tier.code}`}>{tier.reason_text}</p>}
          <div className="tls-legend__meta">
            {tier?.earned_at && <span>Verliehen am {fullDay(tier.earned_at)}</span>}
            {holders > 0 && <span>{holders === 1 ? "1 Person trägt ihn" : `${holders} Personen tragen ihn`}</span>}
            {Number(tier?.points || 0) > 0 && <span>+{tier.points} Pkt.</span>}
          </div>
          {group.retired && <p className="tls-legend__note" data-testid={`achievement-retired-${group.code}`}>{retiredText(retiredReason)}</p>}
          {tier && (pins || share) && <TierActions tier={tier} pins={pins} share={share} />}
        </div>
      </div>
    </article>
  );
}

// Die Vereins-Vitrine (#619) für alle, die (noch) nicht Mitglied sind.
function ClubShowcaseNote({ className = "" }) {
  return (
    <div className={`border border-honor/25 bg-honor/5 rounded-sm px-4 py-3 tls-type-small text-white/70 flex items-center gap-3 flex-wrap ${className}`} data-testid="club-showcase-note">
      <span className="flex-1 min-w-[16rem]">
        Diese Vitrine gehört dem Verein: die Stufen gibt es nur für Mitglieder – für Jahre im Rudel, die Mitgliedskarte, Vereinsabende und Ehrenamt.
      </span>
      <Link to="/membership/join" className="tls-btn tls-btn--secondary shrink-0 tls-type-label px-3 py-1.5 rounded-sm">
        Mitglied werden
      </Link>
    </div>
  );
}

/**
 * Eine aufgeklappte Kategorie der Erfolge-Seite (#1229): die Gruppen kommen erst beim Aufklappen vom Server und
 * werden erst dann gezeichnet - wahlweise die seltensten zuerst. Dazu die Vereins-Vitrine (Verein, für
 * Nicht-Mitglieder) und bei „Geheim“ die ?-Karte mit dem Zähler.
 */
export function AchievementCategoryGroups({ category, groups = [], rarity = null, sortBy = "category", hidden = null, clubTeaser = false }) {
  const ordered = sortBy === "rarity" ? sortGroupsByRarity(groups, rarity) : groups;
  const showHiddenCard = category === "hidden" && Boolean(hidden && Number(hidden.total || 0) > 0);
  if (!ordered.length && !showHiddenCard) {
    return (
      <div className="border border-dashed border-white/10 rounded-sm p-6 text-center tls-type-small text-white/50" data-testid={`achievement-category-${category}-empty`}>
        In dieser Kategorie gibt es noch keine Erfolge.
      </div>
    );
  }
  return (
    <div className="space-y-3" data-testid={`achievement-category-${category}-groups`} data-sort={sortBy}>
      {category === "club" && clubTeaser && <ClubShowcaseNote />}
      <div className="grid grid-cols-1 md:grid-cols-2 md:grid-flow-row-dense gap-3" data-testid="achievement-groups-grid">
        {ordered.map((group) => (isLegendGroup(group) ? <LegendCard key={group.code} group={group} rarity={rarity} /> : <GroupCard key={group.code} group={group} rarity={rarity} />))}
        {showHiddenCard && <HiddenSummaryCard hidden={hidden} />}
      </div>
    </div>
  );
}

// Die „?“-Karte (#619): geheime Gruppen zeigen ihren Namen erst nach der Freischaltung - hier steht nur,
// wie viele es gibt und wie viele die Person schon gefunden hat.
function HiddenSummaryCard({ hidden }) {
  const total = Number(hidden?.total || 0);
  const earned = Number(hidden?.earned || 0);
  const remaining = Math.max(total - earned, 0);
  // Siegel (#2741): je ungefundenem Geheimen nur Tipp und Finder-Anteil vom Server - nie Name, Code oder Beschreibung.
  const sealed = Array.isArray(hidden?.sealed) ? hidden.sealed : [];
  // Reduzierte Bewegung: der Rand pulsiert nicht und die Karte hebt sich nicht.
  const reduced = useReducedMotion();
  return (
    <motion.div
      data-testid="achievement-hidden-summary"
      data-pulse={reduced ? "off" : "on"}
      className={`border border-dashed border-[#A855F7]/40 rounded-sm bg-[#0F0A16] p-4 ${sealed.length ? "md:col-span-2" : ""}`}
      whileHover={reduced || sealed.length ? undefined : { y: -3 }}
      animate={reduced ? undefined : { borderColor: ["rgba(168,85,247,0.25)", "rgba(168,85,247,0.6)", "rgba(168,85,247,0.25)"] }}
      transition={reduced ? undefined : { duration: 6, repeat: Infinity, ease: "easeInOut" }}
    >
      <div className="flex items-center gap-4">
        <div className="w-12 h-12 rounded-sm flex items-center justify-center border border-[#A855F7]/40 bg-[#A855F7]/10 shrink-0">
          <CircleHelp className="w-6 h-6 text-[#c084fc]" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <div className="tls-type-card">Geheim</div>
            <span className="tls-type-label px-1.5 py-0.5 rounded-sm border border-[#A855F7]/50 text-[#c084fc]" data-testid="achievement-hidden-count">
              {earned} von {total} gefunden
            </span>
          </div>
          <div className="mt-1 tls-type-small text-white/60">
            {remaining === 0
              ? "Alle gefunden. Du kennst jede Ecke dieser Seite."
              : `${remaining === total ? "Sie zeigen sich erst, wenn du sie gefunden hast" : `${remaining} warten noch`} – zu ungewöhnlichen Zeiten, an ungewöhnlichen Orten, mit ungewöhnlichen Zahlen.`}
          </div>
        </div>
      </div>
      {sealed.length > 0 && (
        <ul className="mt-4 grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-2" data-testid="achievement-seals" aria-label="Noch nicht gefundene geheime Erfolge">
          {sealed.map((seal, index) => <SealTile key={`${index}-${seal.hint || ""}`} seal={seal} />)}
        </ul>
      )}
    </motion.div>
  );
}

// Das Siegel ruht; beim Überfahren (nur mit Zeiger) oder Antippen kreisen ein paar Sekunden die Runen (scenes.css).
const SEAL_AWAKE_MS = 4000;

function SealButton() {
  const [awake, setAwake] = useState(false);
  useEffect(() => {
    if (!awake) return undefined;
    const timer = setTimeout(() => setAwake(false), SEAL_AWAKE_MS);
    return () => clearTimeout(timer);
  }, [awake]);
  return (
    <button type="button" className="tls-seal-wake shrink-0 rounded-full" onClick={() => setAwake(true)} aria-label="Siegel antippen" data-testid="achievement-seal-wake">
      <Badge material="hidden" earned={false} size={64} className={awake ? "is-awake" : ""} title="Geheimer Erfolg, noch nicht gefunden" />
    </button>
  );
}

// Ein Siegel (#2741): „???“ statt eines Namens, darunter der Tipp und wie viele ihn schon gefunden haben.
function SealTile({ seal }) {
  return (
    <li className="flex items-start gap-3 rounded-sm border border-[#A855F7]/20 bg-black/25 p-3 min-w-0" data-testid="achievement-seal">
      <SealButton />
      <div className="min-w-0 flex-1">
        <div className="tls-type-card tracking-[0.3em] text-[#d9c2ff]" aria-hidden="true">???</div>
        <span className="sr-only">Geheimer Erfolg</span>
        {seal.hint && (
          <p className="mt-1 tls-type-small text-white/80 tls-wrap" data-testid="achievement-seal-hint">
            <span className="sr-only">Tipp: </span>{seal.hint}
          </p>
        )}
        <p className="mt-1 tls-type-small text-white/60 tabular-nums" data-testid="achievement-seal-rarity">
          {Number(seal.found_percent || 0) > 0 ? `${formatPercent(seal.found_percent)} haben ihn gefunden` : "Noch niemand hat ihn gefunden"}
        </p>
      </div>
    </li>
  );
}

// Nicht mehr erreichbar (#2339): sieht nur, wer den Erfolg hat - der Hinweis sagt, warum er nicht mehr mitzählt. Der
// Grund steht sichtbar in der aufgeklappten Karte und hängt per aria-describedby am Hinweis (Review N4).
function retiredText(reason) {
  return reason ? `Nicht mehr erreichbar: ${reason} Zählt nicht in „x von y“.` : "Nicht mehr erreichbar – zählt nicht in „x von y“.";
}

function RetiredChip({ reason, testId, describedBy }) {
  return (
    <span
      className="tls-type-label px-1.5 py-0.5 rounded-sm border border-white/15 text-white/45"
      title={retiredText(reason)}
      aria-describedby={describedBy}
      data-testid={testId}
    >
      Nicht mehr erreichbar
    </span>
  );
}

function RetiredReason({ reason, id, testId }) {
  return (
    <div id={id} className="mt-1 tls-type-small text-white/45" data-testid={testId}>
      {retiredText(reason)}
    </div>
  );
}

function GroupCard({ group, earnedOnly = false, filtered = false, rarity = null, pins = null, share = null }) {
  const [open, setOpen] = useState(false);
  // Nach Rang, dann Level (#2739): Bronze und Silber teilen sich ein altes Level - oben steht die höhere Stufe.
  const byRank = (a, b) => (Number(a.rank || 0) - Number(b.rank || 0)) || (Number(a.level || 0) - Number(b.level || 0));
  const earnedTiers = group.tiers.filter(t => t.earned).sort((a, b) => byRank(b, a));
  const lockedTiers = group.tiers.filter(t => !t.earned).sort(byRank);
  const highest = earnedTiers[0]; // top tier achieved
  const nextLocked = earnedOnly ? null : lockedTiers[0];
  const hasAny = earnedTiers.length > 0;
  const accent = groupAccent(group);
  const isNegative = Boolean(group.is_negative || group.category === "negative");
  // Gefundene Geheime pulsieren nicht: ihr altes Level (5) ist kein Rang. Bei reduzierter Bewegung pulsiert keine Karte.
  const reduced = useReducedMotion();
  const prestige = !reduced && hasAny && !isNegative && highest?.level >= 4 && highest?.material !== "hidden";
  const lockedPulse = !reduced && !earnedOnly && !hasAny && !isNegative && Number(nextLocked?.percent || 0) >= 80;
  const highestLabel = highest ? levelLabel(highest.level, group, highest) : "";
  const rare = !isNegative ? groupRarity(rarity, group) : null;
  const groupRetiredReason = group.retired ? (group.tiers.find((t) => t.retired_reason)?.retired_reason || group.retired_reason) : null;
  // Mehrere Stufen: der Pfad (#2739) - aufgeklappt über die ganze Breite des Rasters. Eine Stufe und Geheim / Fun: kompakt.
  const usesPath = !isNegative && group.tiers.length > 1;
  const layoutTransition = reduced ? { duration: 0 } : CARD_LAYOUT;

  return (
    <motion.div
      layout
      data-testid={`achievement-group-${group.code}`}
      className={`min-w-0 border rounded-sm bg-[#0F0F10] transition-all ${open && usesPath ? "md:col-span-2" : ""} ${hasAny ? "border-white/15" : "border-white/5"} ${isNegative ? "bg-[#120A0A]" : ""} ${hasAny && !isNegative && isLegendaryTier(highest) ? "tls-achievement-card-legendary" : ""}`}
      style={hasAny ? { boxShadow: `inset 0 0 0 1px ${accent}22` } : undefined}
      data-pulse={prestige || lockedPulse ? "on" : "off"}
      whileHover={reduced || open ? undefined : { y: -3 }}
      animate={prestige
        ? { boxShadow: [`inset 0 0 0 1px ${accent}22`, `inset 0 0 0 1px ${accent}55, 0 0 22px ${accent}18`, `inset 0 0 0 1px ${accent}22`] }
        : lockedPulse
          ? { borderColor: ["rgba(255,255,255,0.05)", `${accent}33`, "rgba(255,255,255,0.05)"] }
          : undefined}
      // Das Pulsieren wiederholt sich endlos - das Umlegen über zwei Spalten (Pfad, #2739) darf das nicht erben, sonst
      // schwingt die Karte ewig zwischen schmal und breit.
      transition={prestige
        ? { boxShadow: { duration: 3.2, repeat: Infinity, ease: "easeInOut" }, layout: layoutTransition }
        : lockedPulse
          ? { borderColor: { duration: 5.5, repeat: Infinity, ease: "easeInOut" }, layout: layoutTransition }
          : { layout: layoutTransition }}
    >
      {/* Header — tap to expand. Die Medaille der höchsten erreichten Stufe feiert beim Antippen (#2763): sie liegt als
          eigener Button über ihrem Platz im Kopf (ein Button im Button wäre kein gültiges HTML), der Kopf klappt dabei nicht auf. */}
      <div className="relative">
      <button
        type="button"
        onClick={() => setOpen(v => !v)}
        className="w-full flex items-center gap-4 p-4 text-left hover:bg-white/[0.02] transition"
      >
        {hasAny
          ? <span className="inline-flex shrink-0 w-14 h-14" aria-hidden="true" />
          : <ListBadge tier={nextLocked || group.tiers[0]} group={group} earned={false} size="lg" percent={isNegative ? 0 : Number(nextLocked?.percent || 0)} />}
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <div className="tls-type-card tls-wrap tls-wrap--title">{group.name}</div>
            {hasAny && (
              <span
                className="tls-type-label px-1.5 py-0.5 rounded-sm border"
                style={{ color: medalTextColor(tierMaterial(highest, group)), borderColor: `${medalTextColor(tierMaterial(highest, group))}55` }}
                data-testid={`achievement-level-${group.code}`}
              >
                {isNegative ? "Geheim" : highestLabel}
              </span>
            )}
            {!earnedOnly && !hasAny && nextLocked && (
              <span className="tls-type-label px-1.5 py-0.5 rounded-sm border border-white/10 text-white/50" data-testid={`achievement-locked-${group.code}`}>
                Gesperrt
              </span>
            )}
            {group.member_only && !isNegative && (
              <span className="tls-type-label px-1.5 py-0.5 rounded-sm border border-honor/35 text-honor/85">
                Verein
              </span>
            )}
            {group.retired && (
              <>
                <RetiredChip reason={groupRetiredReason} testId={`achievement-retired-${group.code}`} describedBy={`achievement-retired-reason-${group.code}`} />
                <span id={`achievement-retired-reason-${group.code}`} className="sr-only">{retiredText(groupRetiredReason)}</span>
              </>
            )}
          </div>
          <div className="mt-1 tls-type-small text-white/55 tls-wrap">{group.description}</div>
          {rare?.top && (
            <div className="mt-1 tls-type-small text-quiet tabular-nums" data-testid={`achievement-rarity-${group.code}`}>
              <span style={{ color: accent }}>{formatPercent(rare.top.percent)}</span> haben {rare.top.material_name || "die höchste Stufe"}
              {Number(rare.holders || 0) > 0 && <span className="text-white/30"> · {rare.holders} mit mindestens einer Stufe</span>}
            </div>
          )}
          {/* Compact progress hint when nothing earned yet */}
          {!earnedOnly && !isNegative && !hasAny && nextLocked && nextLocked.target > 0 && nextLocked.condition_status !== "planned" && (
            <div className="mt-2 flex items-center gap-2">
              <div className="flex-1 h-1 bg-white/5 rounded-sm overflow-hidden max-w-[200px]">
                <div className={`h-full ${nextLocked.percent >= 80 ? "tls-near-fill" : ""}`} style={{ width: `${nextLocked.percent}%`, backgroundColor: accent, color: accent }} />
              </div>
              <span className="tls-type-small text-quiet tabular-nums">{nextLocked.current}/{nextLocked.target}</span>
              {nextLocked.percent >= 80 && (
                <span className="tls-near-chip tls-type-label shrink-0" style={{ color: accent }}>Fast geschafft!</span>
              )}
            </div>
          )}
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <span className="tls-type-label text-quiet hidden sm:inline">
            {earnedOnly ? group.earned_count : (isNegative ? `${group.earned_count} geheim` : `${group.earned_count}/${group.tier_count}`)}
          </span>
          <ChevronDown className={`w-4 h-4 text-white/40 transition-transform ${open ? "rotate-180" : ""}`} />
        </div>
      </button>
      {hasAny && (
        <MedalTap award={tapAward(highest, group)} testId={`achievement-group-medal-${group.code}`} className="absolute left-4 top-1/2 -mt-7">
          <ListBadge tier={highest} group={group} earned size="lg" animate={prestige} />
        </MedalTap>
      )}
      </div>

      {/* Expandable Tier List */}
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.18 }}
            className="overflow-hidden"
          >
            <div className={`border-t border-white/5 ${usesPath ? "py-4" : "px-4 py-3 space-y-2"}`} data-testid={`achievement-group-${group.code}-tiers`}>
              {usesPath
                ? <TierPath group={group} earnedOnly={earnedOnly} filtered={filtered} rarity={rarity} pins={pins} share={!group.member_only ? share : null} />
                : group.tiers.map((t) => <TierCompact key={t.code} tier={t} group={group} accent={accent} isNegative={isNegative} rarityPercent={!isNegative ? rarity?.tiers?.[t.code] : undefined} pins={!isNegative ? pins : null} share={!isNegative && !group.member_only ? share : null} />)}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Erfolge neu, Stufe 1 (#2739): statt sieben gleicher Zeilen „8/25 … 8/2500“ ein Pfad wie in der abgenommenen Demo
// (Variante A): oben „Nächste Stufe … noch X“ mit Balken, darunter die Medaillen auf einer Linie, die sich in den
// Materialfarben füllt, je Stufe Material, Schwelle und Datum bzw. „offen“; die gewählte Stufe als Detailkarte mit
// Anheften und Teilen, darunter der Verlauf (das Neueste oben). Gruppen mit einer Stufe und Geheim / Fun bleiben kompakt.

/** Der Tag einer Vergabe mit Jahr: „Sa 31. Oktober 2026“ (Monat österreichisch, „Jänner“). */
export function fullDay(value) {
  const text = formatWhen(value, { time: false, relative: false });
  const year = viennaDay(value)?.slice(0, 4);
  return text && year && !text.endsWith(year) ? `${text} ${year}` : text;
}

/**
 * Das Material einer Stufe - Altdaten ohne `material` leiten es wie das Abzeichen aus dem Level ab (Review #2739), damit
 * Linie, Etiketten und Animation zur gezeichneten Medaille passen statt ins Vereinsblau zu fallen.
 */
export function tierMaterial(tier, group) {
  return lookFor(tier?.material, tier?.level, { special: Boolean(group?.is_special || group?.category === "special"), negative: Boolean(group?.is_negative) }).key;
}

function tierTone(tier, group) {
  const key = tierMaterial(tier, group);
  return MEDAL_TONES[key]?.base || MATERIAL_LOOKS[key]?.rim || tierColor(tier);
}

const measurable = (tier) => Number(tier?.target || 0) > 0 && !tier?.manual_only && tier?.condition_status !== "planned";
const missing = (tier) => Math.max(0, Number(tier?.target || 0) - Number(tier?.current || 0));
const number = (value) => Number(value || 0).toLocaleString("de-DE");

/**
 * Wie weit der Weg zur nächsten Stufe ist (0–1): ab der Schwelle der letzten erreichten Stufe gerechnet, wie in der
 * Demo. Stufen-Gruppen mit eigenem Zähler je Stufe (Tage, Server) zählen ab null. `stepStart` ist dieser Anfang - der Balken
 * nimmt ihn als aria-valuemin, damit er nie über dem aktuellen Wert liegt.
 */
export function stepStart(previous, next) {
  const target = Number(next?.target || 0);
  const current = Number(next?.current || 0);
  const before = Number(previous?.target || 0);
  return previous && before < target && current >= before ? before : 0;
}

export function stepFraction(previous, next) {
  if (!next || !measurable(next)) return 0;
  const target = Number(next.target);
  const from = stepStart(previous, next);
  return Math.max(0, Math.min(1, (Number(next.current || 0) - from) / (target - from)));
}

/** Stand des Pfads: erreichte Stufen, die nächste offene, Füllung der Linie (0–1) und die vorgewählte Stufe. */
export function pathState(tiers) {
  const n = tiers.length;
  let last = -1;
  tiers.forEach((tier, index) => { if (tier.earned) last = index; });
  const nextIndex = tiers.findIndex((tier, index) => !tier.earned && index > last);
  const next = nextIndex >= 0 ? tiers[nextIndex] : null;
  const frac = next && nextIndex === last + 1 ? stepFraction(tiers[last], next) : 0;
  const fill = last < 0 || n < 2 ? 0 : Math.min(1, (last + frac) / (n - 1));
  return { last, nextIndex, next, frac, fill, selected: last >= 0 ? last : Math.max(0, nextIndex) };
}

function TierActions({ tier, pins, share }) {
  const pinned = Boolean(pins && (pins.codes || []).includes(tier.code));
  const pinFull = Boolean(pins && !pinned && (pins.codes || []).length >= (pins.max || 6));
  const canPin = Boolean(pins && tier.earned);
  const shareId = share && tier.earned && !tier.member_only ? share.ids?.[tier.code] : null;
  if (!canPin && !shareId) return null;
  return (
    <div className="flex flex-wrap gap-2 justify-start sm:justify-end">
      {canPin && (
        <button
          type="button"
          onClick={() => pins.onToggle(tier.code)}
          disabled={pinFull}
          aria-pressed={pinned}
          aria-label={pinned ? `${tier.name} lösen` : `${tier.name} anheften`}
          title={pinned ? "Vom Profil lösen" : pinFull ? `Höchstens ${pins.max || 6} angeheftet` : "Im Profil anheften"}
          data-testid={`achievement-pin-${tier.code}`}
          className={`tls-path__action ${pinned ? "tls-path__action--pinned" : ""}`}
        >
          {pinned ? <PinOff className="w-3.5 h-3.5" /> : <Pin className="w-3.5 h-3.5" />}
          {pinned ? "Angeheftet" : "Anheften"}
        </button>
      )}
      {shareId && (
        <button
          type="button"
          onClick={() => share.onShare({ awardId: shareId, tier })}
          aria-label={`${tier.name} teilen`}
          title="Teilen-Karte öffnen oder Link kopieren"
          data-testid={`achievement-share-${tier.code}`}
          className="tls-path__action"
        >
          <Share2 className="w-3.5 h-3.5" /> Teilen
        </button>
      )}
    </div>
  );
}

// Was eine offene Stufe noch braucht - oder warum es keinen Zähler gibt.
function OpenNote({ tier }) {
  if (tier.earned) return null;
  if (tier.manual_only) return <div className="mt-1 tls-type-label text-quiet">Wird manuell vergeben</div>;
  if (tier.condition_status === "planned") return <div className="mt-1 tls-type-label text-quiet">Automatisierung geplant</div>;
  if (tier.hint) return <div className="mt-1 tls-type-small text-white/65">{tier.hint}</div>;
  return null;
}

function TierChips({ tier, group }) {
  return (
    <>
      {tier.member_only && <span className="tls-type-label px-1.5 py-0.5 rounded-sm border border-honor/35 text-honor/85">Verein</span>}
      {tier.condition_status === "planned" && !tier.earned && <span className="tls-type-label px-1.5 py-0.5 rounded-sm border border-white/10 text-quiet">geplant</span>}
      {tier.retired && !group?.retired && <RetiredChip reason={tier.retired_reason} testId={`achievement-retired-${tier.code}`} describedBy={`achievement-tier-retired-reason-${tier.code}`} />}
    </>
  );
}

function TierDetail({ tier, group, label, rarityPercent, pins, share }) {
  const hasRarity = rarityPercent !== undefined && rarityPercent !== null;
  const color = tier.earned ? tierTone(tier, group) : "rgba(255,255,255,0.2)";
  return (
    <div className="tls-path__detail" style={{ "--tls-path-acc": color }} data-testid={`achievement-detail-${tier.code}`}>
      <div className="min-w-0">
        <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
          <span className="tls-type-label" style={{ color: medalTextColor(tierMaterial(tier, group), { earned: tier.earned }) }}>{label}</span>
          <h4 className="tls-type-card tls-wrap">{tier.name}</h4>
          <TierChips tier={tier} group={group} />
        </div>
        <p className="mt-1 tls-type-small text-white/65 tls-wrap">
          {tier.description}
          {!tier.earned && measurable(tier) && ` Noch ${number(missing(tier))}.`}
        </p>
        {tier.retired && <RetiredReason reason={tier.retired_reason} id={`achievement-tier-retired-reason-${tier.code}`} testId={`achievement-tier-retired-reason-${tier.code}`} />}
        <OpenNote tier={tier} />
      </div>
      <div className="tls-path__detail-side">
        <span className="tls-path__points tabular-nums">+{tier.points} Pkt.</span>
        <span className="tls-type-label text-quiet tabular-nums" data-testid={`achievement-date-${tier.code}`}>
          {tier.earned ? (tier.earned_at ? fullDay(tier.earned_at) : "Erreicht") : "Noch offen"}
        </span>
        {hasRarity && (
          <span className="tls-type-label text-quiet tabular-nums" data-testid={`achievement-tier-rarity-${tier.code}`}>{formatPercent(rarityPercent)} haben das</span>
        )}
        <TierActions tier={tier} pins={pins} share={share} />
      </div>
    </div>
  );
}

/**
 * „Alle N Stufen geschafft“ stimmt nur, wenn wirklich alle Stufen der Gruppe da sind (Review #2739): nicht bei geheimen
 * oder nicht mehr erreichbaren Gruppen (der Server schickt dort nur Erhaltenes), nicht bei Gruppen der Leitung (wer sie
 * nicht ganz sieht, bekommt nur Erhaltenes) und nicht, solange ein Filter Stufen ausblendet.
 */
export function showsAllDone(group, tiers, { filtered = false } = {}) {
  if (filtered || group?.hidden || group?.retired || group?.staff_only) return false;
  return tiers.length > 0 && tiers.every((tier) => tier.earned);
}

function NextStep({ group, tiers, state, filtered = false }) {
  const { next, last, frac } = state;
  if (!next) {
    const top = tiers[tiers.length - 1];
    if (!showsAllDone(group, tiers, { filtered })) return null;
    return (
      <div className="tls-path__done tls-type-small text-white/70" data-testid={`achievement-path-done-${group.code}`}>
        Alle {tiers.length} Stufen geschafft – <b style={{ color: medalTextColor(tierMaterial(top, group)) }}>{levelLabel(top.level, group, top)}</b>.
      </div>
    );
  }
  const label = levelLabel(next.level, group, next);
  const from = stepStart(last >= 0 ? tiers[last] : null, next);
  return (
    <div className="tls-path__next" data-testid={`achievement-next-${group.code}`}>
      <div className="tls-path__next-line">
        <span className="tls-type-small text-white/80">
          Nächste Stufe: <b style={{ color: medalTextColor(tierMaterial(next, group)) }}>{label}</b> · {next.name}
          {measurable(next) && !next.hint && <> · noch <b className="text-white">{number(missing(next))}</b></>}
          {next.hint && <> · {next.hint}</>}
          {next.manual_only && <> · wird manuell vergeben</>}
          {!next.manual_only && next.condition_status === "planned" && <> · Automatisierung geplant</>}
        </span>
        <span className="tls-type-label text-quiet tabular-nums">
          {measurable(next) ? `${number(next.current)} / ${number(next.target)} · ` : ""}+{next.points} Pkt.
        </span>
      </div>
      {measurable(next) && (
        <div
          className="tls-path__meter"
          role="progressbar"
          aria-label={`Fortschritt zu ${next.name}`}
          aria-valuemin={from}
          aria-valuemax={Number(next.target)}
          aria-valuenow={Number(next.current || 0)}
          style={{ "--tls-path-p": frac }}
        >
          <i />
        </div>
      )}
    </div>
  );
}

function TierPath({ group, earnedOnly = false, filtered = false, rarity = null, pins = null, share = null }) {
  const tiers = group.tiers;
  const state = pathState(tiers);
  const [selected, setSelected] = useState(state.selected);
  const [drawn, setDrawn] = useState(false);
  const scroller = useRef(null);
  const nodes = useRef([]);
  const reduced = useReducedMotion();
  const index = Math.min(selected, tiers.length - 1);
  const current = tiers[index];

  // Die Linie zeichnet sich beim Aufklappen nach; am Handy rückt die gewählte Stufe in die Mitte des Pfads.
  useEffect(() => {
    const frame = typeof window !== "undefined" && window.requestAnimationFrame ? window.requestAnimationFrame(() => setDrawn(true)) : null;
    if (frame === null) setDrawn(true);
    const box = scroller.current;
    const node = nodes.current[state.selected];
    if (box && node && box.scrollWidth > box.clientWidth) box.scrollLeft = Math.max(0, node.offsetLeft - (box.clientWidth - node.offsetWidth) / 2);
    return () => { if (frame !== null) window.cancelAnimationFrame(frame); };
    // Nur beim Aufklappen - nicht bei jeder Auswahl.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const stops = tiers.map((tier, i) => `${tierTone(tier, group)} ${tiers.length > 1 ? Math.round((100 * i) / (tiers.length - 1)) : 0}%`).join(", ");
  const history = tiers.filter((tier) => tier.earned).sort((a, b) => String(b.earned_at || "").localeCompare(String(a.earned_at || "")));

  return (
    <div className="tls-path" data-testid={`achievement-path-${group.code}`}>
      {!earnedOnly && <NextStep group={group} tiers={tiers} state={state} filtered={filtered} />}
      <div className="tls-path__scroll" ref={scroller} data-testid={`achievement-path-scroll-${group.code}`}>
        <div className="tls-path__track" style={{ "--tls-path-n": tiers.length }}>
          <span className="tls-path__line" aria-hidden="true" />
          <span
            className="tls-path__fill"
            aria-hidden="true"
            data-fill={state.fill.toFixed(3)}
            style={{ "--tls-path-f": drawn || reduced ? state.fill : 0, backgroundImage: `linear-gradient(90deg, ${stops})` }}
          />
          {tiers.map((tier, i) => {
            const label = levelLabel(tier.level, group, tier);
            const when = tier.earned ? (tier.earned_at ? formatWhen(tier.earned_at, { time: false }) : "erreicht") : "offen";
            return (
              <button
                key={tier.code}
                ref={(el) => { nodes.current[i] = el; }}
                type="button"
                className="tls-path__node tls-medal-hover"
                style={{ "--i": i }}
                aria-current={index === i ? "step" : undefined}
                aria-label={`${label}, ${tier.name}${measurable(tier) ? `, ab ${number(tier.target)}` : ""}${tier.earned ? (tier.earned_at ? `, erreicht ${fullDay(tier.earned_at)}` : ", erreicht, Datum unbekannt") : ", offen"}`}
                data-testid={`achievement-tier-${tier.code}`}
                data-earned={tier.earned ? "true" : "false"}
                onClick={(event) => {
                  setSelected(i);
                  // Antippen einer erreichten Medaille: ihre kurze Animation in der Ebene über der Seite.
                  if (tier.earned) playAchievementTap(event.currentTarget, tapAward(tier, group));
                }}
              >
                <span className="tls-path__medal">
                  <ListBadge tier={tier} group={group} earned={tier.earned} size={80} animate={tier.earned} percent={i === state.nextIndex && measurable(tier) ? Math.max(1, Math.round(state.frac * 100)) : 0} />
                </span>
                <span className="tls-path__mat tls-type-label" style={{ color: medalTextColor(tierMaterial(tier, group), { earned: tier.earned }) }}>{label}</span>
                {measurable(tier) && <span className="tls-path__at tabular-nums">{number(tier.target)}</span>}
                <span className={`tls-path__date tabular-nums ${tier.earned ? "" : "is-open"}`}>{when}</span>
              </button>
            );
          })}
        </div>
      </div>
      {/* Der Live-Bereich bleibt stehen, nur sein Inhalt wechselt - so liest ein Screenreader die neue Stufe vor. */}
      <div aria-live="polite" data-testid={`achievement-detail-live-${group.code}`}>
        <TierDetail
          key={current.code}
          tier={current}
          group={group}
          label={levelLabel(current.level, group, current)}
          rarityPercent={rarity?.tiers?.[current.code]}
          pins={pins}
          share={share}
        />
      </div>
      {history.length > 0 && (
        <div className="tls-path__history" data-testid={`achievement-history-${group.code}`}>
          <span className="tls-type-label text-quiet">Verlauf</span>
          <ol>
            {history.map((tier) => (
              <li key={tier.code} style={{ "--tls-path-acc": tierTone(tier, group) }} data-testid={`achievement-history-${tier.code}`}>
                <span className="tls-path__dot" aria-hidden="true" />
                <span className="tls-type-label" style={{ color: medalTextColor(tierMaterial(tier, group)) }}>{levelLabel(tier.level, group, tier)}</span>
                <span className="min-w-0 tls-wrap">{tier.earned_at ? fullDay(tier.earned_at) : "Datum unbekannt"}</span>
                <span className="tls-type-label text-quiet tabular-nums">+{tier.points}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}

// Eine Stufe für sich (Gruppen mit einer Stufe, Geheim / Fun): kompakt in einer Karte.
function TierCompact({ tier, group, accent, isNegative = false, rarityPercent, pins = null, share = null }) {
  const label = isNegative ? "Geheim" : levelLabel(tier.level, group, tier);
  const hasRarity = rarityPercent !== undefined && rarityPercent !== null;
  const color = tier.earned ? tierTone(tier, group) : "rgba(255,255,255,0.12)";
  return (
    <div data-testid={`achievement-tier-${tier.code}`} className="tls-path__compact" style={{ "--tls-path-acc": color }}>
      {tier.earned ? (
        <button type="button" className="tls-path__compact-medal tls-medal-hover" aria-label={tapLabel(tapAward(tier, group), tier.name)} title="Antippen" data-testid={`achievement-celebrate-${tier.code}`} onClick={(event) => playAchievementTap(event.currentTarget, tapAward(tier, group))}>
          <ListBadge tier={tier} group={group} earned size={64} animate />
        </button>
      ) : (
        <span className="tls-path__compact-medal">
          <ListBadge tier={tier} group={group} earned={false} size={64} percent={Number(tier.percent || 0)} />
        </span>
      )}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="tls-type-label" style={{ color: isNegative ? tierColor(tier) : medalTextColor(tierMaterial(tier, group), { earned: tier.earned }) }}>{label}</span>
          <span className={`tls-type-small font-semibold tls-wrap ${tier.earned ? "text-white" : "text-white/70"}`}>{tier.name}</span>
          <TierChips tier={tier} group={group} />
        </div>
        <div className="tls-type-small text-white/65 mt-0.5 tls-wrap">{tier.description}</div>
        {tier.retired && <RetiredReason reason={tier.retired_reason} id={`achievement-tier-retired-reason-${tier.code}`} testId={`achievement-tier-retired-reason-${tier.code}`} />}
        {!tier.earned && measurable(tier) && (
          <div className="mt-1.5 flex items-center gap-2">
            <div className="tls-path__meter tls-path__meter--small flex-1" role="progressbar" aria-label={`Fortschritt zu ${tier.name}`} aria-valuemin={0} aria-valuemax={Number(tier.target)} aria-valuenow={Number(tier.current || 0)} style={{ "--tls-path-p": Math.min(1, Number(tier.percent || 0) / 100), "--tls-path-bar": accent }}>
              <i />
            </div>
            <span className="tls-type-small text-quiet tabular-nums">{tier.current}/{tier.target}</span>
            {tier.percent >= 80 && <span className="tls-near-chip tls-type-label shrink-0" style={{ color: accent }}>Fast geschafft!</span>}
          </div>
        )}
        <OpenNote tier={tier} />
      </div>
      <div className="shrink-0 text-right grid justify-items-end gap-1">
        <span className="tls-type-label text-white/70 tabular-nums">+{tier.points} Pkt.</span>
        {tier.earned && tier.earned_at && <span className="tls-type-label text-quiet" data-testid={`achievement-date-${tier.code}`}>{fullDay(tier.earned_at)}</span>}
        {hasRarity && <span className="tls-type-label text-quiet tabular-nums" data-testid={`achievement-tier-rarity-${tier.code}`}>{formatPercent(rarityPercent)} haben das</span>}
        <TierActions tier={tier} pins={pins} share={share} />
      </div>
    </div>
  );
}
