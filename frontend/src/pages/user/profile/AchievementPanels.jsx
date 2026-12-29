import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Reorder } from "framer-motion";
import { ArrowRight, Filter, GripVertical, Medal, Pin, Sparkles, Star, Target, Undo2, User, X } from "lucide-react";
import { toast } from "sonner";
import { api, formatRequestError } from "@/lib/api";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { AchievementIcon } from "@/components/tls/AchievementIcon";
import { Badge } from "@/components/achievements/Badge";
import { PinnedMedalCard } from "@/components/achievements/PinnedMedalCard";
import { CATEGORY_META, STATUS_FILTERS, categoryProgressSummary, formatPercent, groupCountLabel } from "@/components/tls/AchievementGroups";
import { AccountLevelProgress } from "@/components/tls/AccountLevel";
import { formatWhen } from "@/lib/datetime";

import { ROLE_COLORS } from "@/lib/categoryColors";
// Der Reiter „Achievements“ im Profil (#619): Kopf mit Level, Titel, Prestige und XP-Leiste; „Als Nächstes“
// mit „So schaffst du es“ und Link; Angeheftete (bis zu sechs, per Drag sortierbar); Kategorien als
// Vitrinen mit Fortschritt; Filter nach Material und Status.

export const MAX_PINS = 6;
export const MATERIAL_OPTIONS = [
  ["wood", "Holz"], ["iron", "Eisen"], ["bronze", "Bronze"], ["silver", "Silber"], ["gold", "Gold"],
  ["platinum", "Platin"], ["diamond", "Diamant"], ["legendary", "Legendär"], ["hidden", "Geheim"],
];

export function AchievementStat({ icon: Icon, label, value, color, testId }) {
  return (
    <div className="border border-white/10 bg-[#121212] rounded-sm p-4" data-testid={testId}>
      <div className="flex items-center gap-2 tls-type-label text-white/45">
        <Icon className="w-3.5 h-3.5" style={{ color }} /> {label}
      </div>
      <div className="mt-2 tls-type-section tls-type-num" style={{ color }}>{value}</div>
    </div>
  );
}

export function AchievementStatsRow({ insights, profileScore, hidden }) {
  if (!insights) return null;
  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3" data-testid="achievement-stats-row">
      <AchievementStat icon={Medal} label="Freigeschaltet" value={`${insights.earned.length}/${insights.total}`} color={ROLE_COLORS.honor} />
      <AchievementStat icon={Sparkles} label="Punkte" value={insights.points.toLocaleString("de-DE")} color="#A855F7" />
      <AchievementStat icon={Target} label="Geheim gefunden" value={hidden ? `${hidden.earned}/${hidden.total}` : "–"} color="#c084fc" testId="achievement-stat-hidden" />
      <AchievementStat icon={User} label="Profilpflege" value={`${profileScore}%`} color="#23AAE1" />
    </div>
  );
}

// Kopf: Level-Stand aus dem XP-System (#617) - Level 1–60, Titel, Sterne für Prestige, XP bis zum nächsten Level.
export function AchievementLevelHeader({ level, earnedPercent, onLevelChange, count = null, children }) {
  const lvl = level || {};
  const prestige = Number(lvl.prestige || 0);
  return (
    <div className="border border-white/10 bg-[#121212] rounded-sm p-5" data-testid="achievement-level-header">
      <div className="flex items-center gap-4 flex-wrap">
        <div className="relative w-14 h-14 shrink-0">
          <svg viewBox="0 0 36 36" className="w-14 h-14 -rotate-90">
            <circle cx="18" cy="18" r="16" fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="3" />
            <circle cx="18" cy="18" r="16" fill="none" stroke="#A855F7" strokeWidth="3" strokeDasharray={`${earnedPercent ?? 0} 100`} pathLength="100" strokeLinecap="round" />
          </svg>
          <div className="absolute inset-0 flex items-center justify-center">
            <span className="tls-type-small tls-type-num">{earnedPercent ?? 0}%</span>
          </div>
        </div>
        <div className="flex-1 min-w-0">
          {/* Einheitlich „Erfolge“ (#2123, ER14) - wie im Reiter, in der Verwaltung und im Handbuch. */}
          <div className="tls-type-label text-[#A855F7]">Level & Erfolge</div>
          <h2 className="tls-type-section mt-1 flex items-center gap-2 flex-wrap">
            <span>Deine Erfolge</span>
            {lvl.title && (
              <span className="tls-type-label text-honor inline-flex items-center gap-1" data-testid="achievement-level-title">
                Level {lvl.level} · {lvl.title}
                {prestige > 0 && <span className="inline-flex items-center gap-0.5 text-honor" title={`Prestige ${prestige}`} data-testid="achievement-prestige">{Array.from({ length: Math.min(5, prestige) }).map((_, i) => <Star key={i} className="w-3 h-3 fill-current" />)}</span>}
              </span>
            )}
          </h2>
          {lvl.next_title_at && lvl.level < lvl.next_title_at && (
            <p className="tls-type-small text-white/45 mt-1">Nächster Titel ab Level {lvl.next_title_at}.</p>
          )}
        </div>
        {children}
      </div>
      {lvl.level && (
        <div className="mt-5">
          <AccountLevelProgress level={lvl.level} points={lvl.xp ?? lvl.points ?? 0} nextLevelPoints={lvl.next_level_xp ?? lvl.next_level_points ?? 100} progress={lvl.progress ?? 0} title={lvl.level >= (lvl.max_level || 60) ? "Höchstes Level" : `Bis Level ${lvl.level + 1}`} unit="XP" count={count} />
        </div>
      )}
      {onLevelChange && <PrestigePanel level={lvl} onLevelChange={onLevelChange} />}
    </div>
  );
}

