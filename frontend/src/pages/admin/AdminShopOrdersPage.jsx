import { useCallback, useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { AlertTriangle, ArrowLeft, Download, ExternalLink, FileImage, History, MessageCircleQuestion, Package, ReceiptText, StickyNote } from "lucide-react";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { LazyImg } from "@/components/tls/LazyImg";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { api, formatRequestError, resolveMediaUrl } from "@/lib/api";
import { wordFor } from "@/lib/adminWords";
import { formatCents } from "@/lib/billing";
import { formatWhen } from "@/lib/datetime";
import { exportFilename, filtersFromSearch, orderParams, periodBackwards } from "@/lib/shopOrders";
import { viennaDay } from "@/lib/vienna";
import ShopTabs from "./ShopTabs";
import { ReasonedButton } from "./ShopReasonedButton";
import { ClubShirtList } from "./ShopClubShirts";

// Bestellübersicht des Shops (#1723) - Verwaltung → Finanzen → Shop → Bestellungen. Die Liste zeigt keine Anschriften
// und keine Namen; die stehen nur in der Einzelansicht, und jeder Abruf dort steht im Protokoll. Stände ändert nur die
// Statusmaschine am Server: die Seite bietet an, was der Server als Aktion liefert, immer mit Grund und gelesener Version.

const BASE = "/admin/shop/orders";
const INPUT = "mt-1 w-full min-h-10 bg-black/40 border border-white/15 rounded-sm px-3 tls-type-small focus:border-brand outline-none";
const QUICK_ORDER = ["release", "failed", "review", "held"];
// Bis die Antwort da ist, dieselben Wörter wie der Server (QUICK_LABELS in services/shop_order_admin.py).
const QUICK_WORDS = { release: "wartet auf Freigabe", failed: "Fehler", review: "Prüffall", held: "angehalten" };
const QUICK_TONES = { release: "text-brand", failed: "text-warn", review: "text-honor", held: "text-warn" };
const EVENT_LABELS = {
  "order.placed": "Bestellung angelegt",
  "order.status": "Stand geändert",
  "order.note": "Notiz",
  "order.attention_resolved": "Markierung erledigt",
  "order.precheck": "Vorab-Prüfung",
  "order.shipping_fallback": "Versand mit Ersatzpauschale",
  "order.query": "Rückfrage an den Käufer",
  "order.attention": "Markierung",
  "order.price_check_blocked": "Preis nicht prüfbar",
  "order.payment_reminder": "Zahlungserinnerung",
};

function Section({ title, icon: Icon, children, testId }) {
  return (
    <section className="border border-white/10 bg-surface-1 rounded-sm p-4 space-y-3" data-testid={testId}>
      <h2 className="tls-type-label text-white/70 inline-flex items-center gap-2">
        {Icon && <Icon className="w-3.5 h-3.5 text-white/50" aria-hidden="true" />} {title}
      </h2>
      {children}
    </section>
  );
}

function Select({ label, value, onChange, options, testId }) {
  return (
    <label className="block tls-type-small min-w-0">
      <span className="text-white/70">{label}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)} className={INPUT} data-testid={testId}>
        <option value="">alle</option>
        {options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
      </select>
    </label>
  );
}

