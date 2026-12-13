import { useEffect, useMemo, useState } from "react";
import { Gem, Pause, Play, Sparkles, Volume2, VolumeX } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useReducedMotion } from "@/hooks/useLiveChanges";
import { Badge } from "@/components/achievements/Badge";
import { BADGE_ART_KEYS } from "@/components/achievements/badgeArt";
import { MATERIAL_LOOKS, MATERIAL_ORDER, medalTextColor } from "@/components/achievements/materials";
import { playMedalBurst } from "@/components/achievements/medalBurst";
import { loadScenesOf } from "@/components/achievements/scenes";
import { playSceneTap } from "@/components/achievements/scenes/sceneBurst";
import { api } from "@/lib/api";
import { CeremonyHost } from "@/components/achievements/ceremony/CeremonyHost";
import { createCeremonyQueue } from "@/components/achievements/ceremony/queue";
import { readSoundPrefs } from "@/components/achievements/ceremony/sounds";
import { SEQUENCE_KEYS, SEQUENCES } from "@/components/achievements/ceremony/select";
import { MAX_LEVEL, rankInfo } from "@/lib/loewenRang";

import { ROLE_COLORS } from "@/lib/categoryColors";
import { wordFor } from "@/lib/adminWords";
const previewQueue = createCeremonyQueue();
const CATEGORY_LABELS = { match: "Spielen", tournament: "Turnier", fastlap: "Fast Lap", season: "Saison", team: "Team", community: "Community", creator: "Streaming & Creator", profile: "Profil & Konto", club: "Verein", special: "Besonders", hidden: "Geheim" };
const SIZES = ["sm", "md", "lg", "xl", "hero"];
const ALL = "all";

// Ziel-Level der Level-Vorschau (#1456): jedes Level, das einen Rang beginnt, zeigt den Rangwechsel, die übrigen das
// Level im Rang; „prestige“ zeigt das Prestige (60 → 1 mit Stern).
export const PREVIEW_LEVELS = [...Array.from({ length: MAX_LEVEL - 1 }, (_, i) => i + 2), "prestige"];

/** Ein Level-Aufstieg für die Vorschau: von `level - 1` auf `level`, mit Titel-Banner beim Rangwechsel. */
export function sampleLevelUp(level) {
  if (level === "prestige" || !Number(level)) return { level: 1, previous: 60, title: rankInfo(1).name, titleChanged: true, prestige: 1, prestigeGained: true };
  const to = rankInfo(level);
  const from = rankInfo(Number(level) - 1);
  return { level: to.level, previous: from.level, title: to.name, titleChanged: to.rank !== from.rank, prestige: 0, prestigeGained: false };
}

// Die Sammel-Verleihung der Vorschau (#2740): so viele Erfolge, quer durch die Materialien - Legendär und Geheim dabei.
const STACK_LADDER = ["silver", "bronze", "legendary", "iron", "diamond", "wood", "hidden", "platinum", "gold"];
export const STACK_COUNTS = [2, 3, 5, 9];
const ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"];

// Ein Beispielpaket für die Zeremonie-Vorschau: Material, Kategorie und Ablauf frei kombinierbar. `reason` (#2740)
// schaltet die Zeile „Wofür“ dazu - ohne sie zeigt die Bühne, wie es bei Vergaben ohne Satz aussieht.
const PREVIEW_SCENES = { legendary: "sbee44c", hidden: "sfaa43d" };

