import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { zuTun, zuTunNachladen } from "@/lib/meinBereichZuTun";
import { gemeinsamLaden } from "@/lib/gemeinsamLaden";

// „Zu tun“ (#2059, #2753): offene Rechnung, Beitrag, Einwilligung, Nummer, Abstimmung, Versammlung, Gewinn, Zwei-Faktor.
// Der Rahmen von „Mein Bereich“ zählt damit die Zahl an der Gruppe, der Start zeigt die Knöpfe.
export function useZuTunDaten(user, mitglied, secondFactor) {
  const [state, setState] = useState({ items: [], loaded: false });
  const userId = user?.id || "";
  const lauf = useRef(0);
  const load = useCallback((event) => {
    if (!userId || !zuTunNachladen(event)) return;
    // Rechnungen, Mitgliedschaft und Vereins-Übersicht holt die geöffnete Seite auch - eine Anfrage für beide.
    const frisch = Boolean(event);
    const geteilt = (path) => gemeinsamLaden(path, { frisch, konto: userId });
    // Nur der letzte Lauf zählt - nach einem Kontowechsel kommt der vorige nicht mehr an.
    const nr = ++lauf.current;
    const member = (path, get = api.get) => (mitglied ? get(path) : Promise.resolve({ data: null }));
    Promise.allSettled([
      geteilt("/account/invoices"),
      api.get("/prizes/me/open-count"),
      member("/membership/me", geteilt),
      member("/membership/me/consents"),
      member("/membership/me/jersey-number"),
      member("/membership/area-summary", geteilt),
    ]).then(([invoices, prizes, membership, consents, jersey, area]) => {
      if (nr !== lauf.current) return;
      const value = (result) => (result.status === "fulfilled" && result.value?.data && typeof result.value.data === "object" ? result.value.data : null);
      setState({
        loaded: true,
        items: zuTun({
          invoices: value(invoices),
          prizes: value(prizes)?.count || 0,
          membership: value(membership),
          consents: value(consents),
          jersey: value(jersey),
          area: value(area),
          secondFactor,
        }),
      });
    });
  }, [userId, mitglied, secondFactor]);
  useEffect(() => { load(); }, [load]);
  useApiInvalidation(load, ["account/invoices", "membership", "prizes", "documents"]);
  return state;
}
