import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { AnimatePresence, animate, motion } from "framer-motion";
import { Camera, Star, User as UserIcon, Volume2, VolumeX } from "lucide-react";
import { useModalBehavior } from "@/hooks/useModalBehavior";
import { LevelAvatarFrame } from "@/components/tls/LevelAvatarFrame";
import { ascentMoment } from "@/lib/loewenAufstieg";
import { lazyPage } from "@/lib/chunkReload";
import { motionTransition } from "@/lib/motion";
import { Badge } from "../Badge";
import { MATERIAL_LOOKS, medalTextColor } from "../materials";
import { playMedalBurst } from "../medalBurst";
import { runParticles } from "./particles";
import { LegendBanners, MedalEntrance } from "./stages";
import { sceneProps } from "../scenes/band";
import { particleKind, RECOUNT_SHOWN, counterText, groupTier, impactAt, itemEyebrow, levelTexts, materialLabel, materialOf, recountTexts, stackTexts } from "./select";
import { playCeremonySound, readSoundPrefs, writeSoundPrefs } from "./sounds";
import "./ceremony.css";
import { useLatestRef } from "@/hooks/useLatestRef";

// Erfolge II (E8, #618), neu seit „Erfolge neu, Stufe 2“ (#2740): die Verleihung. Ein Plan (select.js) sagt, welcher
// Ablauf läuft; hier steht die Bühne dazu, wie in der abgenommenen Demo vom 01.12.2026:
// - Ein Erfolg: die Medaille schlägt ein (je Material größer, stages.jsx), darunter Stufe, Name, Beschreibung, die Zeile
//   „Wofür“ (reason_text vom Server, fehlt sie, entfällt sie still) und die Punkte.
// - Ab zwei Erfolgen: die Sammel-Verleihung mit allen Medaillen, dazu „Einzeln ansehen“ - dann je Erfolg ein eigener
//   Auftritt mit Zähler („2 von 5“).
// - Legendär: Banner rollen ab, das Wappen auf dem Tuch, kürzer als früher.
// - Überspringen geht immer (oben rechts, Escape); der Fokus liegt auf dem Hauptknopf; aria-live sagt den Text.
// Der Text hängt nie am Ende einer Animation: er steht im DOM und blendet per CSS ein (ohne Bewegung: sofort da).
// „Dezent“ und „Bewegung reduzieren“ lassen nur ruhiges Einblenden übrig.

const EASE_OUT = [0.23, 1, 0.32, 1];
// Rang-Aufstieg mit Schmieden (#2755): Bühne, Shader und Styles kommen erst beim Rangwechsel (eigener Chunk).
const LoewenSchmiede = lazyPage(() => import("@/components/tls/LoewenSchmiede"));
const EASE_IN_OUT = [0.77, 0, 0.175, 1];

function Particles({ kind, budget, reduced, delay = 0 }) {
  const ref = useRef(null);
  useEffect(() => {
    if (reduced || !ref.current) return undefined;
    const canvas = ref.current;
    let run = null;
    const timer = setTimeout(() => {
      canvas.width = canvas.clientWidth || window.innerWidth;
      canvas.height = canvas.clientHeight || window.innerHeight;
      run = runParticles(canvas, { kind, budget, origin: { x: canvas.width / 2, y: canvas.height * 0.34 } });
    }, delay);
    return () => { clearTimeout(timer); run?.stop(); };
  }, [kind, budget, reduced, delay]);
  if (reduced) return null;
  return <canvas ref={ref} className="tls-ceremony__canvas" data-testid="ceremony-particles" aria-hidden="true" />;
}

// Gruppe abgeschlossen: der Sockel wächst, die sieben Stufen leuchten nacheinander auf.
function GroupPedestal({ plan, reduced }) {
  const top = groupTier(plan);
  const ranks = [1, 2, 3, 4, 5, 6, 7];
  const ladder = ["wood", "iron", "bronze", "silver", "gold", "platinum", "diamond"];
  return (
    <div className="relative mt-3 h-16 w-72 max-w-full mx-auto" data-testid="ceremony-pedestal">
      <div className="absolute inset-x-0 bottom-1" aria-hidden="true">
        <motion.span className="tls-ceremony__pedestal" initial={{ opacity: 0, transform: "scaleY(0.2)" }} animate={{ opacity: 1, transform: "scaleY(1)" }} transition={{ duration: reduced ? 0.2 : 0.6, delay: reduced ? 0 : 0.3, ease: EASE_OUT }} />
      </div>
      <div className="absolute inset-x-0 bottom-8 flex justify-center gap-1.5">
        {ranks.map((rank, i) => (
          <motion.div key={rank} initial={{ opacity: 0.25, transform: `translateY(${reduced ? 0 : 6}px)` }} animate={{ opacity: 1, transform: "translateY(0px)" }} transition={{ delay: reduced ? 0 : 0.9 + i * 0.08, duration: 0.35, ease: EASE_OUT }}>
            <Badge material={ladder[i]} rank={rank} art={top?.art} icon={top?.icon} size="sm" animate={!reduced && i === 6} />
          </motion.div>
        ))}
      </div>
    </div>
  );
}

