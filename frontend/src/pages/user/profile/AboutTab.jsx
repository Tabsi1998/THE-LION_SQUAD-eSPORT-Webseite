import { Link } from "react-router-dom";
import { usePublicSiteSettings } from "@/hooks/usePublicSiteSettings";
import { footerButtons } from "@/lib/siteFooter";
import { StoreButton } from "@/components/tls/StoreButton";
import { openCookieSettings } from "@/components/tls/CookieConsent";

// Über die App (#1146): dieselbe Gruppe wie in der App - hier die LionsAPP zum Laden und das Rechtliche. Version und
// „Was ist neu“ zeigt die App selbst.

export function AboutTab() {
  const settings = usePublicSiteSettings();
  const stores = footerButtons(settings);
  return (
    <div className="space-y-5" data-testid="settings-about">
      <section className="border border-white/10 rounded-sm bg-[#0A0A0A] p-5 space-y-3">
        <h2 className="tls-type-section">Die LionsAPP</h2>
        <p className="tls-type-small text-white/60">Termine, Turniere, Chats und dein Profil am Handy – dasselbe Konto wie hier.</p>
        <div className="flex flex-wrap items-center gap-3" data-testid="settings-about-stores">
          {stores.playStoreUrl ? <StoreButton href={stores.playStoreUrl} testId="settings-play-button" /> : null}
          {stores.appStoreUrl ? <StoreButton href={stores.appStoreUrl} small={stores.appStoreSmall} big={stores.appStoreBig} icon="apple" testId="settings-appstore-button" /> : null}
        </div>
      </section>
      <section className="border border-white/10 rounded-sm bg-[#0A0A0A] p-5">
        <h2 className="tls-type-section">Rechtliches</h2>
        <ul className="mt-3 grid gap-2 sm:grid-cols-2 tls-type-small">
          <li><Link to="/privacy" className="text-brand hover:underline" data-testid="settings-privacy-policy">Datenschutz</Link></li>
          <li><Link to="/imprint" className="text-brand hover:underline" data-testid="settings-imprint">Impressum</Link></li>
          <li><Link to="/terms" className="text-brand hover:underline">Nutzungsbedingungen</Link></li>
          <li><button type="button" onClick={openCookieSettings} className="text-brand hover:underline">Cookie-Einstellungen</button></li>
        </ul>
      </section>
    </div>
  );
}
