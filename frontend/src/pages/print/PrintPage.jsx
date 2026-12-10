import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, Printer } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { gameLabel } from "@/lib/gameLabels";
import { formatWhen } from "@/lib/datetime";
import {
  PAPER, PRINT_DEFAULTS, PRINT_PARTS, bracketPages, checkinPages, dayPlanPages, dutyPrintPages, eventCheckinSections, parseParts, partLabel,
  printParts, schedulePages, stampText, standingsPages, tableMode, tournamentCheckinSections,
} from "@/lib/printView";
import { nameHead } from "@/lib/standingsTable";
import { isHeatSchedule } from "@/lib/tournamentLabels";
import { useOptionalAuth } from "@/context/AuthContext";
import { CheckinBody, DayPlanBody, DutyPlanBody, PrintSheet, ScheduleBody, StandingsBody, TreeBody } from "@/components/tls/print/PrintSheets";

// Druckansicht (#1283): Plan B auf Papier. Am Vorabend Baum, Spielplan, Check-in-Liste und Tagesplan drucken - fällt am
// Event Netz oder Server aus, läuft das Turnier auf dem Ausdruck weiter. Eigene Adresse ohne Menü und Deko:
// /print/tournaments/<slug> und /print/events/<slug>, Auswahl in der Adresse (?teile=baum,liste&baum=quer&listen=hoch
// &plan=zeit), damit ein Link genau diesen Druck wieder öffnet. Gedruckt wird erst auf Knopfdruck (am Handy über das
// Teilen- bzw. Druckmenü als PDF). Die Check-in-Liste gibt es nur mit Turnier-Recht - der Server prüft es selbst.
// Seit #2121 die Tabelle (beim K.-o. „Rangliste“): Liga, Jeder gegen jeden, Schweizer System und Gruppen drucken sie
// statt ihrer Spieltage als Baumspalten; „Zurück“ führt dorthin, wo der Druck-Knopf war, sonst zur Turnierseite.
// Dienstplan (#2635, Stufe 2): `?teile=dienstplan` für Turnierleitung und Vereinsverwaltung - je Bereich (`dienst=bereich`, jeder
// Bereich auf eigenen Seiten) oder je Tag (`dienst=tag`), mit Namen; das Telefon der Ansprechpersonen nur per Häkchen (`telefon=1`).
// Der Server prüft das Recht selbst. Sieht die Leitung das Event selbst nicht (Entwurf, nur Vereinsverwaltung), druckt sie trotzdem.

const DUTY_NOTE = "Stand des Dienstplans beim Drucken. Den aktuellen Stand sehen alle Eingeteilten unter „Mein Dienst“.";

const ORIENTATION = { quer: "landscape", hoch: "portrait" };
const ORIENTATION_PARAM = { landscape: "quer", portrait: "hoch" };
const MM_TO_PX = 96 / 25.4;

const EMPTY_TEXT = {
  baum: "Der Turnierbaum steht noch nicht – er erscheint nach der Auslosung.",
  tabelle: "Noch keine Ergebnisse.",
  spielplan: "Es gibt noch keine Spiele.",
  tagesplan: "Für dieses Event steht noch nichts mit Uhrzeit fest.",
  liste: "Noch niemand angemeldet.",
  dienstplan: "Im Dienstplan ist noch niemand eingeteilt.",
};

