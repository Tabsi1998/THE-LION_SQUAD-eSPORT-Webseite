import { Suspense, useRef, useState } from "react";
import { Footprints } from "lucide-react";
import { merkeTour, tour, tourGesehen } from "@/hilfe/touren";
import { lazyPage } from "@/lib/chunkReload";

// „Zeig mir wie“ (#2296): startet die geführte Tour auf dieser Seite. Die Tour-Ebene samt FAQ-Texten kommt erst mit dem
// Klick (eigener Chunk) - der Knopf selbst trägt nur die kleine Tour-Liste. Ein Punkt zeigt, dass dieser Browser die
// Tour noch nicht gesehen hat; nach dem ersten Mal (fertig oder abgebrochen) ist er weg. lazyPage lädt nach einem Deploy
// einmal neu, falls der alte Chunk weg ist (lib/chunkReload).
const TourOverlay = lazyPage(() => import("@/hilfe/TourOverlay"));

export function TourButton({ id, className = "" }) {
  const def = tour(id);
  const [open, setOpen] = useState(false);
  const [seen, setSeen] = useState(() => tourGesehen(id));
  const buttonRef = useRef(null);
  if (!def) return null;
  const close = () => {
    merkeTour(id);
    setSeen(true);
    setOpen(false);
    buttonRef.current?.focus();
  };
  return (
    <>
      <button ref={buttonRef} type="button" onClick={() => setOpen(true)} data-testid={`tour-start-${id}`} data-seen={seen ? "true" : "false"}
        aria-label={`Zeig mir wie: ${def.titel}`} aria-expanded={open}
        className={`tls-btn tls-btn--quiet relative inline-flex min-h-9 shrink-0 items-center gap-1.5 rounded-sm px-3 py-1.5 tls-type-label ${className}`}>
        <Footprints className="h-3.5 w-3.5" aria-hidden="true" /> Zeig mir wie
        {seen ? null : <span className="absolute -right-1 -top-1 h-2.5 w-2.5 rounded-full bg-brand" aria-hidden="true" data-testid={`tour-new-${id}`} />}
      </button>
      {open ? (
        <Suspense fallback={null}>
          <TourOverlay id={id} onClose={close} />
        </Suspense>
      ) : null}
    </>
  );
}
