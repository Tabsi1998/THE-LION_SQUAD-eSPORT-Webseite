import { useState } from "react";
import { Link } from "react-router-dom";
import { Check, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { Badge } from "@/components/achievements/Badge";
import { sceneProps } from "@/components/achievements/scenes/band";
import { MedalTap } from "@/components/achievements/MedalTap";
import { isExternalUrl, previewText } from "@/lib/notifications";
import { formatAgo } from "@/lib/datetime";
import { When } from "@/components/tls/When";

// Eine Benachrichtigung (oder ein Bündel) als anklickbare Zeile (#255):
// Titel, eine Zeile Vorschau, Zeit. Der Klick führt ans Ziel und meldet
// „geöffnet“, damit der Aufrufer sie als gelesen markiert. Glocke, Dashboard
// und Benachrichtigungsseite nutzen dieselbe Zeile.
export function notificationDate(value) {
  if (!value) return "";
  try {
    return formatAgo(value);
  } catch {
    return "";
  }
}

/** Das Abzeichen eines Erfolgs-Pakets (#622): das wertvollste Material mit seinem Motiv - sonst nichts. */
export function notificationBadge(bundle) {
  const top = bundle?.kind === "achievement" ? bundle?.meta?.top : null;
  return top?.material ? top : null;
}

/**
 * „Stimmt“ direkt in der Glocke (#1159): die Gegenseite hat ein Ergebnis gemeldet - ein Klick schickt dieselbe Meldung
 * noch einmal, der Server entscheidet wie bei zwei gleichen Meldungen. „Stimmt nicht“ geht über die Matchseite.
 */
function ConfirmResultButton({ bundle, onDone, testId }) {
  const [busy, setBusy] = useState(false);
  const results = bundle?.meta?.confirm_results;
  const matchId = bundle?.meta?.match_id;
  if (bundle?.kind !== "match_report" || bundle.read || !Array.isArray(results) || !results.length || !matchId) return null;
  const confirm = async () => {
    setBusy(true);
    try {
      await api.post(`/matches/${matchId}/report`, { results, screenshot_url: null, note: null });
      toast.success("Bestätigt – das Ergebnis gilt.");
      onDone?.(bundle);
    } catch (error) {
      toast.error(formatApiError(error?.response?.data?.detail) || "Bestätigen hat nicht geklappt – bitte auf der Matchseite.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <button type="button" disabled={busy} onClick={confirm} className="tls-btn tls-btn--primary shrink-0 self-center mx-2 inline-flex min-h-[36px] items-center gap-1 px-3 py-1 rounded-sm tls-type-label disabled:opacity-50" data-testid={testId}>
      <Check className="w-3 h-3" /> Stimmt
    </button>
  );
}

// `pending` (#987): „gelesen“ ist unterwegs - die Zeile ist kenntlich, bis der Server es bestätigt oder ablehnt.
// `leading` (#1205): ein Symbol für das Thema vor dem Titel - Glocke und Postfach geben es mit.
export function NotificationRow({ bundle, onOpen, onDelete, compact = false, testIdPrefix = "notification-row", pending = false, leading = null, day = null }) {
  const badge = notificationBadge(bundle);
  const handleOpen = () => onOpen?.(bundle);
  const target = bundle.target;
  // Die ganze Zeile öffnet die Meldung - über einen Link, der die Fläche überspannt (after:inset-0). So kann die Medaille
  // eines Erfolgs-Pakets als eigener Button darüber liegen und beim Antippen feiern (#2763); ein Button im Link wäre kein
  // gültiges HTML. Der Titel ist der Name des Links, Vorschau und Zeit stehen daneben.
  const overlay = "after:absolute after:inset-0 after:content-[''] focus-visible:outline-hidden focus-visible:after:outline-solid focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-brand";
  let title;
  if (target && isExternalUrl(target)) {
    title = <a href={target} onClick={handleOpen} className={overlay}>{bundle.title}</a>;
  } else if (target) {
    title = <Link to={target} onClick={handleOpen} className={overlay}>{bundle.title}</Link>;
  } else {
    title = <button type="button" onClick={handleOpen} className={`text-left ${overlay}`}>{bundle.title}</button>;
  }
  const content = (
    <div className="flex items-start gap-2 min-w-0">
      {!bundle.read ? <span className="mt-1.5 w-2 h-2 rounded-full bg-brand shrink-0" aria-hidden="true" /> : null}
      {leading}
      {/* 24 bzw. 32 px Medaille, Tippfläche 44 px: der Rand nach innen gleicht das aus, das Layout bleibt stehen. */}
      {badge ? (
        <MedalTap award={badge} testId={`${testIdPrefix}-medal-${bundle.id}`} className={`relative z-1 shrink-0 ${compact ? "-m-2.5" : "-m-1.5"}`}>
          <Badge material={badge.material} level={badge.level} rank={badge.rank} art={badge.art} icon={badge.icon} size={compact ? "xs" : "sm"} title={badge.name} testId={`${testIdPrefix}-badge-${bundle.id}`} {...sceneProps(badge)} />
        </MedalTap>
      ) : null}
      <div className="min-w-0 flex-1">
        <div className="tls-wrap font-bold tls-type-small text-white">{title}</div>
        {bundle.body ? (
          <div className="mt-0.5 tls-type-small text-white/55 truncate" data-testid={`${testIdPrefix}-preview-${bundle.id}`}>{previewText(bundle.body)}</div>
        ) : null}
        <div className="mt-1 tls-type-label text-quiet">
          {/* Unter „Gestern“ steht der Tag schon im Kopf - dort nur die Uhrzeit, sonst „vor 12 Min.“ bzw. der Tag (#1307). */}
          <When value={bundle.created_at} ago={day !== "yesterday"} clock={day === "yesterday"} />
          {bundle.count > 1 ? ` · ${bundle.count} gebündelt` : ""}
        </div>
      </div>
    </div>
  );
  const className = `relative block flex-1 min-w-0 ${compact ? "px-3 py-2" : "px-4 py-3"} text-left transition ${bundle.read ? "hover:bg-white/3" : "bg-brand/5 hover:bg-brand/10"}`;
  return (
    <div data-testid={`${testIdPrefix}-${bundle.id}`} aria-busy={pending || undefined} data-pending={pending ? "true" : undefined} className={`group border-b border-white/5 flex items-stretch transition-opacity ${pending ? "opacity-60" : ""}`}>
      <div className={className}>{content}</div>
      <ConfirmResultButton bundle={bundle} onDone={onOpen} testId={`${testIdPrefix}-confirm-${bundle.id}`} />
      {onDelete ? (
        <button
          type="button"
          onClick={() => onDelete(bundle)}
          className="w-11 shrink-0 inline-flex items-center justify-center text-quiet hover:text-live hover:bg-live/10 border-l border-white/5"
          title="Benachrichtigung löschen"
          aria-label="Benachrichtigung löschen"
        >
          <Trash2 className="w-3.5 h-3.5" />
        </button>
      ) : null}
    </div>
  );
}