function useAvailableWidth() {
  const read = () => (typeof window === "undefined" ? 1200 : Math.max(240, window.innerWidth - 32));
  const [width, setWidth] = useState(read);
  useEffect(() => {
    const onResize = () => setWidth(read());
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);
  return width;
}

function Choice({ legend, name, value, options, onChange }) {
  return (
    <fieldset className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <legend className="sr-only">{legend}</legend>
      <span className="tls-type-label text-white/55" aria-hidden="true">{legend}</span>
      {options.map(([key, label]) => (
        <label key={key} className="inline-flex min-h-11 items-center gap-2 text-sm text-white/85 cursor-pointer">
          <input type="radio" name={name} value={key} checked={value === key} onChange={() => onChange(key)} className="h-4 w-4 accent-[var(--tls-cyan)]" />
          {label}
        </label>
      ))}
    </fieldset>
  );
}

/** Neuer Gegenstand (anderes Turnier/Event, anderer Zugangslink) = neue Ansicht: nichts vom vorigen bleibt stehen - sonst
 * stünde nach einem Seitenwechsel die Liste von A unter dem Kopf von B. */
export default function PrintPage({ scope = "tournament" }) {
  const { slug } = useParams();
  const [params] = useSearchParams();
  return <PrintView key={`${scope}|${slug}|${params.get("access") || ""}`} scope={scope} />;
}

function PrintView({ scope }) {
  const { slug } = useParams();
  const [params, setParams] = useSearchParams();
  const accessToken = params.get("access") || "";
  const [data, setData] = useState(null);
  const [list, setList] = useState(null);
  const [listError, setListError] = useState("");
  const [error, setError] = useState("");
  const [now] = useState(() => Date.now());
  const available = useAvailableWidth();
  const auth = useOptionalAuth();
  // Dienstplan (#2635): Turnierleitung oder Vereinsverwaltung - wie die Seite des Plans; der Server prüft selbst.
  const dutyLead = scope === "event" && Boolean(auth?.can?.("tournaments") || auth?.can?.("club"));
  const [duty, setDuty] = useState(null);
  const [dutyError, setDutyError] = useState("");

  const staff = Boolean(data?.subject?.can_check_in);
  // Ohne Baum (Liga & Co., #2121) gibt es keinen Teil „Turnierbaum“, dafür die Tabelle.
  const mode = scope === "tournament" && data ? tableMode(data.subject, data.bracket) : "none";
  const parts = parseParts(params.get("teile"), scope, { staff: data?.subject ? staff : true, mode, duty: dutyLead });
  const treeOrientation = ORIENTATION[params.get("baum")] || PRINT_DEFAULTS.treeOrientation;
  const listOrientation = ORIENTATION[params.get("listen")] || PRINT_DEFAULTS.listOrientation;
  const scheduleOrder = params.get("plan") === "station" ? "station" : PRINT_DEFAULTS.scheduleOrder;
  const wantsList = parts.includes("liste");
  const wantsDuty = parts.includes("dienstplan");
  // Je Bereich, je Tag oder - wenn das Event Schichten hat (#2718) - je Tag mit Schicht-Spalten.
  const dutyGroup = ["tag", "schicht"].includes(params.get("dienst")) && (params.get("dienst") !== "schicht" || !duty || (duty.shift_defs || []).length)
    ? params.get("dienst") : "bereich";
  const dutyPhone = params.get("telefon") === "1";

  const subject = useMemo(() => data?.subject || (data && duty ? { ...duty.event, title: null } : null), [data, duty]);
  const name = subject?.title || subject?.name || "";
  useDocumentTitle(name ? `Druckansicht – ${name}` : "Druckansicht", "Druckansicht für Turnierbaum, Spielplan, Check-in-Liste und Tagesplan.", { robots: "noindex, nofollow" });

  useEffect(() => {
    let cancelled = false;
    const config = { params: accessToken ? { access: accessToken } : undefined };
    const load = scope === "event"
      ? api.get(`/events/${encodeURIComponent(slug)}`, config).then(({ data: event }) => ({ subject: event, bracket: null }), (reason) => {
        // Der Dienstplan braucht die Event-Seite nicht: Sieht die Leitung sie nicht (Entwurf, nur Vereinsverwaltung), kommen Name und
        // Tage aus dem Druck des Plans.
        if (dutyLead && String(params.get("teile") || "").includes("dienstplan")) return { subject: null, bracket: null };
        throw reason;
      })
      : api.get(`/tournaments/${encodeURIComponent(slug)}`, config).then(async ({ data: tournament }) => {
        // Die Rangliste gehört zur Druckansicht (#2121) - fehlt sie, bleibt der Rest druckbar.
        const [{ data: bracket }, standings] = await Promise.all([
          api.get(`/tournaments/${tournament.id}/bracket`, config),
          api.get(`/tournaments/${tournament.id}/standings`, config).then(({ data: rows }) => rows, () => []),
        ]);
        return { subject: tournament, bracket, standings: Array.isArray(standings) ? standings : [] };
      });
    load
      .then((next) => { if (!cancelled) setData(next); })
      .catch((reason) => { if (!cancelled) setError(formatRequestError(reason, "Die Druckansicht konnte nicht geladen werden.")); });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `teile` entscheidet nur beim ersten Laden, ob der Dienstplan einspringt
  }, [scope, slug, accessToken, dutyLead]);

  // Dienstplan nur auf Wunsch und nur für die Leitung - mit Telefon neu geladen, sobald das Häkchen sitzt.
  useEffect(() => {
    if (!wantsDuty || !dutyLead) return undefined;
    let cancelled = false;
    setDutyError("");
    api.get(`/admin/events/${encodeURIComponent(slug)}/duty/print`, { params: { phone: dutyPhone } })
      .then(({ data: next }) => { if (!cancelled) setDuty(next); })
      .catch((reason) => { if (!cancelled) setDutyError(formatRequestError(reason, "Der Dienstplan konnte nicht geladen werden.")); });
    return () => { cancelled = true; };
  }, [wantsDuty, dutyLead, slug, dutyPhone]);

  // Die Liste nur mit Recht und nur auf Wunsch - der Server lehnt alle anderen ab.
  useEffect(() => {
    if (!subject || !wantsList || !subject.can_check_in || list) return undefined;
    let cancelled = false;
    const request = scope === "event"
      ? api.get(`/events/${encodeURIComponent(subject.slug || subject.id)}/lead`, { params: { filter: "all" } }).then(({ data: lead }) => eventCheckinSections(lead))
      : api.get(`/tournaments/${subject.id}/print/checkin`).then(({ data: rows }) => tournamentCheckinSections(rows));
    request
      .then((sections) => { if (!cancelled) setList(sections); })
      .catch((reason) => { if (!cancelled) setListError(formatRequestError(reason, "Die Check-in-Liste konnte nicht geladen werden.")); });
    return () => { cancelled = true; };
  }, [scope, subject, wantsList, list]);

  const update = useCallback((changes) => {
    setParams((current) => {
      const next = new URLSearchParams(current);
      for (const [key, value] of Object.entries(changes)) {
        if (value) next.set(key, value);
        else next.delete(key);
      }
      return next;
    }, { replace: true });
  }, [setParams]);

  const togglePart = (key) => {
    const set = new Set(parts);
    if (set.has(key)) set.delete(key);
    else set.add(key);
    const ordered = PRINT_PARTS.map((part) => part.key).filter((item) => set.has(item) && (item !== "baum" || mode !== "pure"));
    update({ teile: ordered.join(",") || "none" });
  };

  const origin = typeof window === "undefined" ? "" : window.location.origin;
  const base = scope === "event" ? `/events/${subject?.slug || slug}` : `/tournaments/${subject?.slug || slug}`;
  // Zurück dorthin, wo der Druck-Knopf war - sonst zur Turnierseite (#2121: nicht immer zum Baum, den Liga & Co. nicht
  // haben); ein Zugangslink geht mit.
  const BACK = { spielplan: "/matches", baum: "/bracket", rangliste: "/standings" };
  const backQuery = accessToken ? `?access=${encodeURIComponent(accessToken)}` : "";
  const backTo = `${base}${scope === "event" ? "" : BACK[params.get("von")] || ""}${backQuery}`;
  const meta = subject
    ? [subject.start_date ? formatWhen(subject.start_date, { relative: false }) : null, subject.game ? gameLabel(subject.game) : null, subject.location || subject.venue_name || null].filter(Boolean).join(" · ")
    : "";

  // Der Turnierbaum misst Namen in der Druckschrift (#2719): ist sie geladen, wird neu gerechnet.
  const [fontsReady, setFontsReady] = useState(0);
  useEffect(() => {
    if (typeof document === "undefined" || !document.fonts?.load) return undefined;
    let alive = true;
    Promise.all(["400 9pt Outfit", "800 9pt Outfit"].map((font) => document.fonts.load(font)))
      .then(() => alive && setFontsReady((value) => value + 1), () => {});
    return () => { alive = false; };
  }, []);

  const sheets = useMemo(() => {
    if (!data) return [];
    const out = [];
    const push = (kind, pages, orientation, qrPath, qrLabel) => {
      if (!pages.length) {
        out.push({ kind, orientation, empty: true, qrPath, qrLabel });
        return;
      }
      pages.forEach((page) => out.push({ kind, orientation: page.orientation, page, qrPath, qrLabel }));
    };
    const avail = new Set(parts);
    if (scope === "tournament") {
      if (avail.has("baum")) push("baum", bracketPages(data.bracket, { orientation: treeOrientation }), treeOrientation, `${base}/bracket`, "Live-Turnierbaum");
      if (avail.has("tabelle")) push("tabelle", standingsPages(data.standings, { orientation: listOrientation, heats: isHeatSchedule(data.subject) }), listOrientation, `${base}/standings`, `Live-${partLabel("tabelle", mode)}`);
      if (avail.has("spielplan")) push("spielplan", schedulePages(data.bracket, { orientation: listOrientation, order: scheduleOrder }), listOrientation, `${base}/matches`, "Live-Spielplan");
    } else if (avail.has("tagesplan")) {
      push("tagesplan", dayPlanPages(data.subject, { orientation: listOrientation }), listOrientation, `${base}/live`, "Live beim Event");
    }
    if (avail.has("liste") && staff && list) push("liste", checkinPages(list, { orientation: listOrientation }), listOrientation, `${base}/leitung`, "Einlass in der Turnierleitung");
    if (avail.has("dienstplan") && dutyLead && duty) {
      push("dienstplan", dutyPrintPages(duty, { orientation: listOrientation, group: dutyGroup }), listOrientation, `${base}/dienst`, "Mein Dienst – für Eingeteilte");
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `fontsReady`: nach dem Laden der Druckschrift neu messen (lib/printView treeSlotFit)
  }, [data, parts, scope, treeOrientation, listOrientation, scheduleOrder, base, staff, list, mode, dutyLead, duty, dutyGroup, fontsReady]);

  const stamp = stampText(now);
  const printable = sheets.length > 0;
  const partOptions = printParts(scope, { staff, mode, duty: dutyLead });
  const dutyNotice = wantsDuty && duty ? (duty.draft ? "Der Dienstplan ist noch nicht veröffentlicht – gedruckt wird der Entwurf."
    : duty.pending ? "Der Dienstplan hat Änderungen, die noch nicht veröffentlicht sind – gedruckt wird der Stand der Verwaltung." : "") : "";

  return (
    <div className="tls-print-page min-h-screen bg-[#0A0A0A] text-white">
      <div className="tls-print-toolbar md:sticky md:top-0 z-20 border-b border-white/10 bg-[#0A0A0A]/95 backdrop-blur-sm" data-testid="print-toolbar">
        <div className="mx-auto max-w-[1180px] px-4 py-3 flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex min-w-0 items-center gap-3">
              <Link to={backTo} className="tls-btn tls-btn--quiet inline-flex min-h-11 shrink-0 items-center gap-2 px-3 py-2 rounded-sm text-xs font-bold uppercase tracking-wider">
                <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" /> Zurück
              </Link>
              <div className="min-w-0">
                <div className="tls-type-label text-white/55">Druckansicht</div>
                <div className="tls-wrap tls-wrap--title font-bold">{name || "…"}</div>
              </div>
            </div>
            <button type="button" onClick={() => window.print()} disabled={!printable} data-testid="print-button" className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 px-5 py-2 rounded-sm text-xs font-bold uppercase tracking-wider disabled:opacity-50">
              <Printer className="w-4 h-4" aria-hidden="true" /> Drucken
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-1">
            <fieldset className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <legend className="sr-only">Was gedruckt wird</legend>
              <span className="tls-type-label text-white/55" aria-hidden="true">Teile</span>
              {partOptions.map((part) => (
                <label key={part.key} className="inline-flex min-h-11 items-center gap-2 text-sm text-white/85 cursor-pointer">
                  <input type="checkbox" checked={parts.includes(part.key)} onChange={() => togglePart(part.key)} data-testid={`print-part-${part.key}`} className="h-4 w-4 accent-[var(--tls-cyan)]" />
                  {partLabel(part.key, mode)}
                </label>
              ))}
            </fieldset>
            {scope === "tournament" && mode !== "pure" ? (
              <Choice legend="Baum" name="baum" value={ORIENTATION_PARAM[treeOrientation]} options={[["quer", "Quer"], ["hoch", "Hoch"]]} onChange={(value) => update({ baum: value })} />
            ) : null}
            <Choice legend="Listen" name="listen" value={ORIENTATION_PARAM[listOrientation]} options={[["hoch", "Hoch"], ["quer", "Quer"]]} onChange={(value) => update({ listen: value })} />
            {scope === "tournament" && parts.includes("spielplan") ? (
              <Choice legend="Spielplan" name="plan" value={scheduleOrder === "station" ? "station" : "zeit"} options={[["zeit", "Nach Zeit"], ["station", "Nach Station"]]} onChange={(value) => update({ plan: value })} />
            ) : null}
            {wantsDuty && dutyLead ? (
              <>
                <Choice legend="Dienstplan" name="dienst" value={dutyGroup} onChange={(value) => update({ dienst: value })}
                  options={[["bereich", "Je Bereich"], ["tag", "Je Tag"], ...((duty?.shift_defs || []).length ? [["schicht", "Schicht-Spalten"]] : [])]} />
                <label className="inline-flex min-h-11 items-center gap-2 text-sm text-white/85 cursor-pointer">
                  <input type="checkbox" checked={dutyPhone} onChange={(event) => update({ telefon: event.target.checked ? "1" : "" })} data-testid="print-duty-phone"
                    className="h-4 w-4 accent-[var(--tls-cyan)]" />
                  Telefon der Ansprechpersonen
                </label>
              </>
            ) : null}
          </div>
          {dutyNotice ? <p className="text-sm text-white/85 border border-warn/40 bg-warn/10 rounded-sm px-3 py-2" role="status" data-testid="print-duty-notice">{dutyNotice}</p> : null}
          {dutyError ? <p className="text-sm text-white/85 border border-white/20 rounded-sm px-3 py-2" role="alert" data-testid="print-duty-error">{dutyError}</p> : null}
          <p className="text-xs text-white/60">
            {sheets.length ? `${sheets.length} ${sheets.length === 1 ? "Seite" : "Seiten"} A4 · ${stamp}. ` : ""}
            Am Handy öffnet „Drucken“ das Druck- bzw. Teilen-Menü – dort als PDF sichern oder an den Drucker schicken.
          </p>
          {listError ? <p className="text-sm text-white/85 border border-white/20 rounded-sm px-3 py-2" role="alert" data-testid="print-list-error">{listError}</p> : null}
        </div>
      </div>

      {error ? <p className="mx-auto max-w-[1180px] px-4 py-8 text-white/85" role="alert" data-testid="print-error">{error}</p> : null}
      {!error && !data ? <p className="mx-auto max-w-[1180px] px-4 py-8 text-white/60" data-testid="print-loading">Druckansicht wird vorbereitet …</p> : null}
      {data && !sheets.length && !error ? (
        <p className="mx-auto max-w-[1180px] px-4 py-8 text-white/70" data-testid="print-nothing">
          {wantsList && staff && !list && !listError ? "Check-in-Liste wird geladen …"
            : wantsDuty && dutyLead && !duty && !dutyError ? "Dienstplan wird geladen …" : "Nichts ausgewählt – oben mindestens einen Teil anhaken."}
        </p>
      ) : null}

      <div className="tls-print-desk" data-testid="print-sheets">
        {sheets.map((sheet, index) => {
          const zoom = Math.min(1, available / (PAPER[sheet.orientation].width * MM_TO_PX));
          return (
              <PrintSheet
                key={`${sheet.kind}-${index}`}
                zoom={zoom}
                orientation={sheet.orientation}
                kicker={sheet.page?.kicker || partLabel(sheet.kind, mode)}
                note={sheet.kind === "dienstplan" ? DUTY_NOTE : undefined}
                flag={sheet.kind === "dienstplan" && duty ? (duty.draft ? "Entwurf – noch nicht veröffentlicht" : duty.pending ? "Unveröffentlichte Änderungen" : "") : ""}
                title={name}
                meta={meta}
                stamp={stamp}
                qrUrl={`${origin}${sheet.qrPath}`}
                qrLabel={sheet.qrLabel}
                page={index + 1}
                pages={sheets.length}
                testId={`print-sheet-${sheet.kind}`}
              >
                {sheet.empty ? <p className="tls-print-empty">{EMPTY_TEXT[sheet.kind]}</p> : null}
                {!sheet.empty && sheet.kind === "baum" ? <TreeBody page={sheet.page} /> : null}
                {!sheet.empty && sheet.kind === "tabelle" ? <StandingsBody page={sheet.page} nameLabel={nameHead(subject)} /> : null}
                {!sheet.empty && sheet.kind === "spielplan" ? <ScheduleBody page={sheet.page} /> : null}
                {!sheet.empty && sheet.kind === "liste" ? <CheckinBody page={sheet.page} extraLabel={scope === "event" ? "Begleitung" : "Station"} /> : null}
                {!sheet.empty && sheet.kind === "tagesplan" ? <DayPlanBody page={sheet.page} /> : null}
                {!sheet.empty && sheet.kind === "dienstplan" ? <DutyPlanBody page={sheet.page} /> : null}
              </PrintSheet>
          );
        })}
      </div>
    </div>
  );
}
