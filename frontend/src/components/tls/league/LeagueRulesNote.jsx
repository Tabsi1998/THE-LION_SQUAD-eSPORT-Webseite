// Das Regelwerk auf Team-Seite und Matchseite (docs/LIGA.md, #2269): die gültige Fassung mit Weg zu Text und PDF und - nur für das eigene
// Co-Team - der Stand der Zustimmung. Verlangt eine neue Fassung Zustimmung, steht „Neue Fassung, bitte zustimmen“ mit Weg dorthin.
import { Link } from "react-router-dom";
import { AlertTriangle, Check, FileText, ScrollText } from "lucide-react";
import { API } from "@/lib/api";
import { dayLabel } from "@/lib/leagueRules";
import { formatWhen } from "@/lib/datetime";


/** „open“: zustimmen; „agreed“: schon zugestimmt; null: nichts gefordert oder nicht das eigene Co-Team. */
export function rulesConsentState(rules) {
  const consent = rules?.consent;
  if (!consent?.required) return null;
  return consent.agreed ? "agreed" : "open";
}

export function LeagueRulesNote({ rules, terms = null, testId = "league-rules-note", className = "" }) {
  // Solo-Liga (#2815): Zugestimmt hat die Person selbst - ohne Profil wie bisher das Co-Team.
  const say = terms?.say || ((team) => team);
  if (!rules?.url) return null;
  const state = rulesConsentState(rules);
  const pdfHref = rules.pdf_url ? `${API}${String(rules.pdf_url).replace(/^\/api/, "")}` : null;
  return (
    <div className={`rounded-sm border px-4 py-3 tls-type-small ${state === "open" ? "border-warn/40 bg-warn/5" : "border-white/10 bg-[#121212]"} ${className}`}
      data-testid={testId} data-consent={state || "none"}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <Link to={rules.url} className="inline-flex items-center gap-1.5 font-bold text-white hover:text-brand" data-testid={`${testId}-link`}>
          <ScrollText className="h-4 w-4 text-brand" aria-hidden="true" /> Regelwerk
        </Link>
        <span className="text-white/65" data-testid={`${testId}-version`}>{rules.label}{rules.valid_from ? ` · gültig ab ${dayLabel(rules.valid_from)}` : ""}</span>
        {pdfHref ? (
          <a href={pdfHref} target="_blank" rel="noopener noreferrer" className="tls-hit inline-flex items-center gap-1 tls-type-label text-white/60 hover:text-brand" data-testid={`${testId}-pdf`}>
            <FileText className="h-3.5 w-3.5" aria-hidden="true" /> PDF
          </a>
        ) : null}
      </div>
      {state === "open" ? (
        <p role="status" className="mt-2 flex items-start gap-2 text-white/85" data-testid={`${testId}-consent`}>
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
          <span>
            <strong className="text-warn">Neue Fassung, bitte zustimmen:</strong> {rules.consent?.demanded_label || rules.label} {say("verlangt die Zustimmung deines Co-Teams.", "verlangt deine Zustimmung.")}{" "}
            <Link to={rules.url} className="underline underline-offset-2 hover:text-white">Lesen und zustimmen</Link>
          </span>
        </p>
      ) : null}
      {state === "agreed" ? (
        <p className="mt-1.5 flex items-center gap-1.5 tls-type-small text-white/60" data-testid={`${testId}-consent`}>
          <Check className="h-3.5 w-3.5 text-ok" aria-hidden="true" /> {say("Dein Co-Team hat zugestimmt", "Du hast zugestimmt")}{rules.consent?.agreed_at ? ` (${formatWhen(rules.consent.agreed_at, { time: false })})` : ""}.
        </p>
      ) : null}
    </div>
  );
}
