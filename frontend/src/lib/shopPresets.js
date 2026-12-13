// Positions-Vorgaben bearbeiten (#1708/#2069) - Verwaltung → Finanzen → Shop → Vorgaben. Die Seite hält Entwürfe als
// Text (Komma erlaubt) und macht daraus genau das, was `PUT /api/admin/shop/print-presets` erwartet. Dieselben Grenzen
// wie der Server (`shop_print_templates.clean_preset`/`clean_rules`), damit ein Fehler gleich am Feld steht - prüfen
// tut weiter der Server.

import { formatCm, parseCm } from "./shopPlacement";

export const PRESET_KEY = /^[a-z][a-z0-9_]{1,39}$/;
export const MAX_PRESETS = 40;
export const FAMILY_ORDER = ["front", "back", "sleeve", "label", "other"];
// Beispiel-Fläche für die Skizze: Vorderseite eines Shirts (12 × 16 Zoll) und die Leinwand eines Namens (3,5 × 0,75 Zoll).
export const SAMPLE_AREA_CM = { width: 30.48, height: 40.64 };
export const SAMPLE_TEXT_CM = { width: 8.89, height: 1.91 };

const text = (value) => (value === null || value === undefined ? "" : formatCm(value, 3));

// ---------------------------------------------------------------- Vorgaben

export function presetToDraft(preset) {
  return {
    key: preset.key, label: preset.label || "", hint: preset.hint || "", kind: preset.kind, families: [...(preset.families || [])],
    center: text(Number(preset.center_x ?? 0.5) * 100), anchor: preset.anchor || "top", top: text(preset.top_cm ?? 0),
    width: preset.kind === "motif" ? text(preset.width_cm) : "", follow: preset.follow || "", gap: text(preset.gap_cm ?? 1),
  };
}

function number(raw, label, low, high, errors, field) {
  const value = parseCm(raw);
  if (value === null || value < low || value > high) {
    errors[field] = `${label}: eine Zahl von ${formatCm(low)} bis ${formatCm(high)}.`;
    return null;
  }
  return value;
}

// Aus dem Entwurf die Vorgabe für den Server - oder je Feld, was nicht passt.
export function draftToPreset(draft) {
  const errors = {};
  const label = String(draft.label || "").split(/\s+/).filter(Boolean).join(" ");
  const hint = String(draft.hint || "").split(/\s+/).filter(Boolean).join(" ");
  if (!PRESET_KEY.test(String(draft.key || ""))) errors.key = "Kennung: Kleinbuchstaben, Ziffern und _ (z. B. chest_left), 2 bis 40 Zeichen.";
  if (!label) errors.label = "Bezeichnung fehlt.";
  else if (label.length > 60) errors.label = "Bezeichnung: höchstens 60 Zeichen.";
  if (hint.length > 240) errors.hint = "Hinweis: höchstens 240 Zeichen.";
  if (!draft.families?.length) errors.families = "Mindestens eine Art Fläche.";
  const center = number(draft.center, "Waagrechte Mitte (%)", 0, 100, errors, "center");
  const top = number(draft.top, "Abstand (cm)", 0, 300, errors, "top");
  const preset = {
    key: draft.key, label, hint, kind: draft.kind, families: FAMILY_ORDER.filter((name) => draft.families?.includes(name)),
    center_x: center === null ? null : Math.round(center * 10) / 1000, anchor: draft.anchor, top_cm: top,
  };
  if (draft.kind === "motif") {
    preset.width_cm = number(draft.width, "Standardbreite (cm)", 0.5, 400, errors, "width");
  } else {
    preset.follow = draft.follow || null;
    if (draft.follow === "below" || draft.follow === "stack") preset.gap_cm = number(draft.gap, "Abstand (cm)", 0, 50, errors, "gap");
  }
  return { preset, errors, ok: Object.keys(errors).length === 0 };
}

// Eine freie Kennung für eine neue Vorgabe: eigene_motiv_1, eigene_text_2 …
export function newPresetKey(drafts, kind) {
  const base = kind === "motif" ? "eigene_motiv" : "eigene_text";
  const taken = new Set(drafts.map((item) => item.key));
  let index = 1;
  while (taken.has(`${base}_${index}`)) index += 1;
  return `${base}_${index}`;
}

export function newPresetDraft(drafts, kind) {
  return presetToDraft({
    key: newPresetKey(drafts, kind), label: "", hint: "", kind, families: ["front"], center_x: 0.5, anchor: kind === "motif" ? "top" : "middle",
    top_cm: kind === "motif" ? 5 : 0, ...(kind === "motif" ? { width_cm: 10 } : { follow: null }),
  });
}