// Neuberechnung (#2340): alle nachgerechneten Abzeichen auf einer Bühne. Die Zahl zählt hoch, eine Linie zeichnet sich
// darunter nach, die Abzeichen kommen gestaffelt (55 ms) von unten, dann läuft ein Glanz über das Raster und das
// wertvollste hebt sich an. Nur transform und opacity; reduziert bleibt ein Einblenden ohne Bewegung.
const RECOUNT_STAGGER = 0.055;
const RECOUNT_ENTER = 0.45;
const RECOUNT_START = 0.45;

function RecountStage({ plan, reduced }) {
  const total = plan.tiers.length;
  const shownTiers = plan.tiers.slice(0, RECOUNT_SHOWN);
  const more = total - shownTiers.length;
  const [count, setCount] = useState(reduced ? total : 0);
  useEffect(() => {
    if (reduced) { setCount(total); return undefined; }
    const controls = animate(0, total, { duration: Math.min(1.2, 0.4 + total * 0.05), delay: 0.25, ease: EASE_OUT, onUpdate: (value) => setCount(Math.round(value)) });
    return () => controls.stop();
  }, [total, reduced]);
  const settled = RECOUNT_START + (shownTiers.length + (more > 0 ? 1 : 0)) * RECOUNT_STAGGER + RECOUNT_ENTER;
  const enter = (i) => (reduced
    ? { initial: { opacity: 0 }, animate: { opacity: 1 }, transition: { duration: 0.2 } }
    : { initial: { opacity: 0, transform: "translateY(12px) scale(0.9)" }, animate: { opacity: 1, transform: "translateY(0px) scale(1)" }, transition: { duration: RECOUNT_ENTER, delay: RECOUNT_START + i * RECOUNT_STAGGER, ease: EASE_OUT } });
  return (
    <div className="tls-ceremony__recount" data-testid="ceremony-recount">
      <div className="tls-ceremony__recount-count" data-testid="ceremony-recount-count" aria-hidden="true">{count}</div>
      <motion.span
        className="tls-ceremony__recount-trace"
        aria-hidden="true"
        initial={reduced ? { opacity: 0 } : { opacity: 1, transform: "scaleX(0)" }}
        animate={reduced ? { opacity: 1 } : { opacity: 1, transform: "scaleX(1)" }}
        transition={{ duration: reduced ? 0.2 : 0.6, delay: reduced ? 0 : 0.3, ease: EASE_OUT }}
      />
      <div className="tls-ceremony__recount-grid" data-testid="ceremony-recount-grid">
        {shownTiers.map((tier, i) => (
          <motion.div key={tier.code || i} className="tls-ceremony__recount-item" data-testid={`ceremony-recount-badge-${tier.code}`} {...enter(i)}>
            {i === 0 && !reduced ? (
              <motion.div
                className="relative"
                data-testid="ceremony-recount-top"
                initial={{ transform: "translateY(0px) scale(1)" }}
                animate={{ transform: "translateY(-4px) scale(1.08)" }}
                transition={{ type: "spring", duration: 0.5, bounce: 0.2, delay: settled }}
              >
                <motion.span className="tls-ceremony__recount-glow" aria-hidden="true" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.4, delay: settled, ease: EASE_OUT }} />
                <Badge material={tier.material} level={tier.level} rank={tier.rank} art={tier.art} icon={tier.icon} size={48} {...sceneProps(tier)} />
              </motion.div>
            ) : (
              <Badge material={tier.material} level={tier.level} rank={tier.rank} art={tier.art} icon={tier.icon} size={48} {...sceneProps(tier)} />
            )}
          </motion.div>
        ))}
        {more > 0 && (
          <motion.div className="tls-ceremony__recount-more" data-testid="ceremony-recount-more" {...enter(shownTiers.length)}>+{more}</motion.div>
        )}
        {!reduced && (
          <span className="tls-ceremony__recount-shine" aria-hidden="true">
            <motion.span
              className="tls-ceremony__recount-sheen"
              data-testid="ceremony-recount-sheen"
              initial={{ opacity: 0, transform: "translateX(-120%)" }}
              animate={{ opacity: [0, 1, 0], transform: "translateX(120%)" }}
              transition={{ duration: 0.9, delay: settled - 0.15, ease: EASE_IN_OUT }}
            />
          </span>
        )}
      </div>
    </div>
  );
}

