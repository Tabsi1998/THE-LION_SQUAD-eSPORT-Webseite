import { Link } from "react-router-dom";
import { ExternalLink, MessageSquare } from "lucide-react";
import { api } from "@/lib/api";
import { formatWhen } from "@/lib/datetime";
import { SkeletonList } from "@/components/tls/Skeleton";
import { LoadState } from "@/components/tls/LoadState";
import { useLoad } from "@/hooks/useLoad";

// Meine Anfragen (#2252): die eigenen Anfragen aus dem Kontaktformular und aus `/ticket` im Discord - mit Stand und dem
// ganzen Verlauf. Der Verlauf ist derselbe wie in der Inbox und im Ticket-Raum; nach dem Schließen bleibt er hier lesbar.

export const REQUEST_STATUS = {
  new: { label: "Eingegangen", tone: "text-brand bg-brand/10 border-brand/30" },
  in_progress: { label: "In Bearbeitung", tone: "text-brand bg-brand/10 border-brand/30" },
  answered: { label: "Beantwortet", tone: "text-ok bg-ok/10 border-ok/30" },
  closed: { label: "Geschlossen", tone: "text-white/50 bg-white/5 border-white/10" },
};

/** Der Raum im Discord in einem Satz - null, wenn es keinen gibt oder er schon gelöscht ist. */
export function roomText(ticket) {
  if (!ticket || ticket.deleted_at) return null;
  if (ticket.state === "open") return ticket.claimed_by_name ? `Ticket im Discord – übernommen von ${ticket.claimed_by_name}` : "Ticket im Discord";
  if (ticket.state === "closed") return "Ticket im Discord geschlossen – den Verlauf schickt dir der Bot per Direktnachricht, wenn du sie erlaubst";
  return null;
}

function RequestCard({ item }) {
  const status = REQUEST_STATUS[item.status] || REQUEST_STATUS.new;
  const room = roomText(item.ticket);
  return (
    <article className="border border-white/10 rounded-sm bg-[#121212] p-5" data-testid={`my-request-${item.id}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className={`inline-flex items-center rounded-sm border px-2 py-0.5 tls-type-small ${status.tone}`} data-testid={`my-request-status-${item.id}`}>{status.label}</span>
        <span className="tls-type-small text-white/55">{item.topic_label}</span>
        <span className="tls-type-small text-white/45">{formatWhen(item.created_at, { relative: false })}</span>
      </div>
      {item.subject ? <h3 className="mt-2 tls-type-card">{item.subject}</h3> : null}
      <p className="mt-2 tls-type-body text-white/75 whitespace-pre-line">{item.message}</p>
      {item.replies?.length ? (
        <ol className="mt-4 space-y-2 border-l border-white/10 pl-4" aria-label="Verlauf">
          {item.replies.map((reply, index) => (
            <li key={`${reply.at}-${index}`} className="tls-type-body" data-testid={`my-request-reply-${item.id}-${index}`}>
              <div className="tls-type-small text-white/45">{reply.team ? reply.author : "Du"} · {formatWhen(reply.at, { relative: false })}</div>
              <p className={`whitespace-pre-line ${reply.team ? "text-white/85" : "text-white/65"}`}>{reply.text}</p>
            </li>
          ))}
        </ol>
      ) : null}
      {room ? (
        <div className="mt-4 flex flex-wrap items-center gap-3 tls-type-small text-white/55" data-testid={`my-request-room-${item.id}`}>
          <span>{room}</span>
          {item.ticket.state === "open" && item.ticket.url ? (
            <a href={item.ticket.url} target="_blank" rel="noopener noreferrer" className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 px-4 py-2 rounded-sm tls-type-label">
              <ExternalLink className="w-4 h-4" aria-hidden="true" /> Im Discord öffnen
            </a>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}

export default function MyRequestsPage() {
  const requests = useLoad("tickets/mine", ({ signal }) => api.get("/tickets/mine", { signal }).then(({ data }) => ({ items: data?.items || [] })));
  return (
    <div className="min-w-0">
      <p className="text-white/60 max-w-2xl">
        Deine Anfragen an das Team – aus dem Kontaktformular und mit <code>/ticket</code> im Discord. Antworten stehen hier, im
        Ticket im Discord oder kommen per Mail.
      </p>
      <div className="mt-6" data-testid="my-requests-list">
        <LoadState
          load={requests}
          loading={<SkeletonList rows={3} label="Lade Anfragen" />}
          errorTitle="Deine Anfragen konnten nicht geladen werden"
          empty={(
            <div className="border border-dashed border-white/15 rounded-sm p-12 text-center" data-testid="my-requests-empty">
              <MessageSquare className="w-10 h-10 text-brand mx-auto mb-3" aria-hidden="true" />
              <div className="tls-type-card">Noch keine Anfragen</div>
              <p className="mt-2 text-white/60 tls-type-body">Eine Frage an das Team? Schreib uns über das <Link to="/contact" className="text-brand hover:underline">Kontaktformular</Link>.</p>
            </div>
          )}
        >
          {(data) => <div className="space-y-3">{data.items.map((item) => <RequestCard key={item.id} item={item} />)}</div>}
        </LoadState>
      </div>
    </div>
  );
}