// Welche Vorlagen mit mehreren Ebenen (#2142) eine Vorgabe benutzen - ohne sie fiele die Vorlage beim Speichern weg.
export function setsUsing(sets, key) {
  return (sets || []).filter((set) => (set.layers || []).some((layer) => layer.preset === key));
}

// Unterscheidet sich die Vorgabe von ihrer Werksvorgabe (gleiche Kennung)?
export function differsFromDefault(preset, defaults) {
  const original = (defaults || []).find((item) => item.key === preset.key);
  return original ? !samePresets([original], [preset]) : null;
}

// Gleich, egal in welcher Reihenfolge die Felder stehen - leere Felder wie fehlende.
function stable(value) {
  if (Array.isArray(value)) return value.map(stable);
  if (value && typeof value === "object") return Object.fromEntries(Object.keys(value).sort().map((key) => [key, stable(value[key])]));
  return value;
}

export function samePresets(left, right) {
  return JSON.stringify(stable((left || []).map(normalize))) === JSON.stringify(stable((right || []).map(normalize)));
}

export function sameRules(left, right) {
  return JSON.stringify(stable(left || {})) === JSON.stringify(stable(right || {}));
}

function normalize(preset) {
  const out = { ...preset };
  for (const name of Object.keys(out)) if (out[name] === undefined) delete out[name];
  if (out.kind === "motif") delete out.follow;
  if (out.follow !== "below" && out.follow !== "stack") delete out.gap_cm;
  if (!out.follow) delete out.follow;
  if (!out.hint) delete out.hint;
  return out;
}

// Wohin eine Vorgabe auf der Beispiel-Fläche kommt (cm von links oben) - wie `shop_print_templates._anchored`, in der
// Fläche gehalten. Für Namen mit Bezug zu einem Motiv gibt es keine eigene Lage (`null`).
export function sampleBox(preset, area = SAMPLE_AREA_CM) {
  if (!preset || preset.follow) return null;
  const width = preset.kind === "motif" ? Math.min(Number(preset.width_cm) || 0, area.width) : SAMPLE_TEXT_CM.width;
  const height = preset.kind === "motif" ? width : SAMPLE_TEXT_CM.height;
  if (!(width > 0) || !Number.isFinite(preset.center_x) || !Number.isFinite(preset.top_cm)) return null;
  const clamp = (value, high) => Math.max(0, Math.min(value, Math.max(high, 0)));
  const left = preset.center_x * area.width - width / 2;
  const top = preset.anchor === "middle" ? (area.height - height) / 2 : preset.anchor === "bottom" ? area.height - height - preset.top_cm : preset.top_cm;
  return { left: clamp(left, area.width - width), top: clamp(top, area.height - height), width, height };
}

// ---------------------------------------------------------------- Regeln

export function rulesToDraft(rules) {
  return {
    margins: Object.fromEntries(FAMILY_ORDER.map((name) => [name, text(rules?.safe_margin_cm?.[name] ?? 0)])),
    min: text(Number(rules?.min_dpi_ratio ?? 0.66) * 100), warn: text(Number(rules?.warn_dpi_ratio ?? 1) * 100),
    minWidth: text(rules?.min_width_cm ?? 1),
  };
}

export function draftToRules(draft, families = {}) {
  const errors = {};
  const margins = {};
  for (const name of FAMILY_ORDER) {
    margins[name] = number(draft.margins?.[name], `Sicherheitsrand ${families[name] || name} (cm)`, 0, 10, errors, `margin_${name}`);
  }
  const min = number(draft.min, "Mindest-Auflösung (%)", 30, 100, errors, "min");
  const warn = number(draft.warn, "Warnschwelle (%)", 30, 200, errors, "warn");
  if (min !== null && warn !== null && warn < min) errors.warn = "Die Warnschwelle darf nicht unter der Mindest-Auflösung liegen.";
  const minWidth = number(draft.minWidth, "Kleinste Breite (cm)", 0.5, 20, errors, "minWidth");
  const rules = {
    safe_margin_cm: margins, min_dpi_ratio: min === null ? null : Math.round(min * 10) / 1000,
    warn_dpi_ratio: warn === null ? null : Math.round(warn * 10) / 1000, min_width_cm: minWidth,
  };
  return { rules, errors, ok: Object.keys(errors).length === 0 };
}

// Was die Schwelle bei einer Vorlage mit `dpi` bedeutet - für den Hinweis am Feld.
export function dpiAt(percentText, dpi = 150) {
  const value = parseCm(percentText);
  return value === null ? null : Math.round((value / 100) * dpi);
}
