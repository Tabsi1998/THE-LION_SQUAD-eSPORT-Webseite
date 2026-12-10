// Map-Pools in der App (#1616): je Modus eine Gruppe, für die Saison einer Serie, ein Turnier und je Phase - dieselben
// Regeln wie im Web (frontend/src/lib/mapPools.js). Die Map-Bibliothek bleibt, auch nach dem Ausbau der Team-Liga (#2025).

export type MapPool = { id?: string | null; modes?: Array<{ mode?: string | null; label?: string | null; maps?: Array<{ map_id?: string | null; slug?: string | null; name?: string | null; image_url?: string | null }> | null }> | null } | null | undefined;

export type PoolGroup = { key: string; heading: string; count: string; maps: Array<{ key: string; name: string; image: string }> };

/** Ein Map-Pool je Modus: Gruppen ohne Maps fallen weg; Überschriften nur bei mehreren Gruppen oder einem Modus. */
export function poolGroups(pool: MapPool): PoolGroup[] {
  const groups = (pool?.modes || []).filter((group) => (group?.maps || []).some((map) => map?.name));
  const headed = groups.length > 1 || Boolean(groups[0]?.mode);
  return groups.map((group, index) => {
    const maps = (group.maps || []).filter((map) => map?.name).map((map, position) => ({ key: String(map.map_id || map.slug || `${map.name}-${position}`), name: String(map.name), image: map.image_url || "" }));
    return {
      key: String(group.mode || `alle-${index}`),
      heading: headed ? String(group.label || group.mode || "") : "",
      count: maps.length === 1 ? "1 Map" : `${maps.length} Maps`,
      maps,
    };
  });
}

/** Map-Pools eines Turniers (#1616): der des Turniers und je Phase mit eigenem Pool „Map-Pool · Phase“. */
export function tournamentPoolSections(overview: { tournament?: MapPool | null; stages?: Array<{ stage_id?: string | null; name?: string | null; pool?: (MapPool & { origin?: string | null }) | null }> | null } | null | undefined): Array<{ key: string; title: string; groups: PoolGroup[] }> {
  if (!overview || typeof overview !== "object") return [];
  const sections: Array<{ key: string; title: string; groups: PoolGroup[] }> = [];
  if (overview.tournament) sections.push({ key: "tournament", title: "Map-Pool", groups: poolGroups(overview.tournament) });
  for (const stage of overview.stages || []) {
    if (stage?.pool?.origin === "stage") sections.push({ key: String(stage.stage_id || stage.name), title: `Map-Pool · ${stage.name || "Phase"}`, groups: poolGroups(stage.pool) });
  }
  return sections.filter((section) => section.groups.length);
}
