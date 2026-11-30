import { useState } from "react";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { PlatformField } from "./PlatformField";
import { PLATFORMS, listPlatform } from "@/lib/platforms";
import { PLATFORMS as PROFILE_PLATFORMS } from "@/pages/user/profile/constants";

// Plattformen aus einer Liste (#1282), mehrere als Chips (Crossplay, #2679), Freitext nur unter „Andere“.

function Harness({ initial = [], onValue = () => {} }) {
  const [value, setValue] = useState(initial);
  return (
    <>
      <PlatformField value={value} onChange={(next) => { setValue(next); onValue(next); }} testId="tr" />
      <output data-testid="value">{JSON.stringify(value)}</output>
      <button type="button" onClick={() => setValue(["PlayStation 5"])}>laden</button>
      <button type="button" onClick={() => setValue(["PC", "Retro-Konsole"])}>alt laden</button>
    </>
  );
}

const valueOf = () => JSON.parse(screen.getByTestId("value").textContent);
const chip = (value) => screen.getByTestId(`tr-${value}`);

describe("Liste", () => {
  it("ist dieselbe wie im Profil", () => {
    expect(PROFILE_PLATFORMS).toBe(PLATFORMS);
  });

  it("erkennt Name und Wert ohne Groß/klein", () => {
    expect(listPlatform("switch 2")).toBe("Switch 2");
    expect(listPlatform("PS5")).toBe("PlayStation 5");
    expect(listPlatform("xbox_one")).toBe("Xbox One");
    expect(listPlatform("Arcade-Automat")).toBeNull();
  });
});

describe("PlatformField", () => {
  it("zeigt jede Plattform als Knopf mit aria-pressed und „Andere“ am Ende, in einer Gruppe mit Namen", () => {
    render(<Harness />);
    expect(screen.getByRole("group", { name: "Plattform" })).toBeInTheDocument();
    for (const platform of PLATFORMS) {
      expect(chip(platform.value)).toHaveAttribute("aria-pressed", "false");
      expect(chip(platform.value)).toHaveAttribute("type", "button");
      expect(chip(platform.value).className).toContain("min-h-[44px]");
    }
    expect(chip("andere")).toHaveAttribute("aria-pressed", "false");
    expect(chip("andere")).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByTestId("tr-summary")).toHaveTextContent("Keine Angabe");
  });

  it("wählt mehrere - in der Reihenfolge der Liste - und zeigt Crossplay ab zwei", () => {
    render(<Harness />);
    fireEvent.click(chip("Xbox"));
    expect(valueOf()).toEqual(["Xbox Series"]);
    expect(screen.queryByTestId("tr-crossplay")).toBeNull();
    fireEvent.click(chip("PC"));
    fireEvent.click(chip("PS5"));
    expect(valueOf()).toEqual(["PC", "PlayStation 5", "Xbox Series"]);
    expect(chip("PC")).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("tr-summary")).toHaveTextContent("PC · PS5 · Xbox Series");
    expect(screen.getByTestId("tr-crossplay")).toHaveTextContent("Crossplay");
    // Abwählen
    fireEvent.click(chip("PS5"));
    expect(valueOf()).toEqual(["PC", "Xbox Series"]);
    expect(chip("PS5")).toHaveAttribute("aria-pressed", "false");
  });

  it("„Andere“ öffnet ein Freitextfeld; der Text steht hinter den Chips", () => {
    render(<Harness initial={["PC"]} />);
    expect(screen.queryByTestId("tr-other")).toBeNull();
    fireEvent.click(chip("andere"));
    expect(chip("andere")).toHaveAttribute("aria-pressed", "true");
    const other = screen.getByTestId("tr-other");
    expect(other).toHaveValue("");
    expect(other).toHaveAttribute("maxLength", "60");
    act(() => other.focus());
    fireEvent.change(other, { target: { value: "Arcade-Automat" } });
    act(() => other.blur());
    expect(valueOf()).toEqual(["PC", "Arcade-Automat"]);
    expect(screen.getByTestId("tr-crossplay")).toBeInTheDocument();
    // „Andere“ wieder aus: der Freitext fällt weg, die Chips bleiben.
    fireEvent.click(chip("andere"));
    expect(valueOf()).toEqual(["PC"]);
    expect(screen.queryByTestId("tr-other")).toBeNull();
  });

  it("öffnet einen Altwert außerhalb der Liste unter „Andere“ mit dem alten Text", () => {
    render(<Harness initial={["Retro-Konsole"]} />);
    expect(chip("andere")).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("tr-other")).toHaveValue("Retro-Konsole");
  });

  it("nimmt auch einen alten Text statt einer Liste", () => {
    render(<PlatformField value="Switch 2" onChange={() => {}} testId="tr" />);
    expect(chip("Switch2")).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByTestId("tr-other")).toBeNull();
  });

  it("macht getippten Listen-Text erst beim Verlassen zum Chip", () => {
    render(<Harness />);
    fireEvent.click(chip("andere"));
    const other = screen.getByTestId("tr-other");
    act(() => other.focus());
    fireEvent.change(other, { target: { value: "pc" } });
    // Während des Tippens bleibt das Feld - „PC Engine“ soll sich zu Ende tippen lassen.
    expect(screen.getByTestId("tr-other")).toHaveValue("pc");
    expect(chip("PC")).toHaveAttribute("aria-pressed", "false");
    act(() => screen.getByTestId("tr-other").blur());
    expect(valueOf()).toEqual(["PC"]);
    expect(chip("PC")).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByTestId("tr-other")).toBeNull();
  });

  it("folgt einem neu geladenen Wert", () => {
    render(<Harness initial={["Retro-Konsole"]} />);
    fireEvent.click(screen.getByRole("button", { name: "laden" }));
    expect(chip("PS5")).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: "alt laden" }));
    expect(chip("PC")).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("tr-other")).toHaveValue("Retro-Konsole");
  });

  it("ist per Tastatur bedienbar: Knöpfe sind fokussierbar und schalten mit Enter/Leertaste (native Knöpfe)", () => {
    render(<Harness />);
    const pc = chip("PC");
    act(() => pc.focus());
    expect(pc).toHaveFocus();
    expect(pc.tagName).toBe("BUTTON");
  });
});
