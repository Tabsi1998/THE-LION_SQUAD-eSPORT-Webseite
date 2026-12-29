// Übungsmodus für Helfer (#1685): die Schritte der Tour durch das Übungsturnier. Jeder Schritt nennt das Element, das er
// hervorhebt (`target` = data-tour), einen kurzen Hinweis und woran er am Stand der Übung erkennt, dass er geschafft ist.
// Die Reihenfolge folgt dem Turniertag: Aufrufen, Starten, Ergebnis, Fast Lap, Auslosung.

const FIRST_ROUND_OPEN = ["m3", "m4"];

function practiceMatches(view) {
  return (view?.matches || []).filter((match) => FIRST_ROUND_OPEN.includes(match.id));
}

export const TOUR_STEPS = [
  {
    key: "intro",
    title: "Willkommen im Übungsturnier",
    hint: "Hier ist alles nur zum Üben: Testspieler, keine Meldungen, keine Wertung, nichts im TV. Du kannst jederzeit auf Anfang zurück.",
    target: "",
    done: () => true,
  },
  {
    key: "call",
    title: "1. Aufrufen",
    hint: "Bei der Station steht „Als Nächstes“. Tippe „Aufrufen“ – am Turniertag bekommen die Spieler jetzt „Du bist dran“.",
    target: "call",
    done: (view) => practiceMatches(view).some((match) => match.status !== "next"),
  },
  {
    key: "start",
    title: "2. Starten",
    hint: "Sind beide Spieler da, tippe „Starten“. Die Spielzeit läuft.",
    target: "start",
    done: (view) => practiceMatches(view).some((match) => match.status === "running" || match.status === "done"),
  },
  {
    key: "result",
    title: "3. Ergebnis eintragen",
    hint: "Das Spiel ist aus: Tippe den Sieger an. Danach ist die Station wieder frei.",
    target: "result",
    done: (view) => practiceMatches(view).some((match) => match.status === "done"),
  },
  {
    key: "fastlap",
    title: "4. Fast-Lap-Zeit",
    hint: "Fahrer wählen, Zeit tippen, z. B. 1:24,587, dann „Eintragen & nächster Fahrer“. Oben steht, der wievielte Versuch es ist.",
    target: "fastlap",
    done: (view) => (view?.laps || []).length > 0,
  },
  {
    key: "draw",
    title: "5. Auslosung",
    hint: "Sind alle Spiele der Runde 1 fertig, steht „Auslosung bereit“. Trag dafür auch das zweite Spiel ein, dann „Jetzt auslosen“.",
    target: "draw",
    done: (view) => Boolean(view?.drawn),
  },
  {
    key: "end",
    title: "Geschafft",
    hint: "Du kennst jetzt die wichtigsten Knöpfe. Spiel Runde 2 ruhig fertig – oder setz die Übung auf Anfang und übe noch einmal.",
    target: "reset",
    done: () => true,
  },
];

/** Der Schritt an der Stelle `index`, begrenzt auf die Tour. */
export function tourStep(index) {
  const safe = Math.min(Math.max(Number(index) || 0, 0), TOUR_STEPS.length - 1);
  return { ...TOUR_STEPS[safe], index: safe, total: TOUR_STEPS.length };
}

/** Ist der Schritt `index` am Stand `view` geschafft? */
export function stepDone(index, view) {
  return Boolean(tourStep(index).done(view));
}

/** Welche Knöpfe die Tour gerade hervorhebt: Aufrufen, Starten oder Ergebnis beim ersten passenden Spiel der Runde 1. */
export function tourTargetMatch(view, target) {
  const wanted = { call: "next", start: "called", result: "running" }[target];
  if (!wanted) return "";
  const busy = new Set((view?.matches || []).filter((m) => m.status === "called" || m.status === "running").map((m) => m.station_id));
  const match = (view?.matches || []).find((m) => m.status === wanted && (wanted !== "next" || !busy.has(m.station_id)));
  return match?.id || "";
}

/** Millisekunden als „1:24,587“. */
export function formatLap(ms) {
  const value = Math.max(0, Math.round(Number(ms) || 0));
  const minutes = Math.floor(value / 60000);
  const seconds = Math.floor((value % 60000) / 1000);
  const millis = value % 1000;
  return `${minutes}:${String(seconds).padStart(2, "0")},${String(millis).padStart(3, "0")}`;
}