function OrderList() {
  const location = useLocation();
  const navigate = useNavigate();
  const [filters, setFilters] = useState(() => filtersFromSearch(location.search));
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [exporting, setExporting] = useState(false);
  const backwards = periodBackwards(filters);

  const load = useCallback(async () => {
    if (periodBackwards(filters)) return;
    try {
      const { data: next } = await api.get(BASE, { params: orderParams(filters) });
      setData(next);
      setError("");
    } catch (err) {
      setError(formatRequestError(err, "Bestellungen konnten nicht geladen werden."));
    }
  }, [filters]);

  useEffect(() => { load(); }, [load]);

  const set = (key, value) => {
    const next = { ...filters, [key]: value };
    setFilters(next);
    const search = new URLSearchParams(orderParams(next)).toString();
    navigate({ search: search ? `?${search}` : "" }, { replace: true });
  };

  const download = async () => {
    if (exporting || backwards) return;
    setExporting(true);
    try {
      const { data: file, headers } = await api.get(`${BASE}/export.csv`, { params: orderParams(filters), responseType: "blob" });
      const url = URL.createObjectURL(file);
      const link = document.createElement("a");
      link.href = url;
      link.download = exportFilename(viennaDay(new Date()), filters);
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      const rows = Number(headers?.["x-export-rows"]);
      toast.success(Number.isFinite(rows) ? `Export erstellt: ${rows === 1 ? "1 Bestellung" : `${rows} Bestellungen`}.` : "Export erstellt.");
    } catch (err) {
      toast.error(formatRequestError(err, "Der Export hat nicht geklappt."));
    } finally {
      setExporting(false);
    }
  };

  const labels = data?.status_labels || {};
  const quickLabels = data?.quick_labels || {};
  const orders = data?.orders || [];

  return (
    <div className="mt-5 space-y-4" data-testid="shop-orders">
      <div className="flex flex-wrap gap-2" role="group" aria-label="Schnellfilter">
        {QUICK_ORDER.map((key) => {
          const active = filters.quick === key;
          return (
            <button key={key} type="button" aria-pressed={active} onClick={() => set("quick", active ? "" : key)}
              className={`tls-btn tls-btn--${active ? "primary" : "quiet"} min-h-10 px-3 rounded-sm tls-type-label inline-flex items-center gap-2`}
              data-testid={`shop-orders-quick-${key}`}>
              {wordFor(quickLabels, key, QUICK_WORDS[key])}
              <span className={`tabular-nums ${active ? "" : QUICK_TONES[key]}`}>{data?.quick?.[key] ?? "–"}</span>
            </button>
          );
        })}
        <button type="button" disabled={!data || exporting || backwards} onClick={download}
          className="tls-btn tls-btn--secondary min-h-10 px-3 rounded-sm tls-type-label inline-flex items-center gap-2 ml-auto disabled:opacity-40"
          data-testid="shop-orders-csv">
          <Download className="w-3.5 h-3.5" aria-hidden="true" /> {exporting ? "Export läuft …" : "CSV für den Kassier"}
        </button>
      </div>

      <div className="grid gap-3 grid-cols-2 md:grid-cols-3 xl:grid-cols-6">
        <Select label="Stand" value={filters.status} onChange={(value) => set("status", value)} options={Object.entries(labels)} testId="shop-orders-status" />
        <label className="block tls-type-small">
          <span className="text-white/70">Von</span>
          <input type="date" value={filters.from} onChange={(event) => set("from", event.target.value)} className={INPUT} data-testid="shop-orders-from" />
        </label>
        <label className="block tls-type-small">
          <span className="text-white/70">Bis</span>
          <input type="date" value={filters.to} onChange={(event) => set("to", event.target.value)} className={INPUT} data-testid="shop-orders-to" />
        </label>
        <Select label="Art des Kaufs" value={filters.buyer_kind} onChange={(value) => set("buyer_kind", value)} options={Object.entries(data?.buyer_kind_labels || {})} testId="shop-orders-buyer" />
        <Select label="Produkt" value={filters.product} onChange={(value) => set("product", value)} options={(data?.products || []).map((p) => [p.id, p.title])} testId="shop-orders-product" />
        <Select label="Quelle" value={filters.source} onChange={(value) => set("source", value)} options={Object.entries(data?.source_labels || {})} testId="shop-orders-source" />
      </div>
      {backwards && <p role="alert" className="tls-type-small text-warn" data-testid="shop-orders-backwards">Der Zeitraum beginnt nach seinem Ende.</p>}
      {error && <p role="alert" className="tls-type-small text-warn" data-testid="shop-orders-error">{error}</p>}

      {data && !orders.length && <p className="tls-type-small text-white/55" data-testid="shop-orders-empty">Keine Bestellung in dieser Auswahl.</p>}
      {orders.length > 0 && (
        <div className="tls-swipe pb-0 border border-white/10 rounded-sm">
          <table className="w-full tls-type-small" data-testid="shop-orders-table">
            <thead className="text-left text-white/50">
              <tr>
                <th className="px-3 py-2 font-normal">Bestellung</th>
                <th className="px-3 py-2 font-normal">Angelegt</th>
                <th className="px-3 py-2 font-normal">Stand</th>
                <th className="px-3 py-2 font-normal">Kauf</th>
                <th className="px-3 py-2 font-normal text-right">Gesamt</th>
                <th className="px-3 py-2 font-normal">Rechnung</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((row) => (
                <tr key={row.id} className="border-t border-white/5" data-testid={`shop-order-row-${row.id}`}>
                  <td className="px-3 py-2">
                    <Link to={`${BASE}/${row.id}`} className="text-white hover:text-brand font-bold" data-testid={`shop-order-open-${row.id}`}>{row.number}</Link>
                    {row.attention && (
                      <span className="block text-warn inline-flex items-center gap-1" data-testid={`shop-order-attention-${row.id}`}>
                        <AlertTriangle className="w-3 h-3" aria-hidden="true" /> {row.attention.held ? "angehalten" : "Markierung"}
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-white/70">{formatWhen(row.created_at)}</td>
                  <td className="px-3 py-2">{row.status_label}</td>
                  <td className="px-3 py-2 text-white/70">{wordFor(data.buyer_kind_labels, row.buyer_kind)}{row.source !== "buyer" ? ` · ${wordFor(data.source_labels, row.source)}` : ""}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{formatCents(row.total_cents, row.currency)}</td>
                  <td className="px-3 py-2 text-white/70">{row.invoice_ref || "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {orders.length >= (data?.limit || Infinity) && (
        <p className="tls-type-small text-white/45">Es werden die neuesten {data.limit} gezeigt – bitte die Auswahl eingrenzen.</p>
      )}
    </div>
  );
}

function Address({ title, address }) {
  if (!address) return null;
  return (
    <div className="tls-type-small text-white/80">
      <div className="tls-type-label text-white/45">{title}</div>
      <div>{address.name || address.recipient}</div>
      {address.company && <div>{address.company}</div>}
      <div>{address.street}</div>
      <div>{[address.zip, address.city].filter(Boolean).join(" ")} {address.country}</div>
    </div>
  );
}

// Das Bild zur Position (#1723): mit Gamertag das Mockup, das der Käufer vor dem Bestellen bestätigt hat; sonst die
// Bilder des Produkts in der Farbe - die zeigen den Stand von heute, nicht den beim Bestellen.
const MOCKUP_NOTE = {
  gamertag: "Mockup mit Gamertag – so hat es der Käufer vor dem Bestellen bestätigt.",
  standard: "Produktbild in dieser Farbe (aktueller Stand, nicht der beim Bestellen).",
};

function ItemMockup({ item }) {
  const mockup = item.mockup;
  if (!mockup) return null;
  return (
    <div className="mt-2" data-testid={`shop-order-mockup-${item.position}`}>
      {mockup.views.length ? (
        <ul className="flex flex-wrap gap-2">
          {mockup.views.map((view) => (
            <li key={view.id || view.view}>
              <a href={resolveMediaUrl(view.src)} target="_blank" rel="noreferrer" className="block rounded-sm border border-white/10 bg-[#0d0d0d] hover:border-white/30">
                <LazyImg src={view.src} srcSet={view.srcset} sizes="128px" width={128} height={128}
                  alt={`${item.product_title}, ${view.view_label || "Ansicht"}${mockup.kind === "gamertag" ? ", mit Gamertag" : ""}`}
                  className="h-32 w-32 object-contain" />
                <span className="block px-1 pb-1 text-center tls-type-small text-white/55">{view.view_label || "Ansicht"}</span>
              </a>
            </li>
          ))}
        </ul>
      ) : null}
      <p className="mt-1 tls-type-small text-white/55">
        {mockup.views.length ? MOCKUP_NOTE[mockup.kind] : "Kein Bild vorhanden."}
        {mockup.gamertag_missing ? " Das Mockup mit Gamertag ist nicht mehr da (Aufbewahrung abgelaufen) – maßgeblich ist die Druckdatei." : ""}
      </p>
    </div>
  );
}

function OrderDetail({ orderId }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState("");
  const [resolve, setResolve] = useState(false);

  const load = useCallback(async () => {
    try {
      const { data: next } = await api.get(`${BASE}/${orderId}`);
      setData(next);
      setError("");
    } catch (err) {
      setError(formatRequestError(err, "Die Bestellung konnte nicht geladen werden."));
    }
  }, [orderId]);

  useEffect(() => { load(); }, [load]);

  const act = async (target, reason) => {
    setBusy(target);
    try {
      await api.post(`${BASE}/${orderId}/action`, { target, reason, expected_version: data.order.status_version || 0 });
      toast.success("Gespeichert.");
      await load();
      return true;
    } catch (err) {
      toast.error(formatRequestError(err, "Das hat nicht geklappt."));
      if (err?.response?.status === 409) await load();
      return false;
    } finally {
      setBusy("");
    }
  };

  // Rückfrage an den Käufer (#1722): je Anlass einmal - der Server lehnt eine zweite ab (409).
  const ask = async (topic) => {
    if (busy) return;
    setBusy(`query-${topic}`);
    try {
      await api.post(`${BASE}/${orderId}/query`, { topic });
      toast.success("Rückfrage geht an den Käufer.");
      await load();
    } catch (err) {
      toast.error(formatRequestError(err, "Die Rückfrage wurde nicht gesendet."));
      if (err?.response?.status === 409) await load();
    } finally {
      setBusy("");
    }
  };

  const saveNote = async (event) => {
    event.preventDefault();
    if (note.trim().length < 2 || busy) return;
    setBusy("note");
    try {
      await api.post(`${BASE}/${orderId}/notes`, { text: note.trim(), resolve_attention: resolve });
      setNote("");
      setResolve(false);
      await load();
    } catch (err) {
      toast.error(formatRequestError(err, "Die Notiz wurde nicht gespeichert."));
    } finally {
      setBusy("");
    }
  };

  const back = (
    <Link to={BASE} className="inline-flex items-center gap-2 tls-type-label text-white/60 hover:text-white" data-testid="shop-order-back">
      <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" /> Alle Bestellungen
    </Link>
  );
  if (error) return <div className="mt-5 space-y-3">{back}<p role="alert" className="tls-type-small text-warn" data-testid="shop-order-error">{error}</p></div>;
  if (!data) return <div className="mt-5">{back}</div>;

  const { order, items = [], events = [], actions = [], precheck, query_topics: queryTopics = [] } = data;
  const frozen = order.frozen || {};
  const labels = data.status_labels || {};

  return (
    <div className="mt-5 space-y-4" data-testid="shop-order-detail">
      {back}
      <div className="flex flex-wrap items-baseline gap-3">
        <h2 className="tls-type-heading">{data.number}</h2>
        <span className="tls-type-label text-brand" data-testid="shop-order-status">{wordFor(labels, order.status)}</span>
      </div>
      {order.attention && (
        <p role="status" className="tls-type-small text-warn inline-flex items-center gap-2" data-testid="shop-order-attention">
          <AlertTriangle className="w-3.5 h-3.5" aria-hidden="true" /> {order.attention.reason}
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Aktionen" icon={Package} testId="shop-order-actions">
          {actions.length === 0 && <p className="tls-type-small text-white/55">In diesem Stand gibt es hier nichts zu tun.</p>}
          {actions.map((action) => (
            <div key={action.target} className="space-y-1">
              <div className="tls-type-small text-white/80">{action.label}</div>
              <ReasonedButton id={`shop-order-action-${action.target}`} label={action.label} required busy={busy === action.target}
                variant={action.target === "cancelled" ? "danger" : "primary"} onSubmit={(reason) => act(action.target, reason)} />
            </div>
          ))}
        </Section>

        <Section title="Beträge und Rechnung" icon={ReceiptText} testId="shop-order-money">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1 tls-type-small">
            <dt className="text-white/55">Waren</dt><dd className="text-right tabular-nums">{formatCents(frozen.items_cents)}</dd>
            <dt className="text-white/55">Aufschlag</dt><dd className="text-right tabular-nums">{formatCents(frozen.markup_cents)}</dd>
            <dt className="text-white/55">Versand</dt><dd className="text-right tabular-nums">{formatCents(frozen.shipping_cents)}</dd>
            <dt className="text-white/80 font-bold">Gesamt</dt><dd className="text-right tabular-nums font-bold" data-testid="shop-order-total">{formatCents(frozen.total_cents)}</dd>
          </dl>
          <div className="tls-type-small text-white/70" data-testid="shop-order-invoice">
            Rechnung: {order.invoice_ref || "noch keine"}{data.payment_label ? ` · ${data.payment_label}` : ""}
            {data.dolibarr_url && (
              <a href={data.dolibarr_url} target="_blank" rel="noreferrer" className="ml-2 inline-flex items-center gap-1 text-white/70 hover:text-white" data-testid="shop-order-dolibarr">
                In Dolibarr öffnen <ExternalLink className="w-3 h-3" aria-hidden="true" />
              </a>
            )}
          </div>
          <div className="tls-type-small text-white/55">
            Printful: {order.printful_order_id ? `Auftrag ${order.printful_order_id}` : "noch kein Auftrag"} · Kennung {order.printful_external_id}
          </div>
        </Section>
      </div>

      <Section title="Anschriften (nur für Finanzen, Abruf steht im Protokoll)" testId="shop-order-addresses">
        <div className="grid gap-4 sm:grid-cols-2">
          <Address title="Rechnung" address={order.billing_address} />
          <Address title="Lieferung" address={order.shipping_address} />
        </div>
      </Section>

      <Section title="Positionen" icon={FileImage} testId="shop-order-items">
        {items.map((item) => (
          <div key={item.id} className="border-t border-white/5 pt-2 first:border-0 first:pt-0 tls-type-small" data-testid={`shop-order-item-${item.position}`}>
            <div className="flex flex-wrap justify-between gap-2">
              <span className="font-bold">{item.quantity} × {item.product_title} – {item.variant_display || item.variant_label}</span>
              <span className="tabular-nums">{formatCents(item.line_total_cents)}</span>
            </div>
            <div className="text-white/55">
              SKU {item.sku} · Stückpreis {formatCents(item.unit_price_cents)}{item.markup_cents ? ` + ${formatCents(item.markup_cents)} Aufschlag` : ""}
              {item.gamertag ? ` · Gamertag „${item.gamertag}“` : ""}{item.print_number ? ` · Nummer ${item.print_number}` : ""}
              {item.printful?.variant_id ? ` · Printful-Variante ${item.printful.variant_id}` : ""}
            </div>
            <ItemMockup item={item} />
            {(item.print_files || []).length > 0 && (
              <ul className="mt-1 flex flex-wrap gap-3">
                {item.print_files.map((file) => (
                  <li key={`${file.placement}-${file.file_id}`}>
                    {file.url
                      ? <a href={resolveMediaUrl(file.url)} target="_blank" rel="noreferrer" className="text-white/70 hover:text-white inline-flex items-center gap-1">{file.placement}: {file.kind === "personal" ? "eigene Datei" : "Grunddatei"} <ExternalLink className="w-3 h-3" aria-hidden="true" /></a>
                      : <span className="text-white/45">{file.placement}: Datei nicht mehr abrufbar</span>}
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </Section>

      {(order.shipments || []).length > 0 && (
        <Section title="Sendungen" testId="shop-order-shipments">
          <ul className="space-y-1 tls-type-small">
            {order.shipments.map((row) => (
              <li key={row.id} className={row.canceled ? "text-white/45 line-through" : "text-white/80"}>
                {[row.carrier, row.tracking_number].filter(Boolean).join(" · ") || "Sendung"}{row.delivered ? " · zugestellt" : ""}
                {row.tracking_url && !row.canceled && (
                  <a href={row.tracking_url} target="_blank" rel="noreferrer" className="ml-2 inline-flex items-center gap-1 text-white/70 hover:text-white">
                    Verfolgen <ExternalLink className="w-3 h-3" aria-hidden="true" />
                  </a>
                )}
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="Vorab-Prüfung" testId="shop-order-precheck">
        <p className="tls-type-small text-white/70">{precheck ? `${precheck.result_label} · ${formatWhen(precheck.at)}` : "Noch nicht geprüft."}</p>
      </Section>

      {queryTopics.length > 0 && (
        <Section title="Rückfrage an den Käufer" icon={MessageCircleQuestion} testId="shop-order-query">
          <p className="tls-type-small text-white/55">
            Fehlt etwas, bekommt der Käufer eine Mail und eine Meldung mit Link zur Bestellung – ohne Betrag und ohne Anschrift. Je Anlass geht das einmal.
          </p>
          <div className="flex flex-wrap gap-2">
            {queryTopics.map((topic) => (
              <button key={topic.key} type="button" onClick={() => ask(topic.key)} disabled={Boolean(topic.asked_at) || Boolean(busy)}
                className="tls-btn tls-btn--secondary min-h-10 px-4 rounded-sm tls-type-label disabled:opacity-40" data-testid={`shop-order-query-${topic.key}`}>
                {topic.label}{topic.asked_at ? ` · gefragt ${formatWhen(topic.asked_at)}` : ""}
              </button>
            ))}
          </div>
        </Section>
      )}

      <Section title="Verlauf" icon={History} testId="shop-order-events">
        <ol className="space-y-1 tls-type-small">
          {events.map((event) => (
            <li key={event.id} className="flex flex-wrap gap-x-3" data-testid={`shop-order-event-${event.kind}`}>
              <span className="text-white/45 tabular-nums">{formatWhen(event.at)}</span>
              <span>{wordFor(EVENT_LABELS, event.kind, "Ereignis")}</span>
              {event.kind === "order.status" && <span className="text-white/60">{wordFor(labels, event.data?.from)} → {wordFor(labels, event.data?.to)}{event.data?.reason ? ` – ${event.data.reason}` : ""}</span>}
              {event.kind === "order.note" && <span className="text-white/60">{event.data?.text}</span>}
              {event.kind === "order.attention" && <span className="text-white/60">{event.data?.reason}</span>}
              {event.kind === "order.query" && <span className="text-white/60">{wordFor(Object.fromEntries(queryTopics.map((topic) => [topic.key, topic.label])), event.data?.topic)}</span>}
            </li>
          ))}
        </ol>
      </Section>

      <Section title="Notiz" icon={StickyNote} testId="shop-order-note">
        <form onSubmit={saveNote} className="space-y-2">
          <label className="sr-only" htmlFor="shop-order-note-text">Notiz</label>
          <textarea id="shop-order-note-text" value={note} onChange={(event) => setNote(event.target.value)} maxLength={1000} rows={2}
            placeholder="Notiz für den Verlauf (ohne Namen und Anschrift)" className={`${INPUT} min-h-16 py-2`} data-testid="shop-order-note-text" />
          {order.attention && (
            <label className="tls-type-small text-white/70 inline-flex items-center gap-2">
              <input type="checkbox" checked={resolve} onChange={(event) => setResolve(event.target.checked)} data-testid="shop-order-note-resolve" />
              Markierung damit erledigen
            </label>
          )}
          <button type="submit" disabled={busy === "note" || note.trim().length < 2} className="tls-btn tls-btn--secondary min-h-10 px-4 rounded-sm tls-type-label disabled:opacity-40" data-testid="shop-order-note-save">
            Notiz speichern
          </button>
        </form>
      </Section>
    </div>
  );
}

export default function AdminShopOrdersPage() {
  const { orderId } = useParams();
  return (
    <AdminLayout>
      <h1 className="tls-type-title"><ShortCaps>Shop – Bestellungen</ShortCaps></h1>
      <p className="mt-2 tls-type-body text-white/60 max-w-2xl">
        Alle Bestellungen des Vereinsshops. Die Liste zeigt keine Anschriften; die Einzelansicht schon – jeder Abruf dort steht im Protokoll.
      </p>
      <ShopTabs />
      {orderId ? <OrderDetail orderId={orderId} /> : <><ClubShirtList /><OrderList /></>}
    </AdminLayout>
  );
}
