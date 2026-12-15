import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { BookmarkPlus, Copy, Eye, Pencil, Plus, Trash2 } from "lucide-react";
import { api, formatApiError } from "@/lib/api";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { AdminFormPage, FormActions, FormGrid, FormSection } from "@/components/tls/AdminForm";
import { SelectField, TextField } from "@/components/tls/FormFields";
import { useConfirm, usePrompt } from "@/components/tls/ConfirmDialog";
import { gameOptionLabel, selectableGames } from "@/lib/gameLabels";
import {
  answersPayload, answersProblem, previewRows, stageLines, suggestedDeadline, suggestedGameId, templateFacts, templateId,
  templateSource, timingLines,
} from "@/lib/tournamentTemplates";

const EMPTY_ANSWERS = { title: "", start_date: "", registration_open_until: "", location: "", event_id: "", game_id: "" };
const errorText = (error, fallback) => formatApiError(error?.response?.data?.detail) || fallback;

// Turnier aus Vorlage (#1658): Vorlage wählen, Titel, Beginn, Ort und Anmeldeschluss eintragen, Vorschau ansehen,
// als Entwurf anlegen. `?copy=<Turnier>` kopiert ein bestehendes Turnier („Als Vorlage kopieren“ in der Liste).
export default function AdminTournamentFromTemplatePage() {
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const copyId = params.get("copy") || "";
  const confirm = useConfirm();
  const prompt = usePrompt();
  const [lists, setLists] = useState({ builtin: [], saved: [] });
  const [copySource, setCopySource] = useState(null);
  const [games, setGames] = useState([]);
  const [events, setEvents] = useState([]);
  const [tournaments, setTournaments] = useState([]);
  const [chosenId, setChosenId] = useState("");
  const [answers, setAnswers] = useState(EMPTY_ANSWERS);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const previewRef = useRef(null);

  const load = useCallback(() => api.get("/tournament-templates").then(({ data }) => {
    setLists({ builtin: data?.builtin || [], saved: data?.saved || [] });
  }).catch((error) => toast.error(errorText(error, "Die Vorlagen konnten nicht geladen werden."))), []);

  useEffect(() => {
    load();
    api.get("/games").then(({ data }) => setGames(Array.isArray(data) ? data : [])).catch(() => setGames([]));
    api.get("/events?include_drafts=true").then(({ data }) => setEvents(Array.isArray(data) ? data : [])).catch(() => setEvents([]));
    // Bestehendes Turnier als Quelle (#1658) - dieselbe Liste wie die Turnierverwaltung, ohne Liga-Staffeln.
    api.get("/tournaments?include_drafts=true&managed=true&league=exclude&limit=500")
      .then(({ data }) => setTournaments(Array.isArray(data) ? data : [])).catch(() => setTournaments([]));
  }, [load]);

  useEffect(() => {
    if (!copyId) {
      setCopySource(null);
      return;
    }
    api.get(`/tournaments/${encodeURIComponent(copyId)}?include_draft=true`).then(({ data }) => {
      const source = { kind: "tournament", id: data.id, name: `Kopie von „${data.title}“`, settings: data, stages: [], timing: {}, needs_game: false };
      setCopySource(source);
      setChosenId(templateId(source));
      setAnswers((current) => ({ ...current, title: current.title || data.title || "" }));
    }).catch((error) => toast.error(errorText(error, "Das Turnier zum Kopieren wurde nicht gefunden.")));
  }, [copyId]);

  // Am Handy steht die Vorschau unter dem Formular: nach „Vorschau zeigen“ springt die Seite hin - ohne Gleiten.
  useEffect(() => {
    const box = previewRef.current;
    if (!preview || !box) return;
    const { top, bottom } = box.getBoundingClientRect();
    if (top < 0 || bottom > window.innerHeight) box.scrollIntoView?.({ block: "start", behavior: "auto" });
  }, [preview]);

  const all = useMemo(() => [...(copySource ? [copySource] : []), ...lists.saved, ...lists.builtin], [copySource, lists]);
  const chosen = all.find((template) => templateId(template) === chosenId) || null;
  const needsGame = !!chosen?.needs_game;

  const choose = (template) => {
    setChosenId(templateId(template));
    setPreview(null);
    setProblem("");
    setAnswers((current) => ({ ...current, game_id: current.game_id || suggestedGameId(template, games) }));
  };
  const set = (key, value) => {
    setAnswers((current) => ({ ...current, [key]: value }));
    setPreview(null);
    setProblem("");
  };

  const body = () => ({ source: templateSource(chosen), answers: answersPayload(answers, { needsGame }) });
  const check = () => {
    const missing = answersProblem(answers, { needsGame });
    setProblem(missing);
    return !missing;
  };

  const showPreview = async () => {
    if (!chosen || !check()) return;
    setBusy(true);
    try {
      const { data } = await api.post("/tournament-templates/preview", body());
      setPreview(data);
    } catch (error) {
      setProblem(errorText(error, "Die Vorschau ging nicht."));
    } finally {
      setBusy(false);
    }
  };

  const submit = async (event) => {
    event.preventDefault();
    if (!chosen || !check()) return;
    // Erst die Vorschau, dann anlegen: der Knopf zeigt beim ersten Mal, was entsteht.
    if (!preview) {
      await showPreview();
      return;
    }
    setBusy(true);
    try {
      const { data } = await api.post("/tournament-templates/create", body());
      toast.success("Turnier als Entwurf angelegt.");
      nav(`/admin/tournaments/${data.id}`);
    } catch (error) {
      setProblem(errorText(error, "Das Turnier konnte nicht angelegt werden."));
      setBusy(false);
    }
  };

  // Das kopierte Turnier für später unter einem Namen speichern - danach steht es unter „Eigene Vorlagen“.
  const saveCopy = async (template) => {
    const name = await prompt({
      title: "Als Vorlage speichern",
      description: "Format, Regeln, Preise, Planung und Phasen werden gespeichert – ohne Titel, Datum, Ort, Teilnehmer und Startgeld.",
      label: "Name der Vorlage", defaultValue: template.settings?.title || "", required: true, multiline: false, confirmLabel: "Speichern",
      submit: async (value) => {
        try {
          await api.post("/tournament-templates", { tournament_id: template.id, name: value.trim() });
          return "";
        } catch (error) {
          return errorText(error, "Die Vorlage konnte nicht gespeichert werden.");
        }
      },
    });
    if (name) {
      toast.success("Vorlage gespeichert.");
      load();
    }
  };

  const rename = async (template) => {
    const name = await prompt({
      title: "Vorlage umbenennen", label: "Name", defaultValue: template.name, required: true, multiline: false, confirmLabel: "Umbenennen",
      submit: async (value) => {
        try {
          await api.patch(`/tournament-templates/${template.id}`, { name: value.trim() });
          return "";
        } catch (error) {
          return errorText(error, "Umbenennen ging nicht.");
        }
      },
    });
    if (name) load();
  };

  const remove = async (template) => {
    const ok = await confirm({
      title: "Vorlage entfernen?", description: `„${template.name}“ steht danach nicht mehr zur Wahl. Turniere, die daraus entstanden sind, bleiben.`,
      confirmLabel: "Entfernen", tone: "danger",
    });
    if (!ok) return;
    try {
      await api.delete(`/tournament-templates/${template.id}`);
      if (chosenId === templateId(template)) setChosenId("");
      toast.success("Vorlage entfernt.");
      load();
    } catch (error) {
      toast.error(errorText(error, "Entfernen ging nicht."));
    }
  };

  const deadlineHint = chosen ? suggestedDeadline(answers.start_date, chosen.timing) : "";
  const aside = (
    <TemplatePreview chosen={chosen} preview={preview} busy={busy} onPreview={showPreview} boxRef={previewRef} />
  );

  return (
    <AdminLayout>
      <AdminFormPage
        eyebrow="Turniere" title="Turnier aus Vorlage" backTo="/admin/tournaments" backLabel="Zurück zu den Turnieren"
        intro="Vorlage wählen, Titel und Datum eintragen, Vorschau ansehen – das Turnier entsteht als Entwurf mit Format, Regeln, Planung und Phasen der Vorlage. Teilnehmer, Ergebnisse und Startgeld kommen nie mit."
        onSubmit={submit} aside={aside} testId="template-form"
        actions={chosen ? (
          <FormActions submitLabel={preview ? "Als Entwurf anlegen" : "Vorschau zeigen"} savingLabel="Einen Moment …" saving={busy} submitTestId="template-create" icon={Plus}
            cancelTo="/admin/tournaments" hint={problem ? <span className="text-warn" data-testid="template-problem">{problem}</span> : null} />
        ) : null}
      >
        <FormSection title="1. Vorlage wählen" testId="template-pick">
          <div className="mb-5 max-w-md">
            <SelectField label="Bestehendes Turnier kopieren" value={copyId} testId="template-copy-select"
              onChange={(id) => setParams(id ? { copy: id } : {}, { replace: true })}
              options={[["", "— Turnier wählen —"], ...tournaments.map((t) => [t.id, t.title])]} />
          </div>
          {copySource ? (
            <TemplateGroup title="Kopieren" templates={[copySource]} chosenId={chosenId} onChoose={choose} onSave={saveCopy} />
          ) : null}
          <TemplateGroup title="Eigene Vorlagen" templates={lists.saved} chosenId={chosenId} onChoose={choose} onRename={rename} onRemove={remove}
            empty="Noch keine eigenen Vorlagen – in der Turnierliste führt „Als Vorlage“ zu einem Turnier, dort speichert „Als Vorlage speichern“ es unter einem Namen." />
          <TemplateGroup title="Fertige Vorlagen" templates={lists.builtin} chosenId={chosenId} onChoose={choose} />
        </FormSection>
        {chosen ? (
          <FormSection title="2. Was sich ändert" testId="template-answers">
            <FormGrid>
              <TextField label="Titel" value={answers.title} onChange={(v) => set("title", v)} required maxLength={200} testId="template-title" className="sm:col-span-2" />
              {needsGame ? (
                <SelectField label="Spiel" value={answers.game_id} onChange={(v) => set("game_id", v)} required testId="template-game"
                  options={[["", "— auswählen —"], ...selectableGames(games, answers.game_id).map((g) => [g.id, gameOptionLabel(g)])]} />
              ) : null}
              <TextField label="Beginn" type="datetime-local" value={answers.start_date} onChange={(v) => set("start_date", v)} testId="template-start"
                hint={answers.event_id && !answers.start_date ? "Leer: der Beginn des Events." : timingLines(chosen.timing).slice(0, 2).join(" · ")} />
              <TextField label="Anmeldeschluss" type="datetime-local" value={answers.registration_open_until} onChange={(v) => set("registration_open_until", v)}
                testId="template-deadline" hint={deadlineHint && !answers.registration_open_until ? "Leer: wie in der Vorlage, vor dem Beginn." : ""} />
              <TextField label="Ort" value={answers.location} onChange={(v) => set("location", v)} maxLength={200} testId="template-location"
                hint={answers.event_id ? "Leer: der Ort des Events." : ""} />
              <SelectField label="Event" value={answers.event_id} onChange={(v) => set("event_id", v)} testId="template-event"
                options={[["", "— ohne Event —"], ...events.map((e) => [e.id, e.name || e.title || e.slug])]} />
            </FormGrid>
          </FormSection>
        ) : null}
      </AdminFormPage>
    </AdminLayout>
  );
}

