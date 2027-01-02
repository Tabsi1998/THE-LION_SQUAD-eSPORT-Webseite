import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Crown, Edit3, Eye, Plus, Search, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { FormGrid, FormSection } from "@/components/tls/AdminForm";
import { CheckField, FieldLabel, SelectField, TextField } from "@/components/tls/FormFields";
import { AccountBox } from "./members/AccountBox";
import { ImageUpload } from "@/components/tls/ImageUpload";
import { MarkdownEditor } from "@/components/tls/MarkdownEditor";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { api, formatRequestError, resolveMediaUrl, suggestSlug } from "@/lib/api";
import { buildDirtyPayload, hasPayloadChanges } from "@/lib/dirtyPayload";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { GermanDateField } from "@/components/tls/GermanDateField";
import { SkeletonList } from "@/components/tls/Skeleton";
import { formatWhen } from "@/lib/datetime";

import { ROLE_COLORS } from "@/lib/categoryColors";

// Warum ein Profil offline ist (#410, #1536) - die Gründe setzt der Abgleich mit der Mitgliederverwaltung oder der Vorstand.
const OFFLINE_REASONS = {
  consent_withdrawn: "Einwilligung widerrufen – offline, zählt anonym",
  no_consent: "Keine Einwilligung – offline, zählt anonym",
  membership_ended: "Mitgliedschaft beendet – offline",
  member_gone: "In der Mitgliederverwaltung gelöscht – offline",
};

const emptyForm = {
  display_name: "",
  gamertag: "",
  real_name: "",
  slug: "",
  role_title: "",
  photo_url: "",
  cover_url: "",
  bio: "",
  birth_date: "",
  gender: "",
  user_id: "",
  games: "",
  platforms: "",
  order_index: 0,
  is_active: true,
  directory_blocked: false,
  creator: false,
};

function listToText(values) {
  return (values || []).join(", ");
}

