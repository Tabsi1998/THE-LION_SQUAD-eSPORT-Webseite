import type { Placement } from "../../lib/placementMoment";
import { type CeremonyContext, type CeremonyPackage, type CeremonyTier, type LevelUp, planCeremony } from "./select";

// Erfolge II (E13, #623): die Zeremonie-Warteschlange der App - wie im Web (queue.js). Nie zwei Fenster
// zugleich; Pakete, die kurz nacheinander kommen, werden zu einem zusammengelegt; ein Level-up hängt sich an
// das laufende Paket, statt danach ein zweites Fenster zu öffnen. Ein kleiner Store ohne Abhängigkeiten,
// den React über useSyncExternalStore liest.

export const BUNDLE_WINDOW_MS = 1500;

/** Die Prüfung vor dem Anzeigen (#2450): gibt die Stufen und das Level-up zurück, die noch zu feiern sind - oder null (alles bleibt). */
export type CeremonyCheck = (entry: QueueEntry) => Promise<{ tiers?: CeremonyTier[]; levelUp?: LevelUp | null } | null>;
export type QueueEntry = {
  id: string;
  tiers: CeremonyTier[];
  context: CeremonyContext;
  levelUp: LevelUp | null;
  onDone?: ((entry: QueueEntry) => void) | null;
  check?: CeremonyCheck | null;
  checked?: boolean;
  /** Sieger-Moment (#1180): ein Turnier-Platz - eigenes Paket, gezeigt von components/PlacementMoment. */
  placement?: Placement | null;
};
type EnqueueInput = CeremonyPackage & { onDone?: ((entry: QueueEntry) => void) | null; check?: CeremonyCheck | null; placement?: Placement | null };

/** Hat das Paket etwas zu zeigen? Ein Turnier-Platz immer, sonst entscheidet die Planung der Erfolgs-Zeremonie. */
export function showable(entry: QueueEntry | null | undefined): boolean {
  return Boolean(entry && (entry.placement || planCeremony(entry)));
}

// Zwei Pakete werden eins: beide Aufräum-Schritte laufen (z. B. „gesehen“ für beide, #2450) - keiner geht verloren.
function chain(first?: ((entry: QueueEntry) => void) | null, second?: ((entry: QueueEntry) => void) | null) {
  if (!first) return second || null;
  if (!second) return first;
  return (entry: QueueEntry) => {
    try { first(entry); } finally { second(entry); }
  };
}