function TemplateGroup({ title, templates, chosenId, onChoose, onRename, onRemove, onSave, empty }) {
  return (
    <div className="mb-5 last:mb-0">
      <h3 className="tls-type-label text-white/55 mb-2">{title}</h3>
      {templates.length === 0 ? (
        empty ? <p className="tls-type-small text-quiet" data-testid="template-saved-empty">{empty}</p> : null
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {templates.map((template) => (
            <TemplateCard key={templateId(template)} template={template} chosen={chosenId === templateId(template)}
              onChoose={onChoose} onRename={onRename} onRemove={onRemove} onSave={onSave} />
          ))}
        </ul>
      )}
    </div>
  );
}

// Karte (#1658): ruhig - die Karten heben sich beim Zeigen sanft an (`tls-card`, nur transform, mit „Bewegung reduzieren“
// still). Die gewählte trägt den blauen Rand.
function TemplateCard({ template, chosen, onChoose, onRename, onRemove, onSave }) {
  const id = templateId(template);
  return (
    <li className={`tls-card relative flex flex-col rounded-sm border bg-[#121212] p-4 ${chosen ? "border-brand" : "border-white/10 hover:border-brand/40"}`}
      data-testid={`template-card-${id}`}>
      <button type="button" onClick={() => onChoose(template)} aria-pressed={chosen} className="text-left min-w-0 flex-1" data-testid={`template-choose-${id}`}>
        <span className="flex items-center gap-2 font-semibold [overflow-wrap:anywhere]">
          {template.kind === "tournament" ? <Copy className="h-4 w-4 shrink-0 text-brand" aria-hidden="true" /> : null}
          {template.name}
        </span>
        {template.summary ? <span className="mt-1 block tls-type-small text-white/55">{template.summary}</span> : null}
        {template.kind === "saved" && template.source_title ? (
          <span className="mt-1 block tls-type-small text-white/55">aus „{template.source_title}“{template.game_name ? ` · ${template.game_name}` : ""}</span>
        ) : null}
        <span className="mt-2 block tls-type-label text-white/45">{templateFacts(template).join(" · ")}</span>
      </button>
      {onSave ? (
        <div className="mt-2 -mb-2 flex justify-end border-t border-white/5 pt-2">
          <button type="button" onClick={() => onSave(template)} data-testid="template-save-copy"
            className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 rounded-sm px-3 py-2 tls-type-label">
            <BookmarkPlus className="h-4 w-4" aria-hidden="true" /> Als Vorlage speichern
          </button>
        </div>
      ) : null}
      {onRename || onRemove ? (
        <div className="mt-2 -mb-2 -mr-2 flex justify-end gap-1 border-t border-white/5 pt-1">
          <button type="button" onClick={() => onRename(template)} aria-label={`Umbenennen: ${template.name}`} title="Umbenennen"
            className="inline-flex h-11 w-11 items-center justify-center rounded-sm hover:text-brand" data-testid={`template-rename-${template.id}`}>
            <Pencil className="h-4 w-4" aria-hidden="true" />
          </button>
          <button type="button" onClick={() => onRemove(template)} aria-label={`Entfernen: ${template.name}`} title="Entfernen"
            className="inline-flex h-11 w-11 items-center justify-center rounded-sm hover:text-live" data-testid={`template-remove-${template.id}`}>
            <Trash2 className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      ) : null}
    </li>
  );
}

