// Reiter „Allgemein“ der Spielseite (#2249): Name, Adresse, Art, Hauptspiel, Kurzname, Einzelspieler erlaubt (#1629), Plakette (#1317), Logo, Cover und Discord. Spiel-IDs und
// Modi haben eigene Reiter - jede Angabe steht an genau einer Stelle.
import { FormGrid, FormSection } from "@/components/tls/AdminForm";
import { CheckField, SelectField, TextField } from "@/components/tls/FormFields";
import { ImageUpload } from "@/components/tls/ImageUpload";
import { GamePlaque } from "@/components/tls/GamePlaque";
import { PLAQUE_SIZES, isPlaqueColor, plaqueColor, plaqueInk } from "@/lib/gamePlaque";
import { gameLabel, gameOptionLabel, selectableGames } from "@/lib/gameLabels";
import { GAME_KIND_OPTIONS, slugFrom } from "@/lib/gameForm";

const KIND_HINTS = {
  standalone: "Ein Spiel ohne Versionen, etwa Mario Kart 8 Deluxe.",
  series: "Eine Reihe mit eigenen Versionen darunter, etwa Call of Duty.",
  edition: "Eine Version unter einem Hauptspiel, etwa Black Ops 7. Sie bekommt eigene Modi und Maps.",
};

// Spiel-Rolle im Discord (#629): je Hauptspiel eine; leer heißt „<Kurzname>-Spieler“. Editionen zählen fürs Hauptspiel.
export function roleNameDefault(form) {
  return `${(form.short_name || form.name || "Spiel").trim()}-Spieler`;
}

// Server-Emoji des Spiels (#2239): leer heißt „game_<kurzname>“ - wie der Bot den Namen bildet (services/discord_emojis.py).
export function emojiNameDefault(form) {
  const base = (form.short_name || form.name || "").trim().toLowerCase()
    .replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss")
    .normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  return base ? `game_${base}`.slice(0, 32) : "";
}

// Discord-Server je Spiel (#626): leer heißt erben - vom Hauptspiel, sonst der Hauptserver.
export function inheritedServerText(form, games, servers) {
  const main = servers.find((server) => server.role === "main");
  const parent = form.kind === "edition" ? games.find((game) => game.id === form.parent_game_id) : null;
  const parentServer = parent?.discord_guild_id ? servers.find((server) => server.guild_id === parent.discord_guild_id) : null;
  if (parentServer && parentServer.enabled && !parentServer.left) return `geerbt von ${gameLabel(parent)}: ${parentServer.name}`;
  return main ? `Hauptserver: ${main.name}` : "Hauptserver";
}

export function serverOptionLabel(server) {
  if (server.left) return `${server.name} – Bot nicht mehr dort`;
  return `${server.name}${server.role === "main" ? " (Hauptserver)" : ""}${server.enabled ? "" : " – ausgeschaltet"}`;
}

function DiscordServerField({ form, games, servers, onChange, testId }) {
  if (!servers.length) return null;
  const current = servers.find((server) => server.guild_id === form.discord_guild_id);
  const options = servers.filter((server) => !server.left || server.guild_id === form.discord_guild_id);
  const inherited = inheritedServerText(form, games, servers);
  return (
    <div className="space-y-1 min-w-0">
      <SelectField label="Discord-Server" value={form.discord_guild_id} onChange={onChange} testId={testId}
        options={[["", `Erben (${inherited})`], ...options.map((server) => [server.guild_id, serverOptionLabel(server)])]}
        hint="Wohin Turnier- und Liga-Meldungen dieses Spiels gehen." />
      {current && (!current.enabled || current.left) ? (
        <div className="tls-type-small text-quiet" data-testid={`${testId}-off`}>Dieser Server ist {current.left ? "nicht mehr erreichbar" : "ausgeschaltet"} – bis dahin gilt: {inherited}.</div>
      ) : null}
    </div>
  );
}

