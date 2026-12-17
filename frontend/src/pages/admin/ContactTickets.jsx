import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { formatWhen } from "@/lib/datetime";

// Tickets im Discord (#2252): der Raum einer Anfrage in der Inbox und die Ziele je Thema.

const STATE_LABEL = {
  opening: "wird geöffnet",
  open: "offen",
  closed: "geschlossen",
  failed: "nicht geöffnet",
};

const DISCORD_LINK = /^https:\/\/discord\.com\/channels\/\d+\/\d+$/;

export function TicketBox({ message, onChange }) {
  const [busy, setBusy] = useState(false);
  const ticket = message.ticket;
  if (!ticket) return null;
  const act = async (action, done, status) => {
    setBusy(true);
    try {
      const { data } = await api.post(`/tickets/contact/${message.id}/${action}`);
      toast.success(done);
      onChange?.(data, status);
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Das ging gerade nicht.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="border border-white/10 bg-[#121212] rounded-sm p-4" data-testid="contact-ticket-box">
      <div className="tls-type-label text-white/60 mb-2">Ticket im Discord</div>
      <p className="tls-type-small text-white/80" data-testid="contact-ticket-state">
        {ticket.mode === "thread" ? "Privater Thread" : "Privater Kanal"} · {STATE_LABEL[ticket.state] || "Stand unbekannt"}
        {ticket.claimed_by_name ? ` · übernommen von ${ticket.claimed_by_name}` : ""}
      </p>
      {ticket.error && <p className="mt-1 tls-type-small text-warn" data-testid="contact-ticket-error">{ticket.error}</p>}
      {ticket.state === "closed" && ticket.delete_after && !ticket.deleted_at && (
        <p className="mt-1 tls-type-small text-quiet">Wird am {formatWhen(ticket.delete_after)} im Discord gelöscht.</p>
      )}
      {ticket.deleted_at && <p className="mt-1 tls-type-small text-quiet">Im Discord gelöscht – der Verlauf steht hier.</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        {DISCORD_LINK.test(ticket.url || "") && (
          <a href={ticket.url} target="_blank" rel="noopener noreferrer" data-testid="contact-ticket-link"
            className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Im Discord öffnen</a>
        )}
        {ticket.state === "failed" && (
          <button type="button" disabled={busy} onClick={() => act("open", "Ticket geöffnet.")} data-testid="contact-ticket-retry"
            className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Noch einmal öffnen</button>
        )}
        {ticket.state === "open" && (
          <button type="button" disabled={busy} onClick={() => act("close", "Ticket geschlossen.", "closed")} data-testid="contact-ticket-close"
            className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Schließen</button>
        )}
        {ticket.state === "closed" && !ticket.deleted_at && (
          <button type="button" disabled={busy} onClick={() => act("reopen", "Ticket wieder offen.", "in_progress")} data-testid="contact-ticket-reopen"
            className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Wieder öffnen</button>
        )}
      </div>
    </div>
  );
}

const EMPTY_ROUTE = { guild_id: "", parent_id: "", role_id: "", mode: "channel" };

function RouteRow({ topic, route, guilds, options, onChange, onGuild }) {
  const current = { ...EMPTY_ROUTE, ...(route || {}) };
  const choices = options[current.guild_id] || {};
  const parents = current.mode === "thread" ? choices.channels : choices.categories;
  const set = (patch) => onChange({ ...current, ...patch });
  const select = "w-full bg-[#0A0A0A] border border-white/10 px-2 py-2 rounded-sm text-sm";
  return (
    <fieldset className="border border-white/10 rounded-sm p-3" data-testid={`ticket-route-${topic.value}`}>
      <legend className="px-1 tls-type-label text-white/70">{topic.label}</legend>
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2">
        <label className="tls-type-small text-white/60">Server
          <select className={select} value={current.guild_id} onChange={(e) => { set({ guild_id: e.target.value, parent_id: "", role_id: "" }); onGuild(e.target.value); }}
            data-testid={`ticket-route-${topic.value}-guild`}>
            <option value="">Kein Ticket – nur Inbox</option>
            {guilds.map((guild) => <option key={guild.guild_id} value={guild.guild_id}>{guild.name || guild.guild_id}</option>)}
          </select>
        </label>
        <label className="tls-type-small text-white/60">Art
          <select className={select} value={current.mode} onChange={(e) => set({ mode: e.target.value, parent_id: "" })} disabled={!current.guild_id}>
            <option value="channel">Privater Kanal</option>
            <option value="thread">Privater Thread</option>
          </select>
        </label>
        <label className="tls-type-small text-white/60">{current.mode === "thread" ? "Textkanal" : "Kategorie"}
          {parents ? (
            <select className={select} value={current.parent_id} onChange={(e) => set({ parent_id: e.target.value })} disabled={!current.guild_id}>
              <option value="">Bitte wählen</option>
              {parents.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
            </select>
          ) : (
            <input className={select} value={current.parent_id} inputMode="numeric" maxLength={22} placeholder="ID" disabled={!current.guild_id}
              onChange={(e) => set({ parent_id: e.target.value.trim() })} />
          )}
        </label>
        <label className="tls-type-small text-white/60">Rolle, die es sieht
          {choices.roles ? (
            <select className={select} value={current.role_id} onChange={(e) => set({ role_id: e.target.value })} disabled={!current.guild_id}>
              <option value="">Bitte wählen</option>
              {choices.roles.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
            </select>
          ) : (
            <input className={select} value={current.role_id} inputMode="numeric" maxLength={22} placeholder="ID" disabled={!current.guild_id}
              onChange={(e) => set({ role_id: e.target.value.trim() })} />
          )}
        </label>
      </div>
    </fieldset>
  );
}

export function TicketSettings() {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState(null);
  const [draft, setDraft] = useState(null);
  const [options, setOptions] = useState({});
  const [saving, setSaving] = useState(false);

  const loadGuild = async (guildId) => {
    if (!guildId || options[guildId]) return;
    try {
      const { data: result } = await api.get(`/tickets/settings/guilds/${guildId}`);
      if (result.ok) setOptions((current) => ({ ...current, [guildId]: result }));
    } catch {
      // Ohne Bot: die IDs lassen sich von Hand eintragen.
    }
  };

  useEffect(() => {
    if (!open || data) return;
    api.get("/tickets/settings").then(({ data: result }) => {
      setData(result);
      setDraft(result.settings);
      new Set(Object.values(result.settings.routes || {}).map((route) => route.guild_id)).forEach(loadGuild);
    }).catch((e) => toast.error(formatApiError(e.response?.data?.detail) || "Einstellungen nicht geladen."));
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = async () => {
    setSaving(true);
    const routes = Object.fromEntries(Object.entries(draft.routes || {}).filter(([, route]) => route.guild_id));
    try {
      const { data: saved } = await api.put("/tickets/settings", { ...draft, routes });
      setDraft(saved);
      toast.success("Gespeichert.");
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Nicht gespeichert.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <details className="mb-6 border border-white/10 bg-[#121212] rounded-sm" onToggle={(e) => setOpen(e.currentTarget.open)} data-testid="ticket-settings">
      <summary className="cursor-pointer px-4 py-3 tls-type-label text-white/70">Tickets im Discord</summary>
      {draft && data && (
        <div className="px-4 pb-4 space-y-3">
          <p className="tls-type-small text-white/60">
            Mit verknüpftem Discord-Konto öffnet der Bot zu jeder Anfrage einen privaten Raum am Server des Themas – nur die Person und die
            gewählte Rolle sehen ihn. Geantwortet wird über den Knopf „Antworten“; der Bot liest nicht mit. Ohne Konto bleibt es eine Anfrage
            hier mit Antwort per Mail. Der Bot braucht in der Kategorie „Kanäle verwalten“ und „Berechtigungen verwalten“.
          </p>
          <label className="flex items-center gap-2 tls-type-small text-white/80">
            <input type="checkbox" checked={!!draft.enabled} onChange={(e) => setDraft({ ...draft, enabled: e.target.checked })} data-testid="ticket-settings-enabled" />
            Tickets im Discord öffnen
          </label>
          <label className="block tls-type-small text-white/60 max-w-xs">Geschlossene Räume löschen nach (Tagen)
            <input type="number" min={1} max={90} value={draft.delete_after_days} data-testid="ticket-settings-days"
              onChange={(e) => setDraft({ ...draft, delete_after_days: Number(e.target.value) || 30 })}
              className="w-full bg-[#0A0A0A] border border-white/10 px-2 py-2 rounded-sm text-sm" />
          </label>
          {data.topics.map((topic) => (
            <RouteRow key={topic.value} topic={topic} route={draft.routes?.[topic.value]} guilds={data.guilds} options={options} onGuild={loadGuild}
              onChange={(route) => setDraft({ ...draft, routes: { ...(draft.routes || {}), [topic.value]: route } })} />
          ))}
          <button type="button" onClick={save} disabled={saving} data-testid="ticket-settings-save"
            className="tls-btn tls-btn--primary inline-flex min-h-11 items-center rounded-sm px-5 tls-type-label">{saving ? "Wird gespeichert …" : "Speichern"}</button>
        </div>
      )}
    </details>
  );
}
