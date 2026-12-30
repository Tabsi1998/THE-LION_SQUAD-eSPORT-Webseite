import { render } from "@testing-library/react";
import { useEffect, useLayoutEffect } from "react";
import { useLatestRef } from "./useLatestRef";

function Probe({ value, seen }) {
  const ref = useLatestRef(value);
  useLayoutEffect(() => { seen.push(["layout", ref.current]); });
  useEffect(() => { seen.push(["effect", ref.current]); });
  return null;
}

describe("useLatestRef", () => {
  it("trägt den Startwert schon beim ersten Effekt", () => {
    const seen = [];
    render(<Probe value="a" seen={seen} />);
    expect(seen).toEqual([["layout", "a"], ["effect", "a"]]);
  });

  it("zeigt Layout- und normalen Effekten nach dem neuen Rendern den neuen Wert", () => {
    const seen = [];
    const { rerender } = render(<Probe value="a" seen={seen} />);
    seen.length = 0;
    rerender(<Probe value="b" seen={seen} />);
    expect(seen).toEqual([["layout", "b"], ["effect", "b"]]);
  });

  it("bleibt dasselbe Ref-Objekt", () => {
    const refs = [];
    function Keep({ value }) { refs.push(useLatestRef(value)); return null; }
    const { rerender } = render(<Keep value={1} />);
    rerender(<Keep value={2} />);
    expect(refs[0]).toBe(refs[1]);
    expect(refs[1].current).toBe(2);
  });
});
