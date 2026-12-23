import { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";

// Erinnerung am Tag vorher (#1676): an oder aus, ein kurzer Gruß, „Anfahrt und Parken“ und je Spiel eine Packliste.
// Am Vortag um 17 Uhr bekommt jede angemeldete Person Beginn, „Mitbringen“ des Events plus die Zeilen ihrer Spiele
// (Turniere des Events, für die sie angemeldet ist). Die Grenzen prüft der Server noch einmal (services/event_day_before.py).

export const PACKING_ITEMS_MAX = 8;
export const DAY_BEFORE_TEXT_MAX = 500;

export function dayBeforeToForm(value) {
  const source = value || {};
  return {
    enabled: Boolean(source.enabled),
    message: source.message || "",
    arrival: source.arrival || "",
    packing: (source.packing || []).map((entry) => ({ game_id: entry.game_id || "", items_text: (entry.items || []).join("\n") })),
  };
}

export function formToDayBefore(form) {
  const packing = (form?.packing || [])
    .map((row) => ({ game_id: row.game_id, items: String(row.items_text || "").split(/\r?\n/).map((line) => line.trim()).filter(Boolean) }))
    .filter((row) => row.game_id && row.items.length);
  const message = String(form?.message || "").trim();
  const arrival = String(form?.arrival || "").trim();
  if (!form?.enabled && !message && !arrival && !packing.length) return null;
  return { enabled: Boolean(form?.enabled), message, arrival, packing };
}

// Die Erinnerung geht an die Anmeldungen des Events selbst. Ohne eigene Anmeldung (oder mit Anmeldung auf einer fremden
// Seite) gäbe es niemanden zu erinnern - dann lässt sich der Schalter nicht einschalten, nur noch aus.
export function dayBeforeAvailable(form) {
  return Boolean(form?.has_registration && !String(form?.registration_url || "").trim());
}

export function EventDayBeforeSection({ value, onChange, available = true }) {
  const [games, setGames] = useState([]);
  useEffect(() => {
    let live = true;
    api.get("/games").then(({ data }) => { if (live) setGames(Array.isArray(data) ? data : []); }).catch(() => { if (live) setGames([]); });
    return () => { live = false; };
  }, []);
  const set = (patch) => onChange({ ...value, ...patch });
  const updateRow = (index, patch) => set({ packing: value.packing.map((row, at) => (at === index ? { ...row, ...patch } : row)) });
  const taken = new Set(value.packing.map((row) => row.game_id));
  const gameName = (game) => game.display_name || game.name || game.id;
  const field = "w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm";
  return (
    <div className="space-y-4" data-testid="event-day-before-admin">
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={value.enabled} onChange={(ev) => set({ enabled: ev.target.checked })} disabled={!available && !value.enabled}
          data-testid="event-day-before-enabled" />
        Am Tag vorher um 17 Uhr an alle Angemeldeten erinnern
      </label>
      {!available && (
        <p className="tls-type-small text-quiet" data-testid="event-day-before-unavailable">
          Die Erinnerung geht an alle, die sich für dieses Event angemeldet haben. Schalte dafür unten die Anmeldung für dieses Event ein
          (ohne Link zu einer fremden Seite). Wer nur bei einem Turnier angemeldet ist, bekommt sie nicht.
        </p>
      )}
      <label className="block">
        <span className="block tls-type-small text-white/50 font-bold mb-1.5">Kurzer Gruß</span>
        <input value={value.message} onChange={(ev) => set({ message: ev.target.value })} maxLength={DAY_BEFORE_TEXT_MAX}
          data-testid="event-day-before-message" placeholder="Schön, dass du dabei bist!" className={field} />
      </label>
      <label className="block">
        <span className="block tls-type-small text-white/50 font-bold mb-1.5">Anfahrt und Parken</span>
        <textarea value={value.arrival} onChange={(ev) => set({ arrival: ev.target.value })} rows={3} maxLength={DAY_BEFORE_TEXT_MAX}
          data-testid="event-day-before-arrival" placeholder="Parken im Hof, Bus bis zur Haltestelle …" className={field} />
      </label>
      <div>
        <div className="tls-type-small text-white/50 font-bold mb-1.5">Packliste je Spiel – eine Zeile je Punkt, kommt zu „Mitbringen“ dazu</div>
        <ul className="space-y-3" data-testid="event-day-before-packing">
          {value.packing.map((row, index) => (
            <li key={`${index}-${row.game_id}`} className="space-y-1.5">
              <div className="flex items-center gap-2">
                <select value={row.game_id} onChange={(ev) => updateRow(index, { game_id: ev.target.value })} aria-label={`Spiel für Packliste ${index + 1}`}
                  data-testid={`event-day-before-game-${index}`} className="flex-1 bg-[#0A0A0A] border border-white/10 px-2 py-2 rounded-sm text-sm">
                  <option value="">Spiel wählen</option>
                  {games.filter((game) => game.id === row.game_id || !taken.has(game.id)).map((game) => (
                    <option key={game.id} value={game.id}>{gameName(game)}</option>
                  ))}
                </select>
                <button type="button" onClick={() => set({ packing: value.packing.filter((_, at) => at !== index) })} aria-label="Packliste entfernen"
                  data-testid={`event-day-before-remove-${index}`} className="p-1.5 text-white/60 hover:text-live"><Trash2 className="w-3.5 h-3.5" /></button>
              </div>
              <textarea value={row.items_text} onChange={(ev) => updateRow(index, { items_text: ev.target.value })} rows={3}
                aria-label={`Packliste ${index + 1}`} data-testid={`event-day-before-items-${index}`} placeholder={"Controller\nHeadset"} className={field} />
            </li>
          ))}
        </ul>
        <button type="button" onClick={() => set({ packing: [...value.packing, { game_id: "", items_text: "" }] })} data-testid="event-day-before-add"
          className="mt-2 inline-flex items-center gap-1.5 tls-type-small font-bold text-[#9F7AEA] hover:text-white">
          <Plus className="w-3.5 h-3.5" /> Packliste für ein Spiel
        </button>
        <p className="mt-1 tls-type-small text-quiet">Höchstens {PACKING_ITEMS_MAX} Zeilen je Spiel. Die Person bekommt die Zeilen der Spiele, für die sie bei einem Turnier dieses Events angemeldet ist.</p>
      </div>
    </div>
  );
}
