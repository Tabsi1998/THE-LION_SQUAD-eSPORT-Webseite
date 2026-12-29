import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, Crown, ExternalLink, Link2, RefreshCw, Send, Server, XCircle } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { formatWhen } from "@/lib/datetime";
import { asInstant } from "@/lib/vienna";
import { gamePageUrl } from "@/lib/gameForm";
import { DiscordMessagePreview } from "@/components/tls/DiscordMessagePreview";

// Server-Verzeichnis (#624, Discord VI): ein Bot, mehrere Server. Der Hauptserver bekommt alle Meldungen wie bisher;
// weitere Server (etwa je Spiel) erscheinen, sobald der Bot dort ist - ausgeschaltet, bis du sie einschaltest. Je
// Server: Rolle, Ein/Aus, Einladungslink, Notiz, Gesundheitsprüfung in Worten und eine Testnachricht.

// Ziele, die es auf jedem Server gibt (#625); Vorstand, Betrieb, Test und Mitglieder nur am Hauptserver.
export const SUB_TARGETS = [
  { key: "community", label: "Community" },
  { key: "news", label: "News" },
  { key: "events", label: "Events und Turniere" },
];

/** Kanalwahl eines Unterservers - die Liste kommt vom Bot (offline der zuletzt gesehene Stand). */
function GuildChannels({ guild, onSave, busy }) {
  const [list, setList] = useState(null);
  const [draft, setDraft] = useState(() => ({ ...(guild.channels || {}) }));
  useEffect(() => {
    let alive = true;
    api.get(`/settings/discord/guilds/${guild.guild_id}/channels`).then(({ data }) => alive && setList(data || { channels: [] })).catch(() => alive && setList({ channels: [] }));
    return () => { alive = false; };
  }, [guild.guild_id]);
  const channels = list?.channels || [];
  const changed = SUB_TARGETS.some((target) => (draft[target.key] || "") !== ((guild.channels || {})[target.key] || ""));
  return (
    <div className="space-y-2" data-testid={`discord-guild-${guild.guild_id}-channels`}>
      <div className="tls-type-label text-white/45">Kanäle auf diesem Server</div>
      <div className="grid sm:grid-cols-3 gap-2">
        {SUB_TARGETS.map((target) => (
          <label key={target.key} className="tls-type-small text-white/60 space-y-1">
            <span>{target.label}</span>
            <select value={draft[target.key] || ""} onChange={(event) => setDraft((current) => ({ ...current, [target.key]: event.target.value }))}
              data-testid={`discord-guild-${guild.guild_id}-channel-${target.key}`} className="w-full bg-[#0A0A0A] border border-white/10 px-2 py-1.5 rounded-sm text-sm">
              <option value="">{target.key === "community" ? "– kein Kanal (nichts kommt an) –" : "– kein eigener (geht an Community) –"}</option>
              {(draft[target.key] && !channels.some((channel) => channel.id === draft[target.key]) ? [{ id: draft[target.key], name: `Kanal-ID ${draft[target.key]}`, can_send: true }] : [])
                .concat(channels).map((channel) => (
                  <option key={channel.id} value={channel.id} disabled={!channel.can_send}>#{channel.name}{channel.can_send ? "" : " – Bot darf hier nicht schreiben"}</option>
                ))}
            </select>
          </label>
        ))}
      </div>
      {list && !list.ok && list.text ? <div className="tls-type-small text-quiet">{list.text}</div> : null}
      <p className="tls-type-small text-quiet">Vorstand, Betrieb, Test und Mitglieder gibt es nur am Hauptserver – hier kommt nie etwas Privates an.</p>
      {changed && (
        <button type="button" onClick={() => onSave(Object.fromEntries(SUB_TARGETS.map((target) => [target.key, draft[target.key] || ""])))} disabled={busy}
          data-testid={`discord-guild-${guild.guild_id}-channels-save`} className="px-3 py-1.5 bg-brand text-black tls-type-label rounded-sm disabled:opacity-40">
          Kanäle speichern
        </button>
      )}
    </div>
  );
}

/** Moderations-Protokoll (#2254): Kanal je Server, jede Art einzeln an/aus. Inhalte von Nachrichten liest der Bot nie;
 * Bann, Kick und Timeout verknüpfter Konten kommen zusätzlich in die Personen-Ansicht der Moderation. */
