import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Check, Clock } from "lucide-react";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { api, formatApiError } from "@/lib/api";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { motionAllowed } from "@/lib/motion";
import { STATION_CHECKIN_POLL_MS, checkinHeadline, keepPolling, softBuzz, stationCheckinPath } from "@/lib/stationCheckin";
import "@/components/tls/live/live.css";

// Selbst-Check-in an der Station per QR (#1654): der QR-Code an der Station öffnet diese Seite. Sie meldet einmal
// „angetreten“ (POST) und fragt danach im Takt, bis alle da sind und das Spiel läuft. Ruhig: der Haken setzt sich sanft,
// wer da ist, rückt in der Aufstellung nach vorn, beim Start leuchtet der Rahmen einmal auf - nur transform/opacity,
// mit „Bewegung reduzieren“ steht alles sofort.
export default function StationCheckinPage() {
  const { slug, stationId } = useParams();
  const [searchParams] = useSearchParams();
  const code = searchParams.get("code") || "";
  const [view, setView] = useState(null);
  const [error, setError] = useState("");
  const sent = useRef(false);
  const lastState = useRef("");
  useDocumentTitle("Antreten an der Station", "Selbst-Check-in an der Station.", { robots: "noindex, nofollow" });

  const apply = useCallback((data) => {
    const motion = motionAllowed();
    if (data.state !== lastState.current && (data.state === "running" || (data.state === "called" && data.mine))) softBuzz(undefined, motion, data.state === "running" ? [20, 60, 20] : 30);
    lastState.current = data.state;
    setView(data);
  }, []);

  useEffect(() => {
    if (sent.current || !slug || !stationId) return;
    sent.current = true;
    api.post(stationCheckinPath(slug, stationId), { code })
      .then(({ data }) => apply(data))
      .catch((err) => setError(formatApiError(err.response?.data?.detail) || "Das Antreten hat nicht geklappt."));
  }, [apply, code, slug, stationId]);

  useEffect(() => {
    if (!keepPolling(view)) return undefined;
    const timer = window.setTimeout(() => {
      api.get(stationCheckinPath(slug, stationId), { params: { code } })
        .then(({ data }) => apply(data))
        .catch(() => setView((current) => ({ ...current })));
    }, STATION_CHECKIN_POLL_MS);
    return () => window.clearTimeout(timer);
  }, [apply, code, slug, stationId, view]);

  const tournament = view?.tournament;
  return (
    <PublicLayout>
      <div className="mx-auto max-w-md px-4 py-8">
        <section className="tls-checkin-frame relative rounded-sm border border-white/10 bg-[#121212] p-4" data-started={view?.state === "running" || undefined} data-testid="station-checkin">
          <p className="tls-type-label text-white/50">Antreten</p>
          <h1 className="mt-1 tls-type-title text-white [overflow-wrap:anywhere]" data-testid="station-checkin-station">{view?.station_text || "Station"}</h1>
          {tournament?.title ? <p className="mt-1 tls-type-small text-white/60">{tournament.title}</p> : null}
          {error ? (
            <p className="mt-4 rounded-sm border border-warn/30 bg-warn/5 px-3 py-2 tls-type-small text-warn" role="alert" data-testid="station-checkin-error">{error}</p>
          ) : null}
          {!view && !error ? <p className="mt-4 tls-type-small text-white/60" role="status">Einen Moment …</p> : null}
          {view ? (
            <>
              <p className="mt-4 tls-type-body font-bold text-white" role="status" aria-live="polite" data-testid="station-checkin-headline">{checkinHeadline(view)}</p>
              {view.lineup?.length ? (
                <ul className="mt-3 space-y-2" data-testid="station-checkin-lineup">
                  {view.lineup.map((row) => (
                    <li key={`${row.registration_id}-${row.appeared ? "da" : "fehlt"}`} className="tls-checkin-row flex items-center gap-2 rounded-sm border border-white/10 bg-white/[0.03] px-3 py-2" data-appeared={row.appeared || undefined} data-testid={`station-checkin-row-${row.registration_id}`}>
                      {row.appeared ? (
                        <Check className="tls-station-tick h-4 w-4 shrink-0 text-ok" aria-label="angetreten" />
                      ) : (
                        <Clock className="h-4 w-4 shrink-0 text-white/60" aria-label="noch nicht da" />
                      )}
                      <span className={`min-w-0 [overflow-wrap:anywhere] tls-type-small ${row.appeared ? "text-white" : "text-white/60"}`}>{row.name}{row.own ? " (du)" : ""}</span>
                    </li>
                  ))}
                </ul>
              ) : null}
              {view.match_id ? (
                <Link to={`/matches/${view.match_id}`} className="tls-btn tls-btn--secondary mt-4 inline-flex min-h-[44px] w-full items-center justify-center rounded-sm px-4 py-2 tls-type-label" data-testid="station-checkin-match">Zum Spiel</Link>
              ) : null}
            </>
          ) : null}
        </section>
      </div>
    </PublicLayout>
  );
}
