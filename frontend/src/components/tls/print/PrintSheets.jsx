import { Check } from "lucide-react";
import { BrandedQRCode } from "@/components/tls/BrandedQRCode";
import { CHECKIN, DAYPLAN, DUTYPLAN, DUTY_SHIFT_AREA_COL, SCHEDULE, SHEET, STANDINGS, TREE, cardHeight, scheduleRowHeight, scheduleSideHeight, sheetBody, standingsNumberCol, titleTier, treeColumnCapacity, treeColumns } from "@/lib/printView";
import "@/styles/printView.css";

// Druckansicht (#1283): die Blätter. Jede Höhe kommt aus lib/printView (Millimeter) - Karten und Zeilen sind genau so
// hoch, wie die Aufteilung gerechnet hat. In den Listen brechen Namen und Texte um (#2719) - die Zeile ist so hoch, wie
// lib/printView sie aus der Länge gerechnet hat. Im Baum steht ein langer Name eine Stufe kleiner und bricht notfalls um -
// sein Platz ist so hoch, wie lib/printView (treeSlotFit) ihn gerechnet hat.

const mm = (value) => `${value}mm`;
const TITLE_CLASS = { normal: "", long: "tls-print-title--long", longer: "tls-print-title--longer" };


/** Ein A4-Blatt mit Kopf (Verein, Titel, Teil) und Fuß (QR-Code zur Live-Seite, Druckzeit, Seitenzahl). */
const FOOT_NOTE = "Fällt das Netz aus, gilt dieses Blatt. Ergebnisse später in der Turnierleitung nachtragen.";

