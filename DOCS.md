# Dokumentation

Einstieg: [README](README.md). Offene Arbeit steht in den GitHub-Meilensteinen und -Issues.
Die folgenden Unterseiten haben jeweils einen eigenen Zweck.

## Handbuch für Betreiber

Was die Funktionen können und was ihr dafür einrichtet – zum Durchlesen, ohne Programmierkenntnisse:
[Handbuch](docs/handbuch/README.md), zuerst das Kapitel [Discord](docs/handbuch/discord.md).

## Installation und Betrieb

| Anleitung | Zweck |
| --- | --- |
| [INSTALL](INSTALL.md) | Erstinstallation und Bootstrap |
| [UPDATE](UPDATE.md) | Update, MongoDB-Abbruch, Login-Wiederherstellung und Cache |
| [CONFIGURATION](CONFIGURATION.md) | Eigene Anbieter, Mail, Google, Passkeys und Vereinsdaten |
| [BETRIEB](docs/BETRIEB.md) | Logs, Alarme, Live-Updates, Uploads, Suchmaschinen, Überwachung, Störfälle |
| [UPTIME_KUMA](docs/UPTIME_KUMA.md) | Erreichbarkeits-Wächter von außen: Prüfpunkte, Meldeweg, lokaler Test |
| [BACKUP_RESTORE](BACKUP_RESTORE.md) | Sicherungen und Wiederherstellung |

## Themen

| Thema | Zweck |
| --- | --- |
| [Discord](docs/DISCORD.md) | Bot, Befehle, Kanäle, Rollen, Anmeldung im Discord |
| [Dolibarr](docs/DOLIBARR.md) | Anbindung der Vereinsverwaltung: Mitglieder, Beiträge, Vorstand, Versammlungen |
| [Abrechnung](docs/ABRECHNUNG.md) | Kosten, Startgelder, Rechnungen, Freigaben |
| [Vereinsshop](docs/SHOP.md) | Technik des Shops: Datenmodell, Statusmaschine, Printful-Adapter, Webhooks, Steuerregeln, Bedrohungsmodell |
| [Shop für den Vorstand](docs/handbuch/shop.md) | Handbuch: einrichten, Produkt anlegen, Bestellungen, Storno, Kosten, Testbestellung |
| [Liga](docs/LIGA.md) | Stufe 1 der CoD-Liga: Datenmodell, Rechte, Abläufe, Nebenwirkungen, Dateigrenzen |
| [Rollen](docs/ROLLEN.md) | Rollen, Bereiche und wer was darf |
| [Moderation](docs/MODERATION.md) | Meldungen, Wortfilter, Bildprüfung, Sperren |
| [Jahreszeiten](docs/SEASONS.md) | Saison-Deko und Aktionen in Web und App |
| [Löwen-Rang](docs/LOEWEN_RANG.md) | 12 Ränge, Namen, Profilrahmen und ihre Grafiken |
| [Google Play](docs/PLAY_STORE.md) | App-Eintrag, Tests, Veröffentlichung |

## Qualität und Abnahme

