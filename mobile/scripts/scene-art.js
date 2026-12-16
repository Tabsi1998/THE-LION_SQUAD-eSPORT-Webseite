/*
 * Erfolge neu, Stufe 4 Teil B (#2742): die Szenen und Wappen des Webs (frontend/src/components/achievements/scenes) als
 * Daten für die App. Gepflegt werden sie nur im Web; dieses Modul übersetzt sie - nichts ist von Hand abgeschrieben:
 *
 *   - Die Bausteine (SceneArt.jsx, sets/<scene_id>.jsx, geometry/parts/glyphs) werden mit Babel übersetzt und mit einem
 *     eigenen JSX-Baumeister ausgeführt. Heraus kommt ein Baum aus SVG-Elementen ([tag, attrs, kinder]).
 *   - Ein bewegtes Teil (<Move>, im Web <g class="tls-sc tls-sc-…">) wird zum Knoten ["move", {kind, d, w, …}, kinder]
 *     mit seiner Mitte (`box`), denn die Bewegung dreht und skaliert im Web um die eigene Mitte (transform-box: fill-box).
 *   - Die Bewegungen selbst (@keyframes, Dauer, Verlauf, Ruhebild) kommen aus scenes.css.
 *
 * Teil B1 liefert die Wappen der legendären Erfolge, B2 die Szenen der geheimen und das Siegel, B3 die Blechplaketten
 * (Negativ und Fun) samt ihrem Moment beim Antippen.
 * Weichzeichner (filter) kennt die App nicht - sie werden weggelassen, wie überall in den Medaillen der App.
 */
const fs = require("fs");
const path = require("path");
const babel = require("@babel/core");

const SCENES = path.resolve(__dirname, "../../frontend/src/components/achievements/scenes");
const UID = "XUIDX";
const MARK_SLOT = "mark-slot";

const TAGS = new Set([
  "g", "path", "circle", "rect", "ellipse", "polygon", "polyline", "line", "text", "tspan",
  "defs", "linearGradient", "radialGradient", "stop", "clipPath",
]);
// Teile, die die App bewusst nicht zeichnet: Weichzeichner (Filter) und ihre Bausteine.
const DROP_TAGS = new Set(["filter", "feGaussianBlur", "feMerge", "feMergeNode", "feOffset", "feFlood", "feComposite", "feColorMatrix"]);
const DROP_PROPS = new Set(["key", "filter", "aria-hidden", "role"]);

function read(file) {
  return fs.readFileSync(file, "utf8").replace(/\r\n/g, "\n");
}

// ------------------------------------------------------------------ JSX ausführen

const FRAG = Symbol("fragment");

function flat(list, out = []) {
  for (const item of list) {
    if (Array.isArray(item)) flat(item, out);
    else if (item === null || item === undefined || item === false || item === true || item === "") continue;
    else out.push(item);
  }
  return out;
}

function h(type, props, ...children) {
  const all = props || {};
  if (type === FRAG) return flat(children);
  if (typeof type === "function") {
    const given = children.length === 0 ? all.children : children.length === 1 ? children[0] : children;
    return type({ ...all, children: given });
  }
  if (typeof type !== "string") throw new Error(`unbekanntes Element ${String(type)}`);
  return { tag: type, props: all, children: flat(children) };
}

const REACT_STUB = {
  // CrestEmblem baut sich eine Kennung aus useId - die App setzt ihre eigene ein.
  useId: () => UID,
  useState: (value) => [value, () => {}],
  useEffect: () => {},
  useMemo: (fn) => fn(),
};

const moduleCache = new Map();

function loadModule(file) {
  if (moduleCache.has(file)) return moduleCache.get(file);
  const source = read(file);
  if (file.endsWith(".json")) {
    const data = JSON.parse(source);
    moduleCache.set(file, data);
    return data;
  }
  const { code } = babel.transformSync(source, {
    filename: file,
    babelrc: false,
    configFile: false,
    plugins: [
      [require.resolve("@babel/plugin-transform-react-jsx"), { runtime: "classic", pragma: "__h", pragmaFrag: "__Frag" }],
      require.resolve("@babel/plugin-transform-modules-commonjs"),
    ],
  });
  const module = { exports: {} };
  moduleCache.set(file, module.exports);
  const localRequire = (spec) => {
    if (spec === "react") return REACT_STUB;
    if (!spec.startsWith(".")) throw new Error(`${path.basename(file)}: Import „${spec}“ kennt die App nicht`);
    const base = path.resolve(path.dirname(file), spec);
    const hit = [base, `${base}.jsx`, `${base}.js`].find((candidate) => fs.existsSync(candidate) && fs.statSync(candidate).isFile());
    if (!hit) throw new Error(`${path.basename(file)}: Import „${spec}“ nicht gefunden`);
    if (hit.endsWith(".css")) return {};
    return loadModule(hit);
  };
  // Code aus dem eigenen Repo (frontend/), mit eigenem JSX-Baumeister statt React.
  Function("require", "module", "exports", "__h", "__Frag", code)(localRequire, module, module.exports, h, FRAG);
  moduleCache.set(file, module.exports);
  return module.exports;
}

// ------------------------------------------------------------------ Baum für die App

const MOVE_CLASS = /^tls-(sc|tp) tls-(?:sc|tp)-([\w-]+)(?: tls-sc--vb)?$/;

function num(value) {
  return typeof value === "number" ? value : Number(String(value).replace(/px$/, ""));
}

