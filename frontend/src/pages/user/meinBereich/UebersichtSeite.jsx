import { Link, Navigate, useOutletContext } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { BEREICH } from "@/lib/meinBereich";
import { BereichListe } from "./BereichNav";
import { BereichSeite } from "./BereichSeite";
import { Identitaet } from "./MeinBereichLayout";

// Einstellungen (#2753, vorher „Mein Bereich“ #2059): Hier werden nur Daten gepflegt, eine eigene Übersicht gibt es
// nicht mehr. „Zu tun“ steht im Start. Am PC öffnet /einstellungen gleich „Profil“, die Gruppen stehen dort in der
// Seitenleiste. Am Handy ist /einstellungen die Liste der Gruppen; die Zahl an einer Gruppe sagt, dass dort etwas offen ist.

const BREIT = "(min-width: 1024px)";

function istBreit() {
  return typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia(BREIT).matches;
}

export default function UebersichtSeite() {
  const { offen, gruppen, user } = useOutletContext();
  if (istBreit()) return <Navigate to={`${BEREICH}/profil`} replace />;
  return (
    <BereichSeite title="Einstellungen" docTitle="Einstellungen" intro="Hier pflegst du deine Daten. Was gerade offen ist, steht im Start." back={false} testId="mein-bereich-start">
      <div className="mb-6"><Identitaet user={user} /></div>
      <BereichListe gruppen={gruppen.filter((item) => item.key !== "start")} offen={offen} />
      <Link to="/dashboard" data-testid="einstellungen-zum-start" className="tls-btn tls-btn--quiet mt-6 inline-flex min-h-11 items-center gap-1.5 rounded-sm px-4 py-2 tls-type-label">
        Zum Start <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
      </Link>
    </BereichSeite>
  );
}
