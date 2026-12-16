// Logos vereinfacht (#2073): ein Logo-Paar plus Maskottchen hochladen - Hell-Variante, Favicons, QR-Logo und
// Teilen-Banner leitet der Server ab. Jedes abgeleitete Feld lässt sich mit einer eigenen Datei überschreiben;
// „Zurück auf automatisch“ leert das Feld, beim Speichern kommt die automatische Fassung wieder.
import { ImageUpload } from "@/components/tls/ImageUpload";
import { resolveMediaUrl } from "@/lib/api";
import { BrandField } from "../fields";

const LOGO_ENDPOINT = "/uploads/logo?trim_empty_borders=false";

export const LOGO_SOURCES = [
  ["logo_dark_url", "Logo für dunklen Hintergrund", "SVG bevorzugt – weiße Linien, daraus entsteht die helle Fassung."],
  ["mascot_url", "Maskottchen", "Der Löwe allein, als SVG – daraus entstehen Favicons und QR-Logo."],
  ["logo_wide_url", "Logo „quer“ (optional)", "Für das Teilen-Banner, sonst nimmt es das Logo oben."],
  ["logo_tall_url", "Logo „hoch“ (optional)", ""],
];

export const LOGO_DERIVED = [
  ["logo_url", "Standard-Logo", "= Logo für dunklen Hintergrund", "square"],
  ["logo_light_url", "Logo für hellen Hintergrund", "Weiß wird zur Linienfarbe", "square"],
  ["favicon_url", "Standard-Favicon", "Maskottchen auf einem Kreis in der Vereinsfarbe, dazu PNG 16/32/180/192/512", "square"],
  ["favicon_dark_url", "Favicon für dunklen Modus", "= Maskottchen", "square"],
  ["favicon_light_url", "Favicon für hellen Modus", "Maskottchen mit Linienfarbe", "square"],
  ["qr_logo_url", "QR-Logo", "= Standard-Favicon", "square"],
  ["share_banner_url", "Standard SEO-/Teilen-Banner", "1200×630 aus Logo und Vereinsfarbe", "wide"],
];

export function isAutoField(brand, field) {
  const value = String(brand?.[field] || "").trim();
  return !value || value === String(brand?.brand_auto?.[field] || "");
}

function Preview({ url, light, label }) {
  return (
    <div className={`flex h-20 items-center justify-center rounded-sm border p-2 ${light ? "border-black/10 bg-white" : "border-white/10 bg-[#0A0A0A]"}`}>
      {url ? <img src={resolveMediaUrl(url)} alt={`${label} auf ${light ? "hellem" : "dunklem"} Grund`} width="160" height="64" className="max-h-16 max-w-full object-contain" /> : <span className={`tls-type-small ${light ? "text-black/45" : "text-white/40"}`}>noch keins</span>}
    </div>
  );
}

function DerivedField({ brand, field, label, rule, variant, setBrandField }) {
  const auto = isAutoField(brand, field);
  const wide = variant === "wide";
  return (
    <div className={`border border-white/10 bg-[#0A0A0A] rounded-sm p-3 space-y-2 ${wide ? "md:col-span-2" : ""}`} data-testid={`brand-derived-${field}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="font-bold tls-type-small text-white/85">{label}</div>
          <div className="tls-type-small text-white/45">{rule}</div>
        </div>
        <span className={`tls-type-label px-2 py-0.5 rounded-sm border ${auto ? "border-brand/40 text-brand" : "border-warn/40 text-warn"}`} data-testid={`brand-derived-${field}-state`}>
          {auto ? "Automatisch" : "Eigene Datei"}
        </span>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <Preview url={brand[field]} light={false} label={label} />
        <Preview url={brand[field]} light label={label} />
      </div>
      <details>
        <summary className="cursor-pointer tls-type-small text-white/60">Eigene Datei verwenden</summary>
        <div className="mt-2 space-y-2">
          <ImageUpload value={auto ? "" : brand[field]} onChange={(v) => setBrandField(field, v)} label={label} testId={`brand-${field}-own`} variant={wide ? "wide" : "square"} endpoint={wide ? undefined : LOGO_ENDPOINT} allowLibrary logo={!wide} />
        </div>
      </details>
      {!auto && (
        <button type="button" onClick={() => setBrandField(field, "")} data-testid={`brand-derived-${field}-reset`} className="tls-btn tls-btn--quiet px-3 py-1.5 rounded-sm tls-type-label">
          Zurück auf automatisch
        </button>
      )}
    </div>
  );
}

export function BrandLogos({ brand, setBrandField, deriveLogos, derivingLogos }) {
  return (
    <div className="space-y-4" data-testid="brand-logos">
      <div className="border border-white/10 bg-[#0A0A0A] rounded-sm p-4 space-y-3">
        <div>
          <div className="font-bold uppercase">Logos</div>
          <p className="tls-type-small text-white/50 mt-1">Ein Logo-Paar und das Maskottchen hochladen – den Rest erzeugt die Website beim Speichern. SVG geht nur hier im Admin und wird streng bereinigt.</p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {LOGO_SOURCES.map(([field, label, hint]) => (
            <div key={field} className="space-y-1">
              <ImageUpload value={brand[field]} onChange={(v) => setBrandField(field, v)} label={label} testId={`brand-${field.replace(/_url$/, "").replace(/_/g, "-")}`} variant="square" endpoint={LOGO_ENDPOINT} allowLibrary logo />
              {hint && <p className="tls-type-small text-white/45">{hint}</p>}
            </div>
          ))}
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <BrandField label="Linienfarbe für hellen Hintergrund (HEX)" value={brand.logo_light_ink} onChange={(v) => setBrandField("logo_light_ink", v)} placeholder="#0A0A0A" hint="ersetzt Weiß" testId="brand-logo-light-ink" />
        </div>
      </div>
      <div className="border border-white/10 bg-[#0A0A0A] rounded-sm p-4 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
          <div>
            <div className="font-bold uppercase">Automatisch abgeleitet</div>
            <p className="tls-type-small text-white/50 mt-1">Vorschau auf dunklem und hellem Grund. Mails, PDF, Druck, TV, App und Webseite nehmen diese Felder.</p>
          </div>
          <button type="button" onClick={deriveLogos} disabled={derivingLogos} data-testid="brand-logos-derive" className="tls-btn tls-btn--secondary px-4 py-2 rounded-sm tls-type-label disabled:opacity-50 whitespace-nowrap">
            {derivingLogos ? "Erzeuge..." : "Neu erzeugen"}
          </button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {LOGO_DERIVED.map(([field, label, rule, variant]) => (
            <DerivedField key={field} brand={brand} field={field} label={label} rule={rule} variant={variant} setBrandField={setBrandField} />
          ))}
        </div>
      </div>
    </div>
  );
}
