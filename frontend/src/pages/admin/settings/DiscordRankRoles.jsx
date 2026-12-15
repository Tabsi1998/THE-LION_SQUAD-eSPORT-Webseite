// Löwenrang als Rolle (#2233): der Schalter für den Hauptserver und die zwölf Rollen, die der Bot anlegt.
// Unterserver schalten es im Server-Verzeichnis zu; MEE6-Level-Rollen fasst der Bot nie an.

export function rankIconText(icons) {
  if (icons === false) return "Rollen-Icons sind auf dem Hauptserver nicht möglich (erst ab Boost-Stufe 2) – die Rollen kommen ohne Rahmen.";
  if (icons === true) return "Der Hauptserver kann Rollen-Icons – jede Rolle bekommt den Rahmen ihres Rangs.";
  return "Ob Rollen-Icons gehen, zeigt der erste Abgleich (erst ab Boost-Stufe 2).";
}

export function DiscordRankRoles({ state, busy, onToggle }) {
  if (!state) return null;
  const roles = Array.isArray(state.roles) ? state.roles : [];
  return (
    <div className="border border-white/10 rounded-sm p-3 space-y-2" data-testid="discord-rank-roles">
      <label className="inline-flex items-center gap-2 tls-type-small font-bold">
        <input type="checkbox" checked={Boolean(state.enabled)} disabled={busy} onChange={(event) => onToggle(event.target.checked)}
          className="accent-brand" data-testid="discord-rank-roles-enabled" />
        Löwenrang als Rolle
      </label>
      <p className="tls-type-small text-white/50 max-w-2xl">
        Wer sein Discord-Konto verknüpft hat, trägt am Hauptserver die Rolle seines Löwenrangs – genau eine, beim Aufstieg tauscht der Bot sie.
        Ohne Verknüpfung nimmt er sie wieder ab. Unterserver schalten es im Server-Verzeichnis dazu. Alte Level-Rollen (z. B. von MEE6) bleiben, bis ihr sie von Hand löscht.
      </p>
      <div className={`tls-type-small ${state.icons === false ? "text-warn" : "text-white/45"}`} data-testid="discord-rank-roles-icons">{rankIconText(state.icons)}</div>
      {state.missing?.length ? (
        <div className="tls-type-small text-warn" data-testid="discord-rank-roles-missing">Noch nicht angelegt: {state.missing.join(", ")} – der Bot braucht „Rollen verwalten“.</div>
      ) : null}
      <ul className="grid sm:grid-cols-2 lg:grid-cols-3 gap-1.5" data-testid="discord-rank-roles-preview">
        {roles.map((role) => (
          <li key={role.rank} className="flex items-center gap-2 tls-type-small min-w-0">
            {state.icons !== false && <img src={role.icon} alt="" width={20} height={20} loading="lazy" className="w-5 h-5 shrink-0" />}
            <span className="font-bold tls-wrap" style={{ color: role.color }}>{role.name}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
