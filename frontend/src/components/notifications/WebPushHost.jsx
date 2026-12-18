import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { useOptionalAuth } from "@/context/AuthContext";
import { CALENDAR_HINT_CLOSED_EVENT, CALENDAR_HINT_EVENT } from "@/lib/calendarHint";
import { WEB_PUSH_EVENT, askState, enableWebPush, markVisit, offerWebPush, rememberAsk, syncWebPush } from "@/lib/webPush";
import { PUSH_OVERLAY, claimOverlay, releaseOverlay, useTourOpen } from "@/lib/overlayGate";

// Die Frage nach Browser-Benachrichtigungen (#1163, #1208): ein ruhiger Kasten unten wie der Abo-Hinweis (am Handy über der
// Leiste), erst nach einer Turnier- oder Event-Anmeldung und nie beim ersten Besuch (lib/webPush). Zuerst die eigene
// Erklärung „Sollen wir dich rufen, wenn du dran bist?“ mit Aufruf, Check-in und Ergebnis; erst „Ja, rufen“ ruft die Frage
// des Browsers auf - nie ohne Klick. „Später“ fragt frühestens bei der nächsten Anmeldung wieder. Steht gerade der
// Abo-Hinweis da, wartet die Frage, bis er zu ist. Am iPhone ohne Home-Bildschirm steht statt der Frage einmal, wie es geht.
// Der Kasten selbst (WebPushHint) lädt erst, wenn die Frage kommt (#2650); einmal geladen, steht er beim nächsten Mal sofort.
let hintModule = null;
let hintPromise = null;

/** Lädt den Kasten der Frage - mehrfach aufrufbar, lädt nur einmal; nach einem Fehler versucht der nächste Aufruf es neu. */
export function loadWebPushHint() {
  hintPromise ||= import("@/components/notifications/WebPushHint").then((module) => {
    hintModule = module;
    return module;
  }, (error) => {
    hintPromise = null;
    throw error;
  });
  return hintPromise;
}

export function WebPushHost() {
  const auth = useOptionalAuth();
  const user = auth?.user || null;
  const [request, setRequest] = useState(null);
  const [calendarOpen, setCalendarOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [Hint, setHint] = useState(() => hintModule?.WebPushHint || null);
  const firstVisit = useRef(null);

  if (firstVisit.current === null) firstVisit.current = markVisit();

  useEffect(() => {
    const onCalendar = () => setCalendarOpen(true);
    const onCalendarClosed = () => setCalendarOpen(false);
    const onAsk = (event) => setRequest(event.detail || { mode: "ask" });
    window.addEventListener(CALENDAR_HINT_EVENT, onCalendar);
    window.addEventListener(CALENDAR_HINT_CLOSED_EVENT, onCalendarClosed);
    window.addEventListener(WEB_PUSH_EVENT, onAsk);
    return () => {
      window.removeEventListener(CALENDAR_HINT_EVENT, onCalendar);
      window.removeEventListener(CALENDAR_HINT_CLOSED_EVENT, onCalendarClosed);
      window.removeEventListener(WEB_PUSH_EVENT, onAsk);
    };
  }, []);

  // Mit Konto: die Anmeldung dieses Browsers auffrischen und eine aufgeschobene Frage beim nächsten Besuch stellen.
  const userId = user?.id || null;
  useEffect(() => {
    // Kontowechsel oder Abmelden (#1208): eine offene Frage gehört dem vorigen Konto.
    setRequest(null);
    if (!userId) return;
    void syncWebPush({ id: userId }).catch(() => null); // Bewusst still: Auffrischen im Hintergrund - der nächste Besuch versucht es wieder.
    if (askState() === "pending" && !firstVisit.current) void offerWebPush(window, { firstVisit: false });
  }, [userId]);

  // Läuft der Rundgang (#2690), wartet die Frage wie beim Abo-Hinweis; steht sie da, wartet der Rundgang.
  const tourOpen = useTourOpen();
  const open = Boolean(request && user && !calendarOpen && !tourOpen);
  const mode = request?.mode;
  const visible = open && Boolean(Hint);
  useEffect(() => {
    if (!visible) return undefined;
    claimOverlay(PUSH_OVERLAY);
    return () => releaseOverlay(PUSH_OVERLAY);
  }, [visible]);

  // Die Frage kommt: den Kasten holen. Lädt er nicht (Netz weg, veraltet nach einem Deploy), bleibt es still - die Frage
  // steht beim nächsten Anlass wieder an.
  const hintReady = Boolean(Hint);
  useEffect(() => {
    if (!request || hintReady) return undefined;
    let alive = true;
    loadWebPushHint().then((module) => {
      if (alive) setHint(() => module.WebPushHint);
    }, () => null);
    return () => { alive = false; };
  }, [request, hintReady]);

  // „Später“ (oder Schließen): erst die nächste Anmeldung fragt wieder (#1208). Den Hinweis fürs iPhone gibt es nur einmal.
  const decline = useCallback(() => {
    rememberAsk(mode === "ios-hint" ? "ios-seen" : "later");
    setRequest(null);
  }, [mode]);

  useEffect(() => {
    if (!open || !hintReady) return undefined;
    const onKey = (ev) => { if (ev.key === "Escape") decline(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, hintReady, decline]);

  async function allow() {
    setBusy(true);
    const result = await enableWebPush(user, request?.config);
    setBusy(false);
    setRequest(null);
    if (result.ok) {
      toast.success("Browser-Benachrichtigungen sind an.", { description: "Was genau kommt, stellst du unter Einstellungen → Benachrichtigungen ein." });
    } else if (result.reason === "denied") {
      toast("Dein Browser hat abgelehnt.", { description: "Erlauben kannst du es in den Website-Einstellungen des Browsers und dann unter Einstellungen → Benachrichtigungen." });
    } else if (result.reason === "error" || result.reason === "no-worker") {
      toast.error("Das hat nicht geklappt. Versuch es unter Einstellungen → Benachrichtigungen noch einmal.");
    }
  }

  // Sichtbar erst mit geladenem Kasten - bis dahin nimmt auch Escape nichts weg.
  if (!open || !Hint) return null;
  return <Hint ios={request.mode === "ios-hint"} reason={request.reason} busy={busy} onAllow={allow} onDecline={decline} />;
}
