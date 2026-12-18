import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, formatRequestError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { CheckField, SelectField, TextField } from "@/components/tls/FormFields";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { useModalBehavior } from "@/hooks/useModalBehavior";
import { toast } from "sonner";
import { AREA_HINTS, AREA_LABELS, GRANTABLE_AREAS, ROLE_AREAS, roleLabel } from "@/lib/permissions";
import { USERNAME_RULE_HINT, usernameProblem } from "@/lib/username";
import { listLimitHint } from "@/lib/membershipMail";
import { banState, effectiveAreas, invitationText, rightsChange, rightsHistoryLine } from "@/lib/userRights";
import { formatWhen } from "@/lib/datetime";
import { AlertTriangle, ChevronDown, Pencil, Plus, X } from "lucide-react";
import { ShortCaps } from "@/components/tls/ShortCaps";

// Alle Benutzer (#1357): die Liste ist nur zum Lesen - Name, Konto-Art, Rolle als Wort, Bereiche als Schilder, gesperrt
// ja/nein. „Bearbeiten“ öffnet ein Seitenblatt: Rolle und Freigaben ändert nur der Superadmin, erst mit „Speichern“ und
// einer Rückfrage mit Satz; eine unbestätigte E-Mail lässt sich dort mit Grund von Hand bestätigen (#2880); gesperrt wird dort mit dem Grund-Fenster, die Person bekommt den Grund per Mail. Zum
// Mitgliedsantrag eingeladen wird auf „Bewerbungen“ - hier steht nur der Stand. Quelle der Wahrheit: docs/ROLLEN.md.
const ROLE_OPTIONS = ["player", "moderator", "tournament_admin", "club_admin", "superadmin"];
export const ROLE_INFO = {
  player: { can: ["Teilnahme, Profil, App, eigene Anmeldungen"], cannot: ["Adminbereich – außer mit Freigabe oder Vorstandsposten"] },
  moderator: { can: ["Meldungen, Chats, Wortfilter, Bildprüfung und Verwarnungen", "Als Helfer eingetragen: genau die Rechte dieses Einsatzes"], cannot: ["Turniere, Fast Lap, Events und Exporte – außer als Helfer", "Redaktion, Mitgliederdaten"] },
  tournament_admin: { can: ["Turniere, Events, Stationen, Fast Lap, Saisons, Gewinne", "Moderation"], cannot: ["News, Galerie, Sponsoren (Redaktion)", "Mitglieder, Dokumente, Einstellungen"] },
  club_admin: { can: ["Alle Bereiche inklusive System"], cannot: ["Rollen und Freigaben vergeben", "Konten mit Adminbereich bannen"] },
  superadmin: { can: ["Alles, dazu Rollen, Freigaben und Setup"], cannot: ["andere Superadmin-Konten bannen"] },
};
// Bannen: jedes Mal mit Grund (steht im Protokoll und in der Mail an die Person).
const BAN_REASON_MIN = 5;

function day(value) {
  try {
    return formatWhen(value, { time: false, relative: false });
  } catch {
    return "";
  }
}

function displayName(user) {
  return user?.display_name || user?.username || "Konto";
}

/** Bereiche einer Zeile als Schilder: aus Rolle und Freigaben, dazu „über Vorstand“, wenn der Server das meldet. */
function areaBadges(user) {
  const areas = effectiveAreas(user.role, user.areas).map((area) => ({ key: area, label: AREA_LABELS[area] }));
  if (user.areas_from_board && !areas.some((area) => area.key === "club")) areas.push({ key: "club-board", label: "Vereinsverwaltung über Vorstand" });
  return areas;
}

function accountKind(user) {
  return user.is_club_member ? "Vereinsmitglied" : "Community";
}

function statusText(user) {
  if (user.is_banned) return "gesperrt";
  if (user.email_verified === false) return "E-Mail unbestätigt";
  if (user.password_setup_required) return "Zugangs-Mail offen";
  return "";
}

