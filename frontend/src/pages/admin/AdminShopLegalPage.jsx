import { useEffect, useState } from "react";
import { ShoppingBag } from "lucide-react";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { api, formatRequestError } from "@/lib/api";
import { Block, Section } from "@/pages/public/LegalPages";
import ShopTabs from "./ShopTabs";

// Rechtstexte des Shops (#1702) - Verwaltung → Finanzen → Shop → Rechtstexte. Nur eine Vorschau des Entwurfs:
// AGB, Zahlung, Versand, Widerruf, Gewährleistung und Datenschutz, gesetzt wie die öffentlichen Rechtsseiten. Öffentlich
// verlinkt werden die Shop-Bedingungen erst mit Shop-Seiten und Checkout (#1712, #1714), nach der rechtlichen Prüfung;
// nur der Datenschutz-Abschnitt steht ab der Stufe „Vereinsmitglieder“ schon auf /privacy.

export default function AdminShopLegalPage() {
  const [doc, setDoc] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api.get("/admin/shop/legal")
      .then(({ data }) => { if (active) setDoc(data); })
      .catch((err) => { if (active) setError(formatRequestError(err, "Die Rechtstexte ließen sich nicht laden.")); });
    return () => { active = false; };
  }, []);

  return (
    <AdminLayout>
      <div className="min-w-0">
        <h1 className="tls-type-title inline-flex items-center gap-3"><ShoppingBag className="w-7 h-7 text-brand" aria-hidden="true" /> <ShortCaps>Shop</ShortCaps></h1>
        <ShopTabs />
        {error && <div className="mt-6 border border-warn/40 bg-warn/10 rounded-sm p-4 tls-type-small" data-testid="shop-legal-error">{error}</div>}
        {!error && !doc && <div className="mt-6 tls-type-small text-white/45" role="status">Lade Rechtstexte …</div>}
        {doc && (
          <article className="mt-6 max-w-4xl" data-testid="shop-legal">
            {doc.draft && (
              <div className="mb-6 rounded-sm border border-warn/40 bg-warn/10 p-4 tls-type-small text-white/85" data-testid="shop-legal-draft-banner">
                <strong>Entwurf</strong> - Fassung {doc.version}. Vor dem ersten Verkauf rechtlich prüfen lassen. Die Shop-Bedingungen
                sind noch nirgends öffentlich verlinkt; der Abschnitt „Datenschutz im Shop“ steht aber ab der Stufe „Vereinsmitglieder“
                in der öffentlichen Datenschutzerklärung. Bis zur Prüfung die Stufe darum nicht über „Nur Admins (Test)“ stellen.
              </div>
            )}
            <h2 className="tls-type-section">{doc.title}</h2>
            <p className="mt-2 tls-type-body text-white/60 max-w-2xl">{doc.intro}</p>
            <div className="mt-8 prose-cms" data-testid="shop-legal-body">
              {doc.sections.map((section) => (
                <Section key={section.id} id={section.id} title={section.title}>
                  {section.blocks.map((block, index) => <Block key={`${section.id}-${index}`} block={block} />)}
                </Section>
              ))}
            </div>
          </article>
        )}
      </div>
    </AdminLayout>
  );
}
