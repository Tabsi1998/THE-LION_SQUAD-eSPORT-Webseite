import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AdminFormPage, FormActions, FormGrid, FormSection } from "./AdminForm";
import { CheckField, SelectField, TextField } from "./FormFields";

// Formular-Rahmen (#434): Kopf mit Zurück, Inhalt und Seitenleiste, Speichern-Leiste; Abschnitte
// einklappbar; Felder mit Pflichtstern und „freiwillig“, {k,l}-Listen und Haken mit Hinweis.

test("Editor-Seite: Kopf mit Zurück, Inhalt und Seitenleiste, Speichern-Leiste", () => {
  render(
    <MemoryRouter>
      <AdminFormPage eyebrow="Events" title="Neues Event" backTo="/admin/events" backLabel="Events" aside={<div>Status</div>} actions={<FormActions submitTestId="save" cancelTo="/admin/events" />}>
        <div>Inhalt</div>
      </AdminFormPage>
    </MemoryRouter>,
  );
  expect(screen.getByRole("heading", { name: "Neues Event" })).toBeInTheDocument();
  expect(screen.getByTestId("admin-form-back")).toHaveAttribute("href", "/admin/events");
  expect(screen.getByTestId("admin-form-main")).toHaveTextContent("Inhalt");
  expect(screen.getByTestId("admin-form-aside")).toHaveTextContent("Status");
  expect(screen.getByTestId("admin-form-actions")).toBeInTheDocument();
  expect(screen.getByTestId("save")).toHaveTextContent("Speichern");
  expect(screen.getByTestId("admin-form-cancel")).toHaveAttribute("href", "/admin/events");
});

test("ohne Seitenleiste gibt es keine leere Spalte; die Leiste sperrt beim Speichern", () => {
  render(
    <MemoryRouter>
      <AdminFormPage eyebrow="Fast Lap" title="Neue Challenge" actions={<FormActions submitTestId="save" saving submitLabel="Challenge erstellen" savingLabel="Erstelle …" icon={null} />}>
        <div>Inhalt</div>
      </AdminFormPage>
    </MemoryRouter>,
  );
  expect(screen.queryByTestId("admin-form-aside")).toBeNull();
  expect(screen.queryByTestId("admin-form-back")).toBeNull();
  expect(screen.getByTestId("save")).toBeDisabled();
  expect(screen.getByTestId("save")).toHaveTextContent("Erstelle …");
});

test("einklappbarer Abschnitt versteckt seinen Inhalt, bis man ihn öffnet", () => {
  render(
    <FormSection title="Darstellung und Regeln" hint="Texte und Bilder" collapsible testId="section">
      <input data-testid="inside" />
    </FormSection>,
  );
  const details = screen.getByTestId("section");
  expect(details.open).toBe(false);
  expect(screen.getByTestId("inside")).not.toBeVisible();
  fireEvent.click(screen.getByText("Darstellung und Regeln"));
  expect(details.open).toBe(true);
  expect(screen.getByTestId("inside")).toBeVisible();
});

test("Felder: leiser Pflichtstern, „freiwillig“ nur am freiwilligen Feld, Auswahl aus {k,l}-Listen, Haken mit Hinweis", () => {
  const { container } = render(
    <FormGrid cols={3}>
      <TextField label="Titel" value="" onChange={() => {}} required testId="t" />
      <TextField label="Untertitel" value="" onChange={() => {}} optional testId="u" />
      <SelectField label="Typ" value="lan" onChange={() => {}} options={[{ k: "general", l: "Allgemein" }, { k: "lan", l: "LAN" }]} testId="s" />
      <CheckField label="Anpinnen" hint="Bleibt oben." checked onChange={() => {}} testId="c" accent="#FFD700" />
    </FormGrid>,
  );
  // #1326, Übergang: Der Stern bleibt am Pflichtfeld der Verwaltung, bis dort alle freiwilligen Felder `optional` tragen.
  // Vorgelesen wird er nicht - das erledigt `required`. Das freiwillige Feld sagt es im Namen.
  expect(screen.getAllByTitle("Pflichtfeld")).toHaveLength(1);
  expect(screen.getByTitle("Pflichtfeld")).toHaveAttribute("aria-hidden", "true");
  expect(container).not.toHaveTextContent("Pflichtfeld");
  expect(screen.getAllByText("freiwillig")).toHaveLength(1);
  expect(screen.getByRole("textbox", { name: "Untertitel freiwillig" })).toBe(screen.getByTestId("u"));
  expect(screen.getByRole("textbox", { name: "Titel" })).toBe(screen.getByTestId("t"));
  expect(screen.getByTestId("t")).toHaveClass("input");
  expect(screen.getByTestId("c")).toHaveClass("tls-check");
  expect(screen.getByTestId("t")).toBeRequired();
  expect(screen.getByTestId("s")).toHaveValue("lan");
  expect(screen.getByRole("option", { name: "Allgemein" })).toBeInTheDocument();
  expect(screen.getByTestId("c")).toBeChecked();
  expect(screen.getByText("Bleibt oben.")).toBeInTheDocument();
});

test("Verwaltungs-Feld mit Fehler: Orange mit Symbol, über aria-describedby verbunden und vorgelesen", () => {
  render(
    <TextField label="Kürzel" value="a" onChange={() => {}} required hint="2 bis 6 Zeichen." error="Noch 1 Zeichen - mindestens 2." testId="k" />,
  );
  const field = screen.getByTestId("k");
  // Hinweis und Fehler gehören nicht zum Namen, sonst kämen sie doppelt.
  expect(field).toHaveAccessibleName("Kürzel");
  expect(field).toHaveAttribute("aria-invalid", "true");
  expect(field).toHaveAccessibleDescription("2 bis 6 Zeichen. Noch 1 Zeichen - mindestens 2.");
  const alert = screen.getByRole("alert");
  expect(alert).toHaveTextContent("Noch 1 Zeichen - mindestens 2.");
  expect(alert).toHaveClass("tls-field-error");
  expect(alert.querySelector("svg")).not.toBeNull();
});

test("Verwaltungs-Feld ohne Fehler: kein aria-invalid, nur der Hinweis beschreibt", () => {
  render(<SelectField label="Art" value="a" onChange={() => {}} options={[["a", "A"]]} hint="Wählt die Art." testId="a" />);
  expect(screen.getByTestId("a")).toHaveAccessibleName("Art");
  expect(screen.getByTestId("a")).not.toHaveAttribute("aria-invalid");
  expect(screen.getByTestId("a")).toHaveAccessibleDescription("Wählt die Art.");
  expect(screen.queryByRole("alert")).toBeNull();
});
