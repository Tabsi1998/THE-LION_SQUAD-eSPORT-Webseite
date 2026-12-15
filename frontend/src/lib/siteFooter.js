// Footer (#403): drei Spalten mit den Hauptbereichen und ein Kontaktblock aus den öffentlichen
// Vereinsdaten - dieselben Werte wie Impressum und Kontaktseite (Rechtliches II), damit sich der
// Footer mit Dolibarr mitpflegt. Ohne React, damit es sich testen lässt.

export function footerColumns(settings = {}, { isMember = false } = {}) {
  const discord = String(settings?.discord_invite_url || "").trim();
  const join = [
    { to: "/community", label: "Community" },
    discord ? { href: discord, label: "Discord", external: true } : null,
    { to: "/calendar", label: "Kalender" },
    // Mitglieder: kein Eintrag (Fabian 27.11.) - Mein Bereich liegt im Profil-Menü rechts oben.
    isMember ? null : { to: "/membership/join", label: "Mitglied werden" },
    // FAQ (#2448, vorher Hilfe #2295), gleich neben dem Kontakt.
    { to: "/faq", label: "FAQ" },
    { to: "/contact", label: "Kontakt" },
  ].filter(Boolean);
  return [
    {
      key: "club",
      title: "Verein",
      links: [
        { to: "/about", label: "Über uns" },
        { to: "/board", label: "Vorstand" },
        { to: "/references", label: "Referenzen" },
        { to: "/sponsors", label: "Sponsoren" },
        { to: "/partners", label: "Partner" },
        { to: "/galerie", label: "Galerie" },
      ],
    },
    {
      key: "esports",
      title: "eSports",
      links: [
        { to: "/tournaments", label: "Turniere" },
        { to: "/events", label: "Events" },
        { to: "/fastlap", label: "Fast Lap" },
        { to: "/seasons/current", label: "Jahreswertung" },
        { to: "/teams", label: "Teams" },
        { to: "/players", label: "Spieler" },
      ],
    },
    { key: "join", title: "Mitmachen", links: join },
  ];
}

/**
 * Öffentliche TestFlight-Beta der LionsAPP für das iPhone (#3080). Solange kein App-Store-Link gepflegt ist, zeigt die
 * Website diesen Link - ein Link aus den Einstellungen (App Store oder ein anderer TestFlight-Link) geht vor.
 */
export const TESTFLIGHT_BETA_URL = "https://testflight.apple.com/join/UwbTQPe5";

/**
 * Knopfleiste (#425): Discord als offizieller Knopf, die LionsAPP als eigene Store-Knöpfe (#1084) für Google Play und
 * den App Store - Google Play erst, wenn der Link gepflegt ist (nur mit Link zum öffentlichen Eintrag), vorher ein stiller
 * Chip „bald …“. Für das iPhone gibt es ohne App-Store-Link die TestFlight-Beta (#3080).
 */
export function footerButtons(settings = {}) {
  const discord = String(settings?.discord_invite_url || "").trim();
  const play = String(settings?.play_store_url || "").trim();
  const apple = String(settings?.app_store_url || "").trim();
  const playStoreUrl = /^https?:\/\/play\.google\.com\//i.test(play) ? play : null;
  const appStore = /^https?:\/\/apps\.apple\.com\//i.test(apple);
  const testflight = /^https:\/\/testflight\.apple\.com\/join\//i.test(apple);
  const appStoreUrl = appStore || testflight ? apple : TESTFLIGHT_BETA_URL;
  const beta = !appStore;
  return {
    discord: /^https?:\/\//i.test(discord) ? discord : null,
    playStoreUrl,
    appStoreUrl,
    // Beschriftung des Apple-Knopfs: im App Store oder als Beta über TestFlight (#3080).
    appStoreSmall: beta ? "iPhone-Beta über" : "Laden im",
    appStoreBig: beta ? "TestFlight" : "App Store",
    playSoonLabel: "LionsAPP – bald bei Google Play",
  };
}

/** Kontaktblock: nur, was gepflegt ist - eine leere Zeile gibt es nicht. */
export function contactLines(settings = {}) {
  const name = String(settings?.legal_name || settings?.club_name || "").trim();
  const street = String(settings?.street_address || "").trim();
  const place = [settings?.postal_code, settings?.city].map((part) => String(part || "").trim()).filter(Boolean).join(" ");
  const email = String(settings?.contact_email || "").trim();
  const zvr = String(settings?.zvr_number || "").trim();
  return {
    name: name || null,
    address: [street, place].filter(Boolean),
    email: email || null,
    zvr: zvr ? `ZVR ${zvr}` : null,
    any: Boolean(name || street || place || email || zvr),
  };
}
