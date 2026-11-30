import { filterParentOptions, parentOptions, subEventLabel, subEventPath, subEventPlace } from "./eventParent";

// Unter-Events (#2663): Wörter, Ort, Link und die Auswahl der Verwaltung.

describe("eventParent", () => {
  it("nennt die Sichtbarkeit wie die Verwaltung, öffentlich ohne Schild", () => {
    expect(subEventLabel("members")).toBe("Nur Vereinsmitglieder");
    expect(subEventLabel("internal")).toBe("Nur intern");
    expect(subEventLabel("community")).toBe("Nur Community");
    expect(subEventLabel("public")).toBe("");
    expect(subEventLabel(undefined)).toBe("");
  });

  it("schreibt den Ort ohne Doppel", () => {
    expect(subEventPlace({ location: "Hallenkeller", city: "Innsbruck" })).toBe("Hallenkeller, Innsbruck");
    expect(subEventPlace({ location: "Messe Innsbruck", city: "Innsbruck" })).toBe("Messe Innsbruck");
    expect(subEventPlace({ is_online: true })).toBe("Online");
    expect(subEventPlace({})).toBe("");
  });

  it("nimmt den Speziallink nur mit, wenn er für das Unter-Event gilt", () => {
    expect(subEventPath({ slug: "lan" })).toBe("/events/lan");
    expect(subEventPath({ slug: "lan" }, "abc")).toBe("/events/lan");
    expect(subEventPath({ slug: "lan", access_link: { id: "1" } }, "a&b")).toBe("/events/lan?access=a%26b");
    expect(subEventPath({ id: "ev-1", access_link: { id: "1" } }, "")).toBe("/events/ev-1");
  });

  it("bietet nur andere Events ohne Kette und ohne archivierte an - das gewählte bleibt", () => {
    const events = [
      { id: "self", name: "LAN" },
      { id: "messe", name: "Messe" },
      { id: "kind", name: "Kind", parent_event_id: "messe" },
      { id: "alt", name: "Alt", status: "archived" },
      { name: "ohne Kennung" },
    ];
    expect(parentOptions(events, { currentId: "self" }).map((item) => item.id)).toEqual(["messe"]);
    expect(parentOptions(events, { currentId: "self", selected: "alt" }).map((item) => item.id)).toEqual(["messe", "alt"]);
    expect(parentOptions(null)).toEqual([]);
    // Hängt ein Event an einem Haupt-Event, das die Person nicht sehen darf, kommt statt der Kennung `parent_hidden` - es ist
    // trotzdem ein Unter-Event und darum kein Haupt-Event (sonst „verschachteln“, 400).
    expect(parentOptions([...events, { id: "verborgen", name: "Hängt woanders", parent_hidden: true }], { currentId: "self" })
      .map((item) => item.id)).toEqual(["messe"]);
  });

  it("sucht nach Name und Slug, das gewählte steht oben", () => {
    const options = [{ id: "a", name: "Herbstfest" }, { id: "b", name: "Frühjahrsmesse", slug: "messe-2027" }, { id: "c", name: "Sommer" }];
    expect(filterParentOptions(options, { query: "2027" }).map((item) => item.id)).toEqual(["b"]);
    expect(filterParentOptions(options, { query: "fest", selected: "c" }).map((item) => item.id)).toEqual(["c", "a"]);
    expect(filterParentOptions(options, { selected: "c" }).map((item) => item.id)).toEqual(["c", "a", "b"]);
  });
});
