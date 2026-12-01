import { Compass } from "lucide-react";
import { ImageUpload } from "@/components/tls/ImageUpload";
import { startOnboarding } from "@/lib/onboarding";
import { GermanDateField } from "@/components/tls/GermanDateField";
import { COUNTRY_OPTIONS, isCountryCode } from "@/lib/countries";
import { ACHIEVEMENT_NAME_FORM_OPTIONS, GENDER_OPTIONS } from "./constants";
import { Field, Input, Row, Section } from "./fields";
import { PROFILE_LIMITS } from "./form";
import { UsernameField } from "./UsernameField";

// Grunddaten (#258): ein Name statt zwei (der Nickname stand doppelt zum
// Anzeigenamen und wurde nirgends gelesen), Land als Auswahl statt Freitext,
// Bilder ohne Dateinamen. Google, Zwei-Faktor und Passkeys stehen im Reiter
// Sicherheit.
const selectClass = "w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-white";

// Speichern von selbst (#1048): Textfelder mit `set` (nach der Tipp-Pause oder beim Verlassen), Auswahl, Datum und Bilder
// mit `setNow` (sofort). Ungültiges hat seinen Hinweis am Feld (`errors`) und wird nicht gespeichert. Der Benutzername
// (#2700) speichert nicht von selbst, sondern über „Ändern“ mit Rückfrage (`UsernameField`) - dafür `user` und `refresh`.
export function BasicTab({ form, set, setNow = set, errors = {}, user = null, refresh }) {
  const rawCountry = form.country || "";
  const country = isCountryCode(rawCountry) ? rawCountry.toUpperCase() : rawCountry;
  const unknownCountry = country && !isCountryCode(country);
  return (
    <Section>
      {user ? <UsernameField user={user} onChanged={refresh} /> : null}
      <Field label="Anzeigename" error={errors.display_name} errorTestId="profile-display-name-error">
        <Input value={form.display_name} onChange={(v) => set("display_name", v)} testId="profile-display-name" required invalid={!!errors.display_name} />
        {/* Profilregel (#2700): passt zum Satz beim Benutzernamen - der steht öffentlich, der Anzeigename bei Kontakten. */}
        <p className="tls-type-small text-white/60 mt-1.5" data-testid="profile-display-name-hint">Steht in deinem Profil und bei Leuten, mit denen du Kontakt hast. Öffentlich steht dein Benutzername – den Anzeigenamen sehen dort alle nur bei öffentlichem Profil.</p>
      </Field>
      <Row>
        <Field label="Vorname (privat)"><Input value={form.first_name} onChange={(v) => set("first_name", v)} /></Field>
        <Field label="Nachname (privat)"><Input value={form.last_name} onChange={(v) => set("last_name", v)} /></Field>
      </Row>
      <Field label="Bio" error={errors.bio} errorTestId="profile-bio-error">
        <textarea value={form.bio || ""} onChange={(e) => set("bio", e.target.value)} rows={4} data-testid="profile-bio" aria-invalid={errors.bio ? "true" : undefined} className={`w-full bg-[#0A0A0A] border ${errors.bio ? "border-warn" : "border-white/10"} focus:border-[#29B6E8] px-3 py-2 rounded-sm text-white`} />
        <p className="tls-type-small text-white/60 mt-1.5 text-right" data-testid="profile-bio-count">{(form.bio || "").length} / {PROFILE_LIMITS.bio}</p>
      </Field>
      <Row>
        <Field label="Geburtsdatum"><GermanDateField id="profile-birth-date" value={form.birth_date} onChange={(v) => setNow("birth_date", v)} testId="profile-birth-date" /></Field>
        <Field label="Geschlecht">
          <select value={form.gender || ""} onChange={(e) => setNow("gender", e.target.value)} className={selectClass}>
            {GENDER_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </Field>
      </Row>
      <Field label="Erfolgsnamen">
        <select value={form.achievement_name_form || "male"} onChange={(e) => setNow("achievement_name_form", e.target.value)} data-testid="profile-achievement-name-form" className={selectClass}>
          {ACHIEVEMENT_NAME_FORM_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <p className="tls-type-small text-white/60 mt-1.5">So heißen deine Erfolge, etwa „Schneekönig“ oder „Schneekönigin“. Andere sehen nur den Namen, nicht diese Einstellung.</p>
      </Field>
      <Row>
        <Field label="Land">
          <select value={country} onChange={(e) => setNow("country", e.target.value)} data-testid="profile-country" className={selectClass}>
            <option value="">Keine Angabe</option>
            {unknownCountry ? <option value={country}>Bisher: {country}</option> : null}
            {COUNTRY_OPTIONS.map(({ code, name }) => <option key={code} value={code}>{name}</option>)}
          </select>
        </Field>
        <Field label="Stadt"><Input value={form.city} onChange={(v) => set("city", v)} /></Field>
      </Row>
      <Row>
        <Field label="Avatar" group><ImageUpload value={form.avatar_url} onChange={(v) => setNow("avatar_url", v)} testId="profile-avatar" variant="square" crop="round" allowLibrary /></Field>
        <Field label="Banner" group><ImageUpload value={form.banner_url} onChange={(v) => setNow("banner_url", v)} testId="profile-banner" variant="wide" crop="banner" allowLibrary /></Field>
      </Row>
      {/* Rundgang (#2690): jederzeit noch einmal - auch, wer ihn übersprungen hat. Kein Feld, nur ein Knopf. */}
      <div role="group" aria-labelledby="profile-tour-title" className="border-t border-white/10 pt-5" data-testid="profile-tour">
        <div id="profile-tour-title" className="tls-type-label text-white/60">Rundgang</div>
        <p className="mt-1.5 tls-type-small text-white/60">Noch einmal sehen, wo du Profil, Events, Turniere, Erfolge, die App und deine Benachrichtigungen findest.</p>
        <button type="button" onClick={() => startOnboarding()} data-testid="profile-tour-start" className="tls-btn tls-btn--secondary mt-3 inline-flex min-h-11 items-center gap-2 rounded-sm px-4 py-2 tls-type-label">
          <Compass className="h-4 w-4" aria-hidden="true" /> Rundgang wiederholen
        </button>
      </div>
    </Section>
  );
}