export function sampleCeremony({ material, category, sequence, art, level = 10, count = 3, reason = true }) {
  const rank = MATERIAL_LOOKS[material]?.rank || 5;
  const make = (i, m = material) => ({
    code: `preview_${m}_${i}`, name: `Beispiel ${ROMAN[i] || i + 1}`, description: `So sieht ${MATERIAL_LOOKS[m].name} in „${wordFor(CATEGORY_LABELS, category)}“ aus.`,
    material: m, material_name: MATERIAL_LOOKS[m].name, rank: MATERIAL_LOOKS[m].rank, category: m === "hidden" ? "hidden" : category, icon: "trophy", art, group_name: wordFor(CATEGORY_LABELS, category), points: 10 * (MATERIAL_LOOKS[m].rank || rank), award_id: "vorschau", hidden: m === "hidden" || category === "hidden",
    ...(reason ? { reason_text: `Für ${[25, 100, 500][i % 3]} gespielte Matches – zuletzt beim Turnier „Winter Cup 2026“.` } : {}),
    // Stufe 3 (#2741): Legendär mit Wappen, Geheim mit Szene - über die neutrale Kennung (Ehrenlöwe, Schneeszene).
    ...(PREVIEW_SCENES[m] ? { scene_id: PREVIEW_SCENES[m], band_year: "2026", earned_at: "2027-01-01T00:00:30+01:00" } : {}),
  });
  if (sequence === "levelup") return { tiers: [], levelUp: sampleLevelUp(level) };
  if (sequence === "stack") {
    const ladder = [material, ...STACK_LADDER.filter((m) => m !== material)].slice(0, Math.max(2, Number(count) || 3));
    return { tiers: ladder.map((m, i) => make(i, m)) };
  }
  if (sequence === "diamond") return { tiers: [make(0, "diamond")] };
  if (sequence === "legendary") return { tiers: [make(0, "legendary")] };
  // Neuberechnung (#2340): neun nachgerechnete Stufen quer durch die Materialien.
  if (sequence === "recount") {
    const ladder = ["gold", "silver", "bronze", "iron", "wood", "platinum", "silver", "bronze", "wood"];
    return { tiers: ladder.map((m, i) => ({ ...make(0, m), code: `preview_recount_${i}`, name: `Nachgerechnet ${i + 1}` })), context: { recount: true } };
  }
  const context = { first: { firstEver: true }, group: { groupCompleted: "preview" }, category: { categoryCompleted: category } }[sequence] || {};
  return { tiers: [make(0)], context };
}

function Toggle({ on, onClick, testId, children, color = ROLE_COLORS.ok }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={on} data-testid={testId} className="inline-flex items-center gap-1 px-2.5 py-1.5 tls-type-label border rounded-sm" style={on ? { borderColor: `${color}99`, color } : { borderColor: "rgba(255,255,255,0.15)", color: "rgba(255,255,255,0.6)" }}>
      {children}
    </button>
  );
}

const SELECT = "bg-[#0A0A0A] border border-white/15 rounded-sm px-2 py-1.5 tls-type-label text-white/80";

/**
 * Szenen und Wappen zum Abnehmen (#2741): jede geheime Szene, das Siegel für Ungefundene und jedes legendäre Wappen -
 * antippen spielt die eigene Szene in der Ebene über der Seite. Die Verwaltung sieht alles, auch Ungefundenes.
 */
