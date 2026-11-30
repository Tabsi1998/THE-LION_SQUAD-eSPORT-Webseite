import { ImageUpload } from "@/components/tls/ImageUpload";
import { GermanDateField } from "@/components/tls/GermanDateField";
import { COUNTRY_OPTIONS, isCountryCode } from "@/lib/countries";
import { ACHIEVEMENT_NAME_FORM_OPTIONS, GENDER_OPTIONS } from "./constants";
import { Field, Input, Row, Section } from "./fields";
import { PROFILE_LIMITS } from "./form";

// Grunddaten (#258): ein Name statt zwei (der Nickname stand doppelt zum
// Anzeigenamen und wurde nirgends gelesen), Land als Auswahl statt Freitext,
// Bilder ohne Dateinamen. Google, Zwei-Faktor und Passkeys stehen im Reiter
// Sicherheit.
const selectClass = "w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-white";

// Speichern von selbst (#1048): Textfelder mit `set` (nach der Tipp-Pause oder beim Verlassen), Auswahl, Datum und Bilder
// mit `setNow` (sofort). Ungültiges hat seinen Hinweis am Feld (`errors`) und wird nicht gespeichert.
export function BasicTab({ form, set, setNow = set, errors = {} }) {
  const rawCountry = form.country || "";
  const country = isCountryCode(rawCountry) ? rawCountry.toUpperCase() : rawCountry;
  const unknownCountry = country && !isCountryCode(country);
  return (
    <Section>
      <Field label="Anzeigename" error={errors.display_name} errorTestId="profile-display-name-error">
        <Input value={form.display_name} onChange={(v) => set("display_name", v)} testId="profile-display-name" required invalid={!!errors.display_name} />
        <p className="tls-type-small text-white/45 mt-1.5">So heißt du überall: im Profil, in Teams, Turnieren und Ranglisten.</p>
      </Field>
      <Row>
        <Field label="Vorname (privat)"><Input value={form.first_name} onChange={(v) => set("first_name", v)} /></Field>
        <Field label="Nachname (privat)"><Input value={form.last_name} onChange={(v) => set("last_name", v)} /></Field>
      </Row>
      <Field label="Bio" error={errors.bio} errorTestId="profile-bio-error">
        <textarea value={form.bio || ""} onChange={(e) => set("bio", e.target.value)} rows={4} data-testid="profile-bio" aria-invalid={errors.bio ? "true" : undefined} className={`w-full bg-[#0A0A0A] border ${errors.bio ? "border-warn" : "border-white/10"} focus:border-[#29B6E8] px-3 py-2 rounded-sm text-white`} />
        <p className="tls-type-small text-white/45 mt-1.5 text-right" data-testid="profile-bio-count">{(form.bio || "").length} / {PROFILE_LIMITS.bio}</p>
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
        <select value={form.achievement_name_form || "auto"} onChange={(e) => setNow("achievement_name_form", e.target.value)} data-testid="profile-achievement-name-form" className={selectClass}>
          {ACHIEVEMENT_NAME_FORM_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <p className="tls-type-small text-white/45 mt-1.5">So heißen deine Erfolge, etwa „Schneekönig“ oder „Schneekönigin“. Automatisch richtet sich nach dem Geschlecht oben. Andere sehen nur den Namen, nicht diese Einstellung.</p>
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
    </Section>
  );
}