// Titel-Banner alle fünf Level und Prestige-Sterne - gleich für beide Level-Bühnen.
function LevelExtras({ levelUp, reduced }) {
  return (
    <>
      {levelUp?.titleChanged && levelUp?.title && (
        <motion.div className="mt-2 px-4 py-1 border rounded-sm tls-type-label" style={{ borderColor: "var(--cer-accent)", color: "var(--cer-accent)" }} initial={{ opacity: 0, transform: `translateY(${reduced ? 0 : 10}px)` }} animate={{ opacity: 1, transform: "translateY(0px)" }} transition={{ delay: reduced ? 0 : 1.3 }} data-testid="ceremony-title-banner">
          Neuer Titel: {levelUp.title}
        </motion.div>
      )}
      {Number(levelUp?.prestige || 0) > 0 && levelUp?.prestigeGained && (
        <div className="mt-2 flex gap-1 text-honor" data-testid="ceremony-prestige-stars" aria-label={`Prestige ${levelUp.prestige}`}>
          {Array.from({ length: Math.min(5, Number(levelUp.prestige)) }).map((_, i) => (
            <motion.span key={i} initial={{ transform: `translateY(${reduced ? 0 : -30}px)`, opacity: 0 }} animate={{ transform: "translateY(0px)", opacity: 1 }} transition={{ delay: reduced ? 0 : 1.4 + i * 0.12 }}><Star className="w-4 h-4 fill-current" /></motion.span>
          ))}
        </div>
      )}
    </>
  );
}

/**
 * Löwen-Rang (#1456): der Aufstiegs-Moment im eigenen Rahmen. Level im Rang - die neuen Rauten springen auf, ein Glanz
 * läuft durch, ein kleiner Effekt der Signatur. Rangwechsel - der alte Rahmen blitzt weg, der neue rastet ein, der große
 * Moment des neuen Rangs läuft. Die Zeremonie selbst zeigt einen Aufstieg nur einmal (LevelUpCelebration merkt sich den
 * gesehenen Stand); „Bewegung reduzieren“ und „dezent“ blenden nur ein und aus.
 */
function AscentPhoto({ user }) {
  return user?.avatar_url ? (
    <img src={user.avatar_url} alt="" className="w-full h-full object-cover" draggable="false" />
  ) : (
    <div className="w-full h-full flex items-center justify-center text-quiet"><UserIcon className="w-1/3 h-1/3" /></div>
  );
}

/** Fläche der Schmiede-Bühne: am Handy etwas kleiner, damit Name und Knopf darunter Platz haben. */
function forgeBox() {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return 190;
  return window.matchMedia("(min-width: 640px)").matches ? 190 : 156;
}

/**
 * Rangwechsel (#2755): der neue Rahmen wird geschmiedet (LoewenSchmiede, eigener Chunk). Bis die Bühne geladen ist,
 * steht der alte Rahmen still - so springt nichts, falls das Netz langsam ist.
 */
function ForgeStage({ moment, levelUp, user, reduced }) {
  const [box] = useState(forgeBox);
  return (
    <div className="relative flex flex-col items-center justify-center h-full" data-testid="ceremony-levelup">
      <div
        className="relative w-full"
        data-testid="loewen-ascent"
        data-kind={moment.kind}
        data-fx={moment.fx}
        data-rank={moment.to.rank}
        data-from-rank={moment.from.rank}
        data-motion={moment.particles ? "full" : "calm"}
      >
        <Suspense fallback={<div className="flex justify-center" aria-hidden="true"><LevelAvatarFrame level={moment.previous} size="card" showBadge={false}><AscentPhoto user={user} /></LevelAvatarFrame></div>}>
          <LoewenSchmiede from={moment.previous} to={moment.level} reduced={reduced || !moment.particles} box={box}>
            <AscentPhoto user={user} />
          </LoewenSchmiede>
        </Suspense>
      </div>
      {/* Der Rang-Name steht schon auf der Bühne - kein zweites Banner „Neuer Titel“. */}
      <LevelExtras levelUp={{ ...levelUp, titleChanged: false }} reduced={reduced} />
    </div>
  );
}

