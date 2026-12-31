# Datenschutz und Datenlebenszyklus

## Technische Umsetzung

- Neue Profile sind standardmäßig privat.
- Registrierungen benötigen Datenschutz- und Nutzungszustimmung sowie E-Mail-Verifikation.
- Jede Zustimmung wird mit Benutzer, Version, Zeitpunkt, Clienttyp und technischen Auditdaten
  nachvollziehbar protokolliert.
- Nutzer können ihren erweiterten Datenexport anfordern, Sessions verwalten, Newsletter widerrufen,
  andere Nutzer blockieren und Inhalte melden.
- „Löschen“ anonymisiert personenbezogene Daten; historische Turnierergebnisse bleiben ohne
  identifizierende Profildaten erhalten.
- Integrationsgeheimnisse werden mit `SETTINGS_ENCRYPTION_KEY` verschlüsselt; Passwörter werden
  ausschließlich gehasht gespeichert.
- Öffentliche Benutzerobjekte enthalten weder Passwort-/MFA-Daten noch stabile Google-Konto-IDs.
- Statistik der Verwaltung (#3090, `backend/services/club_stats.py`): nur Summen – Mitglieder, Konten, Turniere,
  Anmeldungen, App-Geräte, Sponsoren-Anzeigen und -Klicks. Keine Namen, keine Kennungen, keine IP-Adressen. Von Uptime
  Kuma und der Google Search Console holt der Server nur zusammengefasste Zahlen (Verfügbarkeit je Dienst; Klicks,
  Impressionen und die häufigsten Suchbegriffe, die Google selbst anonymisiert). An diese Dienste geht nichts über
  Besucher oder Mitglieder; zu sehen ist die Seite nur mit Vereins- oder System-Recht.
- Mitgliedskarte in Google Wallet (#2692, `backend/services/google_wallet.py`): nur wenn der Betreiber es einrichtet und das
  Mitglied selbst „Zu Google Wallet hinzufügen“ tippt. Dann gehen Vereinsname, angezeigter Name, Mitgliedsnummer,
  Mitgliedsart und „Gültig bis“ an Google – kein Foto, keine E-Mail, kein Prüfcode. Nach Austritt, Sperre oder
  Kontolöschung setzt der nächtliche Abgleich den Pass bei Google auf inaktiv; der Verweis `google_wallet_passes` wird
  dann gelöscht. Google ist dafür Empfänger (Drittland möglich); die Datenschutzerklärung nennt es im Abschnitt
  „Mitgliedskarte in Google Wallet“ und unter den Empfängern, sobald Google Wallet eingerichtet ist (`privacy_facts.google_wallet`).
- Neue Turniere (#3298, `backend/services/tournament_openings.py`): Die Spiele, die jemand unter „Benachrichtige mich bei
  neuen Turnieren für …“ wählt, stehen am Konto (`users.followed_game_ids`, nur Kennungen aus dem Spielekatalog). Zweck ist
  allein der Hinweis „Anmeldung offen“ für diese Spiele; sie sind nicht öffentlich und stehen nicht im Profil anderer. Die
  Wahl ist die Zustimmung und lässt sich jederzeit leeren. Die Auskunft liefert sie mit dem Konto, die Kontolöschung leert
  sie mit den übrigen Profilfeldern.
- Freunde beim Event, Turnier und Fast Lap (#1188): Wo jemand angemeldet ist (Event, Turniere, Fast Laps mit gültiger
  Zeit), sehen nur bestätigte Freunde – nie Fremde oder Gäste, nicht bei Blockierung, nicht bei gesperrten oder gelöschten
  Konten. Bei Teams zählt nur die gespeicherte Aufstellung bzw. wer vor dem Turnier beigetreten ist. Die Person schaltet
  es unter Privatsphäre selbst ab („Freunde sehen, wo ich angemeldet bin“); mit Geburtsdatum unter 14 Jahren ist es von
  Anfang an aus. Nach der ersten Anmeldung kommt einmal ein Hinweis mit „Ausschalten“. Die Antworten tragen
  `Cache-Control: private, no-store`, die App speichert sie nicht zwischen (`backend/services/event_friends.py`).
- Profilbilder und Personenangaben in Listen mit anderen Personen (#2676, #2697, #2700; `backend/services/profile_avatars.py`): Der
  Benutzername (Gamertag) ist immer sichtbar – bei Turnieren, Teams, Chats, Bestenlisten und der Jahreswertung, auch bei
  privatem Profil (Entscheidung 01.12.2026). Bei einem Profil, das nicht auf öffentlichen Listen stehen darf (öffentlich,
  nicht gesperrt, nicht abgeschaltet, nicht gelöscht), bleiben für andere verborgen: Profilbild, Anzeigename (kann ein
  echter Name sein), der Link aufs Profil und die Kontokennung. Gesperrte, abgeschaltete und gelöschte Konten stehen als
  „Spieler“ da. Damit der Benutzername nie ungewollt der Klarname ist, wählt ihn jede Person selbst
  (`backend/services/usernames.py`, Merker `username_chosen`): Neue Google-Konten bekommen einen neutralen Vorschlag
  („Loewe1234“, nie aus dem Namen bei Google) und wählen oder bestätigen ihn beim ersten Anmelden. Ältere Google-Konten,
  deren Name bei der Anlage aus dem Namen bei Google gebildet wurde, erkennt der Server ohne Migration (Anmeldeweg Google,
  nach einem später gesetzten Passwort über die Einwilligung aus der Google-Anlage); solange sie ihren Namen nicht gewählt
  oder bestätigt haben und das Profil privat ist, stehen sie öffentlich als „Spieler“ da und sehen in Mein Bereich einmal
  „Benutzername wählen?“. Der Name einer Anmeldung (Turnier-Einzelanmeldung über Website, App, Event „Mitspielen“ und Discord,
  Event-Anmeldung, Solo-Liga) ist von sich aus der Benutzername, nie der Anzeigename; wer selbst einen anderen Namen
  einträgt (die Leitung beim Eintragen, die Person als Spielnamen), macht diesen öffentlich. Bestehende Anmeldungen behalten
  ihren Namen. Das eigene Profilbild sieht jede Person immer, fremde nur bei gelistetem Profil – bei Events, Turnieren
  (Anmeldungen, Baum, Turnier-Chat) und auf der Spielseite, auch für die Leitung. Die öffentliche Teamseite zeigt
  Außenstehenden Mitglieder ohne solches Profil mit Rolle und Benutzername, ohne Bild, Anzeigename, Profil-Link und
  Kontokennung, statt der Kennung mit einer Ersatzkennung je Team. Im Matchchat bekommen Zuschauer (wer weder spielt noch
  das Spiel leitet) nach derselben Regel den Namen des Autors bei gelistetem Profil (dann mit Bild), den Namen der
  Einzelanmeldung, wenn er ohnehin in der Teilnehmerliste steht, sonst den Benutzernamen – jeweils ohne Bild. Statt der Kontokennung bekommen
  Zuschauer eine Ersatzkennung je Spiel: HMAC mit einem aus `JWT_SECRET` abgeleiteten Schlüssel, ohne ihn keinem Konto
  zuzuordnen und zwischen Spielen verschieden. Eigene Nachrichten tragen die echte Kennung. Im Turnier-Chat sehen alle, die
  das Turnier nicht leiten, Autoren ohne gelistetes Profil mit dem Benutzernamen, ohne Anzeigename und Bild und mit einer
  Ersatzkennung je Turnier; ebenso in der Liste der Chats und in den Benachrichtigungen „Neue Turniernachricht“ und
  „Erwähnung“. Eine Meldung aus der App mit der Ersatzkennung findet über die gemeldete Nachricht die Person. Bei Fast Lap gilt dieselbe
  Regel für Bestenliste, Vereins-Referenz, Gesamtwertung, die Liste „Am Start / Als Nächstes“, die öffentlichen
  Ergebnis-PDFs (`backend/routes/f1_routes.py`, `_shown_driver`), das Widget für fremde Seiten
  (`backend/routes/widget_routes.py`, nur Namen), das Fast-Lap-Podest im Event-Rückblick und im Entwurf der
  Rückblick-News (`backend/services/event_recap.py`; der Entwurf immer in der Fassung für Fremde) und die öffentliche
  Discord-Meldung „Neue Bestzeit“ (nur der Name, nie eine Discord-Kennung oder Erwähnung): Wer die Fast Lap nicht
  leitet, sieht Fahrer ohne gelistetes Profil mit dem Benutzernamen, ohne Bild, Anzeigename, Profil-Link und
  Kontokennung, statt der Kennung mit einer Ersatzkennung je Challenge. Die eigene Zeile trägt die echte Kennung. Gäste ohne Konto stehen mit dem eingetragenen Namen wie bisher. Die
  Leitung (Turnierleitung mit Zwei-Faktor, Helfer mit Zeit-Recht) sieht Namen und Kennungen wie bisher, fremde
  Profilbilder (auch in ihrer Zeitenliste) aber nur bei gelistetem Profil. Das TV und die Ergebnis-PDFs (Bestenliste,
  Gesamtwertung) sind immer die Fassung für Fremde, auch für die Leitung – sie stehen vor Publikum oder werden
  weitergegeben. Echte Namen gibt es nur im CSV-Export und auf Urkunden; „Meine Urkunden“ rechnet intern mit echten
  Kennungen. Die Jahreswertung (`/api/seasons/<slug>/standings`, Startseite, App-Startseite, Discord-Rangliste;
  `backend/services/season_service.py`, `shown_standings`) folgt derselben Regel: ohne gelistetes Profil der Benutzername,
  kein Bild, kein Anzeigename, kein Profil-Link, statt der Kontokennung eine Ersatzkennung je Saison; die eigene Zeile
  echt, die Turnierleitung mit Zwei-Faktor mit Namen und Kennungen (Bilder nur gelistet), Discord immer in der Fassung für
  Fremde. Kontoart, Mitgliedsstatus und Anlagedatum der Konten stehen in keiner öffentlichen Antwort mehr. Der
  Zwischenspeicher der App-Startseite gilt für alle und hält nur die ungefilterte Fassung; gefiltert wird je Anfrage.
- Personensuche (#2700; `backend/services/person_search.py`): Beim Suchen nach jemandem zum Schreiben, zum Einladen ins
  Team oder zum Erwähnen im Turnier-Chat findet man private Profile nur mit dem exakten Benutzernamen (ohne Groß- und
  Kleinschreibung) und sieht dann nur ihn – ohne Anzeigename, Profilbild und Vereinsstatus. Die Kontokennung steht in der
  Antwort, weil Schreiben und Einladen sie brauchen; wer den exakten Benutzernamen kennt, erfährt dadurch nichts Neues.
  Öffentliche Profile und Kontakte erscheinen wie bisher. Kontakt ist, wer einem selbst schon geschrieben hat, mit wem eine
  Freundschaft angenommen ist und wer einem eine Freundschaft angeboten hat. Wer einer privaten Person schreibt oder ihr
  eine Freundschaft anbietet, sieht von ihr nur den Benutzernamen – in Chatliste und Chat, Freundesliste, Blockliste und
  den offenen Team-Einladungen –, bis sie antwortet bzw. annimmt. Ältere
  Google-Konten, deren Name noch aus dem Klarnamen der Anlage stammt, findet niemand über den exakten Namen, bis sie ihn
  gewählt oder bestätigt haben. Höchstens 30 Suchen je Minute und Konto beim Schreiben und Einladen; Erwähnungen und
  die Turnierleitung haben eine höhere Grenze (120). Ist sie erreicht, sagt die Seite, wie lange es dauert.
- Benutzername ändern (#2700; `backend/routes/username_routes.py`, `backend/services/usernames.py`): höchstens alle 30
  Tage; nur die Schreibweise zu ändern zählt nicht dafür. Der frühere Name steht 90 Tage am Konto (`username_history`: Name, geändert am, gesperrt bis) – so lange führt der
  alte Profil-Link eines öffentlichen Profils weiter und niemand sonst bekommt den Namen. Danach nimmt der tägliche Job
  `ops_retention` den Eintrag heraus. Das Protokoll trägt nur die Kennung, keinen Namen. Die Liste steht in der
  Datenauskunft und verschwindet mit der Löschung des Kontos; danach sind der Name und die abgelegten Namen sofort frei
  (auch der Schlüssel `username_lower` geht). Alte Turnier- und Event-Anmeldungen behalten den Namen von damals.
- Vor-Ort-Zugang zu Turnieren (#1592): Der QR-Code auf TV und Aushang trägt einen Code hinter dem `#` – er erreicht
  keinen Server-Log, keinen Referrer und keine Statistik; die Seite entfernt ihn sofort aus der Adresse. Gespeichert wird
  nur ein Prüfwert in `tournament_onsite_access` (mit der Kennung der Leitung, die ihn zuletzt erneuert hat). Eingelöst
  setzt der Server ein technisch notwendiges, HttpOnly-Cookie `tls_onsite` nur unter `/api`: Turnier-Kennung, Ablauf und
  Signatur, ohne Angaben zur Person, höchstens 12 Stunden und nie über das Turnierende hinaus. Eine Anmeldung darüber
  trägt `registered_via: "onsite"`.
- Interne Notiz an einer Event-Anmeldung (#2127): Die Turnierleitung schreibt sie auf der Seite „Anmeldungen & Einlass“.
  Sie steht nicht in der Anmeldung der Person und nicht bei anderen Bereichen, ist aber ein Personendatum: Die Datenauskunft
  (Art. 15 DSGVO, Schlüssel `event_registrations`) liefert sie mit; die Kontolöschung leert sie. Im Adminprotokoll steht nur
  „geändert“, nicht der Text.
- Person an der Tür (#2127): Die Turnierleitung trägt Personen ohne Konto mit Namen ein. Der Name steht nur bei der Leitung
  und in ihrer Druckliste, nicht öffentlich und nicht im Adminprotokoll (dort nur die Kennung). Ohne Konto gibt es keine
  Auskunft und Löschung über die Website: Das läuft über die Turnierleitung, die den Eintrag berichtigen oder löschen kann.
  Nach der Frist des Adminprotokolls bleibt nur die Zählung; Name und Notizen werden gelöscht (Job `ops_retention`).
- Partner-Plattform einer Turnierserie (#1964): Der Vorstand holt öffentliche Turniertage von der Plattform eines
  Partners (feste Adressliste, mit dem Partner abgesprochen, nur lesend). Übernommen werden nur Name wie beim
  Veranstalter (Riot-ID `Name#TAG`, Gäste ohne Tag), Platz, Punkte je Runde, Lobby, Partner im Double Up und
  „Ausgestiegen“ – als Entwurf, nie direkt veröffentlicht. Riot-Kennungen (PUUID), Avatare, Rang und Liga-Punkte und
  die Rohantwort werden nicht gespeichert; der Zwischenspeicher hält nur das eingedampfte Ergebnis zehn Minuten im
  Speicher des Servers. Neue Namen werden wie beim Eintragen offene Teilnehmer der Saison (`reference_participants`,
  Dialog „Unbekannte Namen“); Fremde bleiben extern. Protokoll: `reference_series.partner_source`,
  `reference_partner.import`, je Blatt `reference_result.save` bzw. `.pending_draft` mit `source: "partner"`.
- Vereinsnummer im Druck (#2150): Druckt ein Shop-Produkt die Vereinsnummer, nimmt die Bestellung die Wunschnummer
  (#2034) nur mit Einwilligung je Position (Haken im Checkout) – gespeichert mit Zeitpunkt und Textfassung
  (`shop_order_items.number_consent`). Die Nummer liest der Server aus dem eigenen Spiegel, nie aus der Anfrage und nie
  die Mitgliedsnummer; nur berechtigte Mitglieder mit vergebener Nummer. Sie geht als Teil der Druckdatei an Printful und
  ist auf dem Artikel sichtbar. Sehen können sie sonst nur das Mitglied (Auskunft) und die Finanzen (Bestellansicht); nie
  im Server- oder Adminprotokoll, in Ereignissen oder Mails. Die Nummerndatei (`shop_gamertag_files`, `kind: "number"`)
  und die Bestelldatei sind personenbezogen wie die Gamertag-Dateien.
- Mitgliederverwaltung Dolibarr (#1542): Die Anbindung liest nicht nur. Auf Auftrag der Person (meist mit bestätigter Zuordnung) schreibt
  die Website nach Dolibarr: Beitrittsantrag (Schalter), Einwilligungen, Änderungswünsche zu den
  eigenen Kontaktdaten, Austritt, das eigene Website-Profil, auf Wunsch geprüfte Plattform-Konten (Name und Kennung,
  nie Kennwörter oder Tokens), Zu- und Absagen, Anträge und Stimmen zur Versammlung, Helferdienste und die Wunschnummer.
  Ohne Zutun der Person schreibt sie Teilnahmen an Vereinsevents und Turnieren sowie geleistete Dienste aus dem Dienstplan
  mit Stunden (Schalter), den Einlass durch den
  Vorstand sowie Geschäftspartner und Rechnungen zu Anmeldungen mit Preis (Name, E-Mail, Vorgang). Welche Antwort
  jemand bei einer Abstimmung gibt, speichert die Website nicht. Die vollständige Liste mit Auslöser, führender Quelle
  und Fehlerverhalten steht in [docs/DOLIBARR.md](docs/DOLIBARR.md), Abschnitt „Datenfluss“.

## Konto löschen: was mit welchen Daten passiert

Ein Mitglied löscht sein Konto selbst (Website: Mein Bereich → Datenschutz → Konto löschen, App: Profil → Einstellungen); ein Superadmin
kann es für jemanden tun. Wer selbst löscht und noch Teamleitung, Co-Leitung oder Captain bzw. Vertreter eines Co-Teams ist,
gibt die Rolle vorher ab (`services/erasure_blockers.py`, #2113); die Seite nennt den Weg. Die Löschung durch den Verein
hält das nicht auf. Die vollständige Liste je Sammlung führt `backend/services/personal_data.py`: was beim Löschen
passiert, wo die Sammlung in der Auskunft steht und warum etwas bleibt. Der Wächter `test_personal_data_map_unit.py` sucht
alle Sammlungen im Code und verlangt jede dort – eine neue Sammlung ohne Entscheidung lässt die CI scheitern (#1029,
#1030). Umgesetzt in `backend/routes/dsgvo_routes.py` und `backend/services/account_erasure.py`, geprüft in
`test_account_erasure_flow.py`. Im Überblick:

| Was | Entscheidung |
| --- | --- |
| Name, E-Mail, Profilangaben, verknüpfte Konten, Sitzungen, Passkeys, Push-Geräte, angemeldete Browser für Browser-Benachrichtigungen, Freundschaften, Blockierungen | gelöscht oder überschrieben. Am Konto selbst geht jedes Feld des Profilformulars (Handles, Spiele, Plattformen, Eingabegeräte, Webseite, Sichtbarkeits- und Nachrichten-Stufen …); nur Anzeigename („Gelöschter User“) und abgeschaltete Einwilligungen und Schalter bleiben. Die Liste wird aus dem Profilformular abgeleitet, `test_anonymize_profile_fields_flow.py` prüft jedes Feld; früher gelöschte Konten räumt die Migration 15 nach (#2118) |
| Avatar, Banner und alles, was das Konto für sein Profil hochgeladen hat (samt kleinerer Fassungen und einer Kopie in der Quarantäne der Bildprüfung) | gelöscht – außer ein Bild wird vom Team oder Verein verwendet, etwa als Teamlogo. Ein Profil einer anderen Person hält es nicht fest, es verliert nur den Eintrag. Dateien eines anderen Kontos oder des Vereins bleiben, auch wenn sie im gelöschten Profil eingetragen waren (#1039). Lässt sich eine Datei nicht löschen (etwa gesperrt), steht sie als Eintrag mit Status in `pending_file_cleanups` (Datei, Kennung des gelöschten Kontos, Fehlerart ohne Pfad); der stündliche Job `erasure_file_cleanup` holt das mit wachsendem Abstand nach, nach acht Versuchen steht der Eintrag als aufgegeben unter Betrieb → Checks, bis ein Admin ihn erneut versucht. Der Eintrag geht, sobald die Datei weg ist (#1046) |
| Bilder in veröffentlichten Regelwerk-Fassungen | bleiben ohne Bezug zur Person erhalten |
| XP und Level, Erfolge, gesehene Zeremonien, Zählerstände und Signale der Erfolge, Sticker, Adventkalender, Ostereier, Verlosungen, Discord-Aktivität, Verlauf der Saisonränge | gelöscht. Ein Signal (`user_signals`) hält Person, Name, Anzahl, die Tage mit Anzahl (`days`) sowie den ersten und letzten Zeitpunkt (`first_at`, `last_at`; bei den meisten Signalen mit Uhrzeit). Seit #2691 kommen zwei Signale dazu, die nur Tage speichern – auch `first_at` und `last_at` ohne Uhrzeit: `calendar_used` (jeder Tag, an dem ein Kalender den persönlichen Abo-Link abgerufen hat – Kalender-Stammgast) und `year_review_opened` (Tage mit geöffnetem Jahresrückblick – Rückblick). Seit #3018 setzt der Server `loewen_sprung` für eine geprüfte Runde ab 500 Punkten im Mini-Spiel der 404-Seite (Verirrt, aber flink) – Punkte, Münzen und Spieldauer der Runde speichert er nicht. Keine IP-Adresse, kein Programm, keine Uhrzeit. Ein Abruf mit Uhrzeit steht nur am Kalender-Link selbst (`calendar_feed_tokens.last_used_at`, schon vor #2691, für „zuletzt abgerufen“ unter „Mein Kalender“; überschrieben bei jedem Abruf, mit dem Link gelöscht). Im Zählerstand (`user_achievement_stats.club`) steht seit #2691 die Zahl der freigegebenen Ehrungen und wann sie zuletzt gelesen wurde (`honours`, `honours_at`, Geehrt) – nie Art oder Titel. In der Auskunft unter `achievement_signals` bzw. `achievement_counters`. Seit #2740 steht an jeder neuen Vergabe (`user_achievements.context.reason`), wofür sie kam: Art (Zähler, Platzierung, Verwaltung, Vorfall), Zähler und Ziel, Zeitpunkt, wo bekannt Turnier, Liga-Staffel, Fast-Lap-Challenge, Saison oder Team mit Kennung und dem Namen zum Zeitpunkt der Vergabe, der Platz und bei Zeit-Erfolgen die Uhrzeit; von der Verwaltung nur eine Notiz, die für die Person gedacht ist. Den Satz daraus („Für 500 gespielte Matches – zuletzt beim Turnier …“) sieht nur die Person selbst (eigene Erfolge, Zeremonie) – nicht fremde Profile, Teilen-Seite oder Discord. Er geht mit der Vergabe; in der Auskunft unter `achievements` |
| Lesestände (Chats, Dokumente), Merker zu Jahresrückblick, Feedback und Stream-Ankündigungen | gelöscht |
| Selbst angelegter Eintrag im Mitgliederverzeichnis | gelöscht |
| Eintrag im Mitgliederverzeichnis aus der Mitgliederverwaltung oder von der Redaktion, Vorstandsposten | bleibt beim Verein, verliert nur die Verknüpfung zum Konto |
| Einlass bei der Generalversammlung (Anwesenheit am Eingang; seit #2691 mit dem Moment des Einlasses als Zeitstempel (`admitted_at`, bei einer Rücknahme geleert) und dem Merker, wer als Erste oder Erster eingelassen wurde, samt Einlass-Runde (`first`, `first_round`) – Erfolg „Erste/r im Saal“) | bleibt beim Verein, verliert nur die Verknüpfung zum Konto; wer als Vorstand selbst eingelassen hat, steht dort danach ohne Namen. In der Auskunft unter `meeting_admissions` |
| Mitgliedsanträge | Motivation und Angaben zur Person gelöscht, ein laufender Antrag gilt als zurückgezogen; der Datensatz in der Mitgliederverwaltung bleibt Sache des Vereins |
| Wunschnummer (#2034) samt Verlauf und Anträgen | gelöscht, die Nummer ist sofort wieder frei. In der Mitgliederverwaltung wird sie gleich mit gelöscht; ist die gerade nicht erreichbar, bleibt bis dahin nur die Mitglieds-ID ohne Konto, ohne Nummer und ohne Verlauf stehen |
| Shop-Bestellungen: Gamertag und gedruckte Vereinsnummer an der Position, Druckdateien mit Name bzw. Nummer (#1711, #2150) | Gamertag und Nummer an der Position entfernt; der Nachweis der Einwilligung (Zeitpunkt, Textfassung) bleibt ohne Nummer. Druckdateien: Adresse abgeschaltet und Datei gelöscht – braucht ein offener Printful-Auftrag sie noch, erst nach dessen Abschluss (Job `ops_retention`). Mit der Datei gehen alle Angaben, aus denen sich Name oder Nummer durch Durchprobieren zurückrechnen ließen: Prüfsumme (auch an der Bestellposition), Dateigröße, Dateiname, Textbreite und -höhe. Die Zeile bleibt nur als Nachweis „Datei war da, gelöscht am“. Kommt eine Bestellung nicht zustande, sind ihre Dateien sofort weg |
| Einladungen zur Mitgliedschaft und in Teams, Tokens der Mitgliedskarte, persönlicher Kalender-Link, Zugangslinks, Aufgaben im Turnier- und F1-Team, Captain einer externen Serie, Platz in der Liste „Am Start / Als Nächstes“ einer Fast Lap, Verbindung zur Mitgliederakte samt zwischengespeicherter Ehrungen, die festgehaltene Spiel-ID je Liga-Season samt Freigaben (#2108; Aufstellungen und Ergebnisse bleiben ohne sie), die Zustimmung zu einer Regelversion der Liga je Co-Team (#1646; das Co-Team wird danach neu gefragt, die Regelversion bleibt) | gelöscht bzw. abgeschaltet |
| Teilnahme an externen Serien (Turnierserie, Rennliga, Team-Liga), verknüpft mit dem selbst angelegten Eintrag im Mitgliederverzeichnis (#1741) | Ergebnis und Tabelle bleiben; der Teilnehmer gilt danach als extern, sein Name aus der Ergebnisliste des Veranstalters ist ausgeblendet, Aliase auf den Eintrag sind gelöscht. Zeigt die Teilnahme auf einen Eintrag aus der Mitgliederverwaltung oder der Redaktion, bleibt sie damit verknüpft – der Eintrag gehört dem Verein. In der Auskunft stehen Teilnahmen und Aliase an allen eigenen Profilen (`reference_participations`, `reference_aliases`). Die Sicherung der Team-Liga vor ihrem Ausbau (`team_league_backups`, #2025) folgt dem Original: gesicherte Teilnahmen werden ebenso gelöst und ohne Namen, gesicherte Captain-Einträge und Namens-Zuordnungen gelöscht |
| Teamzugehörigkeit | bleibt für Teamhistorie und Aufstellungen; das Konto heißt dort „Gelöschter User“ |
| Gastteam in der Liga (#1665): Verein bzw. Schule, Freigabe des Schulnamens, Kennzeichen der Liga-Leitung am Hauptteam (`teams.guest_team`) | gehört dem Team und bleibt; am Feld steht keine Person (wer bestätigt oder geändert hat, steht nur im Protokoll). Einen Schulnamen ohne Freigabe sehen nur Team und Liga-Leitung. In der Auskunft mit dem Team unter `teams` |
| Aufgelöste Teams (`dissolved_teams`, #2128): Mitgliederliste, Rollen, Co-Teams bis zum Ende der 30-Tage-Frist zum Wiederherstellen | Die Person wird sofort herausgenommen und kommt beim Wiederherstellen nicht zurück; bleibt niemand übrig, endet die Frist sofort und der nächste Lauf des Jobs räumt auf. Nach der Frist bleiben nur Name und Kürzel für alte Turniere; Chat samt Anhängen, Einladungen, Mitgliederlisten sowie sonst ungenutzte Logos und Banner sind weg (Job `ops_retention`). In der Auskunft unter `dissolved_teams` |
| Anmeldungen zu Events und Turnieren | bleiben als Zählung und für den Turnierbaum – ohne Name, E-Mail, Notiz, Discord- und Plattform-Kennung |
| Getränke-Strichliste am Event (#2616): eigene Striche (`event_tally_marks`) und Stand „bezahlt“ (`event_tally_payments`) | bleiben mit Betrag, Zeit und Weg für die Kasse des Vereins, der Name ist überschrieben – wie die Anmeldung, aufbewahrt mit dem Event. In der Auskunft unter `event_tally_marks` und `event_tally_payments`, ohne Kennungen der Verwaltung oder des Terminals. An der Tür Eingetragene ohne Konto: ihr Name an Strichen und „bezahlt“ fällt mit der Frist ihrer Anmeldung weg (ab deren Anlage; ist sie gelöscht, ab dem Event), wie an der Anmeldung (Job `ops_retention`). Das Terminal vor Ort zeigt im Zeitfenster des Events die Namen der Angemeldeten, auch bei nicht öffentlicher Teilnehmerliste, und bekommt nie eine Konto-Kennung; sein Schlüssel steht nicht im Zugriffsprotokoll (Server: „***“, nginx: Anfrage nicht protokolliert). Beim Abschluss der Liste werden alle Terminal-Links widerrufen. Mit Bestand (#2655) tragen die Lagerbuchungen (`event_tally_stock_moves`) und die Lagerbewegungen in Dolibarr keinen Namen – nur die Kennung des Strichs, Getränk, Lager und „Strichliste: <Event>“ |
| Live-Abstimmung am Event-Abend (#1670): Person, die hinter einer Antwort steht (`event_polls`, nur in der Verwaltung), und der eingefrorene Sieg für das Abzeichen | Antwort und Ergebnis in Zahlen bleiben, die Kennung fällt aus der Antwort und aus dem Sieg. Nach dem Ende einer Abstimmung lässt sich die Person nicht mehr ändern. In der Auskunft unter `event_poll_people` |
| Dienstplan für Helfer (#2635): eigene Dienst- und Pausenblöcke (`duty_shifts`) samt veröffentlichtem Abbild und „gesehen“; als Ansprechperson eines Bereichs Kennung und freiwilliges Telefon (`duty_rosters`) | Nie veröffentlichte Blöcke werden mit dem Konto gelöscht. Ein veröffentlichter Dienst bleibt ohne Kennung als frei gewordene Lücke mit Hinweis für die Leitung stehen, bis sie die Änderungen veröffentlicht (dann gelöscht); die Kennung fällt auch aus jedem veröffentlichten Abbild. Als Ansprechperson fallen Kennung und Telefon aus jedem Bereich, auch aus dem veröffentlichten Abbild. Den ganzen veröffentlichten Plan mit Namen sehen nur die Eingeteilten und die Leitung, das Telefon nur die Eingeteilten, die im eigenen Bereich Dienst haben – nie öffentlich, nie in Mail oder Push. Ein Event mit veröffentlichtem Plan lässt sich nicht löschen (erst absagen); ein Entwurf geht mit dem Event. Protokoll nur mit Kennungen. In der Auskunft unter `duty_shifts` (ohne Kennungen anderer) und `duty_contacts`. Stufe 4: am eigenen Dienst „geleistet“ bzw. „nicht erschienen“, die geleisteten Minuten und wann erfasst (`done_state`, `done_minutes`, `done_at`; wer erfasst hat, steht nur als Kennung der Leitung am Block und nicht in der Auskunft) – sieht die Leitung und – nur für die Dienste in ihrem Bereich, nie die eigenen – die Ansprechperson (Stufe 4, Teil 3, als Kennung `done_by` am Block); die eigene Person sieht ihren Stand in „Mein Dienst“; ein erfasster Dienst einer gelöschten Person bleibt ohne Kennung stehen (auch im Abbild, also keine zu meldende Änderung), seine Minuten zählen unter „Gelöschtes Konto“, Pausen darin fallen weg; er ist nur noch lesbar, die Leitung kann ihn entfernen; ein Event mit erfassten Diensten lässt sich nur archivieren, nicht löschen. TV „Wer ist gerade wo“ (Stufe 4): Schaltet die Leitung sie ein (`tv_enabled`), zeigt ein Bildschirm mit dem Anzeige-Schlüssel des Events je Bereich die Namen derer, die gerade Dienst oder Pause haben oder in den nächsten drei Stunden beginnen, mit Uhrzeit, Ort und Ansprechperson – nur aus dem veröffentlichten Stand, ohne Kennungen, Telefon, Aufgaben und Geleistet-Stand, nie auf der Website; nicht für vereinsinterne Events |
| Änderungswünsche im Dienstplan (#2635, Stufe 2, `duty_requests`): Art, Wunsch (Zeit, Bereich, Tausch-Dienst), Grund (bis 500 Zeichen), Antwort der Leitung, Stand; beim Tausch die Kennung der anderen Person | Eigene Wünsche werden samt Grund gelöscht. Als Tausch-Ziel fällt die Kennung heraus, ein offener Tausch ist erledigt; als entscheidende Leitung fällt die Kennung ebenso heraus. **Frist:** Grund und Antwort werden 30 Tage nach dem Ende des Blocks geleert, ein noch offener Wunsch ist dann erledigt (Job `ops_retention`); mit derselben Frist fällt die Antwort auch aus der Nachricht in der Glocke (ein schon zugestellter Push lässt sich nicht zurückholen); Art und Stand bleiben für das Protokoll des Plans und gehen mit dem Event. Den Grund sieht nur die Leitung, nie die andere Person beim Tausch. In der Auskunft unter `duty_requests` – eigene mit Grund und Antwort, als Tausch-Ziel nur Art, Stand und der eigene Block. Erinnerungen und Antworten kommen per Glocke und Push, nie mit Telefon oder fremden Namen; Kalender-Datei und Abo nennen nur die eigenen Dienste. Vorlagen für Bereiche (`duty_area_templates`) sind Vereinsinhalt ohne Ansprechperson und Telefon |
| Schicht-Wünsche im Dienstplan (#2718, `duty_shift_wishes`): je Event, Tag und gefragter Person die Wahl (Schicht, ganzer Tag, kann nicht), eine Notiz (bis 200 Zeichen), wann gefragt und geantwortet und bis wann die Person antworten darf; dazu die Kennung der Leitung, die gefragt hat | Mit dem Konto gelöscht; als fragende Leitung fällt die Kennung heraus. **Frist:** 30 Tage nach dem Tag (ab seinem Ende in Wien) fallen Wunsch und Notiz ganz weg (Job `ops_retention`), mit dem Event ebenso. Wünsche und Notizen sehen nur die Leitung (Turnierleitung oder Vereinsverwaltung mit Zwei-Faktor) und die Person selbst – nie andere Helfer, nie öffentlich; die Abfrage beantwortet allen Nicht-Gefragten 404. Die Nachricht der Abfrage nennt nur Tage und Frist (Glocke und Push im Thema „Dienstplan“, Mail nur mit Haken der Leitung). Protokoll nur mit Kennungen und Zahlen. In der Auskunft unter `duty_shift_wishes`. Schichten am Plan und Schicht-Sätze (`duty_shift_templates`) sind Vereinsinhalt ohne Personen |
| Turnier-Ergebnisse, Ergebnismeldungen, Terminvorschläge, Rundenzeiten, Saisonpunkte und -tabellen | bleiben ohne Namen (sportliche Integrität); Nachweis-Link und Notiz einer Rundenzeit gelöscht |
| Verschiebungsanträge und Termin-Historie eines Liga-Spiels (#2194) | bleiben am Spiel mit Termin und Grund, die Kennung der Person fällt überall heraus (beantragt, entschieden, zugestimmt, Verlauf). In der Auskunft unter `league_schedule`: eigene Anträge mit Grund, eigene Antworten; wer nur als Liga-Leitung handelte, bekommt den Vorgang ohne Inhalt |
| Season absagen und Absage zurücknehmen (#2607, #2745): wer abgesagt bzw. zurückgenommen hat (`cancelled_by`, `cancel_history`), dazu am Antrag der Stand vor der Absage mit der entscheidenden Leitung (`before_cancel.decided_by`) | Season und Antrag bleiben, die Kennung der Person fällt überall heraus - auch aus dem festgehaltenen Stand, damit sie beim Zurücknehmen nicht zurückkommt. In der Auskunft unter `league_season_cancels` die eigenen Schritte mit Zeit und Grund, der Antrag unter `league_applications` |
| Staffel einzeln absagen und Absage zurücknehmen (#2766): wer die Staffel abgesagt bzw. die Absage zurückgenommen oder fortgesetzt hat (`staffel_cancel.cancelled_by`, `staffel_cancel_history`), dazu nur Kennungen der damals aktiven Anmeldungen | Die Staffel bleibt, die Kennung der Person fällt überall heraus. In der Auskunft unter `league_staffel_cancels` die eigenen Schritte mit Zeit und Grund |
| Gewinne | der Nachweis der Übergabe bleibt, die Notiz ist gelöscht |
| Eigene Chatnachrichten, gehaltene Texte der Moderation | als „gelöscht“ markiert; die Entscheidung der Moderation bleibt |
| Meldungen, Verwarnungen und Sperren | bleiben als Nachweis der Moderation; die Kennung zeigt auf „Gelöschter User“. Meldungen von und über die Person, Verwarnungen und Sperren werden drei Jahre nach der Löschung endgültig gelöscht |
| Kontaktanfragen, die angemeldet geschrieben wurden | bleiben als Vorgang – Name, E-Mail-Adresse, Betreff, Text, Antworten, interne Notiz und Kontext einer Fehlermeldung überschrieben; nach drei Jahren gelöscht, erledigte schon nach ihrer eigenen Frist (siehe unten) |
| Kontaktanfragen ohne Anmeldung mit derselben E-Mail-Adresse | bleiben unberührt: ob die Adresse damals zu diesem Konto gehörte, hält niemand fest. Ihre Zahl steht im Protokoll der Löschung (`unlinked_contact_messages`); der Vorstand prüft sie bei einem Löschwunsch per Hand |
| Mails, die noch in der Warteschlange stehen | gelöscht; im Versandprotokoll ist der Empfänger überschrieben |
| Gespeicherte Namen: Autorin oder Autor eines News-Beitrags, Protokoll der Erfolge, Angaben zur Person in den Daten des Adminprotokolls | überschrieben bzw. entfernt; Beitrag und Vorgang bleiben |
| Absender einer „Nachricht an alle Angemeldeten“ eines Events (`event_messages`) | Name überschrieben; die Nachricht bleibt bis zur Frist des Adminprotokolls |
| Einwilligungen (Website und Mitgliederverwaltung) | bleiben als Nachweis, drei Jahre nach der Löschung endgültig gelöscht |
| Rechnungen | Belege bleiben sieben Jahre in der Buchhaltung; der Auftrag auf der Website behält Betrag und Belegnummer |

Konten, die vor einer Erweiterung gelöscht wurden, zieht eine Migration auf demselben Weg nach (Migration 4 für #928,
Migration 5 für #1029). Sie nimmt nur Konten im vollständigen Löschzustand: Zeitpunkt der Löschung, abgeschaltet,
„Gelöschter User“ und Ersatzadresse `deleted_…@deleted.invalid`.

### Was bleibt und wie lange

| Daten | Frist | Grund |
| --- | --- | --- |
| Belege in der Buchhaltung (Dolibarr) | sieben Jahre | Steuerrecht |
| Adminprotokoll (`audit_logs`) | 730 Tage, einstellbar unter Betrieb → Alarme (Job `ops_retention`) | Nachvollziehbarkeit; enthält Kennungen, Namen werden erst beim Lesen aufgelöst; Angaben zur Person in den Daten entfernt die Kontolöschung |
| Nachrichten an alle Angemeldeten eines Events (`event_messages`: Absender, Text, Zahl der Empfänger) | wie das Adminprotokoll (Job `ops_retention`); in der Auskunft des Absenders unter `event_messages_sent` | Nachweis, was die Turnierleitung wann an wie viele geschickt hat |
| Kontaktanfragen (`contact_messages`: Name, Adresse, Betreff, Text, Antworten, interne Notiz) | erledigt (beantwortet oder geschlossen) 365 Tage, Spam 30 Tage, je ab dem letzten Statuswechsel; einstellbar unter Betrieb → Alarme (Job `ops_retention`). Offene laufen nicht ab, wieder geöffnete beginnen neu | Anfrage bearbeiten und nachschlagen. Gelöscht wird die Zeile samt Kopien in `mail_jobs` und den Zeilen in `email_logs`, die die Kennung der Anfrage tragen; ältere Zeilen des Versandprotokolls ohne diese Kennung laufen über dessen Frist aus |
| Ticket-Räume im Discord (`discord_tickets`: Thema, Server, Kanal, Discord-Kennung, Stand) | geschlossene Räume löscht der Bot nach 30 Tagen (einstellbar 1–90, Job `ops_retention`); die Zeile bleibt ohne Kennungen der Person, solange die Anfrage besteht. Wird die Anfrage gelöscht oder das Konto gelöscht, gehen die Kennungen sofort und der Raum beim nächsten Lauf | Tickets im Discord (#2252) – der Verlauf selbst steht in der Anfrage, der Bot liest im Discord nicht mit |
| Versandprotokoll (`email_logs`) | 90 Tage, einstellbar wie oben | Zustellnachweis; Empfänger bei der Kontolöschung überschrieben |
| Versandte Mails der Warteschlange (`mail_jobs`) | 30 Tage | Doppelversand verhindern |
| Upload-Protokoll mit IP-Adresse (`upload_events`) | 60 Tage (`UPLOAD_EVENT_RETENTION_DAYS`), läuft auch nach einer Kontolöschung ab | Missbrauch und Fehler bei Uploads nachvollziehen |
| Fehlerprotokoll der App (`mobile_client_logs`) | 90 Tage, bei der Kontolöschung sofort | Fehlersuche |
| Abgemeldete Push-Geräte (`mobile_push_tokens` mit `enabled: false`: Token, System, Gerätename, Installations-Kennung, letzter Versandstand) | 30 Tage ab dem Abmelden (`disabled_at`, bei älteren Einträgen die letzte Änderung), einstellbar unter Betrieb → Alarme (Job `ops_retention`, #2467); die Verwaltung kann sie je Person sofort entfernen (`mobile_push.old_devices.remove` im Adminprotokoll). Aktive Geräte laufen nicht ab, bei der Kontolöschung gehen alle sofort | Zustellfehler nachvollziehen. Die Installations-Kennung erzeugt die App zufällig, sie ist keine Hardware-ID; eine Installation hat einen Eintrag |
| Anmeldeversuche, Zähler gegen zu viele Anfragen | eine Stunde bzw. höchstens ein Tag | Schutz vor Durchprobieren |
| Spamschutz öffentlicher Formulare (#2067): Zähler je IP und E-Mail nur als Schlüssel-Hash (`rate_limits`), benutzte Formular-Token als Hash (`spam_guard_tokens`), Zähler je Stunde, Formular, Ergebnis und Grund ohne Inhalt, Adresse oder IP (`spam_guard_stats`) | höchstens ein Tag; Token bis eine Stunde nach Ablauf; Zähler 90 Tage | Schutz vor Spam; sicher erkannter Spam wird ohne Inhalt verworfen, verdächtige Kontaktanfragen bleiben als „Spam“ in der Inbox |
| Entfernte Bilder in der Quarantäne der Bildprüfung | 90 Tage, einstellbar | Nachprüfung einer Entscheidung |
| Nachweise zu Spielen (`match_proof_photos`: Fotos und Video-Links zu Meldung, Vorfall, Protest und Stellungnahme) | Turniere: 30 Tage ab dem Hochladen, nicht solange das Spiel in Klärung ist. Liga-Staffeln (#2360): bis Season-Ende plus `evidence_keep_days` der Season (Vorgabe 30 Tage), länger, solange am Spiel ein Vorfall oder Verfahren offen ist oder eine Einspruchsfrist läuft. Nie verwendete Fotos 24 Stunden. Mit dem Turnier und bei der Kontolöschung sofort (stündlicher Job `proof_photo_retention`) | Nachweis bei Einsprüchen und Protesten. Sehen nur die beiden Seiten des Spiels und die Leitung. Ein Video ist nur ein Link, die Website speichert und lädt das Video nicht |
| MOSS-Nachweise (Anti-Cheat, Bezug `moss` in `match_proof_photos`; technische Daten des PCs und Bildschirmfotos) | sobald das Verfahren beendet und die Einspruchsfrist (`appeal_hours` der Season, Vorgabe 48 Stunden) vorbei ist, auch mitten in der Season; an einem Vorfall mindestens, bis das Ergebnis des Spiels feststeht und die Protestfrist (`protest_hours`, Vorgabe 48 Stunden) abgelaufen ist | Prüfung von Fair Play. Sehen nur, wer hochgeladen hat, Captain und Vertreter dieser Seite und die an dem Spiel nicht beteiligte Leitung – nicht die übrigen Spieler der eigenen Seite, nie die Gegenseite. Zieht die Seite einen MOSS-Nachweis zurück, bleibt er bis zu dieser Frist nur für die Leitung sichtbar. **Kontolöschung während eines laufenden Vorfalls oder Verfahrens** (Entscheidung des Vereins 11.11.2026, DSGVO Art. 17 Abs. 3 lit. e – Geltendmachung, Ausübung oder Verteidigung von Rechtsansprüchen): Der MOSS-Nachweis der Person bleibt bis zu dieser Frist und ist nur für die an dem Spiel nicht beteiligte Leitung sichtbar; danach löscht ihn der Job. Der Nachweis selbst und sein Eintrag der Bildprüfung (`media_scans`) tragen dann keine Kennung der Person mehr (`owner_id` leer, `owner_erased`). Das Adminprotokoll behält wie bei allen Protokollen die Kennung des Kontos am Eintrag `match.proof.add`; sie zeigt nur noch auf die pseudonymisierte Kontozeile („deleted_…“, ohne Name und Adresse). Der Eintrag zum Zurückhalten (`match.proof.erasure_hold`) nennt keine Person. Die Prüfeinträge der sofort gelöschten Nachweise werden mitgelöscht. Ohne laufendes Verfahren wird er mit dem Konto sofort gelöscht. **Der öffentliche Datenschutztext muss diese Ausnahme nennen** (pflegt der Verein in den Einstellungen) |
| Nach einer Kontolöschung: Einwilligungsnachweise (Website und Mitgliederverwaltung), Moderationsfälle (Meldungen von und über die Person, Verwarnungen, Sperren), Ergebnismeldungen, angemeldet geschriebene Kontaktanfragen als Vorgang | drei Jahre ab der Löschung (Entscheidung des Vereins zu #1029). Die Löschung setzt `erase_after`, der tägliche Job `ops_retention` löscht Abgelaufenes (`purge_expired_records`). Für früher gelöschte Konten setzt Migration 5 die Frist ab dem damaligen `anonymized_at`. Einträge aktiver Konten laufen nicht ab | Nachweis |
| Shop: Druckdateien mit Gamertag oder Vereinsnummer (`shop_gamertag_files`, `shop_print_files` mit `purpose: "order"`, #1731) | 90 Tage, nachdem die Bestellung abgeschlossen ist (zugestellt, Retoure, storniert, abgelaufen; Entscheidung Obmann 08.12.2026, Job `ops_retention`, `services/shop_retention.py`). Gelöscht werden Datei, Adresse und alle Inhaltsangaben (Prüfsumme auch an der Position); die Zeile bleibt als Nachweis „gelöscht am“. Offene Bestellungen behalten ihre Dateien, Grunddateien ohne Namen bleiben | Printful holt die Datei zur Produktion; danach Reklamation klären. Im Verlauf der Bestellung steht `order.files_erased` mit Anzahlen |
| Shop: Bestellungen (`shop_orders`, `shop_order_items`, `shop_order_events`) | Beträge, Positionen, Stände und Verlauf ohne Frist; ab #1717 dazu Belegnummer, die Rechnung selbst liegt dann sieben Jahre in Dolibarr. Rechnungs- und Lieferanschrift, Gamertag und Nummer an der Position entfernt die Kontolöschung – nach Ablauf der 90 Tage für die Druckdatei bleiben Gamertag und Nummer an der Position bis dahin stehen | Buchhaltung, Nachweis einer Bestellung |
| Shop: Warenkorb (`shop_carts`: Variante, Menge, Gamertag) | bleibt bis zur Kontolöschung. Ein Verfall nach einstellbarer Zeit kommt mit #1713 (PR #2802); dort wird ein abgelaufener Warenkorb beim nächsten Öffnen geleert – ein Löschlauf für Warenkörbe, die nie wieder geöffnet werden, fehlt noch | Kauf vorbereiten |
| Discord-Maßnahmen aus dem Moderations-Protokoll (`discord_moderation_log`, #2254: Bann, Entbann, Kick, Timeout eines verknüpften Kontos mit Server, Grund, Ende des Timeouts, Name der Moderatorin oder des Moderators am Server) | zwei Jahre ab der Maßnahme (Entscheidung des Obmanns 07.12.2026), auch nach einer Kontolöschung – MongoDB löscht selbst (TTL auf `expires_at`). Die Kennung zeigt nach der Löschung auf „Gelöschter User“. In der Auskunft unter `discord_moderation`, ohne wer es war | Nachweis der Moderation auf den Discord-Servern des Vereins. Inhalte von Nachrichten liest und speichert der Bot nie; Beitritte, Austritte und Nachrichten gehen nur als Meldung in den Protokoll-Kanal und werden auf der Website nicht gespeichert |
| Ergebnisse und Tabellen | ohne Frist | sportliche Integrität, Teil des Turnierverlaufs |
| Anzeigenamen von Fast-Lap-Gästen ohne Konto (`f1_guests`, #1585) | 90 Tage nach dem Anlegen (Entscheidung des Vereins, 14.10.2026), dann „Gast <Nummer>“; ein mit einem Konto verknüpfter Gast bleibt als Nachweis mit der Kennung des Kontos stehen (Job `ops_retention`, `services/fastlap_guests.py`); die Zeiten bleiben ohne Namen | Gäste haben kein Konto, also weder Auskunft noch Löschung darüber – die Frist ersetzt sie. Vorher löscht die Leitung einen Namen auf Wunsch durch Umbenennen. Der Name geht nicht an Discord |

**Restlücke Spamschutz: Registrierung aus der App (#2067).** Die LionsAPP schickt kein Formular-Token, und eine echte
Bescheinigung, dass eine Anfrage aus der App kommt, gibt es nicht. `POST /api/auth/mobile/register` ist darum nur
begrenzt, nicht verschlossen: höchstens 3 Registrierungen je IP und Stunde, höchstens 30 je Stunde für alle zusammen
(beides unter Einstellungen → Spamschutz einstellbar), dazu die „Grenze je Netz“ aus „Zugang“; der Benutzername wird
wie auf der Website bewertet, der Betriebs-Check „Spamschutz“ meldet Spitzen bei App-Registrierungen. Was ein Bot dort
erreicht: ein Konto mit **unbestätigter** E-Mail-Adresse. Mit Passwort kann sich damit niemand anmelden – Website und
App lehnen das Login ohne bestätigte Adresse ab –, ohne Anmeldung gibt es weder Chat noch Profil noch Turnier-Anmeldung.
Es bleiben zwei Folgen: Benutzername und Adresse sind belegt, und an die angegebene Adresse geht eine Bestätigungsmail
(darum die Limits). Unbestätigte Konten werden derzeit nicht automatisch gelöscht.

Betriebsdaten (`ops_errors`, `ops_slow_requests`, `ops_vitals`: über Besucher nur „angemeldet“ oder „anonym“)
laufen nach 30 Tagen ab; bei Fehlergruppen ist die Frist unter Betrieb → Alarme einstellbar (#1657). Der Fehler-Sammler
(#1657) nimmt auch Fehler aus Website und App an (`POST /api/ops/client-errors`, ohne Anmeldung) und speichert dabei nur
Quelle, Fehlerart, Code-Stellen ohne Werte, die Seite als Vorlage ohne Abfrage und Kennungen, die Version und die Anzahl –
nie den Meldungstext, nie Namen, E-Mail-Adressen, Tokens, IP-Adressen oder Inhalte. Der Sammler für Website und App ist ab Werk
aus (Schalter unter Betrieb → Alarme). Die Adresse des Absenders wird nicht bei der Gruppe gespeichert; für die Drosselung
(wie bei den Web Vitals) steht sie im Klartext im Zähler `rate_limits`, der nach 60 bis 180 Sekunden abläuft. Wie jede
Anfrage an die Website erscheint sie außerdem in den Zugriffsprotokollen von nginx und uvicorn; diese laufen als
Container-Logs (je Dienst höchstens 5 Dateien zu 10 MB, ältere werden überschrieben) – eine feste Frist in Tagen gibt es
dafür nicht. Der Stand der Erreichbarkeitsprüfung
(`settings/ops_reachability`) enthält keine Personendaten. Quittieren im Betrieb (#2447) hält fest, wer einen Eintrag gesehen bzw. gelöst hat - nur als
Kennung der Person aus der Verwaltung, der Name kommt erst beim Lesen (gelöschtes Konto: „Gelöschter User“):
`resolved_by` an `ops_errors` (30 Tage), `acknowledged_by` an `ops_alert_log` (ein Jahr), `ops_check_episodes`
(7 Tage nach dem letzten Lauf), `mobile_client_logs`, `email_logs`, `mail_jobs` und `upload_events` (deren Fristen), beim
Dolibarr-Abgleich und Discord-Bot im Zustand unter `settings`. In der Auskunft der betroffenen Person fehlt diese
fremde Kennung. Die Ereignis-Kennungen signierter Webhooks der Mitgliederverwaltung (`dolibarr_webhook_events`:
Kennung, Objektart, Zeitpunkt – ohne Mitgliedsnummer) laufen nach sieben Tagen ab.

### Shop: wo welche Daten liegen (#1731)

Die Spalten Dolibarr und Printful beschreiben den Stand ab der Rechnung (#1717) und dem echten Printful-Auftrag
(#1718); bis dahin gehen aus dem Shop keine Bestellungen dorthin – nur Testentwürfe an Printful mit der Vereinsadresse.


| Angabe | Website | Dolibarr | Printful |
| --- | --- | --- | --- |
| Name und Rechnungsanschrift | an der Bestellung, bis zur Kontolöschung | an der Rechnung (Geschäftspartner), sieben Jahre | – |
| Lieferanschrift (Empfänger) | an der Bestellung, bis zur Kontolöschung | – | am Auftrag, zum Versand (Speicherdauer bei Printful: offen bis zur Prüfung in #1700) |
| Gamertag, Vereinsnummer | an der Position und in der Druckdatei; Datei 90 Tage nach Abschluss gelöscht | nicht auf der Rechnung (Entscheidung Obmann 08.12.2026) | in der Druckdatei, die Printful zur Produktion abruft |
| Beträge, Positionen, Belegnummer | ohne Frist (ohne Anschrift) | sieben Jahre | Kosten am Auftrag |

Auskunft und Export: Die Auskunft im Konto (`GET /api/dsgvo/export-my-data`) enthält Bestellungen, Positionen, Warenkorb und
die Angaben zu den eigenen Druckdateien ohne Ablageort. Was Printful speichert und wie dort gelöscht wird, hält #1700
fest, sobald die API-Prüfung erledigt ist.

## Auskunft: was die Datei enthält

`GET /api/dsgvo/export-my-data` (Website: Mein Bereich → Datenschutz → Daten herunterladen) liefert eine JSON-Datei, Fassung 5. Je
Sammlung aus `personal_data.py` steht ein Schlüssel drin; der Test vergleicht beide Listen. Jede Liste ist vollständig:
Der Server liest seitenweise in der Reihenfolge des Anlegens und schreibt die Datei fortlaufend, ohne Obergrenze und
ohne alles auf einmal im Speicher. Bewusst nicht enthalten:

- Prüfwerte und Schlüssel: Passwort- und Token-Hashes, MFA-Geheimnisse, Push-Token, Adresse und Schlüssel eines Browsers
  beim Push-Dienst (die Auskunft nennt unter `web_push_browsers` nur Browser und Zeitpunkte), Schlüssel der Passkeys,
  Dateinamen, Adressen und Ablageorte hochgeladener Dateien (Uploads, Anhänge, Ergebnisfotos, Upload-Protokoll: nur
  Art, Größe, Datum und Prüfstand), Beitrittscodes von Teams, der Schlüssel der Mitgliederakte.
- Daten Dritter: wer die Person blockiert oder gemeldet hat und was dabei geschrieben wurde (Meldungen über die Person
  nur mit Art und Stand), Namen von Moderatorinnen, Vorstand und Verwaltung, und bei Einträgen im Adminprotokoll, in
  denen die Person selbst gehandelt hat, nur der Vorgang ohne Inhalt. Nachrichten: eigene mit Inhalt; empfangene
  Direktnachrichten nur als Vorgang (wann, in welchem Gespräch, gelesen), ohne den Text der anderen Person; Chats in
  Team, Match und Turnier nur die eigenen Nachrichten. Terminvorschläge ohne Antwort und Kennung der anderen Seite.
  Kontaktanfragen nur, wenn sie angemeldet geschrieben wurden.
- Reine Technik: Anmelde-Zwischenschritte und interne Warteschlangen.

## Mitgliederliste als CSV (#2125)

Die Vereinsverwaltung kann die Mitgliederliste herunterladen (`GET /api/membership/export.csv`), solange Dolibarr die
Mitglieder nicht führt: Nummer, Name, Benutzername, E-Mail, Status, Art, Beginn und Aufgabe im Verein; keine Notizen, kein
Verlauf. Das Protokoll hält fest, wer wann wie viele Zeilen geladen hat (`membership.export`), nie den Inhalt. Die
heruntergeladene Datei liegt danach bei der Person, die sie geladen hat: Sie gehört nach der Arbeit gelöscht.

## Betreiberpflichten

Der Verein muss reale Zwecke, Rechtsgrundlagen, Auftragsverarbeiter, Löschfristen und Kontakte
festlegen. Vor Livebetrieb sind `/privacy`, `/terms` und `/imprint` fachlich beziehungsweise
juristisch zu prüfen. Besonders zu dokumentieren sind Hosting, Mailanbieter, Google-Anmeldung,
Analytics, Discord/Twitch-Einbindungen, Backups und mögliche Drittlandübermittlungen.

## Empfohlene Fristen

Diese Werte sind eine technische Ausgangsbasis und müssen rechtlich bestätigt werden:

- Sicherheits-/Auditlogs: 90 bis 180 Tage
- Clientfehlerlogs: höchstens 30 Tage
- Zustell-/Mailqueue-Fehler: 90 Tage
- abgelehnte Kontakt- und Mitgliedsanträge: 6 bis 12 Monate
- Backups: 14 bis 30 Tage, danach automatisiert löschen
- Consent- und notwendige Vereinsnachweise: entsprechend Nachweis-/Aufbewahrungspflicht

## Regelmäßige Kontrolle

Monatlich fehlgeschlagene Mail-, Backup- und Moderationsvorgänge prüfen. Vierteljährlich Rollen,
Admin-MFA, aktive Sessions, Dienstleister, öffentliche Profile und Löschfristen auditieren. Bei
einem Vorfall Zugangsdaten rotieren, Beweise geschützt sichern, Umfang bewerten und die
gesetzlichen Melde- und Informationsfristen mit dem Datenschutzverantwortlichen prüfen.
