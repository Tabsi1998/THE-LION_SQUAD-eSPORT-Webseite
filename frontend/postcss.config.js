// Tailwind 4 schreibt zu jeder Farbe mit Deckkraft (`bg-brand/10`) einen Rückfall für Browser ohne `color-mix()` dazu
// (rund 390 `@supports`-Blöcke, ~60 KB). `color-mix()` gibt es seit Chrome 111, Safari 16.2 und Firefox 113 (2023) - das
// ist weit unter unserer Browserliste (package.json, browserslist). Der Rückfall wird entfernt, die Werte bleiben.
const COLOR_MIX_SUPPORTS = /^\(color:\s*color-mix\(in lab,\s*red,\s*red\)\)$/;

function dropColorMixFallback() {
  return {
    postcssPlugin: "tls-drop-color-mix-fallback",
    OnceExit(root) {
      root.walkAtRules("supports", (at) => {
        if (!COLOR_MIX_SUPPORTS.test(at.params.replace(/\s+/g, " ").trim())) return;
        const parent = at.parent;
        if (parent.type === "rule") {
          // Verschachtelt: die Werte im Block ersetzen die gleichnamigen Werte davor in der Regel.
          at.each((node) => {
            if (node.type === "decl") parent.each((sibling) => { if (sibling !== at && sibling.type === "decl" && sibling.prop === node.prop) sibling.remove(); });
          });
          at.replaceWith(at.nodes);
        } else {
          // Auf oberster Ebene: gleichnamige Werte in der Regel davor entfallen (der Rest der Regel bleibt), der Block wird zur Regel.
          for (const rule of at.nodes) {
            if (rule.type !== "rule") continue;
            const props = new Set(rule.nodes.filter((node) => node.type === "decl").map((node) => node.prop));
            const previous = at.prev();
            if (previous && previous.type === "rule" && previous.selector === rule.selector) {
              previous.each((node) => { if (node.type === "decl" && props.has(node.prop)) node.remove(); });
              if (previous.nodes.length === 0) previous.remove();
            }
          }
          at.replaceWith(at.nodes);
        }
      });
    },
  };
}
dropColorMixFallback.postcss = true;

module.exports = {
  plugins: [require("@tailwindcss/postcss")(), dropColorMixFallback()],
};
