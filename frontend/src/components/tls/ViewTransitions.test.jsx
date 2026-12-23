import { act, fireEvent, render, screen } from "@testing-library/react";
import { Link, MemoryRouter, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { ViewTransitions } from "./ViewTransitions";

// Seitenwechsel (#1073): Ein Klick auf einen Link läuft im Übergang des Browsers - mit allem, was der Link mitgibt
// (state). Navigieren aus dem Code (Weiterleitungen) und „Bewegung reduzieren“ bleiben ohne Übergang.

function Where() {
  const location = useLocation();
  return <p data-testid="where">{location.pathname}{location.state?.von ? ` von ${location.state.von}` : ""}</p>;
}

function Redirect() {
  const navigate = useNavigate();
  return <button type="button" onClick={() => navigate("/weiter")}>weiter</button>;
}

function renderApp() {
  return render(
    <MemoryRouter initialEntries={["/"]}>
      <ViewTransitions />
      <Link to="/teams" state={{ von: "start" }}>Teams</Link>
      <Redirect />
      <Routes><Route path="*" element={<Where />} /></Routes>
    </MemoryRouter>,
  );
}

const realStart = document.startViewTransition;
const realMatch = window.matchMedia;
let started;
beforeEach(() => {
  started = [];
  document.startViewTransition = (update) => {
    const done = update();
    started.push(done);
    return { finished: Promise.resolve(done) };
  };
  window.matchMedia = () => ({ matches: false });
});
afterEach(() => {
  document.startViewTransition = realStart;
  window.matchMedia = realMatch;
});

test("Klick auf einen Link: Übergang, das Ziel samt state kommt an, der Browser wird losgelassen", async () => {
  renderApp();
  await act(async () => { fireEvent.click(screen.getByText("Teams")); });
  expect(started).toHaveLength(1);
  expect(screen.getByTestId("where")).toHaveTextContent("/teams von start");
  // Die neue Seite steht - der wartende Übergang ist losgelassen (nicht erst nach der Wartezeit).
  await expect(started[0]).resolves.toBe(true);
});

test("Navigieren aus dem Code bleibt ohne Übergang", async () => {
  renderApp();
  await act(async () => { fireEvent.click(screen.getByText("weiter")); });
  expect(started).toHaveLength(0);
  expect(screen.getByTestId("where")).toHaveTextContent("/weiter");
});

test("mit „Bewegung reduzieren“ kein Übergang", async () => {
  window.matchMedia = () => ({ matches: true });
  renderApp();
  await act(async () => { fireEvent.click(screen.getByText("Teams")); });
  expect(started).toHaveLength(0);
  expect(screen.getByTestId("where")).toHaveTextContent("/teams von start");
});

// Flüssige Seitenübergänge (#1678): Richtung und geteiltes Element kommen vom angeklickten Link.
test("Zurück-Link läuft rückwärts, das geteilte Element landet im Ziel, danach ist aufgeräumt", async () => {
  const seen = [];
  document.startViewTransition = (update) => {
    const root = document.documentElement;
    seen.push({ back: root.classList.contains("tls-vt-back"), morph: document.querySelector("[data-vt-morph]")?.style.viewTransitionName });
    const done = update();
    started.push(done);
    return { finished: Promise.resolve(done) };
  };
  function Page() {
    const location = useLocation();
    return location.pathname === "/u/leo" ? <div data-vt-morph="player-leo" data-testid="ziel">Profil</div> : <p>Start</p>;
  }
  render(
    <MemoryRouter initialEntries={["/"]}>
      <ViewTransitions />
      <Link to="/u/leo" data-vt-back=""><span data-vt-morph="player-leo">Leo</span></Link>
      <Routes><Route path="*" element={<Page />} /></Routes>
    </MemoryRouter>,
  );
  await act(async () => { fireEvent.click(screen.getByText("Leo")); });
  expect(seen).toEqual([{ back: true, morph: "tls-morph" }]);
  await act(async () => { await started[0]; await new Promise((resolve) => setTimeout(resolve, 0)); });
  expect(screen.getByTestId("ziel").style.viewTransitionName || "").toBe("");
  expect(document.documentElement.classList.contains("tls-vt")).toBe(false);
  expect(document.documentElement.classList.contains("tls-vt-back")).toBe(false);
});
