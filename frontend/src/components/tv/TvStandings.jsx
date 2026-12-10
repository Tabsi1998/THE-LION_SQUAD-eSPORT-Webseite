import { ZONE_LABELS, deductionText, lateEntryText } from "@/lib/leagueTable";
import { standingCell } from "@/lib/standingsTable";
import { tvNameRows, tvNameWidth, tvTableColumns, tvTableSections, TV_TABLE_WIDTH_U } from "@/lib/tvTable";
import { useTv, useTvArea } from "./TvScreen";
import { ZoneMark } from "@/components/tls/league/ZoneMark";

// Die Folie „Tabelle“ (#2121): Liga, Jeder gegen jeden, Schweizer System und Gruppen am TV - dieselben Zahlen und
// Spalten wie auf der Website (ohne Form), aus 5 Metern lesbar. Gruppen stehen nebeneinander; ab drei Gruppen in einer
// Reihe ohne S/U/N. Eine lange Tabelle teilt sich in zwei Spalten, statt die Schrift zu verkleinern. Platz 1 bis 3 in
// Gold erst, wenn das Turnier beendet ist - vorher ist es ein Zwischenstand.

const SPLIT_AFTER = 12;
const SWISS_STATUS_WORDS = { advanced: "weiter", eliminated: "ausgeschieden", tied: "Gleichstand" };
// Höhe in TV-Einheiten (--tv-u, 1 % der Bildhöhe): Platz der Folie zwischen Kopf- und Fußleiste, was Titel und
// Tabellenkopf brauchen, und wie hoch eine Zeile höchstens wird - wenige Zeilen sollen nicht über das ganze Bild laufen.
// Große Schrift macht auch Kopf- und Fußleiste höher - dann bleibt weniger Platz.
const SLIDE_U = 68;
const SLIDE_LARGE_U = 60;
const ROW_MAX_U = 7.5;
// Darunter passt die Schrift nicht mehr in die Zeile (normal bzw. „Große Schrift“) - dann lieber blättern.
const ROW_MIN_U = 3;
const ROW_MIN_LARGE_U = 4.2;

function groupColumns(count) {
  if (count <= 2) return Math.max(1, count);
  if (count <= 4) return 2;
  if (count <= 6) return 3;
  return 4;
}

/** Platz je Zeile: die Folie geteilt durch die Reihen der Tabellen, ohne Titel und Kopf, durch die längste Tabelle. */
function roomPerRow(gridRows, rows, { titled, compact = false, large = false }) {
  const chrome = (titled ? (compact ? 7 : 9) : 5) + 2;
  return ((large ? SLIDE_LARGE_U : SLIDE_U) / Math.max(1, gridRows) - chrome) / Math.max(1, rows);
}

function rowHeight(share, minRow) {
  return `calc(var(--tv-u) * ${Math.max(minRow, Math.min(ROW_MAX_U, share)).toFixed(2)})`;
}

/** Was hinter dem Namen steht - ausgetreten, Schweizer Status, Abzug, Klärung, Nachmeldung (ohne „Gast“). */
function extrasOf(row) {
  const exit = row.exit?.kind ? (row.exit.kind === "disqualified" ? "disqualifiziert" : "ausgetreten") : "";
  return [
    exit ? { key: "exit", text: exit } : null,
    // Schweizer System (#1559): weiter oder raus nach der Abschlussregel - wie in der Webtabelle.
    SWISS_STATUS_WORDS[row.swiss_status] ? { key: "swiss", text: SWISS_STATUS_WORDS[row.swiss_status], testId: "tv-swiss-status" } : null,
    // Punktabzug (E.3): am TV nur die Höhe, nie der Grund.
    deductionText(row) ? { key: "deducted", text: deductionText(row), testId: "tv-deducted" } : null,
    // Angefochtenes Ergebnis (E.2, #1619): zählt vorläufig - am TV nur der Hinweis, nie Grund oder Seite.
    Number(row.contested) > 0 ? { key: "contested", text: "in Klärung", testId: "tv-contested" } : null,
    // Nachmeldung (#2422): „Nachgemeldet ab Woche X“ - erklärt die kleinere Spielzahl.
    lateEntryText(row) ? { key: "late", text: lateEntryText(row), testId: "tv-late" } : null,
  ].filter(Boolean);
}

/** Der ganze Text der Namenszelle - danach richtet sich, ob er in eine Zeile passt. */
function nameText(row) {
  return [row.display_name || "Teilnehmer", ...extrasOf(row).map((extra) => extra.text), row.guest_badge ? "Gast" : ""].filter(Boolean).join(" · ");
}

