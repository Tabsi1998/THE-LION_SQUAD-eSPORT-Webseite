import { treeSlotLabel } from "@/lib/bracketNames";
import { useContext, useEffect, useId, useRef, useState } from "react";
import { animate } from "framer-motion";
import { Link, useInRouterContext } from "react-router-dom";
import { Avatar } from "@/components/tls/Avatar";
import { formatMatchStatus, stationText } from "@/lib/tournamentLabels";
import { formatWhen } from "@/lib/datetime";
import { asInstant } from "@/lib/vienna";
import { InlineMatchClock } from "@/components/tls/live/MatchClock";
import { MOTION, motionAllowed } from "@/lib/motion";
import { heatText, isDone, isLive, isOut, isWalkover, markedNoShow, matchFate, slotDraw, soloAdvance } from "@/lib/bracketGraph";
import { useBracketMotionState, useRowFlight } from "./bracketMotion";
import { youLabel } from "@/lib/youLabel";
import {
  DurationContext, FinderContext, FinishedContext, GraphContext, MatchLinkContext, MineContext, PathContext, nodePathState, useMatchChanged,
} from "./context";

// Die Karten des Web-Baums (#1340, #1178, #1259, #1561): ruhig - Setzplatz, Name, Ergebnis. Zeit, Station und Kennung
// stehen im kleinen Blatt (Drüberfahren, Antippen des Kopfes, Tastatur). Läuft ein Spiel, stehen Station und Spielzeit
// im Kopf. Ein Name ist ein Knopf: Antippen zeigt den Weg dieses Spielers.

const OUT_REGISTRATION = new Set(["withdrawn", "disqualified", "no_show", "cancelled"]);

export function canHover() {
  try {
    return typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(hover: hover)").matches;
  } catch {
    return false;
  }
}

/** Nur Tastatur-Fokus zeigt den Weg vorab - ein Tippen entscheidet selbst (antippen = Weg an/aus). */
function keyboardFocus(element) {
  try {
    return element.matches(":focus-visible");
  } catch {
    return true;
  }
}

export function formatNodeDateTime(value) {
  if (!value) return "";
  const date = asInstant(value);
  if (Number.isNaN(date.getTime())) return "";
  return formatWhen(date);
}

/** Die Station im Klartext (#1941): „Station 5 · Switch 2“ wie überall - nie das Gerätekürzel, nie eine Kennung. */
export function getStationLabel(match) {
  return stationText(match);
}

/** Name im Knoten: die Anmeldung, sonst leer - ein Setzplatz vor dem Start zeigt nichts (Betreiber, 23.09.). */
export function slotLabel(slot, regMap) {
  const reg = regMap.get(slot?.registration_id);
  const user = reg?.user || {};
  if (reg) return reg.display_name || user.display_name || reg.ingame_name || "-";
  return "";
}

/** Wer in einen leeren Platz kommt - gelost: „Weiter aus Runde 1“, „Verlierer aus Runde 2“ (#1591). */
function pendingLabel(slot, findMatch, match = null) {
  // Show-Auslosung (#1590): der Topf steht, die Turnierleitung lost gleich - das steht statt „Weiter aus Runde 1“.
  if (slot?.source?.draw && match?.draw_ready && typeof match.draw_ready === "object") return "Auslosung bereit";
  return treeSlotLabel(slot, findMatch);
}

function isByeSlot(slot) {
  return ["bye", "walkover"].includes(String(slot?.status || "").toLowerCase()) || String(slot?.source?.type || "") === "bye";
}

/**
 * Spielzeit seit dem Start, jede Sekunde neu - nur diese Zahl rendert neu, nicht der Baum. Dieselbe Uhr wie an Station,
 * Leitung und TV (#1167, lib/matchClock): nach der Serverzeit, ab einer Stunde mit Stunden („1:05:12“), mit Dauer ab
 * 80 % orange und ab 100 % orange gefüllt mit Warn-Symbol.
 */
