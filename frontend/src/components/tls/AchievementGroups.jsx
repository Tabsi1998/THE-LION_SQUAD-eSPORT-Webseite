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
 * Seit #618 zeigen die Zeilen das Abzeichen (Material, Rang-Kerben, Motiv; Silhouette mit Fortschrittsring).
 * Seit #619: Seltenheit je Gruppe und Stufe („4,2 % haben Diamant“), Sortierung nach Seltenheit,
 * die „?“-Karte mit dem Zähler für geheime Gruppen und die Vitrine „Für Vereinsmitglieder“;
 * im eigenen Profil Filter (Material, Status), das Anheften einzelner Stufen und „Teilen“ je Vergabe.
 */
import { useState } from "react";
import { Link } from "react-router-dom";
import { motion, AnimatePresence } from "framer-motion";
import { ChevronDown, CircleHelp, Pin, PinOff, Share2 } from "lucide-react";
import { AchievementIcon } from "@/components/tls/AchievementIcon";
import { Badge } from "@/components/achievements/Badge";
import { useReducedMotion } from "@/hooks/useLiveChanges";
import { formatWhen } from "@/lib/datetime";

import { ROLE_COLORS } from "@/lib/categoryColors";
const LEVEL_META = {
  1: { name: "Bronze",   color: "#CD7F32" },
  2: { name: "Silber",   color: "#C0C0C0" },
  3: { name: "Gold",     color: ROLE_COLORS.honor },
  4: { name: "Platin",   color: "#23AAE1" },
  5: { name: "Legendär", color: "#FF3B30" },
};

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
      />
    </span>
  );
}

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
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {ordered.map((g) => <GroupCard key={g.code} group={g} earnedOnly={earnedOnly} rarity={rarity} pins={pins} share={share} />)}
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
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {byCat[cat].map(g => <GroupCard key={g.code} group={g} earnedOnly={earnedOnly} rarity={rarity} pins={pins} share={share} />)}
              {cat === "hidden" && showHiddenCard && <HiddenSummaryCard hidden={hidden} />}
            </div>
          </section>
        );
      })}
    </div>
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
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {ordered.map((group) => <GroupCard key={group.code} group={group} rarity={rarity} />)}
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
  // Reduzierte Bewegung: der Rand pulsiert nicht und die Karte hebt sich nicht.
  const reduced = useReducedMotion();
  return (
    <motion.div
      data-testid="achievement-hidden-summary"
      data-pulse={reduced ? "off" : "on"}
      className="border border-dashed border-[#A855F7]/40 rounded-sm bg-[#0F0A16] p-4 flex items-center gap-4"
      whileHover={reduced ? undefined : { y: -3 }}
      animate={reduced ? undefined : { borderColor: ["rgba(168,85,247,0.25)", "rgba(168,85,247,0.6)", "rgba(168,85,247,0.25)"] }}
      transition={reduced ? undefined : { duration: 6, repeat: Infinity, ease: "easeInOut" }}
    >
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
        <div className="mt-1 tls-type-small text-white/55">
          {remaining === 0
            ? "Alle gefunden. Du kennst jede Ecke dieser Seite."
            : `${remaining === total ? "Sie zeigen sich erst, wenn du sie gefunden hast" : `${remaining} warten noch`} – zu ungewöhnlichen Zeiten, an ungewöhnlichen Orten, mit ungewöhnlichen Zahlen.`}
        </div>
      </div>
    </motion.div>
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

function GroupCard({ group, earnedOnly = false, rarity = null, pins = null, share = null }) {
  const [open, setOpen] = useState(false);
  const earnedTiers = group.tiers.filter(t => t.earned).sort((a, b) => b.level - a.level);
  const lockedTiers = group.tiers.filter(t => !t.earned).sort((a, b) => a.level - b.level);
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

  return (
    <motion.div
      layout
      data-testid={`achievement-group-${group.code}`}
      className={`border rounded-sm bg-[#0F0F10] transition-all ${hasAny ? "border-white/15" : "border-white/5"} ${isNegative ? "bg-[#120A0A]" : ""} ${hasAny && !isNegative && isLegendaryTier(highest) ? "tls-achievement-card-legendary" : ""}`}
      style={hasAny ? { boxShadow: `inset 0 0 0 1px ${accent}22` } : undefined}
      data-pulse={prestige || lockedPulse ? "on" : "off"}
      whileHover={reduced ? undefined : { y: -3 }}
      animate={prestige
        ? { boxShadow: [`inset 0 0 0 1px ${accent}22`, `inset 0 0 0 1px ${accent}55, 0 0 22px ${accent}18`, `inset 0 0 0 1px ${accent}22`] }
        : lockedPulse
          ? { borderColor: ["rgba(255,255,255,0.05)", `${accent}33`, "rgba(255,255,255,0.05)"] }
          : undefined}
      transition={prestige
        ? { duration: 3.2, repeat: Infinity, ease: "easeInOut" }
        : lockedPulse
          ? { duration: 5.5, repeat: Infinity, ease: "easeInOut" }
          : undefined}
    >
      {/* Header — tap to expand */}
      <button
        type="button"
        onClick={() => setOpen(v => !v)}
        className="w-full flex items-center gap-4 p-4 text-left hover:bg-white/[0.02] transition"
      >
        {hasAny
          ? <ListBadge tier={highest} group={group} earned size="lg" animate={prestige} />
          : <ListBadge tier={nextLocked || group.tiers[0]} group={group} earned={false} size="lg" percent={isNegative ? 0 : Number(nextLocked?.percent || 0)} />}
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <div className="tls-type-card tls-wrap tls-wrap--title">{group.name}</div>
            {hasAny && (
              <span
                className="tls-type-label px-1.5 py-0.5 rounded-sm border"
                style={{ color: tierColor(highest), borderColor: tierColor(highest) + "55" }}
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
            <div className="border-t border-white/5 px-4 py-3 space-y-2" data-testid={`achievement-group-${group.code}-tiers`}>
              {group.tiers.map(t => <TierRow key={t.code} tier={t} group={group} accent={accent} isNegative={isNegative} rarityPercent={!isNegative ? rarity?.tiers?.[t.code] : undefined} pins={!isNegative ? pins : null} share={!isNegative && !group.member_only ? share : null} />)}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}

function TierRow({ tier, group, accent, isNegative = false, rarityPercent, pins = null, share = null }) {
  const lvl = { color: tierColor(tier) };
  const reduced = useReducedMotion();
  const label = levelLabel(tier.level, group, tier);
  const rowGlow = tier.earned && tier.level >= 4 && !isNegative && tier.material !== "hidden" ? `tls-tierrow--${tier.level}` : "";
  const hasRarity = rarityPercent !== undefined && rarityPercent !== null;
  const pinned = Boolean(pins && (pins.codes || []).includes(tier.code));
  const pinFull = Boolean(pins && !pinned && (pins.codes || []).length >= (pins.max || 6));
  const canPin = Boolean(pins && tier.earned);
  const shareId = share && tier.earned && !tier.member_only ? share.ids?.[tier.code] : null;
  return (
    <motion.div
      data-testid={`achievement-tier-${tier.code}`}
      className={`flex items-center gap-3 p-2 rounded-sm border transition ${tier.earned ? "border-white/10 bg-white/[0.02]" : "border-white/5 opacity-95"} ${rowGlow}`}
      style={tier.earned ? { "--tier": lvl.color, boxShadow: rowGlow ? undefined : `inset 2px 0 0 ${lvl.color}` } : undefined}
      animate={!tier.earned && !isNegative && !reduced
        ? { borderColor: ["rgba(255,255,255,0.05)", `${accent}2b`, "rgba(255,255,255,0.05)"] }
        : undefined}
      transition={!tier.earned && !isNegative && !reduced
        ? { duration: 6, repeat: Infinity, ease: "easeInOut" }
        : undefined}
    >
      <ListBadge tier={tier} group={group} earned={tier.earned} size="md" percent={Number(tier.percent || 0)} />
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="tls-type-label" style={{ color: lvl.color }}>
            {isNegative ? "Geheim" : label}
          </span>
          <span className={`tls-type-small font-semibold tls-wrap ${tier.earned ? "text-white" : "text-white/55"}`}>{tier.name}</span>
          {tier.member_only && (
            <span className="tls-type-label px-1.5 py-0.5 rounded-sm border border-honor/35 text-honor/85">
              Verein
            </span>
          )}
          {tier.condition_status === "planned" && !tier.earned && (
            <span className="tls-type-label px-1.5 py-0.5 rounded-sm border border-white/10 text-quiet">
              geplant
            </span>
          )}
          {tier.retired && !group?.retired && <RetiredChip reason={tier.retired_reason} testId={`achievement-retired-${tier.code}`} describedBy={`achievement-tier-retired-reason-${tier.code}`} />}
        </div>
        <div className="tls-type-small text-white/65 mt-0.5">{tier.description}</div>
        {tier.retired && (
          <RetiredReason reason={tier.retired_reason} id={`achievement-tier-retired-reason-${tier.code}`} testId={`achievement-tier-retired-reason-${tier.code}`} />
        )}
        {!tier.earned && tier.target > 0 && !tier.manual_only && tier.condition_status !== "planned" && (
          <div className="mt-1.5 flex items-center gap-2">
            <div className="flex-1 h-1 bg-white/5 rounded-sm overflow-hidden">
              <div className={`h-full ${tier.percent >= 80 ? "tls-near-fill" : ""}`} style={{ width: `${tier.percent}%`, backgroundColor: accent, color: accent }} />
            </div>
            <span className="tls-type-small text-quiet tabular-nums">{tier.current}/{tier.target}</span>
            {tier.percent >= 80 && (
              <span className="tls-near-chip tls-type-label shrink-0" style={{ color: accent }}>Fast geschafft!</span>
            )}
          </div>
        )}
        {!tier.earned && tier.condition_status === "planned" && !tier.manual_only && (
          <div className="mt-1 tls-type-label text-quiet">Automatisierung geplant</div>
        )}
        {!tier.earned && tier.manual_only && (
          <div className="mt-1 tls-type-label text-quiet">Wird manuell vergeben</div>
        )}
      </div>
      <div className="shrink-0 text-right">
        {tier.earned ? (
          <div className="tls-type-label text-white/70">
            +{tier.points} Pkt.
            {tier.earned_at && <div className="text-white/45">{formatWhen(tier.earned_at, { time: false })}</div>}
          </div>
        ) : (
          <div className="tls-type-label text-white/50">+{tier.points}</div>
        )}
        {hasRarity && (
          <div className="mt-0.5 tls-type-label text-quiet tabular-nums" data-testid={`achievement-tier-rarity-${tier.code}`}>
            {formatPercent(rarityPercent)} haben das
          </div>
        )}
        {canPin && (
          <button
            type="button"
            onClick={() => pins.onToggle(tier.code)}
            disabled={pinFull}
            aria-pressed={pinned}
            aria-label={pinned ? `${tier.name} lösen` : `${tier.name} anheften`}
            title={pinned ? "Vom Profil lösen" : pinFull ? `Höchstens ${pins.max || 6} angeheftet` : "Im Profil anheften"}
            data-testid={`achievement-pin-${tier.code}`}
            className={`mt-1.5 inline-flex items-center gap-1 tls-type-label px-1.5 py-1 rounded-sm border transition ${pinned ? "border-honor/60 text-honor bg-honor/10" : "border-white/15 text-white/50 hover:text-white hover:border-white/40"} disabled:opacity-35 disabled:cursor-not-allowed`}
          >
            {pinned ? <PinOff className="w-3 h-3" /> : <Pin className="w-3 h-3" />}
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
            className="tls-btn tls-btn--quiet mt-1.5 ml-1 inline-flex items-center gap-1 tls-type-label px-1.5 py-1 rounded-sm"
          >
            <Share2 className="w-3 h-3" /> Teilen
          </button>
        )}
      </div>
    </motion.div>
  );
}
