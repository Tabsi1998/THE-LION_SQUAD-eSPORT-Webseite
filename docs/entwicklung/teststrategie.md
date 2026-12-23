# Teststrategie: Website und LionsAPP

Welche Tests es gibt, was sie wirklich prüfen, wo Lücken sind – und was als Nächstes dazukommt. „Live“ heißt hier
immer: echter Server mit Testdaten ([Abnahme lokal](abnahme-lokal.md)), **nie Produktion**, keine echten Konten.

## Ebenen

| Ebene | Werkzeug | Server | Läuft | Prüft |
| --- | --- | --- | --- | --- |
| Backend-Unit und -Abläufe | pytest (`backend/tests/`) | mongomock, Teil auf echtem MongoDB | jeder PR | Regeln, Rechte, Routen |
| API-Vertrag | pytest, `tests/contracts/`, Routen-Inventar | nachgestellt | jeder PR | Verträge zu Vereinsmodul, App, Web |
| Web-Unit | Vitest (`frontend/src/**/*.test.*`) | keiner | jeder PR | Logik, Bausteine, Wächter |
| Web-E2E nachgestellt | Playwright (`frontend/e2e/`), PC und Pixel 5 | API über `page.route` | jeder PR | Oberfläche, Layout, Zustände |
| **Web-E2E echt (Abnahme)** | Playwright (`frontend/e2e/abnahme/`, `liga-abnahme/`) | Docker-Stand mit Testdaten | jede Nacht | ganze Abläufe Browser → Server → Datenbank |
| App-Unit | Jest + RNTL (`mobile/src/**`) | nachgestellt | jeder PR | Logik und Screens |
| **App-E2E Android** | Maestro (`mobile/e2e/`) | Docker-Stand, Emulator | von Hand vor einem App-Release | Start, Anmeldung, Turnier-Anmeldung, Sitzung |
| App-Screenmatrix | Maestro, [Screenmatrix](app-screenmatrix.md) | Docker-Stand, Emulator | von Hand vor einem App-Release | Bilder je Geräteprofil: 320/360 dp, Tablet, quer, Schrift 1,5/2, Kerbe |
| Echte Geräte | [Geräte-Prüfliste](geraete-pruefliste.md) | je nach Punkt | vor App-Release und großen Web-Änderungen | Push, Tastatur, Safari, Gefühl |

## Was die Abnahme abdeckt

- **Turniere und Spieltag:** Matchplan, Modi des Weiterkommens, Live-Warteschlange, TV-Tafeln, Vor-Ort-Zugang, Druck.
- **Liga:** Anmeldung, Ablauf, Check-in, Veto, Strafen, Tabelle, Regelwerk, Saisonende.
- **Serien, Fast Lap, Kalender, Verwaltung von Spielen und Maps.**
- **Konto** (`konto-abnahme.spec.js`): registrieren, Adresse bestätigen, anmelden, abmelden, „Mein Bereich“ als
  Mitglied und ohne Mitgliedschaft – am PC und am Handy mit Touch.

Die ganze Web-Suite lokal in Teilen unter 10 Minuten: [Web-Vollabnahme in Teilen](web-vollabnahme.md).

## Handy im Browser

Eine Spec, die Handy-Verhalten meint, setzt das Gerät selbst (`test.use(devices["Pixel 5"])`): so laufen Touch,
`isMobile` und User-Agent auch im nächtlichen Lauf mit, der nur Chromium startet. Nur die Breite zu ändern, reicht
für Menüs und Tippziele nicht.

Firefox und WebKit (Safari) sind Zusatzläufe von Hand:

```bash
ABNAHME=1 E2E_EXTRA_BROWSERS=1 E2E_BASE_URL=http://127.0.0.1:23000 \
  npx playwright test e2e/abnahme/konto-abnahme --project=webkit --project=firefox --workers=1
```

WebKit braucht am HTTP-Stand die Ausnahme von `upgrade-insecure-requests` (siehe Spec). Firefox kann kein Handy
nachstellen.

## Lücken, nach Wichtigkeit

| Lücke | Risiko | Vorschlag |
| --- | --- | --- |
| Passwort vergessen/zurücksetzen und Zwei-Faktor-Einrichtung über die Oberfläche | Konto gesperrt, ohne dass ein Test es merkt | Konto-Abnahme erweitern |
| Turnier- und Event-Anmeldung durch Spieler im Web gegen den echten Server | Kernablauf nur nachgestellt | eigene Abnahme-Spec |
| Mitgliedsantrag bis zur Annahme | Weg neuer Mitglieder | Abnahme mit nachgestelltem Vereinsmodul |
| Konto-Specs in Firefox/WebKit nur von Hand | Safari-Fehler fallen spät auf | wöchentlicher Zusatzlauf |
| App-E2E nur von Hand | wird vergessen | Schritt in der Release-Checkliste, später nächtlich |
| App: Frage nach Benachrichtigungen | die App fragt im Emulator nie | Geräte-Prüfliste; sonst ein Schalter nur für Testbuilds |
| App: Push-Zustellung, Passkey, Kamera, App-Updates | Emulator ohne Play-Dienste | bleibt auf der Geräte-Prüfliste |
| iOS | gar nicht getestet | siehe unten |
| Shop: Kauf als Gast, Mitglied, Nicht-Mitglied; Webhooks mit echten Beispielen | Bestellweg nur in Teilen geprüft | [Shop-Tests](shop-tests.md), nach #1713 und #1720 |

## iOS: Entscheidung offen

Auf Linux gibt es weder iOS-Simulator noch Xcode. Heute deckt nur Playwright-WebKit mit iPhone-Profil die
**Website** ab – nah an Safari, aber nicht dasselbe. Für die App (#2647) braucht es einen dieser Wege:

| Weg | Kosten (Richtwert, vor Entscheidung prüfen) | Gut für | Haken |
| --- | --- | --- | --- |
| Eigener Mac mini | einmalig ab etwa 700 € | Simulator, Maestro, lokale Builds, wie bei Android | Gerät pflegen |
| GitHub-Actions-Runner mit macOS | in öffentlichen Repos ohne Minutenkosten | automatische Builds und Simulator-Flows | kein Durchklicken von Hand, Signierschlüssel als Geheimnis |
| EAS (Expo) Cloud-Builds | Gratis-Stufe begrenzt, darüber Abo | Builds für TestFlight | testet nichts |
| Gemieteter Cloud-Mac | stunden- oder monatsweise | kurzfristig | laufende Kosten |

Dazu kommt in jedem Fall das Apple-Entwicklerprogramm (jährliche Gebühr) für TestFlight und echte Geräte.
**Empfehlung:** zuerst GitHub-macOS-Runner für Build und Simulator-Flow, Prüfung am eigenen iPhone über TestFlight;
einen Mac erst kaufen, wenn das nicht reicht.

## Regeln für neue E2E-Tests

- Testdaten nur aus den Seeds (`scripts/seed_abnahme*.py`), Termine relativ zu heute.
- Jede Abnahme-Spec sammelt Konsolenfehler und 4xx/5xx (`watch`); eine Ausnahme nennt ihren Grund oder ihr Issue.
- Warten auf Zustände, nie auf feste Zeiten.
- Bilder nur mit erfundenen Namen.
