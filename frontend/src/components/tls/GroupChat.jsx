import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Flag, Maximize2, MessageSquare, Send } from "lucide-react";
import { toast } from "sonner";
import { api, formatRequestError } from "@/lib/api";
import { canReportGroupMessage, groupReportPayload } from "@/lib/groupChatReport";
import { useChatFullscreen, useSmallScreen } from "@/pages/user/messages/useChatFullscreen";
import { MentionText } from "@/components/tls/MentionText";
import { MentionTextarea } from "@/components/tls/MentionTextarea";
import { ModerationStateBadge } from "@/components/tls/ModerationStateBadge";
import { When } from "@/components/tls/When";
import { PrestigeName } from "@/components/tls/LevelAvatarFrame";
import { AuthFormAlert } from "@/components/tls/AuthFormFields";
import { useOptionalPrompt } from "@/components/tls/ConfirmDialog";
import { ChatAttachButton, ChatAttachmentDrafts, ChatMessageAttachments } from "@/components/tls/ChatAttachments";
import { ChatMessageSticker, ChatStickerButton, ChatStickerPicker } from "@/components/tls/ChatStickers";

// Team-, Turnier- und Match-Chat (#2640): eine gemeinsame Ansicht. Laden und Senden bleiben bei der Seite; hier stehen
// Nachrichten, Eingabe, Anhänge, Sticker und Melden.
//
// Am Handy (unter 768 px) öffnet der Chat als Vollbild wie die Direktnachrichten (#1243, useChatFullscreen): beim
// Antippen der Eingabe oder über den Knopf neben der Überschrift. Kopfleiste, Fußzeile und untere Leiste fallen weg, die
// Eingabe sitzt über der Tastatur; „Zurück“ (oder Esc) führt auf die Seite. Verlassen der Seite, Drehen ins
// Breitformat oder ein größeres Fenster geben Kopf, Leiste und Scrollen zurück - das räumt der Hook selbst weg.
// Tablet und PC bleiben, wie sie waren: der Chat steht eingebettet in der Seite.
//
// Melden (#2640, Entscheidung 07.12.2026): jede fremde Nachricht hat ein Fähnchen - wie das lange Drücken in der App.
// Die Meldung geht in der Form der App an die Moderation (lib/groupChatReport.js).

