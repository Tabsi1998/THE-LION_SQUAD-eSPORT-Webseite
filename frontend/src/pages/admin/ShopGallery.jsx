import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { ArrowDown, ArrowUp, ImagePlus, RefreshCw, Star, Trash2 } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";
import { LazyImg } from "@/components/tls/LazyImg";

// Bilder und Mockups je Produkt (#1710) - Schritt „Prüfen und veröffentlichen“. Mockups erzeugt Printful über die
// Warteschlange des Servers (gedrosselt), eigene Fotos laden die Finanzen hoch. Alt-Text ist Pflicht; Käufer sehen nur
// freigegebene Bilder, das Titelbild zuerst. Was erlaubt ist, entscheidet der Server - die Seite zeigt seine Texte.

const BASE = "/admin/shop/products";
const INPUT = "mt-1 w-full min-h-10 bg-black/40 border border-white/15 rounded-sm px-3 tls-type-small placeholder:text-white/35 focus:border-brand outline-none disabled:opacity-50";
const SMALL_BTN = "tls-btn min-h-9 px-3 tls-type-label rounded-sm inline-flex items-center gap-1.5 disabled:opacity-40";
const STATE_TONES = {
  ok: "border-ok/50 text-ok",
  queued: "border-brand/50 text-brand",
  submitted: "border-brand/50 text-brand",
  failed: "border-warn/50 text-warn",
  outdated: "border-warn/50 text-warn",
  missing: "border-white/20 text-white/60",
  blocked: "border-white/20 text-white/60",
};
const STATE_LABELS = {
  ok: "aktuell", queued: "wartet", submitted: "bei Printful", failed: "fehlgeschlagen", outdated: "veraltet",
  missing: "fehlt", blocked: "noch nicht möglich",
};

function AltEditor({ image, busy, onSave }) {
  const [alt, setAlt] = useState(image.alt || "");
  const changed = alt.trim() !== (image.alt || "").trim();
  return (
    <label className="block tls-type-small">
      <span className="text-white/70">Alt-Text (Pflicht)</span>
      <div className="flex gap-2">
        <input value={alt} onChange={(event) => setAlt(event.target.value)} maxLength={200} className={INPUT}
          aria-invalid={alt.trim().length < 3} data-testid={`shop-image-alt-${image.id}`} />
        <button type="button" disabled={!changed || alt.trim().length < 3 || busy} onClick={() => onSave(alt)}
          className={`${SMALL_BTN} tls-btn--secondary mt-1`} data-testid={`shop-image-alt-save-${image.id}`}>Speichern</button>
      </div>
    </label>
  );
}

