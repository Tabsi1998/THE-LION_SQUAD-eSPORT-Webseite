/**
 * Vereins-T-Shirt beim Erstbeitritt (#2963): Stand und Größe. Bezahlt ist das Shirt mit der ersten Beitragsrechnung;
 * bestellt wird es, sobald sie bezahlt ist. Fehlt die Größe, trägt das Mitglied sie hier nach - war schon bezahlt,
 * wird dann sofort bestellt. Ohne Eintrag zeigt die Karte nichts.
 */
import { useCallback, useEffect, useState } from "react";
import { Shirt } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";

export function clubShirtLine(shirt) {
  if (!shirt) return "";
  if (shirt.status === "ordered") return `Dein Vereins-T-Shirt${shirt.size ? ` in ${shirt.size}` : ""} ist bestellt. Es ist mit deinem ersten Beitrag bezahlt.`;
  if (shirt.status === "waiting_size") return "Dein erster Beitrag ist bezahlt. Sag uns noch deine T-Shirt-Größe, dann bestellen wir dein Vereins-T-Shirt.";
  if (shirt.status === "stopped") return "Für dein Vereins-T-Shirt gibt es gerade keine Bestellung. Bei Fragen hilft dir der Vorstand.";
  return `Sobald dein erster Beitrag bezahlt ist, bestellen wir dein Vereins-T-Shirt${shirt.size ? ` in ${shirt.size}` : ""}.`;
}

export default function ClubShirtCard() {
  const [shirt, setShirt] = useState(null);
  const [size, setSize] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => {
    api.get("/membership/club-shirt").then(({ data }) => {
      const row = data && typeof data.club_shirt === "object" ? data.club_shirt : null;
      setShirt(row);
      setSize(row?.size || "");
    }).catch(() => setShirt(null));
  }, []);
  useEffect(() => { load(); }, [load]);
  if (!shirt) return null;

  const save = async (event) => {
    event.preventDefault();
    if (!size) return;
    setBusy(true);
    try {
      const { data } = await api.put("/membership/club-shirt/size", { size });
      setShirt(data.club_shirt);
      toast.success(data.club_shirt?.status === "ordered" ? "Danke! Dein Vereins-T-Shirt ist bestellt." : "Größe gespeichert.");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Die Größe konnte nicht gespeichert werden.");
      load();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mt-6 border border-white/10 rounded-sm bg-[#121212] p-5" data-testid="membership-shirt-card">
      <h2 className="tls-type-section inline-flex items-center gap-2"><Shirt className="w-4 h-4 text-honor" /> Vereins-T-Shirt</h2>
      <p className="mt-2 tls-type-body text-white/70" data-testid="membership-shirt-state">{clubShirtLine(shirt)}</p>
      {shirt.can_set_size && (
        <form onSubmit={save} className="mt-3 flex flex-col sm:flex-row gap-2" data-testid="membership-shirt-form">
          <label htmlFor="membership-shirt-size" className="sr-only">T-Shirt-Größe</label>
          <select id="membership-shirt-size" value={size} onChange={(event) => setSize(event.target.value)} data-testid="membership-shirt-size" className="bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm">
            <option value="">Größe wählen</option>
            {shirt.sizes.map((choice) => <option key={choice} value={choice}>{choice}</option>)}
          </select>
          <button type="submit" disabled={busy || !size || size === shirt.size} data-testid="membership-shirt-save" className="tls-btn tls-btn--primary px-4 py-2 rounded-sm tls-type-label disabled:opacity-50">{busy ? "Speichere…" : "Größe speichern"}</button>
        </form>
      )}
    </div>
  );
}
