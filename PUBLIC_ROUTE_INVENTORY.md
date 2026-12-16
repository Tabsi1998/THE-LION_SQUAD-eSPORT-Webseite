# Inventar der oeffentlichen Routen

Dieses Dokument ist der Deployment-Vertrag fuer oeffentliche, private, kanonische und alte Website-URLs. Die Anwendung laeuft hinter einem aeusseren Reverse Proxy, der HTTPS terminiert. Dieser Proxy muss den oeffentlichen `Host` bewahren, einen vertrauenswuerdigen `X-Forwarded-Proto`-Wert setzen und Pfade unveraendert an den Frontend-Container weiterreichen. Redirects bleiben in `frontend/nginx.conf`, damit dieselben Regeln unabhaengig vom eingesetzten Proxy-Produkt gelten.

## Kanonische indexierbare Routen

Statische Routen in der XML-Sitemap:

| Zweck | Kanonische Route |
| --- | --- |
| Start und Verein | `/`, `/about`, `/board`, `/contact` |
| Inhalte | `/news`, `/events`, `/galerie`, `/references` |
| eSports | `/esports`, `/tournaments`, `/fastlap` |
| Community und Verein | `/teams`, `/servers`, `/members`, `/membership/join` |
| FAQ (#2448) | `/faq` und je Anleitung `/faq/<thema>` |
| Unterstuetzung | `/sponsors`, `/partners` |

Dynamische Sitemap-Routen sind auf veroeffentlichte/oeffentliche Datensaetze begrenzt:

- `/news/<slug>`
- `/events/<slug>`
- `/tournaments/<slug>` sowie `/bracket`, `/matches` und `/standings`
- `/fastlap/<slug>`
- `/seasons/<slug>`
- `/members/<slug>` fuer offizielle Vereinsprofile
- `/teams/<id>`
- `/references/<id>`
- `/galerie/<slug>`
- `/liga` und `/liga/<liga>/<season>` - nur Seasons mit Sichtbarkeit `public`; `/liga` nur, wenn es mindestens eine gibt
- `/liga/<liga>/<season>/regeln` (#1646) - nur Seasons mit Sichtbarkeit `public`, die ein Regelwerk haben (eigenes oder das der Liga)
- `/liga/<liga>/<season>/spieltage` und `/liga/<liga>/<season>/teams` (#2268) - nur Seasons mit Sichtbarkeit `public`, sobald eine Staffel über den Entwurf hinaus ist

Felder der Turnier- und Fast-Lap-Antworten (#2185): `GET /api/tournaments`, `GET /api/tournaments/<slug>`, `GET /api/f1/challenges` und `GET /api/f1/challenges/<slug>` liefern Gästen und Mitgliedern ohne Rechte am Turnier bzw. an der Fast Lap nur die Felder aus `PUBLIC_TOURNAMENT_FIELDS` bzw. `PUBLIC_CHALLENGE_FIELDS` (`backend/services/event_public.py`) - eine Liste erlaubter Felder, damit ein neues internes Feld nicht von selbst hinausgeht. Ein neues Feld, das Web oder App öffentlich lesen sollen, kommt dort dazu. Die Turnierleitung und die eingesetzten Helfer bekommen weiter alles.

`backend/routes/setup_routes.py` verwaltet die statische Sitemap-Liste und wendet Veroeffentlichungs-/Sichtbarkeitsfilter auf dynamische Datensaetze an. Die Slug-Historie leitet auf den aktuellen kanonischen Slug weiter.

Liga (docs/LIGA.md, #1622): Eine Staffel ist ein Turnier und folgt den Regeln von `/tournaments/<slug>` - in der Sitemap nur, solange sie oeffentlich und kein Entwurf ist (Season-Sichtbarkeit `public`). Die Liga selbst liest die Website ueber `GET /api/leagues` und `GET /api/leagues/<liga>/<season>`; beide liefern nur Seasons, die die Person nach `league_seasons.visibility` sehen darf (`off` antwortet 404), dazu `GET /api/leagues/<liga>/<season>/staffeln/<staffel>` (Tabelle, Spielwochen, Ergebnisse - nur sichtbare Staffeln). Die Ligaseite `/liga/<liga>/<season>` (P5, #1625) ist bei `members` erreichbar, aber `noindex` mit neutraler Vorschau; bei `admins` und `off` liefert die Vorschau 404 und die Seite sagt „Liga nicht gefunden“. Der Menüpunkt „Liga“ erscheint nur, wenn die Lese-API der Person eine Season zeigt.

Season-Seite mit Unterseiten (#2268): `/liga/<liga>/<season>/spieltage` (Spielplan je Staffel, Woche in `?staffel=…&woche=…`) und `/liga/<liga>/<season>/teams` lesen dieselben Routen und folgen derselben Sichtbarkeit; die Vorschau hat eigene Adresse und eigenen Titel (`noindex` bei `members`, 404 bei `admins`/`off`). Neue öffentliche Felder, alle additiv: `GET /api/leagues/<liga>/<season>` trägt in `season` `result_rules` (je Modus nur die Regel: Art, Ziel, Grenze, Zeit, Verlängerung, Remis - keine Einstellungen der Verwaltung) und `schedule_rules` (72-h-Regel und Verschiebung; Erinnerung und „überfällig“ bleiben intern); `GET …/staffeln/<staffel>` trägt je Team `logo_url` (das Logo der Teamseite, nur bei Teams mit `is_public` nicht `false`, sonst `null`). Grund eines Punktabzugs, Verfahren und Vorfälle stehen in keiner dieser Antworten. Auch der Grund einer Map-Wiederholung (`games[].replay_reason`) steht in keiner öffentlichen Antwort (Ligaseite, Staffel, `GET /api/matches/<id>`, Matchseite für Fremde) - nur im Block `league` der Matchseite für die beiden Teams und die Leitung.

Saisonabschluss (docs/LIGA.md, F.1 #1645): keine neue öffentliche Route. `GET /api/leagues/<liga>/<season>/staffeln/<staffel>` trägt zusätzlich `staffel.final` (`null`, solange gespielt wird): Fassung, Zeitpunkt des Abschlusses, Meister (Anzeigename des Teams), die Entscheide der Leitung mit Art und Grund und die Bezeichnung der Regelfassung - nie, wer abgeschlossen oder wieder geöffnet hat, und nie den Grund des Wiederöffnens. Tabelle (`standings`, auch `GET /api/tournaments/<id>/standings`, TV und PDF) ist bei einer abgeschlossenen Staffel der gespeicherte Endstand. Cockpit, Abschließen und Wiederöffnen liegen unter `/api/admin/leagues/…` (robots gesperrt).

Regelwerk der Liga (docs/LIGA.md, #1646): `/liga/<liga>/regeln` und `/liga/<liga>/<season>/regeln` lesen `GET /api/league-rules/leagues/<liga>` bzw.
`GET /api/league-rules/seasons/<liga>/<season>`, dazu `/compare` und `/versions/<id>/pdf` unter denselben Adressen - alles nach `league_seasons.visibility`, unsichtbar antwortet 404 (die Seite der Liga, sobald
eine ihrer Seasons sichtbar ist). `members`: erreichbar, aber `noindex` mit neutraler Vorschaukarte, das PDF mit `X-Robots-Tag: noindex`. Alte Fassungen (`?version=`) und der Vergleich (`?vergleich=`) sind nie indexiert.
`POST /api/league-rules/consents` verlangt eine Anmeldung und Verantwortung für das Co-Team. `/compare` und `/versions/<id>/pdf` haben eine Bremse je Besucher (nginx-Zone `tls_rules_heavy`, im Server 60 je Minute) und bleiben `no-store`.

Selbstanmeldung der Liga (docs/LIGA.md, #2205): `GET /api/leagues/<liga>/<season>` trägt für alle nur Fenster-Stand und freie Plätze, keine Personen und keine Anträge. `/liga/<liga>/<season>/anmelden` verlangt eine Anmeldung und ist nicht in der Sitemap;
`GET …/application`, `POST …/applications` und `POST …/applications/<id>/withdraw` verlangen eine Anmeldung und folgen `league_seasons.visibility` (unsichtbar 404), Schreiben dürfen nur Captain und Vertreter. `GET /api/me/league-applications` zeigt nur die eigenen Co-Teams.
Startrechte (docs/LIGA.md, F.2a #1627): `POST /api/me/league-applications/<id>/start-right` (zusagen bzw. Nachrücken ablehnen) verlangt eine Anmeldung, nur Captain und Vertreter des Co-Teams (sonst 403), nur für übernommene Anträge (sonst 404); `GET /api/me/league-applications` trägt `start_rights` nur für eigene Co-Teams in Seasons, die die Person sehen darf. Öffentlich kommt nichts dazu.
Neue Season aus dem Vorgänger (docs/LIGA.md, F.2 #1627): `POST /api/me/league-applications/<id>/withdraw` verlangt eine Anmeldung, nur Captain und Vertreter des Co-Teams (sonst 403), nur für übernommene Anträge (sonst 404), auch für eine noch unsichtbare Season - dort zeigt `GET /api/me/league-applications` übernommene Co-Teams ohne Link (`url: null`). `GET /api/teams/<id>` und `GET /api/users/public/<name>` tragen `league_history` nur aus Seasons und Staffeln, die die Person sehen darf. `GET|POST /api/admin/leagues/seasons/<id>/successor` und `…/successor/recompute` sind Verwaltung (`/api/admin/`, Zuständigkeit „Liga verwalten“).

Sperrliste der Season (docs/LIGA.md, C.4 #2218): keine eigene öffentliche Route. `GET /api/leagues/<liga>/<season>` trägt `loadout_bans` (Schnappschuss der geltenden Version ohne Notiz und Autor, `null` ohne Liste) nach derselben Sichtbarkeit; im Regelwerk steht sie als Baustein. Die Matchseite eines Staffel-Spiels (`GET /api/matches/<id>/page`) trägt im Block `league` dieselbe Form als `loadout_bans` (die für dieses Spiel geltende Liste, #2287); eine ganz gesperrte Klasse nennt ihre Einträge (`items`, Name und Bild). Die Bibliothek (`/api/games/<id>/equipment…`) und die Verwaltung der Liste (`/api/admin/leagues/seasons/<id>/loadout-bans…`) sind nie öffentlich.

Check-in der Liga (docs/LIGA.md, D.2, #1652): `POST /api/matches/<id>/checkin` und `POST /api/matches/<id>/checkin/start` verlangen eine Anmeldung und die Verantwortung für eine Seite des Spiels (Captain, Vertreter) oder das Liga-Recht „Spiele betreuen“; Unbeteiligte bekommen 403, Spiele ohne Check-in 409. `GET /api/matches/<id>/page` trägt den Block `checkin` nur für Beteiligte und Leitung; `matches_v2.flow` (Konto-Kennungen) steht in keiner öffentlichen Antwort. `GET|PUT /api/admin/leagues/seasons/<id>/checkin-rules` ist Verwaltung (`/api/admin/`, robots gesperrt).

Veto der Liga (docs/LIGA.md, D.3, #1618): `POST /api/matches/<id>/veto/pick` verlangt eine Anmeldung und die Verantwortung für die Seite am Zug (Captain, Vertreter), `POST /api/matches/<id>/veto/lead` das Liga-Recht „Spiele betreuen“; Unbeteiligte bekommen 403, Spiele ohne Veto 409. `GET /api/matches/<id>/page` trägt den Block `checkin.veto` nur für Beteiligte und Leitung; `matches_v2.flow.veto` (Konto-Kennungen) steht in keiner öffentlichen Antwort, `planned_games` (die Spielreihenfolge, keine Personen) schon. `GET|PUT /api/admin/leagues/seasons/<id>/veto-rules` und `…/veto-rules/proposal` sind Verwaltung (`/api/admin/`, robots gesperrt). Vorgabe der Woche (#2326): `GET|PUT /api/admin/leagues/seasons/<id>/veto-presets` sind ebenfalls Verwaltung (lesen jede Zuständigkeit der Liga, speichern „Season konfigurieren“); `league_seasons.veto_presets` (Spielwoche, Modus, Map) trägt keine Personen, die Historie nennt die Leitung nur in dieser Verwaltungsantwort. Die vorgegebene Map steht mit der Rolle `preset` in `planned_games` (öffentlich, keine Personen), der Merker `matches_v2.flow.veto_wait` bleibt wie `flow.veto` intern. `POST /api/matches/<id>/veto/ready` („Bereit zum Veto“ nach einer nachgetragenen Vorgabe, Nr. 127) verlangt wie ein Zug eine Anmeldung und die Verantwortung für die eigene Seite; Leitung und Unbeteiligte bekommen 403. `POST /api/matches/<id>/veto/start` (Notfall-Start) verlangt das Liga-Recht „Spiele betreuen“ und einen Grund, mit der Befangenheitsprüfung wie jeder Eingriff. Die Bereit-Markierungen (`flow.veto_wait.ready`) tragen keine Personen und bleiben intern.

## Oeffentlich, aber bewusst nicht indexiert

Diese Routen bleiben erreichbar, damit Menschen sie verwenden und Crawler `noindex, follow` lesen koennen. Sie stehen nicht in der Sitemap:

- `/privacy`, `/imprint` und `/terms`
- `/players` und `/u/<username>`
- `/membership/apply`
- `/matches/<id>`
- `/references/series/<spur>/<saison>` (Serienseite mit Tabellen, #1745: fremde Namen nur in Tabellen, nie in der Sitemap)
- `/references/series/<spur>/<saison>/runde/<nr>` (Ergebnistabelle je Runde einer Rennliga, #1950; Reiter je Lauf als `?lauf=…`)
- Login-, Registrierungs- und Passwort-Routen
- `/newsletter/abbestellen?token=…` (Abmeldelink aus dem Newsletter, #2119; `noindex, nofollow`, abgemeldet wird erst per Knopf - `POST /api/settings/newsletter/unsubscribe`, auch als One-Click aus `List-Unsubscribe`)
- Fehleransichten `/403`, `/500` und der SPA-404-Fallback; sie setzen `noindex, nofollow`
- `/verein/jahr/<jahr>` (#1959): Rückblick „Das Vereinsjahr“ mit den Zahlen des Jahres, nur Summen, `noindex, follow`; liest `GET /api/vereinsjahr/<jahr>` und erscheint nur, wenn die Verwaltung das Jahr freigegeben hat (sonst 404 und „Kein Rückblick für dieses Jahr“)
- `/konto-loeschen` (#3110): wie man das Konto in der App und auf der Website löscht und was danach bleibt; ohne Anmeldung und ohne Abruf vom Server, `noindex, follow`. Lösch-Adresse für die Store-Einträge (Google Play → Datensicherheit)
- `/status` (#1657): Statusseite mit zwei Zuständen („Alles läuft“, „Störung, wir sind dran“), `noindex, follow`; liest `GET /api/ops/status` (nur `state` und `checked_at`, `no-store`). Verlinkt in der Fußzeile und auf den Fehlerseiten. Website und App melden Fehler an `POST /api/ops/client-errors` (ohne Anmeldung, höchstens 16 KB, 20 je Adresse und Minute; ist der Sammler unter Betrieb → Alarme aus - ab Werk -, antwortet er 204 und speichert nichts; sonst werden nur Fehlerart, Code-Stellen, Seite als Vorlage und Version gespeichert, mit einer Obergrenze neuer Gruppen je Tag)

## Private und betriebliche Routen

Webhooks von Printful (#1720): `POST /api/shop/printful/webhook` ist ohne Anmeldung erreichbar, weil Printful selbst
aufruft. Schutz: HMAC-Signatur (`x-pf-webhook-signature`) mit dem verschlüsselt gespeicherten Geheimnis – ohne
Geheimnis 503, ohne gültige Signatur 401, höchstens 64 KB (nginx und Dienst), 120 Zustellungen je Adresse und Minute.
Die Antwort nennt weder Bestellung noch Stand; Logs nennen nur Typ und Kennung, nie den Rumpf oder eine Anschrift.
`/api/` ist für Crawler gesperrt; nicht in der Sitemap.


`robots.txt` sperrt `/admin/`, `/dashboard`, `/einstellungen`, `/mein-bereich`, `/profile`, `/privacy-account`, `/members/area`, die weiteren Mitglieder-Routen, `/my/`, `/setup`, `/display/` und `/api/`. Die Autorisierung bleibt die Sicherheitsgrenze; Robots-Regeln sind nur Hinweise fuer Crawler.

Einstellungen (#2753, vorher „Mein Bereich“ #2059): `/einstellungen` und seine Gruppen `/einstellungen/<gruppe>` (profil, mitgliedschaft, rechnungen, verein mit `verein/<seite>`, benachrichtigungen, konto, datenschutz) verlangen eine Anmeldung, `verein` die Mitgliedschaft; keine neue API. Die alten Adressen leiten in der SPA weiter (`frontend/src/lib/meinBereichAlt.js`, `legacyTarget`), mit Suche und Anker: `/mein-bereich/…` (Mails, Meldungen, Hilfe und App nennen sie noch), `/profile?tab=…`, `/members/area|membership|meetings|helfen|documents|news|benefits`, `/mitgliederbereich`, `/member-area`, `/account/invoices|documents`, `/my/prizes|penalties`, `/privacy-account`. nginx leitet `/mitgliederbereich` und `/member-area` wie bisher auf `/members/area`; von dort geht es in der SPA weiter. `/u/<name>` bleibt das öffentliche Profil, `/members/<slug>` das Vereinsprofil.

Dienstplan für Helfer (#2635): `/events/<slug>/dienst` („Mein Dienst“ am Event) verlangt eine Anmeldung und setzt `noindex, nofollow`; `GET /api/events/<id>/dienst` antwortet nur Eingeteilten eines veröffentlichten Plans (alle anderen und Gäste: 404, auch bei vereinsinternen Events und Unter-Events, ohne die Event-Seite freizugeben). Die Verwaltung `/admin/dienstplaene` und `/admin/events/<id>/dienstplan` liest `GET /api/admin/duty-rosters` und `/api/admin/events/<id>/duty…` (Turnierleitung oder Vereinsverwaltung, robots gesperrt). Keine Route liefert das Telefon einer Ansprechperson außerhalb ihres Bereichs; nichts davon steht in der Sitemap. Glocke, Push und Mail nennen `/dienst/<slug>`: die SPA leitet auf `/events/<slug>/dienst` weiter, die App öffnet dafür bis zu ihrer eigenen Ansicht (Stufe 3) die Glocke statt der Event-Seite (`/events/` ist ein App Link).

Dienstplan, Stufe 2 (#2635): `POST /api/events/<id>/dienst/wuensche`, `…/wuensche/<id>/zurueckziehen` und `…/wuensche/<id>/antwort` verlangen eine Anmeldung und gelten nur für eigene veröffentlichte Blöcke bzw. die eigene Tausch-Anfrage (sonst 404). `GET /api/calendar/duty/<block>.ics` liefert nur den eigenen veröffentlichten Dienst (privat, kein Zwischenspeicher, ohne fremde Namen und Telefon); dieselben Dienste stehen im persönlichen Kalender-Abo, nie bei „Nur intern“ oder abgesagt. Die Druckansicht `/print/events/<slug>?teile=dienstplan` (robots gesperrt wie jede Druckansicht) liest `GET /api/admin/events/<id>/duty/print` – Turnierleitung oder Vereinsverwaltung; das Telefon nur mit `phone=true`. Vorlagen: `/api/admin/duty-templates` (ebenso). `GET /api/users/me/duty-rosters` liefert angemeldet nur die eigenen Dienstpläne (dieselben Zeilen wie `rosters` in `/api/users/me/duty`) – für die App. Nichts davon steht in der Sitemap.

Dienstplan, TV „Wer ist gerade wo“ (#2635, Stufe 4): `/display/event/<id>/dienst?key=…` (robots gesperrt wie jede `/display/`-Seite) liest `GET /api/events/<id>/display/dienst?key=…`. Nur mit dem Anzeige-Schlüssel des Events (sonst 403 wie bei Hallen- und Aufruf-Tafel, nie für Entwürfe und vereinsinterne Events, eine Woche nach dem Event abgelaufen) und dem Schalter am Dienstplan (`PUT /api/admin/events/<id>/duty/tv`, Turnierleitung oder Vereinsverwaltung mit Zwei-Faktor; aus oder nicht veröffentlicht: 404 mit einem Satz). Die Antwort nennt je Bereich nur Namen, Uhrzeit, Ort und Ansprechperson des veröffentlichten Stands – keine Kennungen, kein Telefon, keine Aufgaben, kein Geleistet-Stand; gedrosselt je Adresse und je Schlüssel. Nichts davon steht in der Sitemap.

Dienstplan, Schichten (#2718): `/events/<slug>/dienst/wuensche` (Schicht-Wünsche) verlangt eine Anmeldung und setzt `noindex, nofollow`; `GET` und `PUT /api/events/<id>/dienst/schicht-wuensche` antworten nur Personen, die die Leitung gefragt hat (alle anderen und Gäste: 404), `PUT` nur vor der Frist und gedrosselt. Glocke, Push und Mail nennen `/dienst/<slug>/wuensche`, die SPA leitet auf `/events/<slug>/dienst/wuensche` weiter (die App öffnet bis zu ihrer eigenen Ansicht „Mein Dienst“). Die Verwaltung liest und schreibt `/api/admin/events/<id>/duty/shift-defs`, `…/duty/shifts/bulk`, `…/duty/shift-wishes` (abfragen, gedrosselt), `…/duty/shift-wishes/close`, `GET …/duty/wish-sources` und `/api/admin/duty-shift-sets` – Turnierleitung oder Vereinsverwaltung mit Zwei-Faktor. `GET /api/users/me/duty` und `/api/users/me/duty-rosters` nennen unter `shift_wishes` nur die eigenen laufenden Abfragen. Die Druckansicht `?teile=dienstplan&dienst=schicht` liest denselben Druck-Endpunkt. Nichts davon steht in der Sitemap.
Stufe 4 (#2635): `POST /api/admin/events/<id>/duty/done` erfasst begonnene Dienste als geleistet oder nicht erschienen – nur
Turnierleitung oder Vereinsverwaltung mit Zwei-Faktor, ohne Nachricht; neue Seite gibt es keine (Reiter am Plan).
Stufe 4, Teil 3: `/events/<slug>/dienst/geleistet` verlangt eine Anmeldung und setzt `noindex, nofollow`; `GET` und `POST
/api/events/<id>/dienst/geleistet` antworten nur der Ansprechperson eines Bereichs bei veröffentlichtem Plan (alle anderen und
Gäste: 404), `POST` gedrosselt und nie für die eigenen Dienste. Nicht in der Sitemap.

Vereinsshop, Kasse (#1714): `/shop/kasse` und `/shop/bestellung/<id>` verlangen eine Anmeldung; ob der Shop sichtbar ist, entscheidet der Server je Stufe. `GET`/`PUT /api/shop/cart`, `GET /api/shop/checkout`, `POST /api/shop/checkout/quote`, `POST /api/shop/checkout/orders` und `GET /api/shop/orders/mine/<id>` antworten ohne Anmeldung mit 401, ohne Shop-Zugang mit 404 und nur zum eigenen Konto (fremde Bestellungen 404); Schreiben ist je Konto gedrosselt und auf 16 KB begrenzt. Anschriften stehen nur in der Bestellung, Bankdaten nur in der Antwort. Nichts davon steht in der Sitemap.

Vereinsshop, Shop-Seiten (#1712): `/shop` (Liste) und `/shop/<slug>` (Produkt) sind ohne Anmeldung erreichbar und setzen `noindex, follow`; was die Seite zeigt, entscheidet der Server. `GET /api/shop/products` und `GET /api/shop/products/<slug>` hängen am Shop-Zugang je Stufe (ohne Zugang 404, bei „Öffentlich“ auch für Gäste), liefern nur veröffentlichte Produkte, die die Person sehen darf (Gäste und Konten ohne Mitgliedschaft nur „öffentlich“, Mitglieder dazu „nur Mitglieder“, „nur intern“ nie – sonst 404), und den Preis des Servers (Mitgliederpreis gekennzeichnet) – nie Einkauf, Aufschlag oder Printful-Kennungen. Gedrosselt je Adresse. Produktbilder (#1710) kommen über `GET /api/shop/products/<slug>/images/<id>/<breite>.webp` mit denselben Regeln: nur freigegebene Bilder eines Produkts, das die Person sehen darf, sonst 404; ausgeliefert wird nur das neu kodierte WebP mit `nosniff`, je Adresse gedrosselt. Die Slugs `kasse` und `bestellung` sind für die Kassen-Seiten reserviert (`shop_catalog.RESERVED_SLUGS`). Nichts davon steht in der Sitemap. Seit dem Rest von #1712 liefert die Produktseite die Größentabelle (cm) und für Mitglieder den eigenen Gamertag aus dem Vereinsprofil; `POST /api/shop/products/<slug>/preview` (Anmeldung und Shop-Zugang, nur Mitglieder, je Konto gedrosselt) rendert das Druckbild mit dem eigenen Gamertag als PNG (`no-store`, nichts wird abgelegt; der Name steht im Rumpf, nie in der Adresse). `GET /api/nav` nennt den Eintrag „Shop“ nur, wenn der Shop für die Person sichtbar ist.

## Permanente Weiterleitungen

| Alter oder doppelter Pfad | Kanonisches Ziel |
| --- | --- |
| `/der-verein`, `/ueber-uns` | `/about` |
| `/values` (früher „Werte & Ziele“, seit #1253 ein Abschnitt von „Über uns“) | `/about#werte` |
| `/datenschutzerklaerung`, `/datenschutz` | `/privacy` |
| `/impressum` | `/imprint` |
| `/nutzungsbedingungen` | `/terms` |
| `/kontakt` | `/contact` |
| `/sponsoren` | `/sponsors` |
| `/partner` | `/partners` |
| `/mitglieder` | `/members` |
| `/mitglied-werden`, `/mitgliedschaft` | `/membership/join` |
| `/turniere` | `/tournaments` |
| `/gallerie`, `/galerie-2`, `/gallery` und deren Album-Pfade | `/galerie` und der passende Album-Pfad |
| `/server` | `/servers` |
| `/spielerprofil/<username>`, `/players/<username>` | `/u/<username>` |
| `/lan-party-2024` | `/events` |
| `/f1` und `/f1/<slug>` | `/fastlap` und `/fastlap/<slug>` |
| `/hilfe` und `/hilfe/<thema>` (Hilfe #2295, seit #2448 FAQ; `?q=` und der Anker bleiben) | `/faq` und `/faq/<thema>` |
| `www.lionsquad.at/<path>` | `lionsquad.at/<path>` |

Die SPA besitzt passende clientseitige Fallbacks fuer Aliase, die in der lokalen Entwicklung ohne Nginx geoeffnet werden.

## Entfernte Inhalte

WordPress-/Demo-Familien unter `/elements`, `/product`, `/portfolio`, `/tag`, `/category` und `/author` liefern `410 Gone` mit `X-Robots-Tag: noindex, nofollow`. Sie duerfen nie auf die SPA-Shell zurueckfallen.

## Automatische und manuelle Pruefung

Die CI startet das produktive Nginx-Image und fuehrt `scripts/check-public-routes.sh` aus. Geprueft werden repraesentative kanonische `200`, alte `301`, entfernte `410`, der kanonische Host und der Crawler-Header. Backend-Tests stellen zusaetzlich sicher, dass die Sitemap kanonische Pfade enthaelt und bekannte Aliase ausschliesst.

Nach dem Deployment werden die oeffentliche Proxy-Grenze und Suchmaschinen wie in `docs/BETRIEB.md` beschrieben geprueft. Aktionen in Google Search Console und Bing Webmaster Tools bleiben bewusst manuell, weil die Repository-CI keinen Zugriff auf diese Konten hat.
