import { Platform } from "react-native";
import { API_BASE_URL } from "../config";
import { categoryLabel, documentFileName, fetchAndOpen, documentsLine, documentUrl, documentsDirectory, downloadErrorText, formatFileSize, invoiceFileName } from "./memberDocuments";
import { useTestClock } from "../testClock";

useTestClock();

// Vereinsdokumente in der App (#341): private Dateien, klare Fehlertexte.

test("Dateiname im Cache: Kennung vorne, harmlose Zeichen, Endung aus Name oder Typ", () => {
  expect(documentFileName({ id: "d1", original_filename: "Statuten 2026 (final).pdf" })).toBe("d1-Statuten 2026 _final_.pdf");
  expect(documentFileName({ id: "d2", title: "Protokoll/März", mime: "application/pdf" })).toBe("d2-Protokoll_M_rz.pdf");
  expect(documentFileName({ id: "d3", original_filename: "../../etc/passwd" })).toBe("d3-passwd.bin");
  expect(documentFileName({ id: "d4", mime: "image/png" })).toBe("d4-dokument.png");
});

test("Adresse: view_url relativ zur API; eine Adresse anderer Herkunft gibt es nicht (#1054)", () => {
  expect(documentUrl({ id: "d1", view_url: "/api/documents/d1/view" })).toBe(`${API_BASE_URL}/api/documents/d1/view`);
  expect(documentUrl({ id: "d1" })).toBe(`${API_BASE_URL}/api/documents/d1/view`);
  expect(documentUrl({ id: "d1", view_url: `${API_BASE_URL}/api/documents/d1/view` })).toBe(`${API_BASE_URL}/api/documents/d1/view`);
  expect(documentUrl({ id: "d1", view_url: "https://cdn.example/x.pdf" })).toBeNull();
});

test("Fehlertexte sagen, woran es liegt", () => {
  expect(downloadErrorText(403)).toMatch(/Kein Zugriff/);
  expect(downloadErrorText(404)).toMatch(/fehlt auf dem Server/);
  expect(downloadErrorText(401)).toMatch(/neu an/);
  expect(downloadErrorText(503)).toMatch(/Server antwortet/);
  expect(downloadErrorText(undefined)).toMatch(/konnte nicht geladen/);
});

test("Kategorien und Größen lesbar", () => {
  expect(categoryLabel("minutes")).toBe("Protokolle");
  expect(categoryLabel("weird")).toBe("Dokument");
  expect(formatFileSize(512)).toBe("512 B");
  expect(formatFileSize(20480)).toBe("20 KB");
  expect(formatFileSize(1572864)).toBe("1,5 MB");
  expect(formatFileSize(null)).toBe("");
});

test("eigener Ordner im Cache; Belege heißen nach ihrer Nummer", () => {
  expect(documentsDirectory("file:///cache/")).toBe("file:///cache/member-documents/");
  expect(invoiceFileName({ key: "k1", ref: "RE-2026/0007", type: "standard", type_label: "Rechnung", status: "open", status_label: "offen" })).toBe("beleg-RE-2026_0007.pdf");
});

test("Dokumentarten der Vereinsakte (#324) haben Namen", () => {
  expect(categoryLabel("resolution")).toBe("Beschluss");
  expect(categoryLabel("letter")).toBe("Schreiben");
  expect(categoryLabel("unbekannt")).toBe("Dokument");
});

// „Deine Unterlagen“ im Profil (#1255): Anzahl und das Datum des neuesten - wie im Web. Das Jahr steht nur in einem
// anderen Jahr dabei (#1307), daher hier wahlweise.
test("Zeile der eigenen Unterlagen", () => {
  expect(documentsLine([{ id: "a", created_at: "2026-03-02T10:00:00+00:00" }, { id: "b", created_at: "2026-09-01T10:00:00+00:00" }])).toMatch(/^2 Dokumente · neuestes vom Di 1\. September$/);
  expect(documentsLine([{ id: "a", created_at: "2026-03-02T10:00:00+00:00" }])).toMatch(/^1 Dokument · neuestes vom Mo 2\. März$/);
  expect(documentsLine([{ id: "a" }])).toBe("1 Dokument");
  expect(documentsLine([])).toBe("");
  expect(documentsLine(null)).toBe("");
});

// Dateiname und Adresse (#1054): die Kennung kommt vom Server und bleibt im eigenen Ordner und im eigenen Pfad.
test("Kennung im Dateinamen und in der Adresse: nur harmlose Zeichen", () => {
  for (const id of ["../../files/x", "..\\..\\x", "a/b", ".", "x".repeat(65), ""]) {
    const name = documentFileName({ id, original_filename: "a.pdf" });
    expect([id, /^[A-Za-z0-9._ -]+$/.test(name) && !name.includes("..")]).toEqual([id, true]);
  }
  expect(documentFileName({ id: "dolibarr-3_x", original_filename: "a.pdf" })).toBe("dolibarr-3_x-a.pdf");
  expect(documentUrl({ id: "../../auth/x" })).toBe(`${API_BASE_URL}/api/documents/..%2F..%2Fauth%2Fx/view`);
});

test("ein Dateiname mit Pfadteilen lädt nicht", async () => {
  Platform.OS = "android";
  await expect(fetchAndOpen("/api/documents/d1/view", "../x.pdf", "application/pdf", "tok")).rejects.toThrow("konnte nicht geladen");
});
