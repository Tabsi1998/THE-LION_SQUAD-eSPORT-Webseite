/**
 * Vereins-T-Shirt beim Erstbeitritt (#2963) in der Verwaltung → Finanzen → Shop.
 * - ``ClubShirtSettings`` (Reiter „Einstellungen“): Schalter (Standard aus, Einschalten mit Grund) und Shirt-Produkt.
 *   Einschalten bestellt nichts rückwirkend.
 * - ``ClubShirtList`` (Reiter „Bestellungen“): jeder Eintrag mit Stand, Größe und Hinweis, dazu die Aktionen
 *   „Jetzt bestellen“, „Stoppen“ (Grund Pflicht), „Wieder aufnehmen“ und „Größe ändern“ (Grund optional, Regel des
 *   Obmanns 27.10.2026) - alles im Protokoll.
 * Die Liste zeigt keine Anschrift; die Bestellung selbst öffnet die Einzelansicht der Bestellübersicht.
 */
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Shirt } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";
import { formatWhen } from "@/lib/datetime";
import { ReasonedButton } from "./AdminShopPage";

const BASE = "/admin/shop/club-shirts";
const INPUT = "mt-1 w-full min-h-10 bg-black/40 border border-white/15 rounded-sm px-3 tls-type-small focus:border-brand outline-hidden";
const TONES = { waiting_payment: "text-white/70", waiting_size: "text-honor", ordered: "text-ok", stopped: "text-white/45" };

function useClubShirts() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    // Nur eine Antwort in der erwarteten Form - sonst bleibt der Bereich weg, statt die Seite zu stören.
    api.get(BASE).then(({ data: answer }) => {
      setData(answer && answer.config && Array.isArray(answer.shirts) && Array.isArray(answer.sizes) ? answer : null);
      setError("");
    })
      .catch((err) => setError(formatRequestError(err, "Die Vereins-T-Shirts konnten nicht geladen werden.")));
  }, []);
  useEffect(() => { load(); }, [load]);
  return { data, error, load };
}

async function send(call, success) {
  try {
    await call();
    toast.success(success);
    return true;
  } catch (err) {
    toast.error(formatRequestError(err, "Das hat nicht geklappt."));
    return false;
  }
}

export function ClubShirtSettings() {
  const { data, error, load } = useClubShirts();
  const [products, setProducts] = useState([]);
  const [productId, setProductId] = useState("");
  const [busy, setBusy] = useState("");
  useEffect(() => {
    api.get("/admin/shop/products").then(({ data: answer }) => setProducts(Array.isArray(answer?.products) ? answer.products : [])).catch(() => setProducts([]));
  }, []);
  useEffect(() => { setProductId(data?.config?.product_id || ""); }, [data]);
  if (error) return <p className="tls-type-small text-warn" data-testid="club-shirt-settings-error">{error}</p>;
  if (!data) return null;
  const { config, sizes } = data;
  const run = async (key, body, success) => {
    setBusy(key);
    const done = await send(() => api.patch(`${BASE}/config`, body), success);
    setBusy("");
    if (done) load();
    return done;
  };
  return (
    <section className="border border-white/10 bg-surface-1 rounded-sm p-4 space-y-3" data-testid="club-shirt-settings">
      <h2 className="tls-type-label text-white/70 inline-flex items-center gap-2"><Shirt className="w-3.5 h-3.5 text-white/50" aria-hidden="true" /> Vereins-T-Shirt beim Erstbeitritt</h2>
      <p className="tls-type-small text-white/60">
        Ist die erste Beitragsrechnung eines neuen Mitglieds bezahlt, bestellt die Website das Vereins-T-Shirt genau einmal über den Shop. Es gibt keine Shop-Rechnung, das Shirt ist mit dem Beitrag bezahlt. Der Antrag fragt die Größe ab.
      </p>
      <p className="tls-type-small" data-testid="club-shirt-settings-state">
        Automatik: <strong className={config.enabled ? "text-ok" : "text-white/70"}>{config.enabled ? "an" : "aus"}</strong>
        {config.enabled && config.enabled_at ? <span className="text-white/45"> seit {formatWhen(config.enabled_at)}</span> : null}
        {" · "}Größen: {sizes.length ? sizes.join(", ") : "keine (Produkt wählen)"}
      </p>
      <label className="block tls-type-small">
        <span className="text-white/70">Shirt-Produkt</span>
        <select value={productId} onChange={(event) => setProductId(event.target.value)} className={INPUT} data-testid="club-shirt-product">
          <option value="">kein Produkt</option>
          {products.map((product) => <option key={product.id} value={product.id}>{product.title}</option>)}
        </select>
      </label>
      {productId !== (config.product_id || "") && (
        <ReasonedButton id="club-shirt-product-save" label="Produkt speichern" busy={busy === "product"}
          onSubmit={(reason) => run("product", { product_id: productId, reason }, "Shirt-Produkt gespeichert.")} />
      )}
      {config.enabled ? (
        <ReasonedButton id="club-shirt-toggle" label="Automatik ausschalten" variant="secondary" busy={busy === "toggle"}
          onSubmit={(reason) => run("toggle", { enabled: false, reason }, "Automatik aus – es wird nichts mehr bestellt.")} />
      ) : (
        <ReasonedButton id="club-shirt-toggle" label="Automatik einschalten" required busy={busy === "toggle"}
          disabled={!config.product_id || !sizes.length} blockedHint="Erst ein Shirt-Produkt mit mindestens einer aktiven Größe speichern."
          onSubmit={(reason) => run("toggle", { enabled: true, reason }, "Automatik an. Schon bezahlte Shirts bestellt ihr in der Bestellübersicht von Hand.")} />
      )}
    </section>
  );
}

