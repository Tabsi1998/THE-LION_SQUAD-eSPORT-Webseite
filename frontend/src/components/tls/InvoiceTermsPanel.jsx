import { useEffect, useState } from "react";
import { api } from "@/lib/api";

// Rechnungskonditionen (#370): Zahlungsziel, Zahlungsart und Bankkonto für jeden Beleg aus der
// Website. Die Listen kommen aus Dolibarr; darf der Website-Benutzer eine nicht lesen, wird die
// Nummer getippt (sie steht in Dolibarr in der Adresszeile des Eintrags, „id=…“). Ohne alle drei
// bleibt jeder Beleg Entwurf - auch wenn „gleich freigeben“ an ist. Dazu die Sprache der Rechnungs-PDFs (#840): ohne
// Angabe nähme Dolibarr die Vorgabe des Website-Benutzers, bei „automatisch“ käme ein englisches PDF heraus. Gleich unter dem
// Bankkonto der Schalter „Zahlungs-QR-Code bei Rechnungen“ (#1244) mit dem Stand: erscheint er, und wenn nicht, warum.

const DEFAULT_LANG = "de_AT";
const FALLBACK_LANGS = [{ code: DEFAULT_LANG, label: "Deutsch (Österreich)" }];

const FIELDS = [
  { key: "payment_term_id", setting: "invoice_payment_term_id", list: "terms", label: "Zahlungsziel", hint: "Vorgabe des Vereins: 30 Tage" },
  { key: "payment_mode_id", setting: "invoice_payment_mode_id", list: "modes", label: "Zahlungsart", hint: "Vorgabe des Vereins: Banküberweisung" },
  { key: "bank_account_id", setting: "invoice_bank_account_id", list: "accounts", label: "Bankkonto", hint: "das Girokonto des Vereins" },
];
// Zahlungsziel nur für Shop-Rechnungen (#1717): eigenes Feld, Event- und Turnierrechnungen behalten ihr Ziel. Ohne bleibt
// jede Shop-Rechnung Entwurf. Gespeichert wird es nur, wenn es sich geändert hat.
const SHOP_FIELD = { key: "shop_payment_term_id", setting: "invoice_shop_payment_term_id", list: "terms", label: "Zahlungsziel Shop", hint: "Vorgabe: 14 Tage wie an der Kasse – ohne bleibt jede Shop-Rechnung Entwurf" };
// Startgeld vor Ort (#2869): bar gebucht auf das Kassakonto, Karte auf das Konto für Kartenzahlungen (ohne Angabe das
// Bankkonto oben). Ohne Kassakonto bleibt eine Barzahlung vor Ort ohne Beleg, bis es eingetragen ist.
const ONSITE_FIELDS = [
  { key: "onsite_cash_account_id", setting: "onsite_cash_account_id", list: "accounts", label: "Kassakonto (Startgeld bar)", hint: "Dolibarr-Konto der Art „Kasse“ – Barzahlungen vor Ort" },
  { key: "onsite_card_account_id", setting: "onsite_card_account_id", list: "accounts", label: "Konto für Kartenzahlungen", hint: "leer = das Bankkonto oben" },
];