| Nachweis | Zweck |
| --- | --- |
| [SECURITY](SECURITY.md) | Sicherheitsmodell und Meldung von Schwachstellen |
| [DATA_PROTECTION](DATA_PROTECTION.md) | Daten, Löschung und Betreiberpflichten |
| [PUBLIC_ROUTE_INVENTORY](PUBLIC_ROUTE_INVENTORY.md) | Öffentliche Seiten und Routen |
| [Frontend](frontend/README.md) | Lokale Entwicklung und Build |
| [Abnahme lokal](docs/entwicklung/abnahme-lokal.md) | Echter Server in Docker mit Testdaten, Browser-Abnahme ohne Nachstellen |
| [Teststrategie](docs/entwicklung/teststrategie.md) | Testebenen für Website und App, Lücken, iOS-Entscheidung |
| [Shop-Tests](docs/entwicklung/shop-tests.md) | Shop ohne Produktionskosten: Fake und Vertrag, Entwürfe bei Printful, eine echte Testbestellung |
| [Geräte-Prüfliste](docs/entwicklung/geraete-pruefliste.md) | Was nur ein echtes Android-Handy oder iPhone zeigt |
| [Screenmatrix der App](docs/entwicklung/app-screenmatrix.md) | Alle App-Screens mit Varianten, Rundgang je Geräteprofil (Größe, Schrift, quer, Kerbe), Ergebnisse (#1021) |
| [Probelauf](docs/entwicklung/probelauf.md) | Drehbuch für die Generalprobe eines Event-Abends auf dem Abnahme-Stand |
| [PDF-Stil](docs/entwicklung/pdf-stil.md) | Ein Schema für alle PDFs der Website und die Premium-Urkunde, mit Musterseiten (#3089) |
| [Druck-Stil](docs/entwicklung/druck-stil.md) | Flyer und Plakat für die Druckerei in der Ordnung der Schilder, mit Mustern (#2781) |
| [Mediadaten-Blatt](docs/entwicklung/mediadaten.md) | Vereinszahlen für Sponsoren-Gespräche als Seite und PDF, nur Auskunft, mit Musterseiten (#1956) |
| [Handbuch Verwaltung 3.13](docs/handbuch/admin.md) | Vereinsjahr: Rückblick für die Generalversammlung als PDF, Beamer-Ansicht und öffentliche Seite (#1959) |
| [Markenlinie](docs/entwicklung/markenlinie.md) | Bestandsaufnahme Schrift, Grund und Gold, Entscheidungen des Betreibers, offene Freigaben (#2784) |
| [Bildvergleich](docs/entwicklung/bildvergleich.md) | Bilder der Hauptseiten in jedem PR mit main vergleichen, lokal nachstellen, Seiten ergänzen |
| [PDF-Basis](docs/entwicklung/pdf-basis.md) | Technik hinter dem einheitlichen PDF-Stil: Bestandsaufnahme, Werte ändern, Vorschau, Wächter |
| [Discord-Willkommensbild](docs/entwicklung/discord-willkommensbild.md) | Festes Banner für die Begrüßungskarte des Bots, Quelle, Einbinden (#2253) |
| [Zeitreise-Probe](docs/entwicklung/zeitreise.md) | Tests mit verstellter Uhr: Regel für Termine in Testdaten, wöchentliche Frühwarnung, lokal auf Knopfdruck |
| [Mehrere Worker](docs/entwicklung/mehrere-worker.md) | Was von einem einzigen Backend-Prozess ausgeht: Inventar, Leader-Sperre, offene Punkte (#1803) |
| [GitHub-Automatik](docs/entwicklung/github.md) | Workflows, PR-Titel, Website-Releases, README-Bilder, Vorlagen und Einstellungen |
| [Serien: Ergebnisse eintragen](docs/entwicklung/serien-ergebnisse.md) | API zum Eintragen: Vorschau, Übernehmen mit Version, Entwurf daneben, Freigabe |
| [Turniere: Map-Voting und Veto](docs/entwicklung/turnier-map-voting.md) | Regeln ohne Datenbank für Voting und Veto im Turnier, Vorlage je Phase, Gleichstand, verdeckte Abstimmung (#2285, Teil 1) |
| [CHANGELOG](CHANGELOG.md) | Versionen der Website |
| [PERFORMANCE_BUDGETS](frontend/PERFORMANCE_BUDGETS.md) | Frontend-Leistungsziele |

Prüfungen: [CI](https://github.com/Tabsi1998/THE-LION_SQUAD-eSPORT-Webseite/actions/workflows/ci.yml),
[CodeQL](https://github.com/Tabsi1998/THE-LION_SQUAD-eSPORT-Webseite/actions/workflows/codeql.yml),
[alle Workflows](https://github.com/Tabsi1998/THE-LION_SQUAD-eSPORT-Webseite/actions).
Lokale Markdown-Linkziele werden mit `python scripts/check-doc-links.py` geprüft; dasselbe Skript hält
die Obergrenze von `CLAUDE.md` (60 KB). Externe Links prüft der Workflow
[Externe Links](.github/workflows/links.yml) einmal die Woche.
Das ersetzt nicht die fachliche Abnahme.

## Arbeit mit Claude Code

| Datei | Zweck |
| --- | --- |
| [CLAUDE](CLAUDE.md) | Kurzanleitung für Mitwirkende: Aufbau, Code-Regeln, Prüfen, Pull Requests – wird bei jedem Sitzungsstart geladen und bleibt deshalb kurz |

Stand, Verlauf, Stolpersteine und Pläne stehen seit 9.10.2026 nicht mehr im Repository, sondern in den
privaten Projektnotizen des Betreibers; frühere Fassungen bleiben im Git-Verlauf.

## App (LionsAPP)

[App-Anleitung](mobile/README.md) ·
[Changelog](mobile/CHANGELOG.md) · [Releases](mobile/RELEASES.md) ·
[Geräteabnahme](mobile/RELEASE_SMOKE_TEST.md) · [Google Play](docs/PLAY_STORE.md).