export default function AdminUsersPage() {
  const { isSuperAdmin, user: me, can } = useAuth();
  const [list, setList] = useState([]);
  const [q, setQ] = useState("");
  const [creating, setCreating] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const load = useCallback(async () => {
    const { data } = await api.get(`/users${q ? `?q=${encodeURIComponent(q)}` : ""}`);
    setList(Array.isArray(data) ? data : []);
  }, [q]);

  useEffect(() => { load().catch((error) => toast.error(formatRequestError(error, "Die Benutzer lassen sich gerade nicht laden."))); }, [load]);
  useApiInvalidation(load, ["users"]);

  const roleCounts = useMemo(() => list.reduce((acc, user) => {
    const role = user.role || "player";
    acc[role] = (acc[role] || 0) + 1;
    return acc;
  }, {}), [list]);
  const editing = list.find((user) => user.id === editingId) || null;
  // Fest, damit das Blatt beim Neuladen der Liste den Fokus nicht verliert.
  const closeSheet = useCallback(() => setEditingId(null), []);

  return (
    <AdminLayout>
      <div className="flex items-end justify-between gap-4 flex-wrap mb-6">
        <div>
          <span className="tls-type-label text-brand">Mitglieder</span>
          <h1 className="tls-type-title mt-1"><ShortCaps>Alle Benutzer</ShortCaps></h1>
          <p className="mt-2 max-w-2xl tls-type-small text-white/55">Die Liste ist zum Lesen. „Bearbeiten“ öffnet das Konto: {isSuperAdmin ? "Rolle und Freigaben ändern sich erst mit „Speichern“ und einer Rückfrage." : "Rolle und Bereiche stehen dort als Text; Spieler-Konten sperrst du mit Grund."}</p>
        </div>
        {isSuperAdmin && (
          <button onClick={() => setCreating(true)} data-testid="user-create-open" className="inline-flex items-center gap-2 px-4 py-2 bg-brand text-black rounded-sm tls-type-label">
            <Plus className="w-3.5 h-3.5" /> Benutzer anlegen
          </button>
        )}
      </div>
      <input placeholder="Name, Benutzername, E-Mail oder Mitgliedsnummer suchen …" value={q} onChange={(e) => setQ(e.target.value)} data-testid="users-search" className="w-full max-w-md bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm mb-4" />
      {listLimitHint(list.length) && <p className="mb-4 border border-warn/40 bg-warn/5 rounded-sm p-3 tls-type-small text-white/80" data-testid="users-limit-hint">{listLimitHint(list.length)}</p>}

      <details className="mb-5 border border-white/10 bg-[#121212] rounded-sm group" data-testid="roles-info">
        <summary className="cursor-pointer list-none px-4 py-3 flex items-center justify-between gap-3">
          <span className="tls-type-label text-brand">Was die Rollen dürfen</span>
          <ChevronDown className="w-4 h-4 text-white/50 transition group-open:rotate-180" />
        </summary>
        <div className="px-4 pb-4">
          <p className="tls-type-small text-white/50 max-w-2xl">Die Rolle ist die Grundstufe; einzelne Bereiche (Turnierleitung, Redaktion, Vereinsverwaltung, Finanzen) gibt der Superadmin je Person frei. Wer einen Vorstandsposten hält, hat die Vereinsverwaltung von selbst. Was sich bei einer Person geändert hat, steht unter „Bearbeiten“ im Rechte-Verlauf.</p>
          <div className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {ROLE_OPTIONS.map((role) => {
              const info = ROLE_INFO[role] || { can: [], cannot: [] };
              const count = roleCounts[role] || 0;
              return (
                <div key={role} className={`rounded-sm border px-3 py-3 ${role === "superadmin" ? "border-brand/25 bg-brand/5" : "border-white/10 bg-black/15"}`}>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="tls-type-small font-bold text-white">{roleLabel(role)}</div>
                      <ul className="mt-1 tls-type-small leading-relaxed text-white/55" data-testid={`role-can-${role}`}>
                        {info.can.map((line) => <li key={line}>✓ {line}</li>)}
                      </ul>
                      {info.cannot.length ? (
                        <ul className="mt-1 tls-type-small leading-relaxed text-quiet" data-testid={`role-cannot-${role}`}>
                          {info.cannot.map((line) => <li key={line}>✗ {line}</li>)}
                        </ul>
                      ) : null}
                    </div>
                    <div className="tls-type-section tls-type-num text-brand">{count}</div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </details>

      {/* PC: Tabelle; Tablet und Handy: Karten - beides nur zum Lesen. */}
      <div className="hidden lg:block border border-white/10 rounded-sm bg-[#121212] tls-swipe pb-0">
        <table className="w-full tls-type-small" data-testid="users-table">
          <thead className="bg-[#0A0A0A] tls-type-label text-white/50">
            <tr>
              <th className="text-left px-4 py-3">Name</th>
              <th className="text-left px-4 py-3">Konto</th>
              <th className="text-left px-4 py-3">Rolle</th>
              <th className="text-left px-4 py-3">Bereiche</th>
              <th className="text-left px-4 py-3">Stand</th>
              <th className="text-right px-4 py-3"><span className="sr-only">Aktion</span></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/5">
            {list.map((u) => (
              <tr key={u.id} className={u.is_banned ? "opacity-60" : ""} data-testid={`user-row-${u.username}`}>
                <td className="px-4 py-3">
                  <div className="font-semibold">{displayName(u)}</div>
                  <div className="tls-type-small text-quiet">@{u.username}</div>
                </td>
                <td className="px-4 py-3 text-white/70 tls-type-small">{accountKind(u)}</td>
                <td className="px-4 py-3" data-testid={`user-role-${u.username}`}>{roleLabel(u.role || "player")}</td>
                <td className="px-4 py-3">
                  <div className="flex flex-wrap gap-1" data-testid={`user-areas-${u.username}`}>
                    {areaBadges(u).map((area) => <span key={area.key} className="tls-type-label px-2 py-0.5 rounded-sm border border-brand/30 text-brand">{area.label}</span>)}
                    {!areaBadges(u).length && <span className="tls-type-small text-quiet">–</span>}
                  </div>
                </td>
                <td className="px-4 py-3 tls-type-small">
                  {statusText(u) ? <span className={u.is_banned ? "text-warn font-bold" : "text-quiet"}>{statusText(u)}</span> : <span className="text-quiet">–</span>}
                </td>
                <td className="px-4 py-3 text-right">
                  <button type="button" onClick={() => setEditingId(u.id)} data-testid={`user-edit-${u.username}`} className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-white/15 text-white/80 hover:border-brand/50 hover:text-white rounded-sm tls-type-label">
                    <Pencil className="w-3 h-3" /> Bearbeiten
                  </button>
                </td>
              </tr>
            ))}
            {!list.length && <tr><td colSpan="6" className="px-4 py-10 text-center text-quiet">Keine Konten gefunden.</td></tr>}
          </tbody>
        </table>
      </div>
      <ul className="lg:hidden space-y-2" data-testid="users-cards">
        {list.map((u) => (
          <li key={u.id} className={`border border-white/10 bg-[#121212] rounded-sm p-3 ${u.is_banned ? "opacity-70" : ""}`}>
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="font-semibold tls-wrap">{displayName(u)}</div>
                <div className="tls-type-small text-white/45 tls-wrap">@{u.username} · {accountKind(u)} · {roleLabel(u.role || "player")}</div>
              </div>
              <button type="button" onClick={() => setEditingId(u.id)} data-testid={`user-edit-card-${u.username}`} className="shrink-0 inline-flex items-center gap-1.5 px-3 py-1.5 border border-white/15 text-white/80 rounded-sm tls-type-label">
                <Pencil className="w-3 h-3" /> Bearbeiten
              </button>
            </div>
            {(areaBadges(u).length > 0 || statusText(u)) && (
              <div className="mt-2 flex flex-wrap gap-1">
                {areaBadges(u).map((area) => <span key={area.key} className="tls-type-label px-2 py-0.5 rounded-sm border border-brand/30 text-brand">{area.label}</span>)}
                {statusText(u) && <span className={`tls-type-label px-2 py-0.5 rounded-sm border ${u.is_banned ? "border-warn/40 text-warn" : "border-quiet/40 text-quiet"}`}>{statusText(u)}</span>}
              </div>
            )}
          </li>
        ))}
        {!list.length && <li className="py-10 text-center text-quiet tls-type-small">Keine Konten gefunden.</li>}
      </ul>

      {creating && <CreateUserModal onClose={() => setCreating(false)} onCreated={load} onSaved={() => { setCreating(false); load(); }} />}
      {editing && <UserSheet key={editing.id} target={editing} me={me} isSuperAdmin={isSuperAdmin} canClub={Boolean(can?.("club"))} onClose={closeSheet} onChanged={load} />}
    </AdminLayout>
  );
}

// Das Blatt eines Kontos: Konto, Rolle und Freigaben, Sperren, Mehr. Ändern nur mit „Speichern“ und Rückfrage.
function UserSheet({ target, me, isSuperAdmin, canClub, onClose, onChanged }) {
  const confirm = useConfirm();
  const name = displayName(target);
  // Profil zurücksetzen (#2112): Vereinsverwaltung, fremde Konten; Superadmin-Konten nur durch den Superadmin.
  const canResetProfile = canClub && target.id !== me?.id && (target.role !== "superadmin" || isSuperAdmin);
  // Die eigene Rolle ändert niemand selbst (#2125): so stuft sich der letzte Superadmin nicht aus Versehen herab.
  const canEditRights = isSuperAdmin && target.id !== me?.id;
  const [role, setRole] = useState(target.role || "player");
  const [grants, setGrants] = useState(() => (Array.isArray(target.areas) ? target.areas.filter((area) => GRANTABLE_AREAS.includes(area)) : []));
  const [saving, setSaving] = useState(false);
  const [banOpen, setBanOpen] = useState(false);
  const [deleteName, setDeleteName] = useState("");
  const [moreOpen, setMoreOpen] = useState(false);
  const change = rightsChange({ name, fromRole: target.role || "player", toRole: role, fromGrants: target.areas || [], toGrants: grants });
  const ban = banState({ target, me, isSuperAdmin });
  // E-Mail von Hand bestätigen (#2880): Vereinsverwaltung, nie das eigene Konto; Konten mit Adminbereich nur der Superadmin.
  const canConfirmEmail = canClub && target.email_verified === false && !target.is_banned && target.is_active !== false
    && target.id !== me?.id && (!target.ban_protected || isSuperAdmin);
  const invitation = invitationText(target.membership_invitation, day);

  const toggleGrant = (area) => setGrants((current) => (current.includes(area) ? current.filter((a) => a !== area) : [...current, area]));

  const save = async (event) => {
    event.preventDefault();
    if (!canEditRights) return;
    if (!change.changed) {
      toast.info("Keine Änderung zum Speichern.");
      return;
    }
    const approved = await confirm({
      title: `Rechte von ${name} ändern?`,
      description: change.sentence,
      confirmLabel: "Speichern",
      tone: change.risky ? "danger" : "info",
    });
    if (!approved) return;
    setSaving(true);
    try {
      if (change.grantsChanged) await api.put(`/users/${target.id}/areas`, { areas: grants });
      if (change.roleChanged) await api.post(`/users/${target.id}/role`, { role });
      toast.success(`Rechte von ${name} gespeichert.`);
      await onChanged();
    } catch (error) {
      toast.error(formatRequestError(error, "Die Rechte konnten nicht gespeichert werden."));
    } finally {
      setSaving(false);
    }
  };

  const unban = async () => {
    if (!await confirm({ title: `${name} entsperren?`, description: `${name} kann sich danach wieder anmelden.`, confirmLabel: "Entsperren", tone: "info" })) return;
    try {
      await api.post(`/users/${target.id}/unban`);
      toast.success(`${name} ist entsperrt.`);
      await onChanged();
    } catch (error) {
      toast.error(formatRequestError(error, "Entsperren hat nicht geklappt."));
    }
  };

  const resendAccess = async () => {
    if (!await confirm({ title: "Zugangs-Mail erneut senden?", description: `${name} bekommt eine neue Mail mit einem Link, um das Passwort zu setzen. Der alte Link bleibt bis zu seinem Ablauf gültig.`, confirmLabel: "Senden", tone: "info" })) return;
    try {
      const { data } = await api.post(`/users/${target.id}/invite`);
      const copied = data?.invite_url && navigator.clipboard ? await navigator.clipboard.writeText(data.invite_url).then(() => true, () => false) : false;
      toast.success(copied ? "Zugangs-Mail gesendet und Link kopiert." : "Zugangs-Mail gesendet.");
      await onChanged();
    } catch (error) {
      toast.error(formatRequestError(error, "Die Zugangs-Mail konnte nicht gesendet werden."));
    }
  };

  const removeAccount = async () => {
    if (deleteName.trim() !== name) return;
    try {
      await api.delete(`/users/${target.id}`);
      toast.success(`${name} ist gelöscht (anonymisiert).`);
      onClose();
      await onChanged();
    } catch (error) {
      toast.error(formatRequestError(error, "Löschen hat nicht geklappt."));
    }
  };

  return (
    <>
      <AdminSheet
        title={name}
        eyebrow="Konto"
        onClose={onClose}
        onSubmit={canEditRights ? save : undefined}
        saving={saving}
        submitLabel="Speichern"
        submitTestId="user-sheet-save"
        cancelLabel={canEditRights ? "Abbrechen" : "Schließen"}
        testId="user-sheet"
      >
        <section className="space-y-2" data-testid="user-sheet-account">
          <div className="tls-type-label text-white/60">Konto</div>
          <dl className="grid grid-cols-[8rem_minmax(0,1fr)] gap-x-3 gap-y-1.5 tls-type-small">
            <dt className="text-white/45">Benutzername</dt><dd className="min-w-0 wrap-break-word">@{target.username}</dd>
            <dt className="text-white/45">E-Mail</dt><dd className="min-w-0 wrap-break-word">{target.email || "–"}</dd>
            <dt className="text-white/45">Konto-Art</dt><dd>{accountKind(target)}</dd>
            {target.created_at && <><dt className="text-white/45">Angelegt</dt><dd>{day(target.created_at)}</dd></>}
            <dt className="text-white/45">Stand</dt><dd>{target.is_banned ? "gesperrt" : target.password_setup_required ? "Zugangs-Mail offen – Passwort noch nicht gesetzt" : "aktiv"}</dd>
          </dl>
          {target.email_verified_manually && (
            <p className="tls-type-small text-white/60" data-testid="user-sheet-email-manual">E-Mail von Hand bestätigt{target.email_verified_at ? ` am ${day(target.email_verified_at)}` : ""}. Wer und warum, steht im Protokoll.</p>
          )}
          {canConfirmEmail && <ConfirmEmailSection target={target} name={name} onChanged={onChanged} />}
          {invitation ? (
            <p className="tls-type-small text-white/60" data-testid="user-sheet-invitation">{invitation} <Link to="/admin/membership-applications" className="text-brand hover:underline">Bewerbungen</Link></p>
          ) : !target.is_club_member ? (
            <p className="tls-type-small text-white/45" data-testid="user-sheet-invitation">Zum Mitgliedsantrag einladen: auf <Link to="/admin/membership-applications" className="text-brand hover:underline">Bewerbungen</Link>.</p>
          ) : null}
        </section>

        <section className="space-y-3 border-t border-white/10 pt-4" data-testid="user-sheet-rights">
          <div className="tls-type-label text-white/60">Rolle und Freigaben</div>
          {canEditRights ? (
            <>
              <SelectField label="Rolle" value={role} onChange={setRole} options={ROLE_OPTIONS.map((r) => [r, roleLabel(r)])} testId="user-sheet-role" />
              <div>
                <div className="tls-type-label text-white/60 mb-1.5">Freigaben</div>
                <div className="grid sm:grid-cols-2 gap-2">
                  {GRANTABLE_AREAS.map((area) => {
                    const fromRole = (ROLE_AREAS[role] || []).includes(area);
                    return (
                      <label key={area} className={`flex items-start gap-2 tls-type-small border border-white/10 rounded-sm px-3 py-2 ${fromRole ? "opacity-60" : ""}`} title={AREA_HINTS[area]}>
                        <input type="checkbox" className="mt-0.5 accent-brand" checked={fromRole || grants.includes(area)} disabled={fromRole} onChange={() => toggleGrant(area)} data-testid={`user-sheet-area-${area}`} />
                        <span><span className="font-semibold">{AREA_LABELS[area]}</span>{fromRole && <span className="block tls-type-small text-white/45">schon in der Rolle</span>}</span>
                      </label>
                    );
                  })}
                </div>
              </div>
              {change.changed ? <p className="tls-type-small text-warn" data-testid="user-sheet-pending">{change.sentence} Gespeichert wird erst mit „Speichern“.</p> : null}
            </>
          ) : (
            <>
              <dl className="grid grid-cols-[8rem_minmax(0,1fr)] gap-x-3 gap-y-1.5 tls-type-small" data-testid="user-sheet-rights-read">
                <dt className="text-white/45">Rolle</dt><dd>{roleLabel(target.role || "player")}</dd>
                <dt className="text-white/45">Bereiche</dt><dd>{areaBadges(target).map((area) => area.label).join(", ") || "keine"}</dd>
              </dl>
              {isSuperAdmin && <p className="tls-type-small text-white/50" data-testid="user-sheet-own-role">Deine eigene Rolle ändert eine andere Person mit Superadmin-Rolle.</p>}
            </>
          )}
        </section>

        {canClub && <RightsHistorySection target={target} />}

        {canResetProfile && <ProfileResetSection target={target} name={name} onChanged={onChanged} />}

        <section className="space-y-2 border-t border-white/10 pt-4" data-testid="user-sheet-ban">
          <div className="tls-type-label text-white/60">Sperren</div>
          {ban.canAct ? (
            target.is_banned ? (
              <button type="button" onClick={unban} data-testid="user-sheet-unban" className="tls-btn tls-btn--secondary px-4 py-2 rounded-sm tls-type-label">Entsperren</button>
            ) : (
              <div className="space-y-2">
                <p className="tls-type-small text-white/50">Gesperrt wird mit Grund. Die Person bekommt den Grund per Mail; er steht auch im Protokoll.</p>
                <button type="button" onClick={() => setBanOpen(true)} data-testid="user-sheet-ban-open" className="tls-btn tls-btn--danger px-4 py-2 rounded-sm tls-type-label">Sperren …</button>
              </div>
            )
          ) : (
            <p className="tls-type-body text-white/55" data-testid="user-sheet-ban-locked">{ban.text}</p>
          )}
        </section>

        {isSuperAdmin && (
          <section className="border-t border-white/10 pt-4" data-testid="user-sheet-more">
            <button type="button" onClick={() => setMoreOpen((open) => !open)} aria-expanded={moreOpen} data-testid="user-sheet-more-toggle" className="inline-flex items-center gap-2 tls-type-label text-white/60 hover:text-white">
              Mehr <ChevronDown className={`w-3.5 h-3.5 transition ${moreOpen ? "rotate-180" : ""}`} />
            </button>
            {moreOpen && (
              <div className="mt-3 space-y-4">
                <div className="space-y-1.5">
                  <button type="button" onClick={resendAccess} data-testid="user-sheet-resend-access" className="tls-btn tls-btn--secondary px-4 py-2 rounded-sm tls-type-label">Zugangs-Mail erneut senden</button>
                  <p className="tls-type-small text-white/45">Ein neuer Link, um das Passwort zu setzen – etwa wenn die erste Mail nicht ankam.</p>
                </div>
                {target.id !== me?.id && target.role !== "superadmin" && (
                  <div className="border border-live/30 rounded-sm p-3 space-y-2" data-testid="user-sheet-delete-box">
                    <div className="tls-type-small font-bold text-live">Konto löschen</div>
                    <p className="tls-type-small text-white/55">Anmeldung und persönliche Daten werden entfernt; Ergebnisse bleiben ohne Namen erhalten. Zum Bestätigen den Namen eintippen: <strong className="text-white">{name}</strong></p>
                    <input value={deleteName} onChange={(event) => setDeleteName(event.target.value)} aria-label="Namen zum Löschen eintippen" data-testid="user-sheet-delete-name" className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm" />
                    <button type="button" disabled={deleteName.trim() !== name} onClick={removeAccount} data-testid="user-sheet-delete" className="tls-btn tls-btn--danger px-4 py-2 rounded-sm tls-type-label disabled:opacity-40">Endgültig löschen</button>
                  </div>
                )}
              </div>
            )}
          </section>
        )}
      </AdminSheet>
      {banOpen && <BanDialog target={target} onCancel={() => setBanOpen(false)} onBanned={async () => { setBanOpen(false); await onChanged(); }} />}
    </>
  );
}

// E-Mail von Hand bestätigen (#2880): wenn die Bestätigungsmail nicht ankommt. Immer mit Grund fürs Protokoll.
function ConfirmEmailSection({ target, name, onChanged }) {
  const confirm = useConfirm();
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const trimmed = reason.trim();
  const ready = trimmed.length >= BAN_REASON_MIN;

  const submit = async () => {
    if (!ready || saving) return;
    if (!await confirm({
      title: `E-Mail von ${name} als bestätigt markieren?`,
      description: `${name} kann sich danach mit ${target.email} anmelden. Mach das nur, wenn du sicher bist, dass die Adresse dieser Person gehört.`,
      confirmLabel: "Als bestätigt markieren",
      tone: "danger",
    })) return;
    setSaving(true);
    try {
      await api.post(`/users/${target.id}/confirm-email`, { reason: trimmed });
      toast.success(`Die E-Mail-Adresse von ${name} ist bestätigt.`);
      await onChanged();
    } catch (error) {
      toast.error(formatRequestError(error, "Die E-Mail-Adresse konnte nicht bestätigt werden."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-2 border border-warn/40 rounded-sm p-3" data-testid="user-sheet-confirm-email">
      <p className="tls-type-small text-white/60">Die E-Mail-Adresse ist noch nicht bestätigt. Kommt die Bestätigungsmail nicht an, kannst du das hier übernehmen.</p>
      <label htmlFor="confirm-email-reason" className="block tls-type-label text-white/60">Grund (Pflicht)</label>
      <textarea
        id="confirm-email-reason"
        value={reason}
        onChange={(event) => setReason(event.target.value)}
        maxLength={500}
        placeholder={`Warum, und wie wurde die Person erkannt? Mindestens ${BAN_REASON_MIN} Zeichen.`}
        data-testid="user-sheet-confirm-email-reason"
        className="input min-h-20 resize-y"
      />
      <button type="button" onClick={submit} disabled={!ready || saving} data-testid="user-sheet-confirm-email-submit" className="tls-btn tls-btn--secondary px-4 py-2 rounded-sm tls-type-label disabled:opacity-40">
        {saving ? "Speichere …" : "E-Mail als bestätigt markieren"}
      </button>
    </div>
  );
}

// Rechte-Verlauf (#2125): Rollen, Freigaben und Vorstandsposten dieser Person - lädt erst beim Aufklappen.
function RightsHistorySection({ target }) {
  const [open, setOpen] = useState(false);
  const [state, setState] = useState({ status: "idle", items: [] });

  const toggle = async () => {
    const next = !open;
    setOpen(next);
    if (!next || state.status === "ready") return;
    setState({ status: "loading", items: [] });
    try {
      const { data } = await api.get(`/users/${target.id}/rights-history`);
      setState({ status: "ready", items: Array.isArray(data?.items) ? data.items : [] });
    } catch {
      setState({ status: "error", items: [] });
    }
  };

  return (
    <section className="border-t border-white/10 pt-4" data-testid="user-sheet-history">
      <button type="button" onClick={toggle} aria-expanded={open} data-testid="user-sheet-history-toggle" className="inline-flex items-center gap-2 tls-type-label text-white/60 hover:text-white">
        Rechte-Verlauf <ChevronDown className={`w-3.5 h-3.5 transition ${open ? "rotate-180" : ""}`} />
      </button>
      {open && state.status === "loading" && <p className="mt-2 tls-type-small text-white/45">Lade Verlauf …</p>}
      {open && state.status === "error" && <p className="mt-2 tls-type-small text-warn" data-testid="user-sheet-history-error">Der Verlauf lässt sich gerade nicht laden.</p>}
      {open && state.status === "ready" && (
        state.items.length ? (
          <ul className="mt-3 space-y-2" data-testid="user-sheet-history-list">
            {state.items.map((row) => (
              <li key={row.id} className="border-l-2 border-brand/40 pl-3 tls-type-small">
                <div className="wrap-break-word">{rightsHistoryLine(row)}</div>
                <div className="tls-type-small text-white/45">{day(row.at)}{row.actor ? ` · von ${row.actor}` : ""}</div>
              </li>
            ))}
          </ul>
        ) : <p className="mt-2 tls-type-small text-white/45" data-testid="user-sheet-history-empty">Noch keine Änderungen an den Rechten.</p>
      )}
    </section>
  );
}

// Profil zurücksetzen (#2112, Regeln #2118): nur Anzeigename, Bio, Profilbild und Banner - etwa ein anstößiger Name.
// Immer mit Grund; er steht im Protokoll, und die Person bekommt eine Benachrichtigung mit Feldern und Grund.
const PROFILE_RESET_FIELDS = [
  ["display_name", "Anzeigename", "Danach steht der Benutzername da."],
  ["bio", "Bio", ""],
  ["avatar_url", "Profilbild", ""],
  ["banner_url", "Banner", ""],
];

function ProfileResetSection({ target, name, onChanged }) {
  const confirm = useConfirm();
  const [fields, setFields] = useState([]);
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const trimmed = reason.trim();
  const ready = fields.length > 0 && trimmed.length >= BAN_REASON_MIN;
  const toggle = (field) => setFields((current) => (current.includes(field) ? current.filter((f) => f !== field) : [...current, field]));

  const reset = async () => {
    if (!ready || saving) return;
    const labels = PROFILE_RESET_FIELDS.filter(([key]) => fields.includes(key)).map(([, label]) => label).join(", ");
    if (!await confirm({
      title: `Profil von ${name} zurücksetzen?`,
      description: `Zurückgesetzt wird: ${labels}. ${name} bekommt eine Benachrichtigung mit dem Grund; er steht auch im Protokoll.`,
      confirmLabel: "Zurücksetzen",
      tone: "danger",
    })) return;
    setSaving(true);
    try {
      await api.patch(`/users/${target.id}`, { reset: fields, reason: trimmed });
      toast.success(`Profil von ${name} zurückgesetzt.`);
      setFields([]);
      setReason("");
      await onChanged();
    } catch (error) {
      toast.error(formatRequestError(error, "Das Profil konnte nicht zurückgesetzt werden."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="space-y-2 border-t border-white/10 pt-4" data-testid="user-sheet-profile-reset">
      <div className="tls-type-label text-white/60">Profil zurücksetzen</div>
      <p className="tls-type-small text-white/50">Für unpassende Angaben. Die Person kann danach selbst neue eintragen.</p>
      <div className="grid sm:grid-cols-2 gap-2">
        {PROFILE_RESET_FIELDS.map(([key, label, hint]) => (
          <label key={key} className="flex items-start gap-2 tls-type-small border border-white/10 rounded-sm px-3 py-2">
            <input type="checkbox" className="mt-0.5 accent-brand" checked={fields.includes(key)} onChange={() => toggle(key)} data-testid={`user-sheet-reset-${key}`} />
            <span><span className="font-semibold">{label}</span>{hint && <span className="block tls-type-small text-white/45">{hint}</span>}</span>
          </label>
        ))}
      </div>
      <label htmlFor="profile-reset-reason" className="block tls-type-label text-white/60">Grund (Pflicht)</label>
      <textarea
        id="profile-reset-reason"
        value={reason}
        onChange={(event) => setReason(event.target.value)}
        maxLength={500}
        placeholder={`Warum? Mindestens ${BAN_REASON_MIN} Zeichen - die Person liest ihn.`}
        data-testid="user-sheet-reset-reason"
        className="input min-h-20 resize-y"
      />
      <button type="button" onClick={reset} disabled={!ready || saving} data-testid="user-sheet-reset" className="tls-btn tls-btn--danger px-4 py-2 rounded-sm tls-type-label disabled:opacity-40">
        {saving ? "Setze zurück …" : "Zurücksetzen …"}
      </button>
    </section>
  );
}

// Sperren im Fenster: nennt die Person, verlangt einen Grund und bestätigt erst mit dem Knopf.
function BanDialog({ target, onCancel, onBanned }) {
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const dialogRef = useModalBehavior(true, onCancel);
  const name = target.display_name || target.username;
  const trimmed = reason.trim();
  const missing = Math.max(0, BAN_REASON_MIN - trimmed.length);

  const submit = async (event) => {
    event.preventDefault();
    if (missing || saving) return;
    setSaving(true);
    try {
      await api.post(`/users/${target.id}/ban`, { reason: trimmed });
      toast.success(`${name} ist gesperrt.`);
      onBanned();
    } catch (e) {
      toast.error(formatRequestError(e, "Sperren hat nicht geklappt."));
      setSaving(false);
    }
  };

  return (
    <div
      role="presentation"
      className="fixed inset-0 z-110 bg-black/75 backdrop-blur-xs p-4 flex items-center justify-center"
      onMouseDown={(event) => { if (event.target === event.currentTarget) onCancel(); }}
    >
      <form ref={dialogRef} tabIndex={-1} onSubmit={submit} role="dialog" aria-modal="true" aria-labelledby="ban-dialog-title" data-testid="ban-dialog" className="w-full max-w-md bg-[#121212] border border-white/10 rounded-sm shadow-2xl focus:outline-hidden">
        <div className="flex items-start gap-3 p-5 border-b border-white/10">
          <div className="w-10 h-10 rounded-sm border border-warn/45 text-warn bg-warn/10 flex items-center justify-center shrink-0">
            <AlertTriangle className="w-5 h-5" />
          </div>
          <div className="min-w-0 flex-1">
            <h2 id="ban-dialog-title" className="tls-type-section wrap-break-word">{name} sperren?</h2>
            <p className="mt-1 tls-type-body text-white/60 leading-relaxed">{name} (@{target.username}) kann sich danach nicht mehr anmelden und bekommt eine Mail mit dem Grund. Der Grund steht auch im Protokoll.</p>
            <label htmlFor="ban-reason" className="mt-4 block tls-type-label text-white/60">Grund (Pflicht)</label>
            <textarea
              id="ban-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder={`Warum wird das Konto gesperrt? Mindestens ${BAN_REASON_MIN} Zeichen.`}
              maxLength={500}
              data-testid="ban-dialog-reason"
              className="mt-1 input min-h-24 resize-y"
            />
            {trimmed && missing ? <p className="mt-1 tls-type-small text-warn" data-testid="ban-dialog-hint">Noch {missing} Zeichen.</p> : null}
          </div>
          <button type="button" onClick={onCancel} className="p-1 text-white/45 hover:text-white" aria-label="Schließen">
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="p-5 flex flex-col-reverse sm:flex-row gap-2 sm:justify-end">
          <button type="button" onClick={onCancel} data-testid="ban-dialog-cancel" className="tls-btn tls-btn--quiet px-4 py-2 rounded-sm tls-type-label">
            Abbrechen
          </button>
          <button type="submit" disabled={Boolean(missing) || saving} data-testid="ban-dialog-confirm" className="tls-btn tls-btn--danger px-4 py-2 rounded-sm tls-type-label disabled:opacity-50 disabled:cursor-not-allowed">
            {saving ? "Sperre …" : "Sperren"}
          </button>
        </div>
      </form>
    </div>
  );
}

function CreateUserModal({ onClose, onSaved, onCreated }) {
  const [form, setForm] = useState({ username: "", display_name: "", email: "", gender: "", role: "player", is_active: true, privacy_public_profile: false, send_invite: true });
  const [saving, setSaving] = useState(false);
  const [inviteUrl, setInviteUrl] = useState("");
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  const submit = async (e) => {
    e.preventDefault();
    const problem = usernameProblem(form.username);
    if (problem) {
      toast.error(problem);
      return;
    }
    setSaving(true);
    try {
      const { data } = await api.post("/users", { ...form, gender: form.gender || null });
      Promise.resolve(onCreated?.()).catch(() => null); // Bewusst still: die Liste dahinter lädt beim Schließen neu.
      if (data.invite_url) {
        setInviteUrl(data.invite_url);
        const copied = navigator.clipboard ? await navigator.clipboard.writeText(data.invite_url).then(() => true, () => false) : false;
        toast.success(copied ? "Benutzer angelegt, Zugangs-Mail gesendet und Link kopiert." : "Benutzer angelegt und Zugangs-Mail gesendet.");
      } else {
        toast.success("Benutzer angelegt.");
        onSaved();
      }
    } catch (err) {
      toast.error(formatRequestError(err, "Benutzer konnte nicht angelegt werden.", { name: form.username }));
    }
    setSaving(false);
  };

  // Seitenblatt statt Fenster (#435). Nach dem Anlegen zeigt das Blatt den Link und hat nur noch „Schließen“.
  return (
    <AdminSheet
      title="Benutzer anlegen"
      eyebrow="Alle Benutzer"
      onClose={inviteUrl ? onSaved : onClose}
      cancelLabel={inviteUrl ? "Schließen" : "Abbrechen"}
      onSubmit={inviteUrl ? undefined : submit}
      saving={saving}
      submitLabel="Anlegen & Zugangs-Mail senden"
      submitTestId="create-user-submit"
      testId="create-user-sheet"
    >
      <TextField label="Benutzername" value={form.username} onChange={(v) => set("username", v)} required hint={USERNAME_RULE_HINT} testId="create-user-username" />
      <TextField label="Anzeigename" value={form.display_name} onChange={(v) => set("display_name", v)} testId="create-user-display" />
      <TextField label="E-Mail" type="email" value={form.email} onChange={(v) => set("email", v)} required testId="create-user-email" />
      <SelectField label="Geschlecht" value={form.gender || ""} onChange={(v) => set("gender", v)} options={[["", "Keine Angabe"], ["male", "Männlich"], ["female", "Weiblich"], ["diverse", "Divers"]]} testId="create-user-gender" />
      <div className="border border-brand/25 bg-brand/5 p-3 rounded-sm tls-type-small text-white/70">
        Die Person bekommt per E-Mail einen einmaligen Link und setzt ihr Passwort selbst.
      </div>
      <SelectField label="Rolle" value={form.role} onChange={(v) => set("role", v)} options={ROLE_OPTIONS.map((r) => [r, roleLabel(r)])} testId="create-user-role" />
      <CheckField label="Aktiv" checked={form.is_active} onChange={(v) => set("is_active", v)} testId="create-user-active" />
      <CheckField label="Öffentliches Profil" checked={form.privacy_public_profile} onChange={(v) => set("privacy_public_profile", v)} testId="create-user-public" />
      {inviteUrl && (
        <div className="border border-brand/30 bg-brand/10 p-3 rounded-sm" data-testid="create-user-invite">
          <div className="tls-type-label text-brand">Link zum Passwort-Setzen</div>
          <div className="mt-1 tls-type-small break-all text-white/80">{inviteUrl}</div>
        </div>
      )}
    </AdminSheet>
  );
}