/** Ein Element aus h() als [tag, attrs, kinder] - Bewegung als ["move", {...}, kinder]. */
function toNode(element, where) {
  if (typeof element === "string" || typeof element === "number") return String(element);
  if (!element || typeof element !== "object" || !element.tag) throw new Error(`${where}: unerwarteter Inhalt ${JSON.stringify(element)}`);
  const { tag, props, children } = element;
  if (DROP_TAGS.has(tag)) return null;
  if (tag === MARK_SLOT) return [MARK_SLOT, {}];
  if (tag === "svg") return ["svg", { viewBox: props.viewBox }, kids(children, where)];
  if (!TAGS.has(tag)) throw new Error(`${where}: Element <${tag}> kennt die App nicht`);
  const attrs = {};
  let move = null;
  for (const [name, value] of Object.entries(props)) {
    if (name === "children" || DROP_PROPS.has(name) || name.startsWith("data-")) continue;
    if (name === "className") {
      const hit = MOVE_CLASS.exec(value);
      if (!hit || tag !== "g") throw new Error(`${where}: Klasse „${value}“ kennt die App nicht`);
      move = { type: hit[1] === "sc" ? "move" : "tap", kind: hit[2] };
      continue;
    }
    if (name === "style") continue; // nur an Move/Tap, unten gelesen
    if (value === undefined || value === null) continue;
    if (typeof value === "object" || typeof value === "function") throw new Error(`${where}: <${tag} ${name}> ist kein Text`);
    attrs[name] = typeof value === "number" ? value : String(value);
  }
  if (props.style && !move) throw new Error(`${where}: style an <${tag}> kennt die App nicht`);
  if (attrs.pathLength !== undefined) dashToLength(tag, attrs, where);
  if (attrs.fontFamily !== undefined) attrs.fontFamily = appFont(attrs.fontFamily);
  const inner = kids(children, where);
  if (!move) return [tag, attrs, ...(inner.length ? [inner] : [])];
  const style = props.style || {};
  const info = { kind: move.kind };
  const vars = {};
  for (const [name, value] of Object.entries(style)) {
    if (name === "--d") info.d = num(value);
    else if (name === "--w") info.w = num(value);
    else if (name === "--tw") info.w = num(value);
    else if (name === "transformOrigin") info.origin = String(value).split(/\s+/).map(num);
    else if (name.startsWith("--")) vars[name.slice(2)] = num(value);
    else throw new Error(`${where}: Stil „${name}“ an <Move> kennt die App nicht`);
  }
  if (Object.keys(vars).length) info.vars = vars;
  if (Object.keys(attrs).length) info.attrs = attrs;
  if (!info.origin) {
    const box = bounds(inner);
    if (box) info.box = box;
  }
  return [move.type, info, inner];
}

/**
 * pathLength kennt react-native-svg nicht: ein Strichmuster auf einem Kreis wird auf den echten Umfang umgerechnet, damit
 * der Lichtring dieselbe Zahl Lichtpunkte zeigt wie im Web.
 */
function dashToLength(tag, attrs, where) {
  if (tag !== "circle") throw new Error(`${where}: pathLength an <${tag}> kennt die App nicht`);
  const k = (2 * Math.PI * Number(attrs.r)) / Number(attrs.pathLength);
  for (const name of ["strokeDasharray", "strokeDashoffset"]) {
    if (attrs[name] !== undefined) attrs[name] = numbersOf(attrs[name]).map((v) => r2(v * k)).join(" ");
  }
  delete attrs.pathLength;
}

/** Schriften: die App hat keine Webschriften - Rajdhani wird zur schmalen Systemschrift, sonst die Art (monospace …). */
function appFont(family) {
  const list = String(family).split(",").map((name) => name.trim().replace(/^['"]|['"]$/g, ""));
  if (list.includes("Rajdhani")) return "sans-serif-condensed";
  return list[list.length - 1];
}

function kids(children, where) {
  return children.map((child) => toNode(child, where)).filter((child) => child !== null);
}

// ------------------------------------------------------------------ Mitte eines Teils (transform-box: fill-box)

const IDENTITY = [1, 0, 0, 1, 0, 0];
const multiply = (m, n) => [
  m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1],
  m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3],
  m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5],
];
const apply = (m, [x, y]) => [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]];

function parseTransform(text) {
  let m = IDENTITY;
  for (const [, fn, raw] of String(text || "").matchAll(/(\w+)\(([^)]*)\)/g)) {
    const a = raw.split(/[\s,]+/).filter(Boolean).map(Number);
    if (fn === "translate") m = multiply(m, [1, 0, 0, 1, a[0], a[1] || 0]);
    else if (fn === "scale") m = multiply(m, [a[0], 0, 0, a.length > 1 ? a[1] : a[0], 0, 0]);
    else if (fn === "rotate") {
      const r = (a[0] * Math.PI) / 180;
      const rot = [Math.cos(r), Math.sin(r), -Math.sin(r), Math.cos(r), 0, 0];
      if (a.length === 3) m = multiply(multiply(multiply(m, [1, 0, 0, 1, a[1], a[2]]), rot), [1, 0, 0, 1, -a[1], -a[2]]);
      else m = multiply(m, rot);
    } else if (fn === "matrix") m = multiply(m, a);
    else throw new Error(`transform „${fn}“ kennt die App nicht`);
  }
  return m;
}

function numbersOf(text) {
  return (String(text).match(/-?\d*\.?\d+(?:e-?\d+)?/g) || []).map(Number);
}

