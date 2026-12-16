// Geleistet als Ansprechperson (#2635, Stufe 4, Teil 3): /events/<slug>/dienst/geleistet - nur für die Ansprechperson eines Bereichs
// (der Server antwortet allen anderen 404). Sie hält für die begonnenen Dienste in ihren Bereichen fest, wer da war und wie lange -
// derselbe Baustein wie der Reiter „Geleistet“ der Leitung, nur mit ihren Bereichen. Die eigenen Dienste erfasst die Leitung; sie
// fehlen hier. Kein Umplanen, keine Nachricht.
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { toast } from "sonner";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { SkeletonDetailHeader, SkeletonLines } from "@/components/tls/Skeleton";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api, formatRequestError } from "@/lib/api";
import { DutyDoneMinutesSheet, DutyDonePanel } from "@/pages/admin/duty/roster/DutyDonePanel";

export default function EventDutyDonePage() {
  const { slug } = useParams();
  const [view, setView] = useState(null);
  const [missing, setMissing] = useState(false);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sheet, setSheet] = useState(null);
  const confirm = useConfirm();
  const path = `/events/${encodeURIComponent(slug)}/dienst/geleistet`;

  const load = useCallback(async () => {
    try {
      const { data } = await api.get(path);
      setView(data);
      setMissing(false);
      setFailed(false);
    } catch (err) {
      if (err?.response?.status === 404) setMissing(true);
      else setFailed(true);
    }
  }, [path]);
  useEffect(() => { load(); }, [load]);
  useDocumentTitle(view ? `Geleistet · ${view.event.name}` : "Geleistet", "Geleistete Dienste in deinem Bereich festhalten.", { robots: "noindex, nofollow" });

  // Wie bei der Leitung: ohne Stand, die Antwort ist die ganze Ansicht neu. 404: der Dienst oder der Bereich ist nicht (mehr) deiner.
  const markDone = async (rows, success) => {
    setBusy(true);
    try {
      const { data } = await api.post(path, { rows });
      setView(data);
      toast.success(success);
      return null;
    } catch (err) {
      if (err?.response?.status === 404) await load();
      return formatRequestError(err, "Das hat nicht geklappt.");
    } finally {
      setBusy(false);
    }
  };
  const markRows = async (rows) => {
    const state = rows[0]?.state;
    const error = await markDone(rows, state === "done" ? "Als geleistet erfasst." : state === "no_show" ? "Als nicht erschienen erfasst." : "Zurückgesetzt.");
    if (error) toast.error(error);
  };
  const markAll = async (ids) => {
    if (!await confirm({ title: `${ids.length === 1 ? "1 Dienst" : `${ids.length} Dienste`} als geleistet erfassen?`,
      description: "Jeweils mit der geplanten Zeit ohne Pausen. Einzelne Zeiten kannst du danach noch ändern.",
      confirmLabel: "Erfassen", cancelLabel: "Zurück" })) return;
    const error = await markDone(ids.map((shiftId) => ({ shift_id: shiftId, state: "done" })),
      ids.length === 1 ? "1 Dienst als geleistet erfasst." : `${ids.length} Dienste als geleistet erfasst.`);
    if (error) toast.error(error);
  };
  const saveMinutes = async (shift, minutes) => {
    const error = await markDone([{ shift_id: shift.id, state: "done", minutes }], "Zeit gespeichert.");
    if (!error) setSheet(null);
    return error;
  };

  if (missing) {
    return (
      <PublicLayout>
        <section className="mx-auto max-w-3xl px-4 py-16 text-center" data-testid="duty-contact-missing">
          <h1 className="tls-type-title">Nichts zu erfassen</h1>
          <p className="mt-3 text-white/70">Du bist bei diesem Event für keinen Bereich als Ansprechperson eingetragen, oder der Dienstplan ist noch nicht veröffentlicht.</p>
          <Link to="/events" className="tls-btn tls-btn--secondary mt-6 inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Zu den Events</Link>
        </section>
      </PublicLayout>
    );
  }
  if (!view) {
    return (
      <PublicLayout>
        <div className="tls-container tls-section">
          <section className="tls-read">
            {failed ? (
              <p className="rounded-sm border border-warn/30 bg-warn/5 px-4 py-3 text-white/75" role="alert" data-testid="duty-contact-error">
                Die Dienste konnten gerade nicht geladen werden. Versuch es gleich noch einmal.
              </p>
            ) : (<><SkeletonDetailHeader label="Lade die Dienste" /><SkeletonLines lines={6} className="mt-6" label="Lade die Dienste" /></>)}
          </section>
        </div>
      </PublicLayout>
    );
  }

  const areaNames = (view.roster.areas || []).map((area) => area.name).join(", ");
  return (
    <PublicLayout>
      <div className="tls-container">
        <section className="max-w-3xl pb-16 pt-6" data-testid="duty-contact-page">
          <Breadcrumbs className="mb-4" items={[{ label: "Events", to: "/events" }, { label: view.event.name }, { label: "Geleistet" }]} />
          <header className="mb-8">
            <h1 className="tls-type-title tls-wrap" data-testid="duty-contact-title">Geleistet in {areaNames}</h1>
            <p className="mt-2 text-lg text-white/85 tls-wrap">{view.event.name}</p>
            {/* Ohne eigenen Dienst gäbe „Mein Dienst“ nur 404 (QA TAB-314). */}
            {view.own_duty ? (
              <Link to={`/events/${encodeURIComponent(view.event.slug || view.event.id)}/dienst`} data-testid="duty-contact-my-duty"
                className="mt-2 inline-flex min-h-11 items-center gap-1 tls-type-label text-brand hover:underline">
                Mein Dienst <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            ) : null}
            <p className="mt-3 text-white/75">
              Als Ansprechperson hältst du nach dem Beginn fest, wer da war und wie lange. Deine eigenen Dienste erfasst die Leitung.
            </p>
          </header>
          <DutyDonePanel view={view} busy={busy} onMark={markRows} onMarkAll={markAll} onEditMinutes={(shift) => setSheet(shift)} />
        </section>
      </div>
      {sheet ? (
        <DutyDoneMinutesSheet key={sheet.id} shift={sheet} saving={busy} onClose={() => setSheet(null)} onSave={(minutes) => saveMinutes(sheet, minutes)} />
      ) : null}
    </PublicLayout>
  );
}