export function GroupChat({
  testId,
  title,
  subtitle = "",
  user,
  messages = [],
  emptyText = "Noch keine Nachrichten.",
  notice = null,
  canWrite = true,
  footer = null,
  tools = null,
  text = "",
  onTextChange,
  onSend,
  onSendSticker,
  attachments,
  busy = false,
  sendError = "",
  mentionScope,
  mentionScopeId,
  maxLength = 1500,
  placeholder = "Nachricht schreiben …",
  listClassName = "max-h-96",
  className = "",
}) {
  const shellRef = useRef(null);
  const scrollRef = useRef(null);
  const [expanded, setExpanded] = useState(false);
  const [stickersOpen, setStickersOpen] = useState(false);
  const small = useSmallScreen();
  const fullscreen = useChatFullscreen(expanded && !notice, shellRef);
  const prompt = useOptionalPrompt();

  // Breitformat oder größeres Fenster: nichts bleibt „offen“, das beim nächsten Verkleinern wieder aufspringt.
  useEffect(() => {
    if (!small) setExpanded(false);
  }, [small]);

  // Unten bleiben: neue Nachricht, Öffnen des Vollbilds - und wenn der Platz kleiner wird (Tastatur auf), solange man
  // unten war, wie in den Direktnachrichten (ConversationView). Ohne ResizeObserver (alte Browser, Tests) nur Ersteres.
  const atBottomRef = useRef(true);
  useEffect(() => {
    const box = scrollRef.current;
    if (!box) return;
    box.scrollTop = box.scrollHeight;
    atBottomRef.current = true;
  }, [messages.length, fullscreen]);
  useEffect(() => {
    const box = scrollRef.current;
    if (!box || typeof ResizeObserver === "undefined") return undefined;
    const observer = new ResizeObserver(() => {
      if (atBottomRef.current) box.scrollTop = box.scrollHeight;
    });
    observer.observe(box);
    return () => observer.disconnect();
  }, [notice]);
  const onScroll = (event) => {
    const box = event.currentTarget;
    atBottomRef.current = box.scrollHeight - box.scrollTop - box.clientHeight <= 24;
  };

  const open = () => {
    if (small && !notice) setExpanded(true);
  };
  const close = () => {
    // Die Tastatur geht mit zu - sonst bliebe sie über der Seite stehen.
    const active = typeof document === "undefined" ? null : document.activeElement;
    if (active && shellRef.current?.contains(active)) active.blur?.();
    setExpanded(false);
  };

  const submit = (event) => {
    event?.preventDefault?.();
    onSend?.();
  };

  const pickSticker = async (sticker) => {
    const ok = await onSendSticker?.(sticker);
    if (ok !== false) setStickersOpen(false);
  };

  const report = async (message) => {
    if (!prompt) return;
    const details = await prompt({
      title: "Nachricht melden",
      description: "Beschreibe sachlich, was an dieser Nachricht nicht passt. Die Moderation prüft die Meldung.",
      placeholder: "Grund und Kontext der Meldung",
      confirmLabel: "Meldung senden",
      multiline: true,
      required: true,
    });
    if (!details || details.trim().length < 5) return;
    try {
      await api.post("/moderation/reports", groupReportPayload(message, details));
      toast.success("Meldung wurde an die Moderation gesendet.");
    } catch (error) {
      toast.error(formatRequestError(error, "Meldung konnte nicht gesendet werden."));
    }
  };

  const showComposer = !notice && canWrite;

  return (
    <section data-testid={testId} className={className}>
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="tls-type-section flex items-center gap-2">
          <MessageSquare className="w-4 h-4 text-brand" aria-hidden="true" /> {title}
        </h2>
        {!notice ? (
          <button
            type="button"
            onClick={open}
            aria-label={`${title} als Vollbild öffnen`}
            title="Als Vollbild öffnen"
            data-testid={`${testId}-expand`}
            className="tls-hit tls-chat-press md:hidden inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm text-white/70 hover:text-white transition-[color,transform] duration-fast ease-tls"
          >
            <Maximize2 className="w-4 h-4" aria-hidden="true" />
          </button>
        ) : null}
      </div>
      <div
        ref={shellRef}
        className={`flex flex-col min-h-0 border border-white/10 bg-[#121212] rounded-sm overflow-hidden ${fullscreen ? "tls-chat-shell max-md:border-0 max-md:rounded-none" : ""}`}
        data-fullscreen={fullscreen ? "1" : undefined}
        role={fullscreen ? "dialog" : undefined}
        aria-modal={fullscreen ? "true" : undefined}
        aria-label={fullscreen ? title : undefined}
        onKeyDown={(event) => {
          if (fullscreen && event.key === "Escape" && !event.defaultPrevented) {
            event.preventDefault();
            close();
          }
        }}
      >
        {fullscreen ? (
          <div className="border-b border-white/10 bg-[#121212] px-2 py-2 flex items-center gap-2" data-testid={`${testId}-header`}>
            <button type="button" onClick={close} aria-label="Zurück zur Seite" data-testid={`${testId}-back`} className="tls-hit tls-chat-press inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm text-white/70 hover:text-white transition-[color,transform] duration-fast ease-tls">
              <ArrowLeft className="w-5 h-5" aria-hidden="true" />
            </button>
            <div className="min-w-0">
              <div className="font-black tls-wrap">{title}</div>
              {subtitle ? <div className="tls-type-small text-white/45 tls-wrap">{subtitle}</div> : null}
            </div>
          </div>
        ) : null}
        {notice ? (
          <div className="p-5 tls-type-small text-white/55">{notice}</div>
        ) : (
          <>
            <div ref={scrollRef} onScroll={onScroll} className={`overflow-y-auto p-4 space-y-3 ${fullscreen ? "flex-1 min-h-0" : listClassName}`} data-testid={`${testId}-messages`}>
              {messages.map((message) => {
                const mine = Boolean(user?.id) && message.user_id === user.id;
                const name = message.author?.display_name || message.author?.username || "Benutzer";
                const reportable = Boolean(prompt) && canReportGroupMessage(message, user);
                return (
                  <div key={message.id} className={`flex ${mine ? "justify-end" : "justify-start"}`}>
                    <div className={`max-w-[85%] min-w-0 border rounded-sm px-3 py-2 ${mine ? "border-brand/40 bg-brand/10" : "border-white/10 bg-[#0A0A0A]"}`}>
                      <div className="flex items-center gap-2 tls-type-small text-quiet">
                        <span className={`min-w-0 tls-wrap ${mine ? "text-brand" : "text-white/55"}`}><PrestigeName name={name} prestige={message.author?.prestige} testId={`${testId}-author-${message.id}`} /></span>
                        {message.created_at && <span className="shrink-0"><When value={message.created_at} /></span>}
                        {reportable ? (
                          <button
                            type="button"
                            onClick={() => report(message)}
                            aria-label={`Nachricht von ${name} melden`}
                            title="Nachricht melden"
                            data-testid={`${testId}-report-${message.id}`}
                            className="tls-hit tls-chat-press ml-auto -my-1 -mr-1 inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-sm text-quiet hover:text-warn focus-visible:text-warn transition-[color,transform] duration-fast ease-tls"
                          >
                            <Flag className="w-3.5 h-3.5" aria-hidden="true" />
                          </button>
                        ) : null}
                      </div>
                      {message.message && <div className="mt-1 whitespace-pre-wrap break-words tls-type-small text-white/85"><MentionText text={message.message} /></div>}
                      <ChatMessageAttachments attachments={message.attachments} />
                      <ChatMessageSticker sticker={message.sticker} />
                      <ModerationStateBadge moderation={message.moderation} />
                    </div>
                  </div>
                );
              })}
              {messages.length === 0 && <div className="text-center py-8 tls-type-small text-quiet">{emptyText}</div>}
            </div>
            {showComposer ? (
              <>
                {tools ? <div className="border-t border-white/10 px-3 pt-3 flex flex-wrap gap-2">{tools}</div> : null}
                <ChatAttachmentDrafts drafts={attachments.drafts} onRemove={attachments.remove} />
                <ChatStickerPicker open={stickersOpen} onClose={() => setStickersOpen(false)} onPick={pickSticker} disabled={busy} />
                <form onSubmit={submit} onPaste={attachments.onPaste} onFocus={(event) => { if (event.target?.tagName === "TEXTAREA") open(); }} className={`tls-chat-composer p-3 flex gap-2 items-end ${tools ? "" : "border-t border-white/10"}`} data-testid={`${testId}-composer`}>
                  <ChatAttachButton onFiles={attachments.addFiles} disabled={busy} testId={`${testId}-attach`} />
                  <ChatStickerButton open={stickersOpen} onToggle={() => setStickersOpen((value) => !value)} disabled={busy} testId={`${testId}-stickers`} />
                  <MentionTextarea
                    value={text}
                    onValueChange={onTextChange}
                    scope={mentionScope}
                    scopeId={mentionScopeId}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" && !event.shiftKey) {
                        event.preventDefault();
                        submit();
                      }
                    }}
                    rows={1}
                    maxLength={maxLength}
                    placeholder={placeholder}
                    enterKeyHint="send"
                    className="flex-1 min-w-0"
                    // Am Handy 16 px: kleiner zoomt iOS beim Antippen in die Seite und nicht wieder heraus (#1243).
                    textareaClassName="tls-chat-input h-10 max-h-28 w-full resize-none bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm tls-type-small focus:outline-none focus:border-brand"
                  />
                  <button type="submit" disabled={busy || !attachments.canSend(text)} aria-label="Senden" className="tls-btn tls-btn--primary inline-flex items-center gap-2 px-4 py-2 rounded-sm tls-type-label disabled:opacity-45">
                    <Send className="w-3.5 h-3.5" aria-hidden="true" /> <span className="hidden sm:inline">Senden</span>
                  </button>
                </form>
                {sendError && <div className="border-t border-white/10 p-3"><AuthFormAlert id={`${testId}-error`}>{sendError}</AuthFormAlert></div>}
              </>
            ) : footer ? (
              <div className="tls-chat-composer border-t border-white/10 p-3 tls-type-small text-white/45">{footer}</div>
            ) : null}
          </>
        )}
      </div>
    </section>
  );
}
