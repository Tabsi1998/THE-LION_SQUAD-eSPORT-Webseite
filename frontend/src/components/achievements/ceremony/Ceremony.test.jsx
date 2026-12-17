import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { Ceremony } from "./Ceremony";
import { IMPACTS, SEQUENCES, impactAt, planCeremony } from "./select";

// Die Verleihung (E8, neu seit #2740): ein Erfolg schlägt je Material ein, mit Zeile „Wofür“; ab zwei Erfolgen die
// Sammel-Verleihung mit „Einzeln ansehen“, Zähler und „Alle überspringen“; Legendär mit Bannern; Sonderabläufe (Prisma,
// Sockel, Vitrine, erster Erfolg, Level, Neuberechnung) bleiben. Escape und Überspringen schließen, der Fokus liegt auf
// dem Hauptknopf, der Text steht sofort im DOM; reduzierte Bewegung lässt nur das Einblenden übrig.

vi.mock("./sounds", async (importOriginal) => {
  const actual = await importOriginal();
  return { ...actual, playCeremonySound: vi.fn(() => true) };
});
const { playCeremonySound } = await import("./sounds");

const tier = (code, material, rank, category, extra = {}) => ({ code, name: `Name ${code}`, description: `Beschreibung ${code}`, material, rank, category, points: rank * 10, icon: "trophy", art: "crossed-swords", group_name: "Gruppe", award_id: `aw-${code}`, ...extra });
const WHY = "Für 500 gespielte Matches – zuletzt beim Turnier „Winter Cup 2026“.";

function renderPlan(pkg, props = {}) {
  const plan = planCeremony(pkg);
  const onClose = vi.fn();
  const utils = render(<MemoryRouter><Ceremony plan={plan} onClose={onClose} {...props} /></MemoryRouter>);
  return { ...utils, plan, onClose };
}

beforeEach(() => { playCeremonySound.mockClear(); localStorage.clear(); });
afterEach(async () => {
  // jsdom 31 plant Bild-Takte über das globale setTimeout. Ein unter gefälschten Zeitgebern angeforderter Takt bliebe nach
  // useRealTimers() hängen und stoppte requestAnimationFrame für den Rest der Datei - daher erst abbauen, dann zurückstellen.
  if (vi.isFakeTimers()) {
    cleanup();
    await vi.advanceTimersByTimeAsync(100);
  }
  vi.useRealTimers();
  document.querySelectorAll(".tls-medal-burst").forEach((layer) => layer.remove());
});