function ImageCard({ image, index, count, busy, act, onMove }) {
  const label = [image.source === "mockup" ? "Mockup" : "Foto", image.color_label, image.view_label].filter(Boolean).join(" · ");
  return (
    <li className="border border-white/10 rounded-sm p-3 grid gap-3 sm:grid-cols-[auto_1fr]" data-testid={`shop-image-${image.id}`}
      data-published={image.published ? "yes" : "no"}>
      <LazyImg src={image.src} srcSet={image.srcset} sizes="160px" width={160} height={Math.round(160 * (image.height || 1) / (image.width || 1))}
        alt={image.alt} className="w-40 h-auto rounded-sm bg-black/30" />
      <div className="space-y-2 min-w-0">
        <div className="flex flex-wrap items-center gap-2 tls-type-small">
          <span className="font-bold">{label}</span>
          {image.cover && <span className="px-2 py-0.5 border border-brand/50 text-brand rounded-sm" data-testid={`shop-image-cover-${image.id}`}>Titelbild</span>}
          {!image.published && <span className="px-2 py-0.5 border border-white/20 text-white/60 rounded-sm">nicht freigegeben</span>}
        </div>
        <AltEditor key={image.alt} image={image} busy={busy} onSave={(alt) => act(`alt-${image.id}`, () => api.patch(`${BASE}/${image.productId}/images/${image.id}`, { alt }), "Alt-Text gespeichert.")} />
        <div className="flex flex-wrap gap-2">
          <label className="inline-flex items-center gap-2 tls-type-small min-h-9">
            <input type="checkbox" checked={image.published} disabled={busy}
              onChange={(event) => act(`pub-${image.id}`, () => api.patch(`${BASE}/${image.productId}/images/${image.id}`, { published: event.target.checked }), event.target.checked ? "Freigegeben." : "Nicht mehr freigegeben.")}
              data-testid={`shop-image-published-${image.id}`} />
            Für Käufer freigegeben
          </label>
          <button type="button" disabled={busy || image.cover || !image.published} onClick={() => act(`cover-${image.id}`, () => api.post(`${BASE}/${image.productId}/images/${image.id}/cover`, {}), "Titelbild gesetzt.")}
            className={`${SMALL_BTN} tls-btn--quiet`} data-testid={`shop-image-make-cover-${image.id}`}><Star className="w-3.5 h-3.5" aria-hidden="true" /> Als Titelbild</button>
          <button type="button" disabled={busy || index === 0} onClick={() => onMove(index, -1)} aria-label="Nach vorne"
            className={`${SMALL_BTN} tls-btn--quiet`} data-testid={`shop-image-up-${image.id}`}><ArrowUp className="w-3.5 h-3.5" aria-hidden="true" /></button>
          <button type="button" disabled={busy || index === count - 1} onClick={() => onMove(index, 1)} aria-label="Nach hinten"
            className={`${SMALL_BTN} tls-btn--quiet`} data-testid={`shop-image-down-${image.id}`}><ArrowDown className="w-3.5 h-3.5" aria-hidden="true" /></button>
          <button type="button" disabled={busy} onClick={() => act(`delete-${image.id}`, () => api.delete(`${BASE}/${image.productId}/images/${image.id}`), "Bild gelöscht.")}
            className={`${SMALL_BTN} tls-btn--danger`} data-testid={`shop-image-delete-${image.id}`}><Trash2 className="w-3.5 h-3.5" aria-hidden="true" /> Löschen</button>
        </div>
      </div>
    </li>
  );
}