/** Alle Punkte eines Pfads (Endpunkte und Kontrollpunkte) - für die Mitte genau genug. */
function pathPoints(d) {
  const points = [];
  let x = 0;
  let y = 0;
  let sx = 0;
  let sy = 0;
  for (const [, cmd, raw] of String(d).matchAll(/([MmLlHhVvCcSsQqTtAaZz])([^MmLlHhVvCcSsQqTtAaZz]*)/g)) {
    const a = numbersOf(raw);
    const rel = cmd === cmd.toLowerCase();
    const C = cmd.toUpperCase();
    if (C === "Z") {
      x = sx;
      y = sy;
      continue;
    }
    const size = { M: 2, L: 2, H: 1, V: 1, C: 6, S: 4, Q: 4, T: 2, A: 7 }[C];
    for (let i = 0; i + size <= a.length; i += size) {
      const seg = a.slice(i, i + size);
      if (C === "H") x = rel ? x + seg[0] : seg[0];
      else if (C === "V") y = rel ? y + seg[0] : seg[0];
      else if (C === "A") {
        x = rel ? x + seg[5] : seg[5];
        y = rel ? y + seg[6] : seg[6];
      } else {
        for (let k = 0; k < size; k += 2) {
          const px = rel ? x + seg[k] : seg[k];
          const py = rel ? y + seg[k + 1] : seg[k + 1];
          if (k < size - 2) points.push([px, py]);
          else {
            x = px;
            y = py;
          }
        }
      }
      points.push([x, y]);
      if (C === "M" && i === 0) {
        sx = x;
        sy = y;
      }
    }
  }
  return points;
}

function shapePoints(tag, a) {
  const n = (key, fallback = 0) => (a[key] === undefined ? fallback : Number(a[key]));
  switch (tag) {
    case "circle":
      return [[n("cx") - n("r"), n("cy") - n("r")], [n("cx") + n("r"), n("cy") + n("r")]];
    case "ellipse": {
      const rx = n("rx");
      const ry = n("ry");
      return [[n("cx") - rx, n("cy") - ry], [n("cx") + rx, n("cy") - ry], [n("cx") - rx, n("cy") + ry], [n("cx") + rx, n("cy") + ry]];
    }
    case "rect":
      return [[n("x"), n("y")], [n("x") + n("width"), n("y")], [n("x"), n("y") + n("height")], [n("x") + n("width"), n("y") + n("height")]];
    case "line":
      return [[n("x1"), n("y1")], [n("x2"), n("y2")]];
    case "polygon":
    case "polyline": {
      const v = numbersOf(a.points);
      const out = [];
      for (let i = 0; i + 1 < v.length; i += 2) out.push([v[i], v[i + 1]]);
      return out;
    }
    case "path":
      return pathPoints(a.d);
    case "text": {
      const size = n("fontSize", 6);
      const x = n("x");
      const y = n("y");
      return [[x - size, y - size], [x + size, y]];
    }
    default:
      return [];
  }
}

function collect(nodes, matrix, out) {
  for (const node of nodes) {
    if (typeof node === "string") continue;
    const [tag, attrs, children = []] = node;
    if (tag === "defs" || tag === "clipPath" || tag === "linearGradient" || tag === "radialGradient") continue;
    const own = tag === "move" || tag === "tap" ? attrs.attrs || {} : attrs;
    const m = own.transform ? multiply(matrix, parseTransform(own.transform)) : matrix;
    for (const point of shapePoints(tag, own)) out.push(apply(m, point));
    collect(children, m, out);
  }
}

const r2 = (v) => Math.round(v * 100) / 100;

