/**
 * Hintergrund-Aufgabe für „Jetzt einchecken“ (#1165). Die Aktion hat `opensAppToForeground: false`: Ist die App im
 * Hintergrund oder ganz geschlossen, kommt der Tipp auf Android nicht im Listener an, sondern nur in einer Aufgabe, die
 * expo-notifications über expo-task-manager startet. Sie muss beim Laden des Bundles festgelegt sein - darum lädt
 * `index.ts` diese Datei vor der App.
 */
import { handleCheckinInBackground } from "./PushService";

export const CHECKIN_TASK = "lsw-tournament-checkin-action";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Module = any;

function optional(name: "expo-task-manager" | "expo-notifications"): Module {
  try {
    // @ts-ignore – optionales Paket wie in PushService.ts
    return name === "expo-task-manager" ? require("expo-task-manager") : require("expo-notifications");
  } catch {
    return null;
  }
}

/** Legt die Aufgabe fest und meldet sie bei expo-notifications an - ohne die Pakete passiert nichts. */
export function defineCheckinTask(TaskManager: Module = optional("expo-task-manager"), Notifications: Module = optional("expo-notifications")) {
  if (!TaskManager?.defineTask || !Notifications?.registerTaskAsync) return false;
  try {
    if (!TaskManager.isTaskDefined?.(CHECKIN_TASK)) {
      TaskManager.defineTask(CHECKIN_TASK, async ({ data }: { data?: unknown }) => {
        try {
          await handleCheckinInBackground(data);
        } catch {
          // Ein Fehler im Hintergrund darf nichts abbrechen - die Meldung bleibt, ein Tipp öffnet das Turnier.
        }
      });
    }
    void Promise.resolve(Notifications.registerTaskAsync(CHECKIN_TASK)).catch(() => {});
    return true;
  } catch {
    return false;
  }
}