export function LiveClock({ startedAt, durationMinutes = null, pausedAt = null, pausedSeconds = 0 }) {
  return <InlineMatchClock startedAt={startedAt} durationMinutes={durationMinutes} pausedAt={pausedAt} pausedSeconds={pausedSeconds} />;
}

function LiveStatus({ match }) {
  const finished = useContext(FinishedContext);
  const duration = useContext(DurationContext)(match);
  const status = String(match?.status || "").toLowerCase();
  if (finished && !isDone(match)) return <span className="text-quiet" data-testid="bracket-not-played">nicht gespielt</span>;
  if (!finished && isLive(match)) {
    const station = getStationLabel(match);
    // Eigene Zeile unter dem Titel (#1591): ein langer Stationsname bricht an Wortgrenzen um (#1314, nie „…“), die
    // Spielzeit bleibt immer ganz und steht rechts. Der Punkt sitzt in der ersten Zeile des Namens.
    const label = station || formatMatchStatus(status);
    return (
      <span className="flex min-w-0 items-baseline gap-1.5 text-live" data-live="1">
        <span className="tls-wrap" title={label}>
          <span className="mr-1.5 inline-block w-1.5 h-1.5 rounded-full bg-live align-middle tv-live-dot" aria-hidden="true" />
          {label}
        </span>
        {match.started_at ? <span className="shrink-0 tabular-nums">{"· "}<LiveClock startedAt={match.started_at} durationMinutes={duration} pausedAt={match.paused_at} pausedSeconds={match.paused_seconds} /></span> : null}
      </span>
    );
  }
  return <span>{formatMatchStatus(status)}</span>;
}

function MatchLink({ match, children, className }) {
  const inRouter = useInRouterContext();
  const { onMatchClick } = useContext(MatchLinkContext);
  if (onMatchClick) return <button type="button" className={className} onClick={() => onMatchClick(match)}>{children}</button>;
  const href = `/matches/${match.id}`;
  return inRouter ? <Link to={href} className={className}>{children}</Link> : <a href={href} className={className}>{children}</a>;
}

/** Das kleine Blatt (#1340): Zeit, Dauer, Station, Kennung und „Zum Spiel“. */
function MatchSheet({ match, id }) {
  const time = formatNodeDateTime(match?.scheduled_at);
  const station = getStationLabel(match);
  const duration = useContext(DurationContext)(match);
  return (
    <div id={id} className="tls-bracket-sheet" role="group" aria-label={`Spiel ${match.match_key || ""}`.trim()}>
      <div className="flex flex-wrap gap-x-3 gap-y-1 tls-type-small text-muted-text">
        {time ? <span>{time}{match?.schedule_forecast || match?.is_preview ? " · voraussichtlich" : ""}</span> : null}
        {duration ? <span>{duration} Min.</span> : null}
        {station ? <span className="text-brand">{station}</span> : null}
        {!time && !station && !duration ? <span>Zeit und Station folgen</span> : null}
      </div>
      <MatchLink match={match} className="mt-1.5 inline-block tls-type-label text-brand hover:text-white">Zum Spiel</MatchLink>
    </div>
  );
}

