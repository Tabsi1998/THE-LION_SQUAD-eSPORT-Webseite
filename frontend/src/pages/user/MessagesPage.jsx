import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Gamepad2, MessageSquare, Search, Send, Trophy, User, Users } from "lucide-react";
import { toast } from "sonner";
import { api, formatRequestError } from "@/lib/api";
import { searchLimitHint } from "@/lib/searchLimit";
import { nameWrapClass } from "@/lib/headName";
import { useAuth } from "@/context/AuthContext";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { useConfirm, usePrompt } from "@/components/tls/ConfirmDialog";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";
import { useAccountGeneration } from "@/hooks/useAccountGeneration";
import { useChatList } from "@/hooks/useChats";
import { badgeText, chatHref, chatPreview, chatTime, markChatRead } from "@/lib/chats";
import { ChatAttachButton, ChatAttachmentDrafts, useChatAttachmentDrafts } from "@/components/tls/ChatAttachments";
import { ChatStickerButton, ChatStickerPicker } from "@/components/tls/ChatStickers";
import { ConversationView } from "./messages/ConversationView";
import { ConversationHeader } from "./messages/ConversationHeader";
import { useChatFullscreen } from "./messages/useChatFullscreen";
import { mergeMessages } from "./messages/messageGroups";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { BreakableName } from "@/components/tls/BreakableName";
import { LoewenRing } from "@/components/tls/LoewenRing";

// Chats (#1148, vorher „Nachrichten“, #254): links alle Unterhaltungen - Direktnachrichten, Team-, Turnier- und
// Match-Chats - das Neueste oben, mit der Zahl der Ungelesenen; rechts die Direktnachricht in fester Höhe mit eigener
// Scrollleiste. Gruppen-Chats öffnen ihre Seite (Team, Turnier, Match), dort steht der Chat. Am Handy zuerst die Liste,
// dann die Unterhaltung mit Zurück - als Vollbild ohne Kopfleiste, Fußzeile und untere Leiste, das Eingabefeld über der
// Tastatur (#1243, useChatFullscreen). Melden und Blockieren stehen im Menü des Kopfs (ConversationMenu), auch am PC.
// Die Unterhaltung lädt die neuesten 50 und beim Hochscrollen die älteren.
//
// Gesprächswechsel (#1047): Entwurf und Anhänge gehören zu genau einem Gespräch und gehen beim Wechsel weg -
// ebenso beim Kontowechsel. Jede Antwort vom Server zählt nur, wenn ihr Gespräch noch offen ist.
export const PAGE_SIZE = 50;

const KIND_ICONS = { direct: User, team: Users, tournament: Trophy, match: Gamepad2 };

