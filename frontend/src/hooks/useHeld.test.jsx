import { render, screen } from "@testing-library/react";
import { useHeld } from "./useHeld";

function Probe({ id, value }) {
  const held = useHeld(id, () => value);
  return <span data-testid="held">{held}</span>;
}

describe("useHeld", () => {
  it("hält den Wert, solange der Schlüssel gleich bleibt", () => {
    const { rerender } = render(<Probe id="a" value={1} />);
    rerender(<Probe id="a" value={2} />);
    expect(screen.getByTestId("held").textContent).toBe("1");
  });

  it("rechnet bei neuem Schlüssel neu", () => {
    const { rerender } = render(<Probe id="a" value={1} />);
    rerender(<Probe id="b" value={2} />);
    expect(screen.getByTestId("held").textContent).toBe("2");
    rerender(<Probe id="b" value={3} />);
    expect(screen.getByTestId("held").textContent).toBe("2");
  });
});

describe("useHeld mit Liste als Schlüssel", () => {
  function ListProbe({ a, b, value }) {
    const held = useHeld([a, b], () => value);
    return <span data-testid="held">{held}</span>;
  }

  it("rechnet nur neu, wenn sich ein Eintrag ändert", () => {
    const { rerender } = render(<ListProbe a="x" b={1} value="eins" />);
    rerender(<ListProbe a="x" b={1} value="zwei" />);
    expect(screen.getByTestId("held").textContent).toBe("eins");
    rerender(<ListProbe a="x" b={2} value="drei" />);
    expect(screen.getByTestId("held").textContent).toBe("drei");
  });
});
