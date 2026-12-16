import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { SkeletonDetailHeader, SkeletonLines } from "@/components/tls/Skeleton";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api } from "@/lib/api";
import { introParagraphs } from "@/lib/clubYear";
import { ClubYearSection } from "@/components/tls/clubYear/ClubYearSection";

// Öffentlicher Rückblick „Das Vereinsjahr <Jahr>“ (#1959): /verein/jahr/<jahr> - nur, wenn die Verwaltung das Jahr freigegeben
// hat (sonst 404 vom Server). Dieselben Abschnitte wie PDF und Beamer, nur Summen, keine Personen. Nicht in der Sitemap,
// `noindex` - die Seite ist für Mitglieder und Social Media gedacht, nicht für die Suche.

export default function ClubYearPage() {
  const { year } = useParams();
  const [doc, setDoc] = useState(null);
  const [state, setState] = useState("loading");
  useDocumentTitle(doc ? doc.title : "Vereinsjahr", doc ? `${doc.title} – die Zahlen des Jahres, nur Summen.` : "", { robots: "noindex, follow" });

  useEffect(() => {
    let alive = true;
    setState("loading");
    api.get(`/vereinsjahr/${encodeURIComponent(year)}`)
      .then(({ data }) => { if (alive) { setDoc(data.document); setState("ok"); } })
      .catch((err) => { if (alive) setState(err?.response?.status === 404 ? "missing" : "failed"); });
    return () => { alive = false; };
  }, [year]);

  if (state === "missing" || state === "failed") {
    return (
      <PublicLayout>
        <section className="mx-auto max-w-3xl px-4 py-16 text-center" data-testid={`vereinsjahr-${state}`}>
          <h1 className="tls-type-title">{state === "missing" ? "Kein Rückblick für dieses Jahr" : "Gerade nicht erreichbar"}</h1>
          <p className="mt-3 text-white/70">{state === "missing" ? "Für dieses Jahr gibt es noch keinen öffentlichen Rückblick." : "Der Rückblick konnte gerade nicht geladen werden. Versuch es gleich noch einmal."}</p>
          <Link to="/about" className="tls-btn tls-btn--secondary mt-6 inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Über den Verein</Link>
        </section>
      </PublicLayout>
    );
  }
  if (!doc) {
    return (
      <PublicLayout>
        <div className="tls-container tls-section"><SkeletonDetailHeader label="Lade den Rückblick" /><SkeletonLines lines={6} className="mt-6" label="Lade den Rückblick" /></div>
      </PublicLayout>
    );
  }
  return (
    <PublicLayout>
      <div className="tls-container">
        <article className="max-w-5xl pb-16 pt-6" data-testid="vereinsjahr-page">
          <Breadcrumbs className="mb-4" items={[{ label: "Verein", to: "/about" }, { label: doc.title }]} />
          <header className="mb-10">
            <span className="tls-type-label text-brand">{doc.kicker.replace(" · Generalversammlung", "")}</span>
            <h1 className="tls-type-title mt-1 tls-wrap" data-testid="vereinsjahr-title">{doc.title}</h1>
            <p className="tls-type-small text-white/50 mt-2">{doc.meta}</p>
            {introParagraphs(doc.intro).map((part) => <p key={part} className="tls-type-body text-white/80 mt-4 max-w-3xl">{part}</p>)}
          </header>
          <div className="space-y-12">
            {doc.sections.map((section) => <ClubYearSection key={section.key} section={section} />)}
          </div>
          {doc.sections.length === 0 && <p className="tls-type-body text-white/60">Für dieses Jahr gibt es noch keine Zahlen.</p>}
          <p className="tls-type-small text-white/45 mt-12 max-w-3xl">{doc.info}</p>
        </article>
      </div>
    </PublicLayout>
  );
}
