import { CHECKIN_TASK, defineCheckinTask } from "./checkinTask";

// „Jetzt einchecken“ bei geschlossener App (#1165): der Tipp kommt nur in der Hintergrund-Aufgabe an.

const mockBackground = jest.fn(async (_payload: unknown) => undefined);
jest.mock("./PushService", () => ({ handleCheckinInBackground: (payload: unknown) => mockBackground(payload) }));

function modules(defined = false) {
  const tasks: Record<string, (body: { data?: unknown }) => Promise<void>> = {};
  return {
    tasks,
    TaskManager: {
      isTaskDefined: jest.fn(() => defined),
      defineTask: jest.fn((name: string, run: (body: { data?: unknown }) => Promise<void>) => {
        tasks[name] = run;
      }),
    },
    Notifications: { registerTaskAsync: jest.fn(async () => null) },
  };
}

beforeEach(() => mockBackground.mockClear());

test("legt die Aufgabe fest, meldet sie an und reicht den Tipp weiter", async () => {
  const { tasks, TaskManager, Notifications } = modules();
  expect(defineCheckinTask(TaskManager, Notifications)).toBe(true);
  expect(Notifications.registerTaskAsync).toHaveBeenCalledWith(CHECKIN_TASK);
  const tap = { actionIdentifier: "checkin" };
  await tasks[CHECKIN_TASK]({ data: tap });
  expect(mockBackground).toHaveBeenCalledWith(tap);
});

test("ein Fehler im Hintergrund bricht nichts ab", async () => {
  const { tasks, TaskManager, Notifications } = modules();
  defineCheckinTask(TaskManager, Notifications);
  mockBackground.mockRejectedValueOnce(new Error("kaputt"));
  await expect(tasks[CHECKIN_TASK]({ data: {} })).resolves.toBeUndefined();
});

test("eine schon festgelegte Aufgabe wird nicht doppelt festgelegt", () => {
  const { TaskManager, Notifications } = modules(true);
  defineCheckinTask(TaskManager, Notifications);
  expect(TaskManager.defineTask).not.toHaveBeenCalled();
  expect(Notifications.registerTaskAsync).toHaveBeenCalledWith(CHECKIN_TASK);
});

test("ohne die Pakete passiert nichts", () => {
  expect(defineCheckinTask(null, null)).toBe(false);
});