// Spiel-Plakette (#1317): Kürzel auf der Farbe des Spiels - leer heißt eine ruhige Farbe aus der Spiel-ID. Die Vorschau zeigt
// alle Größen; reicht Weiß auf der Farbe nicht, schreibt die Plakette dunkel - das sagt der Hinweis.
export function PlaqueField({ gameId, form, onChange }) {
  const raw = String(form.plaque_color || "").trim();
  const chosen = isPlaqueColor(raw);
  const game = { id: gameId || form.slug || form.name, name: form.name || "Spiel", short_name: form.short_name, plaque_color: chosen ? raw : null };
  const color = plaqueColor(game);
  const dark = plaqueInk(color) === "dark";
  const longLabel = String(form.short_name || "").trim().length > 4;
  return (
    <div className="space-y-3 min-w-0" data-testid="game-edit-plaque">
      <div className="flex flex-wrap items-end gap-3">
        <label className="space-y-1">
          <span className="block tls-type-label text-quiet">Farbe</span>
          <input type="color" value={color.toLowerCase()} onChange={(event) => onChange(event.target.value.toUpperCase())}
            aria-label="Farbe der Plakette wählen" data-testid="game-edit-plaque-picker" className="h-10 w-14 cursor-pointer rounded-sm border border-white/10 bg-[#0A0A0A] p-1" />
        </label>
        <div className="min-w-[9rem] flex-1">
          <TextField label="Farbwert" value={form.plaque_color} onChange={(value) => onChange(value)} placeholder={`automatisch (${color})`}
            maxLength={7} testId="game-edit-plaque-color" />
        </div>
        {chosen ? (
          <button type="button" onClick={() => onChange("")} data-testid="game-edit-plaque-auto"
            className="tls-btn tls-btn--quiet px-3 py-2 rounded-sm tls-type-label">Automatisch</button>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-3 rounded-sm border border-white/10 bg-[#0A0A0A] p-3" data-testid="game-edit-plaque-preview">
        {PLAQUE_SIZES.map((size) => <GamePlaque key={size} game={game} size={size} testId={`game-edit-plaque-preview-${size}`} />)}
      </div>
      {raw && !chosen ? <p className="tls-type-small text-warn" data-testid="game-edit-plaque-invalid">Farbe als #RRGGBB angeben, z. B. #2E5E8C.</p> : null}
      {dark ? (
        <p className="tls-type-small text-quiet" data-testid="game-edit-plaque-dark">Weiß ist auf dieser Farbe zu schwach – die Plakette schreibt dunkel.</p>
      ) : null}
      {longLabel ? (
        <p className="tls-type-small text-quiet" data-testid="game-edit-plaque-long">Das Kürzel hat mehr als 4 Zeichen – auf der Plakette steht es kleiner.</p>
      ) : null}
    </div>
  );
}

export function EditionPreview({ form, games }) {
  const parent = games.find((game) => game.id === form.parent_game_id);
  if (!parent || form.kind !== "edition" || !form.name) return null;
  return (
    <div className="rounded-sm border border-brand/20 bg-brand/5 p-3 tls-type-small text-white/60" data-testid="game-edition-preview">
      Anzeige in Turnieren und Profilen: <span className="font-bold text-white">{gameLabel({ ...form, parent_game: parent })}</span>
    </div>
  );
}

export function GameGeneralTab({ gameId, form, onChange, games, servers }) {
  const set = (key, value) => onChange({ ...form, [key]: value });
  const isEdition = form.kind === "edition";
  const parentOptions = selectableGames(games, form.parent_game_id).filter((game) => game.id !== gameId && game.kind !== "edition")
    .map((game) => [game.id, gameOptionLabel(game)]);
  return (
    <div className="space-y-5">
      <FormSection title="Name und Art" testId="game-general-identity">
        <FormGrid cols={2}>
          <TextField label={isEdition ? "Versionsname" : "Name"} required value={form.name}
            onChange={(value) => onChange({ ...form, name: value, slug: form.slug || slugFrom(value) })}
            placeholder={isEdition ? "z. B. Black Ops 7" : "z. B. Call of Duty"} testId="game-edit-name" />
          <TextField label="Kurzname" value={form.short_name} onChange={(value) => set("short_name", value)} placeholder="z. B. MK8DX"
            hint="Für enge Stellen wie Tabellen und die Discord-Rolle." testId="game-edit-short" />
          <SelectField label="Art" value={form.kind} onChange={(value) => set("kind", value)} options={GAME_KIND_OPTIONS} hint={KIND_HINTS[form.kind]} testId="game-edit-kind" />
          <TextField label="Adresse" required maxLength={80} value={form.slug} onChange={(value) => set("slug", slugFrom(value))}
            hint="Steht in Links und bleibt beim Umbenennen gleich. Unter ihr stehen die Spieler-IDs – ändert ihr sie, leiten alte Links weiter, und hängen schon IDs daran, fragt die Seite nach." testId="game-edit-slug" />
        </FormGrid>
        {isEdition && (
          <div className="space-y-3 rounded-sm border border-white/10 bg-[#0A0A0A] p-3">
            <SelectField label="Hauptspiel" value={form.parent_game_id} onChange={(value) => set("parent_game_id", value)}
              options={[["", "Hauptspiel wählen"], ...parentOptions]} hint="Woher die Version Discord und, wenn gewünscht, die Spiel-IDs erbt." testId="game-edit-parent" />
            <EditionPreview form={form} games={games} />
          </div>
        )}
        {/* Teilnahme (#1629, Nr. 296): Solo-Ligen (1 gegen 1) nur mit Einzelspielern. Ausschalten sperrt der Server, solange Solo-Ligen das Spiel spielen. */}
        <CheckField label="Einzelspieler erlaubt" checked={form.supports_solo !== false} onChange={(value) => set("supports_solo", value)} testId="game-edit-solo"
          hint="Für Solo-Ligen, in denen jede Person für sich spielt (1 gegen 1). Aus: nur Team-Ligen. Spielt schon eine Solo-Liga dieses Spiel, bleibt es an." />
      </FormSection>
      <FormSection title="Plakette" hint="Kürzel auf der Farbe des Spiels – so steht das Spiel in Listen, Kalender, Profil und Dashboard. Das Kürzel ist der Kurzname (am besten bis 4 Zeichen)." testId="game-general-plaque">
        <PlaqueField gameId={gameId} form={form} onChange={(value) => set("plaque_color", value)} />
      </FormSection>
      <FormSection title="Bilder" hint="Logo für Listen und Profile, Cover für Turnier- und Spielseiten." testId="game-general-images">
        <FormGrid cols={2}>
          <ImageUpload value={form.logo_url} onChange={(value) => set("logo_url", value)} label="Logo" testId="game-edit-logo" variant="square" endpoint="/uploads/logo?trim_empty_borders=false" allowLibrary logo />
          <ImageUpload value={form.cover_url} onChange={(value) => set("cover_url", value)} label="Cover" testId="game-edit-cover" variant="wide" allowLibrary />
        </FormGrid>
      </FormSection>
      {servers.length || !isEdition ? (
        <FormSection title="Discord" testId="game-general-discord">
          <FormGrid cols={2}>
            <DiscordServerField form={form} games={games} servers={servers} onChange={(value) => set("discord_guild_id", value)} testId="game-edit-discord" />
            {!isEdition && (
              <TextField label="Discord-Rolle" maxLength={100} value={form.discord_role_name} onChange={(value) => set("discord_role_name", value)}
                placeholder={roleNameDefault(form)} hint={`Leer: „${roleNameDefault(form)}“. Spielversionen nutzen die Rolle des Hauptspiels.`} testId="game-edit-role" />
            )}
            <TextField label="Discord-Emoji" maxLength={32} value={form.discord_emoji_name} onChange={(value) => set("discord_emoji_name", value)}
              placeholder={emojiNameDefault(form)} hint={`Name des Server-Emojis für {spiel_emoji} – leer: „${emojiNameDefault(form) || "game_<kurzname>"}“. Fehlt es auf einem Server, bleibt die Stelle leer.`}
              testId="game-edit-emoji" />
          </FormGrid>
        </FormSection>
      ) : null}
    </div>
  );
}
