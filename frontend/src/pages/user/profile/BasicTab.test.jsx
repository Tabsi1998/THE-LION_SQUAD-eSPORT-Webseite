import { fireEvent, render, screen } from "@testing-library/react";

// Erfolgsnamen („Schneekönig“/„Schneekönigin“): eine Einstellung in den Grunddaten - männliche (heutige) oder weibliche
// Form. Ohne eigene Wahl steht die heutige Form da, auch bei „weiblich“ im Profil (niemand wird ungefragt umbenannt).

vi.mock("@/components/tls/ImageUpload", () => ({ ImageUpload: () => null }));
vi.mock("@/components/tls/GermanDateField", () => ({ GermanDateField: () => null }));

const { BasicTab } = await import("./BasicTab");
const { profileToForm } = await import("./form");
const { ONBOARDING_START_EVENT } = await import("@/lib/onboarding");

test("Erfolgsnamen: zwei Formen, Wahl wird sofort gespeichert", () => {
  const setNow = vi.fn();
  render(<BasicTab form={profileToForm({ display_name: "Flockenfee", gender: "female" })} set={vi.fn()} setNow={setNow} />);
  const select = screen.getByTestId("profile-achievement-name-form");
  expect(select).toHaveValue("male");
  expect([...select.options].map((option) => option.textContent)).toEqual(["Männliche Form", "Weibliche Form"]);
  fireEvent.change(select, { target: { value: "female" } });
  expect(setNow).toHaveBeenCalledWith("achievement_name_form", "female");
});

test("„Rundgang wiederholen“ (#2690) startet den Rundgang und speichert nichts", () => {
  const set = vi.fn();
  const setNow = vi.fn();
  const started = vi.fn();
  window.addEventListener(ONBOARDING_START_EVENT, started);
  render(<BasicTab form={profileToForm({ display_name: "Kompassfuchs" })} set={set} setNow={setNow} />);
  const button = screen.getByTestId("profile-tour-start");
  expect(button).toHaveAttribute("type", "button");
  expect(button).toHaveTextContent("Rundgang wiederholen");
  fireEvent.click(button);
  window.removeEventListener(ONBOARDING_START_EVENT, started);
  expect(started).toHaveBeenCalledTimes(1);
  expect(set).not.toHaveBeenCalled();
  expect(setNow).not.toHaveBeenCalled();
});

test("die gespeicherte Wahl kommt ins Formular, alles andere ist die heutige Form", () => {
  expect(profileToForm({ achievement_name_form: "female" }).achievement_name_form).toBe("female");
  expect(profileToForm({}).achievement_name_form).toBe("male");
  expect(profileToForm({ gender: "female" }).achievement_name_form).toBe("male");
  expect(profileToForm({ achievement_name_form: "auto" }).achievement_name_form).toBe("male");
});
