import { useEffect, useState } from "react";
import { Check, Plus } from "lucide-react";
import { TextField } from "@/components/tls/FormFields";
import { CrossplayChip, PlatformNames } from "@/components/tls/Crossplay";
import { PLATFORMS, PLATFORM_MAX_LENGTH, listPlatform, platformsOf } from "@/lib/platforms";

// Plattformen eines Turniers oder einer Fast Lap (#1282, mehrere seit #2679): Chips aus derselben Liste wie im Profil,
// mehrere möglich (Crossplay), dazu „Andere …“ mit Freitext. Der Wert ist eine Liste - Namen aus der Liste in deren
// Reihenfolge, der Freitext dahinter. Ein alter Text, der nicht in der Liste steht, erscheint unter „Andere“; steht der
// getippte Text doch in der Liste („ps5“), wird er beim Verlassen des Felds zum Chip.

const LABELS = PLATFORMS.map((platform) => platform.label);
const CHIP = "tls-press tls-press--flat inline-flex min-h-[44px] items-center gap-1.5 rounded-full border px-3.5 tls-type-small font-semibold whitespace-nowrap";
const CHIP_ON = "border-brand bg-brand/[0.14] text-white";
const CHIP_OFF = "border-white/[0.14] bg-transparent text-zinc-300 hover:border-white/40 hover:text-white";

/** Chips und Freitext aus dem Wert. `draft`: der Text, der gerade getippt wird - er steht als letzter Eintrag und bleibt
 *  Freitext, auch wenn er schon ein Name aus der Liste ist („pc“ auf dem Weg zu „PC Engine“). */
function split(value, draft = null) {
  let items = Array.isArray(value) ? value : platformsOf({ platform: value });
  const known = new Set();
  const other = [];
  if (draft !== null && items.length && items.at(-1) === draft) {
    other.push(draft);
    items = items.slice(0, -1);
  }
  for (const item of items) {
    const listed = listPlatform(item);
    if (listed) known.add(listed);
    else if (String(item ?? "").trim()) other.push(String(item));
  }
  return { known, other: other.join(", ") };
}

export function PlatformField({ value, onChange, testId = "platform", className = "", label = "Plattform" }) {
  const [draft, setDraft] = useState(null);
  const { known, other } = split(value, draft);
  const [otherOpen, setOtherOpen] = useState(() => Boolean(other.trim()));
  const typing = draft !== null;

  // Ein neuer Wert von außen (geladen, zurückgesetzt) mit Freitext öffnet „Andere“ - nicht während des Tippens.
  useEffect(() => {
    if (!typing && other.trim()) setOtherOpen(true);
  }, [other, typing]);

  const emit = (nextKnown, nextOther) => {
    onChange([...LABELS.filter((name) => nextKnown.has(name)), ...(String(nextOther || "").trim() ? [nextOther] : [])]);
  };

  const type = (text) => {
    setDraft(text);
    emit(known, text);
  };

  const toggle = (name) => {
    const next = new Set(known);
    if (next.has(name)) next.delete(name);
    else next.add(name);
    emit(next, other);
  };

  const toggleOther = () => {
    if (otherOpen) {
      setOtherOpen(false);
      emit(known, "");
      return;
    }
    setOtherOpen(true);
  };

  const leaveText = () => {
    setDraft(null);
    const listed = listPlatform(other);
    if (listed) {
      setOtherOpen(false);
      emit(new Set([...known, listed]), "");
    }
  };

  const chosen = [...LABELS.filter((name) => known.has(name)), ...(other.trim() ? [other.trim()] : [])];
  return (
    <fieldset className={`min-w-0 space-y-3 ${className}`} data-testid={`${testId}-field`}>
      <legend className="tls-type-label text-white/60 mb-1.5">{label}</legend>
      <div className="flex flex-wrap gap-2">
        {PLATFORMS.map((platform) => {
          const on = known.has(platform.label);
          const Icon = on ? Check : Plus;
          return (
            <button key={platform.value} type="button" aria-pressed={on} onClick={() => toggle(platform.label)}
              data-testid={`${testId}-${platform.value}`} className={`${CHIP} ${on ? CHIP_ON : CHIP_OFF}`}>
              <Icon className={`h-3.5 w-3.5 shrink-0 ${on ? "text-brand" : "text-white/45"}`} aria-hidden="true" focusable="false" />
              {platform.label}
            </button>
          );
        })}
        <button type="button" aria-pressed={otherOpen} aria-expanded={otherOpen} onClick={toggleOther}
          data-testid={`${testId}-andere`} className={`${CHIP} ${otherOpen ? CHIP_ON : CHIP_OFF}`}>
          {otherOpen
            ? <Check className="h-3.5 w-3.5 shrink-0 text-brand" aria-hidden="true" focusable="false" />
            : <Plus className="h-3.5 w-3.5 shrink-0 text-white/45" aria-hidden="true" focusable="false" />}
          Andere …
        </button>
      </div>
      {otherOpen && (
        <div onBlur={leaveText}>
          <TextField
            label="Andere Plattform"
            value={draft ?? other}
            onChange={type}
            maxLength={PLATFORM_MAX_LENGTH}
            placeholder="z.B. Arcade-Automat"
            hint="Nur, wenn die Plattform nicht in der Liste steht."
            testId={`${testId}-other`}
          />
        </div>
      )}
      {/* Was die Seite zeigt - mit dem Schild, sobald es mehr als eine Plattform ist. */}
      <p className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 tls-type-small text-white/55" aria-live="polite" data-testid={`${testId}-summary`}>
        {chosen.length ? (
          <>
            <span className="min-w-0 wrap-break-word">Auf der Seite: <PlatformNames platforms={chosen} className="text-white/80" /></span>
            <CrossplayChip platforms={chosen} testId={`${testId}-crossplay`} />
          </>
        ) : "Keine Angabe – mehrere wählen heißt Crossplay."}
      </p>
    </fieldset>
  );
}
