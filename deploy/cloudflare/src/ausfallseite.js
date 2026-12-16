// Statische Ausfallseite, eingebettet im Worker. Keine Außenaufrufe: alles inline, damit sie auch
// ohne Website funktioniert. PLATZHALTER – das Spiel „Löwen-Sprung“ kommt aus der Aufgabe zur 404-Seite
// und wird hier an der markierten Stelle eingesetzt.
export const AUSFALLSEITE_HTML = `<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Wir sind gleich zurück – THE LION SQUAD</title>
<style>
  :root { color-scheme: dark; }
  body { margin: 0; min-height: 100vh; display: grid; place-items: center; background: #0b0b0f; color: #f4f4f5;
    font-family: system-ui, -apple-system, "Segoe UI", sans-serif; text-align: center; padding: 1.5rem; }
  main { max-width: 32rem; }
  h1 { font-size: 1.75rem; margin: 0 0 .75rem; }
  p { color: #c8c8d0; line-height: 1.5; }
  button { margin-top: 1rem; padding: .7rem 1.4rem; border: 0; border-radius: .5rem; background: #f5a623;
    color: #111; font-weight: 700; font-size: 1rem; cursor: pointer; }
</style>
</head>
<body>
<main>
  <h1>Wir sind gleich zurück</h1>
  <p>Die Website wird gerade gewartet oder aktualisiert. Das dauert meist nur wenige Minuten.</p>
  <button type="button" onclick="location.reload()">Erneut versuchen</button>
  <!-- SPIEL-PLATZHALTER: hier kommt „Löwen-Sprung“ hinein -->
</main>
</body>
</html>`;
