# LionsAPP – Altersfreigabe

Vorschlag für den Fragebogen in App Store Connect und die IARC-Einstufung in der Play Console. Die App ist ein
Vereinswerkzeug (Turniere, Events, Chat, Mitgliederbereich), kein Spiel. Zielgruppe: ab 13 Jahren, keine Werbung,
keine Käufe in der App.

## Apple (App Store Connect → App-Informationen → Altersfreigabe)

| Frage | Antwort |
| --- | --- |
| Gewalt (Cartoon/Fantasy, realistisch, länger/drastisch) | keine |
| Sexuelle Inhalte, Nacktheit | keine |
| Grobe Sprache, Horror, Drogen/Alkohol/Tabak, Glücksspiel simuliert | keine |
| Medizinische Informationen | keine |
| Wettbewerbe (Contests) | **selten/schwach** – Turniere mit Ranglisten; keine Geldeinsätze |
| Glücksspiel mit echtem Geld | nein |
| Uneingeschränkter Webzugriff | nein (nur Links auf lionsquad.at, Streams eingebettet) |
| Nutzergenerierte Inhalte | **ja** – Chat und Bilder; Melden, Blockieren und Moderation vorhanden |
| Nachrichten und Chat | **ja** |
| Werbung | nein |
| Altersprüfung / Kindersicherung in der App | nein |

Erwartet: **13+** (Apple stuft Chat mit Nutzerinhalten ein). „Für Kinder gemacht“ (Kids-Kategorie): **nein**.

## Google Play (IARC-Fragebogen)

Übernommen aus [`docs/PLAY_STORE.md`](../../docs/PLAY_STORE.md) („Inhaltseinstufung“), dort schon einmal
eingereicht (25.09.):

- Kategorie **„Alle anderen App-Typen“** (kein Spiel).
- Gewalt, Sex, Drogen, grobe Sprache, Glücksspiel, In-App-Käufe, Standort teilen: **nein**.
- Nutzer interagieren / teilen Inhalte: **ja**; Blockieren **ja**, Melden **ja**, Chat-Moderation **ja**.
- Erwartet: **PEGI 3 / USK 0** mit Hinweis „Nutzerinteraktion“.
- Zielgruppe in der Console: **13–15, 16–17, 18+** (nicht unter 13).

## App-Prüfung (beide Stores)

- Testkonto ohne echte Daten, Rolle Spieler, Mitgliedschaft „aktiv“ – wie in `docs/PLAY_STORE.md` („App-Zugriff“).
  Passwort nur in die Konsole, nie ins Repo.
- Apple verlangt „Konto löschen“ in der App: Profil → „Konto löschen“ (#390).
- Apple verlangt für Chats Melden und Blockieren (Richtlinie 1.2): vorhanden (#414).