/** Bis wann sich ein Prestige zurücknehmen lässt - oder null, wenn die Frist vorbei ist. */
export function prestigeUndoUntil(level, now = Date.now()) {
  const until = level?.prestige_undo_until ? new Date(level.prestige_undo_until) : null;
  return until && !Number.isNaN(+until) && +until > now ? until : null;
}

// Prestige (#617): ab Level 60 freiwillig - ein Stern, Level zurück auf 1, Erfolge und Punkte bleiben, jeder Stern
// macht den Weg zu Level 60 ein Viertel länger. Nie ohne Bestätigung; 24 Stunden lang lässt es sich zurücknehmen
// (XP aus dieser Zeit bleiben). Die Zeremonie dazu startet LevelUpCelebration, sobald der neue Stand da ist.
export function PrestigePanel({ level, onLevelChange }) {
  const confirm = useConfirm();
  const [busy, setBusy] = useState(false);
  const stars = Number(level?.prestige || 0);
  const undoUntil = prestigeUndoUntil(level);
  if (!level?.prestige_available && !undoUntil) return null;

  const run = async (path, doneText) => {
    setBusy(true);
    try {
      const { data } = await api.post(path);
      onLevelChange(data);
      if (doneText) toast.success(doneText);
    } catch (err) {
      toast.error(formatRequestError(err, "Das hat nicht geklappt."));
    } finally {
      setBusy(false);
    }
  };
  const start = async () => {
    const ok = await confirm({
      title: `${stars + 1}. Prestige-Stern?`,
      description: `Dein Level geht zurück auf 1, dafür bekommst du einen Stern (höchstens fünf). Alle Erfolge und Punkte bleiben. Jeder Stern macht den Weg zu Level 60 ein Viertel länger. 24 Stunden lang kannst du es zurücknehmen.`,
      confirmLabel: "Prestige starten",
      tone: "info",
    });
    if (ok) await run("/users/me/prestige", null);
  };
  const undo = async () => {
    const ok = await confirm({
      title: "Prestige zurücknehmen?",
      description: "Der letzte Stern geht wieder weg, Level und XP kommen zurück – samt allem, was du seitdem gesammelt hast.",
      confirmLabel: "Zurücknehmen",
      tone: "info",
    });
    if (ok) await run("/users/me/prestige/undo", "Prestige zurückgenommen.");
  };
  const untilText = formatWhen(undoUntil);
  return (
    <div className="mt-4 border border-honor/30 bg-honor/5 rounded-sm px-4 py-3 flex items-center gap-3 flex-wrap" data-testid="achievement-prestige-panel">
      <Star className="w-4 h-4 text-honor fill-current shrink-0" aria-hidden="true" />
      <p className="flex-1 min-w-[12rem] tls-type-small text-white/70">
        {undoUntil
          ? `${stars}. Prestige-Stern – bis ${untilText} kannst du ihn zurücknehmen.`
          : "Level 60 erreicht. Mit Prestige startest du bei Level 1 neu und bekommst einen Stern – alle Erfolge bleiben."}
      </p>
      {undoUntil ? (
        <button type="button" onClick={undo} disabled={busy} data-testid="achievement-prestige-undo" className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-white/20 text-white/75 rounded-sm tls-type-label hover:text-white hover:border-white/40 disabled:opacity-50">
          <Undo2 className="w-3.5 h-3.5" /> Zurücknehmen
        </button>
      ) : (
        <button type="button" onClick={start} disabled={busy} data-testid="achievement-prestige-start" className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-honor text-black rounded-sm tls-type-label hover:bg-[#ffe34d] disabled:opacity-50">
          <Star className="w-3.5 h-3.5 fill-current" /> Prestige starten
        </button>
      )}
    </div>
  );
}

function MaterialChip({ tier }) {
  const color = tier.material_color || tier.level_color || "#23AAE1";
  return (
    <span className="tls-type-small font-bold px-1.5 py-0.5 rounded-sm border" style={{ color, borderColor: `${color}66`, backgroundColor: `${color}12` }}>
      {tier.material_name || tier.level_name}
    </span>
  );
}

// „Als Nächstes“: die drei Stufen, die dem Ziel am nächsten sind - vom Backend nach Prozent sortiert.
export function NextUpPanel({ items = [] }) {
  return (
    <div className="border border-white/10 bg-[#121212] rounded-sm p-5" data-testid="achievement-next-up">
      <div className="flex items-center justify-between gap-3 mb-4">
        <div>
          <div className="tls-type-label text-ok">Als Nächstes</div>
          <h3 className="tls-type-card mt-1">Was dem Ziel am nächsten ist</h3>
        </div>
        <Target className="w-5 h-5 text-ok" />
      </div>
      {items.length ? (
        <div className="grid md:grid-cols-3 gap-3">
          {items.slice(0, 3).map((tier) => {
            const accent = tier.group_accent || "#23AAE1";
            const percent = Math.max(0, Math.min(100, Number(tier.percent || 0)));
            return (
              <div key={tier.code} className="border border-white/10 bg-[#0A0A0A] rounded-sm p-4 flex flex-col" data-testid={`next-achievement-${tier.code}`}>
                <div className="flex items-start gap-3">
                  <span className="shrink-0" title={tier.how_to ? `So schaffst du es: ${tier.how_to}` : undefined}>
                    <Badge material={tier.material} rank={tier.rank} art={tier.art} icon={tier.icon || tier.group_icon} earned={false} percent={percent} size="lg" title={tier.name} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="tls-type-small font-bold tls-wrap" style={{ color: accent }}>{tier.group_name}</div>
                    <div className="tls-type-card leading-tight tls-wrap">{tier.name}</div>
                    <div className="mt-1 flex items-center gap-1.5 flex-wrap">
                      <MaterialChip tier={tier} />
                      <span className="tls-type-label text-quiet">+{tier.points}</span>
                      {tier.member_only && <span className="tls-type-label text-honor">Verein</span>}
                    </div>
                  </div>
                </div>
                <div className="mt-3 flex items-center gap-2">
                  <div className="flex-1 h-1.5 bg-white/5 rounded-sm overflow-hidden">
                    <div className="h-full" style={{ width: `${percent}%`, backgroundColor: accent }} />
                  </div>
                  {/* Hilft Zählen allein nicht mehr (App-Nutzer III ohne Push), steht der Hinweis statt „29/30“ und „Noch 1“. */}
                  <span className="tls-type-small text-white/45 tabular-nums" data-testid={`next-achievement-progress-${tier.code}`}>{tier.hint || `${tier.current}/${tier.target}`}</span>
                </div>
                <p className="mt-3 tls-type-small text-white/60 flex-1">
                  <span className="text-quiet tls-type-label block mb-0.5">So schaffst du es</span>
                  {tier.how_to || tier.description}{tier.missing && !tier.hint ? ` Noch ${Number(tier.missing).toLocaleString("de-DE")}.` : ""}
                </p>
                {tier.link && (
                  <Link to={tier.link} className="mt-3 inline-flex items-center gap-1 tls-type-label hover:underline" style={{ color: accent }} data-testid={`next-achievement-link-${tier.code}`}>
                    Dorthin <ArrowRight className="w-3 h-3" />
                  </Link>
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="border border-dashed border-white/10 rounded-sm p-8 tls-type-small text-white/45 text-center">
          Keine messbaren offenen Ziele – alles erreicht oder nur noch von Hand vergeben.
        </div>
      )}
    </div>
  );
}

// Eine angeheftete Karte im eigenen Profil (#2763): dieselbe Karte wie im öffentlichen Profil (Medaille zum Antippen,
// Stufe, Name, Datum, Legendär hervorgehoben), dazu Griff zum Ziehen und Lösen. Solange gezogen wird - und kurz danach,
// bis der Klick des Loslassens durch ist - feiert die Medaille nicht (`suppress`).
// Der Griff ist seit #2767 ein Knopf: mit Fokus schieben Pfeil hoch/runter die Karte einen Platz weiter.
function PinnedCard({ award, onRemove, onMove, dragging, suppress }) {
  const moveKey = (event) => {
    // Mit Alt übernimmt die Karte (Alt+Pfeil), sonst zählte der Schritt doppelt.
    if (event.altKey || (event.key !== "ArrowUp" && event.key !== "ArrowDown")) return;
    event.preventDefault();
    onMove(award.code, event.key === "ArrowUp" ? -1 : 1);
  };
  return (
    <PinnedMedalCard
      award={award}
      testId={`pinned-award-${award.code}`}
      suppress={suppress}
      className={`select-none ${dragging ? "cursor-grabbing" : "cursor-grab"}`}
      leading={(
        <button
          type="button"
          onKeyDown={moveKey}
          aria-label={`${award.name} verschieben`}
          aria-describedby="achievement-pinned-keys"
          aria-keyshortcuts="ArrowUp ArrowDown"
          title="Ziehen oder mit Pfeil hoch/runter verschieben"
          data-testid={`pinned-move-${award.code}`}
          className="shrink-0 w-8 h-11 -my-2 -ml-2 inline-flex items-center justify-center text-white/60 hover:text-white cursor-grab"
        >
          <GripVertical className="w-4 h-4" aria-hidden="true" />
        </button>
      )}
      trailing={(
        <button
          type="button"
          onClick={() => onRemove(award.code)}
          aria-label={`${award.name} lösen`}
          title="Lösen"
          data-testid={`pinned-remove-${award.code}`}
          className="group shrink-0 w-11 h-11 -my-2 -mr-2 inline-flex items-center justify-center text-white/60 hover:text-white"
        >
          {/* Sichtbar klein wie bisher, die Fläche zum Tippen 44 px. */}
          <span className="w-7 h-7 inline-flex items-center justify-center border border-white/10 rounded-sm group-hover:border-white/40">
            <X className="w-3.5 h-3.5" />
          </span>
        </button>
      )}
    />
  );
}

// Eine Karte um `step` Plätze verschieben (#2767); am Rand bleibt die Reihenfolge, wie sie ist.
export function movePinned(codes, code, step) {
  const from = codes.indexOf(code);
  const to = from + step;
  if (from < 0 || to < 0 || to >= codes.length) return codes;
  const next = codes.slice();
  next.splice(from, 1);
  next.splice(to, 0, code);
  return next;
}

// Angeheftet: bis zu sechs eigene Vergaben, per Drag sortierbar (framer-motion Reorder) und per Tastatur (#2767: Pfeil
// hoch/runter am Griff, Alt+Pfeil überall in der Karte, Ansage über `aria-live`); jede Änderung der Reihenfolge wird kurz
// gesammelt und dann gespeichert, Lösen sofort.
export function PinnedPanel({ pinned = [], codes = [], onChange }) {
  const [order, setOrder] = useState(codes);
  const [dragging, setDragging] = useState(false);
  const [announce, setAnnounce] = useState("");
  const dirty = useRef(false);
  const panel = useRef(null);
  const refocus = useRef(null);
  // Ziehen ist kein Antippen (#2763): ab Ziehbeginn bis kurz nach dem Loslassen bleibt die Medaille still.
  const dragged = useRef(false);
  const releaseTimer = useRef(null);
  useEffect(() => () => clearTimeout(releaseTimer.current), []);
  const startDrag = () => {
    clearTimeout(releaseTimer.current);
    dragged.current = true;
    setDragging(true);
  };
  const endDrag = () => {
    setDragging(false);
    clearTimeout(releaseTimer.current);
    releaseTimer.current = setTimeout(() => { dragged.current = false; }, 250);
  };
  const suppress = () => dragged.current;
  useEffect(() => { setOrder(codes); dirty.current = false; }, [codes]);
  useEffect(() => {
    if (!dirty.current) return undefined;
    const timer = setTimeout(() => { dirty.current = false; onChange(order); }, 600);
    return () => clearTimeout(timer);
  }, [order, onChange]);
  const byCode = useMemo(() => Object.fromEntries(pinned.map((award) => [award.code, award])), [pinned]);
  const items = order.filter((code) => byCode[code]);
  const free = Math.max(MAX_PINS - items.length, 0);
  // Nach dem Verschieben bleibt der Fokus am Griff der Karte, auch wenn React das Element dabei umhängt.
  useEffect(() => {
    const code = refocus.current;
    if (!code) return;
    refocus.current = null;
    const grip = panel.current?.querySelector(`[data-testid="pinned-move-${code}"]`);
    if (grip && document.activeElement !== grip) grip.focus();
  }, [order]);
  const move = (code, step) => {
    const next = movePinned(items, code, step);
    const name = byCode[code]?.name || code;
    if (next === items) {
      setAnnounce(`${name} ist schon auf Platz ${items.indexOf(code) + 1} von ${items.length}`);
      return;
    }
    dirty.current = true;
    refocus.current = code;
    setOrder(next);
    setAnnounce(`${name} auf Platz ${next.indexOf(code) + 1} von ${next.length}`);
  };
  const altArrow = (code) => (event) => {
    if (!event.altKey || (event.key !== "ArrowUp" && event.key !== "ArrowDown")) return;
    event.preventDefault();
    move(code, event.key === "ArrowUp" ? -1 : 1);
  };
  return (
    <div ref={panel} className="border border-white/10 bg-[#121212] rounded-sm p-5" data-testid="achievement-pinned">
      <div className="flex items-center justify-between gap-3 mb-4">
        <div>
          <div className="tls-type-label text-honor">Angeheftet</div>
          <h3 className="tls-type-card mt-1">Was dein Profil zuerst zeigt</h3>
        </div>
        <span className="tls-type-label text-quiet tabular-nums" data-testid="achievement-pinned-count">{items.length} von {MAX_PINS}</span>
      </div>
      {items.length ? (
        <Reorder.Group
          as="ul"
          axis="y"
          values={items}
          onReorder={(next) => { dirty.current = true; setOrder(next); }}
          className="grid md:grid-cols-2 gap-2 list-none p-0 m-0"
        >
          {items.map((code) => (
            <Reorder.Item as="li" key={code} value={code} onDragStart={startDrag} onDragEnd={endDrag} onKeyDown={altArrow(code)} className="list-none">
              <PinnedCard award={byCode[code]} dragging={dragging} suppress={suppress} onMove={move} onRemove={(removed) => { dirty.current = false; onChange(items.filter((c) => c !== removed)); }} />
            </Reorder.Item>
          ))}
        </Reorder.Group>
      ) : null}
      <p id="achievement-pinned-keys" className="sr-only">Mit Pfeil hoch und runter verschieben, in der ganzen Karte mit Alt und Pfeil.</p>
      <p className="sr-only" aria-live="polite" data-testid="achievement-pinned-live">{announce}</p>
      {free > 0 && (
        <p className={`tls-type-small text-white/45 border border-dashed border-white/10 rounded-sm px-4 py-3 ${items.length ? "mt-3" : ""}`} data-testid="achievement-pinned-hint">
          <Pin className="w-3 h-3 inline mr-1 -mt-0.5" />
          {items.length ? `Noch ${free} ${free === 1 ? "Platz" : "Plätze"} frei` : "Bis zu sechs Erfolge anheften"} – unten an jeder erreichten Stufe über „Anheften“. Die Reihenfolge hier ist die im öffentlichen Profil; ziehen oder der Griff mit Pfeil hoch/runter sortiert.
        </p>
      )}
    </div>
  );
}

// Kategorien als Vitrinen: „Spielen 41 von 104“ - Klick filtert den Katalog darunter. Gezählt wird nicht hier, sondern
// auf dem Server (Review N2, ``progress.category_progress`` aus GET /achievements/me bzw. /user/{id}): dieselbe Regel wie
// auf der Erfolge-Seite - nur erreichbare Stufen, Verein für Nicht-Mitglieder „Nur für Mitglieder“.
export function categoryProgress(progress) {
  const rows = [];
  for (const [key, row] of Object.entries(progress?.category_progress || {})) {
    const summary = categoryProgressSummary(row, { key, member: progress.member });
    if (!summary) continue;
    const meta = CATEGORY_META[key] || CATEGORY_META.special;
    rows.push({ key, label: meta.label, icon: meta.icon, accent: meta.accent, order: meta.order, ...summary });
  }
  return rows.sort((a, b) => a.order - b.order);
}

function showcaseText(row) {
  if (row.membersOnly) return "Nur für Mitglieder";
  return row.complete ? "Abgeschlossen" : `${row.earned} von ${row.total}`;
}

export function CategoryShowcase({ progress = null, active = null, onPick }) {
  const rows = categoryProgress(progress);
  if (!rows.length) return null;
  return (
    <div className="border border-white/10 bg-[#121212] rounded-sm p-5" data-testid="achievement-showcase">
      <div className="flex items-center justify-between gap-3 mb-4">
        <div>
          <div className="tls-type-label text-brand">Vitrinen</div>
          <h3 className="tls-type-card mt-1">Je Kategorie</h3>
        </div>
        {active && (
          <button type="button" onClick={() => onPick(null)} className="tls-type-label text-white/60 hover:text-white" data-testid="achievement-showcase-clear">
            Alle Kategorien
          </button>
        )}
      </div>
      <div className="grid sm:grid-cols-2 gap-2">
        {rows.map((row) => {
          const percent = Math.round(row.percent);
          const selected = active === row.key;
          return (
            <button
              key={row.key}
              type="button"
              onClick={() => onPick(selected ? null : row.key)}
              aria-pressed={selected}
              data-testid={`achievement-showcase-${row.key}`}
              className={`text-left border rounded-sm px-3 py-2.5 bg-[#0A0A0A] transition ${selected ? "border-white/40" : "border-white/10 hover:border-white/25"}`}
            >
              <div className="flex items-center gap-2">
                <AchievementIcon name={row.icon} fallback="trophy" className="w-3.5 h-3.5 shrink-0" style={{ color: row.accent }} />
                <span className="tls-type-label tls-wrap">{row.label}</span>
                <span className="ml-auto tls-type-label text-white/50 tabular-nums shrink-0" data-complete={row.complete ? "true" : undefined}>{showcaseText(row)}</span>
              </div>
              <div className="mt-2 h-1 bg-white/5 rounded-sm overflow-hidden">
                <div className="h-full" style={{ width: `${percent}%`, backgroundColor: row.accent }} />
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function AchievementFilters({ filters, onChange, resultCount }) {
  return (
    <div className="flex flex-wrap items-center gap-2" data-testid="achievement-filters">
      <span className="inline-flex items-center gap-1 tls-type-label text-white/60 mr-1"><Filter className="w-3 h-3" /> Filter</span>
      <div className="inline-flex border border-white/15 rounded-sm overflow-hidden" role="group" aria-label="Status">
        {STATUS_FILTERS.map(([key, label]) => {
          const active = (filters.status || "all") === key;
          return (
            <button
              key={key}
              type="button"
              onClick={() => onChange({ ...filters, status: key })}
              aria-pressed={active}
              data-testid={`achievement-filter-status-${key}`}
              className={`px-2.5 py-1.5 tls-type-label transition ${active ? "bg-brand/15 text-brand" : "text-white/55 hover:text-white"}`}
            >
              {label}
            </button>
          );
        })}
      </div>
      <select
        value={filters.material || ""}
        onChange={(event) => onChange({ ...filters, material: event.target.value })}
        aria-label="Material"
        data-testid="achievement-filter-material"
        className="bg-[#0A0A0A] border border-white/15 rounded-sm px-2 py-1.5 tls-type-label text-white/80"
      >
        <option value="">Jedes Material</option>
        {MATERIAL_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>
      {typeof resultCount === "number" && (
        <span className="tls-type-label text-quiet tabular-nums" data-testid="achievement-filter-count">{groupCountLabel(resultCount)}</span>
      )}
      {(filters.material || (filters.status && filters.status !== "all")) && (
        <button type="button" onClick={() => onChange({ status: "all", material: "" })} className="tls-type-label text-white/60 hover:text-white" data-testid="achievement-filter-reset">
          Zurücksetzen
        </button>
      )}
    </div>
  );
}

export { formatPercent };
