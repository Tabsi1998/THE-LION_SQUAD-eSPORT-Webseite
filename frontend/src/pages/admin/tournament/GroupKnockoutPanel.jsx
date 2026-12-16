// Gruppenphase → K.-o.-Phase (#1778, Teil 2): in der Verwaltung, Reiter „Gruppen“.
// - K.-o.-Phase aus den Gruppen anlegen: Weiterkommer je Gruppe, Spiel um Platz 3, Best of je Phase und Runde.
// - Übersicht „wer zieht ein“ je Gruppe, mit Freilosen und offenen Gleichständen.
// - Entscheidung bei Gleichstand: Reihenfolge und Begründung (steht im Protokoll).
// - Setzmuster (Teil 3): Kreuzsetzung oder Auslosung, sobald alle Gruppen fertig sind.
// Der Server rechnet alles; die Seite zeigt nur und schickt die Eingaben.
import { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowDown, ArrowUp } from "lucide-react";
import { toast } from "sonner";
import { api, formatRequestError } from "@/lib/api";
import { CheckField, SelectField, TextAreaField, TextField } from "@/components/tls/FormFields";
import { bestOfForm, bestOfPayload, formatPath, knockoutRounds, roundLabel } from "@/lib/groupKnockout";

const REASON_MIN = 5;
const SEEDINGS = [
  ["cross", "Kreuzsetzung (A1 gegen B2 …)"],
  ["draw", "Auslosung nach der Gruppenphase"],
];