function UploadForm({ productId, choices, busy, act }) {
  const [file, setFile] = useState(null);
  const [alt, setAlt] = useState("");
  const [color, setColor] = useState("");
  const [view, setView] = useState("");
  const [round, setRound] = useState(0);
  const ready = file && alt.trim().length >= (choices.alt_min || 3);
  const submit = async () => {
    const form = new FormData();
    form.append("file", file);
    form.append("product_id", productId);
    form.append("alt", alt);
    form.append("color", color);
    form.append("view", view);
    const ok = await act("upload", () => api.post("/admin/shop/product-images/upload", form), "Foto hochgeladen.");
    if (ok) { setFile(null); setAlt(""); setRound((value) => value + 1); }
  };
  return (
    <div className="border-t border-white/10 pt-3 space-y-2" data-testid="shop-image-upload">
      <h3 className="tls-type-label text-white/70">Eigenes Foto hochladen</h3>
      <p className="tls-type-small text-white/55">PNG oder JPG, höchstens {choices.max_photo_mb || 20} MB, mindestens 480 Pixel breit. Metadaten werden entfernt.</p>
      <div className="grid gap-2 sm:grid-cols-2">
        <label className="block tls-type-small"><span className="text-white/70">Datei</span>
          <input key={round} type="file" accept="image/png,image/jpeg" onChange={(event) => setFile(event.target.files?.[0] || null)} className={INPUT} data-testid="shop-image-file" />
        </label>
        <label className="block tls-type-small"><span className="text-white/70">Alt-Text (Pflicht)</span>
          <input value={alt} onChange={(event) => setAlt(event.target.value)} maxLength={choices.alt_max || 200} placeholder="Was zeigt das Foto?" className={INPUT} data-testid="shop-image-new-alt" />
        </label>
        <label className="block tls-type-small"><span className="text-white/70">Farbe</span>
          <select value={color} onChange={(event) => setColor(event.target.value)} className={INPUT} data-testid="shop-image-new-color">
            <option value="">keine bestimmte Farbe</option>
            {(choices.colors || []).map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
        </label>
        <label className="block tls-type-small"><span className="text-white/70">Ansicht</span>
          <select value={view} onChange={(event) => setView(event.target.value)} className={INPUT} data-testid="shop-image-new-view">
            <option value="">keine bestimmte Ansicht</option>
            {(choices.views || []).map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
        </label>
      </div>
      <button type="button" disabled={!ready || busy} onClick={submit} className={`${SMALL_BTN} tls-btn--primary`} data-testid="shop-image-upload-run">
        <ImagePlus className="w-3.5 h-3.5" aria-hidden="true" /> Hochladen
      </button>
      {!ready && <p className="tls-type-small text-white/55" data-testid="shop-image-upload-hint">Erst Datei wählen und einen Alt-Text schreiben.</p>}
    </div>
  );
}

export default function ShopGallery({ productId, onChanged }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  const load = useCallback(() => api.get(`${BASE}/${productId}/mockups`).then(({ data: next }) => { setData(next); setError(""); })
    .catch((failure) => setError(formatRequestError(failure, "Die Bilder lassen sich gerade nicht laden."))), [productId]);
  useEffect(() => { load(); }, [load]);

  const act = useCallback(async (key, request, success) => {
    setBusy(key);
    try {
      const { data: next } = await request();
      setData(next);
      toast.success(success);
      onChanged?.();
      return true;
    } catch (failure) {
      toast.error(formatRequestError(failure, "Das hat nicht geklappt."));
      return false;
    } finally {
      setBusy("");
    }
  }, [onChanged]);

  if (error) return <div className="border border-warn/40 bg-warn/10 rounded-sm p-3 tls-type-small" data-testid="shop-gallery-error">{error}</div>;
  if (!data) return <div className="tls-type-small text-white/45" role="status">Lade Bilder …</div>;
  const images = (data.images || []).map((image) => ({ ...image, productId }));
  const move = (index, step) => {
    const ids = images.map((image) => image.id);
    const [moved] = ids.splice(index, 1);
    ids.splice(index + step, 0, moved);
    act("order", () => api.put(`${BASE}/${productId}/images/order`, { ids }), "Reihenfolge gespeichert.");
  };
  return (
    <div className="space-y-4" data-testid="shop-gallery">
      <div className="space-y-2">
        <h3 className="tls-type-label text-white/70">Mockups von Printful je Farbe</h3>
        <ul className="space-y-1" data-testid="shop-mockup-colors">
          {(data.colors || []).map((row) => (
            <li key={row.color} className="flex flex-wrap items-center gap-2 tls-type-small" data-testid={`shop-mockup-color-${row.color}`} data-state={row.state}>
              <span className={`px-2 py-0.5 border rounded-sm ${STATE_TONES[row.state] || STATE_TONES.missing}`}>{STATE_LABELS[row.state] || "unbekannt"}</span>
              <span className="font-bold">{row.label}</span>
              <span className="text-white/60">{row.detail}</span>
            </li>
          ))}
        </ul>
        <p className="tls-type-small text-white/55">Printful erzeugt die Bilder nacheinander – höchstens {data.tasks_per_minute} je Minute. Der Stand aktualisiert sich nicht von selbst.</p>
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={!!busy} onClick={() => act("mockups", () => api.post(`${BASE}/${productId}/mockups`, {}), "Mockups angefordert.")}
            className={`${SMALL_BTN} tls-btn--secondary`} data-testid="shop-mockups-run">Fehlende Mockups erzeugen</button>
          <button type="button" disabled={!!busy} onClick={() => act("mockups-force", () => api.post(`${BASE}/${productId}/mockups`, { force: true }), "Alle Mockups neu angefordert.")}
            className={`${SMALL_BTN} tls-btn--quiet`} data-testid="shop-mockups-force">Alle neu erzeugen</button>
          <button type="button" disabled={!!busy} onClick={() => { load(); onChanged?.(); }}
            className={`${SMALL_BTN} tls-btn--quiet`} data-testid="shop-mockups-reload"><RefreshCw className="w-3.5 h-3.5" aria-hidden="true" /> Stand aktualisieren</button>
        </div>
      </div>
      <div className="space-y-2">
        <h3 className="tls-type-label text-white/70">Galerie ({images.length})</h3>
        {images.length === 0 ? <p className="tls-type-small text-white/55" data-testid="shop-gallery-empty">Noch keine Bilder.</p> : (
          <ol className="space-y-2" data-testid="shop-gallery-list">
            {images.map((image, index) => (
              <ImageCard key={image.id} image={image} index={index} count={images.length} busy={!!busy} act={act} onMove={move} />
            ))}
          </ol>
        )}
      </div>
      <UploadForm productId={productId} choices={data.choices || {}} busy={!!busy} act={act} />
    </div>
  );
}
