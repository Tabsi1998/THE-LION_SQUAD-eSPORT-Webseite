import { useCallback, useEffect, useState } from "react";
import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation, useNavigate, useParams } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { canonicalSlugTarget, forgetSlugAliases, useCanonicalSlugRedirect, useSlugAlias } from "./useCanonicalSlugRedirect";

// Umbenannte Inhalte (#2709): alte Adresse öffnen → die Adresszeile zeigt die neue, Unterseite, Suche und Anker bleiben,
// geladen wird nur einmal, „Zurück“ führt nicht zur alten Adresse. Namen sind erfunden.

describe("canonicalSlugTarget", () => {
  it("tauscht nur den Slug und behält Unterseite, Suche und Anker", () => {
    expect(canonicalSlugTarget({ pathname: "/events/quarnbach-lan/dienst", search: "?tag=2", hash: "#plan" }, "/events", "quarnbach-lan-herbst"))
      .toBe("/events/quarnbach-lan-herbst/dienst?tag=2#plan");
    expect(canonicalSlugTarget({ pathname: "/news/alt", search: "", hash: "" }, "/news", "neu")).toBe("/news/neu");
  });

  it("nimmt den mitgegebenen Teil, wenn die Adresse nicht zum Bereich passt", () => {
    expect(canonicalSlugTarget({ pathname: "/anderswo" }, "/tournaments", "neu", "/bracket")).toBe("/tournaments/neu/bracket");
  });

  it("kodiert den Slug", () => {
    expect(canonicalSlugTarget({ pathname: "/news/x" }, "/news", "a b")).toBe("/news/a%20b");
  });
});

// Der Test liest den zuletzt gerenderten Stand; das Merken läuft über eine Funktion außerhalb der Komponente
// (React-Compiler-Regel `globals`, #3188).
let lastState = null;
const rememberState = (state) => { lastState = state; };
function Where() {
  const location = useLocation();
  rememberState(location.state);
  return <div data-testid="where">{`${location.pathname}${location.search}${location.hash}`}</div>;
}

function Back() {
  const navigate = useNavigate();
  return (
    <>
      <button type="button" onClick={() => navigate(-1)}>zurück</button>
      <button type="button" onClick={() => navigate(1)}>vor</button>
    </>
  );
}

// Eine Detailseite wie News/Event: lädt mit dem Lade-Slug und merkt sich, wofür die Daten kamen.
function DetailProbe({ fetchItem }) {
  const { slug } = useParams();
  const { requestSlug, accepts } = useSlugAlias(slug);
  const [item, setItem] = useState(null);
  const [loadedFor, setLoadedFor] = useState(null);
  useCanonicalSlugRedirect(slug, item?.slug, "/news", "", { loadedFor, id: item?.id });
  const load = useCallback(() => fetchItem(requestSlug).then((data) => {
    if (!accepts(data)) return;
    setItem(data);
    setLoadedFor(requestSlug);
  }), [fetchItem, requestSlug, accepts]);
  useEffect(() => { load(); }, [load]);
  return <div data-testid="title">{item?.title || "lädt"}</div>;
}

