import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Check, Newspaper, Plus, X as XIcon } from "lucide-react";
import { api, formatRequestError, resolveMediaUrl } from "@/lib/api";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";

// News-Entwurf auf Knopfdruck (#1668): aus einem abgeschlossenen Turnier, einer Fast Lap oder einer Serie. Der Server
// schreibt Titel, Kurzinfo, Podest, Endstand, Besonderheiten und „Unsere Spieler“ aus den Daten - ohne KI, nur als
// Entwurf. Es gibt je Quelle nur einen: ein zweiter Klick öffnet ihn (unbearbeitet mit den neuesten Daten).
// Sichtbar nur für die Redaktion und erst nach dem Abschluss: `allowed` reicht die Seite herein - `canUseArea(user, "content")`
// wie der Server, bei der Serie der Vorstand (`board`, ebenfalls Bereich „content“).
// `withAwards` (Serie, Schritt 1): vorher ein Dialog für eigene Auszeichnungen („Driver of the Season“) als freie Zeilen -
// nur, solange der Entwurf neu oder unbearbeitet ist; die gemerkten Zeilen stehen schon drin. Dazu (Schritt 2) die Bilder des
// Veranstalters zum Auswählen - nur die, die die Serienseite öffentlich zeigt; der Server kopiert sie als eigene Uploads.

const LABELS = {
  none: "News-Entwurf erstellen",
  draft: "News-Entwurf öffnen",
  edited: "News-Entwurf öffnen",
  published: "News-Beitrag öffnen",
};

const TOASTS = {
  created: "News-Entwurf erstellt - bitte prüfen und selbst veröffentlichen.",
  updated: "News-Entwurf mit den neuesten Daten aufgefrischt.",
  unchanged: "News-Entwurf geöffnet - die Daten sind unverändert.",
  edited: "Der Entwurf wurde schon bearbeitet - er bleibt, wie er ist.",
  published: "Der Beitrag ist schon veröffentlicht - er bleibt, wie er ist.",
};

const MAX_AWARDS = 10;
const INPUT_CLASS = "w-full min-w-0 bg-[#0A0A0A] border border-white/10 px-3 py-2 text-sm rounded-sm focus:border-brand/60 outline-hidden";
const EMPTY_AWARD = { title: "", name: "" };

