import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Printer, RefreshCw } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";
import { BrandedQRCode } from "@/components/tls/BrandedQRCode";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";

// QR-Code zum Antreten an einer Station (#1654): ein A4-Blatt für die Station - hell für den Drucker, aus zwei Metern
// lesbar. Der Code der Station steht nur im QR-Code; er bleibt gültig, ein neuer Druck zeigt denselben. Den Weg holt
// nur, wer die Station bedienen darf (GET …/live-queue/station-code). „Neuer Code“ macht den alten Aushang (und Fotos
// davon) wertlos - danach neu drucken.
export default function StationQrPage() {
  const { slug, stationId } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [renewing, setRenewing] = useState(false);
  useDocumentTitle(data ? `QR-Code – ${data.station_text}` : "QR-Code zum Antreten", "QR-Code zum Antreten an der Station.", { robots: "noindex, nofollow" });

  useEffect(() => {
    let cancelled = false;
    api.get(`/tournaments/${encodeURIComponent(slug)}/live-queue/station-code`, { params: { station_id: stationId } })
      .then(({ data: body }) => { if (!cancelled) setData(body); })
      .catch((reason) => { if (!cancelled) setError(formatRequestError(reason, "Der QR-Code konnte nicht geladen werden.")); });
    return () => { cancelled = true; };
  }, [slug, stationId]);

  const renew = async () => {
    if (!window.confirm("Neuen Code erzeugen? Der alte Aushang gilt dann nicht mehr – bitte danach neu drucken.")) return;
    setRenewing(true);
    try {
      const { data: body } = await api.post(`/tournaments/${encodeURIComponent(slug)}/live-queue/station-code/renew`, { station_id: stationId });
      setData(body);
      setError("");
    } catch (reason) {
      setError(formatRequestError(reason, "Der neue Code konnte nicht erzeugt werden."));
    } finally {
      setRenewing(false);
    }
  };

  const url = data?.path ? `${window.location.origin}${data.path}` : "";
  return (
    <div className="min-h-screen bg-[#0A0A0A] text-white print:bg-white print:min-h-0">
      <style>{"@page { size: A4 portrait; margin: 0; } @media print { html, body { background: #fff !important; } .tls-poster { -webkit-print-color-adjust: exact; print-color-adjust: exact; } }"}</style>
      <div className="max-w-[820px] mx-auto px-4 py-4 flex flex-wrap items-center justify-between gap-3 print:hidden">
        <Link to={`/tournaments/${encodeURIComponent(slug)}/leitung?reiter=stationen`} className="tls-btn tls-btn--quiet inline-flex min-h-[40px] items-center gap-2 px-4 py-2 rounded-sm tls-type-label">
          <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" /> Zur Turnierleitung
        </Link>
        {data?.enabled ? (
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={renew} disabled={renewing} data-testid="station-qr-renew" className="tls-btn tls-btn--quiet inline-flex min-h-[40px] items-center gap-2 px-4 py-2 rounded-sm tls-type-label">
              <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" /> Neuer Code
            </button>
            <button type="button" onClick={() => window.print()} data-testid="station-qr-print" className="tls-btn tls-btn--primary inline-flex min-h-[40px] items-center gap-2 px-5 py-2 rounded-sm tls-type-label">
              <Printer className="w-4 h-4" aria-hidden="true" /> Drucken
            </button>
          </div>
        ) : null}
      </div>

      {error ? <p className="max-w-[820px] mx-auto px-4 text-warn" role="alert">{error}</p> : null}
      {data && !data.enabled ? (
        <div className="max-w-[820px] mx-auto px-4" data-testid="station-qr-off">
          <div className="border border-brand/40 bg-brand/5 rounded-sm p-4 tls-type-small text-white/80">
            Der Selbst-Check-in ist für dieses Turnier aus – ein Scan würde nichts bewirken. Einschalten kannst du ihn beim
            Turnier unter „Selbst-Check-in an der Station per QR“.
          </div>
        </div>
      ) : null}

      {data?.enabled ? (
        <div className="px-4 pb-10 print:p-0">
          <article
            className="tls-poster mx-auto flex w-full max-w-[794px] aspect-[210/297] flex-col bg-white text-[#0A0A0A] shadow-[0_24px_60px_rgba(0,0,0,0.45)] px-[7%] pt-[7%] pb-[6%] print:shadow-none print:w-[210mm] print:h-[297mm] print:max-w-none print:aspect-auto"
            data-testid="station-qr-sheet"
          >
            <header className="flex items-baseline justify-between gap-4 border-b-2 border-[#0A0A0A] pb-3 tls-type-label">
              <span>THE LION SQUAD - eSPORTS</span>
              <span className="text-[#0A0A0A]/60">Antreten</span>
            </header>
            <h1 className="mt-[6%] tls-type-title leading-[0.92] [text-wrap:balance] break-words" data-testid="station-qr-station">{data.station_text}</h1>
            <div className="mt-auto flex flex-col items-center">
              <div className="rounded-[6px] border-2 border-[#0A0A0A] p-[2.5%] w-[62%]">
                <BrandedQRCode value={url} size={440} accent="#0A0A0A" className="!w-full !h-auto [&_svg]:w-full [&_svg]:h-auto" />
              </div>
              <p className="mt-[4%] text-center tls-type-title leading-none">Aufgerufen? Scannen!</p>
              <p className="mt-3 max-w-[32ch] text-center tls-type-body leading-snug text-[#0A0A0A]/75">
                Mit deinem Konto scannen, wenn du hier aufgerufen bist. Sind alle da, startet das Spiel von selbst.
              </p>
            </div>
            <footer className="mt-auto border-t border-[#0A0A0A]/25 pt-3 tls-type-small text-[#0A0A0A]/65">
              Fragen? Die Turnierleitung hilft gern.
            </footer>
          </article>
        </div>
      ) : null}
    </div>
  );
}