function textToList(value) {
  return String(value || "")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function toForm(profile) {
  if (!profile) return emptyForm;
  return {
    display_name: profile.display_name || "",
    gamertag: profile.gamertag || "",
    real_name: profile.real_name || "",
    slug: profile.slug || "",
    role_title: profile.editorial_role_title || "",
    photo_url: profile.photo_url || "",
    cover_url: profile.cover_url || "",
    bio: profile.bio || "",
    birth_date: profile.birth_date || "",
    gender: profile.gender || "",
    user_id: profile.user_id || "",
    games: listToText(profile.games),
    platforms: listToText(profile.platforms),
    order_index: profile.order_index || 0,
    is_active: profile.is_active !== false,
    directory_blocked: !!profile.directory_blocked,
    creator: !!profile.creator,
  };
}

export function ClubMemberProfilesAdminContent() {
  const [profiles, setProfiles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [editing, setEditing] = useState(null);
  const confirm = useConfirm();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get("/membership/profiles/admin/all");
      setProfiles(data || []);
    } catch (e) {
      toast.error(formatRequestError(e, "Mitgliederprofile konnten nicht geladen werden."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);
  useApiInvalidation(load, ["membership", "media", "uploads", "users", "board"]);

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    if (!needle) return profiles;
    return profiles.filter((p) => [p.display_name, p.gamertag, p.real_name, p.role_title, p.board_title, p.slug, p.linked_account?.username, ...(p.games || []), ...(p.platforms || [])].join(" ").toLowerCase().includes(needle));
  }, [profiles, q]);

  const remove = async (profile) => {
    if (!await confirm({ title: "Mitgliederprofil löschen?", description: `"${profile.display_name}" wird von der öffentlichen Vereinsmitgliederseite entfernt.`, confirmLabel: "Löschen" })) return;
    try {
      await api.delete(`/membership/profiles/admin/${profile.id}`);
      toast.success("Mitgliederprofil gelöscht.");
      load();
    } catch (e) {
      toast.error(formatRequestError(e, "Mitgliederprofil konnte nicht gelöscht werden."));
    }
  };

  return (
    <>
      <div className="flex items-end justify-between flex-wrap gap-4 mb-6">
        <div>
          {/* Reiter unter Mitglieder (#1365): die Seite trägt schon die Überschrift „Mitglieder“ - hier eine Stufe darunter. */}
          <h2 className="tls-type-section">Öffentliche Profile</h2>
          <p className="tls-type-body text-white/60 mt-1 max-w-3xl">
            Redaktionelle Mitgliederübersicht mit festen Profilen, großen Bildern, Bio, Games und Plattformen. Funktionen wie Obmann/Kassier kommen automatisch aus dem Vorstand.
            Ein Profil ist kein Konto und keine Mitgliedschaft: „Profil erstellen“ legt nur das Vereinsprofil an – das Website-Konto verknüpfst du im Profil unter „Konto“ (optional).
          </p>
        </div>
        <button onClick={() => setEditing({ profile: null, form: toForm(null) })} className="inline-flex items-center gap-2 px-4 py-2 bg-honor text-black rounded-sm tls-type-label hover:bg-[#e8c200]">
          <Plus className="w-4 h-4" /> Profil erstellen
        </button>
      </div>

      <div className="flex items-center gap-2 max-w-md mb-5">
        <Search className="w-4 h-4 text-quiet" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, Funktion, Game suchen…" className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm" />
      </div>

      {loading ? (
        <SkeletonList rows={5} label="Lade Mitgliederprofile" />
      ) : filtered.length === 0 ? (
        <div className="border border-dashed border-white/15 bg-[#121212] rounded-sm p-12 text-center text-white/45">
          Noch keine redaktionellen Vereinsmitglieder angelegt.
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
          {filtered.map((profile) => (
            <article key={profile.id} className={`border rounded-sm bg-[#121212] overflow-hidden ${profile.is_active ? "border-white/10" : "border-white/10 opacity-55"}`}>
              <div className="aspect-[16/9] bg-[#0A0A0A]">
                {profile.photo_url ? (
                  <img src={resolveMediaUrl(profile.photo_url)} alt="" className="w-full h-full object-cover" />
                ) : (
                  <div className="w-full h-full flex items-center justify-center text-quiet"><Crown className="w-10 h-10" /></div>
                )}
              </div>
              <div className="p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h2 className="tls-type-section truncate">{profile.gamertag || profile.display_name}</h2>
                    {profile.real_name && <p className="tls-type-small text-quiet truncate">{profile.real_name}</p>}
                    <p className="tls-type-label text-honor">{profile.board_title || profile.role_title || "Mitglied"}</p>
                    {profile.board_title && profile.role_title && profile.board_title !== profile.role_title && (
                      <p className="tls-type-label text-quiet">Profil: {profile.role_title}</p>
                    )}
                    {profile.linked_account && (
                      <p className="tls-type-small text-quiet truncate">@{profile.linked_account.username}</p>
                    )}
                    {/* Verzeichnis per Opt-in (#410): vom Mitglied selbst angelegt, ggf. gesperrt */}
                    {profile.source === "member" && <p className="mt-1 tls-type-label text-brand" data-testid={`club-member-self-${profile.id}`}>vom Mitglied eingetragen</p>}
                    {/* Mitgliederverzeichnis aus der Einwilligung (#410 Nachtrag): vom Abgleich angelegt, Widerruf nimmt offline */}
                    {profile.source === "dolibarr" && <p className="mt-1 tls-type-label text-brand" data-testid={`club-member-dolibarr-${profile.id}`}>aus der Dolibarr-Einwilligung{profile.consent?.moment ? ` (${formatWhen(profile.consent.moment, { time: false })})` : ""}</p>}
                    {/* Mitgliedsnummer aus Dolibarr (#504): darüber findet der Abgleich die Karte wieder - ohne Konto heißt: Konto noch nicht verknüpft */}
                    {profile.dolibarr_member_id && <p className="tls-type-small text-quiet" data-testid={`club-member-number-${profile.id}`}>Mitglied Nr. {profile.dolibarr_member_id}{!profile.user_id ? " · ohne Konto" : ""}</p>}
                    {OFFLINE_REASONS[profile.deactivated_reason] && <p className="tls-type-small font-bold text-warn" data-testid={`club-member-offline-${profile.id}`}>{OFFLINE_REASONS[profile.deactivated_reason]}</p>}
                    {profile.directory_blocked && <p className="tls-type-label text-warn" data-testid={`club-member-blocked-${profile.id}`}>gesperrt</p>}
                  </div>
                  <span className="tls-type-small text-quiet font-mono">#{profile.order_index || 0}</span>
                </div>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {(profile.games || []).slice(0, 4).map((game) => <span key={game} className="px-2 py-1 bg-white/5 border border-white/10 rounded-sm tls-type-small text-white/60">{game}</span>)}
                </div>
                <div className="mt-4 flex gap-2">
                  <Link to={`/members/${profile.slug}`} target="_blank" className="px-3 py-2 border border-white/10 text-white/65 rounded-sm tls-type-label inline-flex items-center gap-2 hover:text-white">
                    <Eye className="w-3.5 h-3.5" /> Öffnen
                  </Link>
                  <button onClick={() => setEditing({ profile, form: toForm(profile) })} className="px-3 py-2 border border-brand/40 text-brand rounded-sm tls-type-label inline-flex items-center gap-2 hover:bg-brand/10">
                    <Edit3 className="w-3.5 h-3.5" /> Bearbeiten
                  </button>
                  <button onClick={() => remove(profile)} className="ml-auto px-3 py-2 border border-live/35 text-live rounded-sm tls-type-label hover:bg-live/10">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}

      {editing && (
        <ProfileModal
          entry={editing}
          profiles={profiles}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); load(); }}
        />
      )}
    </>
  );
}

function ProfileModal({ entry, profiles = [], onClose, onSaved }) {
  const [form, setForm] = useState(entry.form);
  const [saving, setSaving] = useState(false);
  const isEdit = !!entry.profile;
  const set = (key, value) => setForm((cur) => ({ ...cur, [key]: value }));

  const payload = (source = form) => ({
    display_name: source.display_name,
    gamertag: source.gamertag || null,
    real_name: source.real_name || source.display_name || null,
    slug: source.slug || suggestSlug(source.gamertag || source.display_name).replace(/-\d{4}$/, ""),
    role_title: source.role_title || null,
    photo_url: source.photo_url || null,
    cover_url: source.cover_url || null,
    bio: source.bio || "",
    birth_date: source.birth_date || null,
    gender: source.gender || null,
    user_id: source.user_id || null,
    games: textToList(source.games),
    platforms: textToList(source.platforms),
    order_index: Number(source.order_index) || 0,
    is_active: !!source.is_active,
    directory_blocked: !!source.directory_blocked,
    creator: !!source.creator,
  });

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const currentPayload = payload();
      if (isEdit) {
        const patch = buildDirtyPayload(currentPayload, payload(entry.form));
        if (!hasPayloadChanges(patch)) {
          toast.info("Keine Änderungen zum Speichern.");
          return;
        }
        await api.patch(`/membership/profiles/admin/${entry.profile.id}`, patch);
      } else {
        await api.post("/membership/profiles/admin", currentPayload);
      }
      toast.success(isEdit ? "Mitgliederprofil gespeichert." : "Mitgliederprofil erstellt.");
      onSaved();
    } catch (e) {
      toast.error(formatRequestError(e, "Mitgliederprofil konnte nicht gespeichert werden."));
    } finally {
      setSaving(false);
    }
  };

  // Seitenblatt statt 1152-px-Fenster (#435): Person, Biografie, Bilder und Anzeige als Abschnitte.
  return (
    <AdminSheet title={isEdit ? "Profil bearbeiten" : "Profil erstellen"} eyebrow="Öffentliche Profile" accent={ROLE_COLORS.honor} size="xl" onClose={onClose} onSubmit={submit} saving={saving} submitTestId="club-member-save" testId="club-member-sheet">
      <FormSection title="Person" accent={ROLE_COLORS.honor}>
        <FormGrid>
          <TextField label="Gamertag" value={form.gamertag} onChange={(v) => set("gamertag", v)} placeholder="z.B. Tabsi98" testId="club-member-gamertag" />
          <TextField label="Vor- und Nachname" required value={form.display_name} onChange={(v) => set("display_name", v)} placeholder="z.B. Fabian Tabelander" testId="club-member-display-name" />
          <TextField label="Öffentlicher Realname" value={form.real_name} onChange={(v) => set("real_name", v)} placeholder="leer = Vor- und Nachname" />
          <TextField label="URL-Slug" value={form.slug} onChange={(v) => set("slug", v)} placeholder="wird aus Gamertag erstellt" className="font-mono" />
          <GermanDateField id="member-birth-date" label="Geburtsdatum" value={form.birth_date} onChange={(v) => set("birth_date", v)} testId="member-birth-date" />
          <SelectField label="Geschlecht" value={form.gender || ""} onChange={(v) => set("gender", v)} options={[["", "Keine Angabe"], ["male", "Männlich"], ["female", "Weiblich"], ["diverse", "Divers"]]} />
          <TextField label="Games" value={form.games} onChange={(v) => set("games", v)} placeholder="F1 25, Valorant, Rocket League" />
          <TextField label="Plattformen" value={form.platforms} onChange={(v) => set("platforms", v)} placeholder="PC, PS5, Xbox" />
        </FormGrid>
        <AccountBox form={form} set={set} profile={entry.profile} profiles={profiles} />
        {/* Streamer oder Creator des Vereins (#2338): mit per Anmeldung verknüpftem Twitch gibt es „Verifizierter Streamer“. */}
        <CheckField label="Streamer oder Creator des Vereins" checked={form.creator} onChange={(v) => set("creator", v)} accent="var(--tls-honor)" testId="club-member-creator" hint="Zusammen mit einem per Anmeldung verknüpften Twitch-Konto bekommt die Person den Erfolg „Verifizierter Streamer“. Wird im Protokoll vermerkt." />
        <div className="border border-honor/20 bg-honor/5 px-3 py-2 tls-type-small text-white/60 rounded-sm">
          Ohne Vorstandszuteilung ist die öffentliche Funktion automatisch <span className="text-white font-bold">Mitglied</span>. Obmann, Kassierin und Stellvertretungen steuerst du im Tab <span className="text-white font-bold">Vorstand</span>.
        </div>
        {/* Profil aus Dolibarr (#496): was dort gepflegt ist, setzt der Abgleich hier wieder - der Vorstand soll das sehen, bevor er tippt. */}
        {entry.profile?.dolibarr_profile_at && (
          <div className="border border-brand/30 bg-brand/5 px-3 py-2 tls-type-small text-white/60 rounded-sm" data-testid="club-member-dolibarr-hint">
            Die zugeordneten Felder des Website-Profils (Dolibarr → Verbindung → Feldzuordnung) und das Foto kommen aus Dolibarr (Mitgliedskarte → Verein → Website-Profil; Stand {formatWhen(entry.profile.dolibarr_profile_at)}).
            Was dort gepflegt ist, setzt der nächste Abgleich hier wieder; leere Felder in Dolibarr lassen deine Eingaben stehen. Vor- und Nachname sowie Realname bleiben deine Sache.
          </div>
        )}
        <FieldLabel label="Biografie">
          <MarkdownEditor value={form.bio} onChange={(v) => set("bio", v)} rows={8} testId="club-member-bio" />
        </FieldLabel>
      </FormSection>

      <FormSection title="Bilder und Anzeige" accent={ROLE_COLORS.honor}>
        <FormGrid>
          <ImageUpload value={form.photo_url} onChange={(v) => set("photo_url", v)} label="Profilbild" testId="club-member-photo" variant="wide" allowLibrary />
          <ImageUpload value={form.cover_url} onChange={(v) => set("cover_url", v)} label="Detail-Cover optional" testId="club-member-cover" variant="wide" allowLibrary />
        </FormGrid>
        {/* Vorstands-Porträts aus einem Guss (#1332): freigestellte Fotos bekommen den Vereins-Hintergrund dahinter. */}
        <p className="tls-type-small text-white/50" data-testid="club-member-photo-hint">Profilbild am schönsten freigestellt (ohne Hintergrund, als PNG) – der Verein legt seinen dahinter. Fotos mit Hintergrund zeigt die Vorstandsseite einheitlich in Vereinsfarben.</p>
        <FormGrid>
          <TextField label="Sortierung" type="number" value={form.order_index} onChange={(v) => set("order_index", v)} />
          <CheckField label="Öffentlich anzeigen" checked={form.is_active} onChange={(v) => set("is_active", v)} accent={ROLE_COLORS.honor} className="self-end pb-2" />
        </FormGrid>
        <p className="tls-type-small text-white/50" data-testid="club-member-consent-hint">Öffentlich mit Namen und Foto nur mit der Einwilligung des Mitglieds in der Mitgliederverwaltung – ohne sie zählt es im Verzeichnis anonym.</p>
        <CheckField label="Sperren" checked={form.directory_blocked} onChange={(v) => set("directory_blocked", v)} accent={ROLE_COLORS.warn} testId="club-member-blocked" hint="Der Eintrag geht offline und bleibt es, auch wenn das Mitglied einwilligt – bis die Sperre weg ist." />
      </FormSection>
    </AdminSheet>
  );
}