/** Mitte und Größe der Teile ([cx, cy, w, h]) im eigenen Raster - wie transform-box: fill-box im Web. */
function bounds(nodes) {
  const points = [];
  collect(nodes, IDENTITY, points);
  if (!points.length) return null;
  const xs = points.map((p) => p[0]);
  const ys = points.map((p) => p[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  return [r2((x0 + x1) / 2), r2((y0 + y1) / 2), r2(x1 - x0), r2(y1 - y0)];
}

// ------------------------------------------------------------------ Bewegungen aus scenes.css

const MS_STEP = 240; // --tls-motion-mid

function parseEasing(raw, easings) {
  const text = raw.trim();
  const named = /^var\((--[\w-]+)\)$/.exec(text);
  if (named) {
    if (!easings[named[1]]) throw new Error(`scenes.css: Verlauf ${named[1]} unbekannt`);
    return easings[named[1]];
  }
  if (text === "linear") return "linear";
  const steps = /^steps\((\d+)\)$/.exec(text);
  if (steps) return ["steps", Number(steps[1])];
  const bezier = /^cubic-bezier\(([^)]*)\)$/.exec(text);
  if (bezier) return bezier[1].split(",").map(Number);
  throw new Error(`scenes.css: Verlauf „${text}“ kennt die App nicht`);
}

/** Ein Wert in einer Bewegung: Zahl oder ["var", name, vorgabe, faktor]. */
function parseValue(raw) {
  const text = raw.trim();
  const calc = /^calc\((.*)\s\*\s(-?[\d.]+)\)$/.exec(text);
  if (calc) {
    const inner = parseValue(calc[1]);
    const factor = Number(calc[2]);
    return typeof inner === "number" ? inner * factor : ["var", inner[1], inner[2], inner[3] * factor];
  }
  const ref = /^var\(--([\w-]+),\s*(-?[\d.]+)(?:px|deg)?\)$/.exec(text);
  if (ref) return ["var", ref[1], Number(ref[2]), 1];
  const plain = /^(-?[\d.]+)(?:px|deg)?$/.exec(text);
  if (plain) return Number(plain[1]);
  throw new Error(`scenes.css: Wert „${text}“ kennt die App nicht`);
}

function splitArgs(text) {
  const out = [];
  let depth = 0;
  let cur = "";
  for (const ch of text) {
    if (ch === "(") depth += 1;
    if (ch === ")") depth -= 1;
    if (ch === "," && depth === 0) {
      out.push(cur);
      cur = "";
    } else cur += ch;
  }
  out.push(cur);
  return out.map((part) => part.trim()).filter(Boolean);
}

/** `transform: …` als {tx, ty, r, sx, sy}. */
function parseTransformCss(text) {
  const out = {};
  const re = /(translateX|translateY|translate|rotate|scaleX|scaleY|scale)\(((?:[^()]|\((?:[^()]|\([^()]*\))*\))*)\)/g;
  let match;
  let rest = text;
  while ((match = re.exec(text))) {
    const [, fn, raw] = match;
    rest = rest.replace(match[0], "");
    const args = splitArgs(raw).map(parseValue);
    if (fn === "translate") {
      out.tx = args[0];
      out.ty = args.length > 1 ? args[1] : 0;
    } else if (fn === "translateX") out.tx = args[0];
    else if (fn === "translateY") out.ty = args[0];
    else if (fn === "rotate") out.r = args[0];
    else if (fn === "scale") {
      out.sx = args[0];
      out.sy = args.length > 1 ? args[1] : args[0];
    } else if (fn === "scaleX") out.sx = args[0];
    else if (fn === "scaleY") out.sy = args[0];
  }
  if (rest.trim() && rest.trim() !== "none") throw new Error(`scenes.css: transform „${text}“ kennt die App nicht`);
  return out;
}

function parseDecls(body) {
  const out = {};
  for (const decl of body.split(";")) {
    const idx = decl.indexOf(":");
    if (idx < 0) continue;
    const name = decl.slice(0, idx).trim();
    const value = decl.slice(idx + 1).trim();
    if (name === "opacity") out.o = parseValue(value);
    else if (name === "transform") Object.assign(out, parseTransformCss(value));
  }
  return out;
}

function parseKeyframes(css, prefix = "sc") {
  const frames = {};
  const re = new RegExp(`@keyframes tls-${prefix}-([\\w-]+)\\s*\\{((?:[^{}]|\\{[^{}]*\\})*)\\}`, "g");
  for (const m of css.matchAll(re)) {
    const stops = [];
    for (const s of m[2].matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
      const values = parseDecls(s[2]);
      for (const at of s[1].split(",")) {
        const key = at.trim();
        const pct = key === "from" ? 0 : key === "to" ? 100 : Number(key.replace("%", ""));
        stops.push([pct / 100, values]);
      }
    }
    stops.sort((a, b) => a[0] - b[0]);
    frames[m[1]] = stops;
  }
  return frames;
}

/**
 * Alle Bewegungen der Szenen (tls-sc-…) aus scenes.css: Dauer und Verzögerung als Vielfache von 240 ms (Vorgabe, wenn
 * das Teil keine eigene hat), Verlauf, ob sie hin und her läuft, die Stationen und das Ruhebild ohne Bewegung.
 */
function parseMotions(css, easings) {
  const frames = parseKeyframes(css);
  const motions = {};
  const re = /^\.tls-badge--animate \.tls-sc-([\w-]+) \{ (?:opacity: 1; )?animation: tls-sc-([\w-]+) calc\(var\(--tls-motion-mid\) \* var\(--d, ([\d.]+)\)\) (.+?)(?: calc\(var\(--tls-motion-mid\) \* var\(--w, 0\)\))? infinite( alternate)?; \}$/gm;
  for (const m of css.matchAll(re)) {
    const [, kind, frame, d, easing, alternate] = m;
    if (!frames[frame]) throw new Error(`scenes.css: @keyframes tls-sc-${frame} fehlt`);
    motions[kind] = { d: Number(d), ease: parseEasing(easing, easings), alt: Boolean(alternate), frames: frames[frame] };
  }
  // Ruhebilder: Regeln nur mit .tls-sc-… (ohne .tls-badge--…), z. B. „.tls-sc-twinkle { opacity: 0.6; }“.
  for (const m of css.matchAll(/^((?:\.tls-sc-[\w-]+(?:, )?)+) \{ ([^}]*) \}$/gm)) {
    const rest = parseDecls(m[2]);
    for (const sel of m[1].split(",")) {
      const kind = sel.trim().replace(".tls-sc-", "");
      if (!motions[kind]) continue;
      motions[kind].rest = { ...(motions[kind].rest || {}), ...rest };
    }
  }
  // Drehpunkt: Flammenzungen wachsen aus ihrem Fuß.
  for (const m of css.matchAll(/^\.tls-sc\.tls-sc-([\w-]+) \{ transform-origin: ([\d.]+)% ([\d.]+)%; \}$/gm)) {
    if (motions[m[1]]) motions[m[1]].at = [Number(m[2]) / 100, Number(m[3]) / 100];
  }
  if (!Object.keys(motions).length) throw new Error("scenes.css: keine Bewegungen gefunden");
  for (const motion of Object.values(motions)) {
    motion.tracks = tracks(motion.frames, motion.rest || {});
    // Bewegt die Animation transform, gilt das Ruhebild für transform nicht, solange sie läuft (wie in CSS).
    motion.tf = motion.frames.some(([, values]) => TRANSFORM_PROPS.some((key) => values[key] !== undefined));
    delete motion.frames;
  }
  return motions;
}

/**
 * Teil B3: was die Teile einer Blechplakette beim Antippen tun (tls-tp-… in scenes.css, nur solange sie angetippt ist).
 * Dauer in ms (Vielfache von --tls-motion-slow), Verzögerung je Teil (`w`) in Vielfachen von --tls-motion-fast, Verlauf,
 * Stationen und Ruhebild. Die Bewegung läuft einmal und hält Anfang und Ende („both“).
 */
