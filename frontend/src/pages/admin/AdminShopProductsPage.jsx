import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import {
  AlertTriangle, ArrowLeft, CheckCircle2, CircleDashed, Package, RefreshCw, ShoppingBag, XOctagon,
} from "lucide-react";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { api, formatRequestError } from "@/lib/api";
import { formatCents, parseEuro } from "@/lib/billing";
import { formatWhen } from "@/lib/datetime";
import { defaultTechnique, techniqueHint, techniqueLabel, techniqueList } from "@/lib/shopTechniques";
import ShopTabs from "./ShopTabs";
import LayoutStep, { layoutKey } from "./ShopLayoutStep";
import ProductSearch from "./ShopProductSearch";
import SizeChartForm from "./ShopSizeChartForm";
import ShopVersionCompare from "./ShopVersionCompare";
import ShopGallery from "./ShopGallery";
import { ShortCaps } from "@/components/tls/ShortCaps";

// Produktverwaltung (#1707) mit Katalogabgleich (#1709) - Verwaltung → Finanzen → Shop → Produkte. Geführt in fünf
// Schritten: Produkt wählen, Farben und Größen, Druckflächen (#2069), Preise, Prüfen und veröffentlichen. Jede Änderung
// steht mit Person und Zeit im Protokoll; der Grund ist optional, nur beim Veröffentlichen Pflicht (Entscheidung Obmann
// 27.10.2026). Was erlaubt ist, entscheidet der Server - die Seite zeigt seine Prüfung und seine
// Texte. Maße immer in Zoll und cm; Printful rechnet in Zoll.

const BASE = "/admin/shop/products";
const CM_PER_INCH = 2.54;
const INPUT = "mt-1 w-full min-h-10 bg-black/40 border border-white/15 rounded-sm px-3 tls-type-small placeholder:text-white/35 focus:border-brand outline-none disabled:opacity-50";
const CHIP = "min-h-10 px-3 tls-type-small border rounded-sm transition-colors duration-150 disabled:opacity-40 inline-flex items-center gap-2";

const VISIBILITY_HINTS = {
  public: "Alle mit Website-Konto – nie mit Personalisierung.",
  members: "Nur Mitglieder mit aktiver Mitgliedschaft.",
  hidden: "Nicht im Shop: Gewinne, Vereinsbestellungen.",
};
const STATUS_TONES = {
  draft: "border-white/20 text-white/70",
  reviewed: "border-brand/50 text-brand",
  active: "border-ok/50 bg-ok/10 text-ok",
  archived: "border-white/15 text-white/45",
};
const STEPS = [
  { key: "product", label: "Produkt wählen", checks: ["printful"] },
  { key: "offer", label: "Farben und Größen", checks: ["offer", "stock", "options"] },
  { key: "designs", label: "Druckflächen", checks: ["template", "layout", "placements", "files", "personalization"] },
  { key: "prices", label: "Preise", checks: ["prices"] },
  { key: "publish", label: "Prüfen und veröffentlichen", checks: ["mockup"] },
];

function number(value, digits) {
  return String(Number(Number(value).toFixed(digits))).replace(".", ",");
}

export function inches(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "–";
  return `${number(value, 2)} Zoll (${number(value * CM_PER_INCH, 1)} cm)`;
}

function money(cents) {
  return cents === null || cents === undefined ? "–" : formatCents(cents);
}

// ---------------------------------------------------------------- Bausteine