function useSheet() {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = (event) => { if (!ref.current?.contains(event.target)) setOpen(false); };
    const escape = (event) => { if (event.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  return [open, setOpen, ref];
}

/**
 * Eine Zahl, die bei einem neuen Ergebnis hochzählt statt zu springen (framer-motion, nur der Text ändert sich).
 * Gerendert wird immer der Endwert - ohne Bewegung (oder „Bewegung reduzieren“) steht er sofort da.
 */
function CountUp({ value, run = false, delay = 0 }) {
  const ref = useRef(null);
  const number = Number(value);
  useEffect(() => {
    const node = ref.current;
    if (!run || !node || !Number.isFinite(number) || number <= 0 || !motionAllowed()) return undefined;
    node.textContent = "0";
    const controls = animate(0, number, {
      duration: MOTION.slow / 1000,
      delay: delay / 1000,
      ease: [...MOTION.ease],
      onUpdate: (current) => { node.textContent = String(Math.round(current)); },
      onComplete: () => { node.textContent = String(number); },
    });
    return () => { controls.stop(); node.textContent = String(number); };
  }, [run, number, delay]);
  return <span ref={ref} className="tabular-nums">{value}</span>;
}

/**
 * Bild oder Platzhalter (#833, #1319) - gestrichelt nur für freie Plätze. Der Platzhalter ist derselbe wie in Spielerliste
 * und Profil: zwei Buchstaben auf der Farbe des Kontos, ohne Konto (Gast, Team) auf der Farbe des Namens. Bei einem Team
 * geht keine Konto-ID mit - `user_id` ist dort, wer das Team angemeldet hat, und das wechselt von Turnier zu Turnier. Die
 * Mitgliedschaft ist im Baum nicht sichtbar, daher keine Krone.
 */
function SlotAvatar({ avatar, accountId, label, empty }) {
  if (empty) return <span className="tls-bracket-avatar w-6 h-6 rounded-full border border-dashed border-white/15 shrink-0" aria-hidden="true" />;
  return <Avatar className="tls-bracket-avatar" size={24} src={avatar} id={accountId} name={label} testId="bracket-initials" />;
}

function podiumMeta(rank) {
  if (rank === 1) return { label: "#1", text: "text-honor font-semibold", badge: "border-honor/50 bg-honor/15 text-honor" };
  if (rank === 2) return { label: "#2", text: "text-silver font-semibold", badge: "border-silver/40 bg-silver/10 text-silver" };
  if (rank === 3) return { label: "#3", text: "text-bronze font-semibold", badge: "border-bronze/50 bg-bronze/15 text-bronze" };
  return null;
}

/** Eine Zeile: Setzplatz, Bild, Name, „Du“, rechts Ergebnis oder Platz. Mit Anmeldung ein Knopf für den Weg. */
function PlayerRow({ match, slot, regMap, findMatch, result, played, isWinner, isLoser, qualified, podiumRank, rank, score, sweep, heat, walkover }) {
  const mine = useContext(MineContext);
  const path = useContext(PathContext);
  const { state, played: done } = useBracketMotionState();
  const ref = useRef(null);
  const regId = slot?.registration_id || null;
  const reg = regMap.get(regId);
  const label = slotLabel(slot, regMap);
  const bye = !reg && isByeSlot(slot);
  const pending = reg || bye ? "" : pendingLabel(slot, findMatch, match);
  const rowMotion = regId ? state.rows.get(`${match.id}:${regId}`) || null : null;
  useRowFlight(ref, rowMotion, done, slot?.slot ?? null);
  const podium = podiumMeta(podiumRank);
  const out = Boolean(reg) && (isOut(result) || markedNoShow(match, regId) || OUT_REGISTRATION.has(String(reg?.status || "").toLowerCase()));
  const isMine = Boolean(mine) && regId === mine;
  const pop = state.pop.has(match.id);
  const blink = walkover && isWinner && state.blink.has(match.id);
  const nameTone = out ? "text-quiet line-through" : podium?.text || (isWinner ? "text-white font-semibold" : isLoser ? "text-quiet" : qualified ? "text-white font-semibold" : label ? "text-white/85" : pending ? "text-muted-text italic" : "text-quiet");
  const seed = slot?.seed || reg?.seed || null;
  // Setzplatz-Auslosung: die Namen kommen nacheinander herein. Gemischte Runde (mit Herkunft): der Name fährt.
  const draw = rowMotion?.type === "draw" && !rowMotion.from;
  const motion = draw ? "draw" : blink ? "blink" : undefined;
  const style = draw ? { "--tls-i": rowMotion.index, "--tls-draw-step": `${state.drawStep}ms` } : undefined;
  const handlers = regId ? {
    onClick: () => path.toggle(regId),
    onMouseEnter: () => canHover() && path.preview(new Set([regId])),
    onMouseLeave: () => canHover() && path.preview(null),
    onFocus: (event) => keyboardFocus(event.currentTarget) && path.preview(new Set([regId])),
    onBlur: () => path.preview(null),
  } : {};
  const Tag = regId ? "button" : "div";
  return (
    <Tag
      ref={ref}
      type={regId ? "button" : undefined}
      {...handlers}
      aria-pressed={regId ? path.selected === regId : undefined}
      aria-label={regId ? `Weg von ${label} zeigen` : undefined}
      data-path-trigger={regId ? "1" : undefined}
      data-row={regId ? `${match.id}:${regId}` : undefined}
      data-slot-anchor={`${match.id}:${slot?.slot}`}
      data-out={out ? "1" : undefined}
      data-motion={motion}
      data-sweep={sweep ? "1" : undefined}
      style={style}
      className={`tls-bracket-row ${isWinner || qualified ? "is-winner" : ""} ${sweep ? "tls-winner-sweep" : ""} ${podium ? "is-podium" : ""}`}
    >
      <span className="w-4 shrink-0 text-right tls-type-small tls-type-num text-quiet">{seed || ""}</span>
      <SlotAvatar avatar={reg?.user?.avatar_url || reg?.avatar_url} accountId={reg?.team_id ? null : reg?.user?.id || reg?.user_id} label={label} empty={!reg} />
      {/* Feste Kartenbreite im Baum: lange Namen und Platzhalter („Verlierer aus Winner Runde 1“) stehen mit 12 px in einer
          Zeile statt abgeschnitten - die begründete Ausnahme zur Stufe „Klein“ (14 px), wie vor der Schrift-Treppe. Passt
          ein Name trotzdem nicht, bricht er in eine zweite Zeile um, nie mit „…“ (#1314): an Leerzeichen und Bindestrich,
          ein Wort ab zehn Buchstaben mit Trennstrich („KartKö-“ / „nigin“) statt mitten im Wort (#2452). */}
      <span className={`${String(label || pending).length > (heat ? 14 : 22) ? "text-[length:var(--tls-type-label-size)]" : "tls-type-small"} flex-1 leading-tight tls-wrap ${nameTone}`} data-pending={!label && pending ? "1" : undefined}>
        {bye ? "Freilos" : label || pending || "—"}
      </span>
      {isMine ? <span className="tls-you-tag">{youLabel(reg)}</span> : null}
      {walkover && isWinner ? <span className="tls-bracket-tag shrink-0">kampflos</span> : null}
      {podium ? <span className={`shrink-0 px-1 py-0.5 rounded-sm border tls-type-small tls-type-num ${podium.badge}`}>{podium.label}</span> : null}
      {heat ? (
        <span className="flex shrink-0 items-center gap-1.5">
          {played && score != null ? <span className="tls-type-small tls-type-num text-quiet"><CountUp value={score} run={pop} delay={(rank ? rank - 1 : 0) * 60} /> P</span> : null}
          <span className={`tls-bracket-rank ${qualified ? "is-qualified" : ""}`} data-rank={rank || undefined} data-motion={pop && rank ? "pop" : undefined} style={rank ? { "--tls-i": rank - 1 } : undefined}>
            {played && rank ? rank : ""}
          </span>
        </span>
      ) : score != null ? (
        <span key={score} className={`tls-score-tick shrink-0 tls-type-card tls-type-num ${podium?.text || (isWinner ? "text-brand" : "text-quiet")}`} data-motion={pop ? "pop" : undefined} style={pop ? { "--tls-i": isWinner ? 0 : 1 } : undefined}>
          <CountUp value={score} run={pop} delay={isWinner ? 0 : 60} />
        </span>
      ) : null}
    </Tag>
  );
}

function nodeClasses({ live, mine, changed }) {
  return [
    "tls-bracket-node w-full text-left rounded-md border border-white/10 group",
    mine ? "is-mine tls-you" : "",
    changed ? "tls-changed-frame" : "",
    live ? "tls-bracket-live" : "",
  ].filter(Boolean).join(" ");
}

function CardHead({ match, title, meta, sheetId, open, onToggle }) {
  const finished = useContext(FinishedContext);
  // Läuft das Spiel, steht der Live-Hinweis (Station, Spielzeit) in einer eigenen Zeile - sonst drückt er den Titel
  // zusammen, bis „4 Spieler · 2 kommen weiter“ Wort für Wort untereinander steht (#1591).
  const live = !finished && isLive(match);
  return (
    <button type="button" className="tls-bracket-head" aria-expanded={open} aria-controls={sheetId} onClick={onToggle}>
      <span className="min-w-0 flex-1">
        {title}
        {meta}
        {live ? <span className="mt-0.5 block tls-type-small"><LiveStatus match={match} /></span> : null}
      </span>
      {live ? null : (
        <span className="shrink-0 tls-type-small text-muted-text">
          <LiveStatus match={match} />
        </span>
      )}
    </button>
  );
}

function DuelCard({ match, regMap, podiumMap, decisive }) {
  const { active } = useContext(PathContext);
  const finished = useContext(FinishedContext);
  const mine = useContext(MineContext);
  const findMatch = useContext(FinderContext)(match);
  const changed = useMatchChanged(match.id);
  const [sheetOpen, setSheetOpen, sheetRef] = useSheet();
  const sheetId = useId();
  const resultMap = new Map((match.results || []).map((row) => [row.registration_id, row]));
  const slots = [...(match.slots || [])].slice(0, 2);
  while (slots.length < 2) slots.push({ slot: slots.length + 1, registration_id: null, status: "empty" });
  const done = isDone(match);
  const live = !finished && isLive(match);
  const walkover = isWalkover(match);
  const isMine = Boolean(mine) && slots.some((slot) => slot.registration_id === mine);
  return (
    <div
      ref={sheetRef}
      data-node={match.id}
      data-testid={`bracket-match-v2-${match.id}`}
      data-changed={changed ? "true" : undefined}
      data-mine={isMine ? "true" : undefined}
      data-path={nodePathState(active, match.id) || undefined}
      data-open={sheetOpen ? "1" : undefined}
      className={nodeClasses({ live, mine: isMine, changed })}
    >
      <CardHead
        match={match}
        sheetId={sheetId}
        open={sheetOpen}
        onToggle={() => setSheetOpen((value) => !value)}
        title={<span className="tls-type-label text-muted-text">{match.match_key || "Spiel"}</span>}
      />
      {slots.map((slot, index) => {
        const result = resultMap.get(slot.registration_id);
        const isWinner = done && Boolean(slot.registration_id) && Boolean(result?.rank === 1 || result?.qualified || match.winner_id === slot.registration_id);
        return (
          <PlayerRow
            key={slot.slot || index}
            match={match}
            slot={slot}
            regMap={regMap}
            findMatch={findMatch}
            result={result}
            played={done}
            isWinner={isWinner}
            isLoser={done && Boolean(slot.registration_id) && !isWinner}
            podiumRank={decisive ? podiumMap?.get(slot.registration_id) : null}
            score={done || result ? (result?.score ?? result?.points ?? (walkover ? null : 0)) : null}
            sweep={changed && isWinner}
            walkover={walkover}
          />
        );
      })}
      <MatchSheet match={match} id={sheetId} />
    </div>
  );
}

function HeatCard({ match, regMap, podiumMap, decisive }) {
  const { active } = useContext(PathContext);
  const { edges, matches, finalId } = useContext(GraphContext);
  const finished = useContext(FinishedContext);
  const mine = useContext(MineContext);
  const findMatch = useContext(FinderContext)(match);
  const changed = useMatchChanged(match.id);
  const [sheetOpen, setSheetOpen, sheetRef] = useSheet();
  const sheetId = useId();
  const resultMap = new Map((match.results || []).map((row) => [row.registration_id, row]));
  const slots = match.slots || [];
  const played = slots.some((slot) => resultMap.has(slot.registration_id));
  // Freie Plätze (kein Spieler, Freilos) stehen als eine Zeile „2 Plätze frei“ statt als einzelne Zeilen (#1259).
  const freeSlots = slots.filter((slot) => !slot.registration_id && isByeSlot(slot));
  const freeCount = freeSlots.length;
  // Kommt auf diese Plätze niemand mehr (#2452: die Quelle wurde zusammengelegt oder schickt weniger weiter), heißt es
  // „bleiben leer“ statt „frei“ - „frei“ klang, als könnte noch jemand dazukommen.
  // Gemischte Runden (#1548, #1590): ein gestrichener Platz ohne Los-Kennung wartet weiter aufs Los (wie slotDrawn) -
  // dort kann noch jemand hinkommen, also nicht „bleibt leer“.
  const stayEmpty = freeCount > 0 && freeSlots.every((slot) => slot.source_result?.skipped && !(slotDraw(slot) && !slot.source_result.draw_id));
  const taken = slots.filter((slot) => slot.registration_id || !isByeSlot(slot));
  const rows = played
    ? [...taken].sort((a, b) => (resultMap.get(a.registration_id)?.rank || 99) - (resultMap.get(b.registration_id)?.rank || 99))
    : taken;
  const filled = slots.filter((slot) => slot.registration_id).length;
  // Die Wörter der Karte aus einer Regel mit der App (lib/bracketGraph.heatText): „4 Spieler · 2 kommen weiter“,
  // „2 kommen weiter → E“, „Die anderen …“, „2 Plätze frei“; der letzte Lauf: „Platz 1 gewinnt“.
  const text = heatText(match, edges, matches, finalId);
  const qualifiers = Number(match.settings?.qualifiers_per_match || 0);
  const isMine = Boolean(mine) && slots.some((slot) => slot.registration_id === mine);
  const live = !finished && isLive(match);
  const name = text.name;
  const meta = text.meta;
  const empty = !filled && slots.every((slot) => !pendingLabel(slot, findMatch));
  const cutAt = qualifiers > 0 && text.cut && qualifiers < rows.length ? qualifiers : 0;
  const cutText = text.cut;
  const dropText = text.rest;
  return (
    <div
      ref={sheetRef}
      data-node={match.id}
      data-testid={`bracket-heat-${match.id}`}
      data-changed={changed ? "true" : undefined}
      data-mine={isMine ? "true" : undefined}
      data-path={nodePathState(active, match.id) || undefined}
      data-open={sheetOpen ? "1" : undefined}
      className={nodeClasses({ live, mine: isMine, changed })}
    >
      <CardHead
        match={match}
        sheetId={sheetId}
        open={sheetOpen}
        onToggle={() => setSheetOpen((value) => !value)}
        title={<span className="block tls-type-small font-bold text-white/85" data-testid={`bracket-heat-title-${match.id}`}>{name}{isMine ? <span className="ml-2 tls-type-label text-brand">Du bist dabei</span> : null}</span>}
        meta={<span className="block tls-type-small leading-snug text-muted-text" data-testid={`bracket-heat-meta-${match.id}`}>{meta}</span>}
      />
      {empty ? (
        <div className="px-3 py-2 tls-type-small italic text-quiet">noch leer</div>
      ) : rows.map((slot, index) => {
        const result = resultMap.get(slot.registration_id);
        const rank = result?.rank || 0;
        const qualified = Boolean(result) && rank > 0 && rank <= (qualifiers || 1) && !isOut(result);
        return (
          <div key={slot.slot ?? index} className="contents">
            <PlayerRow
              match={match}
              slot={slot}
              regMap={regMap}
              findMatch={findMatch}
              result={result}
              played={played}
              qualified={played && qualified}
              isLoser={played && Boolean(slot.registration_id) && !qualified}
              podiumRank={decisive ? podiumMap?.get(slot.registration_id) : null}
              rank={rank}
              score={result?.score ?? result?.points}
              sweep={changed && rank === 1}
              heat
            />
            {cutAt && index === cutAt - 1 ? (
              <div className="tls-bracket-cut" data-testid={`bracket-heat-cut-${match.id}`} data-exit-anchor={`${match.id}:W`}><span>{cutText}</span></div>
            ) : null}
          </div>
        );
      })}
      {/* „2 Plätze frei“ nur, solange der Lauf noch nicht gefahren ist (#2452): danach kommt niemand mehr dazu - die Karte
          sagt mit „2 Spieler“ schon, wie viele gefahren sind. Sonst stand in Lauf G und im Grand Final nach dem Ende
          „2 Plätze frei“, als wäre noch etwas offen. */}
      {freeCount && !empty && !played && !finished ? (
        <div className="px-3 py-1.5 tls-type-small italic text-quiet" data-testid={`bracket-heat-free-${match.id}`}>{stayEmpty ? `${freeCount} ${freeCount === 1 ? "Platz bleibt" : "Plätze bleiben"} leer` : text.free}</div>
      ) : null}
      {dropText && !empty ? (
        <div className="px-3 pb-2 pt-1 tls-type-small text-muted-text" data-testid={dropText.startsWith("Die anderen →") ? `bracket-heat-drop-${match.id}` : `bracket-heat-out-${match.id}`} data-exit-anchor={dropText.startsWith("Die anderen →") ? `${match.id}:L` : undefined}>{dropText}</div>
      ) : null}
      <MatchSheet match={match} id={sheetId} />
    </div>
  );
}

/** Ein Freilos (#1259): eine schmale Zeile „Freilos: Name kommt weiter“ - ohne Zeit und Station. */
function ByeLine({ match, regMap, advance }) {
  const { active } = useContext(PathContext);
  const findMatch = useContext(FinderContext)(match);
  const slot = advance.slot;
  const label = slotLabel(slot, regMap) || pendingLabel(slot, findMatch) || "noch offen";
  const regId = slot.registration_id;
  const path = useContext(PathContext);
  return (
    <div data-node={match.id} data-testid={`bracket-match-v2-${match.id}`} data-path={nodePathState(active, match.id) || undefined} className="tls-bracket-node tls-bracket-node--line">
      <div data-testid={`bracket-bye-${match.id}`} className="flex items-baseline gap-1.5 px-3 py-1.5 tls-type-small text-muted-text" data-slot-anchor={`${match.id}:${slot.slot}`}>
        <span className="tls-type-label text-quiet">Freilos:</span>{" "}
        {regId ? (
          <button type="button" data-path-trigger="1" data-row={`${match.id}:${regId}`} aria-pressed={path.selected === regId} onClick={() => path.toggle(regId)} className="min-w-0 break-words text-left font-semibold text-white/85 hover:text-white">{label}</button>
        ) : <span className="min-w-0 break-words italic">{label}</span>}{" "}
        <span>kommt weiter</span>
      </div>
    </div>
  );
}

/** Entfällt, zusammengelegt, Reset nicht nötig (#1549, #1550): ruhig, eine Zeile. */
function FateLine({ match, fate, heat }) {
  const { state } = useBracketMotionState();
  const title = heat ? `Lauf ${match.match_key || ""}`.trim() : (match.round_label || match.match_key || "Spiel");
  return (
    <div data-node={match.id} data-testid={heat ? `bracket-heat-${match.id}` : `bracket-match-v2-${match.id}`} data-fate={fate.kind} data-motion={state.fade.has(match.id) ? "fade" : undefined} className="tls-bracket-node tls-bracket-node--line tls-bracket-node--fate">
      <div data-testid={`bracket-fate-${match.id}`} className="px-3 py-1.5 tls-type-small text-quiet">
        <span className="font-bold text-white/55">{title}</span>{" · "}
        {fate.kind === "reset" ? <span data-testid="bracket-reset-not-needed">{fate.label}</span> : <span>{fate.label}</span>}
      </div>
    </div>
  );
}

/** Die Karte eines Spiels: Freilos-Zeile, entfällt, Duell oder Lauf. */
export function MatchCard({ match, regMap, podiumMap }) {
  const { decisive } = useContext(GraphContext);
  const heat = !((match.match_type || "duel") === "duel" && (match.slots || []).length <= 2);
  const fate = matchFate(match);
  if (fate) return <FateLine match={match} fate={fate} heat={heat} />;
  const advance = heat ? null : soloAdvance(match);
  if (advance) return <ByeLine match={match} regMap={regMap} advance={advance} />;
  const Card = heat ? HeatCard : DuelCard;
  return <Card match={match} regMap={regMap} podiumMap={podiumMap} decisive={decisive.has(match.id)} />;
}
