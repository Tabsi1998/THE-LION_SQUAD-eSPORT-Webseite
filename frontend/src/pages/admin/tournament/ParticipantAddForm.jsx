// Turnier-Bearbeitung (#223): Teilnehmer von Hand hinzufügen. Konten kommen seit #1354 aus der Personensuche (Name und
// Bild, keine E-Mail-Adressen), Teams aus einer eigenen kleinen Auswahl - fehlt dafür ein Recht, steht ein Satz da.
import { REGISTRATION_ADD_STATUS_OPTIONS } from "@/lib/tournamentLabels";
import { PersonPicker } from "@/components/tls/PersonPicker";
import { collectsOnsite } from "@/lib/onsiteFees";
import { Fld } from "./PrizeEditor";
import { SelectField } from "./TournamentEditForm";

export function ParticipantAddForm({ form, tournament, person = null, onPerson, teams, teamsError = "", noShowRegistrations, onChange, onSubmit }) {
  const isTeamTournament = (tournament?.team_mode || "solo") !== "solo";
  const teamOptions = [
    ["", "— Team auswählen —"],
    ...(teams || []).map((team) => [team.id, team.tag ? `[${team.tag}] ${team.name}` : team.name]),
  ];
  // Startgeld vor Ort (#2903): Nachzügler mit Konto zahlen beim Check-in - Gäste und Teams bleiben ohne, und das steht da.
  const onsiteFee = collectsOnsite(tournament);
  const replaceOptions = [
    ["", "Kein Ersatz"],
    ...(noShowRegistrations || []).map((r) => [r.id, r.display_name || r.ingame_name || r.user?.display_name || r.id]),
  ];
  return (
    <form onSubmit={onSubmit} className="border border-white/10 rounded-sm bg-[#121212] p-5 space-y-3" data-testid="participant-add-form">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div>
          <div className="tls-type-small font-bold text-brand">{isTeamTournament ? "Team hinzufügen" : "Teilnehmer hinzufügen"}</div>
          <div className="tls-type-small text-white/45 mt-1">{isTeamTournament ? "Bei Team-Turnieren zählt jedes Team als Startplatz." : "Konto suchen und wählen. Ohne Konto bleibt es ein manueller Gast – dann reicht der Anzeigename."}</div>
        </div>
        <button type="submit" data-testid="participant-add-submit" className="px-4 py-2 bg-brand text-black tls-type-label rounded-sm">Hinzufügen</button>
      </div>
      <div className="grid md:grid-cols-3 gap-3">
        {isTeamTournament ? (
          teamsError ? (
            <div className="min-w-0" data-testid="participant-add-teams-error">
              <div className="tls-type-label text-white/60 mb-1.5">Team</div>
              <p className="tls-type-small text-white/55 border border-white/10 rounded-sm px-3 py-2">{teamsError}</p>
            </div>
          ) : (
            <SelectField label="Team" value={form.team_id} onChange={(v)=>onChange("team_id", v)} options={teamOptions} testId="participant-add-team" />
          )
        ) : (
          <PersonPicker purpose="tournament" contextId={tournament?.id} value={person} onChange={onPerson} label="Konto (leer = manueller Gast)" placeholder="Name tippen …" testId="participant-add-user" />
        )}
        <Fld label="Anzeigename" value={form.display_name} onChange={(v)=>onChange("display_name", v)} testId="participant-add-display" />
        <Fld label="Spielname" value={form.ingame_name} onChange={(v)=>onChange("ingame_name", v)} testId="participant-add-ingame" />
        <Fld label="Discord" value={form.discord} onChange={(v)=>onChange("discord", v)} testId="participant-add-discord" />
        <SelectField label="Status" value={form.status} onChange={(v)=>onChange("status", v)} options={REGISTRATION_ADD_STATUS_OPTIONS} testId="participant-add-status" />
        <Fld label="Setzplatz" type="number" value={form.seed} onChange={(v)=>onChange("seed", v)} testId="participant-add-seed" />
        <SelectField label="Ersetzt Nicht-Erschienen" value={form.replace_registration_id} onChange={(v)=>onChange("replace_registration_id", v)} options={replaceOptions} />
      </div>
      {onsiteFee && !isTeamTournament && person ? (
        <label className="flex items-start gap-3 tls-type-small text-white/80" data-testid="participant-add-fee">
          <input type="checkbox" checked={form.collect_fee_onsite !== false} onChange={(e)=>onChange("collect_fee_onsite", e.target.checked)} className="mt-0.5 h-5 w-5 shrink-0 accent-brand" data-testid="participant-add-fee-onsite" />
          <span>Startgeld vor Ort kassieren<br /><span className="text-white/45">Steht danach in der Kasse unter „noch offen“ – bar oder Karte beim Check-in, mit Beleg.</span></span>
        </label>
      ) : null}
      {onsiteFee && (isTeamTournament || !person) ? (
        <p className="tls-type-small text-white/55" data-testid="participant-add-fee-none">{isTeamTournament ? "Von Hand eingetragene Teams" : "Ein manueller Gast ohne Konto"} zahlt hier kein Startgeld – die Kasse braucht für den Beleg eine Person mit Konto.</p>
      ) : null}
    </form>
  );
}