export function GuildModlog({ guild, onSave, busy }) {
  const saved = guild.modlog || { channel_id: null, events: [] };
  const [list, setList] = useState(null);
  const [channelId, setChannelId] = useState(saved.channel_id || "");
  const [events, setEvents] = useState(() => Object.fromEntries((saved.events || []).map((entry) => [entry.key, entry.on])));
  useEffect(() => {
    let alive = true;
    api.get(`/settings/discord/guilds/${guild.guild_id}/channels`).then(({ data }) => alive && setList(data || { channels: [] })).catch(() => alive && setList({ channels: [] }));
    return () => { alive = false; };
  }, [guild.guild_id]);
  const channels = list?.channels || [];
  const changed = channelId !== (saved.channel_id || "") || (saved.events || []).some((entry) => events[entry.key] !== entry.on);
  const auditMissing = (guild.missing_permissions || []).some((entry) => entry.key === "view_audit_log");
  return (
    <div className="space-y-2" data-testid={`discord-guild-${guild.guild_id}-modlog`}>
      <div className="tls-type-label text-white/45">Moderations-Protokoll</div>
      <label className="tls-type-small text-white/60 space-y-1 block max-w-sm">
        <span>Kanal</span>
        <select value={channelId} onChange={(event) => setChannelId(event.target.value)} data-testid={`discord-guild-${guild.guild_id}-modlog-channel`}
          className="w-full bg-[#0A0A0A] border border-white/10 px-2 py-1.5 rounded-sm text-sm">
          <option value="">– aus (kein Protokoll) –</option>
          {(channelId && !channels.some((channel) => channel.id === channelId) ? [{ id: channelId, name: `Kanal-ID ${channelId}`, can_send: true }] : [])
            .concat(channels).map((channel) => (
              <option key={channel.id} value={channel.id} disabled={!channel.can_send}>#{channel.name}{channel.can_send ? "" : " – Bot darf hier nicht schreiben"}</option>
            ))}
        </select>
      </label>
      {channelId ? (
        <div className="flex flex-wrap gap-x-4 gap-y-1 tls-type-small text-white/70">
          {(saved.events || []).map((entry) => (
            <label key={entry.key} className="inline-flex items-center gap-2">
              <input type="checkbox" checked={!!events[entry.key]} disabled={busy} className="accent-[#5865F2]" data-testid={`discord-guild-${guild.guild_id}-modlog-${entry.key}`}
                onChange={(event) => setEvents((current) => ({ ...current, [entry.key]: event.target.checked }))} />
              {entry.label}
            </label>
          ))}
        </div>
      ) : null}
      {auditMissing && (
        <p className="tls-type-small text-warn" data-testid={`discord-guild-${guild.guild_id}-modlog-audit`}>
          Ohne „Audit-Log anzeigen“ sieht der Bot weder Bann, Kick, Timeout noch Rollen, Kanäle und Einladungen.
        </p>
      )}
      <p className="tls-type-small text-quiet">Bei gelöschten und bearbeiteten Nachrichten stehen nur Autor, Kanal und Zeit – nie der Inhalt. Niemand wird gepingt. Bann, Kick und Timeout verknüpfter Konten stehen zwei Jahre in der Moderation unter Personen.</p>
      {changed && (
        <button type="button" disabled={busy} data-testid={`discord-guild-${guild.guild_id}-modlog-save`}
          onClick={() => onSave({ channel_id: channelId, events: Object.fromEntries((saved.events || []).map((entry) => [entry.key, !!events[entry.key]])) })}
          className="px-3 py-1.5 bg-brand text-black tls-type-label rounded-sm disabled:opacity-40">
          Protokoll speichern
        </button>
      )}
    </div>
  );
}

/** Begrüßung je Server (#2253, MEE6 ablösen Teil 2): im Kanal, als Direktnachricht oder beides, Abschied optional.
 * Karte im Vereinsstil (Gestaltung → Begrüßung), der Text je Server hier. Vorschau mit und ohne verknüpftes Konto. */
