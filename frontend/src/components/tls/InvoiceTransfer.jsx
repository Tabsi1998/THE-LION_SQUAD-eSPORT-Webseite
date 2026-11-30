import { useEffect, useId, useRef, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { Check, ChevronDown, Copy, QrCode } from "lucide-react";
import { toast } from "sonner";
import { epcPayload, transferLines, transferSummary } from "@/lib/epcQr";

// Zahlungs-QR-Code (#1244): neben „Bezahlen“ die Angaben für eine Überweisung - je Zeile „Kopieren“ - und ein EPC-QR-Code
// („GiroCode“) für „Zahlen mit Code“ in der Banking-App. Die Angaben nennt der Server (`transfer`), den Code baut der
// Browser. Am Handy zuerst die Kopier-Zeilen (am selben Gerät lässt sich der Code nicht scannen), der Code klappt zum
// Scannen mit einem zweiten Gerät auf; ab Tablet steht er neben der Rechnung.

const COPIED_MS = 1800;

/** Die Kopier-Zeilen - unter den Angaben der Rechnung. */
export function TransferLines({ invoiceKey, transfer }) {
  const [copied, setCopied] = useState("");
  const [status, setStatus] = useState("");
  const timer = useRef(null);
  useEffect(() => () => clearTimeout(timer.current), []);
  const lines = transferLines(transfer);
  if (!lines.length) return null;

  const copy = async (line) => {
    try {
      if (!navigator.clipboard?.writeText) throw new Error("clipboard");
      await navigator.clipboard.writeText(line.copy);
      setCopied(line.key);
      setStatus(`${line.label} kopiert`);
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setCopied(""), COPIED_MS);
    } catch {
      toast.error("Kopieren hat nicht geklappt – bitte den Wert markieren und kopieren.");
    }
  };

  return (
    <div className="mt-4 border-t border-white/10 pt-3" data-testid={`invoice-transfer-${invoiceKey}`}>
      <div className="tls-type-label text-white/55 mb-1.5">Oder selbst überweisen</div>
      <ul className="divide-y divide-white/5">
        {lines.map((line) => {
          const done = copied === line.key;
          return (
            <li key={line.key} className="flex items-center gap-3 py-1.5 min-h-11">
              {/* Am Handy Bezeichnung über dem Wert - so passt die IBAN in eine Zeile; ab Tablet nebeneinander. */}
              <div className="flex-1 min-w-0 sm:flex sm:items-center sm:gap-3">
                <div className="sm:w-36 sm:shrink-0 tls-type-small text-white/45">{line.label}</div>
                <div className={`min-w-0 tls-type-small text-white/90 break-words select-text ${line.key === "iban" || line.key === "amount" ? "tabular-nums" : ""}`} data-testid={`invoice-transfer-${invoiceKey}-${line.key}`}>
                  {line.shown}
                </div>
              </div>
              <button
                type="button"
                onClick={() => copy(line)}
                aria-label={`${line.label} kopieren`}
                data-testid={`invoice-copy-${invoiceKey}-${line.key}`}
                className={`shrink-0 inline-flex items-center justify-center gap-1.5 min-w-[6.5rem] min-h-11 sm:min-h-9 px-2.5 border rounded-sm tls-type-label select-none touch-manipulation transition-[transform,color,border-color] duration-150 ease-out active:scale-[0.97] ${done ? "border-ok/50 text-ok" : "border-white/15 text-white/70 [@media(hover:hover)_and_(pointer:fine)]:hover:text-white [@media(hover:hover)_and_(pointer:fine)]:hover:border-white/30"}`}
              >
                <span className="relative w-3.5 h-3.5" aria-hidden="true">
                  <Copy className={`absolute inset-0 w-3.5 h-3.5 transition-[opacity,transform] duration-150 ease-out ${done ? "opacity-0 scale-75" : "opacity-100 scale-100"}`} />
                  <Check className={`absolute inset-0 w-3.5 h-3.5 transition-[opacity,transform] duration-150 ease-out ${done ? "opacity-100 scale-100" : "opacity-0 scale-75"}`} />
                </span>
                {done ? "Kopiert" : "Kopieren"}
              </button>
            </li>
          );
        })}
      </ul>
      <div className="sr-only" role="status" aria-live="polite" data-testid={`invoice-copy-status-${invoiceKey}`}>{status}</div>
    </div>
  );
}

/** Der Code: ab Tablet neben der Rechnung, am Handy aufklappbar. */
export function TransferQr({ invoiceKey, transfer }) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const payload = epcPayload(transfer);
  if (!payload) return null;
  const label = `Zahlungs-QR-Code für die Banking-App – ${transferSummary(transfer)}`;

  return (
    <div className="sm:w-44 shrink-0">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-controls={panelId}
        data-testid={`invoice-qr-toggle-${invoiceKey}`}
        className="sm:hidden w-full inline-flex items-center justify-between gap-2 min-h-11 px-3 border border-white/15 rounded-sm tls-type-label text-white/75 select-none touch-manipulation transition-transform duration-150 ease-out active:scale-[0.98]"
      >
        <span className="inline-flex items-center gap-2"><QrCode className="w-4 h-4" aria-hidden="true" /> QR-Code für ein zweites Gerät</span>
        <ChevronDown className={`w-4 h-4 transition-transform duration-200 ease-out ${open ? "rotate-180" : ""}`} aria-hidden="true" />
      </button>
      <div id={panelId} className={`${open ? "block motion-safe:animate-in motion-safe:fade-in-0 motion-safe:slide-in-from-top-1 motion-safe:duration-200" : "hidden"} sm:block mt-3 sm:mt-0`} data-testid={`invoice-qr-${invoiceKey}`}>
        <figure className="flex flex-col items-center gap-2">
          <div role="img" aria-label={label} className="bg-white p-2 rounded-sm shadow-[0_0_0_1px_rgba(255,255,255,0.08)]">
            <QRCodeSVG value={payload} size={152} level="M" marginSize={1} bgColor="#FFFFFF" fgColor="#000000" aria-hidden="true" focusable="false" />
          </div>
          <figcaption className="tls-type-small text-white/50 text-center max-w-[11rem]">In der Banking-App „Zahlen mit Code“ wählen und scannen.</figcaption>
        </figure>
      </div>
    </div>
  );
}
