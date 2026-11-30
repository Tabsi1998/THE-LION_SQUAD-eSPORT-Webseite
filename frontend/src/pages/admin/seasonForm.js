import { fromViennaInput, viennaDay } from "@/lib/vienna";

// Formular einer Wertung (Jahreswertung, Turnierserie) - ohne React, damit Hin- und Rückweg testbar sind.
// Start und Ende sind Tage. Gesendet wird der Tag als Wiener Zeitpunkt mit Zone (Start 00:00, Ende 23:59:59), gelesen
// wird der Wiener Tag zurück (#1568): Der Server speichert UTC - mit `slice(0, 10)` stünde danach der Vortag im Feld,
// und jedes Speichern rückte das Datum einen Tag zurück.

export const DEFAULT_POINTS = "25,18,15,12,10,8,6,4,2,1";

export const emptyForm = {
  name: "",
  slug: "",
  kind: "season",
  status: "draft",
  description: "",
  banner_url: "",
  start_date: "",
  end_date: "",
  tournament_ids: [],
  f1_challenge_ids: [],
  drop_worst: 0,
  points_per_position: DEFAULT_POINTS,
};

export function slugFrom(txt) {
  return (txt || "")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/ß/g, "ss")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 80);
}

/** Der Wiener Tag („JJJJ-MM-TT“) eines gespeicherten Zeitpunkts - leer ohne Wert. */
function dateValue(v) {
  return v ? viennaDay(v) : "";
}

function pointsToString(points) {
  return Array.isArray(points) && points.length ? points.join(",") : DEFAULT_POINTS;
}

function parsePointsString(value) {
  const parsed = String(value || "")
    .split(",")
    .map((x) => parseInt(x.trim(), 10))
    .filter((x) => x > 0);
  return parsed.length ? parsed : DEFAULT_POINTS.split(",").map(Number);
}

export function toForm(season = {}) {
  return {
    ...emptyForm,
    ...season,
    description: season.description || "",
    banner_url: season.banner_url || "",
    start_date: dateValue(season.start_date),
    end_date: dateValue(season.end_date),
    tournament_ids: season.tournament_ids || [],
    f1_challenge_ids: season.f1_challenge_ids || [],
    points_per_position: pointsToString(season.points_per_position),
  };
}

export function toPayload(form) {
  return {
    ...form,
    slug: slugFrom(form.slug || form.name),
    description: form.description || null,
    banner_url: form.banner_url || null,
    start_date: form.start_date ? fromViennaInput(`${form.start_date}T00:00`) : null,
    end_date: form.end_date ? fromViennaInput(`${form.end_date}T23:59:59`) : null,
    points_per_position: parsePointsString(form.points_per_position),
    drop_worst: parseInt(form.drop_worst, 10) || 0,
  };
}