export function SceneGallery({ animate = true, initiallyOpen = false }) {
  // Erst auf Wunsch: 33 Szenen mit allen Ebenen sind viel für eine Seite, die meist für etwas anderes offen ist.
  const [open, setOpen] = useState(initiallyOpen);
  const [scenes, setScenes] = useState({ secret: [], legendary: [] });
  const [names, setNames] = useState({});
  useEffect(() => {
    if (!open) return undefined;
    let live = true;
    Promise.all([loadScenesOf("secret"), loadScenesOf("legendary")]).then(([secret, legendary]) => { if (live) setScenes({ secret, legendary }); });
    // Die Namen kommen aus der Verwaltung (sie sieht alles) - im Code der Szenen stehen sie bewusst nicht.
    api.get("/admin/achievements/groups").then((res) => {
      if (!live || !Array.isArray(res?.data)) return;
      setNames(Object.fromEntries(res.data.filter((g) => g.scene_id).map((g) => [g.scene_id, g.name])));
    // Bewusst still: ohne Namen steht an der Kachel nur die Art der Szene - die Vorschau bleibt bedienbar.
    }).catch(() => {});
    return () => { live = false; };
  }, [open]);
  if (!open) {
    return (
      <section className="mt-8 border border-white/10 rounded-sm bg-[#121212] p-5 flex flex-wrap items-center justify-between gap-3" data-testid="preview-scenes-closed">
        <div>
          <h2 className="tls-type-section">Szenen und Wappen</h2>
          <p className="tls-type-small text-white/60 mt-1">Jede geheime Szene, das Siegel für Ungefundene und jedes legendäre Wappen - zum Abnehmen.</p>
        </div>
        <button type="button" onClick={() => setOpen(true)} aria-expanded="false" data-testid="preview-scenes-open" className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-honor/60 text-honor tls-type-label rounded-sm hover:bg-honor/10">
          <Play className="w-3 h-3" /> Szenen und Wappen zeigen
        </button>
      </section>
    );
  }
  const rows = [
    { kind: "secret", title: "Geheime Szenen", material: "hidden", testId: "preview-scenes", tile: "preview-scene" },
    { kind: "legendary", title: "Legendäre Wappen", material: "legendary", testId: "preview-crests", tile: "preview-crest" },
  ];
  return (
    <>
      {rows.map((row) => {
        const list = scenes[row.kind];
        return (
          <section key={row.kind} className="mt-8 border border-white/10 rounded-sm bg-[#121212] p-5" data-testid={row.testId} data-count={list.length}>
            <div className="flex items-baseline justify-between gap-3 mb-4 flex-wrap">
              <h2 className="tls-type-section" style={{ color: medalTextColor(row.material) }}>{row.title}</h2>
              <span className="tls-type-label text-quiet">{list.length}{row.kind === "secret" ? " · dazu das Siegel" : ""} · antippen spielt die Szene</span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
              {list.map((scene) => {
                const name = names[scene.id] || (row.kind === "secret" ? "Geheime Szene" : "Legendäres Wappen");
                return (
                  <button
                    key={scene.id}
                    type="button"
                    onClick={(event) => playSceneTap(event.currentTarget, scene.id)}
                    aria-label={`${name} antippen`}
                    data-testid={`${row.tile}-${scene.id}`}
                    className="tls-medal-hover flex flex-col items-center gap-2 border border-white/10 rounded-sm bg-[#0F0F10] p-3 hover:border-white/25"
                  >
                    <Badge material={row.material} scene={scene.id} size="xl" animate={animate} title={name} year={row.kind === "legendary" ? "2026" : undefined} awardYear="2027" />
                    <span className="tls-type-label text-white/70 text-center">{name}</span>
                  </button>
                );
              })}
              {row.kind === "secret" && (
                <div className="flex flex-col items-center gap-2 border border-dashed border-[#A855F7]/40 rounded-sm bg-[#0F0A16] p-3 tls-seal-wake" data-testid="preview-seal">
                  <Badge material="hidden" earned={false} size="xl" title="Siegel für Ungefundene" />
                  <span className="tls-type-label text-white/70">Siegel · ???</span>
                </div>
              )}
            </div>
          </section>
        );
      })}
    </>
  );
}

/**
 * Blechplaketten zum Abnehmen (#2741, Teil B): jede Negativ- und Fun-Stufe mit ihrer eigenen Szene, nach Gruppen, mit Namen
 * aus der Verwaltung - antippen spielt das Wackeln und die eigene Antipp-Animation. Eingeklappt bis zum Öffnen.
 */