function parseTapMotions(css, easings, steps) {
  const frames = parseKeyframes(css, "tp");
  const motions = {};
  const re = /^\[data-tapped\] \.tls-tp-([\w-]+) \{ animation: tls-tp-([\w-]+) calc\(var\(--tls-motion-slow\) \* ([\d.]+)\) (.+?) calc\(var\(--tls-motion-fast\) \* var\(--tw, 0\)\) both; \}$/gm;
  for (const m of css.matchAll(re)) {
    const [, kind, frame, n, easing] = m;
    if (!frames[frame]) throw new Error(`scenes.css: @keyframes tls-tp-${frame} fehlt`);
    motions[kind] = { ms: Math.round(Number(n) * steps.slow), ease: parseEasing(easing, easings), frames: frames[frame] };
  }
  for (const m of css.matchAll(/^((?:\.tls-tp-[\w-]+(?:, )?)+) \{ ([^}]*) \}$/gm)) {
    const rest = parseDecls(m[2]);
    for (const sel of m[1].split(",")) {
      const kind = sel.trim().replace(".tls-tp-", "");
      if (motions[kind]) motions[kind].rest = { ...(motions[kind].rest || {}), ...rest };
    }
  }
  if (!Object.keys(motions).length) throw new Error("scenes.css: keine Bewegungen beim Antippen gefunden");
  for (const motion of Object.values(motions)) {
    motion.tracks = tracks(motion.frames, motion.rest || {});
    motion.tf = motion.frames.some(([, values]) => TRANSFORM_PROPS.some((key) => values[key] !== undefined));
    delete motion.frames;
  }
  return motions;
}

/**
 * Teil B3b: die Bewegungen der kleinen Bilder beim Antippen (.tls-scene-fx--… in scenes.css): Dauer in ms, Verlauf,
 * Stationen und - falls gesetzt - der Drehpunkt. Verzögerung je Bild (`i`) in Vielfachen von --tls-motion-fast.
 */
function parseFxMotions(css, easings, steps) {
  const frames = parseKeyframes(css, "scene");
  const motions = {};
  const re = /^\.tls-scene-fx--([\w-]+) \{ (?:transform-origin: ([\d.]+)% ([\d.]+)%; )?animation: tls-scene-([\w-]+) calc\(var\(--tls-motion-slow\) \* ([\d.]+)\) (.+?) calc\(var\(--tls-motion-fast\) \* var\(--i, 0\)\) both; \}$/gm;
  for (const m of css.matchAll(re)) {
    const [, kind, ox, oy, frame, n, easing] = m;
    if (!frames[frame]) throw new Error(`scenes.css: @keyframes tls-scene-${frame} fehlt`);
    const motion = { ms: Math.round(Number(n) * steps.slow), ease: parseEasing(easing, easings), tracks: tracks(frames[frame], { o: 0 }) };
    if (ox !== undefined) motion.at = [Number(ox) / 100, Number(oy) / 100];
    motions[kind] = motion;
  }
  if (!Object.keys(motions).length) throw new Error("scenes.css: keine Bilder beim Antippen gefunden");
  return motions;
}

/**
 * Teil B3b: was beim Antippen aus einer Szene, einem Wappen oder einer Plakette herausfliegt (`burst` in sets/*.jsx): Art
 * und Zahl der Teilchen, Farben und die eigenen kleinen Bilder (SVG-Text, gleiche Bilder nur einmal in FX_SVGS).
 */
function parseBursts(fxMotions) {
  const codes = JSON.parse(read(path.join(SCENES, "sceneCodes.json")));
  const svgs = [];
  const svgIndex = new Map();
  const bursts = {};
  for (const kind of ["secret", "legendary", "negative"]) {
    for (const id of [...new Set(Object.values(codes[kind] || {}))].sort()) {
      const where = `sets/${id}.jsx`;
      const scene = loadModule(path.join(SCENES, "sets", `${id}.jsx`)).default;
      const burst = scene.burst || {};
      const fx = (burst.fx || []).map((item) => {
        if (!fxMotions[item.motion]) throw new Error(`${where}: Bild-Bewegung „${item.motion}“ kennt die App nicht`);
        const svg = String(item.svg || "");
        if (!svgIndex.has(svg)) {
          svgIndex.set(svg, svgs.length);
          svgs.push(svg);
        }
        const out = { motion: item.motion, svg: svgIndex.get(svg), w: item.w || 40, x: item.x || 0, y: item.y || 0, i: item.i || 0, c: item.c || null };
        if (item.dx != null) out.dx = item.dx;
        if (item.rotate) out.rotate = item.rotate;
        return out;
      });
      bursts[id] = { kind, parts: burst.parts || [], colors: burst.colors?.length ? burst.colors : ["#ffffff"], fx };
    }
  }
  return { bursts, svgs };
}

/** Ein Literal aus dem Web-Code (Klammern gezählt) als Wert - reine Daten und Ausdrücke aus dem eigenen Repo. */
function constLiteral(text, name, where) {
  const match = new RegExp(`^const ${name} = `, "m").exec(text);
  if (!match) throw new Error(`${where}: ${name} nicht gefunden`);
  let i = match.index + match[0].length;
  const start = i;
  let depth = 0;
  let quote = null;
  for (; i < text.length; i += 1) {
    const ch = text[i];
    if (quote) {
      if (ch === quote && text[i - 1] !== "\\") quote = null;
      continue;
    }
    if (ch === '"' || ch === "'" || ch === "`") quote = ch;
    else if (ch === "{" || ch === "[" || ch === "(") depth += 1;
    else if (ch === "}" || ch === "]" || ch === ")") {
      depth -= 1;
      if (depth === 0) break;
    }
  }
  return Function(`"use strict"; return (${text.slice(start, i + 1)});`)();
}

/**
 * Teil B3: wie eine Plakette beim Antippen als Ganzes wackelt (SHAKE_FRAMES in sceneBurst.js, Web Animations): Dauer in
 * ms und die Stationen. Stationen ohne `offset` verteilen sich gleichmäßig zwischen ihren Nachbarn, wie im Browser.
 */
