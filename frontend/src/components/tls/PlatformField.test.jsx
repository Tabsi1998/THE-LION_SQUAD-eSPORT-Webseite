import { useState } from "react";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { PlatformField } from "./PlatformField";
import { OTHER_PLATFORM, PLATFORMS, PLATFORM_OPTIONS, listPlatform, platformChoice } from "@/lib/platforms";
import { PLATFORMS as PROFILE_PLATFORMS } from "@/pages/user/profile/constants";

// Plattform aus einer Liste (#1282): Auswahl wie im Profil, Freitext nur unter „Andere“.

function Harness({ initial = "", onValue = () => {} }) {
  const [value, setValue] = useState(initial);
  return (
    <>
      <PlatformField value={value} onChange={(next) => { setValue(next); onValue(next); }} testId="tr" />
      <output data-testid="value">{value}</output>
      <button type="button" onClick={() => setValue("PlayStation 5")}>laden</button>
    </>
  );
}

const valueText = () => screen.getByTestId("value").textContent;

describe("Liste", () => {
  it("ist dieselbe wie im Profil und bietet „Andere“ am Ende", () => {
    expect(PROFILE_PLATFORMS).toBe(PLATFORMS);
    expect(PLATFORM_OPTIONS[0]).toEqual(["", "Keine Angabe"]);
    expect(PLATFORM_OPTIONS.slice(1, -1).map(([value]) => value)).toEqual(PLATFORMS.map((platform) => platform.label));
    expect(PLATFORM_OPTIONS.at(-1)).toEqual([OTHER_PLATFORM, "Andere …"]);
  });

  it("erkennt Name und Wert ohne Groß/klein, sonst „Andere“", () => {
    expect(listPlatform("switch 2")).toBe("Switch 2");
    expect(listPlatform("PS5")).toBe("PlayStation 5");
    expect(listPlatform("xbox_one")).toBe("Xbox One");
    expect(listPlatform("Arcade-Automat")).toBeNull();
    expect(platformChoice("")).toBe("");
    expect(platformChoice("Switch")).toBe("Switch");
    expect(platformChoice("Retro-Konsole")).toBe(OTHER_PLATFORM);
  });
});

describe("PlatformField", () => {
  it("wählt aus der Liste, ohne Freitextfeld", () => {
    render(<Harness />);
    expect(screen.getByTestId("tr")).toHaveValue("");
    fireEvent.change(screen.getByTestId("tr"), { target: { value: "Switch 2" } });
    expect(valueText()).toBe("Switch 2");
    expect(screen.queryByTestId("tr-other")).toBeNull();
  });

  it("zeigt bei „Andere“ ein leeres Freitextfeld und übernimmt den Text", () => {
    render(<Harness initial="PC" />);
    fireEvent.change(screen.getByTestId("tr"), { target: { value: OTHER_PLATFORM } });
    expect(valueText()).toBe("");
    const other = screen.getByTestId("tr-other");
    expect(other).toHaveValue("");
    expect(other).toHaveAttribute("maxLength", "60");
    act(() => other.focus());
    fireEvent.change(other, { target: { value: "Arcade-Automat" } });
    act(() => other.blur());
    expect(valueText()).toBe("Arcade-Automat");
    expect(screen.getByTestId("tr")).toHaveValue(OTHER_PLATFORM);
  });

  it("öffnet einen Altwert außerhalb der Liste unter „Andere“ mit dem alten Text", () => {
    render(<Harness initial="Retro-Konsole" />);
    expect(screen.getByTestId("tr")).toHaveValue(OTHER_PLATFORM);
    expect(screen.getByTestId("tr-other")).toHaveValue("Retro-Konsole");
  });

  it("wählt den Eintrag, wenn der Wert in der Liste steht", () => {
    render(<Harness initial="Switch 2" />);
    expect(screen.getByTestId("tr")).toHaveValue("Switch 2");
    expect(screen.queryByTestId("tr-other")).toBeNull();
  });

  it("macht getippten Listen-Text erst beim Verlassen zum Eintrag", () => {
    render(<Harness />);
    fireEvent.change(screen.getByTestId("tr"), { target: { value: OTHER_PLATFORM } });
    const other = screen.getByTestId("tr-other");
    act(() => other.focus());
    fireEvent.change(other, { target: { value: "pc" } });
    // Während des Tippens bleibt das Feld - „PC Engine“ soll sich zu Ende tippen lassen.
    expect(screen.getByTestId("tr-other")).toHaveValue("pc");
    act(() => screen.getByTestId("tr-other").blur());
    expect(valueText()).toBe("PC");
    expect(screen.getByTestId("tr")).toHaveValue("PC");
    expect(screen.queryByTestId("tr-other")).toBeNull();
  });

  it("folgt einem neu geladenen Wert", () => {
    render(<Harness initial="Retro-Konsole" />);
    fireEvent.click(screen.getByRole("button", { name: "laden" }));
    expect(screen.getByTestId("tr")).toHaveValue("PlayStation 5");
    expect(screen.queryByTestId("tr-other")).toBeNull();
  });
});