function TemplatePreview({ chosen, preview, busy, onPreview, boxRef }) {
  if (!chosen) {
    return <p className="tls-type-small text-quiet" data-testid="template-preview-empty">Wähle links eine Vorlage – hier steht dann, was entsteht.</p>;
  }
  const stages = preview?.stages || chosen.stages || [];
  return (
    <section ref={boxRef} className="scroll-mt-20 rounded-sm border border-white/10 bg-[#121212] p-4" data-testid="template-preview">
      <h2 className="tls-type-label text-brand">3. Vorschau</h2>
      {preview ? (
        <dl className="mt-3 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1.5 tls-type-small">
          {previewRows(preview).map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-white/50">{label}</dt>
              <dd className="[overflow-wrap:anywhere]" data-testid={`template-preview-${label}`}>{value}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <p className="mt-2 tls-type-small text-white/55">Prüft die Angaben und zeigt alle Einstellungen, bevor etwas angelegt wird.</p>
      )}
      {stages.length ? (
        <div className="mt-3">
          <div className="tls-type-label text-white/50">Phasen</div>
          <ul className="mt-1 tls-type-small" data-testid="template-preview-stages">
            {stageLines(stages).map((line) => <li key={line}>{line}</li>)}
          </ul>
        </div>
      ) : null}
      <button type="button" onClick={onPreview} disabled={busy} data-testid="template-preview-button"
        className="tls-btn tls-btn--secondary mt-4 inline-flex min-h-11 items-center gap-2 rounded-sm px-3 py-2 tls-type-label disabled:opacity-50">
        <Eye className="h-4 w-4" aria-hidden="true" /> {preview ? "Vorschau erneuern" : "Vorschau zeigen"}
      </button>
    </section>
  );
}