function parseShakes(steps) {
  const text = read(path.join(SCENES, "sceneBurst.js"));
  const frames = constLiteral(text, "SHAKE_FRAMES", "sceneBurst.js");
  const lengths = constLiteral(text, "SHAKE_LENGTH", "sceneBurst.js");
  const out = {};
  for (const [name, list] of Object.entries(frames)) {
    const at = list.map((frame, i) => (frame.offset !== undefined ? frame.offset : i === 0 ? 0 : i === list.length - 1 ? 1 : null));
    for (let i = 1; i < at.length; i += 1) {
      if (at[i] !== null) continue;
      let j = i;
      while (at[j] === null) j += 1;
      const from = at[i - 1];
      for (let k = i; k < j; k += 1) at[k] = from + ((at[j] - from) * (k - i + 1)) / (j - i + 1);
    }
    const stops = list.map((frame, i) => [at[i], frame.transform === "none" ? {} : parseTransformCss(frame.transform)]);
    // Jede Station setzt das ganze transform - auch „none“ (alles auf null).
    const full = stops.map(([pos, values]) => [pos, { tx: 0, ...values }]);
    if (!lengths[name]) throw new Error(`sceneBurst.js: SHAKE_LENGTH.${name} fehlt`);
    out[name] = { ms: Math.round(lengths[name] * steps.slow), tracks: tracks(full, {}) };
  }
  return out;
}

const IDENTITY_VALUES = { o: 1, tx: 0, ty: 0, r: 0, sx: 1, sy: 1 };
const TRANSFORM_PROPS = ["tx", "ty", "r", "sx", "sy"];

/**
 * Die Stationen je Eigenschaft (wie CSS sie rechnet): fehlt eine Eigenschaft in einer Station, wird zwischen den
 * Nachbarn gerechnet; fehlt sie bei 0 % oder 100 %, gilt der Wert ohne Bewegung (Ruhebild, sonst keine Verschiebung).
 */
function tracks(frames, rest) {
  const out = {};
  for (const prop of Object.keys(IDENTITY_VALUES)) {
    // Eine Station mit transform setzt alle Teile davon - was fehlt, steht dort auf „keine Verschiebung“.
    const has = (values) => values[prop] !== undefined || (prop !== "o" && TRANSFORM_PROPS.some((key) => values[key] !== undefined));
    const stops = frames.filter(([, values]) => has(values)).map(([at, values]) => [at, values[prop] !== undefined ? values[prop] : IDENTITY_VALUES[prop]]);
    if (!stops.length) continue;
    if (prop !== "o" && stops.every(([, value]) => value === IDENTITY_VALUES[prop])) continue;
    const base = rest[prop] !== undefined ? rest[prop] : IDENTITY_VALUES[prop];
    if (stops[0][0] > 0) stops.unshift([0, base]);
    if (stops[stops.length - 1][0] < 1) stops.push([1, base]);
    out[prop] = stops;
  }
  return out;
}

function parseEasings() {
  const css = read(path.resolve(SCENES, "../../../index.css"));
  const easings = {};
  for (const m of css.matchAll(/^\s+(--tls-ease[\w-]*): cubic-bezier\(([^)]*)\);/gm)) {
    if (!easings[m[1]]) easings[m[1]] = m[2].split(",").map(Number);
  }
  const mid = /^\s+--tls-motion-mid: (\d+)ms;/m.exec(css);
  if (!mid || Number(mid[1]) !== MS_STEP) throw new Error(`index.css: --tls-motion-mid ist nicht ${MS_STEP} ms`);
  return easings;
}

/** --tls-motion-fast und --tls-motion-slow in ms (Teil B3: Antippen einer Plakette). */
function parseSteps() {
  const css = read(path.resolve(SCENES, "../../../index.css"));
  const get = (name) => {
    const hit = new RegExp(`^\\s+--tls-motion-${name}: (\\d+)ms;`, "m").exec(css);
    if (!hit) throw new Error(`index.css: --tls-motion-${name} fehlt`);
    return Number(hit[1]);
  };
  return { fast: get("fast"), slow: get("slow") };
}

// ------------------------------------------------------------------ Wappen

const MARK_VARIANTS = [["", null, null], ["y", "@Y@", null], ["a", null, "@A@"], ["ya", "@Y@", "@A@"]];

/** Die Zeichen im Band: je nachdem, ob Jahr der Saison (`y`) und Jahr der Vergabe (`a`) bekannt sind (Platzhalter @Y@, @A@). */
function markVariants(crest, where) {
  const out = {};
  for (const [key, year, awardYear] of MARK_VARIANTS) out[key] = kids(flat([crest.Mark({ year, awardYear })]), `${where} Mark`);
  return out;
}

function parseCrests() {
  const codes = JSON.parse(read(path.join(SCENES, "sceneCodes.json")));
  const art = loadModule(path.join(SCENES, "SceneArt.jsx"));
  const ids = Object.values(codes.legendary || {}).sort();
  if (!ids.length) throw new Error("sceneCodes.json: keine Wappen gefunden");
  const crests = {};
  for (const id of ids) {
    const where = `sets/${id}.jsx`;
    const crest = loadModule(path.join(SCENES, "sets", `${id}.jsx`)).default;
    if (!crest || crest.kind !== "legendary") throw new Error(`${where}: kein Wappen`);
    const slot = { ...crest, Mark: () => h(MARK_SLOT, null) };
    const medal = kids(flat([art.LegendMedal({ uid: UID, crest: slot, year: null, awardYear: null })]), where);
    const emblem = toNode(art.CrestEmblem({ crest, size: 72 }), `${where} CrestEmblem`);
    crests[id] = { medal, mark: markVariants(crest, where), emblem: { viewBox: emblem[1].viewBox, nodes: emblem[2] } };
  }
  return crests;
}