// Die Listen holt das Feld je nach Seite: Dolibarr → Verbindung (System) oder Finanzübersicht → Rechnungsangaben (#1358).
export function InvoiceTermsPanel({ terms, connected, busy, onSave, optionsUrl = "/admin/dolibarr/invoice-options", saveLabel = "Konditionen speichern" }) {
  const [options, setOptions] = useState(null);
  const [draft, setDraft] = useState(() => valuesOf(terms));
  const savedLang = terms?.pdf_lang ?? DEFAULT_LANG;
  const [lang, setLang] = useState(savedLang);
  // Nur geänderte Werte setzen den Entwurf zurück - `terms` kommt bei jedem Laden als neues Objekt (#937).
  const termId = terms?.payment_term_id;
  const modeId = terms?.payment_mode_id;
  const accountId = terms?.bank_account_id;
  useEffect(() => {
    setDraft(valuesOf({ payment_term_id: termId, payment_mode_id: modeId, bank_account_id: accountId }));
  }, [termId, modeId, accountId]);
  useEffect(() => { setLang(savedLang); }, [savedLang]);
  const savedShopTerm = terms?.shop_payment_term_id ? String(terms.shop_payment_term_id) : "";
  const [shopTerm, setShopTerm] = useState(savedShopTerm);
  useEffect(() => { setShopTerm(savedShopTerm); }, [savedShopTerm]);
  const savedCash = terms?.onsite_cash_account_id ? String(terms.onsite_cash_account_id) : "";
  const savedCard = terms?.onsite_card_account_id ? String(terms.onsite_card_account_id) : "";
  const [onsite, setOnsite] = useState({ onsite_cash_account_id: savedCash, onsite_card_account_id: savedCard });
  useEffect(() => { setOnsite({ onsite_cash_account_id: savedCash, onsite_card_account_id: savedCard }); }, [savedCash, savedCard]);
  const onsiteChanged = ONSITE_FIELDS.filter((field) => onsite[field.key] !== (field.key === "onsite_cash_account_id" ? savedCash : savedCard));
  // Zahlungs-QR-Code (#1244): Vorgabe an. Ob er erscheint, hängt am gespeicherten Konto - nach dem Umschalten oder einem
  // neuen Konto liest die Seite den Stand neu.
  const qrOn = terms?.payment_qr !== false;
  useEffect(() => {
    if (!connected) { setOptions(null); return; }
    api.get(optionsUrl).then(({ data }) => setOptions(data)).catch(() => setOptions({
      available: false, terms: null, modes: null, accounts: null, suggested: {},
      // Ohne Antwort kein ewiges „Prüfe das Konto …“ - der Stand sagt, dass er fehlt.
      payment_qr: { enabled: qrOn, ready: false, reason: "unavailable", reason_text: "Der Stand ließ sich gerade nicht laden – Seite später neu laden.", account: null },
    }));
  }, [connected, optionsUrl, qrOn, accountId]);

  const termsDirty = FIELDS.some((field) => String(draft[field.key] || "") !== String(terms?.[field.key] || ""));
  const shopDirty = shopTerm !== savedShopTerm;
  const dirty = termsDirty || lang !== savedLang || shopDirty || onsiteChanged.length > 0;
  // Solange die Listen aus Dolibarr unterwegs sind, steht ein gesperrtes Auswahlfeld da - nicht das Feld für die Nummer
  // von Hand: das wurde sonst nach dem Laden unter dem Finger zur Auswahl getauscht, Getipptes inklusive.
  const listsLoading = Boolean(connected) && options === null;
  const suggested = options?.suggested || {};
  const canSuggest = FIELDS.some((field) => suggested[field.key] && !draft[field.key]);
  const complete = FIELDS.every((field) => Number(draft[field.key]) > 0);
  const save = () => onSave({
    ...Object.fromEntries(FIELDS.map((field) => [field.setting, Number(draft[field.key]) > 0 ? Number(draft[field.key]) : 0])),
    ...(shopDirty ? { [SHOP_FIELD.setting]: Number(shopTerm) > 0 ? Number(shopTerm) : 0 } : {}),
    ...Object.fromEntries(onsiteChanged.map((field) => [field.setting, Number(onsite[field.key]) > 0 ? Number(onsite[field.key]) : 0])),
    invoice_pdf_lang: lang,
  });
  const fieldInput = (field, value, setValue) => {
    const list = options?.[field.list];
    if (listsLoading) {
      return (
        <select disabled value="" onChange={() => {}} aria-busy="true" className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm opacity-60" data-testid={`invoice-terms-${field.key}`}>
          <option value="">Liste lädt …</option>
        </select>
      );
    }
    if (Array.isArray(list) && list.length) {
      return (
        <select value={value || ""} onChange={(ev) => setValue(ev.target.value)} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm" data-testid={`invoice-terms-${field.key}`}>
          <option value="">– bitte wählen –</option>
          {list.map((item) => <option key={item.id} value={item.id}>{item.label}{item.code ? ` (${item.code})` : ""}</option>)}
        </select>
      );
    }
    return <input value={value || ""} onChange={(ev) => setValue(ev.target.value.replace(/\D/g, ""))} inputMode="numeric" placeholder="Nummer aus Dolibarr" className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm" data-testid={`invoice-terms-${field.key}`} />;
  };

  return (
    <div className="border border-white/10 rounded-sm p-3 space-y-3" data-testid="invoice-terms">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="tls-type-label text-white/70">Rechnungskonditionen</div>
        <span className={`tls-type-label ${terms?.complete ? "text-ok" : "text-warn"}`} data-testid="invoice-terms-state">
          {terms?.complete ? "vollständig" : "unvollständig – Belege bleiben Entwurf"}
        </span>
      </div>
      <p className="tls-type-small text-white/55">Stehen an jedem Beleg, den die Website anlegt. Die Listen kommen aus Dolibarr.</p>
      {options?.available && options.accounts === null && (
        <div className="border border-warn/40 bg-warn/5 rounded-sm p-3 tls-type-small space-y-1.5" data-testid="invoice-terms-accounts-help">
          <div className="font-bold text-warn">Die Kontenliste ist nicht lesbar – dem Website-Benutzer fehlt in Dolibarr das Recht „Bankkonten einsehen“.</div>
          <div className="text-white/70"><strong>Weg 1 (empfohlen):</strong> Dolibarr → Start → Benutzer &amp; Gruppen → Website-Benutzer → Reiter „Rechte“ → Modul „Banken/Kassen“ → „Bankkonten einsehen“ anhaken. Danach diese Seite neu laden – das Konto steht dann zur Auswahl.</div>
          <div className="text-white/70"><strong>Weg 2 (Nummer von Hand):</strong> Dolibarr → Bank/Kasse → Konten → das Girokonto anklicken. In der Adresszeile des Browsers steht „card.php?id=<strong>3</strong>“ – diese Zahl unten eintragen.</div>
        </div>
      )}
      <div className="grid sm:grid-cols-3 gap-3">
        {FIELDS.map((field) => (
          <label key={field.key} className="tls-type-small">
            <div className="uppercase tracking-widest text-white/45 font-bold mb-1">{field.label}</div>
            {fieldInput(field, draft[field.key], (value) => setDraft((current) => ({ ...current, [field.key]: value })))}
            <div className="mt-1 text-white/40">{field.hint}</div>
          </label>
        ))}
      </div>
      <label className="block tls-type-small max-w-xs">
        <div className="uppercase tracking-widest text-white/45 font-bold mb-1">{SHOP_FIELD.label}</div>
        {fieldInput(SHOP_FIELD, shopTerm, setShopTerm)}
        <div className="mt-1 text-white/40">{SHOP_FIELD.hint}</div>
      </label>
      <div className="grid sm:grid-cols-2 gap-3" data-testid="invoice-terms-onsite">
        {ONSITE_FIELDS.map((field) => (
          <label key={field.key} className="tls-type-small">
            <div className="uppercase tracking-widest text-white/45 font-bold mb-1">{field.label}</div>
            {fieldInput(field, onsite[field.key], (value) => setOnsite((current) => ({ ...current, [field.key]: value })))}
            <div className="mt-1 text-white/40">{field.hint}</div>
          </label>
        ))}
      </div>
      <PaymentQrSetting on={qrOn} state={connected ? options?.payment_qr : null} connected={connected} loading={listsLoading} busy={busy} onSave={onSave} />
      <label className="block tls-type-small max-w-xs">
        <div className="uppercase tracking-widest text-white/45 font-bold mb-1">Sprache der Rechnungs-PDFs</div>
        <select value={lang} onChange={(ev) => setLang(ev.target.value)} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm" data-testid="invoice-terms-pdf-lang">
          {(terms?.pdf_langs?.length ? terms.pdf_langs : FALLBACK_LANGS).map((option) => <option key={option.code || "dolibarr"} value={option.code}>{option.label}</option>)}
        </select>
        <div className="mt-1 text-white/40">Dolibarr erzeugt jedes Rechnungs-PDF gleich beim Freigeben – in dieser Sprache.</div>
      </label>
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={!!busy || !dirty} onClick={save} data-testid="invoice-terms-save" className="tls-btn tls-btn--primary px-4 py-2 tls-type-label rounded-sm disabled:opacity-40">{saveLabel}</button>
        {canSuggest && (
          <button type="button" disabled={!!busy} onClick={() => setDraft((current) => Object.fromEntries(FIELDS.map((field) => [field.key, current[field.key] || (suggested[field.key] ? String(suggested[field.key]) : "")])))} data-testid="invoice-terms-suggest" className="px-4 py-2 border border-white/15 text-white/70 tls-type-label rounded-sm">
            Vorschlag übernehmen (30 Tage, Überweisung{suggested.bank_account_id ? ", Konto" : ""})
          </button>
        )}
        {termsDirty && !complete && <span className="tls-type-small text-warn self-center">Erst mit allen drei Angaben werden Belege automatisch freigegeben.</span>}
      </div>
    </div>
  );
}

