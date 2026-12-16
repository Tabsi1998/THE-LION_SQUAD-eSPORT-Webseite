import { useEffect, useMemo, useRef, useState } from "react";
import { levelFrameConfig } from "@/components/tls/LevelAvatarFrame";
import { frameSources } from "@/lib/loewenRang";
import "./loewenSchmiede.css";
import { CALM_DURATION, SPARK_COUNT, forgeDuration, forgeFrame, forgeRenderer } from "@/lib/loewenSchmiede";

/* Rang-Aufstieg mit Schmieden (#2755, Drehbuch in docs/entwicklung/loewen-rang-2755.md): Vorspannung, Höhepunkt
   (Lichtring, Shader schmiedet den neuen Rahmen von unten nach oben, ab Rang 7 Stoß, ab Rang 9 Anhalten und Strahlen),
   Enthüllung (Feder, Text gestaffelt, Löwenkönig Buchstabe für Buchstabe), Nachklang (Glanz).
   Die Zeremonie lädt diese Datei erst beim Rangwechsel (eigener Chunk) - das Start-Bundle wächst nicht.
   Jedes Bild wird nur über transform und opacity bewegt; die Werte rechnet lib/loewenSchmiede.js, React rendert dabei
   nicht neu. Ohne WebGL (oder wenn der Shader nicht baut) läuft der CSS-Wechsel, mit „Bewegung reduzieren“ eine
   Überblendung von 400 ms. */

/** Wo die Grafik eines Rahmens in der Fläche `box` liegt (px): links, oben, Kantenlänge. */
export function artBox(cfg, box) {
  const size = cfg.fit.photo * cfg.scale * box;
  const cx = (cfg.fit.left + cfg.fit.photo / 2) * box + cfg.ox * cfg.fit.photo * box;
  const cy = (cfg.fit.top + cfg.fit.photo / 2) * box + cfg.oy * cfg.fit.photo * box;
  return { left: cx - size / 2, top: cy - size / 2, size };
}

async function loadImage(src) {
  const img = new Image();
  img.decoding = "async";
  img.src = src;
  if (typeof img.decode === "function") await img.decode();
  else await new Promise((ok, fail) => { img.onload = ok; img.onerror = fail; });
  return img;
}

function hasWebGL() {
  try {
    return typeof window !== "undefined" && "WebGLRenderingContext" in window && !/jsdom/i.test(navigator.userAgent || "");
  } catch { return false; }
}

const px = (value) => `${value.toFixed(1)}px`;