describe("Ceremony: ein Erfolg", () => {
  it("Gold schlägt ein: Stufe, Name, Beschreibung, Wofür, Punkte, Klang; Fokus auf dem Hauptknopf; Escape schließt", () => {
    vi.useFakeTimers();
    const { onClose } = renderPlan({ tiers: [tier("a", "gold", 5, "fastlap", { reason_text: WHY })] });
    const overlay = screen.getByRole("dialog", { name: "Neuer Erfolg: Name a" });
    expect(overlay).toHaveAttribute("data-testid", "achievement-unlock-overlay");
    expect(overlay).toHaveAttribute("aria-modal", "true");
    expect(overlay).toHaveAttribute("data-sequence", "single");
    expect(overlay).toHaveAttribute("data-entrance", "impact");
    expect(overlay).toHaveAttribute("data-material", "gold");
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Neue Stufe · Gold");
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Name a");
    expect(screen.getByTestId("ceremony-description")).toHaveTextContent("Beschreibung a");
    expect(screen.getByTestId("ceremony-why")).toHaveTextContent(WHY);
    expect(screen.getByTestId("ceremony-points")).toHaveTextContent("+50 Punkte");
    expect(screen.getByTestId("ceremony-badge")).toHaveAttribute("data-material", "gold");
    expect(screen.getByTestId("ceremony-impact")).toHaveAttribute("data-step", "5");
    expect(screen.getAllByTestId("ceremony-ring")).toHaveLength(IMPACTS.gold.rings);
    expect(screen.getByTestId("ceremony-hitflash")).toBeInTheDocument();
    expect(screen.queryByTestId("ceremony-counter")).toBeNull();
    expect(screen.getByTestId("achievement-unlock-close")).toHaveTextContent("Überspringen");
    expect(screen.getByTestId("ceremony-continue")).toHaveTextContent("Fertig");
    expect(screen.getByTestId("ceremony-continue")).toHaveFocus();
    expect(screen.getByTestId("ceremony-live")).toHaveTextContent(`Neue Stufe · Gold. Name a. ${WHY}. Plus 50 Punkte`);
    expect(playCeremonySound).toHaveBeenCalledWith({ material: "gold", special: null }, expect.objectContaining({ user: null }));
    // Beim Aufsetzen sprühen die Teilchen der Medaille - in der Bühne, nicht über der Seite.
    expect(overlay.querySelector(".tls-medal-burst")).toBeNull();
    act(() => { vi.advanceTimersByTime(impactAt("gold")); });
    expect(overlay.querySelector(".tls-medal-burst[data-material='gold']")).not.toBeNull();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("der Text hängt nicht am Ende der Animation: er steht sofort im DOM, ohne dass eine Zeit vergeht", () => {
    vi.useFakeTimers();
    renderPlan({ tiers: [tier("a", "diamond", 7, "match", { reason_text: WHY })] });
    for (const id of ["ceremony-sub", "ceremony-heading", "ceremony-why", "ceremony-points"]) {
      const node = screen.getByTestId(id);
      expect(node).toBeVisible();
      // Die Einblende-Verzögerung steht nur als CSS-Variable da - kein JavaScript wartet auf ein Animationsende.
      expect(node.closest(".tls-ceremony__text").style.getPropertyValue("--t0")).toBe(`${impactAt("diamond")}ms`);
    }
  });

  it("fehlt der Satz „Wofür“, entfällt die Zeile still", () => {
    renderPlan({ tiers: [tier("a", "wood", 1, "match")] });
    expect(screen.queryByTestId("ceremony-why")).toBeNull();
    expect(screen.getByTestId("ceremony-live")).toHaveTextContent("Neue Stufe · Holz. Name a. Plus 10 Punkte");
    renderPlan({ tiers: [tier("b", "wood", 1, "match", { reason_text: "" })] });
    expect(screen.queryByTestId("ceremony-why")).toBeNull();
  });

  it("jede Stufe schlägt größer ein: Holz eine Welle ohne Blitz, Diamant drei Wellen mit Blitz und Prisma", () => {
    const { unmount } = renderPlan({ tiers: [tier("w", "wood", 1, "match")] });
    expect(screen.getByTestId("ceremony-impact")).toHaveAttribute("data-step", "1");
    expect(screen.getAllByTestId("ceremony-ring")).toHaveLength(1);
    expect(screen.queryByTestId("ceremony-hitflash")).toBeNull();
    unmount();
    renderPlan({ tiers: [tier("d", "diamond", 7, "match")] });
    expect(screen.getByTestId("ceremony-impact")).toHaveAttribute("data-step", "7");
    expect(screen.getAllByTestId("ceremony-ring")).toHaveLength(3);
    expect(screen.getByTestId("ceremony-hitflash")).toBeInTheDocument();
    expect(screen.getByTestId("ceremony-prism")).toBeInTheDocument();
    expect(screen.getByTestId("ceremony-impact").style.getPropertyValue("--fall")).toBe(`${IMPACTS.diamond.fall}vh`);
  });

  it("Geheim kommt aus dem Rauch", () => {
    renderPlan({ tiers: [tier("s", "hidden", 9, "hidden", { hidden: true })] });
    expect(screen.getByTestId("achievement-unlock-overlay")).toHaveAttribute("data-entrance", "reveal");
    expect(screen.getByTestId("ceremony-reveal")).toBeInTheDocument();
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Geheimnis gelüftet");
  });

  it("Gruppe mit Sockel und sieben Stufen, Kategorie mit Vitrine und Flut", () => {
    const { unmount } = renderPlan({ tiers: [tier("g", "diamond", 7, "match", { group_code: "grp", group_name: "Spielmacher" })], context: { groupCompleted: "grp" } });
    expect(screen.getByTestId("achievement-unlock-overlay")).toHaveAttribute("data-sequence", "group");
    expect(within(screen.getByTestId("ceremony-pedestal")).getAllByRole("img")).toHaveLength(7);
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Spielmacher vollständig");
    unmount();
    renderPlan({ tiers: [tier("k", "gold", 5, "season")], context: { categoryCompleted: "season" } });
    expect(screen.getByTestId("ceremony-vitrine")).toBeInTheDocument();
    expect(screen.getByTestId("ceremony-flood")).toBeInTheDocument();
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Kategorie abgeschlossen");
  });
});

describe("Ceremony: Legendär (#2740)", () => {
  it("Banner rollen von der Stange ab, Wappen auf dem Tuch, die Medaille schlägt ein; Fotomodus, Löwen-Klang, kürzer", () => {
    vi.useFakeTimers();
    const { onClose } = renderPlan({ tiers: [tier("honor", "legendary", 8, "special", { name: "Ehrenlöwe", reason_text: "Für herausragenden Einsatz im Verein." })] });
    const overlay = screen.getByTestId("achievement-unlock-overlay");
    expect(overlay).toHaveAttribute("data-entrance", "banners");
    const banners = screen.getByTestId("ceremony-legendary-banner");
    expect(within(banners).getByTestId("ceremony-banner-l")).toBeInTheDocument();
    expect(within(banners).getByTestId("ceremony-banner-r")).toBeInTheDocument();
    expect(within(banners).getAllByTestId("ceremony-crest")).toHaveLength(2);
    expect(banners.querySelectorAll(".tls-ceremony__rod")).toHaveLength(2);
    expect(banners.querySelectorAll(".tls-ceremony__cloth-mask .tls-ceremony__cloth")).toHaveLength(2);
    expect(screen.getByTestId("ceremony-slam")).toBeInTheDocument();
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Legendär");
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Ehrenlöwe");
    expect(screen.getByTestId("ceremony-why")).toHaveTextContent("Für herausragenden Einsatz im Verein.");
    expect(screen.getByTestId("ceremony-photo-mode")).toHaveAttribute("href", "/achievements/a/aw-honor");
    expect(screen.getByTestId("ceremony-particles")).toBeInTheDocument();
    expect(playCeremonySound).toHaveBeenCalledWith({ material: "legendary", special: "legendary" }, expect.anything());
    act(() => { vi.advanceTimersByTime(SEQUENCES.legendary.duration - 10); });
    expect(onClose).not.toHaveBeenCalled();
    act(() => { vi.advanceTimersByTime(20); });
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(SEQUENCES.legendary.duration).toBeLessThan(10000);
  });

  it("reduziert: keine Banner, keine Teilchen - der Text steht trotzdem", () => {
    renderPlan({ tiers: [tier("honor", "legendary", 8, "special", { name: "Ehrenlöwe" })] }, { reduced: true });
    expect(screen.queryByTestId("ceremony-legendary-banner")).toBeNull();
    expect(screen.queryByTestId("ceremony-particles")).toBeNull();
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Ehrenlöwe");
  });
});

describe("Ceremony: Sammel-Verleihung (#2740)", () => {
  const three = () => [tier("a", "silver", 4, "match", { reason_text: "Für 100 Matches." }), tier("b", "gold", 5, "team"), tier("c", "wood", 1, "profile")];

  it("zeigt alle Medaillen gemeinsam mit Wofür, Punkten und „Einzeln ansehen“", () => {
    renderPlan({ tiers: three() });
    const overlay = screen.getByRole("dialog", { name: "3 neue Erfolge" });
    expect(overlay).toHaveAttribute("data-sequence", "stack");
    expect(overlay).toHaveAttribute("data-mode", "overview");
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Neue Erfolge");
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("3 neue Erfolge");
    const grid = screen.getByTestId("ceremony-grid");
    expect(within(grid).getAllByRole("listitem").map((li) => li.getAttribute("data-testid"))).toEqual(["ceremony-item-b", "ceremony-item-a", "ceremony-item-c"]);
    expect(within(screen.getByTestId("ceremony-item-a")).getByTestId("ceremony-item-why")).toHaveTextContent("Für 100 Matches.");
    // Ohne Wofür steht die Beschreibung da.
    expect(screen.getByTestId("ceremony-item-b")).toHaveTextContent("Beschreibung b");
    expect(screen.getByTestId("ceremony-points")).toHaveTextContent("+100 Punkte");
    expect(screen.getByTestId("ceremony-one-by-one")).toHaveTextContent("Einzeln ansehen");
    expect(screen.getByTestId("achievement-unlock-close")).toHaveTextContent("Überspringen");
    expect(screen.queryByTestId("ceremony-counter")).toBeNull();
    expect(screen.getByTestId("ceremony-continue")).toHaveFocus();
    expect(screen.getByTestId("ceremony-live")).toHaveTextContent("3 neue Erfolge. Name b, Gold, plus 50 Punkte. Name a");
  });

  it("schon zwei Erfolge kommen als Sammel-Verleihung", () => {
    renderPlan({ tiers: [tier("a", "legendary", 8, "special"), tier("b", "wood", 1, "match")] });
    expect(screen.getByTestId("achievement-unlock-overlay")).toHaveAttribute("data-mode", "overview");
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("2 neue Erfolge");
    expect(screen.queryByTestId("ceremony-legendary-banner")).toBeNull();
  });

  it("„Einzeln ansehen“: je Erfolg ein Auftritt mit Zähler, „Nächster Erfolg“ bis „Fertig“", () => {
    const { onClose } = renderPlan({ tiers: three() });
    fireEvent.click(screen.getByTestId("ceremony-one-by-one"));
    const overlay = screen.getByTestId("achievement-unlock-overlay");
    expect(overlay).toHaveAttribute("data-mode", "single");
    expect(screen.getByTestId("ceremony-counter")).toHaveTextContent("1 von 3");
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Name b");
    expect(overlay).toHaveAttribute("data-material", "gold");
    expect(screen.getByTestId("achievement-unlock-close")).toHaveTextContent("Alle überspringen");
    expect(screen.getByTestId("ceremony-continue")).toHaveTextContent("Nächster Erfolg");
    expect(screen.getByTestId("ceremony-continue")).toHaveFocus();
    expect(screen.getByTestId("ceremony-live")).toHaveTextContent("1 von 3. Neue Stufe · Gold. Name b");
    fireEvent.click(screen.getByTestId("ceremony-continue"));
    expect(screen.getByTestId("ceremony-counter")).toHaveTextContent("2 von 3");
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Name a");
    expect(screen.getByTestId("ceremony-why")).toHaveTextContent("Für 100 Matches.");
    expect(overlay).toHaveAttribute("data-material", "silver");
    expect(screen.getByTestId("ceremony-continue")).toHaveFocus();
    fireEvent.click(screen.getByTestId("ceremony-continue"));
    expect(screen.getByTestId("ceremony-counter")).toHaveTextContent("3 von 3");
    expect(screen.queryByTestId("ceremony-why")).toBeNull();
    expect(screen.getByTestId("ceremony-continue")).toHaveTextContent("Fertig");
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId("ceremony-continue"));
    expect(onClose).toHaveBeenCalledTimes(1);
    // Jeder Erfolg klingt mit seinem eigenen Material.
    expect(playCeremonySound).toHaveBeenCalledWith({ material: "wood", special: null }, expect.anything());
  });

  it("„Alle überspringen“ und Escape schließen sofort - auch mitten in der Reihe", () => {
    const first = renderPlan({ tiers: three() });
    fireEvent.click(screen.getByTestId("ceremony-one-by-one"));
    fireEvent.click(screen.getByTestId("ceremony-continue"));
    fireEvent.click(screen.getByTestId("achievement-unlock-close"));
    expect(first.onClose).toHaveBeenCalledTimes(1);
    first.unmount();
    const second = renderPlan({ tiers: three() });
    fireEvent.keyDown(document, { key: "Escape" });
    expect(second.onClose).toHaveBeenCalledTimes(1);
  });

  it("bleibt offen, bis man klickt (Fabian 01.12.) - auch mit „Dezent“; einzeln geht es weiter, der letzte wartet", () => {
    vi.useFakeTimers();
    for (const reduced of [false, true]) {
      const { onClose, plan, unmount } = renderPlan({ tiers: three() }, { reduced });
      act(() => { vi.advanceTimersByTime(plan.duration * 3); });
      expect(onClose).not.toHaveBeenCalled();
      expect(screen.getByTestId("ceremony-grid")).toBeInTheDocument();
      unmount();
    }
    const { onClose } = renderPlan({ tiers: three() });
    fireEvent.click(screen.getByTestId("ceremony-one-by-one"));
    act(() => { vi.advanceTimersByTime(SEQUENCES.single.duration + 10); });
    expect(screen.getByTestId("ceremony-counter")).toHaveTextContent("2 von 3");
    act(() => { vi.advanceTimersByTime(SEQUENCES.single.duration + 10); });
    expect(screen.getByTestId("ceremony-counter")).toHaveTextContent("3 von 3");
    act(() => { vi.advanceTimersByTime(SEQUENCES.single.duration * 3); });
    expect(onClose).not.toHaveBeenCalled();
  });

  it("mit Level-Aufstieg: nach „Weiter“ kommt der Aufstieg - kein Raster, kein „Einzeln ansehen“, keine doppelten Teilchen", () => {
    const levelUp = { level: 1, previous: 60, title: "Jungtier", prestige: 1, prestigeGained: true };
    renderPlan({ tiers: three(), levelUp });
    expect(screen.getByTestId("ceremony-continue")).toHaveTextContent("Weiter");
    fireEvent.click(screen.getByTestId("ceremony-continue"));
    expect(screen.getByTestId("ceremony-stage")).toHaveAttribute("data-phase", "level");
    expect(screen.getByTestId("ceremony-levelup")).toBeInTheDocument();
    expect(screen.queryByTestId("ceremony-grid")).toBeNull();
    expect(screen.queryByTestId("ceremony-one-by-one")).toBeNull();
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Prestige");
    expect(screen.getAllByTestId("ceremony-particles")).toHaveLength(1);
    expect(screen.getByTestId("ceremony-continue")).toHaveTextContent("Fertig");
  });

  it("schließt nur einmal: Doppelklick auf „Fertig“, danach Escape und Überspringen", () => {
    const { onClose } = renderPlan({ tiers: three() });
    fireEvent.click(screen.getByTestId("ceremony-continue"));
    fireEvent.click(screen.getByTestId("ceremony-continue"));
    fireEvent.keyDown(document, { key: "Escape" });
    fireEvent.click(screen.getByTestId("achievement-unlock-close"));
    fireEvent.click(screen.getByTestId("achievement-unlock-overlay"));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("Legendär in der Reihe bekommt seine Banner", () => {
    renderPlan({ tiers: [tier("l", "legendary", 8, "special", { name: "Gründungsmitglied" }), tier("w", "wood", 1, "match")] });
    fireEvent.click(screen.getByTestId("ceremony-one-by-one"));
    expect(screen.getByTestId("ceremony-legendary-banner")).toBeInTheDocument();
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Gründungsmitglied");
    expect(screen.getByTestId("ceremony-photo-mode")).toHaveAttribute("href", "/achievements/a/aw-l");
    fireEvent.click(screen.getByTestId("ceremony-continue"));
    expect(screen.queryByTestId("ceremony-legendary-banner")).toBeNull();
    expect(screen.getByTestId("ceremony-impact")).toHaveAttribute("data-step", "1");
  });

  it("erste Erfolge: erklärt und verlinkt den Schaukasten", () => {
    renderPlan({ tiers: three(), context: { firstEver: true } });
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Deine ersten Erfolge");
    expect(screen.getByTestId("ceremony-first-text")).toHaveTextContent("Das sind deine ersten Erfolge");
    expect(screen.getByTestId("ceremony-showcase-link")).toHaveAttribute("href", "/achievements");
  });

  it("reduziert: die Karten blenden nur ein, keine Teilchen", () => {
    vi.useFakeTimers();
    renderPlan({ tiers: three() }, { reduced: true });
    expect(screen.getByTestId("achievement-unlock-overlay")).toHaveAttribute("data-reduced", "true");
    act(() => { vi.advanceTimersByTime(2000); });
    expect(document.querySelector(".tls-medal-burst")).toBeNull();
  });
});

describe("Ceremony: Sonderabläufe", () => {
  it("erster Erfolg erklärt und verlinkt den Schaukasten; Level-up zeigt Zahl und Titel, Prestige den Stern", () => {
    const { unmount } = renderPlan({ tiers: [tier("f", "wood", 1, "community")], context: { firstEver: true } });
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Dein erster Erfolg");
    expect(screen.getByTestId("ceremony-first-text")).toHaveTextContent("Das war dein erster Erfolg");
    expect(screen.getByTestId("ceremony-showcase-link")).toHaveAttribute("href", "/achievements");
    unmount();
    const level = renderPlan({ tiers: [], levelUp: { level: 10, previous: 9, title: "Rudel", titleChanged: true, prestige: 1, prestigeGained: false } }, { reduced: true });
    expect(screen.getByTestId("achievement-unlock-overlay")).toHaveAttribute("data-sequence", "levelup");
    // Löwen-Rang (#1456): Level 10 beginnt den Rang „Rudel“ - der Rahmen zeigt den Rangwechsel.
    expect(screen.getByTestId("loewen-ascent")).toHaveAttribute("data-kind", "rank");
    // Rangwechsel (#2755): den Rang nennt die Schmiede-Bühne, die Zeile darüber und der Vorleser sagen beide Teile.
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Level-Aufstieg");
    expect(screen.getByTestId("ceremony-live")).toHaveTextContent("Neuer Rang: Rudel");
    expect(screen.queryByTestId("ceremony-title-banner")).toBeNull();
    expect(screen.queryByTestId("ceremony-prestige-stars")).toBeNull();
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Level 10 erreicht");
    level.unmount();
    // Prestige (#617): von 60 zurück auf 1, ein Stern mehr - die Überschrift nennt das Prestige, nicht „Level 1 erreicht“.
    renderPlan({ tiers: [], levelUp: { level: 1, previous: 60, title: "Jungtier", titleChanged: true, prestige: 1, prestigeGained: true } }, { reduced: true });
    expect(screen.getByTestId("ceremony-level-number")).toHaveTextContent("1");
    expect(screen.getByTestId("ceremony-prestige-stars")).toBeInTheDocument();
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Prestige");
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("1. Stern · Neustart bei Level 1");
  });

  it("Level-Zeremonien glitzern - nur mit „Bewegung reduzieren“ nicht", () => {
    // Prestige hat keinen Rahmen-Moment: dort glitzert weiter die Zeremonie selbst.
    const prestige = { level: 1, previous: 60, title: "Jungtier", prestige: 1, prestigeGained: true };
    const { unmount } = renderPlan({ tiers: [], levelUp: prestige });
    expect(screen.getByTestId("ceremony-particles")).toBeInTheDocument();
    unmount();
    renderPlan({ tiers: [], levelUp: prestige }, { reduced: true });
    expect(screen.queryByTestId("ceremony-particles")).toBeNull();
  });

  it("Löwen-Rang (#1456): Level im Rang - Rauten springen, kein zweites Partikelfeld", () => {
    renderPlan({ tiers: [], levelUp: { level: 13, previous: 11, title: "Rudel" } });
    const ascent = screen.getByTestId("loewen-ascent");
    expect(ascent).toHaveAttribute("data-kind", "level");
    expect(ascent).toHaveAttribute("data-motion", "full");
    expect(ascent).toHaveAttribute("data-fx", "ember");
    // Der Rahmen übernimmt das Glitzern - die Zeremonie legt kein eigenes Partikelfeld darüber.
    expect(screen.queryByTestId("ceremony-particles")).toBeNull();
    const frame = ascent.querySelector(".tls-lvf");
    expect(frame).toHaveClass("tls-lvf--ascent", "tls-lvf--ascent-level");
    expect(frame).not.toHaveClass("tls-lvf--ascent-calm");
    const popped = [...frame.querySelectorAll(".tls-lvf-pip")].map((pip) => pip.classList.contains("is-pop"));
    expect(popped).toEqual([false, true, true, false]);
    expect(screen.queryByTestId("loewen-ascent-old")).toBeNull();
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Level-Aufstieg");
  });

  it("Löwen-Rang (#2755): Rangwechsel - der neue Rahmen wird geschmiedet; reduziert nur Überblendung", async () => {
    const { unmount } = renderPlan({ tiers: [], levelUp: { level: 25, previous: 24, title: "Goldmähne", titleChanged: true } });
    const ascent = screen.getByTestId("loewen-ascent");
    expect(ascent).toHaveAttribute("data-kind", "rank");
    expect(ascent).toHaveAttribute("data-fx", "gold");
    // Bis die Bühne geladen ist, steht der alte Rahmen still.
    const forge = await screen.findByTestId("loewen-forge");
    expect(forge).toHaveAttribute("data-from-rank", "5");
    expect(forge).toHaveAttribute("data-rank", "6");
    expect(forge).toHaveAttribute("data-duration", "2592");
    expect(screen.getByTestId("loewen-forge-name")).toHaveAttribute("aria-label", "Goldmähne");
    expect(screen.getByTestId("ceremony-stage")).toHaveClass("tls-ceremony__stage--forge");
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Level-Aufstieg");
    expect(screen.getByTestId("ceremony-live")).toHaveTextContent("Neuer Rang: Goldmähne");
    unmount();
    renderPlan({ tiers: [], levelUp: { level: 25, previous: 24, title: "Goldmähne", titleChanged: true } }, { reduced: true });
    const calm = screen.getByTestId("loewen-ascent");
    expect(calm).toHaveAttribute("data-motion", "calm");
    const calmForge = await screen.findByTestId("loewen-forge");
    expect(calmForge).toHaveAttribute("data-renderer", "calm");
    expect(calmForge).toHaveAttribute("data-duration", "400");
    expect(calm.querySelector("canvas")).toBeNull();
    expect(screen.queryByTestId("ceremony-particles")).toBeNull();
  });

  it("reduzierte Bewegung: nur Einblenden - kein Fall, keine Wellen, kein Blitz, keine Teilchen; kürzeres Schließen; Stumm", () => {
    vi.useFakeTimers();
    const { onClose } = renderPlan({ tiers: [tier("d", "diamond", 7, "match", { reason_text: WHY })] }, { reduced: true });
    const overlay = screen.getByTestId("achievement-unlock-overlay");
    expect(overlay).toHaveAttribute("data-reduced", "true");
    expect(screen.queryByTestId("ceremony-particles")).toBeNull();
    expect(screen.queryByTestId("ceremony-prism")).toBeNull();
    expect(screen.queryByTestId("ceremony-ring")).toBeNull();
    expect(screen.queryByTestId("ceremony-hitflash")).toBeNull();
    const medal = screen.getByTestId("ceremony-badge").closest(".tls-ceremony__medal");
    expect(medal).toHaveClass("tls-ceremony__fade");
    expect(medal).not.toHaveClass("tls-ceremony__drop");
    // Der Text steht sofort: keine Verzögerung bis zum Aufsetzen.
    expect(screen.getByTestId("ceremony-why").closest(".tls-ceremony__text").style.getPropertyValue("--t0")).toBe("0ms");
    act(() => { vi.advanceTimersByTime(impactAt("diamond") + 50); });
    expect(document.querySelector(".tls-medal-burst")).toBeNull();
    fireEvent.click(screen.getByTestId("achievement-unlock-mute"));
    expect(localStorage.getItem("tls_sound_muted")).toBe("1");
    act(() => { vi.advanceTimersByTime(4600); });
    expect(onClose).toHaveBeenCalled();
  });

  it("hängt ein Level-up nach dem Abzeichen an - von selbst oder mit „Weiter“", () => {
    vi.useFakeTimers();
    const { onClose } = renderPlan({ tiers: [tier("a", "bronze", 3, "match")], levelUp: { level: 4, previous: 3, title: "Jungtier" } }, { reduced: true });
    expect(screen.getByTestId("ceremony-stage")).toHaveAttribute("data-phase", "badge");
    expect(screen.getByTestId("ceremony-continue")).toHaveTextContent("Weiter");
    act(() => { vi.advanceTimersByTime(4600); });
    expect(screen.getByTestId("ceremony-stage")).toHaveAttribute("data-phase", "level");
    expect(screen.getByTestId("loewen-ascent")).toHaveAttribute("data-kind", "level");
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Level 4 erreicht");
    expect(screen.getByTestId("ceremony-continue")).toHaveTextContent("Fertig");
    expect(screen.getByTestId("ceremony-continue")).toHaveFocus();
    expect(onClose).not.toHaveBeenCalled();
    act(() => { vi.advanceTimersByTime(6100); });
    expect(onClose).toHaveBeenCalled();
    vi.useRealTimers();
    const clicked = renderPlan({ tiers: [tier("b", "bronze", 3, "match")], levelUp: { level: 4, previous: 3, title: "Jungtier" } }, { reduced: true });
    fireEvent.click(within(clicked.container).getByTestId("ceremony-continue"));
    expect(within(clicked.container).getByTestId("ceremony-stage")).toHaveAttribute("data-phase", "level");
  });

  it("ein Tipp ins Leere schließt, ein Tipp auf den Text nicht", () => {
    const { onClose } = renderPlan({ tiers: [tier("a", "gold", 5, "match")] });
    fireEvent.click(screen.getByTestId("ceremony-heading"));
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId("achievement-unlock-overlay"));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  // Neuberechnung (#2340): eine Sammel-Zeremonie mit allen nachgerechneten Abzeichen statt einzelner Abläufe.
  const recounted = (n) => Array.from({ length: n }, (_, i) => tier(`r${i}`, ["gold", "silver", "bronze", "wood"][i % 4], 5 - (i % 4), "match"));

  it("Neuberechnung: Zahl, Raster der Abzeichen, „+ n“ für den Rest, Link zu allen - keine Einzelreihe", () => {
    renderPlan({ tiers: recounted(14), context: { recount: true, firstEver: true } });
    const overlay = screen.getByTestId("achievement-unlock-overlay");
    expect(overlay).toHaveAttribute("data-sequence", "recount");
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Du hast 14 Erfolge nachträglich bekommen");
    expect(screen.getByTestId("ceremony-sub")).toHaveTextContent("Erfolge neu berechnet");
    const grid = screen.getByTestId("ceremony-recount-grid");
    expect(grid.querySelectorAll("svg.tls-badge")).toHaveLength(12);
    expect(screen.getByTestId("ceremony-recount-more")).toHaveTextContent("+2");
    expect(screen.getByTestId("ceremony-recount-top")).toBeInTheDocument();
    expect(screen.getByTestId("ceremony-recount-sheen")).toBeInTheDocument();
    expect(screen.getByTestId("ceremony-particles")).toBeInTheDocument();
    expect(screen.queryByTestId("ceremony-grid")).toBeNull();
    expect(screen.queryByTestId("ceremony-one-by-one")).toBeNull();
    expect(screen.getByTestId("ceremony-recount-link")).toHaveAttribute("href", "/u/me?tab=achievements");
    expect(screen.getByTestId("ceremony-points")).toHaveTextContent(`+${recounted(14).reduce((sum, t) => sum + t.points, 0)} Punkte`);
    expect(screen.getByTestId("ceremony-live")).toHaveTextContent("Du hast 14 Erfolge nachträglich bekommen. Name r0");
  });

  it("Neuberechnung mit einem Abzeichen spricht im Singular", () => {
    renderPlan({ tiers: recounted(1), context: { recount: true } });
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Du hast einen Erfolg nachträglich bekommen");
    expect(screen.queryByTestId("ceremony-recount-more")).toBeNull();
  });

  it("Neuberechnung, reduziert: die Zahl steht sofort, kein Glanz, kein Anheben, keine Partikel", () => {
    vi.useFakeTimers();
    const { onClose } = renderPlan({ tiers: recounted(5), context: { recount: true } }, { reduced: true });
    expect(screen.getByTestId("achievement-unlock-overlay")).toHaveAttribute("data-reduced", "true");
    expect(screen.getByTestId("ceremony-recount-count")).toHaveTextContent("5");
    expect(screen.queryByTestId("ceremony-recount-sheen")).toBeNull();
    expect(screen.queryByTestId("ceremony-recount-top")).toBeNull();
    expect(screen.queryByTestId("ceremony-particles")).toBeNull();
    act(() => { vi.advanceTimersByTime(4600); });
    expect(onClose).toHaveBeenCalled();
  });

  it("Neuberechnung, bewegt: die Zahl zählt von null hoch", async () => {
    renderPlan({ tiers: recounted(6), context: { recount: true } });
    expect(screen.getByTestId("ceremony-recount-count")).toHaveTextContent("0");
    await screen.findByText("6", { selector: "[data-testid='ceremony-recount-count']" }, { timeout: 3000 });
  });
});
