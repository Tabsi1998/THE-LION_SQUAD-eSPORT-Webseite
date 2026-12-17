import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronRight, FileText, Gift, Receipt, ShieldAlert, UserCircle } from "lucide-react";
import { toast } from "sonner";
import { api, formatRequestError } from "@/lib/api";
import { missingLabels } from "@/lib/profileCompleteness";
import { countOpenPrizes, countPenalties } from "@/hooks/useAccountBadges";
import { enqueueCeremony } from "@/components/achievements/ceremony/queue";
import { describePackage } from "@/components/achievements/ceremony/select";
import { AchievementsTab } from "@/pages/user/profile/AchievementsTab";
import { achievementInsights } from "@/pages/user/profile/form";
import { formatWhen } from "@/lib/datetime";
import { toastLoadFailedOr } from "@/lib/loadProblem";

// Was nur das eigene Profil zeigt (#1149): der Kasten „Nur für dich“ (Rechnungen, eigene Unterlagen aus der Vereinsakte,
// Gewinne, Strafen, was im Profil noch fehlt) und die eigenen Erfolge mit Fortschritt. Mit „So sehen dich andere“ ist
// beides weg.

/** „2 Dokumente · neuestes vom 01.09.2026“ - für die Zeile „Deine Unterlagen“ (#1255). */
export function documentsLine(documents) {
  const list = Array.isArray(documents) ? documents : [];
  if (!list.length) return "";
  const newest = list.map((doc) => doc?.created_at || doc?.updated_at || "").filter(Boolean).sort().at(-1);
  const count = list.length === 1 ? "1 Dokument" : `${list.length} Dokumente`;
  return newest ? `${count} · neuestes vom ${formatWhen(newest, { time: false, relative: false })}` : count;
}

function money(amount, currency = "EUR") {
  if (amount === null || amount === undefined) return "";
  try {
    return new Intl.NumberFormat("de-AT", { style: "currency", currency }).format(amount);
  } catch {
    return `${amount} ${currency}`;
  }
}

