# Moderation: was die Maschine tut, was der Mensch tut

Stand: 24.09.2026 (#415 Bildprüfung, #416 Verwarnungen mit Stufen, #417 Wortfilter).

## Bildprüfung (#415)

**Was geprüft wird.** Jedes Bild, das ein Nutzer hochlädt: Chat-Anhänge (Direkt-, Team-, Turnier-
und Match-Chat), Profilbilder und Banner, Teamlogos und alles andere, das über den Bild-Upload der
Website kommt. Videos werden nicht geprüft (nur ihr Standbild, wenn es als Bild hochgeladen wird).

**Wie.** Nach dem Upload entsteht ein Eintrag in `media_scans` mit Stand `pending`; die Prüfung läuft
im Hintergrund (sofort nach dem Upload und alle 20 Sekunden als Sammler). Der Anbieter ist ein
Schalter unter **Admin → Moderation → Bildprüfung**:

| Anbieter | Was passiert | Was nach draußen geht |
|---|---|---|
| **Selbst gehostet (NudeNet)** – Standard | ONNX-Modell im Backend erkennt sichtbare Nacktheit (Brust, Genitalien, Gesäß); Gewalt erkennt es nicht | nichts – kein Bild verlässt den Server |
| **Google Cloud Vision (SafeSearch)** | Google bewertet adult / racy / violence | das Bild geht an Google (Auftragsverarbeitung; steht dann in der Datenschutzerklärung) |
| **aus** | keine Prüfung | nichts |

**Drei Stufen, Schwellen einstellbar** (Standard: Prüfung nötig ab 0,6, Entfernen ab 0,85; es
zählt der höhere Wert aus Nacktheit und Gewalt):

- `safe` – nichts passiert.
- `review` – ein **Chat-Bild** bleibt für alle außer dem Absender und der Moderation verborgen
  („Bild wird geprüft“), bis ein Mensch entscheidet. Ein **öffentlicher Upload** (Avatar, Banner,
  Teamlogo) geht in die Quarantäne; seine Adresse liefert bis zur Entscheidung einen Platzhalter
  „Bild wird geprüft“ (für alle, auch für die Person selbst), die Verweise bleiben. Freigeben holt
  das Bild zurück, Entfernen leert die Verweise wie bei `blocked`. Der Platzhalter ist nicht
  cachebar (nginx `X-TLS-Placeholder`), ein freigegebenes Bild erscheint sofort wieder.
- `blocked` – das Bild geht sofort in die **Quarantäne** (`uploads/quarantine`, nur die Moderation
  sieht es), Verweise darauf werden geleert (Avatar, Banner, Teamlogo), im Chat steht „Bild entfernt
  – Moderation“, die Person bekommt eine Nachricht und – wenn eingeschaltet – einen **Treffer** für
  die Verwarnungsstufen (#416). Die Moderation bekommt eine Benachrichtigung.

**Der Mensch entscheidet.** Unter Bildprüfung sieht die Moderation jede Prüfung mit Vorschau,
Absender, Kontext und Werten und kann sie umdrehen: **Freigeben** holt ein entferntes Bild aus der
Quarantäne zurück und nimmt den Treffer zurück; **Entfernen** sperrt ein freigegebenes oder
unsicheres Bild. Alles steht im Audit-Log.

**Wenn der Anbieter ausfällt.** Nach drei Versuchen gilt das Bild als `failed` und bleibt sichtbar
(fail-open) – der Stand im Admin wird rot. So blockiert ein totes Modell keine Chats. Fehlt das
Paket `nudenet` im Backend, steht das ebenfalls im Stand.

**Aufbewahrung.** Entfernte Originale liegen 90 Tage (einstellbar) in der Quarantäne und werden
dann endgültig gelöscht; der Eintrag bleibt als Verlauf ohne Bild. Chat-Anhänge, die nie gesendet
wurden, räumt der bestehende Job weiter ab.

**Grenzen.** Badefotos, Cosplay, Spielszenen und Kunst sind Fehlerquellen – deshalb die Stufe
`review` und die Umkehr durch einen Menschen. Das lokale Modell erkennt keine Gewalt; wer Gewalt
prüfen will, schaltet auf Google Vision. Die Maschine sperrt nie eine Person – das bleibt beim
Menschen (#416, Stufe 3).

## Meldungen

Unter **Admin → System → Moderation → Meldungen** stehen die Meldungen links als Liste (Stand als Schild, Grund als Wort,
gegen wen, wo, die gemeldete Nachricht), die geöffnete Meldung rechts; am Handy und Tablet hochkant ersetzt sie die Liste
(**Alle Meldungen** führt zurück). Eine geöffnete Meldung zeigt (#1403):

- **Gemeldet** – die Person, mit Weg zu ihrer Akte unter **Personen**; ein gelöschtes oder anonymisiertes Konto heißt
  „Gelöschtes Konto“, ohne Weg zur Akte.
- **Gemeldet von**, **Wo** (Direktnachricht, Team-Chat mit Teamname, Turnier-Chat mit Turniername, Match-Chat „A gegen B“
  oder Profil) und **Wann**.
- **Was … schreibt** – der Text der meldenden Person. Meldungen aus Team-, Turnier- und Match-Chat (App und seit #2640
  auch Website: Fähnchen an jeder fremden Nachricht) tragen die Nachricht im Text; der Server liest sie heraus, sucht sie
  im Chat und nimmt den Anhang samt Kennung aus dem Text.
- **Im Chat** – die gemeldete Nachricht mit genau zwei Nachrichten davor und danach aus demselben Chat (bei
  Direktnachrichten: dasselbe Gespräch der beiden). Gelöschte Nachrichten stehen als „Nachricht gelöscht“ da.
- **Bisher bei …** – Treffer in der Verfallszeit, Maßnahmen, frühere Meldungen und die letzten Einträge.

**Datenschutz.** Den Zusammenhang (`GET /api/moderation/reports/{id}/context`) holt erst das Öffnen einer Meldung; er ist nur
mit dem Bereich Moderation erreichbar, und jeder Abruf steht im Protokoll (`moderation.report_context_viewed`). Die Liste
selbst zeigt keine Kennungen.

Entschieden wird mit drei Knöpfen; jeder öffnet erst eine Rückfrage mit den Folgen:

| Knopf | Was passiert | Grund |
|---|---|---|
| **Verwerfen** | Geschlossen ohne Folgen für die Person | Pflicht |
| **Verwarnen** | Berechtigt: zählt als Treffer, die Stufen bestimmen die Maßnahme; die Person bekommt eine Nachricht | Pflicht |
| **Chat-Sperre** | Berechtigt und Verwarnung mit Chat-Sperre für 1, 3, 7 oder 30 Tage – statt der Stufe. Läuft schon eine Sperre bis zur Entscheidung oder verlangt die Stufe sie jetzt, gilt diese | Pflicht |
| **In Prüfung nehmen** (offene Meldung) / **Wieder prüfen** | Nur der Stand ändert sich | freiwillig |
| **Zurückstellen** (bei einer berechtigten Meldung) | Der Treffer aus dieser Meldung wird zurückgenommen | Pflicht |

- Alte Meldungen mit dem Stand „Erledigt“ bleiben im Filter; neu gibt es diesen Knopf nicht mehr.
- Eine schon laufende Maßnahme hebt Zurückstellen **nicht** auf – das bleibt eine eigene Entscheidung unter **Personen**. Die
  Meldung danach sagt, ob noch eine läuft.
- Der Grund bleibt stehen, wenn eine spätere Änderung keinen neuen mitbringt. Ein neuer ersetzt ihn.
- Gegen Konten mit Adminbereich verwarnen, sperren und stellen zurück nur der Superadmin; die Moderation sieht dort nur
  **Verwerfen** und einen Satz dazu. Ein gelöschtes Konto lässt sich nur noch verwerfen.
- Jede Änderung des Stands steht im Protokoll, die Chat-Sperre mit ihrer Dauer.

## Verwarnungen mit Stufen (#416)

Treffer aus Wortfilter, berechtigten Meldungen, Bildprüfung und von Hand zählen nach einstellbaren
Stufen (Standard: 1 Hinweis, 2 Verwarnung mit 24 h Chat-Sperre, 3 Sperre bis zur Entscheidung).
Die Person sieht ihren Stand unter „Meine Strafen“ und kann einmal Einspruch einlegen; Stufe 3 hebt
nur ein Mensch auf.

## Wortfilter (#417)

Wörter und Muster mit Aktion „zurückhalten“ (wartet auf Entscheidung) oder „nur markieren“.
Zurückgewiesene Funde zählen als Treffer.