// „Zahlungs-QR-Code bei Rechnungen“ (#1244): beim Bankkonto, aus dem der Code entsteht. Gespeichert wird sofort; darunter
// steht, ob der Code gerade erscheint - mit Kontoinhaber, gekürzter IBAN und BIC - oder warum nicht.
function PaymentQrSetting({ on, state, connected, loading, busy, onSave }) {
  const toggle = (event) => {
    const next = event.target.checked;
    onSave({ invoice_payment_qr: next }, next
      ? "Zahlungs-QR-Code eingeschaltet."
      : "Zahlungs-QR-Code ausgeschaltet – offene Rechnungen zeigen nur „Bezahlen“.");
  };
  let tone = "text-white/45";
  let text = "";
  if (!connected) text = "Erscheint erst mit angebundenem Dolibarr – Kontoinhaber, IBAN und BIC kommen aus dem gewählten Konto.";
  else if (loading || !state) text = "Prüfe das Konto in Dolibarr …";
  else if (state.ready) {
    tone = "text-ok";
    text = `Erscheint bei offenen Rechnungen: ${[state.account?.name, state.account?.iban, state.account?.bic].filter(Boolean).join(" · ")}`;
  } else if (state.reason === "off") text = state.reason_text;
  else {
    tone = "text-warn";
    text = `Erscheint gerade nicht – nur „Bezahlen“: ${state.reason_text}`;
  }
  return (
    <div className="border-t border-white/10 pt-3 space-y-1.5" data-testid="invoice-terms-payment-qr">
      <label className="flex items-start gap-2 tls-type-small">
        <input type="checkbox" className="mt-0.5" checked={on} disabled={!!busy} onChange={toggle} data-testid="invoice-terms-payment-qr-toggle" />
        <span>
          Zahlungs-QR-Code bei Rechnungen
          <span className="block text-white/45">Offene Rechnungen zeigen neben „Bezahlen“ die Bankdaten des Kontos oben zum Kopieren und einen QR-Code für „Zahlen mit Code“ in der Banking-App – mit Betrag und Rechnungsnummer.</span>
        </span>
      </label>
      <div className={`tls-type-small pl-6 ${tone}`} role="status" data-testid="invoice-terms-payment-qr-state">{text}</div>
    </div>
  );
}

function valuesOf(terms) {
  return Object.fromEntries(FIELDS.map((field) => [field.key, terms?.[field.key] ? String(terms[field.key]) : ""]));
}