function renderAt(entries, fetchItem, index = entries.length - 1) {
  return render(
    <MemoryRouter initialEntries={entries} initialIndex={index}>
      <Where />
      <Back />
      <Routes>
        <Route path="/news/:slug" element={<DetailProbe fetchItem={fetchItem} />} />
        <Route path="/news/:slug/:part" element={<DetailProbe fetchItem={fetchItem} />} />
        <Route path="*" element={<div>Start</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("useCanonicalSlugRedirect", () => {
  it("alte Adresse: Adresszeile zeigt die neue, Suche und Anker bleiben, kein zweites Laden", async () => {
    // Der Server leitet die alte Adresse weiter - der Browser folgt, die Antwort trägt den heutigen Slug.
    const fetchItem = vi.fn(async () => ({ slug: "sommerabend-quarnbach", title: "Sommerabend Quarnbach" }));
    renderAt(["/start", "/news/fruehjahrsabend-quarnbach?tab=kommentare#absatz-2"], fetchItem);

    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/news/sommerabend-quarnbach?tab=kommentare#absatz-2"));
    expect(screen.getByTestId("title")).toHaveTextContent("Sommerabend Quarnbach");
    await act(async () => {});
    expect(fetchItem).toHaveBeenCalledTimes(1);
    expect(fetchItem).toHaveBeenCalledWith("fruehjahrsabend-quarnbach");

    // „Zurück“ führt dorthin, wo man herkam - nicht auf die alte Adresse, keine Schleife.
    act(() => screen.getByRole("button", { name: "zurück" }).click());
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/start"));
    expect(fetchItem).toHaveBeenCalledTimes(1);
  });

  it("Unterseite bleibt beim Tausch erhalten", async () => {
    const fetchItem = vi.fn(async () => ({ slug: "zetakorn-finale", title: "Zetakorn Finale" }));
    renderAt(["/news/zetakorn-cup/dienst"], fetchItem);
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/news/zetakorn-finale/dienst"));
    expect(fetchItem).toHaveBeenCalledTimes(1);
  });

  it("heutige Adresse: nichts passiert", async () => {
    const fetchItem = vi.fn(async (slug) => ({ slug, title: "Quibbel Abend" }));
    renderAt(["/news/quibbel-abend"], fetchItem);
    await waitFor(() => expect(screen.getByTestId("title")).toHaveTextContent("Quibbel Abend"));
    expect(screen.getByTestId("where")).toHaveTextContent("/news/quibbel-abend");
  });

  it("Wechsel auf ein anderes Objekt: die alten Daten führen nicht zurück", async () => {
    let releaseSecond;
    const fetchItem = vi.fn((slug) => (slug === "wolpertix-nacht"
      ? new Promise((resolve) => { releaseSecond = () => resolve({ slug, title: "Wolpertix Nacht" }); })
      : Promise.resolve({ slug, title: "Hallenkeller LAN" })));

    function Jump() {
      const navigate = useNavigate();
      return <button type="button" onClick={() => navigate("/news/wolpertix-nacht")}>weiter</button>;
    }
    render(
      <MemoryRouter initialEntries={["/news/hallenkeller-lan"]}>
        <Where />
        <Jump />
        <Routes><Route path="/news/:slug" element={<DetailProbe fetchItem={fetchItem} />} /></Routes>
      </MemoryRouter>,
    );
    await waitFor(() => expect(screen.getByTestId("title")).toHaveTextContent("Hallenkeller LAN"));

    act(() => screen.getByRole("button", { name: "weiter" }).click());
    // Die Antwort für das neue Objekt steht noch aus - die Seite zeigt kurz das alte, springt aber nicht dorthin zurück.
    await act(async () => {});
    expect(screen.getByTestId("where")).toHaveTextContent("/news/wolpertix-nacht");

    await act(async () => releaseSecond());
    await waitFor(() => expect(screen.getByTestId("title")).toHaveTextContent("Wolpertix Nacht"));
    expect(screen.getByTestId("where")).toHaveTextContent("/news/wolpertix-nacht");
  });

  it("ohne loadedFor (ältere Seiten) tauscht es wie bisher", async () => {
    function Plain() {
      const { slug } = useParams();
      useCanonicalSlugRedirect(slug, "neu", "/news", "/bracket");
      return null;
    }
    render(
      <MemoryRouter initialEntries={["/news/alt/bracket"]}>
        <Where />
        <Routes><Route path="/news/:slug/bracket" element={<Plain />} /></Routes>
      </MemoryRouter>,
    );
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/news/neu/bracket"));
  });
});

describe("alter Slug neu vergeben (#2708)", () => {
  const ALPHA = { id: "n-alpha", slug: "alpha-neu", title: "News Alpha" };
  const BETA = { id: "n-beta", slug: "alpha-alt", title: "News Beta" };

  it("Neuladen nach der Wiedervergabe lädt über die neue Adresse, nicht über den alten Slug", async () => {
    let reused = false;
    const fetchItem = vi.fn(async (slug) => (slug === "alpha-alt" ? (reused ? BETA : ALPHA) : ALPHA));
    const first = renderAt(["/news/alpha-alt"], fetchItem);
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/news/alpha-neu"));
    const state = lastState;
    first.unmount();

    // Neuladen: derselbe Verlaufseintrag (samt history.state), aber ein frischer Speicher - und der alte Slug gehört jetzt BETA.
    forgetSlugAliases();
    reused = true;
    fetchItem.mockClear();
    renderAt([{ pathname: "/news/alpha-neu", state }], fetchItem);
    await waitFor(() => expect(screen.getByTestId("title")).toHaveTextContent("News Alpha"));
    expect(fetchItem).toHaveBeenCalledWith("alpha-neu");
    expect(fetchItem).not.toHaveBeenCalledWith("alpha-alt");
    expect(screen.getByTestId("where")).toHaveTextContent("/news/alpha-neu");
  });

  it("im selben Tab: liefert der Alias ein anderes Objekt, gilt er nicht mehr - die Seite lädt über die Adresse", async () => {
    let reused = false;
    const fetchItem = vi.fn(async (slug) => (slug === "alpha-alt" ? (reused ? BETA : ALPHA) : ALPHA));
    renderAt(["/start", "/news/alpha-alt"], fetchItem);
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/news/alpha-neu"));

    // Zurück und wieder vor: der Eintrag trägt den Alias, der alte Slug gehört inzwischen BETA.
    reused = true;
    act(() => screen.getByRole("button", { name: "zurück" }).click());
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/start"));
    fetchItem.mockClear();
    act(() => screen.getByRole("button", { name: "vor" }).click());

    // BETA wird verworfen, nicht angezeigt und nicht zur Adresse gemacht; danach lädt die Seite über die neue Adresse.
    await waitFor(() => expect(fetchItem).toHaveBeenCalledWith("alpha-neu"));
    await waitFor(() => expect(screen.getByTestId("title")).toHaveTextContent("News Alpha"));
    expect(screen.getByTestId("title")).not.toHaveTextContent("News Beta");
    expect(screen.getByTestId("where")).toHaveTextContent("/news/alpha-neu");
  });
});