export default function MessagesPage() {
  const { user } = useAuth();
  const accountId = user?.id || "";
  // Nur ein echter Kontowechsel leert; das erste Laden der Anmeldung nicht (#1047).
  const accountGeneration = useAccountGeneration(accountId);
  const { userId } = useParams();
  const navigate = useNavigate();
  const confirm = useConfirm();
  const prompt = usePrompt();
  const { list: chats, loading: chatsLoading, reload: reloadChats } = useChatList(accountId);
  const [active, setActive] = useState(null);
  const [messages, setMessages] = useState([]);
  const [hasMore, setHasMore] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [newCount, setNewCount] = useState(0);
  const [canSend, setCanSend] = useState(true);
  const [blockedByMe, setBlockedByMe] = useState(false);
  const [hint, setHint] = useState("");
  const [query, setQuery] = useState("");
  const [candidates, setCandidates] = useState([]);
  // Suchgrenze (#2700): bei 429 der Satz des Servers statt „nichts gefunden“.
  const [searchHint, setSearchHint] = useState("");
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [stickersOpen, setStickersOpen] = useState(false);
  const messagesRef = useRef([]);
  const dmAttachments = useChatAttachmentDrafts();
  const resetDrafts = dmAttachments.reset;
  // Das offene Gespräch als Marke: jeder Wechsel (Gesprächspartner oder Konto) legt eine neue an. Eine Antwort, die
  // mit einer älteren Marke losgeschickt wurde, verfällt.
  const conversationRef = useRef({ userId: null, accountGeneration: null });

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);


  // Öffnen lädt die neueste Seite und markiert sie gelesen. Ein stiller Lauf
  // (Änderungsstrom) führt nur zusammen, was neu ist, und lässt geladene
  // ältere Seiten stehen.
  const loadLatest = useCallback(async (id, { silent = false } = {}) => {
    const ticket = conversationRef.current;
    if (!id || ticket.userId !== id) return;
    try {
      const { data } = await api.get(`/messages/direct/${id}?limit=${PAGE_SIZE}`);
      if (conversationRef.current !== ticket) return;
      setActive(data.user || { id });
      setCanSend(data.can_send !== false);
      setBlockedByMe(!!data.blocked_by_me);
      setHint(data.message_hint || "");
      if (silent && messagesRef.current.length) {
        const { messages: merged, appended } = mergeMessages(messagesRef.current, data.messages || []);
        setMessages(merged);
        if (appended > 0) {
          setNewCount((count) => count + appended);
          void markChatRead("direct", id);
        }
      } else {
        setMessages(data.messages || []);
        setHasMore(!!data.has_more);
        setNewCount(0);
        // Gelesen (#1148): die Zahl verschwindet hier, in der Leiste und in der App.
        void markChatRead("direct", id);
      }
    } catch (err) {
      if (!silent && conversationRef.current === ticket) toast.error(formatRequestError(err, "Nachrichten konnten nicht geladen werden."));
    }
  }, []);

  // Vor dem Zeichnen, damit der Entwurf des vorigen Gesprächs keinen Augenblick unter dem neuen steht.
  useLayoutEffect(() => {
    conversationRef.current = { userId: userId || null, accountGeneration };
    setMessages([]);
    setHasMore(false);
    setLoadingOlder(false);
    setNewCount(0);
    setStickersOpen(false);
    setText("");
    resetDrafts();
    setSending(false);
    setCanSend(true);
    setBlockedByMe(false);
    setHint("");
    if (userId) {
      setActive({ id: userId });
      loadLatest(userId);
    } else {
      setActive(null);
    }
  }, [accountGeneration, userId, loadLatest, resetDrafts]);

  // Der offene Chat lädt bei jeder Nachrichtenänderung nach; ohne Strom alle 8 s.
  useLiveRefresh(() => userId && loadLatest(userId, { silent: true }), ["messages"], { fallbackMs: 8000, enabled: Boolean(userId) });

  const loadOlder = useCallback(async () => {
    const ticket = conversationRef.current;
    const oldest = messagesRef.current[0];
    if (!userId || ticket.userId !== userId || !oldest || loadingOlder) return;
    setLoadingOlder(true);
    try {
      const { data } = await api.get(`/messages/direct/${userId}?before=${encodeURIComponent(oldest.id)}&limit=${PAGE_SIZE}`);
      if (conversationRef.current !== ticket) return;
      const { messages: merged } = mergeMessages(messagesRef.current, data.messages || []);
      setMessages(merged);
      setHasMore(!!data.has_more);
    } catch (err) {
      if (conversationRef.current === ticket) toast.error(formatRequestError(err, "Ältere Nachrichten konnten nicht geladen werden."));
    } finally {
      if (conversationRef.current === ticket) setLoadingOlder(false);
    }
  }, [loadingOlder, userId]);

  // Die Namenssuche gehört zum Konto: ein Kontowechsel leert sie (#1047).
  useLayoutEffect(() => {
    setQuery("");
    setCandidates([]);
  }, [accountGeneration]);

  // Nur die Antwort auf die aktuelle Eingabe (und das aktuelle Konto) zählt; eine überholte Suche verfällt.
  useEffect(() => {
    const needle = query.trim();
    if (needle.length < 2) {
      setCandidates([]);
      return undefined;
    }
    let current = true;
    const timer = setTimeout(async () => {
      try {
        const { data } = await api.get(`/messages/users?q=${encodeURIComponent(needle)}`);
        if (current) {
          setCandidates(data || []);
          setSearchHint("");
        }
      } catch (err) {
        if (current) {
          setCandidates([]);
          setSearchHint(searchLimitHint(err));
        }
      }
    }, 220);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [accountGeneration, query]);

  const open = (id) => {
    setQuery("");
    navigate(`/messages/${id}`);
  };

  // Text, Anhänge und Empfänger stammen aus demselben Stand; die Antwort ändert nur das Gespräch, aus dem gesendet wurde.
  const send = async () => {
    const ticket = conversationRef.current;
    const message = text.trim();
    if (!userId || ticket.userId !== userId || !dmAttachments.canSend(message) || sending) return;
    setSending(true);
    try {
      const { data } = await api.post(`/messages/direct/${userId}`, { message, attachment_ids: dmAttachments.attachmentIds });
      if (conversationRef.current === ticket) {
        setMessages((rows) => mergeMessages(rows, [data]).messages);
        setText("");
        resetDrafts();
        setHint("");
        setCanSend(true);
      }
      reloadChats();
    } catch (err) {
      if (conversationRef.current === ticket) toast.error(formatRequestError(err, "Nachricht konnte nicht gesendet werden."));
    } finally {
      if (conversationRef.current === ticket) setSending(false);
    }
  };

  const sendSticker = async (sticker) => {
    const ticket = conversationRef.current;
    if (!userId || ticket.userId !== userId || sending) return;
    setSending(true);
    try {
      const { data } = await api.post(`/messages/direct/${userId}`, { sticker_id: sticker.id });
      if (conversationRef.current === ticket) {
        setMessages((rows) => mergeMessages(rows, [data]).messages);
        setStickersOpen(false);
      }
      reloadChats();
    } catch (err) {
      if (conversationRef.current === ticket) toast.error(formatRequestError(err, "Sticker konnte nicht gesendet werden."));
    } finally {
      if (conversationRef.current === ticket) setSending(false);
    }
  };

  const toggleBlock = async () => {
    if (!userId) return;
    try {
      if (blockedByMe) {
        await api.delete(`/moderation/blocks/${userId}`);
        toast.success("Blockierung aufgehoben.");
      } else {
        const accepted = await confirm({
          title: "Benutzer blockieren?",
          description: "Direktnachrichten und Freundschaftsanfragen werden in beide Richtungen unterbunden.",
          confirmLabel: "Blockieren",
          destructive: true,
        });
        if (!accepted) return;
        await api.post(`/moderation/blocks/${userId}`);
        toast.success("Benutzer blockiert.");
      }
      await loadLatest(userId);
    } catch (error) {
      toast.error(formatRequestError(error, "Blockierung konnte nicht geändert werden."));
    }
  };

  const report = async () => {
    if (!userId) return;
    const details = await prompt({
      title: "Benutzer melden",
      description: "Beschreibe sachlich, was passiert ist. Die Moderation prüft die Meldung.",
      placeholder: "Grund und Kontext der Meldung",
      confirmLabel: "Meldung senden",
      multiline: true,
      required: true,
    });
    if (!details || details.trim().length < 5) return;
    try {
      const latestForeign = [...messagesRef.current].reverse().find((message) => message.sender_id === userId);
      await api.post("/moderation/reports", {
        target_user_id: userId,
        category: "other",
        details: details.trim(),
        message_id: latestForeign?.id || null,
      });
      toast.success("Meldung wurde an die Moderation gesendet.");
    } catch (error) {
      toast.error(formatRequestError(error, "Meldung konnte nicht gesendet werden."));
    }
  };

  const showList = !userId;
  const activeName = active?.display_name || active?.username || "";
  const shellRef = useRef(null);
  const fullscreen = useChatFullscreen(Boolean(userId), shellRef);

  return (
    <PublicLayout>
      {/* Die Höhen ziehen seit #1270 die Reiterleiste der Community darüber ab (rund 3,5 rem am Handy, 4 rem ab md). */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4 md:py-6">
        <div className="md:h-[calc(100dvh-13rem)] md:min-h-[30rem] grid md:grid-cols-[320px_minmax(0,1fr)] gap-4 md:gap-5" data-testid="messages-page">
          <aside className={`${showList ? "flex" : "hidden md:flex"} flex-col min-h-0 h-[calc(100dvh-10.5rem)] md:h-auto border border-white/10 bg-[#121212] rounded-sm overflow-hidden`}>
            <div className="px-4 py-3 border-b border-white/10">
              <div className="flex items-center gap-2">
                <MessageSquare className="w-4 h-4 text-brand" />
                <h1 className="tls-type-title"><ShortCaps>Chats</ShortCaps></h1>
              </div>
              <div className="relative mt-3">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-quiet" />
                <input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter") e.preventDefault(); }}
                  placeholder="Neue Nachricht: Name suchen"
                  aria-label="Neue Nachricht: Name suchen"
                  data-testid="messages-search"
                  className="w-full bg-[#0A0A0A] border border-white/10 pl-9 pr-3 py-2 rounded-sm text-sm"
                />
              </div>
            </div>
            <div className="flex-1 min-h-0 overflow-y-auto">
              {query.trim().length >= 2 ? (
                <div className="p-2 space-y-1">
                  {candidates.map((candidate) => (
                    <button
                      key={candidate.id}
                      type="button"
                      onClick={() => open(candidate.id)}
                      data-testid={`messages-candidate-${candidate.id}`}
                      className="w-full text-left border border-white/10 hover:border-brand/45 bg-[#0A0A0A] rounded-sm p-3 transition"
                    >
                      <div className={`font-bold tls-type-small ${nameWrapClass(candidate.display_name || candidate.username)}`}><BreakableName>{candidate.display_name || candidate.username}</BreakableName></div>
                      <div className={`tls-type-small text-quiet ${nameWrapClass(candidate.username)}`}><BreakableName>{`@${candidate.username}`}</BreakableName></div>
                      {!candidate.can_message ? <div className="mt-1 tls-type-small text-quiet">{candidate.message_hint}</div> : null}
                    </button>
                  ))}
                  {candidates.length === 0 && searchHint ? <div role="status" data-testid="messages-search-limit" className="p-3 tls-type-small text-warn">{searchHint}</div> : null}
                  {candidates.length === 0 && !searchHint ? <div className="p-3 tls-type-small text-quiet">Keine passenden Benutzer gefunden.</div> : null}
                </div>
              ) : (
                <>
                  {chats.items.map((item) => {
                    const Icon = KIND_ICONS[item.kind] || MessageSquare;
                    const current = item.kind === "direct" && userId === item.target_id;
                    const unread = Number(item.unread_count || 0);
                    const body = (
                      <>
                        {/* Direktnachricht (#2753): der Löwen-Rahmen der Person als Ring - wie im Kopf und in der Seitenleiste. */}
                        {item.kind === "direct" && item.level ? (
                          <LoewenRing avatarUrl={item.image} name={item.title} level={item.level} prestige={item.prestige} px={36} className="mt-0.5" testId="chat-list-ring" />
                        ) : (
                          <span className="mt-0.5 shrink-0 inline-flex h-9 w-9 items-center justify-center rounded-sm bg-brand/10 text-brand">
                            <Icon className="w-4 h-4" />
                          </span>
                        )}
                        <span className="min-w-0 flex-1">
                          <span className="flex items-baseline justify-between gap-2">
                            <span className={`font-bold tls-type-small ${nameWrapClass(item.title)} ${unread ? "text-white" : "text-white/85"}`}><BreakableName>{item.title}</BreakableName></span>
                            <span className={`shrink-0 tls-type-small ${unread ? "text-brand" : "text-quiet"}`}>{chatTime(item.updated_at)}</span>
                          </span>
                          <span className="flex items-center justify-between gap-2">
                            <span data-preview="" className="tls-type-small text-white/45 truncate">{chatPreview(item)}</span>
                            {unread ? <span className="tls-btn tls-btn--primary shrink-0 min-w-5 h-5 px-1 rounded-sm tls-type-small font-black inline-flex items-center justify-center" data-testid={`chat-unread-${item.key}`}>{badgeText(unread)}</span> : null}
                          </span>
                        </span>
                      </>
                    );
                    const className = `w-full text-left px-4 py-3 border-b border-white/5 transition flex items-start gap-3 ${current ? "bg-brand/10" : "hover:bg-white/[0.03]"}`;
                    return item.kind === "direct" ? (
                      <button key={item.key} type="button" onClick={() => open(item.target_id)} aria-current={current ? "true" : undefined} data-testid={`conversation-item-${item.target_id}`} className={className}>
                        {body}
                      </button>
                    ) : (
                      <Link key={item.key} to={chatHref(item)} data-testid={`chat-item-${item.key}`} className={className}>
                        {body}
                      </Link>
                    );
                  })}
                  {chatsLoading && !chats.items.length ? <div className="p-5 tls-type-small text-quiet">Lade Chats …</div> : null}
                  {!chatsLoading && chats.items.length === 0 ? <div className="p-5 tls-type-small text-quiet">Noch keine Chats. Suche oben einen Namen für eine neue Nachricht – Team- und Turnier-Chats erscheinen hier von selbst.</div> : null}
                </>
              )}
            </div>
          </aside>

          {/* Am Handy (unter 768 px) ist die offene Unterhaltung ein Vollbild (tls-chat-shell, index.css): fest über der
              ganzen Fläche, so hoch wie der sichtbare Ausschnitt - mit offener Tastatur entsprechend niedriger. */}
          <section
            ref={shellRef}
            className={`${showList ? "hidden md:flex" : "flex tls-chat-shell"} flex-col min-h-0 md:h-auto border max-md:border-0 md:border-white/10 bg-[#121212] md:rounded-sm overflow-hidden`}
            data-testid="conversation-pane"
            data-fullscreen={fullscreen ? "1" : undefined}
            aria-label={userId && activeName ? `Unterhaltung mit ${activeName}` : undefined}
          >
            {userId && active ? (
              <>
                <ConversationHeader
                  user={active}
                  name={activeName}
                  canSend={canSend}
                  hint={hint}
                  blockedByMe={blockedByMe}
                  onBack={() => navigate("/messages")}
                  onReport={report}
                  onToggleBlock={toggleBlock}
                />
                <ConversationView
                  me={user}
                  messages={messages}
                  hasMore={hasMore}
                  loadingOlder={loadingOlder}
                  onLoadOlder={loadOlder}
                  newCount={newCount}
                  onSeenNew={() => setNewCount(0)}
                />
                <ChatAttachmentDrafts drafts={dmAttachments.drafts} onRemove={dmAttachments.remove} />
                <ChatStickerPicker open={stickersOpen && canSend} onClose={() => setStickersOpen(false)} onPick={sendSticker} disabled={sending} />
                <div className="tls-chat-composer border-t border-white/10 p-2 md:p-3 flex gap-2" onPaste={dmAttachments.onPaste} data-testid="direct-chat-composer">
                  <ChatAttachButton onFiles={dmAttachments.addFiles} disabled={!canSend || sending} testId="direct-chat-attach" />
                  <ChatStickerButton open={stickersOpen && canSend} onToggle={() => setStickersOpen((value) => !value)} disabled={!canSend || sending} testId="direct-chat-stickers" />
                  <input
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        send();
                      }
                    }}
                    disabled={!canSend}
                    maxLength={1500}
                    placeholder={canSend ? "Nachricht schreiben …" : "Direktnachrichten nicht erlaubt"}
                    aria-label="Nachricht"
                    enterKeyHint="send"
                    autoComplete="off"
                    data-testid="direct-chat-input"
                    // Am Handy 16 px: kleiner zoomt iOS beim Antippen in die Seite und nicht wieder heraus (#1243).
                    className="flex-1 min-w-0 bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-base md:text-sm disabled:opacity-50"
                  />
                  <button type="button" disabled={!canSend || sending || !dmAttachments.canSend(text)} onClick={send} aria-label="Senden" data-testid="direct-chat-send" className="tls-btn tls-btn--primary inline-flex items-center gap-2 px-4 py-2 rounded-sm tls-type-label disabled:opacity-45">
                    <Send className="w-3.5 h-3.5" /> <span className="hidden sm:inline">Senden</span>
                  </button>
                </div>
              </>
            ) : (
              <div className="flex-1 flex items-center justify-center p-8 text-center text-quiet">
                <div>
                  <MessageSquare className="w-10 h-10 mx-auto mb-3 opacity-50" />
                  <div className="font-bold uppercase">Chat auswählen</div>
                  <div className="mt-1 tls-type-small">Wähle links einen Chat oder suche oben einen Namen für eine neue Nachricht.</div>
                </div>
              </div>
            )}
          </section>
        </div>
      </div>
    </PublicLayout>
  );
}
