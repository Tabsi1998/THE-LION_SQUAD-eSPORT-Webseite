// Die eine Datumsform der Seite (#1307) für die Abnahme-Specs, die gegen den echten Server laufen und darum keine feste Uhr
// haben: „Do 18. November 2027“ bzw. „Sa 5. Dezember · 00:00“ - Wochentag kurz, Monat ausgeschrieben (österreichisch
// „Jänner“), das Jahr nur, wenn es nicht das laufende in Wien ist. Ohne „heute“/„morgen“: Die Specs prüfen Termine, die
// mindestens einige Tage entfernt liegen. Maßgeblich bleibt frontend/src/lib/datetime.js (formatWhen).
const WEEKDAYS = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];
const MONTHS = ["Jänner", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"];

function viennaParts(value) {
  const parts = Object.fromEntries(new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Vienna", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).formatToParts(new Date(value)).map((part) => [part.type, part.value]));
  return { year: Number(parts.year), month: Number(parts.month), day: Number(parts.day), clock: `${parts.hour}:${parts.minute}` };
}

const currentYear = () => viennaParts(Date.now()).year;

function dayText(year, month, day) {
  const weekday = WEEKDAYS[new Date(Date.UTC(year, month - 1, day)).getUTCDay()];
  return `${weekday} ${day}. ${MONTHS[month - 1]}${year === currentYear() ? "" : ` ${year}`}`;
}

/** Ein Kalendertag („2027-11-18“ oder Millisekunden um Mitternacht UTC): „Do 18. November 2027“. */
function dayWhen(value) {
  const iso = typeof value === "string" ? value.slice(0, 10) : new Date(value).toISOString().slice(0, 10);
  const [year, month, day] = iso.split("-").map(Number);
  return dayText(year, month, day);
}

/** Ein Zeitpunkt in Wiener Zeit: „Sa 5. Dezember · 00:00“. */
function momentWhen(value) {
  const parts = viennaParts(value);
  return `${dayText(parts.year, parts.month, parts.day)} · ${parts.clock}`;
}

module.exports = { dayWhen, momentWhen };