// ------------------------------------------------------------------ Geheime Szenen und Siegel (Teil B2)

/** Geheim, gefunden: Runenring, dunkles Glas mit der eigenen Szene, Glanz - SecretMedal im Web, je scene_id. */
function parseSecrets() {
  const codes = JSON.parse(read(path.join(SCENES, "sceneCodes.json")));
  const art = loadModule(path.join(SCENES, "SceneArt.jsx"));
  const ids = Object.values(codes.secret || {}).sort();
  if (!ids.length) throw new Error("sceneCodes.json: keine geheimen Szenen gefunden");
  const secrets = {};
  for (const id of ids) {
    const where = `sets/${id}.jsx`;
    const scene = loadModule(path.join(SCENES, "sets", `${id}.jsx`)).default;
    if (!scene || scene.kind !== "secret") throw new Error(`${where}: keine geheime Szene`);
    secrets[id] = { medal: kids(flat([art.SecretMedal({ uid: UID, scene })]), where) };
  }
  return secrets;
}

/**
 * Negativ und Fun (Teil B3): keine Medaille, sondern eine verbeulte Blechplakette mit eigener Szene - PlaqueMedal im Web, je
 * scene_id der Stufe - und wie sie beim Antippen wackelt (`burst.shake`, sonst „wobble“).
 */
function parsePlaques(shakes) {
  const codes = JSON.parse(read(path.join(SCENES, "sceneCodes.json")));
  const art = loadModule(path.join(SCENES, "SceneArt.jsx"));
  const ids = [...new Set(Object.values(codes.negative || {}))].sort();
  if (!ids.length) throw new Error("sceneCodes.json: keine Plaketten gefunden");
  const plaques = {};
  for (const id of ids) {
    const where = `sets/${id}.jsx`;
    const scene = loadModule(path.join(SCENES, "sets", `${id}.jsx`)).default;
    if (!scene || scene.kind !== "negative") throw new Error(`${where}: keine Plakette`);
    const shake = scene.burst?.shake && shakes[scene.burst.shake] ? scene.burst.shake : "wobble";
    plaques[id] = { medal: kids(flat([art.PlaqueMedal({ uid: UID, scene })]), where), shake };
  }
  return plaques;
}

/** Geheim, noch nicht gefunden: das violette Wachssiegel mit Fragezeichen - ohne jeden Hinweis auf den Erfolg. */
function parseSeal() {
  const art = loadModule(path.join(SCENES, "SceneArt.jsx"));
  return kids(flat([art.SealMedal({ uid: UID })]), "SceneArt.jsx SealMedal");
}

// ------------------------------------------------------------------ Gemeinsame Teile

/**
 * Teile, die mehrfach vorkommen (Verläufe, Rand, Glanz, Sterne, das Wappen in Medaille und Banner …), stehen nur einmal in
 * SCENE_PARTS; an ihrer Stelle steht ["@", nummer]. Das halbiert die Datei, ohne etwas am Bild zu ändern.
 */
function share(groups) {
  const count = new Map();
  const walk = (node) => {
    if (typeof node === "string") return;
    const key = JSON.stringify(node);
    count.set(key, (count.get(key) || 0) + 1);
    (node[2] || []).forEach(walk);
  };
  groups.forEach((nodes) => nodes.forEach(walk));
  const parts = [];
  const index = new Map();
  const intern = (node) => {
    if (typeof node === "string") return node;
    const key = JSON.stringify(node);
    if (index.has(key)) return ["@", index.get(key)];
    const out = node[2] ? [node[0], node[1], node[2].map(intern)] : node;
    if (count.get(key) > 1 && key.length > 40) {
      index.set(key, parts.length);
      parts.push(out);
      return ["@", index.get(key)];
    }
    return out;
  };
  return { parts, intern: (nodes) => nodes.map(intern) };
}

