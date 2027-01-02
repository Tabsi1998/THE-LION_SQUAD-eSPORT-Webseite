import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import {
  AllFieldsNeeded,
  AuthCheckboxField,
  AuthPasswordField,
  AuthSelectField,
  AuthTextAreaField,
  AuthTextField,
} from "./AuthFormFields";

// Formular-Felder (#1326): Beschriftung in 14 px, „freiwillig“ statt „Pflichtfeld“, Fehler in Orange mit Symbol und
// Satz (über aria-describedby), grünes Häkchen erst nach dem Verlassen, Häkchen-Felder im Vereinsstil.

function Controlled({ initial = "", valid, error, ...props }) {
  const [value, setValue] = useState(initial);
  return <AuthTextField id="f" label="Name" value={value} onChange={setValue} valid={valid?.(value)} error={error} testId="f" {...props} />;
}

test("Beschriftung in 14 px normal geschrieben, Pflichtfeld ohne Zeichen, freiwilliges Feld mit „freiwillig“", () => {
  const { container } = render(
    <>
      <AuthTextField id="a" label="E-Mail" value="" onChange={() => {}} required testId="a" />
      <AuthTextField id="b" label="Discord" value="" onChange={() => {}} optional testId="b" />
      <AuthSelectField id="c" label="Geschlecht" value="" onChange={() => {}} optional testId="c"><option value="">Keine Angabe</option></AuthSelectField>
    </>,
  );
  expect(container).not.toHaveTextContent("Pflichtfeld");
  expect(container).not.toHaveTextContent("*");
  expect(screen.getAllByText("freiwillig")).toHaveLength(2);
  expect(screen.getByRole("textbox", { name: "E-Mail" })).toBeRequired();
  expect(screen.getByRole("textbox", { name: "Discord freiwillig" })).not.toBeRequired();
  expect(screen.getByRole("combobox", { name: "Geschlecht freiwillig" })).toBe(screen.getByTestId("c"));
  const label = container.querySelector('label[for="a"]');
  expect(label).toHaveClass("tls-type-small", "tls-field-label");
  expect(label).not.toHaveClass("tls-type-label");
  for (const id of ["a", "b", "c"]) expect(screen.getByTestId(id)).toHaveClass("input");
});

test("Fehler: Orange mit Symbol und Satz, verbunden über aria-describedby und als Hinweis vorgelesen", () => {
  render(<AuthTextField id="m" label="Nachricht" value="a" onChange={() => {}} required description="Worum geht es?" error="Noch 4 Zeichen - mindestens 5." testId="m" />);
  const field = screen.getByTestId("m");
  expect(field).toHaveAttribute("aria-invalid", "true");
  expect(field).toHaveAttribute("aria-describedby", "m-description m-error");
  expect(field).toHaveAccessibleDescription("Worum geht es? Noch 4 Zeichen - mindestens 5.");
  const alert = screen.getByRole("alert");
  expect(alert).toHaveAttribute("id", "m-error");
  expect(alert).toHaveClass("tls-field-error");
  expect(alert.querySelector("svg[aria-hidden='true']")).not.toBeNull();
  expect(screen.queryByTestId("m-ok")).toBeNull();
});

test("Häkchen erst nach dem Verlassen, nur wenn es passt - ein Fehler schlägt es", async () => {
  const user = userEvent.setup();
  const { rerender } = render(<><Controlled valid={(value) => value.length >= 2} /><button type="button">weiter</button></>);
  await user.type(screen.getByTestId("f"), "Al");
  expect(screen.queryByTestId("f-ok")).toBeNull();
  await user.click(screen.getByRole("button", { name: "weiter" }));
  expect(screen.getByTestId("f-ok")).toHaveClass("tls-field-ok");
  expect(screen.getByTestId("f")).toHaveClass("pr-10");
  await user.clear(screen.getByTestId("f"));
  await user.type(screen.getByTestId("f"), "A");
  expect(screen.queryByTestId("f-ok")).toBeNull();
  rerender(<><Controlled initial="Alex" valid={() => true} error="Dieser Name ist schon vergeben." /><button type="button">weiter</button></>);
  await user.click(screen.getByTestId("f"));
  await user.click(screen.getByRole("button", { name: "weiter" }));
  expect(screen.queryByTestId("f-ok")).toBeNull();
});

test("Passwort: Häkchen neben dem Auge, der Knopf ist 44 px groß", async () => {
  const user = userEvent.setup();
  render(<><AuthPasswordField id="p" label="Passwort" value="lang-genug-123" onChange={() => {}} show={false} onToggle={() => {}} valid testId="p" /><button type="button">weiter</button></>);
  await user.click(screen.getByTestId("p"));
  await user.click(screen.getByRole("button", { name: "weiter" }));
  expect(screen.getByTestId("p-ok")).toHaveClass("tls-field-ok--offset");
  expect(screen.getByTestId("p")).toHaveClass("pr-20");
  expect(screen.getByRole("button", { name: "Passwort anzeigen" })).toHaveClass("h-11", "w-11");
});

test("Häkchen-Feld im Vereinsstil, Zeile 44 px, freiwillig am Ende; Fehler verbunden", () => {
  render(
    <>
      <AuthCheckboxField id="x" checked={false} onChange={() => {}} required error="Bitte akzeptiere den Datenschutz-Hinweis." testId="x">Datenschutz gelesen</AuthCheckboxField>
      <AuthCheckboxField id="y" checked onChange={() => {}} optional testId="y">Newsletter</AuthCheckboxField>
    </>,
  );
  expect(screen.getByTestId("x")).toHaveClass("tls-check");
  expect(screen.getByTestId("x").closest("label")).toHaveClass("tls-check-row");
  expect(screen.getByTestId("x")).toHaveAccessibleDescription("Bitte akzeptiere den Datenschutz-Hinweis.");
  expect(screen.getByRole("checkbox", { name: "Datenschutz gelesen" })).toBe(screen.getByTestId("x"));
  expect(screen.getByRole("checkbox", { name: "Newsletter freiwillig" })).toBeChecked();
});

test("Textfeld mehrzeilig und der Satz für Formulare ohne freiwillige Felder", () => {
  render(
    <>
      <AllFieldsNeeded testId="all" />
      <AuthTextAreaField id="t" label="Nachricht" value="" onChange={() => {}} required error="Bitte beschreibe dein Anliegen." testId="t" />
    </>,
  );
  expect(screen.getByTestId("all")).toHaveTextContent("Alle Felder sind nötig.");
  expect(screen.getByRole("textbox", { name: "Nachricht" })).toHaveClass("input");
  expect(screen.getByTestId("t")).toHaveAccessibleDescription("Bitte beschreibe dein Anliegen.");
});