export function PlaqueGallery({ animate = true, initiallyOpen = false }) {
  const [open, setOpen] = useState(initiallyOpen);
  const [plaques, setPlaques] = useState([]);
  const [catalog, setCatalog] = useState({ tiers: [], groups: {} });
  useEffect(() => {
    if (!open) return undefined;
    let live = true;
    loadScenesOf("negative").then((list) => { if (live) setPlaques(list); });
    // Namen und Reihenfolge kommen aus der Verwaltung - im Code der Szenen stehen sie bewusst nicht.
    Promise.all([api.get("/admin/achievements/tiers"), api.get("/admin/achievements/groups")]).then(([tiers, groups]) => {
      if (!live) return;
      setCatalog({
        tiers: Array.isArray(tiers?.data) ? tiers.data.filter((t) => t.scene_id) : [],
        groups: Object.fromEntries((Array.isArray(groups?.data) ? groups.data : []).map((g) => [g.code, g.name])),
      });
    // Bewusst still: ohne Namen steht an der Kachel nur „Plakette“ - die Vorschau bleibt bedienbar.
    }).catch(() => {});
    return () => { live = false; };
  }, [open]);
  if (!open) {
    return (
      <section className="mt-8 border border-white/10 rounded-sm bg-[#121212] p-5 flex flex-wrap items-center justify-between gap-3" data-testid="preview-plaques-closed">
        <div>
          <h2 className="tls-type-section">Blechplaketten</h2>
          <p className="tls-type-small text-white/60 mt-1">Jede Negativ- und Fun-Stufe mit ihrer eigenen Szene - zum Abnehmen.</p>
        </div>
        <button type="button" onClick={() => setOpen(true)} aria-expanded="false" data-testid="preview-plaques-open" className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-honor/60 text-honor tls-type-label rounded-sm hover:bg-honor/10">
          <Play className="w-3 h-3" /> Plaketten zeigen
        </button>
      </section>
    );
  }
  const byScene = Object.fromEntries(catalog.tiers.map((tier, index) => [tier.scene_id, { tier, index }]));
  const sections = [];
  for (const scene of [...plaques].sort((a, b) => (byScene[a.id]?.index ?? 999) - (byScene[b.id]?.index ?? 999))) {
    const group = byScene[scene.id]?.tier.group_code || "";
    let section = sections.find((s) => s.group === group);
    if (!section) {
      section = { group, title: catalog.groups[group] || "Plaketten", items: [] };
      sections.push(section);
    }
    section.items.push(scene);
  }
  return (
    <section className="mt-8 border border-white/10 rounded-sm bg-[#121212] p-5" data-testid="preview-plaques" data-count={plaques.length}>
      <div className="flex items-baseline justify-between gap-3 mb-4 flex-wrap">
        <h2 className="tls-type-section">Blechplaketten</h2>
        <span className="tls-type-label text-quiet">{plaques.length} · antippen spielt die Szene</span>
      </div>
      {/* Echtgröße (56 px wie im Profil): so sehen die Plaketten bei den Nutzern aus - für die Abnahme. */}
      <div className="mb-6 rounded-sm border border-white/10 bg-[#0F0F10] p-3" data-testid="preview-plaques-actual">
        <h3 className="tls-type-label text-white/60 mb-2">Echtgröße · 56 px wie im Profil</h3>
        <div className="flex flex-wrap gap-2">
          {sections.flatMap((section) => section.items).map((scene) => {
            const name = byScene[scene.id]?.tier.name || "Plakette";
            return (
              <button key={scene.id} type="button" onClick={(event) => playSceneTap(event.currentTarget, scene.id)} aria-label={`${name} antippen`} title={name} data-testid={`preview-plaque-actual-${scene.id}`} className="tls-medal-hover rounded-sm">
                <Badge material="bronze" negative scene={scene.id} size={56} animate={animate} title={name} />
              </button>
            );
          })}
        </div>
      </div>
      <div className="space-y-6">
        {sections.map((section) => (
          <div key={section.group || "ohne"} data-testid="preview-plaque-group">
            <h3 className="tls-type-label text-white/60 mb-2">{section.title} · {section.items.length}</h3>
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-3">
              {section.items.map((scene) => {
                const name = byScene[scene.id]?.tier.name || "Plakette";
                return (
                  <button
                    key={scene.id}
                    type="button"
                    onClick={(event) => playSceneTap(event.currentTarget, scene.id)}
                    aria-label={`${name} antippen`}
                    data-testid={`preview-plaque-${scene.id}`}
                    className="tls-medal-hover flex flex-col items-center gap-2 border border-white/10 rounded-sm bg-[#0F0F10] p-3 hover:border-white/25"
                  >
                    <Badge material="bronze" negative scene={scene.id} size={128} animate={animate} title={name} />
                    <span className="tls-type-label text-white/70 text-center tls-wrap">{name}</span>
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

/**
 * Vorschau (E8/E10, #2740): jede Verleihung aus Material (Einschlag), Kategorie und Sonderablauf - auch die
 * Sammel-Verleihung mit wählbarer Anzahl und „Einzeln ansehen“ -, mit Klang an/aus, „weniger Bewegung“ und Wofür-Zeile; dazu die Abzeichen-Galerie - jedes Motiv in jedem Material, Größen, Silhouette.
 */
export function PreviewTab() {
  const { user } = useAuth();
  const systemReduced = useReducedMotion();
  const [material, setMaterial] = useState("gold");
  const [size, setSize] = useState("lg");
  const [animate, setAnimate] = useState(true);
  const [locked, setLocked] = useState(false);
  const [rank, setRank] = useState(5);
  const [query, setQuery] = useState("");
  const [focus, setFocus] = useState("crossed-swords");
  const keys = useMemo(() => BADGE_ART_KEYS.filter((key) => !query || key.includes(query.trim().toLowerCase())), [query]);
  const [ceremonyMaterial, setCeremonyMaterial] = useState("gold");
  const [ceremonyCategory, setCeremonyCategory] = useState("match");
  const [ceremonySequence, setCeremonySequence] = useState("single");
  const [ceremonyLevel, setCeremonyLevel] = useState("10");
  const [ceremonyCount, setCeremonyCount] = useState("3");
  const [ceremonyReason, setCeremonyReason] = useState(true);
  const [sound, setSound] = useState(() => !readSoundPrefs(user).muted);
  const [reduced, setReduced] = useState(() => systemReduced || user?.ceremony_mode === "subtle");
  const playCeremony = () => {
    previewQueue.clear();
    previewQueue.enqueue({ id: `preview-${Date.now()}`, ...sampleCeremony({ material: ceremonyMaterial, category: ceremonyCategory, sequence: ceremonySequence, art: focus, level: ceremonyLevel === "prestige" ? "prestige" : Number(ceremonyLevel), count: Number(ceremonyCount), reason: ceremonyReason }) });
  };
  const everyMaterial = material === ALL;
  const look = MATERIAL_LOOKS[everyMaterial ? "gold" : material];

  return (
    <div data-testid="achievement-preview-page">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="tls-type-small text-white/55">{BADGE_ART_KEYS.length} Motive · {MATERIAL_ORDER.length} Materialien · Silhouette und Bewegung · Medaille antippen spielt ihre Animation</p>
        <div className="flex flex-wrap items-center gap-2" data-testid="preview-controls">
          <select value={material} onChange={(e) => setMaterial(e.target.value)} aria-label="Material" data-testid="preview-material" className={SELECT}>
            {MATERIAL_ORDER.map((key) => <option key={key} value={key}>{MATERIAL_LOOKS[key].name}</option>)}
            <option value={ALL}>Alle Materialien</option>
          </select>
          <select value={size} onChange={(e) => setSize(e.target.value)} aria-label="Größe" data-testid="preview-size" className={SELECT}>
            {SIZES.map((key) => <option key={key} value={key}>{key}</option>)}
          </select>
          <select value={rank} onChange={(e) => setRank(Number(e.target.value))} aria-label="Rang" data-testid="preview-rank" className={SELECT}>
            {[0, 1, 2, 3, 4, 5, 6, 7].map((n) => <option key={n} value={n}>{n ? `Rang ${n}` : "ohne Rang"}</option>)}
          </select>
          <Toggle on={locked} onClick={() => setLocked((v) => !v)} testId="preview-locked" color="#23AAE1">Silhouette</Toggle>
          <Toggle on={animate} onClick={() => setAnimate((v) => !v)} testId="preview-animate">{animate ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />} Bewegung</Toggle>
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Motiv suchen" aria-label="Motiv suchen" data-testid="preview-search" className="bg-[#0A0A0A] border border-white/15 rounded-sm px-2 py-1.5 text-xs text-white/80 w-40" />
        </div>
      </div>

      {/* Zeremonie abspielen: jede Kombination aus Material, Bewegung (Kategorie) und Sonderablauf */}
      <section className="mt-6 border border-honor/25 rounded-sm bg-[#121212] p-5" data-testid="preview-ceremony">
        <div className="flex items-center gap-2 mb-1">
          <Sparkles className="w-4 h-4 text-honor" />
          <h2 className="tls-type-section">Zeremonie abspielen</h2>
        </div>
        <p className="tls-type-small text-white/60 mb-4">Das Material bestimmt Einschlag und Klang (Holz klein, Diamant groß, Legendär mit Bannern, Geheim aus dem Rauch), der Ablauf die Sonderteile. „Sammel-Verleihung“ zeigt mehrere Erfolge auf einmal, mit „Einzeln ansehen“. Klang und „weniger Bewegung“ gelten nur hier in der Vorschau.</p>
        <div className="flex flex-wrap items-center gap-2">
          <select value={ceremonyMaterial} onChange={(e) => setCeremonyMaterial(e.target.value)} aria-label="Material der Zeremonie" data-testid="ceremony-material" className={SELECT}>
            {MATERIAL_ORDER.map((key) => <option key={key} value={key}>{MATERIAL_LOOKS[key].name}</option>)}
          </select>
          <select value={ceremonyCategory} onChange={(e) => setCeremonyCategory(e.target.value)} aria-label="Kategorie" data-testid="ceremony-category" className={SELECT}>
            {Object.keys(CATEGORY_LABELS).map((key) => <option key={key} value={key}>{CATEGORY_LABELS[key]}</option>)}
          </select>
          <select value={ceremonySequence} onChange={(e) => setCeremonySequence(e.target.value)} aria-label="Sonderablauf" data-testid="ceremony-sequence" className={SELECT}>
            {SEQUENCE_KEYS.map((key) => <option key={key} value={key}>{SEQUENCES[key].label}</option>)}
          </select>
          {ceremonySequence === "stack" && (
            <select value={ceremonyCount} onChange={(e) => setCeremonyCount(e.target.value)} aria-label="Anzahl der Erfolge" data-testid="ceremony-count" className={SELECT}>
              {STACK_COUNTS.map((n) => <option key={n} value={String(n)}>{n} Erfolge</option>)}
            </select>
          )}
          <Toggle on={ceremonyReason} onClick={() => setCeremonyReason((v) => !v)} testId="ceremony-reason" color={ROLE_COLORS.brand}>Wofür-Zeile</Toggle>
          {ceremonySequence === "levelup" && (
            <select value={ceremonyLevel} onChange={(e) => setCeremonyLevel(e.target.value)} aria-label="Neues Level" data-testid="ceremony-level" className={SELECT}>
              {PREVIEW_LEVELS.map((value) => {
                if (value === "prestige") return <option key={value} value={value}>Prestige</option>;
                const to = rankInfo(value);
                return <option key={value} value={String(value)}>Level {value} · {to.from === value ? `Rangwechsel ${to.name}` : to.name}</option>;
              })}
            </select>
          )}
          <Toggle on={sound} onClick={() => setSound((v) => !v)} testId="ceremony-sound" color={ROLE_COLORS.honor}>{sound ? <Volume2 className="w-3 h-3" /> : <VolumeX className="w-3 h-3" />} Klang</Toggle>
          <Toggle on={reduced} onClick={() => setReduced((v) => !v)} testId="ceremony-reduced" color="#23AAE1">Weniger Bewegung</Toggle>
          <button type="button" onClick={playCeremony} data-testid="ceremony-play" className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-honor/60 text-honor tls-type-label rounded-sm hover:bg-honor/10">
            <Play className="w-3 h-3" /> Abspielen
          </button>
        </div>
      </section>
      <CeremonyHost queue={previewQueue} quietPrefixes={[]} reducedOverride={reduced} sound={sound ? "on" : "off"} />

      {/* Ein Motiv in allen Materialien */}
      <section className="mt-8 border border-white/10 rounded-sm bg-[#121212] p-5" data-testid="preview-material-row">
        <div className="flex items-center gap-2 mb-4">
          <Gem className="w-4 h-4 text-honor" />
          <h2 className="tls-type-section">„{focus}“ in jedem Material</h2>
        </div>
        <div className="grid grid-cols-3 sm:grid-cols-5 lg:grid-cols-9 gap-3">
          {MATERIAL_ORDER.map((key) => (
            <div key={key} className="flex flex-col items-center gap-2 text-center" data-testid={`preview-material-${key}`}>
              {/* Antippen (#2739): die Animation der Medaille in der Ebene über der Seite - wie im Pfad. */}
              <button
                type="button"
                onClick={(event) => { if (!locked) playMedalBurst(event.currentTarget, key); }}
                disabled={locked}
                aria-label={`${MATERIAL_LOOKS[key].name} antippen`}
                data-testid={`preview-burst-${key}`}
                className="tls-medal-hover rounded-full disabled:cursor-default"
              >
                <Badge material={key} rank={MATERIAL_LOOKS[key].rank <= 7 ? rank || MATERIAL_LOOKS[key].rank : 0} art={focus} size="xl" animate={animate} earned={!locked} percent={locked ? 62 : 0} />
              </button>
              <span className="tls-type-small font-bold" style={{ color: medalTextColor(key) }}>{MATERIAL_LOOKS[key].name}</span>
            </div>
          ))}
        </div>
      </section>

      <SceneGallery animate={animate} />
      <PlaqueGallery animate={animate} />

      {/* Alle Motive im gewählten Material - oder jedes Motiv in allen Materialien */}
      <section className="mt-8" data-testid="preview-gallery">
        <div className="flex items-baseline justify-between mb-4">
          <h2 className="tls-type-section">Alle Motive · {everyMaterial ? "alle Materialien" : <span style={{ color: look.rim }}>{look.name}</span>}</h2>
          <span className="tls-type-label text-quiet" data-testid="preview-count">{keys.length} Motive</span>
        </div>
        {everyMaterial ? (
          <div className="space-y-2" data-testid="preview-matrix">
            {keys.map((key) => (
              <div key={key} className="flex items-center gap-3 border border-white/10 rounded-sm bg-[#0F0F10] px-3 py-2 tls-swipe" data-testid={`preview-matrix-${key}`}>
                <button type="button" onClick={() => setFocus(key)} aria-pressed={focus === key} className="w-32 shrink-0 text-left tls-type-label text-white/55 break-all hover:text-white">{key}</button>
                {MATERIAL_ORDER.map((m) => <Badge key={m} material={m} rank={MATERIAL_LOOKS[m].rank <= 7 ? rank || MATERIAL_LOOKS[m].rank : 0} art={key} size="sm" animate={false} earned={!locked} percent={locked ? 45 : 0} />)}
              </div>
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-3 sm:grid-cols-4 md:grid-cols-6 lg:grid-cols-8 gap-3">
            {keys.map((key) => (
              <button
                key={key}
                type="button"
                onClick={() => setFocus(key)}
                aria-pressed={focus === key}
                data-testid={`preview-motif-${key}`}
                className={`flex flex-col items-center gap-2 border rounded-sm bg-[#0F0F10] p-3 transition ${focus === key ? "border-white/40" : "border-white/10 hover:border-white/25"}`}
              >
                <Badge material={material} rank={rank} art={key} size={size} animate={animate} earned={!locked} percent={locked ? 45 : 0} />
                <span className="tls-type-label text-white/50 break-all">{key}</span>
              </button>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