function Section({ title, icon: Icon, children, testId, aside }) {
  return (
    <section className="border border-white/10 bg-surface-1 rounded-sm p-4 space-y-3" data-testid={testId}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="tls-type-label text-white/70 inline-flex items-center gap-2">
          {Icon && <Icon className="w-3.5 h-3.5 text-white/50" aria-hidden="true" />} {title}
        </h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

function Field({ label, hint, children }) {
  return (
    <label className="block tls-type-small">
      <span className="text-white/70">{label}</span>
      {children}
      {hint && <span className="block tls-type-small text-white/45 mt-1">{hint}</span>}
    </label>
  );
}

const REASON_HINT = "Bitte kurz einen Grund angeben – er kommt ins Protokoll.";

// Grund und Knopf gehören zusammen - wie `ReasonedButton` in AdminShopPage.jsx (#2072). Der Grund ist optional
// (Entscheidung Obmann 27.10.2026); Pflicht (`required`) nur beim Veröffentlichen, weil es dann live geht. Der Knopf
// bleibt klickbar und sagt, was fehlt (`blockedHint`), statt still nichts zu tun.
function ReasonedButton({ id, label, busy, disabled, blockedHint, onBlocked, onSubmit, required = false, variant = "primary", hint }) {
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState("");
  const input = useRef(null);
  const complete = (!required || reason.trim().length >= 3) && !disabled;
  return (
    <form className="space-y-1" data-testid={`${id}-form`} noValidate onSubmit={async (event) => {
      event.preventDefault();
      if (busy) return;
      if (disabled) {
        setMessage(blockedHint || "Oben fehlt noch etwas.");
        onBlocked?.();  // etwa: zur Fläche springen, die fehlt (#2141)
        return;
      }
      if (required && reason.trim().length < 3) {
        setMessage(REASON_HINT);
        input.current?.focus();
        return;
      }
      setMessage("");
      if (await onSubmit(reason.trim())) setReason("");
    }}>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <label className="sr-only" htmlFor={`${id}-reason`}>{required ? "Grund (Pflicht)" : "Grund (optional)"}</label>
        <input id={`${id}-reason`} ref={input} value={reason} maxLength={500} required={required} aria-required={required ? "true" : undefined}
          aria-invalid={message === REASON_HINT ? "true" : undefined} aria-describedby={message ? `${id}-hint` : undefined}
          onChange={(event) => { setReason(event.target.value); if (message) setMessage(""); }}
          placeholder={required ? "Grund (Pflicht, kommt ins Protokoll)" : "Grund (optional, kommt ins Protokoll)"} disabled={busy}
          className={`${INPUT} mt-0 flex-1 ${message === REASON_HINT ? "border-warn" : ""}`} data-testid={`${id}-reason`} />
        <button type="submit" disabled={!!busy} aria-disabled={!complete} data-testid={`${id}-submit`}
          className={`tls-type-label tls-btn tls-btn--${variant} min-h-10 px-4 rounded-sm whitespace-nowrap transition-opacity ${complete ? "" : "opacity-60"}`}>
          {busy ? "Läuft …" : label}
        </button>
      </div>
      {message ? <p id={`${id}-hint`} role="alert" className="tls-type-small text-warn" data-testid={`${id}-hint`}>{message}</p> : null}
      {hint && <p className="tls-type-small text-white/50">{hint}</p>}
    </form>
  );
}

function StatusBadge({ status, labels, testId }) {
  return (
    <span className={`inline-flex items-center border rounded-sm px-2 py-0.5 tls-type-label ${STATUS_TONES[status] || STATUS_TONES.draft}`} data-testid={testId}>
      {labels?.[status] || status}
    </span>
  );
}

function CheckIcon({ state }) {
  if (state === "ok") return <CheckCircle2 className="w-4 h-4 text-ok shrink-0" aria-label="bestanden" />;
  if (state === "open") return <CircleDashed className="w-4 h-4 text-quiet shrink-0" aria-label="offen" />;
  if (state === "warn") return <AlertTriangle className="w-4 h-4 text-warn shrink-0" aria-label="Warnung" />;
  return <XOctagon className="w-4 h-4 text-warn shrink-0" aria-label="fehlt" />;
}

function ChoiceGroup({ label, options, value, onChange, testId, disabledKeys = [], disabled: allDisabled = false }) {
  return (
    <div role="radiogroup" aria-label={label} className="flex flex-wrap gap-2" data-testid={testId}>
      {options.map((option) => {
        const disabled = allDisabled || disabledKeys.includes(option.value);
        return (
          <button key={option.value} type="button" role="radio" aria-checked={value === option.value} disabled={disabled}
            onClick={() => onChange(option.value)} title={option.hint}
            className={`${CHIP} ${value === option.value ? "border-brand bg-brand/10" : "border-white/10 hover:border-white/30"}`}
            data-testid={`${testId}-${option.value}`}>
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

function Shell({ children }) {
  return (
    <AdminLayout>
      <div>
        <h1 className="tls-type-title inline-flex items-center gap-3"><ShoppingBag className="w-7 h-7 text-brand" aria-hidden="true" /> <ShortCaps>Shop</ShortCaps></h1>
        <ShopTabs />
      </div>
      <div className="mt-6 space-y-4 max-w-5xl">{children}</div>
    </AdminLayout>
  );
}

// ---------------------------------------------------------------- Liste und Anlegen

function NewProductForm({ labels, onCreated }) {
  const [title, setTitle] = useState("");
  const [visibility, setVisibility] = useState("members");
  const [personalization, setPersonalization] = useState("none");
  const [busy, setBusy] = useState(false);
  const isPublic = visibility === "public";
  return (
    <div className="space-y-3">
      <Field label="Titel">
        <input value={title} onChange={(event) => setTitle(event.target.value)} maxLength={120} className={INPUT} placeholder="z. B. Vereinsshirt schwarz" data-testid="shop-new-title" />
      </Field>
      <div className="space-y-1">
        <div className="tls-type-small text-white/70">Sichtbarkeit</div>
        <ChoiceGroup label="Sichtbarkeit" testId="shop-new-visibility" value={visibility}
          onChange={(next) => { setVisibility(next); if (next === "public") setPersonalization("none"); }}
          options={["public", "members", "hidden"].map((key) => ({ value: key, label: labels.visibilities[key], hint: VISIBILITY_HINTS[key] }))} />
        <p className="tls-type-small text-white/45">{VISIBILITY_HINTS[visibility]}</p>
      </div>
      <div className="space-y-1">
        <div className="tls-type-small text-white/70">Personalisierung</div>
        <ChoiceGroup label="Personalisierung" testId="shop-new-personalization" value={personalization} onChange={setPersonalization}
          disabledKeys={isPublic ? ["gamertag", "member_number", "both"] : []}
          options={["none", "gamertag", "member_number", "both"].map((key) => ({ value: key, label: labels.personalizations[key] }))} />
        {isPublic && <p className="tls-type-small text-white/50" data-testid="shop-new-public-hint">Öffentliche Produkte haben keine Personalisierung.</p>}
      </div>
      <ReasonedButton id="shop-new" label="Produkt anlegen" busy={busy} disabled={!title.trim()} blockedHint="Bitte zuerst einen Titel eingeben." onSubmit={async (reason) => {
        setBusy(true);
        try {
          const { data } = await api.post(BASE, { title: title.trim(), visibility, personalization, reason });
          toast.success("Produkt als Entwurf angelegt.");
          onCreated(data.product);
          return true;
        } catch (failure) {
          toast.error(formatRequestError(failure, "Das Produkt ließ sich nicht anlegen."));
          return false;
        } finally {
          setBusy(false);
        }
      }} />
    </div>
  );
}

function ProductList() {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api.get(BASE).then(({ data: next }) => setData(next))
      .catch((failure) => setError(formatRequestError(failure, "Die Produkte lassen sich gerade nicht laden.")));
  }, []);
  if (error) return <Shell><div className="border border-warn/40 bg-warn/10 rounded-sm p-4 tls-type-small" data-testid="shop-products-error">{error}</div></Shell>;
  if (!data) return <Shell><div className="tls-type-small text-white/45" role="status">Lade Produkte …</div></Shell>;
  const { labels } = data;
  return (
    <Shell>
      <p className="tls-type-body text-white/60 max-w-2xl">
        Ein Produkt entsteht in fünf Schritten: Printful-Produkt wählen, Farben und Größen, Druckflächen, Preise, Prüfen und Veröffentlichen. Mitglieder zahlen, was der Verein an Printful zahlt – brutto.
      </p>
      <Section title="Produkte" icon={Package} testId="shop-products">
        {data.overview.length === 0 ? (
          <p className="tls-type-small text-white/55" data-testid="shop-products-empty">Noch keine Produkte. Lege unten das erste an.</p>
        ) : (
          <ul className="divide-y divide-white/10">
            {data.overview.map((row) => (
              <li key={row.id} className="py-3 flex flex-wrap items-center gap-x-4 gap-y-2" data-testid={`shop-product-${row.slug}`}>
                <div className="flex-1 min-w-[12rem]">
                  <Link to={`${BASE}/${row.id}`} className="font-bold hover:text-brand focus-visible:text-brand outline-none">{row.title}</Link>
                  <div className="tls-type-small text-white/55 mt-0.5">
                    {labels.visibilities[row.visibility]} · Personalisierung: {labels.personalizations[row.personalization]}
                    {row.printful_name ? ` · ${row.printful_name}` : " · noch kein Printful-Produkt"}
                    {row.variants ? ` · ${row.variants} Varianten` : ""}
                  </div>
                </div>
                {row.blocked > 0 && <span className="tls-type-small text-warn inline-flex items-center gap-1"><AlertTriangle className="w-3.5 h-3.5" aria-hidden="true" />{row.blocked} gesperrt</span>}
                {row.price_warnings > 0 && <span className="tls-type-small text-warn inline-flex items-center gap-1" data-testid={`shop-product-${row.slug}-warnings`}><AlertTriangle className="w-3.5 h-3.5" aria-hidden="true" />{row.price_warnings} Preiswarnung{row.price_warnings === 1 ? "" : "en"}</span>}
                <StatusBadge status={row.status} labels={labels.statuses} />
                <Link to={`${BASE}/${row.id}`} className="tls-btn tls-btn--secondary min-h-9 px-3 tls-type-label rounded-sm inline-flex items-center">Bearbeiten</Link>
              </li>
            ))}
          </ul>
        )}
      </Section>
      <Section title="Neues Produkt" icon={ShoppingBag} testId="shop-new">
        <NewProductForm labels={labels} onCreated={(product) => navigate(`${BASE}/${product.id}`)} />
      </Section>
    </Shell>
  );
}

// ---------------------------------------------------------------- Schritt 1: Produkt wählen

function BasicsForm({ view, busy, run }) {
  const { product, labels } = view;
  const [title, setTitle] = useState(product.title);
  const [description, setDescription] = useState(product.description || "");
  const [visibility, setVisibility] = useState(product.visibility);
  const [personalization, setPersonalization] = useState(product.personalization || "none");
  useEffect(() => {
    setTitle(product.title);
    setDescription(product.description || "");
    setVisibility(product.visibility);
    setPersonalization(product.personalization || "none");
  }, [product.title, product.description, product.visibility, product.personalization]);
  const changes = {};
  if (title.trim() !== product.title) changes.title = title.trim();
  if ((description.trim() || null) !== (product.description || null)) changes.description = description.trim();
  if (visibility !== product.visibility) changes.visibility = visibility;
  if (personalization !== (product.personalization || "none")) changes.personalization = personalization;
  const conflict = visibility === "public" && personalization !== "none";
  return (
    <div className="space-y-3" data-testid="shop-basics">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Titel"><input value={title} onChange={(event) => setTitle(event.target.value)} maxLength={120} className={INPUT} data-testid="shop-basics-title" /></Field>
        <Field label="Beschreibung" hint="Nur Text, ohne Formatierung - der Server bereinigt Zeilen und Leerzeichen.">
          <textarea value={description} onChange={(event) => setDescription(event.target.value)} maxLength={2000} rows={3} className={`${INPUT} py-2`} data-testid="shop-basics-description" />
        </Field>
      </div>
      <div className="space-y-1">
        <div className="tls-type-small text-white/70">Sichtbarkeit</div>
        <ChoiceGroup label="Sichtbarkeit" testId="shop-basics-visibility" value={visibility} onChange={setVisibility} disabled={!view.editable}
          options={["public", "members", "hidden"].map((key) => ({ value: key, label: labels.visibilities[key], hint: VISIBILITY_HINTS[key] }))} />
      </div>
      <div className="space-y-1">
        <div className="tls-type-small text-white/70">Personalisierung</div>
        <ChoiceGroup label="Personalisierung" testId="shop-basics-personalization" value={personalization} onChange={setPersonalization} disabled={!view.editable}
          options={["none", "gamertag", "member_number", "both"].map((key) => ({ value: key, label: labels.personalizations[key] }))} />
      </div>
      {conflict && <p className="tls-type-small text-warn" data-testid="shop-basics-conflict">Öffentlich und Personalisierung schließen sich aus – der Server lehnt das ab.</p>}
      <ReasonedButton id="shop-basics" label="Grunddaten speichern" busy={busy === "basics"} disabled={!Object.keys(changes).length || !title.trim()}
        blockedHint={!title.trim() ? "Der Titel darf nicht leer sein." : "Noch nichts geändert."}
        onSubmit={(reason) => run("basics", () => api.patch(`${BASE}/${product.id}`, { ...changes, reason }), "Grunddaten gespeichert.", { reload: true })} />
    </div>
  );
}

function PrintfulStep({ view, busy, run }) {
  const { product } = view;
  const printful = product.printful;
  const [numberText, setNumberText] = useState(printful ? String(printful.product_id) : "");
  const parsed = /^\d{1,8}$/.test(numberText.trim()) ? Number(numberText.trim()) : null;
  return (
    <div className="space-y-3" data-testid="shop-step-printful">
      <ProductSearch disabled={!view.editable} current={parsed} onPick={(id) => setNumberText(String(id))} />
      <Field label="Printful-Produktnummer" hint="Füllt die Suche oben aus. Von Hand nur im Notfall: die Nummer des Katalogprodukts (nicht einer Variante).">
        <input value={numberText} onChange={(event) => setNumberText(event.target.value.replace(/[^\d]/g, ""))} inputMode="numeric" maxLength={8} className={`${INPUT} tabular-nums max-w-xs`} data-testid="shop-printful-number" />
      </Field>
      <ReasonedButton id="shop-printful" label={printful ? "Neu laden" : "Bei Printful laden"} busy={busy === "printful"} disabled={!parsed || !view.editable}
        blockedHint={!view.editable ? "Erst zurückziehen (Schritt 5), dann das Printful-Produkt ändern." : "Bitte die Printful-Produktnummer eingeben (nur Ziffern)."}
        hint={printful && parsed && parsed !== printful.product_id ? "Ein anderes Printful-Produkt setzt Farben und Größen zurück." : null}
        onSubmit={(reason) => run("printful", () => api.post(`${BASE}/${product.id}/printful`, { printful_product_id: parsed, reason }), "Printful-Produkt geladen.")} />
      {printful && (
        <dl className="grid gap-x-6 gap-y-2 tls-type-small sm:grid-cols-2 border-t border-white/10 pt-3" data-testid="shop-printful-loaded">
          <div><dt className="text-white/50 tls-type-small">Produkt</dt><dd className="font-bold">{printful.name} <span className="text-white/50 font-normal tabular-nums">Nr. {printful.product_id}</span></dd></div>
          <div><dt className="text-white/50 tls-type-small">Geladen</dt><dd>{formatWhen(printful.loaded_at)}{printful.is_discontinued ? <span className="text-warn"> · bei Printful eingestellt</span> : ""}</dd></div>
          <div><dt className="text-white/50 tls-type-small">Farben · Größen · Varianten</dt><dd className="tabular-nums">{printful.colors.length} · {printful.sizes.length} · {printful.variants.length}</dd></div>
          <div><dt className="text-white/50 tls-type-small">Techniken</dt><dd data-testid="shop-printful-techniques">{techniqueList(printful.techniques) || "–"}</dd></div>
          <div className="sm:col-span-2"><dt className="text-white/50 tls-type-small">Druckflächen</dt>
            <dd className="flex flex-wrap gap-2 mt-1">{printful.placements.map((row) => (
              <span key={`${row.placement}-${row.technique}`} className="border border-white/15 rounded-sm px-2 py-0.5 tls-type-small" data-testid={`shop-printful-placement-${row.placement}`}>{view.labels.placements?.[row.placement] || row.placement} ({techniqueLabel(row.technique)}) · {inches(row.width_in)} × {inches(row.height_in)}</span>
            ))}</dd>
          </div>
        </dl>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- Schritt 2: Farben und Größen

// Der gespeicherte Stand von Schritt 2 als Schlüssel (#2091): ändert er sich (Speichern, Neuladen, anderes
// Printful-Produkt), beginnt der Schritt neu mit diesen Werten. Ein frisches Objekt je Rendern (Produkt ohne Angebot)
// darf die Auswahl nicht zurücksetzen - deshalb Text statt Objekt-Identität.
function offerKey(product) {
  return JSON.stringify([product.id, product.printful?.product_id ?? null, product.technique ?? null,
    product.offer?.colors ?? [], product.offer?.sizes ?? [], product.offer?.color_labels ?? {}]);
}

// Bezeichnung einer Printful-Farbe im Shop (#2105): eigene aus Schritt 2, sonst die Übersetzung des Servers. Der
// Printful-Name bleibt Schlüssel (Varianten, Testkennungen).
function colorLabel(view, name) {
  return view.color_labels?.[name] || name;
}

function OfferStep({ view, busy, run }) {
  const { product } = view;
  const printful = product.printful;
  const [colors, setColors] = useState(() => product.offer?.colors ?? []);
  const [sizes, setSizes] = useState(() => product.offer?.sizes ?? []);
  const [technique, setTechnique] = useState(() => defaultTechnique(printful, product.technique));
  const [ownLabels, setOwnLabels] = useState(() => ({ ...(product.offer?.color_labels || {}) }));
  // Produktoptionen von Printful (#2158): je Pflichtoption ein Wert aus dem Katalog, Vorgabe der erste.
  const catalogOptions = view.product_options?.options || [];
  const requiredOptions = catalogOptions.filter((row) => row.required);
  const [chosenOptions, setChosenOptions] = useState(() => Object.fromEntries(requiredOptions.map((row) => [
    row.name, Math.max(0, row.values.findIndex((item) => item.value === row.selected)),
  ])));
  if (!printful) return <p className="tls-type-small text-white/55" data-testid="shop-step-offer">Zuerst in Schritt 1 das Printful-Produkt laden.</p>;
  const toggle = (list, setList, value) => setList(list.includes(value) ? list.filter((item) => item !== value) : [...list, value]);
  const count = printful.variants.filter((row) => colors.includes(row.color) && sizes.includes(row.size)).length;
  const tooMany = count > view.limits.max_variants;
  const offered = view.variants.filter((row) => row.active);
  const defaults = view.color_defaults || {};
  const labelsTooLong = colors.some((name) => (ownLabels[name] || "").trim().length > 40);
  const colorLabels = Object.fromEntries(colors.map((name) => [name, (ownLabels[name] || "").trim()]));
  return (
    <div className="space-y-4" data-testid="shop-step-offer">
      {printful.techniques.length > 0 && (
        <div className="space-y-1">
          <div className="tls-type-small text-white/70">Drucktechnik</div>
          {printful.techniques.length > 1
            ? <ChoiceGroup label="Drucktechnik" testId="shop-offer-technique" value={technique} onChange={setTechnique}
              options={printful.techniques.map((key) => ({ value: key, label: techniqueLabel(key) }))} />
            : <div className="tls-type-small font-bold" data-testid="shop-offer-technique-only">{techniqueLabel(technique)}</div>}
          {techniqueHint(technique) && <p className="tls-type-small text-white/55" data-testid="shop-offer-technique-hint">{techniqueHint(technique)}</p>}
        </div>
      )}
      <div className="space-y-1">
        <div className="tls-type-small text-white/70">Farben</div>
        <div className="flex flex-wrap gap-2">
          {printful.colors.map((color) => (
            <button key={color.name} type="button" aria-pressed={colors.includes(color.name)} onClick={() => toggle(colors, setColors, color.name)}
              className={`${CHIP} ${colors.includes(color.name) ? "border-brand bg-brand/10" : "border-white/10 hover:border-white/30"}`} data-testid={`shop-offer-color-${color.name}`}>
              <span className="w-4 h-4 rounded-sm border border-white/25" style={{ backgroundColor: color.code }} aria-hidden="true" /> {colorLabel(view, color.name)}
            </button>
          ))}
        </div>
      </div>
      {colors.length > 0 && (
        <div className="space-y-1" data-testid="shop-offer-color-labels">
          <div className="tls-type-small text-white/70">Bezeichnung im Shop</div>
          <p className="tls-type-small text-white/50">So heißt die Farbe überall im Shop, im Warenkorb und in Bestellungen. Leer lassen für den Vorschlag.</p>
          <div className="grid gap-2 sm:grid-cols-2">
            {colors.map((name) => (
              <label key={name} className="block tls-type-small min-w-0">
                <span className="text-white/55 tls-type-small">Printful: {name}</span>
                <input value={ownLabels[name] || ""} maxLength={40} placeholder={defaults[name]} disabled={!view.editable}
                  onChange={(event) => setOwnLabels({ ...ownLabels, [name]: event.target.value })}
                  className={INPUT} data-testid={`shop-offer-color-label-${name}`} />
              </label>
            ))}
          </div>
        </div>
      )}
      <div className="space-y-1">
        <div className="tls-type-small text-white/70">Größen</div>
        <div className="flex flex-wrap gap-2">
          {printful.sizes.map((size) => (
            <button key={size} type="button" aria-pressed={sizes.includes(size)} onClick={() => toggle(sizes, setSizes, size)}
              className={`${CHIP} min-w-12 justify-center ${sizes.includes(size) ? "border-brand bg-brand/10" : "border-white/10 hover:border-white/30"}`} data-testid={`shop-offer-size-${size}`}>
              {view.size_labels?.[size] || size}
            </button>
          ))}
        </div>
      </div>
      {requiredOptions.length > 0 && (
        <div className="space-y-1" data-testid="shop-offer-options">
          <div className="tls-type-small text-white/70">Produktoptionen von Printful</div>
          <p className="tls-type-small text-white/50">Printful verlangt sie bei diesem Produkt – ohne sie lehnt Printful Schätzung und Auftrag ab.</p>
          <div className="grid gap-2 sm:grid-cols-2">
            {requiredOptions.map((row) => (
              <label key={row.name} className="block tls-type-small min-w-0">
                <span className="text-white/70">{row.label}</span>
                <select value={chosenOptions[row.name] ?? 0} disabled={!view.editable}
                  onChange={(event) => setChosenOptions({ ...chosenOptions, [row.name]: Number(event.target.value) })}
                  className={INPUT} data-testid={`shop-offer-option-${row.name}`}>
                  {row.values.map((item, index) => <option key={String(item.value)} value={index}>{item.label}</option>)}
                </select>
              </label>
            ))}
          </div>
        </div>
      )}
      {view.product_options && !view.product_options.loaded && (
        <p className="tls-type-small text-warn" data-testid="shop-offer-options-unknown">Produktoptionen von Printful noch nicht geladen – in Schritt 1 das Printful-Produkt neu laden.</p>
      )}
      {catalogOptions.some((row) => !row.required) && (
        <p className="tls-type-small text-white/45" data-testid="shop-offer-options-other">Weitere Optionen bei Printful (nicht gesendet, Printful-Vorgabe): {catalogOptions.filter((row) => !row.required).map((row) => row.label).join(", ")}.</p>
      )}
      <p className={`tls-type-small ${tooMany ? "text-warn" : "text-white/55"}`} data-testid="shop-offer-count">
        {count} Varianten{tooMany ? ` – höchstens ${view.limits.max_variants}` : ""}. Einkaufspreise holt die Website nur für diese – je Variante ein Aufruf bei Printful (höchstens 120 pro Minute).
      </p>
      <ReasonedButton id="shop-offer" label="Speichern und Preise laden" busy={busy === "offer"} disabled={!count || tooMany || !technique || !view.editable || labelsTooLong}
        blockedHint={!view.editable ? "Erst zurückziehen (Schritt 5), dann das Angebot ändern." : tooMany ? `Höchstens ${view.limits.max_variants} Varianten - bitte weniger Farben oder Größen.` : labelsTooLong ? "Bezeichnung einer Farbe: höchstens 40 Zeichen." : "Bitte mindestens eine Farbe und eine Größe wählen."}
        onSubmit={(reason) => run("offer", () => api.put(`${BASE}/${product.id}/offer`, {
          technique, colors, sizes, color_labels: colorLabels,
          ...(requiredOptions.length ? { product_options: Object.fromEntries(requiredOptions.map((row) => [row.name, row.values[chosenOptions[row.name] ?? 0].value])) } : {}),
          reason,
        }), "Farben und Größen gespeichert, Preise geladen.")} />
      {offered.length > 0 && (
        <div className="tls-swipe">
          <table className="w-full tls-type-small" data-testid="shop-offer-variants">
            <thead><tr className="text-left tls-type-small text-white/50"><th className="py-1 pr-3 font-normal">Variante</th><th className="py-1 pr-3 font-normal">Printful-Variante</th><th className="py-1 pr-3 font-normal">Lager</th><th className="py-1 font-normal text-right">Einkauf</th></tr></thead>
            <tbody>
              {offered.map((row) => (
                <tr key={row.id} className="border-t border-white/10" data-testid={`shop-variant-${row.sku}`}>
                  <td className="py-1.5 pr-3">{row.display_label || row.label}</td>
                  <td className="py-1.5 pr-3 tabular-nums text-white/60">{row.printful_variant_id ?? "–"}</td>
                  <td className={`py-1.5 pr-3 ${row.blocked_reason || row.in_stock === false ? "text-warn" : row.in_stock ? "text-ok" : "text-white/50"}`}>
                    {row.blocked_reason || (row.in_stock ? "lieferbar" : row.in_stock === false ? "nicht lieferbar" : "unbekannt")}
                  </td>
                  <td className="py-1.5 text-right tabular-nums">{money(row.base_cost_cents)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// Schritt 3: Druckflächen (#2069) - ShopLayoutStep.jsx

// ---------------------------------------------------------------- Schritt 4: Preise

function MarkupForm({ view, busy, run }) {
  const { pricing, product } = view;
  const [own, setOwn] = useState(pricing.source === "product");
  const [amount, setAmount] = useState(pricing.product_markup_cents === null ? "" : (pricing.product_markup_cents / 100).toFixed(2).replace(".", ","));
  const cents = own ? parseEuro(amount) : null;
  const valid = !own || (cents !== null && cents <= 10000);
  const changed = own ? cents !== pricing.product_markup_cents : pricing.product_markup_cents !== null;
  return (
    <div className="space-y-2" data-testid="shop-markup">
      <div className="tls-type-small text-white/70">Aufschlag für den öffentlichen Preis</div>
      <ChoiceGroup label="Aufschlag" testId="shop-markup-source" value={own ? "product" : "general"} onChange={(value) => setOwn(value === "product")} disabled={!view.editable}
        options={[{ value: "general", label: `Allgemeiner Aufschlag (${money(pricing.general_markup_cents)})` }, { value: "product", label: "Eigener Aufschlag" }]} />
      {own && (
        <Field label="Eigener Aufschlag je Artikel (Euro)" hint="Ersetzt den allgemeinen Aufschlag – er kommt nicht dazu. 0 heißt: öffentlich zum Mitgliederpreis (Printful brutto).">
          <input value={amount} onChange={(event) => setAmount(event.target.value)} inputMode="decimal" className={`${INPUT} tabular-nums max-w-xs`} data-testid="shop-markup-amount" />
        </Field>
      )}
      {!view.editable && <p className="tls-type-small text-white/50" data-testid="shop-markup-locked">Veröffentlicht oder archiviert: den Aufschlag erst nach dem Zurückziehen ändern.</p>}
      <ReasonedButton id="shop-markup" label="Aufschlag speichern" busy={busy === "markup"} disabled={!valid || !changed || !view.editable}
        blockedHint={!view.editable ? "Erst zurückziehen (Schritt 5), dann den Aufschlag ändern." : !valid ? "Betrag in Euro bis 100 €, z. B. 2,50." : "Noch nichts geändert."}
        onSubmit={(reason) => run("markup", () => api.patch(`${BASE}/${product.id}`, { markup_cents: cents, reason }), "Aufschlag gespeichert.", { reload: true })} />
    </div>
  );
}

const PRICE_NOTE = "zzgl. Versand, genauer Betrag an der Kasse";

function hasCents(value) {
  return value !== null && value !== undefined;
}

function PricesStep({ view, busy, run }) {
  const offered = view.variants.filter((row) => row.active);
  const warnings = offered.filter((row) => row.price_warning);
  if (!offered.length) return <p className="tls-type-small text-white/55" data-testid="shop-step-prices">Erst Farben und Größen wählen (Schritt 2).</p>;
  // Eine veraltete Schätzung zählt als „geschätzt“: der Server nimmt dann keinen Katalog netto mehr (#2135).
  const estimated = offered.some((row) => hasCents(row.printful_gross_cents) || row.estimate_stale);
  const stale = offered.some((row) => row.estimate_stale);
  return (
    <div className="space-y-4" data-testid="shop-step-prices">
      <p className="tls-type-small text-white/55" data-testid="shop-prices-explain">
        Mitglieder zahlen, was der Verein an Printful zahlt – brutto: Ware, Versand und Steuer, ohne Aufschlag. Je Variante steht hier <b>Printful brutto</b> (Ware) aus der Kostenschätzung für ein Stück nach Österreich; daraus kommt der Mitgliederpreis. Der Versand gilt je Bestellung und wird an der Kasse für den ganzen Warenkorb geschätzt – im Shop steht beim Preis „{view.pricing?.note || PRICE_NOTE}“. Öffentlich: Printful brutto plus Aufschlag. <b>Katalog netto</b> ist nur ein Prüfwert.
      </p>
      {!estimated && (
        <p className="tls-type-small text-warn" data-testid="shop-prices-no-estimate">Noch keine Schätzung von Printful – bis dahin gilt der Katalog netto. Erst die Druckdateien erzeugen (Schritt 3), dann „Brutto bei Printful schätzen“.</p>
      )}
      {stale && (
        <p className="tls-type-small text-warn" data-testid="shop-prices-stale">Schätzung veraltet – erst „Brutto bei Printful schätzen“, dann übernehmen.</p>
      )}
      {warnings.length > 0 && (
        <div className="border border-warn/40 bg-warn/10 rounded-sm p-3 tls-type-small" role="alert" data-testid="shop-price-warnings">
          <div className="font-bold inline-flex items-center gap-2"><AlertTriangle className="w-4 h-4 text-warn" aria-hidden="true" /> Printful hat Preise geändert</div>
          <ul className="mt-1 tls-type-small space-y-0.5">
            {warnings.map((row) => <li key={row.id}>{row.display_label || row.label}: {money(row.price_warning.before_cents)} → {row.price_warning.stale ? "Schätzung veraltet – neu schätzen" : money(row.price_warning.after_cents)} (seit {formatWhen(row.price_warning.at)})</li>)}
          </ul>
          <p className="tls-type-small text-white/60 mt-1">Bestehende Bestellungen bleiben unverändert. Neue Preise gelten erst nach „Preise übernehmen“.</p>
        </div>
      )}
      <div className="tls-swipe">
        <table className="w-full tls-type-small tabular-nums" data-testid="shop-prices-table">
          <thead><tr className="text-left tls-type-small text-white/50">
            <th className="py-1 pr-3 font-normal">Variante</th><th className="py-1 pr-3 font-normal text-right">Printful brutto (Ware)</th>
            <th className="py-1 pr-3 font-normal text-right">Mitglieder</th><th className="py-1 pr-3 font-normal text-right">Versand AT (Beispiel)</th>
            <th className="py-1 pr-3 font-normal text-right">Öffentlich</th><th className="py-1 font-normal text-right">Katalog netto (Prüfwert)</th>
          </tr></thead>
          <tbody>
            {offered.map((row) => {
              // Veraltet: der erwartete Preis ist unbekannt - nie still der Katalog netto.
              const expected = row.estimate_stale ? null : hasCents(row.member_price_cents) ? row.member_price_cents : row.cost_cents;
              return (
                <tr key={row.id} className="border-t border-white/10" data-testid={`shop-price-${row.sku}`}>
                  <td className="py-1.5 pr-3">{row.display_label || row.label}{row.blocked_reason && <span className="block tls-type-small text-warn">{row.blocked_reason}</span>}</td>
                  <td className="py-1.5 pr-3 text-right whitespace-nowrap" data-testid={`shop-price-${row.sku}-gross`}>
                    {hasCents(row.printful_gross_cents) ? money(row.printful_gross_cents) : <span className="text-white/45">noch nicht geschätzt</span>}
                    {row.estimate_stale && <span className="block tls-type-small text-warn">Schätzung veraltet</span>}
                  </td>
                  <td className={`py-1.5 pr-3 text-right whitespace-nowrap font-bold ${row.price_cents !== expected ? "text-warn" : ""}`} data-testid={`shop-price-${row.sku}-member`}>{row.price_cents === null ? "nicht übernommen" : money(row.price_cents)}</td>
                  <td className="py-1.5 pr-3 text-right whitespace-nowrap text-white/70" data-testid={`shop-price-${row.sku}-shipping`}>{money(row.shipping_example_cents)}</td>
                  <td className="py-1.5 pr-3 text-right whitespace-nowrap">{money(row.price_cents === null ? row.suggested_public_cents : row.public_price_cents)}{row.price_cents === null ? " (Vorschlag)" : ""}</td>
                  <td className="py-1.5 text-right whitespace-nowrap text-white/60" data-testid={`shop-price-${row.sku}-catalog`}>
                    {money(row.cost_cents)}
                    {row.catalog_check && (
                      <span className="ml-1.5 inline-flex items-center gap-1 tls-type-small text-warn" title="Katalog und Schätzung liegen stark auseinander (mehr als 10 % und 1 €) – Druckflächen und Fläche im Grundpreis prüfen." data-testid={`shop-price-${row.sku}-check`}>
                        <AlertTriangle className="w-3.5 h-3.5" aria-hidden="true" /> prüfen
                      </span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" disabled={busy === "estimate" || view.product.status === "archived"}
          onClick={() => run("estimate", () => api.post(`${BASE}/${view.product.id}/prices/estimate`, {}), (next) => next.result?.detail || "Brutto geschätzt.")}
          className="tls-btn tls-btn--secondary min-h-10 px-4 tls-type-label rounded-sm inline-flex items-center gap-1.5 disabled:opacity-40" data-testid="shop-prices-estimate">
          <RefreshCw className={`w-3.5 h-3.5 ${busy === "estimate" ? "motion-safe:animate-spin" : ""}`} aria-hidden="true" /> Brutto bei Printful schätzen
        </button>
        <span className="tls-type-small text-white/45">Ändert keinen Preis – übernommen wird erst mit „Preise übernehmen“.</span>
      </div>
      <ReasonedButton id="shop-prices" label="Preise übernehmen" busy={busy === "prices"} disabled={view.product.status === "archived"} blockedHint="Archiviert: erst wieder als Entwurf öffnen."
        hint="Übernimmt Printful brutto als Mitgliederpreis (ohne Schätzung den Katalog netto) und beendet Preiswarnungen."
        onSubmit={(reason) => run("prices", () => api.post(`${BASE}/${view.product.id}/prices/accept`, { reason }), "Preise übernommen.")} />
      <MarkupForm key={`${view.pricing.source}-${view.pricing.product_markup_cents}`} view={view} busy={busy} run={run} />
    </div>
  );
}

// ---------------------------------------------------------------- Schritt 5: Prüfen und Stand

const STATUS_ACTIONS = {
  reviewed: { label: "Als geprüft markieren", variant: "primary" },
  active: { label: "Veröffentlichen", variant: "primary" },
  draft: { label: "Zurück auf Entwurf", variant: "secondary" },
  archived: { label: "Archivieren", variant: "quiet" },
};

function PublishStep({ view, busy, run }) {
  const { check, product } = view;
  return (
    <div className="space-y-4" data-testid="shop-step-publish">
      <ul className="space-y-2" data-testid="shop-check">
        {check.items.map((item) => (
          <li key={item.key} className="flex items-start gap-2 tls-type-small" data-testid={`shop-check-${item.key}`} data-state={item.state}>
            <CheckIcon state={item.state} />
            <div><div className="font-bold">{item.label}{!item.for_review && <span className="ml-2 tls-type-small font-normal text-white/50">vor dem Veröffentlichen</span>}</div><div className="tls-type-small text-white/60">{item.detail}</div></div>
          </li>
        ))}
      </ul>
      <div className="space-y-3 border-t border-white/10 pt-3">
        {view.transitions.map((status) => {
          const action = STATUS_ACTIONS[status];
          const blocked = (status === "reviewed" && !check.review_ready) || (status === "active" && !check.publish_ready);
          const label = status === "draft" && product.status === "archived" ? "Wieder als Entwurf öffnen" : status === "draft" && product.status === "active" ? "Zurückziehen" : action.label;
          return (
            <div key={status} data-testid={`shop-status-${status}`}>
              <ReasonedButton id={`shop-status-${status}`} label={label} variant={action.variant} busy={busy === `status-${status}`} disabled={blocked}
                required={status === "active"}
                blockedHint={status === "active" ? "Noch nicht veröffentlichbar: erst wenn alle Punkte bestanden sind – auch die Mockup-Prüfung (#1710)." : "Noch nicht geprüft: erst wenn alle Punkte außer den Mockups bestanden sind."}
                hint={blocked ? (status === "active" ? "Erst wenn alle Punkte bestanden sind – auch die Mockup-Prüfung (#1710)." : "Erst wenn alle Punkte außer den Mockups bestanden sind.") : status === "active" ? "Veröffentlichen geht live – dafür ist der Grund Pflicht." : null}
                onSubmit={(reason) => run(`status-${status}`, () => api.post(`${BASE}/${product.id}/status`, { status, reason }), `Stand: ${view.labels.statuses[status]}.`)} />
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- Editor

function stepState(step, view) {
  const items = view.check.items.filter((item) => step.checks.includes(item.key));
  if (items.every((item) => item.ok)) return items.some((item) => item.state === "warn") ? "warn" : "ok";
  return items.some((item) => item.state === "open") && items.every((item) => item.ok || item.state === "open") ? "open" : "failed";
}

function SyncLine({ view, busy, run }) {
  const sync = view.sync;
  if (!view.product.printful) return null;
  return (
    <div className="flex flex-wrap items-center gap-3 tls-type-small" data-testid="shop-sync">
      <span className={sync && !sync.ok ? "text-warn" : sync?.warning ? "text-warn" : "text-white/60"} data-state={sync?.warning ? "warn" : undefined}>
        {!sync ? "Noch nicht abgeglichen."
          : sync.ok ? `Abgleich ${formatWhen(sync.at)}: ${sync.detail}`
            : `Abgleich gescheitert (${formatWhen(sync.at)}): ${sync.detail} Stand vom ${sync.last_ok_at ? formatWhen(sync.last_ok_at, { relative: false }) : "–"}.`}
      </span>
      <button type="button" disabled={busy === "sync"} onClick={() => run("sync", () => api.post(`${BASE}/${view.product.id}/sync`, {}), (next) => (next.result?.ok ? "Mit Printful abgeglichen." : "Printful nicht erreichbar – letzter Stand bleibt."))}
        className="tls-btn tls-btn--secondary min-h-9 px-3 tls-type-label rounded-sm inline-flex items-center gap-1.5 disabled:opacity-40" data-testid="shop-sync-run">
        <RefreshCw className={`w-3.5 h-3.5 ${busy === "sync" ? "motion-safe:animate-spin" : ""}`} aria-hidden="true" /> Mit Printful abgleichen
      </button>
    </div>
  );
}

function ProductEditor({ productId }) {
  const [view, setView] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [step, setStep] = useState("product");

  const load = useCallback(() => api.get(`${BASE}/${productId}`).then(({ data }) => { setView(data); setError(""); })
    .catch((failure) => setError(formatRequestError(failure, "Das Produkt lässt sich gerade nicht laden."))), [productId]);
  useEffect(() => { load(); }, [load]);

  const run = useCallback(async (key, request, success, { reload = false } = {}) => {
    setBusy(key);
    try {
      const { data } = await request();
      if (reload) await load(); else setView(data);
      toast.success(typeof success === "function" ? success(data) : success);
      return true;
    } catch (failure) {
      toast.error(formatRequestError(failure, "Das hat nicht geklappt."));
      return false;
    } finally {
      setBusy("");
    }
  }, [load]);

  const states = useMemo(() => (view ? Object.fromEntries(STEPS.map((item) => [item.key, stepState(item, view)])) : {}), [view]);
  if (error) return <Shell><div className="border border-warn/40 bg-warn/10 rounded-sm p-4 tls-type-small" data-testid="shop-product-error">{error}</div></Shell>;
  if (!view) return <Shell><div className="tls-type-small text-white/45" role="status">Lade Produkt …</div></Shell>;
  const { product, labels } = view;
  const current = STEPS.findIndex((item) => item.key === step);
  return (
    <Shell>
      <Link to={BASE} className="inline-flex items-center gap-1.5 tls-type-small text-white/60 hover:text-white min-h-8"><ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" /> Alle Produkte</Link>
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="tls-type-section" data-testid="shop-product-title">{product.title}</h2>
        <StatusBadge status={product.status} labels={labels.statuses} testId="shop-product-status" />
        <span className="tls-type-small text-white/55">{labels.visibilities[product.visibility]} · Personalisierung: {labels.personalizations[product.personalization || "none"]}</span>
      </div>
      {!view.editable && <p className="tls-type-small text-warn" data-testid="shop-product-locked">{product.status === "active" ? "Veröffentlicht: zum Ändern des Aufbaus erst zurückziehen (Schritt 5)." : "Archiviert: bleibt für Bestellungen lesbar. Zum Ändern wieder als Entwurf öffnen."}</p>}
      <SyncLine view={view} busy={busy} run={run} />

      <nav aria-label="Schritte" data-testid="shop-steps">
        <ol className="grid gap-2 sm:grid-cols-5">
          {STEPS.map((item, index) => (
            <li key={item.key}>
              <button type="button" onClick={() => setStep(item.key)} aria-current={step === item.key ? "step" : undefined}
                className={`w-full min-h-12 text-left px-3 py-2 border rounded-sm tls-type-small transition-colors duration-150 inline-flex items-center gap-2 ${step === item.key ? "border-brand bg-brand/10" : "border-white/10 hover:border-white/30"}`}
                data-testid={`shop-step-${item.key}`} data-state={states[item.key]}>
                <CheckIcon state={states[item.key]} />
                <span><span className="text-white/45 tabular-nums mr-1">{index + 1}.</span>{item.label}</span>
              </button>
            </li>
          ))}
        </ol>
      </nav>

      {step === "product" && (
        <>
          <Section title="Grunddaten" icon={Package} testId="shop-section-basics"><BasicsForm view={view} busy={busy} run={run} /></Section>
          <Section title="Printful-Produkt" icon={ShoppingBag} testId="shop-section-printful"><PrintfulStep view={view} busy={busy} run={run} /></Section>
        </>
      )}
      {step === "offer" && (
        <>
          <Section title="Farben und Größen" testId="shop-section-offer"><OfferStep key={offerKey(product)} view={view} busy={busy} run={run} /></Section>
          <Section title="Größentabelle" testId="shop-section-size-chart">
            <SizeChartForm key={JSON.stringify([product.size_chart || null, product.offer?.sizes || []])} view={view} busy={busy} run={run} ReasonedButton={ReasonedButton} />
          </Section>
        </>
      )}
      {step === "designs" && (
        <>
          <Section title="Druckflächen" testId="shop-section-layout"><LayoutStep key={layoutKey(view)} view={view} busy={busy} run={run} ReasonedButton={ReasonedButton} ChoiceGroup={ChoiceGroup} /></Section>
        </>
      )}
      {step === "prices" && <Section title="Preise" testId="shop-section-prices"><PricesStep view={view} busy={busy} run={run} /></Section>}
      {step === "publish" && (
        <>
          <Section title="Bilder und Mockups" testId="shop-section-gallery"><ShopGallery productId={product.id} onChanged={load} /></Section>
          <Section title="Prüfen und veröffentlichen" testId="shop-section-publish"><PublishStep view={view} busy={busy} run={run} /></Section>
        </>
      )}

      {/* Version vergleichen (#1707): neu geladen, sobald sich Aufbau oder Preise ändern. */}
      <ShopVersionCompare productId={product.id} version={`${product.version}|${(view.variants || []).map((item) => item.price_cents ?? "").join(",")}`} />

      <div className="flex justify-between gap-2">
        <button type="button" disabled={current <= 0} onClick={() => setStep(STEPS[current - 1].key)} className="tls-btn tls-btn--quiet min-h-10 px-4 tls-type-label rounded-sm disabled:opacity-30" data-testid="shop-step-back">Zurück</button>
        <button type="button" disabled={current >= STEPS.length - 1} onClick={() => setStep(STEPS[current + 1].key)} className="tls-btn tls-btn--secondary min-h-10 px-4 tls-type-label rounded-sm disabled:opacity-30" data-testid="shop-step-next">Weiter</button>
      </div>
    </Shell>
  );
}

export default function AdminShopProductsPage() {
  const { productId } = useParams();
  return productId ? <ProductEditor key={productId} productId={productId} /> : <ProductList />;
}
