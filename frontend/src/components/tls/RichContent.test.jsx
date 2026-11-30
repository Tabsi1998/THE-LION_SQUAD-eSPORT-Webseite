import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { RichContent } from "./RichContent";

// Lesetext (#1308): RichContent lässt ein Emoji am Anfang eines Zwischentitels weg - Emojis im Text bleiben stehen.

function renderText(text, embeds = []) {
  return render(<MemoryRouter><RichContent text={text} embeds={embeds} className="tls-lesetext" /></MemoryRouter>).container;
}

test("Zwischentitel ohne führendes Emoji, Emojis im Text bleiben", () => {
  const root = renderText("Ein Abend in Wörgl 🎮\n\n## 🚀🏁 Noch mehr Highlights\nText mit 🏆 bleibt\n### 🎮🕹️ Was wir gelernt haben\n- 🍕 Pizza bleibt");
  expect([...root.querySelectorAll("h2, h3")].map((node) => node.textContent)).toEqual(["Noch mehr Highlights", "Was wir gelernt haben"]);
  expect(root.textContent).toContain("Ein Abend in Wörgl 🎮");
  expect(root.textContent).toContain("Text mit 🏆 bleibt");
  expect(root.querySelector("li").textContent).toBe("🍕 Pizza bleibt");
});

test("auch im Text nach einer eingebetteten Karte - jeder Teil ist Lesetext", () => {
  const event = { kind: "event", ref: "herbst-lan", item: { id: "e1", slug: "herbst-lan", name: "Herbst-LAN" } };
  const root = renderText("## 🎉 Vorher\n[[event:herbst-lan]]\n## 🚀 Nachher", [event]);
  expect([...root.querySelectorAll("h2")].map((node) => node.textContent)).toEqual(["Vorher", "Nachher"]);
  expect(root.querySelectorAll(".prose-cms")).toHaveLength(2);
  expect(root.querySelector("a[href='/events/herbst-lan']")).toBeTruthy();
});
