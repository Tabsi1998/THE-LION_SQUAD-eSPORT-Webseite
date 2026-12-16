import { useCallback, useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";

// Aktivität gibt XP (#2237): Nachrichten und Minuten im Sprachkanal verknüpfter Konten zählen zum Löwenrang - mit
// Abstand und Tagesdeckel, Kanälen ohne Wertung und Servern ohne XP. Vorgaben des Vereins kommen vom Server.

const NUMBERS = [
  { key: "message_xp", label: "XP je Nachricht" },
  { key: "message_cap", label: "Höchstens XP aus Nachrichten am Tag" },
  { key: "message_gap_seconds", label: "Abstand zwischen gezählten Nachrichten (Sekunden)" },
  { key: "voice_xp", label: "XP je Spanne im Sprachkanal" },
  { key: "voice_minutes", label: "Spanne im Sprachkanal (Minuten)" },
  { key: "voice_cap", label: "Höchstens XP aus dem Sprachkanal am Tag" },
];

// Eine ID je Zeile oder durch Komma getrennt - nur Ziffern zählen.
export function parseIds(text) {
  return [...new Set(String(text || "").split(/[\s,;]+/).map((part) => part.trim()).filter((part) => /^\d+$/.test(part)))];
}

function draftFrom(data) {
  const draft = { enabled: data.enabled !== false, excluded: (data.excluded_channels || []).join("\n"), disabled_guilds: [...(data.disabled_guilds || [])] };
  for (const field of NUMBERS) draft[field.key] = String(data[field.key] ?? "");
  return draft;
}

export function DiscordActivityXpPanel() {
  const [data, setData] = useState(null);
  const [draft, setDraft] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const result = await api.get("/settings/discord/activity-xp");
      setData(result.data);
      setDraft(draftFrom(result.data));
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  const save = async (body, message) => {
    if (busy) return;
    setBusy(true);
    try {
      const result = await api.put("/settings/discord/activity-xp", body);
      setData(result.data);
      setDraft(draftFrom(result.data));
      toast.success(message);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    } finally {
      setBusy(false);
    }
  };

  if (!data || !draft) return null;
  const numbers = Object.fromEntries(NUMBERS.map((field) => [field.key, Number(draft[field.key])]));
  const invalid = NUMBERS.some((field) => {
    const [low, high] = data.limits?.[field.key] || [0, 1000];
    const value = numbers[field.key];
    return draft[field.key] === "" || !Number.isInteger(value) || value < low || value > high;
  });
  const submit = () => save({
    enabled: draft.enabled, ...numbers, excluded_channels: parseIds(draft.excluded), disabled_guilds: draft.disabled_guilds,
  }, "XP-Regeln gespeichert.");
  const useDefaults = () => setDraft((d) => ({ ...d, ...Object.fromEntries(NUMBERS.map((field) => [field.key, String(data.defaults?.[field.key] ?? "")])) }));
  const toggleGuild = (guildId, on) => setDraft((d) => ({
    ...d, disabled_guilds: on ? d.disabled_guilds.filter((id) => id !== guildId) : [...d.disabled_guilds, guildId],
  }));
  const d = data.defaults || {};

  return (
    <div className="border border-white/10 bg-[#121212] rounded-sm p-5 space-y-4" data-testid="discord-activity-xp">
      <div>
        <div className="font-bold uppercase inline-flex items-center gap-2"><Sparkles className="w-4 h-4 text-[#5865F2]" /> Aktivität gibt XP</div>
        <p className="mt-1 tls-type-small text-white/50 max-w-2xl">
          Nachrichten und Minuten im Sprachkanal verknüpfter Konten bringen XP für den Löwenrang. Gezählt werden nur Zahlen, nie Inhalte; der Tag ist der Wiener Tag. Im XP-Verlauf steht „Discord-Nachricht“ oder „Discord-Sprachkanal“, die Gutschrift, die den Tagesdeckel füllt, trägt „Tagesdeckel erreicht“.
        </p>
        <p className="mt-1 tls-type-small text-quiet" data-testid="discord-activity-xp-defaults">
          Vorschlag des Vereins: {d.message_xp} XP je Nachricht, höchstens {d.message_cap} am Tag, {d.message_gap_seconds} Sekunden Abstand · {d.voice_xp} XP je {d.voice_minutes} Minuten im Sprachkanal, höchstens {d.voice_cap} am Tag.
        </p>
      </div>
      {!data.counting && <div className="tls-type-small text-warn" data-testid="discord-activity-xp-counting-off">„Nachrichten verknüpfter Konten zählen“ ist oben aus – solange gibt es keine Discord-XP.</div>}
      <label className="inline-flex items-center gap-2 tls-type-small">
        <input type="checkbox" checked={draft.enabled} onChange={(e) => setDraft((x) => ({ ...x, enabled: e.target.checked }))} className="accent-brand" data-testid="discord-activity-xp-enabled" />
        Discord-Aktivität gibt XP
      </label>
      <div className="grid md:grid-cols-3 gap-3">
        {NUMBERS.map((field) => (
          <label key={field.key} className="block">
            <div className="tls-type-label text-white/60 mb-1.5">{field.label}</div>
            <input value={draft[field.key]} onChange={(e) => setDraft((x) => ({ ...x, [field.key]: e.target.value.replace(/\D/g, "") }))} inputMode="numeric"
              data-testid={`discord-activity-xp-${field.key}`} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm font-mono" />
          </label>
        ))}
      </div>
      <label className="block">
        <div className="tls-type-label text-white/60 mb-1.5">Kanäle und Kategorien ohne Wertung</div>
        <textarea value={draft.excluded} onChange={(e) => setDraft((x) => ({ ...x, excluded: e.target.value }))} rows={3} placeholder="eine ID je Zeile"
          data-testid="discord-activity-xp-excluded" className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm font-mono" />
        <p className="mt-1 tls-type-small text-quiet">Zum Beispiel Bot-Kanäle oder die Archiv-Kategorie: Rechtsklick auf Kanal oder Kategorie → „ID kopieren“ (Entwicklermodus). Eine Kategorie gilt für alle ihre Kanäle. Der AFK-Kanal zählt nie.</p>
      </label>
      {data.guilds?.length > 0 && (
        <div className="space-y-1.5" data-testid="discord-activity-xp-guilds">
          <div className="tls-type-label text-white/60">XP je Server</div>
          {data.guilds.map((guild) => (
            <label key={guild.guild_id} className="flex items-center gap-2 tls-type-small">
              <input type="checkbox" checked={!draft.disabled_guilds.includes(guild.guild_id)} onChange={(e) => toggleGuild(guild.guild_id, e.target.checked)} className="accent-brand"
                data-testid={`discord-activity-xp-guild-${guild.guild_id}`} />
              {guild.name || guild.guild_id}{guild.role === "main" ? " (Hauptserver)" : ""}
            </label>
          ))}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" onClick={submit} disabled={busy || invalid} data-testid="discord-activity-xp-save"
          className="px-5 py-2 bg-[#5865F2] text-white tls-type-label rounded-sm disabled:opacity-50">{busy ? "Speichere..." : "Speichern"}</button>
        <button type="button" onClick={useDefaults} disabled={busy} data-testid="discord-activity-xp-defaults-apply"
          className="px-4 py-2 border border-white/20 text-white/80 tls-type-label rounded-sm disabled:opacity-40">Vorschlag eintragen</button>
        {invalid && <span className="tls-type-small text-warn" data-testid="discord-activity-xp-invalid">Bitte in jedes Feld eine ganze Zahl im erlaubten Bereich.</span>}
      </div>
    </div>
  );
}