function ShirtRow({ shirt, sizes, onDone }) {
  const [size, setSize] = useState(shirt.size || "");
  const [busy, setBusy] = useState("");
  const act = async (action, reason, extra = {}) => {
    setBusy(action);
    const words = { order: "Bestellt.", stop: "Gestoppt.", resume: "Wieder aufgenommen.", size: "Größe geändert." };
    const done = await send(() => api.post(`${BASE}/${shirt.id}/action`, { action, reason, ...extra }), words[action]);
    setBusy("");
    if (done) onDone();
    return done;
  };
  const open = shirt.status === "waiting_payment" || shirt.status === "waiting_size";
  return (
    <li className="border border-white/10 rounded-sm p-3 space-y-2" data-testid={`club-shirt-${shirt.id}`}>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="font-bold text-white wrap-break-word min-w-0">{shirt.name}</span>
        <span className={`tls-type-small ${TONES[shirt.status] || "text-white/70"}`} data-testid={`club-shirt-${shirt.id}-status`}>{shirt.status_label}</span>
        <span className="tls-type-small text-white/60">Größe: {shirt.size || "fehlt"}</span>
        {shirt.invoice?.ref && <span className="tls-type-small text-white/45">Beitragsrechnung {shirt.invoice.ref}</span>}
        {shirt.order_id && <Link to={`/admin/shop/orders/${shirt.order_id}`} className="tls-type-small text-brand underline">Bestellung öffnen</Link>}
      </div>
      {shirt.attention_text && <p className="tls-type-small text-warn" data-testid={`club-shirt-${shirt.id}-attention`}>{shirt.attention_text}</p>}
      {shirt.stop_reason && <p className="tls-type-small text-white/45">Gestoppt: {shirt.stop_reason}</p>}
      {shirt.order_error && <p className="tls-type-small text-warn">Letzter Versuch: {shirt.order_error}</p>}
      {(open || shirt.status === "stopped") && (
        <div className="grid gap-2 md:grid-cols-2">
          {open && <ReasonedButton id={`club-shirt-${shirt.id}-order`} label="Jetzt bestellen" required busy={busy === "order"} disabled={!shirt.size}
            blockedHint="Erst eine Größe setzen." onSubmit={(reason) => act("order", reason)} />}
          {open && <ReasonedButton id={`club-shirt-${shirt.id}-stop`} label="Stoppen" variant="danger" required busy={busy === "stop"}
            onSubmit={(reason) => act("stop", reason)} />}
          {shirt.status === "stopped" && !shirt.order_id && <ReasonedButton id={`club-shirt-${shirt.id}-resume`} label="Wieder aufnehmen" variant="secondary"
            busy={busy === "resume"} onSubmit={(reason) => act("resume", reason)} />}
          {sizes.length > 0 && (
            <div className="space-y-1">
              <label className="block tls-type-small">
                <span className="text-white/70">Größe ändern</span>
                <select value={size} onChange={(event) => setSize(event.target.value)} className={INPUT} data-testid={`club-shirt-${shirt.id}-size`}>
                  <option value="">wählen</option>
                  {sizes.map((choice) => <option key={choice} value={choice}>{choice}</option>)}
                </select>
              </label>
              {size && size !== shirt.size && <ReasonedButton id={`club-shirt-${shirt.id}-size-save`} label="Größe speichern" variant="secondary"
                busy={busy === "size"} onSubmit={(reason) => act("size", reason, { size })} />}
            </div>
          )}
        </div>
      )}
    </li>
  );
}

export function ClubShirtList() {
  const { data, error, load } = useClubShirts();
  if (error) return <p className="mt-4 tls-type-small text-warn" data-testid="club-shirts-error">{error}</p>;
  if (!data || (!data.shirts.length && !data.config.enabled)) return null;
  return (
    <section className="mt-5 border border-white/10 bg-surface-1 rounded-sm p-4 space-y-3" data-testid="club-shirts">
      <h2 className="tls-type-label text-white/70 inline-flex items-center gap-2"><Shirt className="w-3.5 h-3.5 text-white/50" aria-hidden="true" /> Vereins-T-Shirts beim Erstbeitritt</h2>
      {data.shirts.length ? (
        <ul className="space-y-2">{data.shirts.map((shirt) => <ShirtRow key={shirt.id} shirt={shirt} sizes={data.sizes} onDone={load} />)}</ul>
      ) : (
        <p className="tls-type-small text-white/50" data-testid="club-shirts-empty">Noch kein Antrag mit Vereins-T-Shirt.</p>
      )}
    </section>
  );
}