/** Mindesthöhe der Zeilen, damit jeder Name ganz hineinpasst (#2719), nie unter `minRow`. */
function nameRowsOf(sections, { width, cols, compact, grouped, scale, minRow }) {
  let rowU = minRow;
  const small = new Map();
  for (const section of sections) {
    const columns = tvTableColumns(section.rows, { compact }).length;
    const fit = tvNameRows(section.rows.map(nameText), tvNameWidth({ width, cols, columns, compact, grouped }), scale, { compact });
    rowU = Math.max(rowU, fit.rowU);
    section.rows.forEach((row, index) => { if (fit.small[index]) small.set(row, true); });
  }
  return { rowU, small };
}

function TableBlock({ title, rows, columns, nameLabel, final, small, startRank = 0, testId }) {
  return (
    <div className="tv-standings__block" data-testid={testId}>
      {title ? <div className="tv-standings__title tv-t-head font-heading font-black uppercase">{title}</div> : null}
      <table className="tv-standings__table">
        <thead>
          <tr className="tv-t-meta">
            <th scope="col" className="tv-standings__rank">#</th>
            <th scope="col" className="tv-standings__name">{nameLabel}</th>
            {columns.map((column) => <th key={column.key} scope="col" title={column.title} className="tv-standings__num">{column.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr
              key={row.registration_id || `${startRank}-${index}`}
              className="tv-standings__row tv-t-name"
              data-place={final && Number(row.rank) <= 3 ? row.rank : undefined}
              data-zone={ZONE_LABELS[row.zone] ? row.zone : undefined}
              data-testid={`tv-standing-${row.registration_id}`}
              style={{ "--tv-i": startRank + index }}
            >
              <td className="tv-standings__rank font-display">
                {/* Zone nie nur über die Farbe (#1648): dasselbe Symbol wie in der Webtabelle. */}
                <ZoneMark zone={row.zone} className="tv-standings__zone" testId={`tv-zone-${row.registration_id}`} />
                {row.rank}
              </td>
              <td className="tv-standings__name" data-tv-name="1" data-fit={small?.get(row) ? "small" : undefined}>
                <span className="tv-standings__namerow">
                <span className="tv-standings__nametext">
                {row.display_name || "Teilnehmer"}
                {extrasOf(row).map((extra) => (
                  <span key={extra.key} className="tv-standings__exit" data-testid={extra.testId ? `${extra.testId}-${row.registration_id}` : undefined}> · {extra.text}</span>
                ))}
                </span>
                {/* Gastteam (#1665, Nr. 286): am TV nur „Gast“, nie Verein oder Schule - bleibt hinter dem Namen stehen. */}
                {row.guest_badge ? <span className="tv-standings__exit tv-standings__guest" data-testid={`tv-guest-${row.registration_id}`}> · Gast</span> : null}
                </span>
              </td>
              {columns.map((column) => (
                <td key={column.key} className={`tv-standings__num ${column.strong ? "tv-standings__num--strong font-display" : ""}`}>{standingCell(column, row)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function chunk(list, size) {
  const out = [];
  for (let index = 0; index < list.length; index += size) out.push(list.slice(index, index + size));
  return out;
}

/** Eine Gruppe, die allein nicht auf ein Bild passt, in Teile mit so vielen Zeilen, wie bei `fit.rowU` hineingehen. */
function splitGroup(section, fit) {
  const cap = Math.max(1, Math.floor((fit.share * section.rows.length) / fit.rowU));
  const parts = chunk(section.rows, cap);
  return parts.map((rows, index) => [{ ...section, rows, part: `${section.key}-${index + 1}`, label: section.label ? `${section.label} (${index + 1}/${parts.length})` : section.label }]);
}

/** Wie Gruppen nebeneinander stehen und wie hoch ihre Zeilen dann werden dürfen. */
function groupLayout(count, longest, large) {
  const cols = groupColumns(count);
  const gridRows = Math.ceil(count / cols);
  const compact = cols >= 3;
  return { cols, gridRows, compact, share: roomPerRow(gridRows, longest, { titled: true, compact, large }) };
}

/**
 * `standings`: wie GET /standings (Zeilen oder `[{group, standings}]`); `final`: Turnier beendet; `turn`: wie oft die
 * Folie schon dran war. Passt nicht alles lesbar auf ein Bild (viele Gruppen, große Schrift, lange Liga), zeigt jede
 * Runde der Wiedergabeliste die nächsten Gruppen bzw. Plätze - nie kleiner als die Untergrenze der Schrift.
 */
export function TvStandingsSlide({ standings, nameLabel = "Name", final = false, turn = 0 }) {
  const { settings, scale } = useTv();
  // Die echte Breite der Folie (ohne Layout, etwa in Tests: Full HD) - danach richtet sich, wie viel ein Name braucht.
  const [areaRef, area] = useTvArea(null);
  const width = area?.w || TV_TABLE_WIDTH_U;
  const large = settings?.text_size === "large";
  const baseRow = large ? ROW_MIN_LARGE_U : ROW_MIN_U;
  const sections = tvTableSections(standings);
  if (!sections.length) {
    return (
      <section ref={areaRef} className="tv-standings tv-standings--empty" data-testid="tv-standings-slide">
        <div className="tv-t-title font-heading font-black uppercase">Noch keine Tabelle</div>
      </section>
    );
  }
  const grouped = sections.some((section) => section.label);
  if (!grouped) {
    const { rows } = sections[0];
    const columns = tvTableColumns(rows);
    const room = roomPerRow(1, 1, { titled: false, large });
    // Lange Namen brauchen höhere Zeilen (#2719) - dann passen weniger auf ein Bild. Ab 13 Zeilen zwei Spalten (schmaler,
    // eher umbrochen), sonst eine; `cap`: so viele Zeilen fasst eine Spalte bei dieser Zeilenhöhe.
    const two = rows.length > SPLIT_AFTER;
    const { rowU, small } = nameRowsOf(sections, { width, cols: two ? 2 : 1, compact: false, grouped: false, scale, minRow: baseRow });
    const minRow = Math.min(room, rowU);
    const cap = Math.max(1, Math.floor(room / minRow));
    const pages = chunk(rows, two ? cap * 2 : cap);
    const shown = pages[turn % pages.length];
    const halves = shown.length > (two ? Math.min(cap, SPLIT_AFTER) : cap) ? [shown.slice(0, Math.ceil(shown.length / 2)), shown.slice(Math.ceil(shown.length / 2))] : [shown];
    // Steht die Seite doch einspaltig da (letzte Seite), haben die Namen die volle Breite - keine unnötig kleinere Schrift.
    const fitSmall = two && halves.length === 1 ? nameRowsOf([{ rows: shown }], { width, cols: 1, compact: false, grouped: false, scale, minRow: baseRow }).small : small;
    return (
      <section ref={areaRef} className="tv-standings" data-testid="tv-standings-slide" data-split={halves.length > 1 ? "1" : undefined} data-page={pages.length > 1 ? `${(turn % pages.length) + 1}/${pages.length}` : undefined}
        style={{ "--tv-cols": halves.length, "--tv-row-h": rowHeight(roomPerRow(1, halves[0].length, { titled: false, large }), minRow) }}>
        {halves.map((half, index) => (
          <TableBlock key={index} rows={half} columns={columns} nameLabel={nameLabel} final={final} small={fitSmall} startRank={index ? halves[0].length : 0} testId={`tv-standings-part-${index + 1}`} />
        ))}
      </section>
    );
  }
  // Je Seite: wie die Gruppen nebeneinander stehen und wie hoch ihre Zeilen für die längsten Namen sein müssen (#2719).
  const fitOf = (list) => {
    const layout = groupLayout(list.length, Math.max(...list.map((section) => section.rows.length)), large);
    return { ...layout, ...nameRowsOf(list, { width, cols: layout.cols, compact: layout.compact, grouped: true, scale, minRow: baseRow }) };
  };
  const fits = (list) => {
    const fit = fitOf(list);
    return fit.share >= fit.rowU;
  };
  // Jede Seite muss passen - auch die letzte mit weniger Gruppen (anderes Raster, andere Schrift).
  let perPage = sections.length;
  while (perPage > 1 && !chunk(sections, perPage).every(fits)) perPage -= 1;
  // Passt auch eine Gruppe allein nicht, blättert sie selbst: ihre Zeilen auf mehrere Seiten, nie abgeschnitten.
  const pages = perPage > 1 ? chunk(sections, perPage) : sections.flatMap((section) => (fits([section]) ? [[section]] : splitGroup(section, fitOf([section]))));
  const shown = pages[turn % pages.length];
  const { cols, compact, share, rowU, small } = fitOf(shown);
  return (
    <section className="tv-standings tv-standings--groups" data-testid="tv-standings-slide" data-compact={compact ? "1" : undefined} data-page={pages.length > 1 ? `${(turn % pages.length) + 1}/${pages.length}` : undefined}
      ref={areaRef} style={{ "--tv-cols": cols, "--tv-row-h": rowHeight(share, rowU) }}>
      {shown.map((section) => (
        // Ein Gruppenplatz ist kein Podest - kein Gold.
        <TableBlock key={section.part || section.key} title={section.label} rows={section.rows} columns={tvTableColumns(section.rows, { compact })} nameLabel={nameLabel} small={small} testId={`tv-standings-group-${section.key}`} />
      ))}
    </section>
  );
}