export default function LoewenSchmiede({ from, to, reduced = false, box: boxProp = 200, children, onFinish }) {
  const oldCfg = useMemo(() => levelFrameConfig(from), [from]);
  const newCfg = useMemo(() => levelFrameConfig(to), [to]);
  const box = Math.round(boxProp);
  const oldArt = artBox(oldCfg, box);
  const newArt = artBox(newCfg, box);
  const dpr = typeof window !== "undefined" ? Math.min(2, window.devicePixelRatio || 1) : 1;
  const oldSrc = frameSources(oldCfg.key, oldArt.size * dpr).mask;
  const newSrc = frameSources(newCfg.key, newArt.size * dpr).mask;
  const letters = useMemo(() => (newCfg.rank >= 12 ? [...newCfg.name] : [newCfg.name]), [newCfg.rank, newCfg.name]);
  const [renderer, setRenderer] = useState(() => forgeRenderer({ reduced, webgl: false }));
  const host = useRef(null);
  const onFinishRef = useRef(onFinish);
  useEffect(() => { onFinishRef.current = onFinish; }, [onFinish]);

  useEffect(() => {
    const root = host.current;
    if (!root) return undefined;
    const q = (name) => root.querySelector(`[data-forge="${name}"]`);
    const layers = {
      cam: q("cam"), dim: q("dim"), glow: q("glow"), old: q("old"), fresh: q("new"), canvas: q("gl"), sheen: q("sheen"),
      ring: q("ring"), shock: q("shock"), rays: q("rays"), kicker: q("kicker"), meta: q("meta"),
      sparks: [...root.querySelectorAll("[data-forge='spark']")],
      letters: [...root.querySelectorAll("[data-forge='letter']")],
    };
    let raf = 0;
    let forge = null;
    let cancelled = false;
    let mode = forgeRenderer({ reduced, webgl: hasWebGL() });

    const apply = (f) => {
      const set = (el, opacity, transform) => {
        if (!el) return;
        el.style.opacity = opacity.toFixed(3);
        if (transform !== undefined) el.style.transform = transform;
      };
      set(layers.old, f.old, f.calm ? undefined : `scale(${f.oldScale.toFixed(4)})`);
      set(layers.fresh, f.fresh, f.calm ? undefined : `scale(${f.freshScale.toFixed(4)})`);
      set(layers.canvas, f.gl);
      set(layers.kicker, f.kicker);
      set(layers.meta, f.meta);
      f.letters.forEach((l, i) => set(layers.letters[i], l.opacity, `translate3d(0, ${l.y.toFixed(1)}px, 0)`));
      root.style.setProperty("--forge-button", f.button.toFixed(3));
      if (f.calm) return;
      set(layers.cam, 1, `translate3d(${f.cam.x.toFixed(2)}px, ${f.cam.y.toFixed(2)}px, 0) scale(${f.cam.scale.toFixed(4)})`);
      set(layers.dim, f.dim);
      set(layers.glow, f.glow, `scale(${f.glowScale.toFixed(3)})`);
      set(layers.ring, f.ring, `scale(${f.ringScale.toFixed(3)})`);
      set(layers.shock, f.shock, `scale(${f.shockScale.toFixed(3)})`);
      set(layers.rays, f.rays, `translate(-50%, -50%) rotate(${f.rayTurn.toFixed(2)}deg) scale(${f.rayScale.toFixed(3)})`);
      set(layers.sheen, f.sheen);
      if (layers.sheen?.firstChild) layers.sheen.firstChild.style.transform = `translate3d(${(f.sheenAt / 2).toFixed(1)}%, 0, 0)`;
      f.sparks.forEach((s, i) => set(layers.sparks[i], s.opacity, `translate3d(${s.x.toFixed(1)}px, ${s.y.toFixed(1)}px, 0) scale(${s.scale.toFixed(2)})`));
    };

    const start = async () => {
      if (mode === "webgl") {
        try {
          // Bilder vorher dekodieren, sonst ruckelt der erste Bildwechsel. Die alte Grafik wird auf die Fläche der
          // neuen umgerechnet (anderes Loch, anderer Versatz), damit das Foto nicht springt.
          const [oldImg, newImg] = await Promise.all([loadImage(oldSrc), loadImage(newSrc)]);
          if (cancelled) return;
          const canvas = layers.canvas;
          const side = Math.max(1, Math.round(newArt.size * dpr));
          canvas.width = side;
          canvas.height = side;
          const k = side / newArt.size;
          const flat = (img, art) => {
            const off = document.createElement("canvas");
            off.width = side;
            off.height = side;
            off.getContext("2d").drawImage(img, (art.left - newArt.left) * k, (art.top - newArt.top) * k, art.size * k, art.size * k);
            return off;
          };
          const { createForge } = await import("./loewenSchmiedeGL");
          if (cancelled) return;
          forge = createForge(canvas, flat(oldImg, oldArt), flat(newImg, newArt), newCfg.tone);
        } catch {
          forge = null;
        }
        if (!forge) mode = "css";
      }
      if (cancelled) return;
      setRenderer(mode);
      root.dataset.renderer = mode;
      const duration = mode === "calm" ? CALM_DURATION : forgeDuration(newCfg.rank);
      const t0 = performance.now();
      const tick = (now) => {
        if (cancelled) return;
        const elapsed = now - t0;
        const t = Math.min(1, elapsed / duration);
        const f = forgeFrame(t, newCfg.rank, { renderer: mode, seconds: elapsed / 1000, box, letters: layers.letters.length });
        apply(f);
        if (forge && f.gl > 0) forge.draw(f.progress, elapsed / 1000);
        if (t < 1) { raf = requestAnimationFrame(tick); return; }
        forge?.done();
        forge = null;
        root.dataset.done = "1";
        onFinishRef.current?.();
      };
      apply(forgeFrame(0, newCfg.rank, { renderer: mode, box, letters: layers.letters.length }));
      raf = requestAnimationFrame(tick);
    };
    start();
    return () => {
      cancelled = true;
      cancelAnimationFrame(raf);
      forge?.done();
    };
    // Die Bühne läuft je Aufstieg genau einmal; die Geometrie hängt nur an den beiden Leveln und der Fläche.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [from, to, box, reduced]);

  const artStyle = (art) => ({ left: px(art.left), top: px(art.top), width: px(art.size), height: px(art.size) });
  const calm = renderer === "calm";
  return (
    <div
      ref={host}
      className={`tls-forge${calm ? " tls-forge--calm" : ""}`}
      style={{ "--forge-rc": newCfg.tone, "--forge-box": `${box}px`, "--forge-mask": `url("${newSrc}")` }}
      data-testid="loewen-forge"
      data-renderer={renderer}
      data-rank={newCfg.rank}
      data-from-rank={oldCfg.rank}
      data-duration={calm ? CALM_DURATION : forgeDuration(newCfg.rank)}
    >
      <div className="tls-forge__dim" data-forge="dim" aria-hidden="true" />
      <div className="tls-forge__rays" data-forge="rays" aria-hidden="true" />
      <div className="tls-forge__cam" data-forge="cam" aria-hidden="true">
        <div className="tls-forge__glow" data-forge="glow" />
        <div
          className="tls-forge__photo"
          style={{ left: px(newCfg.fit.left * box), top: px(newCfg.fit.top * box), width: px(newCfg.fit.photo * box), height: px(newCfg.fit.photo * box) }}
        >
          {children}
        </div>
        <span className="tls-forge__art" data-forge="old" style={artStyle(oldArt)}>
          <img src={oldSrc} alt="" width={Math.round(oldArt.size)} height={Math.round(oldArt.size)} draggable="false" decoding="async" />
        </span>
        <span className="tls-forge__art" data-forge="new" style={{ ...artStyle(newArt), opacity: 0 }}>
          <img src={newSrc} alt="" width={Math.round(newArt.size)} height={Math.round(newArt.size)} draggable="false" decoding="async" />
        </span>
        {!calm && <canvas className="tls-forge__gl" data-forge="gl" style={artStyle(newArt)} />}
        {!calm && <span className="tls-forge__sheen" data-forge="sheen" style={artStyle(newArt)}><i /></span>}
        <span className="tls-forge__ring" data-forge="ring" />
        <span className="tls-forge__shock" data-forge="shock" />
        {Array.from({ length: SPARK_COUNT }, (_, i) => <i key={i} className="tls-forge__spark" data-forge="spark" />)}
      </div>
      <div className="tls-forge__text">
        <div className="tls-forge__kicker" data-forge="kicker">Neuer Rang</div>
        <div className="tls-forge__name" aria-label={newCfg.name} data-testid="loewen-forge-name">
          {letters.map((ch, i) => <span key={i} data-forge="letter" aria-hidden="true">{ch}</span>)}
        </div>
        <div className="tls-forge__meta" data-forge="meta">Rang {newCfg.rank} · ab Level <span className="tabular-nums">{newCfg.from}</span></div>
      </div>
    </div>
  );
}
