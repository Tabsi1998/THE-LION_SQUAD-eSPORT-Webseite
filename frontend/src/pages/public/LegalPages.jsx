import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { api } from "@/lib/api";
import { formatOfficialDate } from "@/lib/datetime";
import { SkeletonLines } from "@/components/tls/Skeleton";

// Rechtstexte kommen fertig als Abschnitte vom Backend (#545, eine Quelle für Website und Crawler-Vorschau):
// Datenschutz aus den Schaltern, die wirklich an sind, Impressum aus den öffentlichen Vereinsdaten. Hier wird
// nur noch gerendert: Absätze mit **fett** und [Text](Adresse), Listen, Begriff/Wert-Zeilen und freie Vereinstexte.
// Gesetzt wird im selben Lesetext wie News und Event-Texte (#1308, .prose-cms): Einleitung als Vorspann, 70 Zeichen
// Spalte, Abschnittstitel in Outfit, Listen mit cyanem Strich, Links mit leisem Unterstrich.

const INLINE_RE = /(\*\*[^*]+\*\*|\[[^\]]+\]\((?:\/|mailto:|https?:\/\/)[^)\s]+\))/g;
const LINK_RE = /^\[([^\]]+)\]\(([^)]+)\)$/;

const PAGE_META = {
  privacy: { title: "Datenschutzerklärung", intro: "Informationen zur Verarbeitung personenbezogener Daten auf dieser Vereinsplattform." },
  imprint: { title: "Impressum", intro: "Anbieterkennzeichnung, Offenlegung und Kontaktinformationen des Vereins." },
  terms: { title: "Nutzungsbedingungen", intro: "Regeln für Konten, Community-Funktionen und Wettbewerbe." },
};

// Rechtstexte tragen das amtliche Datum „23.05.2026“ (#1307).
function formatLegalDate(value) {
  return formatOfficialDate(value);
}

export function Inline({ text }) {
  const parts = String(text || "").split(INLINE_RE).filter(Boolean);
  return parts.map((piece, index) => {
    if (piece.startsWith("**") && piece.endsWith("**") && piece.length > 4) {
      return <strong key={index}>{piece.slice(2, -2)}</strong>;
    }
    const match = piece.match(LINK_RE);
    if (match) {
      const [, label, href] = match;
      if (href.startsWith("/")) return <Link key={index} to={href}>{label}</Link>;
      if (href.startsWith("mailto:")) return <a key={index} href={href}>{label}</a>;
      return <a key={index} href={href} target="_blank" rel="noreferrer">{label}</a>;
    }
    return piece;
  });
}

function LegalArticle({ title, intro, updatedAt, children }) {
  useDocumentTitle(title, intro, { robots: "noindex, follow" });
  const formattedUpdatedAt = formatLegalDate(updatedAt);

  return (
    <PublicLayout>
      <div className="tls-container tls-section">
        <article className="tls-read">
          <Breadcrumbs items={[{ label: title }]} />
          <p className="mt-4 tls-type-label text-brand">Rechtliches</p>
          <h1 className="tls-type-title mt-2">{title}</h1>
          <p className="mt-3 tls-lead" data-testid="legal-intro">{intro}</p>
          {formattedUpdatedAt && <p className="mt-2 tls-type-small text-quiet">Stand: {formattedUpdatedAt}</p>}
          <div className="mt-10 prose-cms" data-testid="legal-body">{children}</div>
        </article>
      </div>
    </PublicLayout>
  );
}

export function Section({ title, children, id }) {
  return (
    <section className="border-t border-white/10 pt-6" id={id}>
      <h2>{title}</h2>
      {children}
    </section>
  );
}

function InfoList({ rows }) {
  if (!rows?.length) return null;
  return (
    <dl className="mb-4 grid sm:grid-cols-[210px_1fr] gap-x-5 gap-y-2">
      {rows.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-quiet">{label}</dt>
          <dd className="text-white break-words">
            {Array.isArray(value) ? value.map((line) => <div key={line}><Inline text={line} /></div>) : <Inline text={value} />}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function LegalDataNotice({ ready }) {
  if (ready !== false) return null;
  return (
    <div data-testid="legal-data-incomplete" className="mb-8 rounded-sm border border-warn/30 bg-warn/10 p-4 text-white/85">
      Die rechtlichen Kontaktdaten sind derzeit nicht vollständig verfügbar. Bitte nutze bei Fragen das Kontaktformular.
    </div>
  );
}

export function Block({ block }) {
  if (block.type === "p") return <p data-testid={block.testid}><Inline text={block.text} /></p>;
  if (block.type === "list") {
    return (
      <ul data-testid={block.testid}>
        {block.items.map((item) => <li key={item}><Inline text={item} /></li>)}
      </ul>
    );
  }
  if (block.type === "info") return <InfoList rows={block.rows} />;
  if (block.type === "text") {
    return <div className="mb-4 rounded-sm border border-white/10 bg-[#121212] p-4 whitespace-pre-line text-white/80">{block.text}</div>;
  }
  return null;
}

export function LegalPage({ page }) {
  const meta = PAGE_META[page];
  const [doc, setDoc] = useState(null);
  const load = useCallback(async () => {
    try {
      const { data } = await api.get(`/settings/public/legal/${page}`);
      // Nur eine Antwort mit Abschnitten ist eine Rechtsseite - alles andere zeigt die leere Seite mit Titel.
      setDoc(data && Array.isArray(data.sections) ? data : { ...meta, legal_ready: data?.legal_ready, sections: [] });
    } catch {
      setDoc((current) => current || { sections: [] });
    }
  }, [page, meta]);
  useEffect(() => { load(); }, [load]);
  useApiInvalidation(load, ["settings", "branding"]);

  return (
    <LegalArticle title={doc?.title || meta.title} intro={doc?.intro || meta.intro} updatedAt={doc?.updated_at}>
      <LegalDataNotice ready={doc?.legal_ready} />
      {doc === null ? (
        // Platz für den Text (#1231): die Fußzeile bleibt unten, bis er da ist.
        <SkeletonLines lines={14} label="Text wird geladen" className="min-h-[100svh]" testId="legal-loading" />
      ) : (
        doc.sections.map((section) => (
          <Section key={section.id} id={section.id} title={section.title}>
            {section.blocks.map((block, index) => <Block key={`${section.id}-${index}`} block={block} />)}
          </Section>
        ))
      )}
    </LegalArticle>
  );
}

export function PrivacyPage() {
  return <LegalPage page="privacy" />;
}

export function ImprintPage() {
  return <LegalPage page="imprint" />;
}

export function TermsPage() {
  return <LegalPage page="terms" />;
}