export function GuildGreeting({ guild, onSave, busy }) {
  const saved = guild.greeting || {};
  const id = guild.guild_id;
  const [list, setList] = useState(null);
  const [draft, setDraft] = useState(() => ({
    channel: !!saved.channel, dm: !!saved.dm, farewell: !!saved.farewell, channel_id: saved.channel_id || "",
    text: saved.custom_text ? saved.text : "", farewell_text: saved.custom_farewell ? saved.farewell_text : "",
  }));
  const [preview, setPreview] = useState(null);
  const [working, setWorking] = useState("");
  useEffect(() => {
    let alive = true;
    api.get(`/settings/discord/guilds/${id}/channels`).then(({ data }) => alive && setList(data || { channels: [] })).catch(() => alive && setList({ channels: [] }));
    return () => { alive = false; };
  }, [id]);
  const channels = list?.channels || [];
  const set = (key, value) => setDraft((current) => ({ ...current, [key]: value }));
  const changed = ["channel", "dm", "farewell"].some((key) => draft[key] !== !!saved[key])
    || draft.channel_id !== (saved.channel_id || "")
    || draft.text !== (saved.custom_text ? saved.text : "")
    || draft.farewell_text !== (saved.custom_farewell ? saved.farewell_text : "");
  const needsChannel = (draft.channel || draft.farewell) && !draft.channel_id;
  const max = saved.max_length || 1000;
  const show = async (kind, linked) => {
    setWorking(`preview-${kind}-${linked ? "linked" : "new"}`);
    try {
      const { data } = await api.post(`/settings/discord/guilds/${id}/greeting/preview`,
        { kind, linked, text: kind === "farewell" ? draft.farewell_text : draft.text });
      setPreview({ ...data, label: kind === "farewell" ? "Abschied" : linked ? "Begrüßung – Konto verknüpft" : "Begrüßung – ohne Konto" });
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    } finally {
      setWorking("");
    }
  };
  const sendTest = async (kind) => {
    setWorking(`test-${kind}`);
    try {
      const { data } = await api.post(`/settings/discord/guilds/${id}/greeting/test`,
        { kind, text: kind === "farewell" ? draft.farewell_text : draft.text });
      if (data?.ok) toast.success(kind === "farewell" ? "Abschied als Direktnachricht an dich gesendet." : "Begrüßung als Direktnachricht an dich gesendet.");
      else toast.error(`Nicht gesendet: ${data?.error || data?.reason || "unbekannt"}`);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    } finally {
      setWorking("");
    }
  };
  const off = busy || !!working;
  return (
    <div className="space-y-2" data-testid={`discord-guild-${id}-greeting`}>
      <div className="tls-type-label text-white/45">Begrüßung</div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 tls-type-small text-white/70">
        {[["channel", "Im Kanal"], ["dm", "Als Direktnachricht"], ["farewell", "Abschied im Kanal"]].map(([key, label]) => (
          <label key={key} className="inline-flex items-center gap-2">
            <input type="checkbox" checked={draft[key]} disabled={off} className="accent-[#5865F2]" data-testid={`discord-guild-${id}-greeting-${key}`}
              onChange={(event) => set(key, event.target.checked)} />
            {label}
          </label>
        ))}
      </div>
      {(draft.channel || draft.farewell) && (
        <label className="tls-type-small text-white/60 space-y-1 block max-w-sm">
          <span>Kanal</span>
          <select value={draft.channel_id} onChange={(event) => set("channel_id", event.target.value)} data-testid={`discord-guild-${id}-greeting-channel-id`}
            className="w-full bg-[#0A0A0A] border border-white/10 px-2 py-1.5 rounded-sm text-sm">
            <option value="">– Kanal wählen –</option>
            {(draft.channel_id && !channels.some((channel) => channel.id === draft.channel_id) ? [{ id: draft.channel_id, name: `Kanal-ID ${draft.channel_id}`, can_send: true }] : [])
              .concat(channels).map((channel) => (
                <option key={channel.id} value={channel.id} disabled={!channel.can_send}>#{channel.name}{channel.can_send ? "" : " – Bot darf hier nicht schreiben"}</option>
              ))}
          </select>
        </label>
      )}
      {(draft.channel || draft.dm) && (
        <label className="tls-type-small text-white/60 space-y-1 block">
          <span>Text der Begrüßung (leer = Vorlage)</span>
          <textarea value={draft.text} onChange={(event) => set("text", event.target.value)} rows={3} maxLength={max} placeholder={saved.default_text}
            data-testid={`discord-guild-${id}-greeting-text`} className="w-full bg-[#0A0A0A] border border-white/10 px-2 py-1.5 rounded-sm text-sm" />
        </label>
      )}
      {draft.farewell && (
        <label className="tls-type-small text-white/60 space-y-1 block">
          <span>Text des Abschieds (leer = Vorlage)</span>
          <textarea value={draft.farewell_text} onChange={(event) => set("farewell_text", event.target.value)} rows={2} maxLength={max} placeholder={saved.default_farewell}
            data-testid={`discord-guild-${id}-greeting-farewell-text`} className="w-full bg-[#0A0A0A] border border-white/10 px-2 py-1.5 rounded-sm text-sm" />
        </label>
      )}
      <p className="tls-type-small text-quiet">
        Platzhalter: <code>{"{user}"}</code> (Erwähnung, pingt nicht), <code>{"{name}"}</code>, <code>{"{server}"}</code>, <code>{"{anzahl}"}</code>, <code>{"{emoji:name}"}</code>.
        Bots werden nicht begrüßt, wer binnen zehn Minuten wiederkommt, nicht doppelt. Darunter stehen immer „Kanäle & Rollen“ und „Konto verknüpfen“ –
        bei verknüpften Konten Löwenrang und Vereinsrolle. Das Aussehen der Karte steht unter Gestaltung → Begrüßung.
      </p>
      {needsChannel && <p className="tls-type-small text-warn" data-testid={`discord-guild-${id}-greeting-needs-channel`}>Für den Kanal erst einen Kanal wählen.</p>}
      <div className="flex flex-wrap items-center gap-2">
        {changed && (
          <button type="button" disabled={off || needsChannel} data-testid={`discord-guild-${id}-greeting-save`}
            onClick={() => onSave({ channel: draft.channel, dm: draft.dm, farewell: draft.farewell, channel_id: draft.channel_id, text: draft.text, farewell_text: draft.farewell_text })}
            className="px-3 py-1.5 bg-brand text-black tls-type-label rounded-sm disabled:opacity-40">
            Begrüßung speichern
          </button>
        )}
        <button type="button" disabled={off} onClick={() => show("welcome", false)} data-testid={`discord-guild-${id}-greeting-preview`}
          className="px-3 py-1.5 border border-white/20 text-white/70 tls-type-label rounded-sm disabled:opacity-40">Vorschau</button>
        <button type="button" disabled={off} onClick={() => show("welcome", true)} data-testid={`discord-guild-${id}-greeting-preview-linked`}
          className="px-3 py-1.5 border border-white/20 text-white/70 tls-type-label rounded-sm disabled:opacity-40">Vorschau verknüpft</button>
        {draft.farewell && (
          <button type="button" disabled={off} onClick={() => show("farewell", false)} data-testid={`discord-guild-${id}-greeting-preview-farewell`}
            className="px-3 py-1.5 border border-white/20 text-white/70 tls-type-label rounded-sm disabled:opacity-40">Vorschau Abschied</button>
        )}
        <button type="button" disabled={off} onClick={() => sendTest("welcome")} data-testid={`discord-guild-${id}-greeting-test`}
          className="px-3 py-1.5 border border-[#5865F2]/60 text-[#b8c0ff] tls-type-label rounded-sm inline-flex items-center gap-1 disabled:opacity-40">
          <Send className="w-3 h-3" /> An mich senden
        </button>
      </div>
      {preview?.embed && (
        <div className="space-y-1">
          <div className="tls-type-small text-quiet">{preview.label}</div>
          <DiscordMessagePreview embed={preview.embed} buttons={preview.buttons} testId={`discord-guild-${id}-greeting-message`} />
        </div>
      )}
    </div>
  );
}