function build() {
  const easings = parseEasings();
  const motions = parseMotions(read(path.join(SCENES, "scenes.css")), easings);
  const raw = parseCrests();
  const rawSecrets = parseSecrets();
  const rawSeal = parseSeal();
  const steps = parseSteps();
  const tapMotions = parseTapMotions(read(path.join(SCENES, "scenes.css")), easings, steps);
  const shakes = parseShakes(steps);
  const rawPlaques = parsePlaques(shakes);
  const fxMotions = parseFxMotions(read(path.join(SCENES, "scenes.css")), easings, steps);
  const { bursts, svgs } = parseBursts(fxMotions);
  const burstText = read(path.join(SCENES, "sceneBurst.js"));
  const reach = constLiteral(burstText.replace("export const REACH = Object.freeze(", "const REACH = ("), "REACH", "sceneBurst.js");
  const more = constLiteral(burstText, "MORE", "sceneBurst.js");
  const slowness = constLiteral(burstText, "SLOW", "sceneBurst.js");
  const shared = share([
    ...Object.values(raw).flatMap((crest) => [crest.medal, crest.emblem.nodes, ...Object.values(crest.mark)]),
    ...Object.values(rawSecrets).map((secret) => secret.medal),
    rawSeal,
    ...Object.values(rawPlaques).map((plaque) => plaque.medal),
  ]);
  const plaques = {};
  for (const [id, plaque] of Object.entries(rawPlaques)) plaques[id] = { medal: shared.intern(plaque.medal), shake: plaque.shake };
  const secrets = {};
  for (const [id, secret] of Object.entries(rawSecrets)) secrets[id] = { medal: shared.intern(secret.medal) };
  const seal = shared.intern(rawSeal);
  const crests = {};
  for (const [id, crest] of Object.entries(raw)) {
    const mark = {};
    for (const [key, nodes] of Object.entries(crest.mark)) mark[key] = shared.intern(nodes);
    crests[id] = { medal: shared.intern(crest.medal), mark, emblem: { viewBox: crest.emblem.viewBox, nodes: shared.intern(crest.emblem.nodes) } };
  }
  const json = (value) => JSON.stringify(value);
  const lines = [
    "// Erzeugt von scripts/sync-badge-art.js (scene-art.js) aus frontend/src/components/achievements/scenes – nicht von Hand ändern.",
    "// Erfolge neu, Stufe 4 Teil B (#2742): Wappen der legendären Erfolge, Szenen der geheimen, das Siegel und die",
    "// Bewegungen der Szenen wie im Web.",
    "",
    "export type SceneValue = number | [\"var\", string, number, number];",
    "export type SceneFrame = { o?: SceneValue; tx?: SceneValue; ty?: SceneValue; r?: SceneValue; sx?: SceneValue; sy?: SceneValue };",
    "export type SceneTrack = Array<[number, SceneValue]>;",
    "export type SceneMotion = { d: number; ease: \"linear\" | [\"steps\", number] | number[]; alt: boolean; tracks: Partial<Record<keyof SceneFrame, SceneTrack>>; rest?: SceneFrame; at?: [number, number]; tf: boolean };",
    "export type SceneMove = { kind: string; d?: number; w?: number; origin?: number[]; box?: number[]; vars?: Record<string, number>; attrs?: Record<string, string | number> };",
    "export type SceneNode = string | [\"@\", number] | [string, Record<string, any>, SceneNode[]?];",
    "export type Crest = { medal: SceneNode[]; mark: Record<string, SceneNode[]>; emblem: { viewBox: string; nodes: SceneNode[] } };",
    "export type Secret = { medal: SceneNode[] };",
    "export type Plaque = { medal: SceneNode[]; shake: string };",
    "export type TapMotion = { ms: number; ease: SceneMotion[\"ease\"]; tracks: SceneMotion[\"tracks\"]; rest?: SceneFrame; tf: boolean };",
    "export type PlaqueShake = { ms: number; tracks: SceneMotion[\"tracks\"] };",
    "",
    `export const SCENE_UID = ${json(UID)};`,
    `export const SCENE_STEP_MS = ${MS_STEP};`,
    "",
    "export const SCENE_PARTS: SceneNode[] = [",
    ...shared.parts.map((part) => `  ${json(part)},`),
    "];",
    "",
    "export const SCENE_MOTIONS: Record<string, SceneMotion> = {",
    ...Object.entries(motions).map(([key, motion]) => `  ${json(key)}: ${json(motion)},`),
    "};",
    "",
    "export const CRESTS: Record<string, Crest> = {",
    ...Object.entries(crests).map(([key, crest]) => `  ${json(key)}: ${json(crest)},`),
    "};",
    "",
    "export const SECRETS: Record<string, Secret> = {",
    ...Object.entries(secrets).map(([key, secret]) => `  ${json(key)}: ${json(secret)},`),
    "};",
    "",
    `export const SEAL: SceneNode[] = ${json(seal)};`,
    "",
    `export const SCENE_FAST_MS = ${steps.fast};`,
    "",
    "export const TAP_MOTIONS: Record<string, TapMotion> = {",
    ...Object.entries(tapMotions).map(([key, motion]) => `  ${json(key)}: ${json(motion)},`),
    "};",
    "",
    "export const PLAQUE_SHAKES: Record<string, PlaqueShake> = {",
    ...Object.entries(shakes).map(([key, shake]) => `  ${json(key)}: ${json(shake)},`),
    "};",
    "",
    "// Teil B3b: was beim Antippen herausfliegt - Bewegungen der Bilder, die Bilder selbst und je Szene Teilchen und Bilder.",
    "export type FxMotion = { ms: number; ease: SceneMotion[\"ease\"]; tracks: SceneMotion[\"tracks\"]; at?: [number, number] };",
    "export type SceneFx = { motion: string; svg: number; w: number; x: number; y: number; i: number; c: string | null; dx?: number; rotate?: number };",
    "export type SceneBurst = { kind: \"secret\" | \"legendary\" | \"negative\"; parts: Array<[string, number]>; colors: string[]; fx: SceneFx[] };",
    "export const FX_MOTIONS: Record<string, FxMotion> = {",
    ...Object.entries(fxMotions).map(([key, motion]) => `  ${json(key)}: ${json(motion)},`),
    "};",
    "",
    "export const FX_SVGS: string[] = [",
    ...svgs.map((svg) => `  ${json(svg)},`),
    "];",
    "",
    "export const SCENE_BURSTS: Record<string, SceneBurst> = {",
    ...Object.entries(bursts).map(([key, burst]) => `  ${json(key)}: ${json(burst)},`),
    "};",
    "",
    `export const BURST_REACH: Record<string, number> = ${json(reach)};`,
    `export const BURST_MORE: Record<string, number> = ${json(more)};`,
    `export const BURST_SLOW: Record<string, number> = ${json(slowness)};`,
    "",
    "export const PLAQUES: Record<string, Plaque> = {",
    ...Object.entries(plaques).map(([key, plaque]) => `  ${json(key)}: ${json(plaque)},`),
    "};",
    "",
  ];
  return lines.join("\n");
}

const OUT = path.resolve(__dirname, "../src/achievements/sceneArt.generated.ts");

/** Ein Baustein des Webs, wie er ist - für Tests, die App und Web vergleichen. */
function webSet(id) {
  return loadModule(path.join(SCENES, "sets", `${id}.jsx`)).default;
}

module.exports = { build, OUT, SCENES, webSet };
