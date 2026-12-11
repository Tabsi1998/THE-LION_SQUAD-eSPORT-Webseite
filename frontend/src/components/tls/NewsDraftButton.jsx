import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Newspaper } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";

// News-Entwurf auf Knopfdruck (#1668): aus einem abgeschlossenen Turnier, einer Fast Lap oder einer Serie. Der Server
// schreibt Titel, Kurzinfo, Podest, Endstand, Besonderheiten und „Unsere Spieler“ aus den Daten - ohne KI, nur als
// Entwurf. Es gibt je Quelle nur einen: ein zweiter Klick öffnet ihn (unbearbeitet mit den neuesten Daten).
// Sichtbar nur für die Redaktion und erst nach dem Abschluss: `allowed` reicht die Seite herein - `canUseArea(user, "content")`
// wie der Server, bei der Serie der Vorstand (`board`, ebenfalls Bereich „content“).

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

export function NewsDraftButton({ kind, id, finished, allowed, className = "" }) {
  const navigate = useNavigate();
  const [state, setState] = useState("none");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!allowed || !finished || !id) return undefined;
    let alive = true;
    api.get(`/admin/news-drafts/${kind}/${encodeURIComponent(id)}`)
      .then((res) => { if (alive) setState(res.data?.state || "none"); })
      .catch(() => { /* ohne Stand bleibt „erstellen“ - der Klick klärt es */ });
    return () => { alive = false; };
  }, [allowed, finished, kind, id]);

  if (!allowed || !finished || !id) return null;

  const run = async () => {
    setBusy(true);
    try {
      const res = await api.post("/admin/news-drafts", { kind, id });
      toast.success(TOASTS[res.data.state] || TOASTS.unchanged);
      navigate(`/admin/news/${res.data.news_id}`);
    } catch (error) {
      toast.error(formatRequestError(error, "Der News-Entwurf ließ sich nicht erstellen."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <button
      type="button"
      onClick={run}
      disabled={busy}
      data-testid="news-draft-button"
      title="Bericht aus den Ergebnissen - nur ein Entwurf, veröffentlicht wird im Editor."
      className={`tls-btn tls-btn--secondary inline-flex items-center gap-2 px-4 py-2 rounded-sm tls-type-label ${className}`}
    >
      <Newspaper className="w-4 h-4" aria-hidden="true" />
      {busy ? "Erstelle Entwurf …" : LABELS[state] || LABELS.none}
    </button>
  );
}
