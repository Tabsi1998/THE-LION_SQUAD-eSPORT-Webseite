import { fireEvent, render, screen } from "@testing-library/react";

// Erfolgsnamen („Schneekönig“/„Schneekönigin“): eine Einstellung in den Grunddaten - automatisch nach dem Geschlecht,
// männliche oder weibliche Form. Ohne eigene Wahl steht „Automatisch“ da.

vi.mock("@/components/tls/ImageUpload", () => ({ ImageUpload: () => null }));
vi.mock("@/components/tls/GermanDateField", () => ({ GermanDateField: () => null }));

const { BasicTab } = await import("./BasicTab");
const { profileToForm } = await import("./form");

test("Erfolgsnamen: drei Formen, Wahl wird sofort gespeichert", () => {
  const setNow = vi.fn();
  render(<BasicTab form={profileToForm({ display_name: "Flockenfee", gender: "female" })} set={vi.fn()} setNow={setNow} />);
  const select = screen.getByTestId("profile-achievement-name-form");
  expect(select).toHaveValue("auto");
  expect([...select.options].map((option) => option.textContent)).toEqual(["Automatisch", "Männliche Form", "Weibliche Form"]);
  fireEvent.change(select, { target: { value: "male" } });
  expect(setNow).toHaveBeenCalledWith("achievement_name_form", "male");
});

test("die gespeicherte Wahl kommt ins Formular, Unbekanntes wird „Automatisch“", () => {
  expect(profileToForm({ achievement_name_form: "female" }).achievement_name_form).toBe("female");
  expect(profileToForm({}).achievement_name_form).toBe("auto");
  expect(profileToForm({ achievement_name_form: "quatsch" }).achievement_name_form).toBe("auto");
});