export function createCeremonyQueue({ now = () => Date.now(), bundleMs = BUNDLE_WINDOW_MS }: { now?: () => number; bundleMs?: number } = {}) {
  const listeners = new Set<() => void>();
  const state: { current: QueueEntry | null; pending: QueueEntry[]; lastEnqueueAt: number } = { current: null, pending: [], lastEnqueueAt: 0 };

  function emit() {
    for (const listener of listeners) listener();
  }

  function mergeInto(target: QueueEntry, pkg: EnqueueInput): QueueEntry {
    const seen = new Set(target.tiers.map((t) => t.code));
    for (const tier of pkg.tiers || []) {
      if (!seen.has(tier.code)) {
        target.tiers.push(tier);
        seen.add(tier.code);
      }
    }
    target.context = { ...target.context, ...(pkg.context || {}) };
    if (pkg.levelUp) target.levelUp = pkg.levelUp;
    target.onDone = chain(target.onDone, pkg.onDone);
    target.check = target.check || pkg.check || null;
    return target;
  }

  function advance(): QueueEntry | null {
    const finished = state.current;
    state.current = null;
    if (finished?.onDone) {
      try { finished.onDone(finished); } catch { /* Aufräumen darf nichts anhalten */ }
    }
    while (state.pending.length) {
      const next = state.pending.shift() as QueueEntry;
      if (showable(next)) {
        state.current = next;
        break;
      }
      if (next.onDone) {
        try { next.onDone(next); } catch { /* wie oben */ }
      }
    }
    emit();
    return state.current;
  }

  // Sieger-Moment (#1180, wie im Web): ein Turnier-Platz ist ein eigenes Paket - nie mit Erfolgen verschmolzen, und er
  // steht vor Erfolgen, die noch warten (der Platz zuerst, dann der dabei freigeschaltete Erfolg). Ein laufender bleibt.
  function enqueuePlacement(pkg: EnqueueInput & { placement: Placement }): QueueEntry {
    const entry: QueueEntry = { id: pkg.id || `placement-${pkg.placement.key}`, tiers: [], context: {}, levelUp: null, placement: pkg.placement, onDone: pkg.onDone || null };
    const firstOther = state.pending.findIndex((item) => !item.placement);
    if (firstOther < 0) state.pending.push(entry);
    else state.pending.splice(firstOther, 0, entry);
    if (!state.current) advance();
    else emit();
    return entry;
  }

  function enqueue(pkg?: EnqueueInput | null): QueueEntry | null {
    if (pkg?.placement) return enqueuePlacement(pkg as EnqueueInput & { placement: Placement });
    if (!pkg || (!(pkg.tiers || []).length && !pkg.levelUp)) return null;
    const stamp = now();
    const last = state.pending[state.pending.length - 1];
    let entry: QueueEntry;
    if (last && !last.placement && stamp - state.lastEnqueueAt <= bundleMs) {
      entry = mergeInto(last, pkg);
    } else if (!last && state.current && !state.current.placement && pkg.levelUp && !(pkg.tiers || []).length) {
      // Ein Level-up während einer laufenden Zeremonie wird Teil davon (am Ende gezeigt). Der Sieger-Moment zeigt kein
      // Level - dort käme es nie auf die Bühne; es wartet als eigenes Paket.
      state.current = { ...state.current, levelUp: pkg.levelUp, onDone: chain(state.current.onDone, pkg.onDone) };
      state.lastEnqueueAt = stamp;
      emit();
      return state.current;
    } else {
      entry = { id: pkg.id || `pkg-${stamp}-${Math.random().toString(36).slice(2, 7)}`, tiers: [...(pkg.tiers || [])], context: { ...(pkg.context || {}) }, levelUp: pkg.levelUp || null, onDone: pkg.onDone || null, check: pkg.check || null, checked: false };
      state.pending.push(entry);
    }
    state.lastEnqueueAt = stamp;
    if (!state.current) advance();
    else emit();
    return entry;
  }

  // Die Prüfung vor dem Anzeigen (#2450) ist durch: was andere Geräte schon gesehen haben, ist herausgenommen. Bleibt
  // nichts zu feiern, geht es gleich zum nächsten Paket - der Aufräum-Schritt läuft trotzdem.
  function refine(id: string, patch: { tiers?: CeremonyTier[]; levelUp?: LevelUp | null } = {}): QueueEntry | null {
    if (!state.current || state.current.id !== id) return state.current;
    // Nur was die Prüfung kennt: Stufen und Level-up - Kennung, Kontext und Aufräum-Schritt bleiben.
    const next: QueueEntry = { ...state.current, checked: true };
    if (Array.isArray(patch?.tiers)) next.tiers = patch.tiers;
    if (patch && "levelUp" in patch) next.levelUp = patch.levelUp || null;
    state.current = next;
    if (!planCeremony(state.current)) return advance();
    emit();
    return state.current;
  }

  function clear() {
    state.pending = [];
    state.current = null;
    emit();
  }

  return {
    enqueue,
    advance,
    refine,
    clear,
    getCurrent: () => state.current,
    getPendingCount: () => state.pending.length,
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => { listeners.delete(listener); };
    },
  };
}

export type CeremonyQueue = ReturnType<typeof createCeremonyQueue>;

export const ceremonyQueue = createCeremonyQueue();

/** Bequeme Einstiege: Stufen (frisch aus /achievements/me) oder ein Level-up. */
export function enqueueCeremony(tiers: CeremonyTier[], context: CeremonyContext = {}, extra: Partial<EnqueueInput> = {}) {
  return ceremonyQueue.enqueue({ tiers, context, ...extra });
}

export function enqueueLevelUp(levelUp: LevelUp, extra: Partial<EnqueueInput> = {}) {
  return ceremonyQueue.enqueue({ tiers: [], levelUp, ...extra });
}