/** Angepinnter Hinweis „So verknüpfst du dein Konto“ (#2240): einmal je Server im Kanal der Begrüßung, mit Knopf zu Profil →
 * Socials. Aussehen unter Gestaltung → Begrüßung → „Konto verknüpfen (angepinnt)“. Ein zweites Mal nur über „Erneut senden“. */
export function GuildLinkPin({ guild, busy, onPosted }) {
  const confirm = useConfirm();
  const id = guild.guild_id;
  const pin = guild.link_pin || null;
  const channelId = guild.greeting?.channel_id || "";
  const [preview, setPreview] = useState(null);
  const [working, setWorking] = useState("");
  const show = async () => {
    setWorking("preview");
    try {
      const { data } = await api.post(`/settings/discord/guilds/${id}/link-pin/preview`);
      setPreview(data);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    } finally {
      setWorking("");
    }
  };
  const post = async () => {
    const ok = await confirm({ title: pin ? "Hinweis erneut senden?" : "Hinweis senden und anpinnen?", tone: "info", confirmLabel: "Senden",
      description: `Der Bot schreibt „So verknüpfst du dein Konto“ in den Kanal der Begrüßung von „${guild.name}“ und pinnt die Nachricht an. Alle am Server sehen sie.` });
    if (!ok) return;
    setWorking("post");
    try {
      const { data } = await api.post(`/settings/discord/guilds/${id}/link-pin`, { again: Boolean(pin) });
      if (data?.ok) toast.success(data.pinned ? "Hinweis gesendet und angepinnt." : "Hinweis gesendet – anpinnen ging nicht (Recht „Nachrichten anheften“ fehlt oder 50 Pins voll).");
      else toast.error(`Nicht gesendet: ${data?.error || data?.reason || "unbekannt"}`);
      await onPosted?.();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    } finally {
      setWorking("");
    }
  };
  const off = busy || !!working;
  return (
    <div className="space-y-2" data-testid={`discord-guild-${id}-link-pin`}>
      <div className="tls-type-label text-white/45">Hinweis „Konto verknüpfen“</div>
      <p className="tls-type-small text-white/55" data-testid={`discord-guild-${id}-link-pin-state`}>
        {pin
          ? `${pin.pinned ? "Angepinnt" : "Gesendet, nicht angepinnt"} seit ${formatWhen(pin.posted_at)}.`
          : channelId ? "Noch nicht gesendet – kommt in den Kanal der Begrüßung und wird angepinnt." : "Erst unter „Begrüßung“ einen Kanal wählen und speichern."}
      </p>
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={off} onClick={show} data-testid={`discord-guild-${id}-link-pin-preview`}
          className="px-3 py-1.5 border border-white/20 text-white/70 tls-type-label rounded-sm disabled:opacity-40">Vorschau</button>
        <button type="button" disabled={off || !channelId} onClick={post} data-testid={`discord-guild-${id}-link-pin-post`}
          className="px-3 py-1.5 border border-[#5865F2]/60 text-[#b8c0ff] tls-type-label rounded-sm inline-flex items-center gap-1 disabled:opacity-40">
          <Send className="w-3 h-3" /> {pin ? "Erneut senden" : "Senden und anpinnen"}
        </button>
      </div>
      {preview?.embed && <DiscordMessagePreview embed={preview.embed} buttons={preview.buttons} testId={`discord-guild-${id}-link-pin-message`} />}
    </div>
  );
}

