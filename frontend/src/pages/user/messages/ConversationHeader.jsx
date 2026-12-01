import { useState } from "react";
import { ArrowLeft } from "lucide-react";
import { resolveMediaUrl } from "@/lib/api";
import { nameWrapClass } from "@/lib/headName";
import { LazyImg } from "@/components/tls/LazyImg";
import { ConversationMenu } from "./ConversationMenu";
import { BreakableName } from "@/components/tls/BreakableName";

// Kopf einer offenen Unterhaltung (#1243): am Handy Zurück, Bild, Name und das Menü mit Melden und Blockieren - wie die
// App (DirectThreadScreen). Am PC dasselbe ohne Zurück; der Hinweis, warum nicht geschrieben werden kann, steht dort
// rechts im Kopf, am Handy unter dem Kopf (dort ist neben dem Namen kein Platz).

function ChatAvatar({ user }) {
  const [failed, setFailed] = useState(false);
  const url = user?.avatar_url ? resolveMediaUrl(user.avatar_url) : "";
  const label = user?.display_name || user?.username || "";
  const initials = (label || "?").slice(0, 2).toUpperCase();
  return (
    <span className="w-9 h-9 shrink-0 rounded-sm border border-white/15 bg-[#0A0A0A] overflow-hidden inline-flex items-center justify-center tls-type-small font-black text-[#29B6E8]" aria-hidden="true" data-testid="conversation-avatar">
      {url && !failed ? <LazyImg src={url} widths={[160]} sizes="36px" loading="eager" alt="" className="w-full h-full object-cover" onError={() => setFailed(true)} /> : <span>{initials}</span>}
    </span>
  );
}

export function ConversationHeader({ user, name, canSend, hint, blockedByMe, onBack, onReport, onToggleBlock }) {
  const showHint = !canSend && hint;
  return (
    <div className="border-b border-white/10 bg-[#121212]" data-testid="conversation-header">
      <div className="px-2 md:px-4 py-2 md:py-3 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 md:gap-3 min-w-0">
          <button type="button" onClick={onBack} data-testid="conversation-back" aria-label="Zurück zur Liste" className="tls-hit tls-chat-press md:hidden inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm text-white/70 hover:text-white transition-[color,transform] duration-fast ease-tls">
            <ArrowLeft className="w-5 h-5" aria-hidden="true" />
          </button>
          <ChatAvatar user={user} />
          <div className="min-w-0">
            <div className={`font-black ${nameWrapClass(name)}`} data-testid="conversation-name"><BreakableName>{name}</BreakableName></div>
            {user?.username ? <div className={`tls-type-small text-white/45 ${nameWrapClass(user.username)}`}><BreakableName>{`@${user.username}`}</BreakableName></div> : null}
          </div>
        </div>
        <div className="flex items-center justify-end gap-2 min-w-0">
          {showHint ? <div className="hidden md:block tls-type-small text-quiet max-w-xs text-right">{hint}</div> : null}
          <ConversationMenu name={name} blockedByMe={blockedByMe} onReport={onReport} onToggleBlock={onToggleBlock} />
        </div>
      </div>
      {showHint ? <div className="md:hidden px-3 pb-2 tls-type-small text-quiet" data-testid="conversation-hint-mobile">{hint}</div> : null}
    </div>
  );
}
