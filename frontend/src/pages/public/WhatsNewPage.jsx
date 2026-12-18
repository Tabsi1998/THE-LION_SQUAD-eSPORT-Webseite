import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { formatWhen } from "@/lib/datetime";
import { dayNoon } from "@/lib/vienna";
import { markWhatsNewSeen, whatsNewItems } from "@/lib/whatsNew";
import whatsNew from "@/whatsnew.json";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { LazyImg } from "@/components/tls/LazyImg";
import { api } from "@/lib/api";
import { markUpdateSeen, paragraphs } from "@/lib/memberUpdates";

// „Neu auf der Website“ (#1240): je Neuerung ein Satz mit Datum, die neuesten oben, höchstens die letzten 30. Die
// Sätze kommen aus `src/whatsnew.json`; beim Öffnen verschwindet der Punkt am Link in der Fußzeile.
// Darüber (#3056) die freigegebenen Update-Notizen aus der Verwaltung - ein paar Sätze je Update, die neueste oben. Wer
// die Seite öffnet, hat die neueste gesehen: die Karte auf dem Dashboard kommt dann nicht mehr.

function UpdateNotes() {
  const [notes, setNotes] = useState([]);
  useEffect(() => {
    let alive = true;
    api.get("/member-updates")
      .then(({ data }) => {
        const items = Array.isArray(data?.items) ? data.items : [];
        if (!alive) return;
        setNotes(items);
        if (items[0]) markUpdateSeen(items[0]);
      })
      .catch(() => {}); // Bewusst still: scheitert die Abfrage, steht nur die Liste darunter da - die Seite geht ohne die Notizen.
    return () => { alive = false; };
  }, []);
  if (!notes.length) return null;
  return (
    <section className="mt-10 space-y-6" aria-label="Updates" data-testid="member-updates">
      {notes.map((note) => (
        <article key={note.id} className="border border-white/10 rounded-sm overflow-hidden" data-testid={`member-update-${note.id}`}>
          {note.image_url ? <LazyImg src={note.image_url} alt="" sizes="(min-width: 768px) 768px, 100vw" className="w-full max-h-64 object-cover" /> : null}
          <div className="p-5">
            <p className="tls-type-label text-white/45 tabular-nums">
              {note.published_at ? <time dateTime={note.published_at}>{formatWhen(note.published_at, { time: false })}</time> : null}
              {note.version ? ` · Version ${note.version}` : ""}
            </p>
            <h2 className="tls-type-section mt-1 wrap-break-word">{note.title}</h2>
            {paragraphs(note.text).map((part, index) => (
              <p key={index} className="text-white/85 leading-relaxed mt-2 whitespace-pre-line wrap-break-word">{part}</p>
            ))}
          </div>
        </article>
      ))}
    </section>
  );
}

export default function WhatsNewPage({ data = whatsNew }) {
  const items = useMemo(() => whatsNewItems(data), [data]);
  useDocumentTitle("Neu auf der Website", "Die letzten Neuerungen auf der Website von THE LION SQUAD - eSPORTS, je in einem Satz.");

  useEffect(() => {
    markWhatsNewSeen(items);
  }, [items]);

  return (
    <PublicLayout>
      <div className="tls-container tls-section">
        <article className="tls-read">
          <Breadcrumbs items={[{ label: "Start", to: "/" }, { label: "Neu" }]} />
          <p className="mt-4 tls-type-label text-brand">Website</p>
          <h1 className="tls-type-title mt-2"><ShortCaps>Neu auf der Website</ShortCaps></h1>
          <p className="mt-3 text-white/60 max-w-2xl">Die letzten Neuerungen, je in einem Satz.</p>
          <UpdateNotes />
          {items.length > 0 ? (
            <ol className="mt-10 border-t border-white/10" data-testid="whatsnew-list">
              {items.map((item, index) => (
                <li key={`${item.date}-${index}`} data-testid={`whatsnew-item-${index}`} className="grid gap-1 sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-6 py-4 border-b border-white/10">
                  <time dateTime={item.date} className="tls-type-label text-white/45 tabular-nums sm:pt-0.5">
                    {formatWhen(dayNoon(item.date), { time: false })}
                  </time>
                  <p className="text-white/85 leading-relaxed">
                    {item.text}
                    {item.link && (
                      <>
                        {" "}
                        <Link to={item.link} className="inline-flex items-center gap-1 text-brand hover:underline whitespace-nowrap">
                          Ansehen <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
                        </Link>
                      </>
                    )}
                  </p>
                </li>
              ))}
            </ol>
          ) : (
            <p className="mt-10 text-white/45" data-testid="whatsnew-empty">Gerade gibt es nichts Neues.</p>
          )}
        </article>
      </div>
    </PublicLayout>
  );
}