export function NewsDraftButton({ kind, id, finished, allowed, withAwards = false, className = "" }) {
  const navigate = useNavigate();
  const [state, setState] = useState("none");
  const [savedAwards, setSavedAwards] = useState([]);
  const [savedOriginals, setSavedOriginals] = useState([]);
  const [originals, setOriginals] = useState(null);
  const [picked, setPicked] = useState([]);
  const [awards, setAwards] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!allowed || !finished || !id) return undefined;
    let alive = true;
    api.get(`/admin/news-drafts/${kind}/${encodeURIComponent(id)}`)
      .then((res) => {
        if (!alive) return;
        setState(res.data?.state || "none");
        setSavedAwards(Array.isArray(res.data?.awards) ? res.data.awards : []);
        setSavedOriginals(Array.isArray(res.data?.originals) ? res.data.originals : []);
      })
      .catch(() => { /* ohne Stand bleibt „erstellen“ - der Klick klärt es */ });
    return () => { alive = false; };
  }, [allowed, finished, kind, id]);

  if (!allowed || !finished || !id) return null;

  const create = async (lines) => {
    setBusy(true);
    try {
      const body = { kind, id };
      if (lines) {
        body.awards = lines.filter((line) => line.title.trim()).map((line) => ({ title: line.title.trim(), name: line.name.trim() }));
        body.originals = picked;
      }
      const res = await api.post("/admin/news-drafts", body);
      toast.success(TOASTS[res.data.state] || TOASTS.unchanged);
      setAwards(null);
      navigate(`/admin/news/${res.data.news_id}`);
    } catch (error) {
      toast.error(formatRequestError(error, "Der News-Entwurf ließ sich nicht erstellen."));
    } finally {
      setBusy(false);
    }
  };

  // Ein bearbeiteter oder veröffentlichter Entwurf bleibt, wie er ist - dann gibt es nichts mehr einzutragen.
  const open = () => {
    if (withAwards && (state === "none" || state === "draft")) {
      setAwards(savedAwards.length ? savedAwards.map((line) => ({ ...EMPTY_AWARD, ...line })) : [{ ...EMPTY_AWARD }]);
      setPicked(savedOriginals);
      setOriginals(null);
      api.get(`/admin/news-drafts/series/${encodeURIComponent(id)}/originals`)
        .then((res) => setOriginals(Array.isArray(res.data?.items) ? res.data.items : []))
        .catch(() => setOriginals([]));
      return;
    }
    create(null);
  };

  const toggle = (imageId) => setPicked((ids) => (ids.includes(imageId) ? ids.filter((item) => item !== imageId) : [...ids, imageId]));
  const change = (index, field, value) => setAwards((lines) => lines.map((line, at) => (at === index ? { ...line, [field]: value } : line)));

  return (
    <>
      <button
        type="button"
        onClick={open}
        disabled={busy}
        data-testid="news-draft-button"
        title="Bericht aus den Ergebnissen - nur ein Entwurf, veröffentlicht wird im Editor."
        className={`tls-btn tls-btn--secondary inline-flex items-center gap-2 px-4 py-2 rounded-sm tls-type-label ${className}`}
      >
        <Newspaper className="w-4 h-4" aria-hidden="true" />
        {busy ? "Erstelle Entwurf …" : LABELS[state] || LABELS.none}
      </button>
      {awards && (
        <Dialog open onOpenChange={(value) => { if (!value) setAwards(null); }}>
          <DialogContent className="bg-[#121212] border border-white/10 rounded-sm max-w-lg w-[calc(100vw-2rem)] p-6 space-y-4 min-w-0" data-testid="news-draft-dialog">
            <div className="min-w-0 pr-6">
              <DialogTitle className="tls-type-card">News-Entwurf</DialogTitle>
              <DialogDescription className="tls-type-small text-white/55 mt-1">
                Eigene Auszeichnungen (optional), etwa „Driver of the Season“, und Bilder des Veranstalters. Podest, Tabelle und die Karte des besten Mitglieds kommen als Grafik von selbst dazu.
              </DialogDescription>
            </div>
            <div className="space-y-2">
              {awards.map((line, index) => (
                <div key={index} className="flex gap-2 items-center min-w-0">
                  <input value={line.title} onChange={(event) => change(index, "title", event.target.value)} maxLength={80}
                    placeholder="Auszeichnung" aria-label={`Auszeichnung ${index + 1}`} data-testid={`news-draft-award-title-${index}`} className={INPUT_CLASS} />
                  <input value={line.name} onChange={(event) => change(index, "name", event.target.value)} maxLength={80}
                    placeholder="Name" aria-label={`Name zur Auszeichnung ${index + 1}`} data-testid={`news-draft-award-name-${index}`} className={INPUT_CLASS} />
                  <button type="button" onClick={() => setAwards((lines) => lines.filter((_, at) => at !== index))}
                    aria-label={`Zeile ${index + 1} entfernen`} className="tls-btn tls-btn--quiet shrink-0 p-2 rounded-sm">
                    <XIcon className="w-4 h-4" aria-hidden="true" />
                  </button>
                </div>
              ))}
              {awards.length < MAX_AWARDS && (
                <button type="button" onClick={() => setAwards((lines) => [...lines, { ...EMPTY_AWARD }])} data-testid="news-draft-award-add"
                  className="tls-btn tls-btn--quiet inline-flex items-center gap-2 px-3 py-1.5 rounded-sm tls-type-label">
                  <Plus className="w-4 h-4" aria-hidden="true" /> Zeile
                </button>
              )}
            </div>
            <div className="space-y-2" data-testid="news-draft-originals">
              <div className="tls-type-label text-white/70">Bilder des Veranstalters</div>
              {originals === null && <p className="tls-type-small text-white/45">Lade Bilder …</p>}
              {originals?.length === 0 && <p className="tls-type-small text-white/45">Keine öffentlichen Bilder zu dieser Saison.</p>}
              {originals?.length > 0 && (
                <div className="grid grid-cols-3 gap-2 max-h-64 overflow-y-auto">
                  {originals.map((item) => {
                    const on = picked.includes(item.id);
                    return (
                      <button key={item.id} type="button" onClick={() => toggle(item.id)} aria-pressed={on} data-testid={`news-draft-original-${item.id}`}
                        className={`relative rounded-sm border p-0.5 text-left ${on ? "border-brand" : "border-white/10 hover:border-white/30"}`}>
                        <img src={resolveMediaUrl(item.url)} alt={item.caption} width={item.width || 160} height={item.height || 90} loading="lazy"
                          className="w-full h-20 object-cover rounded-sm" />
                        <span className="block mt-1 tls-type-small text-white/60 tls-wrap">{item.caption}</span>
                        {on && <Check className="absolute top-1 right-1 w-4 h-4 text-brand" aria-hidden="true" />}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
            <div className="flex gap-2 pt-1">
              <button type="button" disabled={busy} onClick={() => create(awards)} data-testid="news-draft-confirm"
                className="tls-btn tls-btn--primary flex-1 inline-flex items-center justify-center gap-2 px-4 py-2 rounded-sm tls-type-label disabled:opacity-40">
                <Newspaper className="w-4 h-4" aria-hidden="true" /> {state === "none" ? "Entwurf erstellen" : "Entwurf auffrischen"}
              </button>
              <button type="button" onClick={() => setAwards(null)} className="tls-btn tls-btn--quiet px-4 py-2 rounded-sm tls-type-label">Abbrechen</button>
            </div>
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}