/** Umgekehrte Sicht (#626): welche Spiele auf diesem Server zu Hause sind - zugeordnet wird im Spielformular. */
function GuildGames({ guild }) {
  const games = Array.isArray(guild.games) ? guild.games : [];
  return (
    <div className="tls-type-small" data-testid={`discord-guild-${guild.guild_id}-games`}>
      <span className="tls-type-label text-white/45 mr-2">Spiele auf diesem Server</span>
      {games.length ? games.map((game, index) => (
        <span key={game.id}>
          {index ? ", " : ""}
          <Link to={gamePageUrl(game.id)} className="text-white/75 hover:text-brand">{game.name}</Link>
          {game.inherited ? <span className="text-quiet"> (vom Hauptspiel)</span> : null}
        </span>
      )) : (
        <span className="text-quiet">{guild.role === "main" ? "alle Spiele ohne eigenen Server" : "noch keines – zuordnen auf der Spielseite unter Allgemein → Discord-Server"}</span>
      )}
    </div>
  );
}

function when(value) {
  const date = value ? asInstant(value) : null;
  return date && !Number.isNaN(date.getTime()) ? formatWhen(date) : "";
}

/** Rollen je Server (#629): letzter Abgleich in Worten - Änderungen, was fehlt, was angelegt wurde. */
export function rolesSyncText(sync) {
  if (!sync?.at) return "noch kein Abgleich – er läuft alle zehn Minuten, sobald der Bot verbunden ist";
  const parts = [`zuletzt ${when(sync.at)}`, `${sync.changes || 0} Änderungen`];
  if (sync.limited) parts.push("Rest im nächsten Lauf");
  if (sync.created?.length) parts.push(`angelegt: ${sync.created.join(", ")}`);
  return parts.join(" · ");
}