// `flag`: ein Stand, den das Papier selbst tragen muss - etwa „Entwurf“ beim Dienstplan (#2635); die Werkzeugleiste wird nicht gedruckt.
export function PrintSheet({ orientation, kicker, title, meta, stamp, qrUrl, qrLabel, page, pages, children, testId, zoom = 1, note = FOOT_NOTE, flag = "" }) {
  return (
    <div className="tls-print-frame" style={{ "--tls-print-zoom": zoom }}>
      <section
        className={`tls-paper-sheet tls-paper-sheet--${orientation}`}
        style={{ padding: mm(SHEET.margin), gap: mm(SHEET.gap) }}
        data-testid={testId}
        data-orientation={orientation}
        aria-label={`Seite ${page} von ${pages}: ${kicker}`}
      >
        <header className="tls-print-head" style={{ height: mm(SHEET.header), flex: "none" }}>
          <div style={{ minWidth: 0 }}>
            <div className="tls-print-kicker">THE LION SQUAD - eSPORTS · {kicker}</div>
            <h1 className={`tls-print-title ${TITLE_CLASS[titleTier(title, orientation)]}`} data-title-tier={titleTier(title, orientation)}>{title}</h1>
          </div>
          <div className="tls-print-meta">
            {flag ? <div className="tls-print-flag" data-testid="print-flag">{flag}</div> : null}
            {meta}
          </div>
        </header>
        <div style={{ height: mm(sheetBody(orientation).height), flex: "none", overflow: "hidden" }} data-print-body>
          {children}
        </div>
        <footer className="tls-print-foot" style={{ height: mm(SHEET.footer), flex: "none" }}>
          {qrUrl ? (
            <span className="tls-print-foot__qr">
              <BrandedQRCode value={qrUrl} size={120} fgColor="#000000" accent="#000000" withLogo={false} className="!w-full !h-full" />
            </span>
          ) : null}
          <div className="tls-print-foot__text">
            <div>{qrLabel}</div>
            {qrUrl ? <div className="tls-print-foot__url">{qrUrl.replace(/^https?:\/\//, "")}</div> : null}
            <div className="tls-print-muted">{note}</div>
          </div>
          <div className="tls-print-foot__stamp">
            <strong data-testid="print-stamp">{stamp}</strong>
            Seite {page} von {pages}
          </div>
        </footer>
      </section>
    </div>
  );
}

function SlotRow({ slot, heat }) {
  const pending = slot.kind !== "player";
  return (
    <div className="tls-print-slot" style={{ height: mm(slot.height ?? TREE.cardRow) }}>
      <span className={`tls-print-slot__name ${pending ? "tls-print-slot__name--pending" : ""} ${slot.winner ? "tls-print-slot__name--winner" : ""}`} data-fit={slot.fit}>
        {slot.label || (heat ? "" : "noch offen")}
      </span>
      {slot.note ? <span className="tls-print-slot__note" title="nicht erschienen" data-testid="print-no-show">{slot.note}</span> : null}
      <span className="tls-print-slot__score" aria-label={heat ? "Platz" : "Ergebnis"}>{slot.score}</span>
    </div>
  );
}

function MatchCard({ match }) {
  const info = [match.time ? `${match.forecast ? "ca. " : ""}${match.time}` : "", match.station, match.cancelled ? "entfällt" : match.done ? "gespielt" : ""].filter(Boolean).join(" · ");
  return (
    <article className="tls-print-card" style={{ height: mm(cardHeight(match)) }} data-testid="print-match">
      <div className="tls-print-card__head" style={{ height: mm(TREE.cardHead) }}>
        <b>{match.heat ? `Lauf ${match.key}` : `Spiel ${match.key}`}{match.piece ? ` · Teil ${match.piece.index}/${match.piece.of}` : ""}</b>
        <span>{info}</span>
      </div>
      {match.slots.map((slot, index) => <SlotRow key={index} slot={slot} heat={match.heat} />)}
    </article>
  );
}

/** Ein Blatt des Baums: Abschnitte nebeneinander, je Runde eine Spalte mit ihrem Namen (auch bei Fortsetzung). */
export function TreeBody({ page }) {
  const orientation = page.orientation;
  const max = treeColumns(orientation);
  const width = (sheetBody(orientation).width - (max - 1) * TREE.columnGap) / max;
  const capacity = treeColumnCapacity(orientation);
  return (
    <div className="flex" style={{ gap: mm(TREE.columnGap), height: "100%" }}>
      {page.blocks.map((block) => (
        <div key={block.key} data-testid="print-block">
          <div className="tls-print-block__title" style={{ height: mm(TREE.blockTitle) }}>
            {block.title}
            {block.part ? <span>Teil {block.part.index} von {block.part.of}</span> : null}
          </div>
          <div className="flex" style={{ gap: mm(TREE.columnGap) }}>
            {block.columns.map((column, index) => (
              <div key={index} style={{ width: mm(width) }} data-testid="print-column">
                <div className="tls-print-col__title" style={{ height: mm(TREE.columnTitle) }} data-testid="print-round-title" data-fit={column.titleFit}>
                  <span>{column.title || block.title}</span>
                  {column.continued ? <small>{column.continued.band} / {column.continued.of}</small> : null}
                </div>
                <div className="flex flex-col justify-around" style={{ height: mm(capacity) }}>
                  {column.matches.map((match) => <MatchCard key={match.id} match={match} />)}
                </div>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function SectionRow({ section, span }) {
  return (
    <tr className="tls-print-section">
      <td colSpan={span} style={{ height: mm(SCHEDULE.sectionHead) }}>
        {section.title}{section.continued ? " (Fortsetzung)" : ""}
        {section.note && !section.continued ? <span>{section.note}</span> : null}
      </td>
    </tr>
  );
}

function ScheduleSides({ row, orientation }) {
  if (!row.heat) {
    return (
      <div className="tls-print-wrap">
        {row.sides.map((side, index) => (
          <span key={index} className={!side.known ? "tls-print-slot__name--pending" : side.winner ? "font-extrabold" : ""}>
            {index ? " – " : ""}{side.label}{side.score ? ` (${side.score})` : ""}
          </span>
        ))}
      </div>
    );
  }
  return row.sides.map((side, index) => (
    <div key={index} className="flex items-center gap-[2mm]" style={{ height: mm(scheduleSideHeight(side, orientation)) }}>
      <span className={`tls-print-wrap flex-1 ${!side.known ? "tls-print-slot__name--pending" : ""}`}>{side.label}</span>
      <span className="tls-print-box" style={{ width: "8mm" }}>{side.score}</span>
    </div>
  ));
}

/** Spielplan: Zeit, Station, Spiel, Teilnehmer und ein leeres Feld für das Ergebnis zum Handschreiben. */
export function ScheduleBody({ page }) {
  return (
    <table className="tls-print-table">
      <colgroup>
        <col style={{ width: mm(SCHEDULE.timeCol) }} />
        <col style={{ width: mm(SCHEDULE.stationCol) }} />
        <col style={{ width: mm(SCHEDULE.roundCol) }} />
        <col />
        <col style={{ width: mm(SCHEDULE.resultCol) }} />
      </colgroup>
      <thead>
        <tr style={{ height: mm(SCHEDULE.tableHead) }}><th>Zeit</th><th>Station</th><th>Spiel</th><th>Teilnehmer</th><th>Ergebnis</th></tr>
      </thead>
      <tbody>
        {page.sections.map((section) => [
          <SectionRow key={`${section.key}-head`} section={section} span={5} />,
          ...section.rows.map((row) => (
            <tr key={row.id} style={{ height: mm(row.height ?? scheduleRowHeight(row, page.orientation)) }} data-testid="print-schedule-row">
              <td className="whitespace-nowrap">{row.time ? `${row.forecast ? "ca. " : ""}${row.time}` : "–"}</td>
              <td className="tls-print-wrap">{row.station || "–"}</td>
              <td><div className="tls-print-wrap font-bold">{row.round}</div><div className="tls-print-muted tls-print-wrap">{[row.group, row.heat ? `Lauf ${row.key}` : `Spiel ${row.key}`, row.piece ? `Teil ${row.piece.index}/${row.piece.of}` : ""].filter(Boolean).join(" · ")}</div></td>
              <td><ScheduleSides row={row} orientation={page.orientation} /></td>
              <td>{row.heat ? <span className="tls-print-muted">Platz je Zeile</span> : <span className="tls-print-write">{row.done ? <span className="block text-center font-bold">{row.sides.map((side) => side.score || "–").join(" : ")}</span> : null}</span>}</td>
            </tr>
          )),
        ])}
      </tbody>
    </table>
  );
}

/** Tabelle bzw. Rangliste (#2121): Platz, Name und die Zahlen wie auf der Website; bei Gruppen je Gruppe ein Abschnitt. */
export function StandingsBody({ page, nameLabel = "Name" }) {
  const heads = page.sections.find((section) => section.rows.length)?.rows[0]?.heads || [];
  const span = heads.length + 2;
  return (
    <table className="tls-print-table">
      <colgroup>
        <col style={{ width: mm(STANDINGS.rankCol) }} />
        <col />
        {heads.map((head) => <col key={head.key} style={{ width: mm(standingsNumberCol(heads.length)) }} />)}
      </colgroup>
      <thead>
        <tr style={{ height: mm(STANDINGS.tableHead) }}>
          <th>Platz</th>
          <th>{nameLabel}</th>
          {heads.map((head) => <th key={head.key} title={head.title} className="text-right">{head.label}</th>)}
        </tr>
      </thead>
      <tbody>
        {page.sections.map((section) => [
          section.title ? <SectionRow key={`${section.key}-head`} section={section} span={span} /> : null,
          ...section.rows.map((row) => (
            <tr key={row.id} style={{ height: mm(row.height ?? STANDINGS.row) }} data-testid="print-standing-row">
              <td className="font-bold">{row.rank}</td>
              <td><div className="tls-print-wrap font-bold">{row.name}</div></td>
              {row.cells.map((cell, index) => <td key={heads[index]?.key || index} className="text-right tabular-nums">{cell}</td>)}
            </tr>
          )),
        ])}
      </tbody>
    </table>
  );
}

/** Check-in-Liste: Kästchen zum Abhaken, Nummer, Name, Setzplatz, Begleitung (Event) bzw. Station zum Eintragen (Turnier)
 * und eine Zeile für Notizen. */
export function CheckinBody({ page, extraLabel = "Begleitung" }) {
  return (
    <table className="tls-print-table">
      <colgroup>
        <col style={{ width: mm(CHECKIN.boxCol) }} />
        <col style={{ width: mm(CHECKIN.numberCol) }} />
        <col />
        <col style={{ width: mm(CHECKIN.seedCol) }} />
        <col style={{ width: mm(CHECKIN.extraCol) }} />
        <col style={{ width: mm(CHECKIN.noteCol) }} />
      </colgroup>
      <thead>
        <tr style={{ height: mm(CHECKIN.tableHead) }}><th>Da</th><th>Nr.</th><th>Name</th><th>Setzpl.</th><th>{extraLabel}</th><th>Notiz</th></tr>
      </thead>
      <tbody>
        {page.sections.map((section) => [
          <SectionRow key={`${section.key}-head`} section={section} span={6} />,
          ...(section.empty ? [<tr key={`${section.key}-empty`} style={{ height: mm(CHECKIN.row) }}><td colSpan={6} className="tls-print-empty">Noch niemand angemeldet.</td></tr>] : []),
          ...section.rows.map((row) => (
            <tr key={row.id} style={{ height: mm(row.height ?? CHECKIN.row) }} data-testid="print-checkin-row">
              <td><span className="tls-print-box" aria-label={row.checked ? "schon da" : "abhaken"}>{row.checked ? <Check className="w-[3.5mm] h-[3.5mm]" strokeWidth={3} aria-hidden="true" /> : null}</span></td>
              <td>{row.number}</td>
              <td><div className="tls-print-wrap font-bold">{row.name}{row.detail ? <span className="tls-print-muted font-normal"> · {row.detail}</span> : null}</div></td>
              <td>{row.seed}</td>
              <td className="tls-print-wrap">{row.extra || (extraLabel === "Begleitung" ? "" : <span className="tls-print-line" />)}</td>
              <td><span className="tls-print-line" /></td>
            </tr>
          )),
        ])}
      </tbody>
    </table>
  );
}

/** Dienstplan (#2635, Stufe 2): je Abschnitt (Bereich bzw. Tag) Zeit, Name, Pausen und eine Linie für Notizen. Alles bricht um -
 * Zeilen und Köpfe sind so hoch, wie lib/printView sie aus der Länge gerechnet hat. */
export function DutyPlanBody({ page }) {
  const wrap = { whiteSpace: "pre-line", overflowWrap: "anywhere", verticalAlign: "top", paddingTop: "1.5mm" };
  // Schicht-Spalten (#2718): Bereich × Schicht, in jeder Zelle die Namen - jede Zeile so hoch, wie lib/printView sie gerechnet hat.
  if (page.shiftHeads) {
    return (
      <table className="tls-print-table">
        <colgroup>
          <col style={{ width: mm(DUTY_SHIFT_AREA_COL) }} />
          {page.shiftHeads.map((head) => <col key={head} />)}
        </colgroup>
        <thead>
          <tr style={{ height: mm(page.headHeight) }}>
            <th>Bereich</th>
            {page.shiftHeads.map((head) => <th key={head} style={{ whiteSpace: "pre-line" }}>{head}</th>)}
          </tr>
        </thead>
        <tbody>
          {page.rows.map((row) => (
            <tr key={row.id} style={{ height: mm(row.height) }} data-testid="print-duty-shift-row">
              <td className="font-bold" style={wrap}>{row.area}</td>
              {row.cells.map((value, index) => <td key={page.shiftHeads[index] || index} style={wrap}>{value}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    );
  }
  return (
    <table className="tls-print-table">
      <colgroup>
        <col style={{ width: mm(DUTYPLAN.timeCol) }} />
        <col />
        <col style={{ width: mm(DUTYPLAN.pauseCol) }} />
        <col style={{ width: mm(DUTYPLAN.noteCol) }} />
      </colgroup>
      <thead>
        <tr style={{ height: mm(DUTYPLAN.tableHead) }}><th>Zeit</th><th>Name</th><th>Pause</th><th>Notiz</th></tr>
      </thead>
      <tbody>
        {page.sections.map((section) => [
          <tr key={`${section.key}-head`} className="tls-print-section" style={{ height: mm(section.headHeight) }}>
            <td colSpan={4} style={{ whiteSpace: "normal", overflowWrap: "anywhere", verticalAlign: "bottom" }}>
              {section.title}{section.continued ? " (Fortsetzung)" : ""}{section.note ? <span>{section.note}</span> : null}
            </td>
          </tr>,
          ...section.rows.map((row) => (
            <tr key={row.id} style={{ height: mm(row.height) }} data-testid="print-duty-row">
              <td className="font-bold tabular-nums" style={wrap}>{row.time}</td>
              <td className="font-bold" style={wrap}>{row.name}</td>
              <td className="tabular-nums" style={wrap}>{row.pause}</td>
              <td><span className="tls-print-line" /></td>
            </tr>
          )),
        ])}
      </tbody>
    </table>
  );
}

/** Tagesplan: Einlass, Turniere und Fast Laps je Tag mit Zeit und Check-in. */
export function DayPlanBody({ page }) {
  return (
    <table className="tls-print-table">
      <colgroup>
        <col style={{ width: mm(DAYPLAN.timeCol) }} />
        <col />
        <col style={{ width: mm(DAYPLAN.kindCol) }} />
        <col style={{ width: mm(DAYPLAN.hintCol) }} />
        <col style={{ width: mm(DAYPLAN.noteCol) }} />
      </colgroup>
      <thead>
        <tr style={{ height: mm(DAYPLAN.tableHead) }}><th>Zeit</th><th>Programmpunkt</th><th>Art</th><th>Hinweis</th><th>Notiz</th></tr>
      </thead>
      <tbody>
        {page.sections.map((section) => [
          <SectionRow key={`${section.key}-head`} section={section} span={5} />,
          ...(section.empty ? [<tr key={`${section.key}-empty`} style={{ height: mm(DAYPLAN.row) }}><td colSpan={5} className="tls-print-empty">Für diesen Tag steht noch nichts mit Uhrzeit fest.</td></tr>] : []),
          ...section.rows.map((row) => (
            <tr key={row.id} style={{ height: mm(row.height ?? DAYPLAN.row) }} data-testid="print-dayplan-row">
              <td className="font-bold">{row.time}</td>
              <td className="tls-print-wrap font-bold">{row.title}</td>
              <td>{row.kind}</td>
              <td className="tls-print-wrap">{row.note}</td>
              <td><span className="tls-print-line" /></td>
            </tr>
          )),
        ])}
      </tbody>
    </table>
  );
}