function Row({ to, icon: Icon, title, detail, tone = "gold", testId }) {
  return (
    <Link to={to} data-testid={testId} className="flex items-center gap-3 min-h-14 border-t border-brand/15 py-2 first:border-t-0 hover:bg-white/[0.02]">
      <span className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm ${tone === "danger" ? "bg-live/10 text-live" : "bg-brand/10 text-brand"}`}><Icon className="w-4 h-4" /></span>
      <span className="min-w-0 flex-1">
        <span className="block font-bold tls-type-small">{title}</span>
        <span className="block tls-type-small text-white/55 tls-wrap">{detail}</span>
      </span>
      <ChevronRight className="w-4 h-4 text-white/35 shrink-0" />
    </Link>
  );
}

export function PrivateBox() {
  const [state, setState] = useState({ invoices: null, documents: [], prizes: 0, penalties: 0, completeness: null });
  useEffect(() => {
    let cancelled = false;
    Promise.allSettled([
      api.get("/account/invoices"),
      api.get("/prizes/me"),
      api.get("/moderation/me/standing"),
      api.get("/users/me/profile-completeness"),
      api.get("/account/documents"),
    ]).then(([invoices, prizes, standing, completeness, documents]) => {
      if (cancelled) return;
      const own = documents.status === "fulfilled" ? documents.value.data : null;
      setState({
        invoices: invoices.status === "fulfilled" ? invoices.value.data || null : null,
        // Eigene Unterlagen (#1255): die Zeile steht nur da, wenn es welche gibt - wie die Akte sie liefert.
        documents: own?.available && Array.isArray(own.documents) ? own.documents : [],
        prizes: prizes.status === "fulfilled" ? countOpenPrizes(prizes.value.data) : 0,
        penalties: standing.status === "fulfilled" ? countPenalties(standing.value.data) : 0,
        completeness: completeness.status === "fulfilled" ? completeness.value.data || null : null,
      });
    });
    return () => {
      cancelled = true;
    };
  }, []);
  const summary = state.invoices?.summary || {};
  const score = Number(state.completeness?.score || 0);
  const missing = missingLabels(state.completeness?.missing);
  return (
    <section className="border border-brand/40 bg-brand/[0.05] rounded-sm px-4 py-3" data-testid="profile-private-box">
      <div className="tls-type-label text-brand pb-1">Nur für dich</div>
      <Row
        to="/einstellungen/rechnungen"
        icon={Receipt}
        title="Rechnungen"
        detail={summary.open_count ? `${summary.open_count} offen · ${money(summary.open_total, state.invoices?.currency)}${summary.overdue_count ? ` · ${summary.overdue_count} überfällig` : ""}` : "Keine offenen Rechnungen"}
        testId="profile-private-invoices"
      />
      {state.documents.length ? (
        <Row to="/einstellungen/rechnungen?tab=unterlagen" icon={FileText} title="Deine Unterlagen" detail={documentsLine(state.documents)} testId="profile-private-documents" />
      ) : null}
      <Row to="/einstellungen/rechnungen?tab=gewinne" icon={Gift} title="Gewinne" detail={state.prizes ? `${state.prizes} offen oder bereit zum Abholen` : "Keine offenen Gewinne"} testId="profile-private-prizes" />
      {state.penalties ? <Row to="/einstellungen/rechnungen?tab=strafen" icon={ShieldAlert} title="Moderation" detail={`${state.penalties} Treffer – Details und Einspruch`} tone="danger" testId="profile-private-penalties" /> : null}
      <Row
        to="/einstellungen/profil"
        icon={UserCircle}
        title={score >= 100 ? "Profil vollständig" : `Profil zu ${score} % fertig`}
        detail={missing.length ? `Es fehlt: ${missing.slice(0, 3).join(", ")}` : "Alle wichtigen Felder sind gepflegt."}
        testId="profile-private-completeness"
      />
    </section>
  );
}

/** Die eigenen Erfolge mit Fortschritt, Anheften und „Erfolge prüfen“ - früher ein Reiter unter /profile. */
export function OwnAchievements() {
  const [achData, setAchData] = useState(null);
  const [completeness, setCompleteness] = useState(null);
  const [evaluating, setEvaluating] = useState(false);
  const evaluated = useRef(false);
  const load = useCallback(async () => {
    // Erst auswerten, dann die Erfolge laden (#1296, wie in der App): der Abruf der Vollständigkeit vergibt nichts mehr,
    // sonst stand kurz der alte Stand da. Einmal je Öffnen; die Vollständigkeit lädt daneben.
    const afterEvaluation = (async () => {
      if (!evaluated.current) {
        evaluated.current = true;
        await api.post("/achievements/evaluate").catch(() => null); // Bewusst still: dann steht der letzte Stand da, der Abruf danach meldet sich selbst.
      }
      return api.get("/achievements/me");
    })();
    const [achievements, profileCompleteness] = await Promise.allSettled([afterEvaluation, api.get("/users/me/profile-completeness")]);
    setAchData(achievements.status === "fulfilled" ? achievements.value.data : { groups: [], awards: [] });
    if (profileCompleteness.status === "fulfilled") setCompleteness(profileCompleteness.value.data);
  }, []);
  useEffect(() => { load(); }, [load]);
  const evaluate = async () => {
    if (evaluating) return;
    setEvaluating(true);
    try {
      const { data } = await api.post("/achievements/evaluate");
      const fresh = await api.get("/achievements/me").catch(toastLoadFailedOr(null, "Ausgewertet - der neue Stand kam nicht, bitte neu laden."));
      if (fresh) setAchData(fresh.data);
      if (data?.newly_awarded > 0 && fresh?.data?.groups) {
        const earned = [];
        for (const group of fresh.data.groups) {
          if (group.is_negative) continue;
          for (const tier of group.tiers || []) {
            if (tier.earned && tier.earned_at) earned.push({ ...tier, category: group.category, group_name: group.name, group_code: group.code, hidden: group.hidden });
          }
        }
        earned.sort((a, b) => new Date(b.earned_at) - new Date(a.earned_at));
        const freshTiers = earned.slice(0, data.newly_awarded);
        // Zeremonie (E8): Paket mit Kontext - erster Erfolg, Gruppe oder Kategorie vollständig.
        enqueueCeremony(freshTiers, describePackage(fresh.data.groups, freshTiers));
      } else {
        toast.success("Erfolge aktualisiert.");
      }
    } catch (err) {
      toast.error(formatRequestError(err, "Erfolge konnten nicht aktualisiert werden."));
    } finally {
      setEvaluating(false);
    }
  };
  return (
    <div data-testid="profile-own-achievements">
      <AchievementsTab
        achData={achData}
        achInsights={achData ? achievementInsights(achData) : null}
        completeness={completeness}
        evaluateAchievements={evaluate}
        evaluatingAchievements={evaluating}
        onAchDataChange={setAchData}
      />
    </div>
  );
}
