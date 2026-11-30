import { useCallback, useEffect, useId, useRef, useState } from "react";
import { AnimatePresence, LazyMotion, MotionConfig, domAnimation, m } from "framer-motion";
import { Ban, Flag, MoreVertical, ShieldCheck } from "lucide-react";
import { motionTransition } from "@/lib/motion";

// Das Menü im Kopf einer Unterhaltung (#1243): „Benutzer melden“ und „Blockieren“ (bzw. „Blockierung aufheben“) hinter
// dem Knopf mit den drei Punkten - wie in der App (DirectThreadScreen, #414), auf allen Bildschirmgrößen gleich. Die
// Rückfragen (Melden mit Begründung, Blockieren mit Bestätigung) bleiben bei der Seite.
//
// Bedienung wie ein Menü (WAI-ARIA Menu Button): Pfeil runter am Knopf öffnet auf dem ersten, Pfeil hoch auf dem letzten
// Eintrag; im Menü Pfeiltasten, Pos1/Ende, Esc schließt und gibt den Fokus an den Knopf zurück, ein Tipp daneben
// schließt. Es wächst aus der Ecke des Knopfs (oben rechts) und blendet ein; mit „Bewegung reduzieren“ blendet es nur.

const itemClass = "tls-chat-menu-item w-full min-h-11 md:min-h-0 flex items-center gap-2.5 px-3 py-3 md:py-2.5 text-left tls-type-label transition-colors duration-fast ease-tls focus:outline-none";

export function ConversationMenu({ name, blockedByMe, onReport, onToggleBlock }) {
  const [open, setOpen] = useState(false);
  const boxRef = useRef(null);
  const triggerRef = useRef(null);
  const menuRef = useRef(null);
  const menuId = useId();
  // Wo der Fokus beim Öffnen landet: Klick und Pfeil runter auf dem ersten, Pfeil hoch auf dem letzten Eintrag.
  const startAt = useRef("first");
  const label = blockedByMe ? "Melden oder Blockierung aufheben" : "Melden oder blockieren";

  const items = () => [...(menuRef.current?.querySelectorAll('[role="menuitem"]') || [])];
  const focusItem = (index) => {
    const list = items();
    if (!list.length) return;
    list[(index + list.length) % list.length].focus();
  };

  const close = useCallback((returnFocus = true) => {
    setOpen(false);
    if (returnFocus) triggerRef.current?.focus();
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    const onPointerDown = (event) => {
      if (!boxRef.current?.contains(event.target)) setOpen(false);
    };
    window.addEventListener("pointerdown", onPointerDown);
    // Beim Öffnen steht der Fokus gleich auf einem Eintrag - Pfeiltasten und Eingabe gehen sofort.
    const frame = requestAnimationFrame(() => {
      const list = menuRef.current?.querySelectorAll('[role="menuitem"]') || [];
      list[startAt.current === "last" ? list.length - 1 : 0]?.focus();
    });
    return () => {
      window.removeEventListener("pointerdown", onPointerDown);
      cancelAnimationFrame(frame);
    };
  }, [open]);

  const onMenuKeyDown = (event) => {
    const list = items();
    const index = list.indexOf(document.activeElement);
    if (event.key === "ArrowDown") {
      event.preventDefault();
      focusItem(index + 1);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      focusItem(index - 1);
    } else if (event.key === "Home") {
      event.preventDefault();
      focusItem(0);
    } else if (event.key === "End") {
      event.preventDefault();
      focusItem(list.length - 1);
    } else if (event.key === "Escape") {
      event.preventDefault();
      close();
    } else if (event.key === "Tab") {
      setOpen(false);
    }
  };

  const onTriggerKeyDown = (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      startAt.current = event.key === "ArrowUp" ? "last" : "first";
      setOpen(true);
    }
  };

  // Erst schließen, dann die Rückfrage öffnen: die bringt ihren eigenen Fokus mit.
  const pick = (action) => {
    close();
    action?.();
  };

  return (
    <div ref={boxRef} className="relative shrink-0">
      <button
        ref={triggerRef}
        type="button"
        onClick={() => {
          startAt.current = "first";
          setOpen((value) => !value);
        }}
        onKeyDown={onTriggerKeyDown}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        aria-label={label}
        title={label}
        data-testid="conversation-menu"
        className={`tls-hit tls-chat-menu-trigger inline-flex h-9 w-9 items-center justify-center rounded-sm border transition-[color,background-color,border-color,transform] duration-fast ease-tls ${open ? "border-[#29B6E8]/50 bg-[#29B6E8]/10 text-[#29B6E8]" : "border-transparent text-white/70 hover:text-white hover:border-white/10"}`}
      >
        <MoreVertical className="w-5 h-5" aria-hidden="true" />
      </button>
      <LazyMotion features={domAnimation}>
        <MotionConfig reducedMotion="user">
          <AnimatePresence>
            {open ? (
              <m.div
                key="conversation-menu"
                ref={menuRef}
                id={menuId}
                role="menu"
                aria-label={name ? `Aktionen für ${name}` : "Aktionen"}
                onKeyDown={onMenuKeyDown}
                data-testid="conversation-menu-list"
                initial={{ opacity: 0, scale: 0.96, y: -4 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.98, y: -2 }}
                transition={motionTransition("fast")}
                style={{ transformOrigin: "top right" }}
                className="absolute right-0 top-full mt-2 w-60 max-w-[calc(100vw-2rem)] border border-white/10 bg-[#0F0F10] rounded-sm shadow-2xl shadow-black/70 overflow-hidden z-[70] py-1"
              >
                <button type="button" role="menuitem" tabIndex={-1} onClick={() => pick(onReport)} data-testid="conversation-report" className={`${itemClass} text-white/85 hover:bg-white/5 focus-visible:bg-white/5`}>
                  <Flag className="w-4 h-4 shrink-0 text-warn" aria-hidden="true" /> Benutzer melden
                </button>
                <button type="button" role="menuitem" tabIndex={-1} onClick={() => pick(onToggleBlock)} data-testid="conversation-block" className={`${itemClass} border-t border-white/10 ${blockedByMe ? "text-white/85 hover:bg-white/5 focus-visible:bg-white/5" : "text-warn hover:bg-warn/10 focus-visible:bg-warn/10"}`}>
                  {blockedByMe ? <ShieldCheck className="w-4 h-4 shrink-0" aria-hidden="true" /> : <Ban className="w-4 h-4 shrink-0" aria-hidden="true" />}
                  {blockedByMe ? "Blockierung aufheben" : "Blockieren"}
                </button>
              </m.div>
            ) : null}
          </AnimatePresence>
        </MotionConfig>
      </LazyMotion>
    </div>
  );
}
