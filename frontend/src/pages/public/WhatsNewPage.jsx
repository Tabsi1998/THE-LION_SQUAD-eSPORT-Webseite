import { useEffect, useMemo } from "react";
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

// „Neu auf der Website“ (#1240): je Neuerung ein Satz mit Datum, die neuesten oben, höchstens die letzten 30. Die
// Sätze kommen aus `src/whatsnew.json`; beim Öffnen verschwindet der Punkt am Link in der Fußzeile.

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