function TieDecision({ tournamentId, group, tie, nameOf, onDecided }) {
  const [order, setOrder] = useState(tie.registration_ids);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const move = (index, step) => setOrder((current) => {
    const next = [...current];
    [next[index], next[index + step]] = [next[index + step], next[index]];
    return next;
  });
  const submit = async () => {
    setBusy(true);
    try {
      await api.post(`/tournaments/${tournamentId}/groups/${group.id}/tie-decision`, { order, reason: reason.trim() });
      toast.success(`Reihenfolge in ${group.name} festgelegt.`);
      onDecided();
    } catch (error) {
      toast.error(formatRequestError(error, "Die Reihenfolge konnte nicht gespeichert werden."));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="mt-3 border border-brand/40 bg-brand/5 rounded-sm p-3 space-y-2" data-testid={`gko-tie-${group.group_key}`}>
      <div className="tls-type-label text-brand">Gleichstand um Platz {tie.places.join(", ")}</div>
      <p className="tls-type-small text-white/60">Die Tabellenregeln trennen sie nicht. Lege die Reihenfolge fest, Beste zuerst.</p>
      <ol className="space-y-1">
        {order.map((rid, index) => (
          <li key={rid} className="flex items-center gap-2 min-w-0" data-testid="gko-tie-row">
            <span className="tls-type-label text-white/50 w-6 shrink-0">{tie.places[index]}.</span>
            <span className="flex-1 min-w-0 tls-type-small text-white/85 tls-wrap tls-wrap--name">{nameOf(rid)}</span>
            <button type="button" aria-label={`${nameOf(rid)} nach oben`} disabled={index === 0 || busy} onClick={() => move(index, -1)} className="tls-btn tls-btn--quiet p-1 rounded-sm" data-testid="gko-tie-up"><ArrowUp className="w-4 h-4" aria-hidden="true" /></button>
            <button type="button" aria-label={`${nameOf(rid)} nach unten`} disabled={index === order.length - 1 || busy} onClick={() => move(index, 1)} className="tls-btn tls-btn--quiet p-1 rounded-sm" data-testid="gko-tie-down"><ArrowDown className="w-4 h-4" aria-hidden="true" /></button>
          </li>
        ))}
      </ol>
      <TextAreaField label="Begründung (steht im Protokoll)" value={reason} onChange={setReason} rows={2} required testId={`gko-tie-reason-${group.group_key}`} placeholder="z. B. Losentscheid vor Ort" />
      <button type="button" onClick={submit} disabled={busy || reason.trim().length < REASON_MIN} className="tls-btn tls-btn--primary px-4 py-2 rounded-sm tls-type-label" data-testid={`gko-tie-submit-${group.group_key}`}>
        {busy ? "Wird gespeichert …" : "Reihenfolge festlegen"}
      </button>
    </div>
  );
}

function Advancement({ tournamentId, rows, groups, nameOf, onDecided }) {
  const groupByKey = Object.fromEntries(groups.map((group) => [group.group_key, group]));
  return (
    <div className="grid md:grid-cols-2 gap-3" data-testid="gko-advancement">
      {rows.map((row) => {
        const group = groupByKey[row.group_key] || { id: row.group_key, name: `Gruppe ${row.group_key}`, group_key: row.group_key };
        const places = Object.entries(row.places || {}).sort(([a], [b]) => Number(a) - Number(b));
        return (
          <div key={row.group_key} className="border border-white/10 rounded-sm bg-[#121212] p-3 min-w-0" data-testid={`gko-group-${row.group_key}`}>
            <div className="flex items-center justify-between gap-2">
              <h4 className="tls-type-card">{group.name}</h4>
              <span className={`tls-type-label ${row.complete ? "text-brand" : "text-white/45"}`} data-testid="gko-group-state">
                {row.complete ? "Fertig" : "Läuft noch"}
              </span>
            </div>
            {places.length > 0 && (
              <ul className="mt-2 space-y-1">
                {places.map(([place, rid]) => (
                  <li key={place} className="flex gap-2 tls-type-small text-white/85 min-w-0" data-testid="gko-place">
                    <span className="text-brand w-6 shrink-0">{place}.</span>
                    <span className="min-w-0 tls-wrap tls-wrap--name">{nameOf(rid)}</span>
                  </li>
                ))}
              </ul>
            )}
            {(row.byes || []).length > 0 && (
              <p className="mt-2 tls-type-small text-white/60" data-testid="gko-byes">Freilos auf Platz {row.byes.join(", ")} – der Gegner kommt kampflos weiter.</p>
            )}
            {!row.complete && places.length === 0 && <p className="mt-2 tls-type-small text-white/45">Zieht nach dem letzten Spiel der Gruppe ein.</p>}
            {(row.ties || []).map((tie) => (
              <TieDecision key={tie.places.join("-")} tournamentId={tournamentId} group={group} tie={tie} nameOf={nameOf} onDecided={onDecided} />
            ))}
          </div>
        );
      })}
    </div>
  );
}

export function GroupKnockoutPanel({ tournament, groups, registrations, runConfirmed, onChanged }) {
  const tid = tournament.id;
  const [overview, setOverview] = useState(null);
  const [advancement, setAdvancement] = useState([]);
  const [form, setForm] = useState({ group: "", knockout: "", rounds: {}, bronze: "" });
  const [perGroup, setPerGroup] = useState("2");
  const [bronze, setBronze] = useState(Boolean(tournament.bronze_match));
  const [seeding, setSeeding] = useState("cross");
  const [draw, setDraw] = useState({ seeding: "cross", drawn: false });
  const [busy, setBusy] = useState("");

  const load = useCallback(async () => {
    try {
      const [{ data: best }, { data: adv }] = await Promise.all([
        api.get(`/tournaments/${tid}/groups/best-of`),
        api.get(`/tournaments/${tid}/groups/advancement`),
      ]);
      setOverview(best);
      setForm(bestOfForm(best));
      setAdvancement(adv?.groups || []);
      setDraw({ seeding: adv?.seeding || "cross", drawn: Boolean(adv?.drawn) });
      if (adv?.seeding) setSeeding(adv.seeding);
      if (best?.knockout) {
        setBronze(Boolean(best.knockout.has_bronze));
        if (best.knockout.per_group) setPerGroup(String(best.knockout.per_group));
      }
    } catch (error) {
      toast.error(formatRequestError(error, "K.-o.-Phase konnte nicht geladen werden."));
    }
  }, [tid]);
  useEffect(() => { load(); }, [load]);

  const nameOf = useMemo(() => {
    const names = Object.fromEntries((registrations || []).map((row) => [row.id, row.display_name]));
    return (rid) => names[rid] || "—";
  }, [registrations]);

  const exists = Boolean(overview?.knockout);
  const totalRounds = exists ? overview.knockout.rounds.length : knockoutRounds(groups.length, perGroup);
  const tournamentBestOf = overview?.tournament_best_of || tournament.best_of || 1;
  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  const setRound = (round, value) => setForm((current) => ({ ...current, rounds: { ...current.rounds, [round]: value } }));

  const after = () => { load(); onChanged?.(); };
  const create = async () => {
    setBusy("create");
    const body = { per_group: parseInt(perGroup, 10) || 2, bronze_match: bronze, seeding, best_of: bestOfPayload(form, totalRounds) };
    const data = await runConfirmed(
      async (force) => (await api.post(`/tournaments/${tid}/groups/knockout${force ? "?force=true" : ""}`, body)).data,
      { title: "K.-o.-Phase neu anlegen?", confirmLabel: "Neu anlegen", failure: "K.-o.-Phase konnte nicht angelegt werden." },
    );
    setBusy("");
    if (!data) return;
    toast.success(`K.-o.-Phase mit ${data.match_count} Spielen angelegt.`);
    after();
  };
  const saveBestOf = async () => {
    setBusy("best-of");
    try {
      const { data } = await api.put(`/tournaments/${tid}/groups/best-of`, bestOfPayload(form, totalRounds));
      toast.success(data.kept
        ? `Best of gespeichert. ${data.kept === 1 ? "1 Spiel behält" : `${data.kept} Spiele behalten`} seinen Wert (begonnen, gewertet oder einzeln geändert).`
        : "Best of gespeichert.");
      after();
    } catch (error) {
      toast.error(formatRequestError(error, "Best of konnte nicht gespeichert werden."));
    } finally {
      setBusy("");
    }
  };

  if (!groups.length) return null;
  const placeholder = (fallback) => `wie ${fallback}`;
  return (
    <section className="mt-6 border border-white/10 rounded-sm bg-[#121212] p-4 space-y-4 min-w-0" data-testid="gko-panel" aria-labelledby="gko-title">
      <div>
        <div className="tls-type-label text-brand">Nach den Gruppen</div>
        <h3 id="gko-title" className="tls-type-card">K.-o.-Phase</h3>
        <p className="tls-type-small text-white/60 mt-1">
          {!exists
            ? "Legt den Baum aus den Gruppenplätzen an. Über Kreuz (A1 gegen B2, B1 gegen A2 …) ziehen fertige Gruppen sofort ein; bei der Auslosung lost der Server, sobald alle Gruppen fertig sind."
            : draw.seeding !== "draw"
              ? "Die Platzierten ziehen über Kreuz in den Baum ein, sobald ihre Gruppe fertig ist."
              : draw.drawn
                ? "Ausgelost: Die Paarungen der ersten Runde stehen im Baum (Protokoll: Auslosung K.-o.-Phase)."
                : "Auslosung: Sind alle Gruppen fertig und alle Gleichstände entschieden, lost der Server die erste Runde – Gruppensieger gegen Zweite, möglichst nicht aus derselben Gruppe."}
        </p>
      </div>

      {!exists && (
        <div className="grid sm:grid-cols-2 gap-3">
          <TextField label="Weiterkommer je Gruppe" type="number" min="1" max="8" value={perGroup} onChange={setPerGroup} testId="gko-per-group" />
          <CheckField label="Spiel um Platz 3" checked={bronze} onChange={setBronze} testId="gko-bronze" />
          <SelectField label="Setzmuster" value={seeding} onChange={setSeeding} options={SEEDINGS} testId="gko-seeding" />
        </div>
      )}

      <fieldset className="space-y-3" data-testid="gko-best-of">
        <legend className="tls-type-label text-white/70">Best of je Phase und Runde</legend>
        <p className="tls-type-small text-white/45">Leer heißt: wie die Phase bzw. wie am Turnier (Best of {tournamentBestOf}). Gewertete und begonnene Spiele behalten ihren Wert.</p>
        <div className="grid sm:grid-cols-2 gap-3">
          <TextField label="Gruppenphase" type="number" min="1" value={form.group} onChange={(v) => set("group", v)} placeholder={placeholder(`Turnier (${tournamentBestOf})`)} testId="gko-bo-group" />
          <TextField label="K.-o.-Phase" type="number" min="1" value={form.knockout} onChange={(v) => set("knockout", v)} placeholder={placeholder(`Turnier (${tournamentBestOf})`)} testId="gko-bo-knockout" />
          {Array.from({ length: totalRounds }, (_, index) => index + 1).map((round) => (
            <TextField key={round} label={roundLabel(round, totalRounds)} type="number" min="1" value={form.rounds[round] || ""} onChange={(v) => setRound(round, v)} placeholder={placeholder("K.-o.-Phase")} testId={`gko-bo-round-${round}`} />
          ))}
          {bronze && totalRounds >= 2 && (
            <TextField label="Spiel um Platz 3" type="number" min="1" value={form.bronze} onChange={(v) => set("bronze", v)} placeholder={placeholder("Finale")} testId="gko-bo-bronze" />
          )}
        </div>
        {totalRounds > 0 && (
          <p className="tls-type-small text-white/80 [overflow-wrap:anywhere]" data-testid="gko-path">{formatPath(form, totalRounds, tournamentBestOf, { bronze })}</p>
        )}
      </fieldset>

      <div className="flex flex-wrap gap-2">
        {exists ? (
          <>
            <button type="button" onClick={saveBestOf} disabled={!!busy} className="tls-btn tls-btn--primary px-4 py-2 rounded-sm tls-type-label" data-testid="gko-save-best-of">
              {busy === "best-of" ? "Wird gespeichert …" : "Best of speichern"}
            </button>
            <button type="button" onClick={create} disabled={!!busy} className="tls-btn tls-btn--secondary px-4 py-2 rounded-sm tls-type-label" data-testid="gko-create">
              K.-o.-Phase neu anlegen
            </button>
          </>
        ) : (
          <button type="button" onClick={create} disabled={!!busy || totalRounds < 1} className="tls-btn tls-btn--primary px-4 py-2 rounded-sm tls-type-label" data-testid="gko-create">
            {busy === "create" ? "Wird angelegt …" : "K.-o.-Phase aus Gruppen anlegen"}
          </button>
        )}
      </div>

      {exists && advancement.length > 0 && (
        <div>
          <h4 className="tls-type-label text-white/70 mb-2">Wer zieht ein</h4>
          <Advancement tournamentId={tid} rows={advancement} groups={groups} nameOf={nameOf} onDecided={after} />
        </div>
      )}
    </section>
  );
}
