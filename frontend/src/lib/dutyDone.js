// Dienstplan (#2635, Stufe 4, Teil 1): „Geleistet“ bzw. „nicht erschienen“ nach dem Beginn eines Dienstes - reine Rechnung für den
// Reiter „Geleistet“ der Leitung. Erfassen lässt sich, was der Server mit `can_mark` freigibt (Dienst, Plan veröffentlicht, begonnen).

export const DONE_CHIP = {
  done: { kind: "joined", label: "Geleistet" },
  no_show: { kind: "problem", label: "Nicht erschienen" },
  open: { kind: "waiting", label: "Offen" },
};

export const MINUTES_MAX = 24 * 60;

/** Der Stand eines Dienstes für den Chip: `done`, `no_show` oder `open`. */
export function doneKey(shift) {
  return shift?.done_state === "done" || shift?.done_state === "no_show" ? shift.done_state : "open";
}

/**
 * Die erfassbaren und die schon erfassten Dienste je Tag (Tage in der Reihenfolge des Plans, je Tag nach Beginn und Name) - dazu,
 * wie viele noch nicht begonnen haben (`later`) und die Kennungen der offenen (`openIds`, für „Alle offenen als geleistet“). Ein
 * erfasster Dienst eines gelöschten Kontos (`gone`) steht mit drin, auch wenn er sich nicht mehr erfassen lässt (QA #2843).
 */
export function doneGroups(view) {
  const days = view?.event?.days || [];
  const areas = new Map((view?.roster?.areas || []).map((area) => [area.id, area]));
  const duties = (view?.shifts || []).filter((shift) => shift.kind === "duty");
  const markable = duties.filter((shift) => shift.can_mark);
  const listed = duties.filter((shift) => shift.can_mark || doneKey(shift) !== "open");
  const order = new Map(days.map((day, index) => [day.date, index]));
  const byDay = new Map();
  for (const shift of listed) {
    if (!byDay.has(shift.event_day)) byDay.set(shift.event_day, []);
    byDay.get(shift.event_day).push({ ...shift, area_name: areas.get(shift.area_id)?.name || "Bereich" });
  }
  const groups = [...byDay.entries()]
    .sort(([a], [b]) => (order.get(a) ?? 99) - (order.get(b) ?? 99) || String(a).localeCompare(String(b)))
    .map(([date, rows]) => ({
      date,
      rows: rows.sort((a, b) => String(a.start_at).localeCompare(String(b.start_at)) || String(a.name).localeCompare(String(b.name), "de")),
    }));
  return {
    groups,
    later: duties.length - listed.length,
    openIds: markable.filter((shift) => doneKey(shift) === "open").map((shift) => shift.id),
  };
}

/** Minuten aus dem Formular: ganze Zahl von 1 bis 24 Std. - sonst `null`. */
export function parseMinutes(value) {
  const text = String(value ?? "").trim();
  if (!/^\d+$/.test(text)) return null;
  const minutes = Number(text);
  return minutes >= 1 && minutes <= MINUTES_MAX ? minutes : null;
}
