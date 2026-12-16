import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ChevronLeft, ChevronRight, Maximize, X } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { ClubYearSection } from "@/components/tls/clubYear/ClubYearSection";
import { introParagraphs, slideForKey, slidesOf } from "@/lib/clubYear";

// Beamer-Ansicht des Vereinsjahrs (#1959) für die Generalversammlung: eine Folie je Abschnitt, groß und ruhig. Blättern mit
// Pfeiltasten, Leertaste, Bild auf/ab oder den Knöpfen unten; die Zahlen zählen je Folie neu hoch (mit „Bewegung reduzieren“
// stehen sie sofort da). Das Dokument ist dasselbe wie in Verwaltung, PDF und öffentlicher Seite. Nur mit Verwaltungsrecht.

// Saal-Größen: auf dem Beamer liest man aus der letzten Reihe (TV- und Beamer-Seiten haben eigene Größen, styles/type.test.js).
const BEAMER_SIZES = { title: "text-5xl font-bold", value: "text-7xl xl:text-8xl", label: "text-xl uppercase tracking-wider", note: "text-lg", row: "text-2xl", grid: "grid-cols-2 xl:grid-cols-4" };

function TitleSlide({ doc }) {
  return (
    <div className="max-w-5xl">
      <div className="text-2xl uppercase tracking-[0.3em] text-brand">{doc.kicker}</div>
      <h1 className="mt-6 text-7xl xl:text-8xl font-bold text-white tls-wrap" data-testid="beamer-title">{doc.title}</h1>
      {introParagraphs(doc.intro).map((part) => <p key={part} className="mt-6 text-3xl text-white/75 leading-snug">{part}</p>)}
    </div>
  );
}

function EndSlide({ doc }) {
  return (
    <div className="max-w-4xl text-center mx-auto">
      <h2 className="text-7xl font-bold text-white">Danke!</h2>
      <p className="mt-6 text-3xl text-white/70">{doc.title} · nur Summen, keine Personen</p>
    </div>
  );
}

export default function ClubYearBeamerPage() {
  const [params] = useSearchParams();
  const year = params.get("jahr") || "";
  const [doc, setDoc] = useState(null);
  const [error, setError] = useState("");
  const [index, setIndex] = useState(0);
  useDocumentTitle(doc ? `${doc.title} · Beamer` : "Vereinsjahr · Beamer", "", { robots: "noindex, nofollow" });

  useEffect(() => {
    api.get("/admin/vereinsjahr", { params: year ? { jahr: year } : {} })
      .then(({ data }) => setDoc(data.document))
      .catch((err) => setError(formatRequestError(err, "Der Rückblick konnte nicht geladen werden.")));
  }, [year]);

  const slides = useMemo(() => slidesOf(doc), [doc]);
  const go = useCallback((next) => setIndex((current) => Math.min(Math.max(0, next(current)), Math.max(0, slides.length - 1))), [slides.length]);

  useEffect(() => {
    const onKey = (event) => {
      if (event.target instanceof HTMLElement && event.target.closest("input, textarea, select")) return;
      const next = slideForKey(event.key, index, slides.length);
      if (next === null) return;
      event.preventDefault();
      setIndex(next);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [index, slides.length]);

  const fullscreen = () => {
    const node = document.documentElement;
    if (document.fullscreenElement) document.exitFullscreen?.();
    // Bewusst still: verweigert der Browser das Vollbild, bleibt die Ansicht einfach im Fenster.
    else node.requestFullscreen?.().catch(() => {});
  };

  const back = `/admin/vereinsjahr${year ? `?jahr=${encodeURIComponent(year)}` : ""}`;
  if (error) {
    return (
      <main className="min-h-screen bg-black text-white grid place-items-center p-10">
        <div className="text-center" role="alert" data-testid="beamer-error">
          <p className="text-3xl">{error}</p>
          <Link to={back} className="tls-btn tls-btn--secondary inline-flex mt-6 px-5 py-3 rounded-sm">Zurück zur Verwaltung</Link>
        </div>
      </main>
    );
  }
  if (!doc) return <main className="min-h-screen bg-black" aria-busy="true" data-testid="beamer-loading" />;

  const slide = slides[index];
  return (
    <main className="min-h-screen bg-black text-white flex flex-col" data-testid="beamer">
      <div className="flex-1 flex items-center px-[6vw] py-[5vh]">
        <div key={slide.key} className="tls-year-slide w-full" data-testid={`beamer-slide-${slide.key}`} aria-live="polite">
          {slide.kind === "title" && <TitleSlide doc={doc} />}
          {slide.kind === "section" && <ClubYearSection section={slide.section} sizes={BEAMER_SIZES} variant="beamer" playKey={`${slide.key}-${index}`} headingLevel={2} />}
          {slide.kind === "end" && <EndSlide doc={doc} />}
        </div>
      </div>
      <nav className="flex items-center gap-3 px-6 py-4 text-white/60" aria-label="Folien">
        <Link to={back} className="tls-btn tls-btn--quiet inline-flex items-center gap-2 px-3 py-2 rounded-sm" data-testid="beamer-close">
          <X className="w-5 h-5" aria-hidden="true" /> Schließen
        </Link>
        <div className="flex-1 flex justify-center gap-2" aria-hidden="true">
          {slides.map((item, i) => <span key={item.key} className={`h-1.5 w-8 rounded-full ${i === index ? "bg-brand" : "bg-white/20"}`} />)}
        </div>
        <span className="tabular-nums" data-testid="beamer-position">{index + 1} / {slides.length}</span>
        <button type="button" className="tls-btn tls-btn--quiet inline-flex items-center px-3 py-2 rounded-sm disabled:opacity-40" onClick={() => go((i) => i - 1)} disabled={index === 0} aria-label="Vorige Folie" data-testid="beamer-prev">
          <ChevronLeft className="w-6 h-6" aria-hidden="true" />
        </button>
        <button type="button" className="tls-btn tls-btn--quiet inline-flex items-center px-3 py-2 rounded-sm disabled:opacity-40" onClick={() => go((i) => i + 1)} disabled={index === slides.length - 1} aria-label="Nächste Folie" data-testid="beamer-next">
          <ChevronRight className="w-6 h-6" aria-hidden="true" />
        </button>
        <button type="button" className="tls-btn tls-btn--quiet inline-flex items-center px-3 py-2 rounded-sm" onClick={fullscreen} aria-label="Vollbild" data-testid="beamer-fullscreen">
          <Maximize className="w-5 h-5" aria-hidden="true" />
        </button>
      </nav>
    </main>
  );
}
