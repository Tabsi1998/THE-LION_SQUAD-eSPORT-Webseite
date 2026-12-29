import { MessageSquare, ShieldCheck } from "lucide-react";
import { DIRECT_MESSAGE_PRIVACY } from "./constants";
import { Section } from "./fields";
import { AutosaveStatus, SwitchRow } from "./SwitchRow";
import { BlockierteBenutzer } from "../PrivacyAccountPage";
import { QUICK_VISIBILITY, VISIBILITY_LEVELS, fieldLevel, groupLevel, visibilityGroupsFor } from "./visibility";

// Was auch ohne öffentliches Profil zu sehen ist (#2700) - wörtlich so freigegeben, auch im Handbuch.
const PUBLIC_PROFILE_NOTE = "Dein Benutzername erscheint immer bei Turnieren, Teams, Chats und Ranglisten. Profilbild, Anzeigename und dein Profil sehen andere nur, wenn dein Profil öffentlich ist.";

// Privatsphäre in drei Karten (#257): öffentliches Profil, Direktnachrichten
// und die Sichtbarkeit der Felder in Gruppen mit Schnellwahl. Newsletter und
// Benachrichtigungen haben ihren eigenen Reiter. Alles hier speichert von
// selbst, deshalb gibt es keinen Speichern-Knopf mehr.
export function PrivacyTab({ form, set, setVisibility, setVisibilityGroup, autosave, disabled = [] }) {
  const visibility = form.profile_visibility || {};
  const groups = visibilityGroupsFor(disabled);
  const publicProfile = !!form.privacy_public_profile;
  return (
    <Section>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="tls-type-small text-white/60">Wer was von deinem Profil sieht.</p>
        <AutosaveStatus status={autosave.status} message={autosave.message} onRetry={autosave.retry} />
      </div>

      {/* Benutzername immer sichtbar (#2700, Text von Fabian freigegeben am 01.12.) - steht immer da, auch bei öffentlichem Profil. */}
      <SwitchRow
        label="Öffentliches Profil"
        description="Wenn aktiv, sind Avatar, Bio, Achievements, Stats und die freigegebenen Felder für andere sichtbar. Wenn aus, sieht niemand dein Profil."
        hint={PUBLIC_PROFILE_NOTE}
        checked={publicProfile}
        onCheckedChange={(checked) => set("privacy_public_profile", checked)}
        testId="profile-privacy"
      />

      <SwitchRow
        label="Erfolge öffentlich"
        description="Wenn aktiv, zeigt dein Profil die angehefteten und erreichten Erfolge, und du stehst in den Ranglisten, im Erfolg der Woche und im Laufband. Die Verein-Kategorie sehen dabei nur Mitglieder. Wenn aus, sieht niemand deine Erfolge."
        hint={publicProfile ? null : "Wirkt erst, sobald das Profil öffentlich ist."}
        checked={form.privacy_achievements_public !== false}
        onCheckedChange={(checked) => set("privacy_achievements_public", checked)}
        testId="profile-privacy-achievements"
      />

      {/* Vereinsinterne Erfolge (#2516): bei den Erfolgen eingeordnet - Gäste sehen Internes nie, auch nicht hiermit. */}
      <SwitchRow
        label="Vereinsinterne Erfolge zeigen"
        description="Mitglieder sehen auch deine vereinsinternen Turniere, Zeiten, Trophäen und Liga-Seasons. Öffentlich sind sie nie zu sehen."
        hint={publicProfile ? null : "Wirkt erst, sobald das Profil öffentlich ist."}
        checked={form.privacy_members_see_internal !== false}
        onCheckedChange={(checked) => set("privacy_members_see_internal", checked)}
        testId="profile-privacy-internal"
      />

      {/* Aufstiegs-Meldung (#2238): der Bot nennt die Person im Discord, wenn sie einen neuen Löwenrang erreicht. */}
      <SwitchRow
        label="Aufstiege im Discord melden"
        description="Wenn aktiv, gratuliert der Bot im Discord, sobald du einen neuen Löwenrang erreichst – mit deinem Anzeigenamen, ohne dich anzupingen. Wenn aus, nennt er dich nie."
        hint={publicProfile ? null : "Wirkt erst, sobald das Profil öffentlich ist."}
        checked={form.privacy_rank_ups_public !== false}
        onCheckedChange={(checked) => set("privacy_rank_ups_public", checked)}
        testId="profile-privacy-rank-ups"
      />

      {/* Spiel-Ränge (#2243): die am Discord-Server gewählten Ränge im Profil - sichtbar und abschaltbar. */}
      <SwitchRow
        label="Spiel-Ränge im Profil zeigen"
        description="Wenn aktiv, zeigt dein Profil die Ränge, die du am Discord-Server gewählt hast – mit Emblem, so weit dein Discord im Profil sichtbar ist. Wenn aus, siehst nur du sie."
        hint={publicProfile ? null : "Wirkt erst, sobald das Profil öffentlich ist."}
        checked={form.privacy_game_ranks_public !== false}
        onCheckedChange={(checked) => set("privacy_game_ranks_public", checked)}
        testId="profile-privacy-game-ranks"
      />

      <SwitchRow
        label="Saison-Fundstücke öffentlich"
        description="Wenn aktiv, zeigt dein öffentliches Profil, was du über die Jahreszeiten gesammelt hast – nur die Summen je Saison, nie wann. Wenn aus, siehst nur du sie."
        hint={publicProfile ? null : "Wirkt erst, sobald das Profil öffentlich ist."}
        checked={form.privacy_season_finds_public === true}
        onCheckedChange={(checked) => set("privacy_season_finds_public", checked)}
        testId="profile-privacy-season-finds"
      />

      <SwitchRow
        label="Freunde sehen, wo ich angemeldet bin"
        description="Wenn aktiv, sehen deine bestätigten Freunde auf der Event-Seite, bei welchen Events und Turnieren du angemeldet bist. Fremde und Gäste sehen das nie. Wenn aus, sieht es niemand."
        checked={form.privacy_friends_see_registrations !== false}
        onCheckedChange={(checked) => set("privacy_friends_see_registrations", checked)}
        testId="profile-privacy-friends-registrations"
      />

      <div className="border border-white/10 rounded-sm p-5 bg-[#0A0A0A]">
        <div className="flex items-start gap-3 mb-4">
          <MessageSquare className="w-5 h-5 text-brand mt-1 shrink-0" />
          <div>
            <h3 className="tls-type-card mb-1">Direktnachrichten</h3>
            <p className="tls-type-small text-white/50">Lege fest, wer dir private Nachrichten über die Webseite senden darf. Die Moderation erreicht dich immer, etwa um eine Meldung zu klären.</p>
          </div>
        </div>
        <select
          value={form.dm_privacy || "everyone"}
          onChange={(e) => set("dm_privacy", e.target.value)}
          aria-label="Wer darf mir schreiben"
          data-testid="profile-dm-privacy"
          className="w-full bg-[#121212] border border-white/10 px-3 py-2 rounded-sm text-sm"
        >
          {DIRECT_MESSAGE_PRIVACY.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </div>

      <div className="border border-white/10 rounded-sm p-5 bg-[#0A0A0A]">
        <div className="flex items-start gap-3 mb-4">
          <ShieldCheck className="w-5 h-5 text-brand mt-1 shrink-0" />
          <div>
            <h3 className="tls-type-card mb-1">Sichtbarkeit der Felder</h3>
            <p className="tls-type-small text-white/50">Je Gruppe eine Schnellwahl für alle Felder; darunter lässt sich jedes Feld einzeln anders stellen.</p>
          </div>
        </div>
        {publicProfile ? null : (
          <p className="tls-type-small text-quiet mb-4" data-testid="profile-visibility-hint">
            Solange das Profil nicht öffentlich ist, sieht niemand diese Felder. Die Stufen gelten, sobald du es einschaltest.
          </p>
        )}
        <dl className="grid sm:grid-cols-2 gap-x-6 gap-y-1 tls-type-small mb-5">
          {VISIBILITY_LEVELS.map((level) => (
            <div key={level.k} className="flex gap-2">
              <dt className="font-bold text-white/80 shrink-0">{level.l}:</dt>
              <dd className="text-white/50">{level.d}</dd>
            </div>
          ))}
        </dl>
        <div className="space-y-3">
          {groups.map((group) => {
            const current = groupLevel(visibility, group);
            return (
              <div key={group.k} className="border border-white/10 rounded-sm bg-[#121212] p-4" data-testid={`profile-vis-group-${group.k}`}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="font-bold text-white">{group.l}</div>
                    <div className="tls-type-small text-white/50 mt-0.5">{group.fields.map((field) => field.l).join(" · ")}</div>
                  </div>
                  <div role="group" aria-label={`Alle Felder in ${group.l} auf`} className="flex flex-wrap gap-1">
                    {QUICK_VISIBILITY.map((level) => {
                      const active = current === level.k;
                      return (
                        <button
                          key={level.k}
                          type="button"
                          aria-pressed={active}
                          title={level.d}
                          onClick={() => setVisibilityGroup(group, level.k)}
                          data-testid={`profile-vis-group-${group.k}-${level.k}`}
                          className={`min-h-11 px-3 rounded-sm border tls-type-label transition ${active ? "border-brand/55 bg-brand/10 text-brand" : "border-white/10 text-white/55 hover:text-white hover:border-white/25"}`}
                        >
                          {level.l}
                        </button>
                      );
                    })}
                  </div>
                </div>
                {current === "mixed" ? (
                  <p className="tls-type-small text-quiet mt-2" data-testid={`profile-vis-group-${group.k}-mixed`}>Gemischt: Die Felder dieser Gruppe haben unterschiedliche Stufen.</p>
                ) : null}
                {current === "admins" ? (
                  <p className="tls-type-small text-white/50 mt-2">Alle Felder dieser Gruppe stehen auf „Nur Admins“.</p>
                ) : null}
                <details className="mt-3">
                  <summary className="cursor-pointer select-none tls-type-small text-white/60 hover:text-white">Einzelne Felder ({group.fields.length})</summary>
                  <div className="mt-3 space-y-2">
                    {group.fields.map((field) => (
                      <div key={field.k} className="flex items-center justify-between gap-3">
                        <span className="tls-type-small text-white/80">{field.l}</span>
                        <select
                          value={fieldLevel(visibility, field.k)}
                          onChange={(e) => setVisibility(field.k, e.target.value)}
                          aria-label={`${field.l} sichtbar für`}
                          data-testid={`profile-vis-${field.k}`}
                          className="bg-[#0A0A0A] border border-white/10 px-2 py-1 rounded-sm text-xs"
                        >
                          {VISIBILITY_LEVELS.map((level) => <option key={level.k} value={level.k}>{level.l} – {level.d}</option>)}
                        </select>
                      </div>
                    ))}
                  </div>
                </details>
              </div>
            );
          })}
        </div>
      </div>

      {/* Blockierte Konten (#2059): bei der Sichtbarkeit - wer mir schreiben darf, steht gleich darüber. */}
      <BlockierteBenutzer />
    </Section>
  );
}
