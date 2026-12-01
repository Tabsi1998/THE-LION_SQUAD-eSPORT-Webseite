import { BellRing, CheckCircle2, Megaphone, Share, Trophy, X } from "lucide-react";
import { StaggerIn } from "@/components/tls/motion";

// Der Kasten der Frage nach Browser-Benachrichtigungen (#1163, #1208) - lädt erst, wenn die Frage kommt (#2650). Wann er
// steht und was die Knöpfe tun, regelt WebPushHost.
// Bewegung: der Kasten steigt auf, die Glocke schwingt einmal, die drei Zeilen staffeln - mit „Bewegung reduzieren“ nichts
// davon (index.css, .tls-push-hint; StaggerIn).
export const WEB_PUSH_TITLE = "Sollen wir dich rufen, wenn du dran bist?";
export const WEB_PUSH_LINES = [
  { icon: Megaphone, title: "Aufruf", text: "Du bist dran, dein Match geht los." },
  { icon: CheckCircle2, title: "Check-in", text: "Der Check-in ist offen." },
  { icon: Trophy, title: "Ergebnis", text: "Dein Ergebnis steht fest." },
];

/** Die Zeile über der Frage, je nach Anlass (#1208). */
export const WEB_PUSH_EYEBROW = { own: "Nach deiner Anmeldung", team: "Dein Team ist angemeldet" };

export function WebPushHint({ ios, reason, busy, onAllow, onDecline }) {
  return (
    <section
      aria-labelledby="web-push-hint-title"
      data-testid="web-push-hint"
      className="tls-push-hint fixed z-[70] left-4 right-4 bottom-20 lg:bottom-6 lg:left-auto lg:right-6 lg:w-[380px] border border-[#29B6E8]/40 bg-[#121212]/95 backdrop-blur rounded-sm p-4 shadow-[0_12px_32px_-12px_rgba(0,0,0,0.8)]"
    >
      <button type="button" onClick={onDecline} aria-label={ios ? "Hinweis schließen" : "Später"} data-testid="web-push-hint-close" className="absolute top-1 right-1 w-11 h-11 inline-flex items-center justify-center text-white/45 hover:text-white rounded-sm">
        <X className="w-4 h-4" />
      </button>
      <div className="flex items-start gap-3 pr-9">
        <span className="tls-push-hint__icon mt-0.5 shrink-0 text-[#29B6E8]" aria-hidden="true">
          {ios ? <Share className="w-5 h-5" /> : <BellRing className="w-5 h-5" />}
        </span>
        <div className="min-w-0 flex-1">
          {ios ? (
            <>
              <h2 id="web-push-hint-title" className="tls-type-small font-bold">Aufrufe auch aufs iPhone?</h2>
              <p className="mt-1 tls-type-small text-white/60">
                Tippe in Safari auf <strong className="text-white/80">Teilen</strong> und dann auf <strong className="text-white/80">„Zum Home-Bildschirm“</strong>.
                Öffne die Website von dort – dann kann sie dir Aufrufe, Check-in und Turnier-Meldungen schicken.
              </p>
              <div className="mt-3 flex flex-wrap gap-2 tls-type-small">
                <button type="button" onClick={onDecline} data-testid="web-push-hint-ok" className="tls-btn tls-btn--quiet min-h-[44px] px-4 py-2 rounded-sm font-bold uppercase tracking-wider">
                  Verstanden
                </button>
              </div>
            </>
          ) : (
            <>
              <p className="tls-type-label text-brand" data-testid="web-push-hint-eyebrow">{WEB_PUSH_EYEBROW[reason] || WEB_PUSH_EYEBROW.own}</p>
              <h2 id="web-push-hint-title" className="mt-0.5 tls-type-small font-bold">{WEB_PUSH_TITLE}</h2>
              <StaggerIn as="ul" className="mt-2 space-y-1.5 tls-type-small" data-testid="web-push-hint-lines">
                {WEB_PUSH_LINES.map(({ icon: Icon, title, text }) => (
                  <li key={title} className="flex items-center gap-2 text-white/70" data-testid={`web-push-hint-line-${title}`}>
                    <Icon className="w-4 h-4 shrink-0 text-brand" aria-hidden="true" />
                    <span><strong className="text-white">{title}:</strong> {text}</span>
                  </li>
                ))}
              </StaggerIn>
              <p className="mt-2 tls-type-small text-white/50">
                Bei „Ja“ fragt dein Browser einmal nach der Erlaubnis. Was genau kommt, stellst du unter Einstellungen → Benachrichtigungen ein.
              </p>
              <div className="mt-3 flex flex-wrap gap-2 tls-type-small">
                <button type="button" onClick={onAllow} disabled={busy} data-testid="web-push-hint-allow" className="tls-btn tls-btn--primary min-h-[44px] px-4 py-2 rounded-sm font-bold uppercase tracking-wider disabled:opacity-60">
                  {busy ? "Einen Moment …" : "Ja, rufen"}
                </button>
                <button type="button" onClick={onDecline} disabled={busy} data-testid="web-push-hint-later" className="tls-btn tls-btn--quiet min-h-[44px] px-4 py-2 rounded-sm font-bold uppercase tracking-wider">
                  Später
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
