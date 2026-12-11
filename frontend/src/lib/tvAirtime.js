// Bildzeit am TV (#1955, TAB-527): die TV-Seite misst, wie lange welcher Sponsor im Bild war, und meldet alle 30 Sekunden
// nur Sekunden je Sponsor und Art („moment“ = Sponsor-Moment, „presented“ = „Runde präsentiert von“). Keine Kennung, kein
// Cookie. Gezählt wird nur, solange die Seite sichtbar ist - ein verdeckter Tab ist kein Bild auf der Leinwand.
export const AIRTIME_BEAT_MS = 30000;

function keyOf(item) {
  return `${item.sponsorId}::${item.kind}`;
}

/** Was gerade im Bild ist, als Liste ohne Doppelte: `[{ sponsorId, kind }]`. */
export function shownSponsors(entries = []) {
  const seen = new Map();
  for (const entry of entries) {
    const sponsorId = entry?.sponsor?.id;
    if (!sponsorId || !entry.kind) continue;
    const item = { sponsorId, kind: entry.kind };
    seen.set(keyOf(item), item);
  }
  return [...seen.values()];
}

/** Ein Zähler: `show(list, now, visible)` beim Wechsel, `drain(now, visible)` zum Melden. */
export function createAirtimeMeter(startMs = 0) {
  let current = [];
  let since = startMs;
  let visibleNow = true;
  const sum = new Map();

  function settle(now) {
    const elapsed = Math.max(0, now - since);
    if (visibleNow && elapsed > 0) {
      for (const item of current) {
        const key = keyOf(item);
        sum.set(key, { ...item, ms: (sum.get(key)?.ms || 0) + elapsed });
      }
    }
    since = now;
  }

  return {
    show(list, now, visible = true) {
      settle(now);
      current = list || [];
      visibleNow = visible;
    },
    drain(now, visible = visibleNow) {
      settle(now);
      visibleNow = visible;
      const items = [];
      for (const [key, value] of sum) {
        const seconds = Math.floor(value.ms / 1000);
        if (seconds <= 0) continue;
        items.push({ sponsor_id: value.sponsorId, kind: value.kind, seconds });
        // Bruchteile bleiben für die nächste Meldung stehen.
        sum.set(key, { ...value, ms: value.ms - seconds * 1000 });
      }
      return items;
    },
  };
}
