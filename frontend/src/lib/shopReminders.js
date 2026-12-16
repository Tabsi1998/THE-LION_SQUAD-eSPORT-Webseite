// Erinnerungstage des Shops (#1722): „10, 17“ ↔ [10, 17]. Dieselben Regeln wie der Server (shop_config.reminder_days):
// höchstens `max` verschiedene ganze Tage von 1 bis `maxDay`, aufsteigend. Leer heißt „keine Erinnerung“.

export function parseReminderDays(text, { max = 3, maxDay = 60 } = {}) {
  const parts = String(text ?? "").split(/[,;\s]+/).filter(Boolean);
  if (parts.length > max) return { days: null, error: `Höchstens ${max} Erinnerungen.` };
  const days = [];
  for (const part of parts) {
    if (!/^\d+$/.test(part)) return { days: null, error: "Nur ganze Tage, getrennt mit Komma." };
    const day = Number(part);
    if (day < 1 || day > maxDay) return { days: null, error: `Jeder Tag liegt zwischen 1 und ${maxDay}.` };
    if (days.includes(day)) return { days: null, error: "Jeden Tag nur einmal." };
    days.push(day);
  }
  return { days: days.sort((a, b) => a - b), error: "" };
}

export function reminderDaysText(days) {
  return (days || []).join(", ");
}

export function sameDays(left, right) {
  return Array.isArray(left) && Array.isArray(right) && left.length === right.length
    && left.every((day, index) => day === right[index]);
}