function AscentStage({ moment, levelUp, user, reduced }) {
  if (moment.kind === "rank") return <ForgeStage moment={moment} levelUp={levelUp} user={user} reduced={reduced} />;
  return (
    <div className="relative flex flex-col items-center justify-center h-full" data-testid="ceremony-levelup">
      <div
        className="relative"
        data-testid="loewen-ascent"
        data-kind={moment.kind}
        data-fx={moment.fx}
        data-rank={moment.to.rank}
        data-from-rank={moment.from.rank}
        data-motion={moment.particles ? "full" : "calm"}
        aria-hidden="true"
      >
        <LevelAvatarFrame level={moment.level} size="card" ascent={moment}>
          <AscentPhoto user={user} />
        </LevelAvatarFrame>
      </div>
      <LevelExtras levelUp={levelUp} reduced={reduced} />
    </div>
  );
}

// Level-up: die alte Zahl bricht auf, die neue fällt ein; Titel alle fünf Level, Sterne bei Prestige.
function LevelUpStage({ levelUp, reduced }) {
  const level = Number(levelUp?.level || 1);
  const previous = Number(levelUp?.previous || level - 1);
  const [shown, setShown] = useState(reduced ? level : previous);
  useEffect(() => {
    if (reduced) { setShown(level); return undefined; }
    const timer = setTimeout(() => setShown(level), 900);
    return () => clearTimeout(timer);
  }, [level, reduced]);
  return (
    <div className="relative flex flex-col items-center justify-center h-full" data-testid="ceremony-levelup">
      <div className="relative h-24 flex items-center justify-center">
        <AnimatePresence mode="popLayout" initial={false}>
          {shown === previous && !reduced ? (
            <motion.div key="old" className="tls-ceremony__levelnum flex" exit={{ opacity: 0 }}>
              <motion.span initial={{ transform: "translateX(0px) rotate(0deg)" }} exit={{ transform: "translateX(-40px) rotate(-18deg)", opacity: 0 }} transition={{ duration: 0.4 }}>{String(previous).slice(0, Math.ceil(String(previous).length / 2))}</motion.span>
              <motion.span initial={{ transform: "translateX(0px) rotate(0deg)" }} exit={{ transform: "translateX(40px) rotate(18deg)", opacity: 0 }} transition={{ duration: 0.4 }}>{String(previous).slice(Math.ceil(String(previous).length / 2))}</motion.span>
            </motion.div>
          ) : (
            <motion.div key="new" className="tls-ceremony__levelnum" data-testid="ceremony-level-number" initial={reduced ? { opacity: 0 } : { transform: "translateY(-120px) scale(1.3)", opacity: 0 }} animate={{ transform: "translateY(0px) scale(1)", opacity: 1 }} transition={{ type: "spring", stiffness: 380, damping: 14 }}>
              {level}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
      <LevelExtras levelUp={levelUp} reduced={reduced} />
    </div>
  );
}

// Sammel-Verleihung (#2740): alle Medaillen gemeinsam, je eine kleine Karte mit Name, Stufe und „Wofür“. Die Karten
// kommen gestaffelt (70 ms), jede Medaille sprüht kurz ihre Teilchen - ruhig, höchstens acht auf einmal.
const STACK_STAGGER_MS = 70;
const STACK_BURSTS = 8;

function StackItem({ tier, index, reduced, hostRef }) {
  const medalRef = useRef(null);
  const material = materialOf(tier);
  useEffect(() => {
    if (reduced || index >= STACK_BURSTS) return undefined;
    const timer = setTimeout(() => playMedalBurst(medalRef.current, material, { host: hostRef?.current || null, move: false, calm: 0.3 }), 400 + index * STACK_STAGGER_MS);
    return () => clearTimeout(timer);
  }, [reduced, index, material, hostRef]);
  const why = tier.reason_text || tier.description;
  return (
    <li className="tls-ceremony__item" style={{ "--d": `${index * STACK_STAGGER_MS}ms` }} data-testid={`ceremony-item-${tier.code}`}>
      <span ref={medalRef} className="tls-ceremony__item-medal">
        <Badge material={material} level={tier.level} rank={tier.rank} art={tier.art} icon={tier.icon} size={72} {...sceneProps(tier)} />
      </span>
      <span className="font-semibold text-white tls-wrap">{tier.name}</span>
      <span className="tls-type-label" style={{ color: medalTextColor(material) }}>{materialLabel(tier, material)}</span>
      {why && <span className="tls-type-small text-muted-text tls-wrap" data-testid={tier.reason_text ? "ceremony-item-why" : undefined}>{why}</span>}
    </li>
  );
}

const BUTTON = "tls-btn relative inline-flex items-center justify-center gap-2 min-h-11 px-4 py-2 rounded-sm tls-type-label";

export function Ceremony({ plan, onClose, user = null, reduced = false, autoClose = true, sound = "auto" }) {
  const isStack = plan.sequence === "stack";
  const isRecount = plan.sequence === "recount";
  const isLevelOnly = plan.sequence === "levelup";
  const [mode, setMode] = useState(isStack ? "overview" : "single");
  const [index, setIndex] = useState(0);
  const [phase, setPhase] = useState(isLevelOnly ? "level" : "badge");
  const [paused, setPaused] = useState(false);
  const [muted, setMuted] = useState(() => (sound === "auto" ? readSoundPrefs(user).muted : sound === "off"));
  const rootRef = useRef(null);
  const primaryRef = useRef(null);

  // Die Übersicht gilt nur, solange Abzeichen dran sind - im Level-Aufstieg danach steht dessen Bühne (Review #2740).
  const overview = isStack && mode === "overview" && phase === "badge";
  const oneByOne = isStack && mode === "single";
  const total = isStack ? plan.items.length : 1;
  const last = !oneByOne || index >= total - 1;
  // Der Erfolg, der gerade auf der Bühne steht - bei „Einzeln ansehen“ der aus der Reihe, sonst das ganze Paket.
  const item = oneByOne
    ? plan.items[index]
    : { tier: plan.top, sequence: plan.sequence, material: plan.material, entrance: plan.entrance, accent: plan.accent, duration: plan.duration, sound: plan.sound, particles: plan.particles, shareId: plan.shareId };
  const tier = item.tier;
  const showBadge = phase === "badge" && !isLevelOnly;
  const levelPhase = !showBadge;
  const material = item.material;
  const look = MATERIAL_LOOKS[material] || MATERIAL_LOOKS.gold;
  const accent = item.accent || plan.accent;
  const stepDuration = reduced ? Math.min(item.duration, 4500) : item.duration;
  // Der Aufstiegs-Moment des Löwen-Rangs (#1456) - nicht bei Prestige; ruhig bei reduzierter Bewegung.
  const moment = useMemo(() => ascentMoment(plan.levelUp, { reduced }), [plan.levelUp, reduced]);
  const rankText = moment?.kind === "rank" ? `Neuer Rang: ${moment.to.name}` : null;

  // Klang beim Öffnen, wie bisher einmal je Verleihung - in der Admin-Vorschau fest an oder aus. Bei „Einzeln ansehen“
  // klingt jeder Erfolg mit seinem eigenen Material.
  useEffect(() => {
    if (sound === "off") return;
    playCeremonySound(plan.sound, { user, force: sound === "on" });
  }, [plan, user, sound]);
  // Nur beim Wechsel des Erfolgs, nicht beim Stummschalten - Stumm und Konto kommen deshalb über eine Referenz.
  const soundState = useLatestRef({ muted, user });
  const itemSound = oneByOne ? item.sound : null;
  useEffect(() => {
    if (!itemSound || sound === "off" || soundState.current.muted) return;
    playCeremonySound(itemSound, { user: soundState.current.user, force: sound === "on" });
  }, [itemSound, index, sound, soundState]);

  // Schließen nur einmal (Review #2740): ein Doppelklick, Escape oder Tipp während des Ausblendens darf kein zweites
  // „weiter“ an die Warteschlange schicken - sonst gälte das nächste Paket als gesehen, ohne je da gewesen zu sein.
  const closedRef = useRef(false);
  const close = useCallback(() => {
    if (closedRef.current) return;
    closedRef.current = true;
    onClose?.();
  }, [onClose]);

  // Weiter: zum nächsten Erfolg, dann zum Level-Aufstieg (falls einer dabei ist), dann zu.
  const advance = useCallback(() => {
    if (closedRef.current) return;
    // Mit Obergrenze: Timer und Tippen im selben Moment dürfen nicht über den letzten Erfolg hinaus zählen (#2742).
    if (phase === "badge" && oneByOne && index < total - 1) { setIndex((i) => Math.min(total - 1, i + 1)); return; }
    if (phase === "badge" && plan.levelUp && !isLevelOnly) { setPhase("level"); return; }
    close();
  }, [phase, oneByOne, index, total, plan.levelUp, isLevelOnly, close]);

  // Automatisch weiter, außer die Maus liegt drauf. Die Sammel-Verleihung bleibt offen, bis man klickt (Fabian 01.12.):
  // Übersicht, letzter Erfolg und der Aufstieg danach warten - nur „Einzeln ansehen“ blättert von selbst weiter.
  const autoNext = !isStack || (oneByOne && phase === "badge" && index < total - 1);
  const waitMs = levelPhase && !isLevelOnly ? 6000 : (isRecount || isLevelOnly || !oneByOne) ? (reduced ? Math.min(plan.duration, 4500) : plan.duration) : stepDuration;
  useEffect(() => {
    if (!autoClose || paused || !autoNext) return undefined;
    const timer = setTimeout(advance, waitMs);
    return () => clearTimeout(timer);
  }, [autoClose, paused, autoNext, waitMs, advance, mode, index, phase]);

  const cardRef = useModalBehavior(true, close);
  // Der Fokus liegt immer auf dem Hauptknopf - auch nach „Einzeln ansehen“ und bei jedem nächsten Erfolg.
  useEffect(() => {
    primaryRef.current?.focus?.({ preventScroll: true });
  }, [mode, index, phase]);

  const toggleMute = useCallback((event) => {
    event.stopPropagation();
    const next = !muted;
    setMuted(next);
    writeSoundPrefs({ muted: next });
    if (!next) playCeremonySound(item.sound || plan.sound, { user, force: true });
  }, [muted, item.sound, plan.sound, user]);

  // Texte: Zeile darüber, Überschrift, Beschreibung, Wofür, Punkte.
  const sequence = item.sequence;
  const stackCopy = isStack ? stackTexts(plan) : null;
  let eyebrow;
  let heading;
  if (levelPhase) {
    const texts = levelTexts(plan.levelUp);
    // Beim Rangwechsel nennt die Schmiede-Bühne den neuen Rang (#2755); die Zeile darüber bleibt beim Level.
    eyebrow = isLevelOnly ? texts.sub : texts.phaseSub;
    heading = isLevelOnly ? texts.heading : texts.phaseHeading;
  } else if (isRecount) {
    ({ sub: eyebrow, heading } = recountTexts(plan.tiers.length));
  } else if (overview) {
    eyebrow = stackCopy.eyebrow;
    heading = stackCopy.heading;
  } else {
    eyebrow = plan.catchUp && !oneByOne ? `Während du weg warst · ${materialLabel(tier, material)}` : itemEyebrow(tier, sequence, plan);
    heading = tier?.name || look.name;
  }
  const description = showBadge && !overview && !isRecount ? tier?.description : null;
  const reason = showBadge && !overview && !isRecount ? tier?.reason_text || null : null;
  const points = showBadge ? (overview || isRecount ? plan.points : Number(tier?.points || 0)) : 0;
  const dialogLabel = levelPhase || isRecount || overview ? heading : `Neuer Erfolg: ${heading}`;
  const liveText = levelPhase
    ? `${heading}. ${eyebrow}${rankText ? `. ${rankText}` : ""}`
    : overview || isRecount
      ? `${heading}. ${plan.tiers.map((t) => `${t.name}, ${t.material_name || materialLabel(t)}, plus ${t.points} Punkte`).join(". ")}${plan.levelUp ? `. Level ${plan.levelUp.level}` : ""}${rankText ? `. ${rankText}` : ""}`
      : `${oneByOne ? `${counterText(index, total)}. ` : ""}${eyebrow}. ${heading}${reason ? `. ${reason}` : ""}${points ? `. Plus ${points} Punkte` : ""}${plan.levelUp && last ? `. Level ${plan.levelUp.level}` : ""}${rankText && last ? `. ${rankText}` : ""}`;
  // Ohne Bewegung steht der Text sofort; sonst blendet er ab dem Aufsetzen der Medaille ein.
  const textFrom = reduced || levelPhase || overview || isRecount ? 0 : impactAt(material);
  const stageKey = `${plan.id}-${mode}-${index}-${phase}`;
  const shareTo = item.shareId ? `/achievements/a/${encodeURIComponent(item.shareId)}` : "/u/me?tab=achievements";
  const legendary = showBadge && !overview && sequence === "legendary";
  const primaryLabel = levelPhase ? "Fertig" : oneByOne && !last ? "Nächster Erfolg" : plan.levelUp && !isLevelOnly ? "Weiter" : "Fertig";
  const skipLabel = oneByOne || (levelPhase && isStack) ? "Alle überspringen" : "Überspringen";
  const particles = levelPhase ? (!moment ? { kind: "glint", budget: plan.particles } : null)
    : isRecount ? { kind: particleKind(plan.material), budget: plan.particles }
      : legendary ? { kind: "flame", budget: item.particles, delay: impactAt("legendary") } : null;

  return (
    <motion.div
      ref={rootRef}
      className="tls-ceremony"
      style={{ "--cer-accent": accent, "--cer-text": overview || isRecount ? "var(--tls-brand)" : medalTextColor(levelPhase ? plan.material : material) }}
      role="dialog"
      aria-modal="true"
      aria-label={dialogLabel}
      data-testid="achievement-unlock-overlay"
      data-sequence={plan.sequence}
      data-material={overview ? plan.material : material}
      data-entrance={showBadge && !overview && !isRecount ? item.entrance : undefined}
      data-mode={isStack ? mode : undefined}
      data-reduced={reduced ? "true" : undefined}
      // Einblenden per CSS (ceremony.css) - die Bühne ist nie unsichtbar, nur weil ein Skript-Takt ausfällt. Ausblenden
      // übernimmt framer beim Schließen.
      initial={false}
      exit={{ opacity: 0, transition: motionTransition("fast") }}
      onClick={(event) => { if (event.target?.hasAttribute?.("data-ceremony-empty")) close(); }}
      data-ceremony-empty=""
    >
      {/* Ein Tipp ins Leere (Hintergrund, Rand) schließt wie bisher - auf Text, Medaillen und Knöpfe nicht. */}
      <div className={`tls-ceremony__backdrop ${legendary ? "tls-ceremony__backdrop--legend" : ""}`} data-ceremony-empty="" />
      {legendary && !reduced && <LegendBanners key={`${stageKey}-banners`} tier={tier} />}
      {showBadge && !overview && sequence === "diamond" && !reduced && <span className="tls-ceremony__prism" data-testid="ceremony-prism" aria-hidden="true" />}
      {showBadge && sequence === "category" && !reduced && <span className="tls-ceremony__flood" data-testid="ceremony-flood" aria-hidden="true" />}
      {particles && <Particles key={`${stageKey}-particles`} kind={particles.kind} budget={particles.budget} delay={particles.delay || 0} reduced={reduced} />}
      <span className="tls-ceremony__live-text" aria-live="polite" data-testid="ceremony-live">{liveText}</span>

      <div
        ref={cardRef}
        tabIndex={-1}
        className="tls-ceremony__card"
        data-ceremony-empty=""
        onMouseEnter={() => setPaused(true)}
        onMouseLeave={() => setPaused(false)}
      >
        <div className="tls-ceremony__top" data-testid="ceremony-topbar">
          <div className="flex items-center gap-2">
            {oneByOne && showBadge && <span className="tls-ceremony__count tls-type-num" data-testid="ceremony-counter">{counterText(index, total)}</span>}
            <button type="button" onClick={toggleMute} data-testid="achievement-unlock-mute" className="tls-ceremony__icon" aria-label={muted ? "Ton einschalten" : "Ton ausschalten"}>
              {muted ? <VolumeX className="w-5 h-5" aria-hidden="true" /> : <Volume2 className="w-5 h-5" aria-hidden="true" />}
            </button>
          </div>
          <button type="button" onClick={close} data-testid="achievement-unlock-close" className={`${BUTTON} tls-btn--quiet tls-ceremony__skip`}>
            {skipLabel}
          </button>
        </div>

        <div className={`tls-ceremony__body ${overview ? "tls-ceremony__body--wide" : ""}`}>
          {overview ? (
            <div className="tls-ceremony__overview" key={stageKey} data-testid="ceremony-overview">
              <div className="tls-ceremony__text" style={{ "--t0": "0ms" }}>
                <span className="tls-ceremony__eyebrow tls-type-label" style={{ "--i": 0 }} data-testid="ceremony-sub">{eyebrow}</span>
                <h2 className="tls-type-section tls-wrap" style={{ "--i": 1 }} data-testid="ceremony-heading">{heading}</h2>
                {points > 0 && <span className="tls-ceremony__points tls-type-num" style={{ "--i": 2 }} data-testid="ceremony-points">+{points} Punkte</span>}
              </div>
              <ul className="tls-ceremony__grid" data-testid="ceremony-grid">
                {plan.tiers.map((t, i) => <StackItem key={t.code || i} tier={t} index={i} reduced={reduced} hostRef={rootRef} />)}
              </ul>
              {plan.firstEver && (
                <p className="tls-type-small text-muted-text max-w-md mx-auto text-center" data-testid="ceremony-first-text">
                  Das sind deine ersten Erfolge. Jeder Erfolg bringt Punkte und Erfahrung, hebt dein Level und schmückt dein Profil – alle Ziele und wie du sie schaffst stehen im Schaukasten.
                </p>
              )}
            </div>
          ) : (
            <>
              <div className={`tls-ceremony__stage ${moment && levelPhase ? `tls-ceremony__stage--ascent${moment.kind === "rank" ? " tls-ceremony__stage--forge" : ""}` : ""} ${isRecount ? "tls-ceremony__stage--recount" : ""}`} data-testid="ceremony-stage" data-phase={phase} key={stageKey}>
                {showBadge && sequence === "category" && <span className={`tls-ceremony__vitrine ${reduced ? "" : "tls-ceremony__vitrine--in"}`} data-testid="ceremony-vitrine" aria-hidden="true" />}
                {showBadge && isRecount ? (
                  <RecountStage plan={plan} reduced={reduced} />
                ) : showBadge ? (
                  <MedalEntrance tier={tier} material={material} reduced={reduced} hostRef={rootRef} />
                ) : moment ? (
                  <AscentStage moment={moment} levelUp={plan.levelUp} user={user} reduced={reduced} />
                ) : (
                  <LevelUpStage levelUp={plan.levelUp || {}} reduced={reduced} />
                )}
              </div>
              <div className="tls-ceremony__text" style={{ "--t0": `${textFrom}ms` }} key={`${stageKey}-text`}>
                <span className="tls-ceremony__eyebrow tls-type-label" style={{ "--i": 0 }} data-testid="ceremony-sub">{eyebrow}</span>
                <h2 className="tls-type-section tls-wrap" style={{ "--i": 1 }} data-testid="ceremony-heading">{heading}</h2>
                {description && <p className="tls-type-small text-muted-text tls-wrap" style={{ "--i": 2 }} data-testid="ceremony-description">{description}</p>}
                {reason && <p className="tls-ceremony__why tls-wrap" style={{ "--i": 3 }} data-testid="ceremony-why">{reason}</p>}
                {points > 0 && <span className="tls-ceremony__points tls-type-num" style={{ "--i": 4 }} data-testid="ceremony-points">+{points} Punkte</span>}
                {sequence === "first" && showBadge && (
                  <p className="tls-type-small text-muted-text max-w-md" style={{ "--i": 5 }} data-testid="ceremony-first-text">
                    Das war dein erster Erfolg. Jeder Erfolg bringt Punkte und Erfahrung, hebt dein Level und schmückt dein Profil – alle Ziele und wie du sie schaffst stehen im Schaukasten.
                  </p>
                )}
              </div>
              {sequence === "group" && showBadge && <GroupPedestal plan={plan} reduced={reduced} />}
            </>
          )}

          <div className="tls-ceremony__actions">
            {overview && (
              <button type="button" onClick={() => { setMode("single"); setIndex(0); }} className={`${BUTTON} tls-btn--secondary`} data-testid="ceremony-one-by-one">
                Einzeln ansehen
              </button>
            )}
            {isRecount && showBadge && (
              <Link to="/u/me?tab=achievements" onClick={close} className={`${BUTTON} tls-btn--secondary`} data-testid="ceremony-recount-link">Alle ansehen</Link>
            )}
            {(sequence === "first" || (overview && plan.firstEver)) && showBadge && (
              <Link to="/achievements" onClick={close} className={`${BUTTON} tls-btn--secondary`} data-testid="ceremony-showcase-link">Zum Schaukasten</Link>
            )}
            {legendary && (
              <Link to={shareTo} onClick={close} className={`${BUTTON} tls-btn--secondary`} data-testid="ceremony-photo-mode"><Camera className="w-4 h-4" aria-hidden="true" /> Fotomodus</Link>
            )}
            <button ref={primaryRef} type="button" onClick={advance} className={`${BUTTON} tls-btn--primary`} data-testid="ceremony-continue">
              {primaryLabel}
            </button>
          </div>
        </div>
      </div>
    </motion.div>
  );
}