/** Vereinsrollen und Spiel-Rollen je Server (#629): Stand, was fehlt, und der Schalter „Fehlende Rollen anlegen“. */
function GuildRoles({ guild, busy, onToggle, onRanks, onGameRanks }) {
  const sync = guild.roles_sync || {};
  return (
    <div className="space-y-1 tls-type-small" data-testid={`discord-guild-${guild.guild_id}-roles`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>
          <span className="tls-type-label text-white/45 mr-2">Rollen</span>
          <span className="text-white/60" data-testid={`discord-guild-${guild.guild_id}-roles-state`}>{rolesSyncText(sync)}</span>
        </span>
        <label className="inline-flex items-center gap-2">
          <input type="checkbox" checked={!!guild.create_roles} disabled={busy} className="accent-[#5865F2]" data-testid={`discord-guild-${guild.guild_id}-create-roles`}
            onChange={(event) => onToggle(event.target.checked)} />
          Fehlende Rollen anlegen
        </label>
        {guild.role !== "main" && (
          <label className="inline-flex items-center gap-2">
            <input type="checkbox" checked={!!guild.rank_roles} disabled={busy} className="accent-[#5865F2]" data-testid={`discord-guild-${guild.guild_id}-rank-roles`}
              onChange={(event) => onRanks(event.target.checked)} />
            Löwenrang-Rollen
          </label>
        )}
        <label className="inline-flex items-center gap-2" title="Wer unter „Kanäle & Rollen“ einen höheren Spiel-Rang wählt, bekommt eine kurze Meldung in Community – ohne Ping.">
          <input type="checkbox" checked={!!guild.game_rank_posts} disabled={busy} className="accent-[#5865F2]" data-testid={`discord-guild-${guild.guild_id}-game-ranks`}
            onChange={(event) => onGameRanks(event.target.checked)} />
          Spiel-Ränge melden
        </label>
      </div>
      {sync.missing?.length ? (
        <div className="text-warn" data-testid={`discord-guild-${guild.guild_id}-roles-missing`}>
          Fehlt im Discord: {sync.missing.map((name) => `„${name}“`).join(", ")} – anlegen (gleicher Name) oder „Fehlende Rollen anlegen“.
        </div>
      ) : null}
      {sync.missing_games?.length ? (
        <div className="text-white/45" data-testid={`discord-guild-${guild.guild_id}-roles-games`}>
          Spiel-Rollen ohne Rolle hier: {sync.missing_games.map((name) => `„${name}“`).join(", ")} – nur nötig, wenn ihr sie hier wollt.
        </div>
      ) : null}
      {sync.rank_roles?.icons === false ? (
        <div className="text-white/45" data-testid={`discord-guild-${guild.guild_id}-rank-icons`}>Löwenrang-Rollen ohne Rahmen – Rollen-Icons erst ab Boost-Stufe 2.</div>
      ) : null}
      {sync.error ? <div className="text-warn" data-testid={`discord-guild-${guild.guild_id}-roles-error`}>{sync.error}</div> : null}
    </div>
  );
}

export function guildStatusText(guild) {
  if (guild.left_at) return "Bot nicht mehr auf dem Server";
  if (guild.role === "main") return "Hauptserver · an";
  return guild.enabled ? "Unterserver · an" : "Unterserver · aus";
}

function GuildIcon({ guild }) {
  if (guild.icon_url) return <img src={guild.icon_url} alt="" className="w-10 h-10 rounded-full object-cover shrink-0" />;
  const letters = String(guild.name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((word) => word[0]).join("").toUpperCase();
  return <span className="w-10 h-10 rounded-full bg-[#5865F2]/20 text-[#b8c0ff] tls-type-small font-bold flex items-center justify-center shrink-0">{letters || "?"}</span>;
}

export function DiscordGuildsPanel() {
  const confirm = useConfirm();
  const [data, setData] = useState(null);
  const [notes, setNotes] = useState({});
  const [health, setHealth] = useState({});
  const [busy, setBusy] = useState("");

  const load = useCallback(async () => {
    try {
      const { data: result } = await api.get("/settings/discord/guilds");
      setData(result || { guilds: [] });
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  const run = async (key, action) => {
    if (busy) return null;
    setBusy(key);
    try {
      return await action();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
      return null;
    } finally {
      setBusy("");
    }
  };
  const patch = (guild, body, message) => run(`patch-${guild.guild_id}`, async () => {
    await api.patch(`/settings/discord/guilds/${guild.guild_id}`, body);
    toast.success(message);
    await load();
  });
  const makeMain = async (guild) => {
    const ok = await confirm({ title: "Zum Hauptserver machen?", tone: "info", confirmLabel: "Hauptserver",
      description: `„${guild.name}“ wird der Hauptserver; der bisherige wird ein Unterserver. Seine Kanäle für Community, News und Events werden die „Kanäle je Zweck“; Vorstand, Betrieb, Test und Mitglieder wählst du danach neu.` });
    if (ok) await patch(guild, { role: "main" }, `„${guild.name}“ ist jetzt der Hauptserver – Vorstand, Betrieb, Test und Mitglieder unter „Kanäle je Zweck“ neu wählen.`);
  };
  const check = (guild) => run(`health-${guild.guild_id}`, async () => {
    const { data: result } = await api.post(`/settings/discord/guilds/${guild.guild_id}/health`);
    setHealth((current) => ({ ...current, [guild.guild_id]: result }));
  });
  const invite = (guild) => run(`invite-${guild.guild_id}`, async () => {
    const { data: result } = await api.post(`/settings/discord/guilds/${guild.guild_id}/invite`);
    if (result?.ok) toast.success("Einladungslink erzeugt.");
    else toast.error(`Kein Link: ${result?.error || result?.reason || "unbekannt"}`);
    await load();
  });
  const test = async (guild) => {
    let body = {};
    if (guild.role !== "main") {
      const ok = await confirm({ title: "Testnachricht senden?", tone: "info", confirmLabel: "Senden",
        description: `Die Testnachricht geht in den Systemkanal von „${guild.name}“ – den sehen alle auf diesem Server.` });
      if (!ok) return;
      body = { confirm: true };
    }
    await run(`test-${guild.guild_id}`, async () => {
      const { data: result } = await api.post(`/settings/discord/guilds/${guild.guild_id}/test`, body);
      if (result?.ok) toast.success(guild.role === "main" ? "Testnachricht im Testkanal." : "Testnachricht im Systemkanal.");
      else toast.error(`Nicht gesendet: ${result?.error || result?.reason || "unbekannt"}`);
    });
  };

  if (!data) return null;
  const guilds = data.guilds || [];
  return (
    <div className="border border-white/10 bg-[#121212] rounded-sm p-5 space-y-4" data-testid="discord-guilds">
      <div>
        <div className="font-bold uppercase inline-flex items-center gap-2"><Server className="w-4 h-4 text-[#5865F2]" /> Server</div>
        <p className="mt-1 tls-type-small text-white/50">
          Ein Bot, mehrere Server: Der Hauptserver bekommt alle Meldungen wie bisher. Weitere Server – etwa je Spiel – erscheinen hier, sobald der Bot
          dort ist, und bleiben aus, bis du sie einschaltest. Es gibt immer genau einen Hauptserver.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-3 tls-type-small" data-testid="discord-guilds-invite-bot">
        {data.bot_invite_url ? (
          <a href={data.bot_invite_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 px-3 py-1.5 bg-[#5865F2] hover:bg-[#4752C4] text-white font-bold uppercase tracking-wider rounded-sm">
            <ExternalLink className="w-3.5 h-3.5" /> Bot auf einen weiteren Server holen
          </a>
        ) : (
          <span className="text-white/45">Der Link, mit dem du den Bot auf einen weiteren Server holst, erscheint, sobald der Bot einmal verbunden war.</span>
        )}
        {!data.connected && <span className="text-warn">Der Bot ist gerade nicht verbunden – die Liste zeigt den zuletzt gesehenen Stand.</span>}
      </div>
      {guilds.length === 0 ? (
        <div className="tls-type-small text-white/45" data-testid="discord-guilds-empty">Noch kein Server bekannt – sobald der Bot verbunden ist, steht sein Server hier.</div>
      ) : (
        <div className="space-y-3">
          {guilds.map((guild) => {
            const report = health[guild.guild_id];
            const missing = guild.missing_permissions || [];
            const note = notes[guild.guild_id] ?? (guild.note || "");
            return (
              <div key={guild.guild_id} className={`border rounded-sm p-3 space-y-3 ${guild.role === "main" ? "border-[#5865F2]/45" : "border-white/10"} ${guild.left_at ? "opacity-60" : ""}`}
                data-testid={`discord-guild-${guild.guild_id}`}>
                <div className="flex flex-wrap items-center gap-3">
                  <GuildIcon guild={guild} />
                  <div className="min-w-0 flex-1">
                    <div className="font-bold inline-flex items-center gap-2 min-w-0">
                      <span className="tls-wrap">{guild.name}</span>
                      {guild.role === "main" && <Crown className="w-3.5 h-3.5 text-brand shrink-0" aria-label="Hauptserver" />}
                    </div>
                    <div className="tls-type-small text-white/45" data-testid={`discord-guild-${guild.guild_id}-status`}>
                      {guildStatusText(guild)}{guild.member_count != null ? ` · ${guild.member_count} Mitglieder` : ""}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {guild.role !== "main" && !guild.left_at && (
                      <>
                        <label className="inline-flex items-center gap-2 tls-type-small">
                          <input type="checkbox" checked={!!guild.enabled} disabled={!!busy} className="accent-ok" data-testid={`discord-guild-${guild.guild_id}-enabled`}
                            onChange={(event) => patch(guild, { enabled: event.target.checked }, event.target.checked ? `„${guild.name}“ ist an.` : `„${guild.name}“ ist aus – dorthin geht nichts mehr.`)} />
                          an
                        </label>
                        <button type="button" onClick={() => makeMain(guild)} disabled={!!busy} data-testid={`discord-guild-${guild.guild_id}-main`}
                          className="px-3 py-1.5 border border-brand/40 text-brand tls-type-label rounded-sm disabled:opacity-40">Zum Hauptserver</button>
                      </>
                    )}
                    <button type="button" onClick={() => check(guild)} disabled={!!busy} data-testid={`discord-guild-${guild.guild_id}-health`}
                      className="px-3 py-1.5 border border-white/20 text-white/70 tls-type-label rounded-sm inline-flex items-center gap-1 disabled:opacity-40">
                      <RefreshCw className={`w-3 h-3 ${busy === `health-${guild.guild_id}` ? "animate-spin" : ""}`} /> Prüfen
                    </button>
                    {!guild.left_at && (
                      <button type="button" onClick={() => test(guild)} disabled={!!busy} data-testid={`discord-guild-${guild.guild_id}-test`}
                        className="px-3 py-1.5 border border-[#5865F2]/60 text-[#b8c0ff] tls-type-label rounded-sm inline-flex items-center gap-1 disabled:opacity-40">
                        <Send className="w-3 h-3" /> Test
                      </button>
                    )}
                  </div>
                </div>
                {missing.length > 0 && (
                  <div className="tls-type-small text-warn" data-testid={`discord-guild-${guild.guild_id}-missing`}>
                    Dem Bot fehlt: {missing.map((entry) => `„${entry.label}“`).join(", ")} – Discord → Servereinstellungen → Rollen → Rolle des Bots.
                  </div>
                )}
                <div className="grid sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-2 tls-type-small">
                  <div className="flex items-center gap-2 min-w-0">
                    <Link2 className="w-3.5 h-3.5 text-quiet shrink-0" />
                    {guild.invite_url
                      ? <a href={guild.invite_url} target="_blank" rel="noreferrer" className="text-[#b8c0ff] hover:text-white truncate" title={guild.invite_url} data-testid={`discord-guild-${guild.guild_id}-invite-url`}>{guild.invite_url}</a>
                      : <span className="text-quiet">Kein Einladungslink</span>}
                    {!guild.left_at && (
                      <button type="button" onClick={() => invite(guild)} disabled={!!busy} data-testid={`discord-guild-${guild.guild_id}-invite`}
                        className="shrink-0 px-2 py-1 border border-white/15 text-white/60 tls-type-label rounded-sm disabled:opacity-40">
                        {guild.invite_url ? "Neu erzeugen" : "Erzeugen"}
                      </button>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <input value={note} onChange={(event) => setNotes((current) => ({ ...current, [guild.guild_id]: event.target.value }))} maxLength={300} placeholder="Notiz (z. B. wofür dieser Server ist)"
                      aria-label={`Notiz zu ${guild.name}`} data-testid={`discord-guild-${guild.guild_id}-note`} className="flex-1 min-w-0 bg-[#0A0A0A] border border-white/10 px-2 py-1.5 rounded-sm" />
                    {note !== (guild.note || "") && (
                      <button type="button" onClick={() => patch(guild, { note }, "Notiz gespeichert.")} disabled={!!busy} data-testid={`discord-guild-${guild.guild_id}-note-save`}
                        className="px-2 py-1 bg-brand text-black tls-type-label rounded-sm disabled:opacity-40">Speichern</button>
                    )}
                  </div>
                </div>
                {!guild.left_at && <GuildGames guild={guild} />}
                {!guild.left_at && (guild.role === "main" || guild.enabled) && (
                  <GuildRoles guild={guild} busy={!!busy}
                    onToggle={(on) => patch(guild, { create_roles: on }, on ? `„${guild.name}“: fehlende Rollen legt der Bot beim nächsten Abgleich an.` : "Der Bot legt hier keine Rollen mehr an.")}
                    onRanks={(on) => patch(guild, { rank_roles: on }, on ? `„${guild.name}“: Löwenrang-Rollen kommen mit dem nächsten Abgleich (wenn „Löwenrang als Rolle“ an ist).` : "Löwenrang-Rollen hier aus.")}
                    onGameRanks={(on) => patch(guild, { game_rank_posts: on }, on ? `„${guild.name}“: neue Spiel-Ränge kommen in Community.` : "Spiel-Ränge werden hier nicht mehr gemeldet.")} />
                )}
                {!guild.left_at && (guild.role === "main" || guild.enabled) && (
                  <GuildModlog guild={guild} busy={!!busy} onSave={(modlog) => patch(guild, { modlog }, modlog.channel_id ? "Protokoll gespeichert." : "Protokoll für diesen Server aus.")} />
                )}
                {!guild.left_at && (guild.role === "main" || guild.enabled) && (
                  <GuildGreeting guild={guild} busy={!!busy} onSave={(greeting) => patch(guild, { greeting },
                    greeting.channel || greeting.dm ? "Begrüßung gespeichert." : "Begrüßung für diesen Server aus.")} />
                )}
                {!guild.left_at && (guild.role === "main" || guild.enabled) && (
                  <GuildLinkPin guild={guild} busy={!!busy} onPosted={load} />
                )}
                {guild.role !== "main" && !guild.left_at && (
                  <GuildChannels guild={guild} busy={!!busy} onSave={(channels) => patch(guild, { channels }, "Kanäle gespeichert.")} />
                )}
                {report && (
                  <ul className="space-y-1 tls-type-small" data-testid={`discord-guild-${guild.guild_id}-report`}>
                    {report.checks.map((entry) => (
                      <li key={entry.key} className={`flex items-start gap-2 ${entry.ok ? "text-white/60" : "text-warn"}`}>
                        {entry.ok ? <CheckCircle2 className="w-3.5 h-3.5 text-ok shrink-0 mt-0.5" /> : <XCircle className="w-3.5 h-3.5 shrink-0 mt-0.5" />}
                        <span>{entry.text}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
