import { wrapNavigator } from "./wrapNavigator";

test("überlagert und setzt zurück", () => {
  const push = vi.fn(() => "push");
  const navigator = { push };
  const restore = wrapNavigator(navigator, { push: (original) => (to) => `wrapped:${original(to)}` });
  expect(navigator.push("/a")).toBe("wrapped:push");
  expect(push).toHaveBeenCalledWith("/a");
  restore();
  expect(navigator.push).toBe(push);
});

test("lässt eine später darübergelegte Methode stehen", () => {
  const push = vi.fn();
  const replace = vi.fn();
  const navigator = { push, replace };
  const restore = wrapNavigator(navigator, { push: () => vi.fn(), replace: () => vi.fn() });
  const later = vi.fn();
  navigator.push = later;
  restore();
  expect(navigator.push).toBe(later);
  expect(navigator.replace).toBe(replace);
});
