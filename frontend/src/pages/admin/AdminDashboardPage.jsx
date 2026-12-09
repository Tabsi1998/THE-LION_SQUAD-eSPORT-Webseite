import { opsDetail, opsTone } from "@/lib/ops";
import { attentionLine, firstAttention } from "@/lib/billing";
import { firstQuick, openTasks } from "@/lib/shopOrders";
import { countWord } from "@/lib/adminWords";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { loadOk, toastLoadFailed } from "@/lib/loadProblem";
import { useAuth } from "@/context/AuthContext";
import { AdminLayout, canOpenAdminLink } from "@/components/tls/AdminLayout";
import { canUseArea, hasHelperAssignment, hasLeagueStaff } from "@/lib/permissions";
import { DutyList } from "@/pages/admin/duty/DutyList";
import { DutyAttention, hasDutyAttention } from "@/pages/admin/duty/DutyAttention";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";
import { ResponsiveContainer, ComposedChart, Area, Line, XAxis, YAxis, Tooltip, CartesianGrid } from "recharts";
import { Trophy, Users as UsersIcon, Flag, CalendarDays, Radio, AlertTriangle, ShieldCheck, GamepadIcon, Sparkles, ImageIcon, Activity, BellRing, Bug, Inbox, Award, Mail, Search, Settings as SettingsIcon, LogIn, Palette, MessageSquare, Database, Server, RefreshCw, Share2, TrendingUp, ClipboardCheck, MessageCircleWarning, Clock, Wallet, Star, ShoppingBag } from "lucide-react";
import { formatClock, formatWhen } from "@/lib/datetime";
import { seasonAnchorUrl } from "@/lib/seasonTabs";
import { ShortCaps } from "@/components/tls/ShortCaps";

import { ROLE_COLORS } from "@/lib/categoryColors";
function StatusDot({ ok }) {
  const color = ok === true ? ROLE_COLORS.ok : ok === false ? ROLE_COLORS.warn : ROLE_COLORS.quiet;
  return <span className="inline-block w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: color, boxShadow: `0 0 8px ${color}` }} />;
}

export default function AdminDashboardPage() {
  const auth = useAuth();
  const user = auth?.user || null;
  // Nur, was die Person auch tun darf (#1353): jeder Knopf, jede Aufgabe und jede Anfrage hängt an dem Bereich, den
  // auch die Seite dahinter und der Server verlangen - dieselbe Liste wie das Menü (`canOpenAdminLink`).
  const canFinance = canUseArea(user, "finance");
  const canContent = canUseArea(user, "content");
  const canSystem = canUseArea(user, "system");
  // Logins und neue Mitglieder: Vereinsverwaltung und System, wie der Server (#1353).
  const canGrowth = canUseArea(user, "club", "system");
  const isSuperAdmin = user?.role === "superadmin";
  const helper = hasHelperAssignment(user);
  // Leitung (#2194): Turniere nach dem Ende noch „Live“ und überfällige Liga-Spiele kommen aus demselben Dienst.
  const leads = canUseArea(user, "tournaments") || hasLeagueStaff(user) || canUseArea(user, "leagues");
  const may = (to) => canOpenAdminLink(user, to);
  const [duty, setDuty] = useState(null);
  const [data, setData] = useState(null);
  const [setupStatus, setSetupStatus] = useState(null);
  const [sys, setSys] = useState(null);
  const [authFlags, setAuthFlags] = useState(null);
  // Konten verknüpfen (#260): ob Discord-App und Twitch-App eingerichtet sind - damit man es im Dashboard sieht.
  const [linkAvail, setLinkAvail] = useState(null);
  const [publicCfg, setPublicCfg] = useState(null);
  const [growth, setGrowth] = useState(null);
  const [refreshedAt, setRefreshedAt] = useState(null);
  const load = useCallback(() => {
    api.get("/admin/dashboard").then(({ data }) => { setData(data); setRefreshedAt(new Date()); });
    if (canGrowth) api.get("/admin/growth-stats?days=30").then(({ data }) => { setGrowth(data); loadOk("/admin/growth-stats?days=30"); }).catch(toastLoadFailed("Teile der Übersicht konnten nicht geladen werden.", "/admin/growth-stats?days=30"));
    // Systemstand, Setup und Einstellungen nur für System - die Login-Schalter nur für den Superadmin, wie im Server.
    if (canSystem) {
      api.get("/setup/status").then(({ data }) => { setSetupStatus(data); loadOk("/setup/status"); }).catch(toastLoadFailed("Teile der Übersicht konnten nicht geladen werden.", "/setup/status"));
      api.get("/admin/system-status").then(({ data }) => { setSys(data); loadOk("/admin/system-status"); }).catch(toastLoadFailed("Teile der Übersicht konnten nicht geladen werden.", "/admin/system-status"));
      api.get("/me/platform-links").then(({ data }) => { setLinkAvail(data?.available || null); loadOk("/me/platform-links"); }).catch(toastLoadFailed("Teile der Übersicht konnten nicht geladen werden.", "/me/platform-links"));
      api.get("/settings/public").then(({ data }) => { setPublicCfg(data); loadOk("/settings/public"); }).catch(toastLoadFailed("Teile der Übersicht konnten nicht geladen werden.", "/settings/public"));
    }
    if (isSuperAdmin) api.get("/settings/auth").then(({ data }) => { setAuthFlags(data); loadOk("/settings/auth"); }).catch(toastLoadFailed("Teile der Übersicht konnten nicht geladen werden.", "/settings/auth"));
    // Eigene Helfer-Einsätze stehen oben (#1352) - aus demselben Dienst wie „Mein Dienst“.
    if (helper || leads) api.get("/users/me/duty").then(({ data }) => { setDuty(data); loadOk("/users/me/duty"); }).catch(toastLoadFailed("Teile der Übersicht konnten nicht geladen werden.", "/users/me/duty"));
  }, [canSystem, canGrowth, isSuperAdmin, helper, leads]);
  useEffect(() => { load(); }, [load]);
  useLiveRefresh(load, [], { fallbackMs: 30000 });

  const queuePending = Number(sys?.mail_queue?.pending || 0);
  const queueFailed = Number(sys?.mail_queue?.failed || 0);
  const liveChips = [
    { label: "Datenbank", ok: sys?.database?.ok, detail: sys?.database?.ok ? "verbunden" : "Problem", icon: Database, to: "/admin/settings/status" },
    { label: "Mail / SMTP", ok: sys?.smtp?.ok, detail: sys?.smtp?.ok ? (sys?.smtp?.provider || "aktiv") : "nicht konfiguriert", icon: Mail, to: "/admin/settings/smtp" },
    { label: "Discord", ok: sys?.discord?.ok, detail: sys?.discord?.ok ? "aktiv" : "aus", icon: MessageSquare, to: "/admin/integrations/discord" },
    { label: "Scheduler", ok: sys?.scheduler?.running, detail: sys?.scheduler?.running ? countWord((sys?.scheduler?.jobs || []).length, "Job", "Jobs") : "gestoppt", icon: Activity, to: "/admin/settings/status" },
    { label: "Mail-Warteschlange", ok: queueFailed ? false : queuePending ? null : true, detail: `${queuePending} offen · ${queueFailed} Fehler`, icon: Server, to: "/admin/settings/mail-queue" },
    { label: "Push-Tokens", ok: Number(data?.mobile_push?.active_tokens || 0) > 0 ? true : null, detail: `${data?.mobile_push?.active_tokens ?? 0} aktiv`, icon: BellRing, to: "/admin/mobile-push" },
  ].filter((chip) => may(chip.to));

  const onFlag = (v) => v === true ? "an" : v === false ? "aus" : "—";
  const settingsHub = [
    { label: "Login & Konten", detail: authFlags ? `${onFlag(authFlags.google_login_enabled)} · Reg. ${onFlag(authFlags.registration_enabled)}` : "Login-Optionen", to: "/admin/settings/google", icon: LogIn, ok: authFlags ? (authFlags.password_login_enabled || authFlags.google_login_enabled) : undefined },
    { label: "Konten verknüpfen", detail: linkAvail ? `Discord ${linkAvail.discord ? "bereit" : "fehlt"} · Twitch ${linkAvail.twitch ? "bereit" : "fehlt"} · Steam bereit` : "Discord, Twitch, Steam", to: "/admin/integrations", icon: Share2, ok: linkAvail ? Boolean(linkAvail.discord && linkAvail.twitch) : undefined },
    { label: "Branding", detail: publicCfg?.club_name || "Logo, Farben, Name", to: "/admin/settings/branding", icon: Palette, ok: undefined },
    { label: "E-Mail (Resend)", detail: sys?.smtp?.provider === "resend" && sys?.smtp?.ok ? "konfiguriert" : "prüfen", to: "/admin/settings/resend", icon: Mail, ok: sys?.smtp?.provider === "resend" ? sys?.smtp?.ok : undefined },
    { label: "SMTP-Server", detail: sys?.smtp?.host || "eigener Mailserver", to: "/admin/settings/smtp", icon: Server, ok: sys?.smtp?.provider === "smtp" ? sys?.smtp?.ok : undefined },
    { label: "Newsletter", detail: "News & Event-Mails", to: "/admin/settings/newsletter", icon: Mail, ok: undefined },
    { label: "Discord", detail: sys?.discord?.ok ? "Bot sendet" : sys?.discord?.configured ? "Bot aus" : "kein Kanal gewählt", to: "/admin/integrations/discord", icon: MessageSquare, ok: sys?.discord?.ok },
    { label: "Twitch", detail: publicCfg?.twitch_channel ? `@${publicCfg.twitch_channel}` : "Live-Erkennung", to: "/admin/integrations/twitch", icon: Radio, ok: undefined },
    { label: "Socials", detail: "Kanäle & Links", to: "/admin/settings/socials", icon: Share2, ok: undefined },
    { label: "SEO & Analytics", detail: publicCfg?.analytics_provider ? publicCfg.analytics_provider : "Tracking & IndexNow", to: "/admin/settings/seo", icon: Search, ok: publicCfg?.analytics_provider ? true : undefined },
    { label: "Vereinsdaten", detail: "Impressum & Datenschutz", to: "/admin/club", icon: ShieldCheck, ok: undefined },
    { label: "Navigation", detail: "Menüs steuern", to: "/admin/nav", icon: SettingsIcon, ok: undefined },
    { label: "Systemstatus", detail: "Queue, Uploads, Scheduler", to: "/admin/settings/status", icon: Activity, ok: undefined },
  ].filter((entry) => may(entry.to));


  // Nur Zahlen zum Nachschauen. Alles, wo jemand etwas tun muss - Einsprüche,
  // Mitgliedsanträge, Gewinne, Push-Fehler, Logs - steht in den offenen
  // Aufgaben und stand hier bisher ein zweites Mal.
  const kpis = [
    { label: "Spieler", value: data?.player_count, icon: UsersIcon, color: "#23AAE1" },
    // Die Kachel führt zur Teamverwaltung (#2128, TM7) - sofern die Person sie öffnen darf.
    { label: "Teams", value: data?.team_count, icon: UsersIcon, color: "#23AAE1", to: may("/admin/teams") ? "/admin/teams" : null },
    { label: "Aktive Turniere", value: data?.active_tournaments, icon: Trophy, color: ROLE_COLORS.live },
    { label: "Anmeldung offen", value: data?.registration_open, icon: GamepadIcon, color: ROLE_COLORS.ok },
    { label: "Spiele heute", value: data?.today_matches, icon: Radio, color: ROLE_COLORS.brand },
    { label: "Fast Lap Live", value: data?.active_f1, icon: Flag, color: "#23AAE1" },
    { label: "Events Gesamt", value: data?.total_events, icon: CalendarDays, color: "#23AAE1" },
  ].filter((kpi) => !data || kpi.value !== undefined);
  const pushErrors = Number(data?.mobile_push?.ticket_errors || 0) + Number(data?.mobile_push?.receipt_errors || 0);
  const pendingApplications = Number(data?.membership_applications?.pending || 0);
  const pendingPrizes = Number(data?.prize_pickups?.pending || 0);
  const readyPrizes = Number(data?.prize_pickups?.ready || 0);
  const pendingRegistrations = Number(data?.tournament_registrations?.pending || 0);
  // Tageszentrale erweitert (#227): was bisher auf anderen Seiten lag.
  const daily = data?.daily_tasks || {};
  const reportedResults = Number(daily.reported_results || 0);
  const moderationReports = Number(daily.moderation_reports || 0);
  const contactMessages = Number(daily.contact_messages || 0);
  const scheduleDeadlines = Number(daily.schedule_deadlines || 0);
  const billingCases = Number(daily.billing_cases || 0);
  const sponsorsExpiring = Number(daily.sponsors_expiring || 0);
  // Wo Belege hängen (#842): schickt der Server nur dem Bereich Finanzen.
  const financeAttention = data?.finance_attention || null;
  const financeFirst = firstAttention(financeAttention);
  const shopOrders = data?.shop_orders || null;
  const today = Array.isArray(data?.today) ? data.today : [];
  // Streitfälle der Liga getrennt (Paket D, #2262): Die der Turniere führen in die Turnierliste, die der Liga in den Leitstand ihrer
  // Season (Gruppe „Verfahren“) - liegen sie in mehreren Seasons, auf die Liga. Nur für den Bereich Ligen.
  const leagueDisputes = data?.league_disputes || null;
  const leagueDisputeCount = Number(leagueDisputes?.count || 0);
  const taskItems = [
    {
      label: "Setup prüfen",
      detail: setupStatus && (!setupStatus.completed || (setupStatus.health_score || 0) < 100)
        ? `${setupStatus.health_score ?? 0}% abgeschlossen`
        : "Grundkonfiguration sieht sauber aus",
      to: "/setup",
      icon: Sparkles,
      tone: setupStatus && (!setupStatus.completed || (setupStatus.health_score || 0) < 100) ? ROLE_COLORS.brand : ROLE_COLORS.ok,
    },
    {
      label: "Ergebnis-Konflikte",
      detail: countWord(data?.open_disputes, "offener Streitfall", "offene Streitfälle"),
      to: "/admin/tournaments?status=live",
      icon: AlertTriangle,
      tone: (data?.open_disputes || 0) > 0 ? ROLE_COLORS.warn : ROLE_COLORS.ok,
    },
    ...(leagueDisputes ? [{
      label: "Liga-Streitfälle",
      detail: `${countWord(leagueDisputeCount, "offener Streitfall", "offene Streitfälle")} – im Leitstand unter „Verfahren“`,
      to: leagueDisputes.season_id ? seasonAnchorUrl(leagueDisputes.season_id, "leitstand") : "/admin/leagues",
      icon: AlertTriangle,
      tone: leagueDisputeCount > 0 ? ROLE_COLORS.warn : ROLE_COLORS.ok,
      key: "league-disputes",
    }] : []),
    {
      label: "Gemeldete Ergebnisse",
      detail: `${reportedResults} ${reportedResults === 1 ? "wartet" : "warten"} auf Bestätigung`,
      to: "/admin/tournaments?status=live",
      icon: ClipboardCheck,
      tone: reportedResults > 0 ? ROLE_COLORS.brand : ROLE_COLORS.ok,
      key: "reported-results",
    },
    {
      label: "Terminvorschläge",
      detail: `${countWord(scheduleDeadlines, "Frist läuft", "Fristen laufen")} in 24 Stunden ab`,
      to: "/admin/tournaments?status=live",
      icon: Clock,
      tone: scheduleDeadlines > 0 ? ROLE_COLORS.brand : ROLE_COLORS.ok,
      key: "schedule-deadlines",
    },
    {
      label: "Moderation",
      detail: countWord(moderationReports, "offene Meldung", "offene Meldungen"),
      to: "/admin/moderation",
      icon: MessageCircleWarning,
      tone: moderationReports > 0 ? ROLE_COLORS.warn : ROLE_COLORS.ok,
    },
    {
      label: "Kontaktanfragen",
      detail: `${contactMessages} neu`,
      to: "/admin/contact",
      icon: Mail,
      tone: contactMessages > 0 ? ROLE_COLORS.brand : ROLE_COLORS.ok,
    },
    // Prüffälle der Abrechnung (#321): nur für Finanzen - die Seite dahinter ist für andere gesperrt.
    ...(canFinance ? [{
      label: "Abrechnung prüfen",
      detail: `${countWord(billingCases, "Prüffall", "Prüffälle")} (Storno mit Beleg, Überzahlung, Abweichung)`,
      to: "/admin/finance",
      icon: Wallet,
      tone: billingCases > 0 ? ROLE_COLORS.warn : ROLE_COLORS.ok,
      key: "billing-cases",
    }] : []),
    ...(canFinance && financeAttention ? [{
      label: "Belege prüfen",
      detail: attentionLine(financeAttention),
      to: financeFirst ? `/admin/finance?attention=${financeFirst}` : "/admin/finance",
      icon: Wallet,
      tone: Number(financeAttention.overdue || 0) > 0 ? ROLE_COLORS.warn : financeFirst ? ROLE_COLORS.brand : ROLE_COLORS.ok,
      key: "finance-attention",
    }] : []),
    // Shop-Bestellungen (#1723): wartet auf Freigabe, Fehler, Prüffall, angehalten - schickt der Server nur Finanzen.
    ...(canFinance && shopOrders ? [{
      label: "Shop-Bestellungen",
      detail: `${shopOrders.release || 0} zur Freigabe, ${shopOrders.failed || 0} Fehler, ${shopOrders.review || 0} Prüffälle, ${shopOrders.held || 0} angehalten`,
      to: firstQuick(shopOrders) ? `/admin/shop/orders?quick=${firstQuick(shopOrders)}` : "/admin/shop/orders",
      icon: ShoppingBag,
      tone: Number(shopOrders.failed || 0) + Number(shopOrders.held || 0) > 0 ? ROLE_COLORS.warn : openTasks(shopOrders) > 0 ? ROLE_COLORS.brand : ROLE_COLORS.ok,
      key: "shop-orders",
    }] : []),
    // Sponsoring läuft aus (#405): 30 Tage vorher, damit verlängert oder verabschiedet wird - nur für die Redaktion.
    ...(canContent ? [{
      label: "Sponsoring läuft aus",
      detail: `${countWord(sponsorsExpiring, "Vertrag endet", "Verträge enden")} in 30 Tagen`,
      to: "/admin/sponsors",
      icon: Star,
      tone: sponsorsExpiring > 0 ? ROLE_COLORS.brand : ROLE_COLORS.ok,
      key: "sponsors-expiring",
    }] : []),
    {
      label: "Mitgliedsanträge",
      detail: countWord(pendingApplications, "offener Antrag", "offene Anträge"),
      to: "/admin/membership-applications?status=pending",
      icon: Inbox,
      tone: pendingApplications > 0 ? ROLE_COLORS.brand : ROLE_COLORS.ok,
    },
    {
      label: "Turnier-Anmeldungen",
      detail: `${pendingRegistrations} von Hand eingetragen, noch ausstehend`,
      to: "/admin/tournaments?status=registration_open",
      icon: GamepadIcon,
      tone: pendingRegistrations > 0 ? ROLE_COLORS.brand : ROLE_COLORS.ok,
    },
    {
      label: "Gewinne",
      detail: `${pendingPrizes} offen, ${readyPrizes} abholbereit`,
      to: pendingPrizes > 0 ? "/admin/prizes?status=pending" : readyPrizes > 0 ? "/admin/prizes?status=ready" : "/admin/prizes",
      icon: Award,
      tone: pendingPrizes > 0 ? ROLE_COLORS.brand : readyPrizes > 0 ? "#23AAE1" : ROLE_COLORS.ok,
    },
    {
      label: "Push-Monitoring",
      detail: `${countWord(data?.mobile_push?.active_tokens, "aktives Token", "aktive Tokens")}, ${pushErrors} Fehler`,
      to: "/admin/mobile-push",
      icon: BellRing,
      tone: pushErrors > 0 ? ROLE_COLORS.warn : (data?.mobile_push?.active_tokens || 0) > 0 ? ROLE_COLORS.ok : ROLE_COLORS.quiet,
    },
    {
      label: "Betrieb",
      detail: opsDetail(data?.ops),
      to: "/admin/ops",
      icon: AlertTriangle,
      tone: opsTone(data?.ops),
    },
    {
      label: "Discord",
      detail: (data?.discord_broken || []).length
        ? `Kanal ohne Recht oder gelöscht: ${data.discord_broken.map((entry) => entry.label).join(", ")} – ${data.discord_broken[0].text}`
        : "Alle Kanäle in Ordnung",
      to: "/admin/integrations/discord",
      icon: AlertTriangle,
      tone: (data?.discord_broken || []).length ? ROLE_COLORS.warn : ROLE_COLORS.ok,
    },
    {
      // Seit #1657 nur noch die App - Fehler der Website stehen unter Betrieb & Logs → Fehler.
      label: "App-Logs",
      detail: `${data?.client_logs?.critical_open ?? 0} kritisch, ${data?.client_logs?.high_open ?? 0} hoch offen`,
      to: "/admin/ops?tab=app",
      icon: Bug,
      tone: (data?.client_logs?.critical_open || 0) > 0 ? ROLE_COLORS.warn : (data?.client_logs?.open || 0) > 0 ? ROLE_COLORS.warn : ROLE_COLORS.ok,
    },
    {
      label: "Medien-Check",
      detail: "Banner, Track-Bilder und ungenutzte Dateien prüfen",
      to: "/admin/media",
      icon: ImageIcon,
      tone: "#23AAE1",
    },
    {
      label: "Audit & Rollen",
      detail: "Rollenwechsel, Staff-Zuweisungen und Adminaktionen",
      to: "/admin/ops?tab=events&source=audit",
      icon: ShieldCheck,
      tone: "#23AAE1",
    },
    {
      label: "Systemstatus",
      detail: "Mail-Warteschlange, Uploads, Scheduler und Integrationen",
      to: "/admin/settings/status",
      icon: Activity,
      tone: "#23AAE1",
    },
    {
      label: "Mail-Warteschlange",
      detail: "Fehler, Newsletter und Versandjobs prüfen",
      to: "/admin/settings/mail-queue",
      icon: Mail,
      tone: "#23AAE1",
    },
    {
      label: "SEO & Analytics",
      detail: "Domain, IndexNow und Tracking-IDs prüfen",
      to: "/admin/settings/seo",
      icon: Search,
      tone: "#23AAE1",
    },
  ];
  const taskIsActive = (item) => {
    if (item.key === "reported-results") return reportedResults > 0;
    if (item.key === "schedule-deadlines") return scheduleDeadlines > 0;
    if (item.key === "league-disputes") return leagueDisputeCount > 0;
    // Aufgaben des Kassiers (#992): Prüffälle und Belege, die hängen.
    if (item.key === "billing-cases") return billingCases > 0;
    if (item.key === "finance-attention") return Boolean(financeFirst) || Number(financeAttention?.overdue || 0) > 0;
    if (item.key === "shop-orders") return openTasks(shopOrders) > 0;
    if (item.to === "/admin/moderation") return moderationReports > 0;
    if (item.to === "/admin/contact") return contactMessages > 0;
    if (item.to === "/setup") return Boolean(setupStatus && (!setupStatus.completed || (setupStatus.health_score || 0) < 100));
    if (item.to === "/admin/tournaments?status=live") return Number(data?.open_disputes || 0) > 0;
    if (item.to === "/admin/membership-applications?status=pending") return pendingApplications > 0;
    if (item.to === "/admin/sponsors") return sponsorsExpiring > 0;
    if (item.to === "/admin/tournaments?status=registration_open") return pendingRegistrations > 0;
    if (item.to.startsWith("/admin/prizes")) return pendingPrizes > 0 || readyPrizes > 0;
    if (item.to === "/admin/mobile-push") return pushErrors > 0;
    if (item.to === "/admin/ops?tab=app") return Number(data?.client_logs?.open || 0) > 0;
    // Discord (#303, #566): ein Kanal, in dem der Bot nicht schreiben darf, ist eine Aufgabe.
    if (item.to === "/admin/integrations/discord") return (data?.discord_broken || []).length > 0;
    // Betrieb (#265): rote oder gelbe Auto-Checks und offene Fehlergruppen sind eine Aufgabe.
    if (item.to === "/admin/ops") return ["crit", "warn"].includes(data?.ops?.checks?.status) || Number(data?.ops?.open_error_groups || 0) > 0;
    return false;
  };
  // Steht nichts an, wird das gesagt. Früher rückten hier vier Routinelinks
  // nach und sahen aus wie echte offene Aufgaben.
  const allowedTaskItems = taskItems.filter((item) => may(item.to));
  const activeTaskItems = allowedTaskItems.filter(taskIsActive);
  const secondaryTaskItems = allowedTaskItems.filter((item) => !activeTaskItems.includes(item));
  // Schnellzugriff (#1353): nur mit Turnierleitung - „+ Turnier“, „+ Fast Lap“, Events und Stationen.
  const quickActions = [
    { to: "/admin/tournaments/new", label: "+ Turnier", testId: "quick-new-tournament", primary: true },
    { to: "/admin/f1/new", label: "+ Fast-Lap-Challenge", testId: "quick-new-f1", primary: true },
    { to: "/admin/events", label: "Events", testId: "quick-events" },
    { to: "/admin/stations", label: "Stationen", testId: "quick-stations" },
  ].filter((action) => may(action.to));
  const dutyRows = helper ? duty?.assignments || [] : [];

  const growthData = (growth?.days || []).map((d) => ({
    ...d,
    label: `${d.date.slice(8, 10)}.${d.date.slice(5, 7)}.`,
  }));
  const totalLogins30d = growthData.reduce((sum, d) => sum + (d.logins || 0), 0);
  const newUsers30d = growthData.reduce((sum, d) => sum + (d.new_users || 0), 0);
  // Neue Vereinsmitglieder (#1378) zählt der Server aus der Mitgliedschaft - Konten sind keine Mitglieder.
  const newClubMembers30d = growth?.new_members;

  return (
    <AdminLayout>
      <div className="mb-8 flex items-end justify-between gap-4">
        <div>
          <span className="tls-type-label text-brand">Control Room</span>
          <h1 className="tls-type-title mt-1" data-testid="admin-dashboard-heading"><ShortCaps>Kommando&shy;zentrale</ShortCaps></h1>
        </div>
        <button
          type="button"
          onClick={load}
          data-testid="dashboard-refresh"
          className="inline-flex items-center gap-2 rounded-sm border border-white/10 px-3 py-2 tls-type-label text-white/55 hover:border-brand/50 hover:text-white transition"
          title="Live-Zahlen aktualisieren"
        >
          <RefreshCw className="w-3.5 h-3.5 text-brand" />
          {refreshedAt ? formatClock(refreshedAt) : "Aktualisieren"}
        </button>
      </div>

      {/* Entscheidungen der Leitung (#2194): stehen ganz oben. */}
      {hasDutyAttention(duty) && (
        <section className="mb-6" data-testid="dashboard-attention" aria-labelledby="dashboard-attention-heading">
          <h2 id="dashboard-attention-heading" className="mb-3 tls-type-section">Braucht deine Entscheidung</h2>
          <DutyAttention duty={duty} testId="dashboard-attention-list" />
        </section>
      )}

      {/* Eigene Helfer-Einsätze (#1352): stehen oben, vor allem anderen. */}
      {dutyRows.length > 0 && (
        <section className="mb-6" data-testid="dashboard-duty" aria-labelledby="dashboard-duty-heading">
          <div className="mb-3 flex items-center justify-between gap-3">
            <h2 id="dashboard-duty-heading" className="tls-type-section">Deine Einsätze</h2>
            <Link to="/admin/dienst" className="tls-type-label text-brand hover:text-white">Mein Dienst</Link>
          </div>
          <DutyList rows={dutyRows} testId="dashboard-duty-list" />
        </section>
      )}

      {/* Live system health strip - nur für System, die Seiten dahinter gehören dorthin. */}
      {liveChips.length > 0 && (
      <div className="mb-6 grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-3" data-testid="dashboard-live-status">
        {liveChips.map((c) => (
          <Link key={c.label} to={c.to} className="border border-white/10 bg-[#121212] rounded-sm p-3 hover:border-brand/40 transition group">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-2 tls-type-label text-white/55">
                <c.icon className="w-3.5 h-3.5 text-white/45 group-hover:text-brand transition" />{c.label}
              </span>
              <StatusDot ok={c.ok} />
            </div>
            <div className="mt-2 tls-type-small text-white/70 tls-wrap">{c.detail}</div>
          </Link>
        ))}
      </div>
      )}

      {canSystem && setupStatus && (!setupStatus.completed || (setupStatus.health_score || 0) < 100) && (
        <Link to="/setup" data-testid="dashboard-setup-cta" className="block mb-6 border border-brand/40 bg-gradient-to-r from-brand/10 to-transparent rounded-sm p-4 hover:border-brand transition group">
          <div className="flex items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <Sparkles className="w-5 h-5 text-brand shrink-0" />
              <div>
                <div className="tls-type-label text-brand">Plattform-Setup {setupStatus.health_score ?? 0}%</div>
                <div className="tls-type-card mt-0.5">
                  {setupStatus.completed ? "Setup prüfen — es fehlen noch sinnvolle Konfigurationspunkte" : "Setup-Wizard ausführen — Branding, SMTP & Admin-Passwort in 4 Schritten"}
                </div>
                {(setupStatus.missing || []).length > 0 && (
                  <div className="tls-type-small text-white/45 mt-1">
                    Offen: {(setupStatus.missing || []).slice(0, 3).map((m) => m.label).join(", ")}
                  </div>
                )}
              </div>
            </div>
            <div className="text-brand tls-type-section group-hover:translate-x-1 transition-transform">→</div>
          </div>
        </Link>
      )}
      {/* Arbeit vor Statistik: was jemand anfassen muss, steht oben. */}
      <div className="mb-6 border border-white/10 rounded-sm bg-[#121212] p-5" data-testid="dashboard-tasks">
        <div className="flex items-center justify-between gap-4 mb-4">
          <div>
            <div className="tls-type-label text-brand">Tageszentrale</div>
            <h2 className="tls-type-section mt-1">
              Offene Aufgaben{activeTaskItems.length > 0 ? ` · ${activeTaskItems.length}` : ""}
            </h2>
          </div>
          <span className="tls-type-small text-quiet">{formatWhen(new Date(), { time: false, relative: false })}</span>
        </div>
        {activeTaskItems.length > 0 ? (
          <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-3">
            {activeTaskItems.map((item) => (
              <Link key={item.key || item.label} to={item.to} className="border border-white/10 bg-[#0A0A0A] rounded-sm p-4 hover:border-brand/50 transition group" data-testid={`dashboard-task-${item.key || item.label}`}>
                <div className="flex items-center justify-between gap-3">
                  <item.icon className="w-4 h-4" style={{ color: item.tone }} />
                  <span className="text-brand group-hover:translate-x-0.5 transition-transform">→</span>
                </div>
                <div className="mt-3 tls-type-label text-white">{item.label}</div>
                <div className="mt-1 tls-type-small text-white/45 leading-relaxed">{item.detail}</div>
              </Link>
            ))}
          </div>
        ) : (
          <div data-testid="dashboard-tasks-empty" className="flex items-start gap-3 rounded-sm border border-ok/25 bg-ok/5 px-4 py-3">
            <ShieldCheck className="w-4 h-4 text-ok shrink-0 mt-0.5" />
            <span className="tls-type-small text-white/70">Nichts offen. Keine Konflikte, Anträge, Gewinne oder Fehler warten gerade auf dich.</span>
          </div>
        )}
        {/* Termine heute (#227): Matches, Check-ins und Events des Vereinstags als Liste, nicht nur die Zahl - nur für die
            Turnierleitung, der Server schickt sie sonst nicht (#1353). */}
        {Array.isArray(data?.today) && (
        <div className="mt-5 border-t border-white/10 pt-4" data-testid="dashboard-today">
          <div className="tls-type-label text-white/45 mb-2">Termine heute</div>
          {today.length ? (
            <ul className="divide-y divide-white/5">
              {today.map((item, index) => (
                <li key={`${item.kind}-${item.url}-${index}`} className="py-2 flex items-center gap-3 tls-type-small">
                  <span className="w-12 shrink-0 font-mono text-white/60 tabular-nums">{item.at ? formatClock(item.at) : "–"}</span>
                  <span className="shrink-0 tls-type-label" style={{ color: item.kind === "event" ? "#9F7AEA" : item.kind === "check_in" ? ROLE_COLORS.ok : "#23AAE1" }}>
                    {item.kind === "event" ? "Event" : item.kind === "check_in" ? "Check-in" : "Match"}
                  </span>
                  {may(item.url) ? (
                    <Link to={item.url} className="min-w-0 flex-1 tls-wrap text-white hover:text-brand">{item.title}</Link>
                  ) : (
                    <span className="min-w-0 flex-1 tls-wrap text-white">{item.title}</span>
                  )}
                  {item.detail && <span className="tls-type-small text-quiet shrink-0">{item.detail}</span>}
                </li>
              ))}
            </ul>
          ) : (
            <p className="tls-type-small text-white/45">Heute steht nichts an – keine Matches, Check-ins oder Events.</p>
          )}
        </div>
        )}
        {secondaryTaskItems.length > 0 && (
          <details className="mt-4 border-t border-white/10 pt-4 group">
            <summary className="cursor-pointer list-none tls-type-label text-white/45 hover:text-white inline-flex items-center gap-2">
              Weitere Werkzeuge <span className="text-brand group-open:rotate-90 transition-transform">→</span>
            </summary>
            <div className="mt-3 flex flex-wrap gap-2">
              {secondaryTaskItems.map((item) => (
                <Link
                  key={item.label}
                  to={item.to}
                  className="inline-flex items-center gap-2 rounded-sm border border-white/10 bg-[#0A0A0A] px-3 py-2 tls-type-label text-white/55 hover:border-brand/50 hover:text-white"
                >
                  <item.icon className="w-3.5 h-3.5" style={{ color: item.tone }} />
                  {item.label}
                </Link>
              ))}
            </div>
          </details>
        )}
      </div>

      {quickActions.length > 0 && (
        <div className="mb-8 border border-white/10 rounded-sm bg-[#121212] p-5" data-testid="dashboard-quick-actions">
          <h2 className="tls-type-section mb-3">Schnellzugriff</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
            {quickActions.map((action) => (
              <Link
                key={action.to}
                to={action.to}
                data-testid={action.testId}
                className={action.primary
                  ? "px-4 py-3 border border-brand/40 text-brand tls-type-label rounded-sm hover:bg-brand/10"
                  : "px-4 py-3 border border-white/10 text-white tls-type-label rounded-sm hover:border-brand/40"}
              >
                {action.label}
              </Link>
            ))}
          </div>
        </div>
      )}

      {kpis.length > 0 && (
      <div data-testid="dashboard-kpis">
        <h2 className="tls-type-section mb-3">Zahlen im Überblick</h2>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {kpis.map((k) => {
            const tile = (
              <>
                <div className="flex items-center justify-between">
                  <span className="tls-type-label text-white/50">{k.label}</span>
                  <k.icon className="w-4 h-4" style={{ color: k.color }} />
                </div>
                <div className="mt-3 tls-type-title tls-type-num text-white">{k.value ?? "—"}</div>
              </>
            );
            const look = "border border-white/10 rounded-sm bg-[#121212] p-4 hover:border-brand/40 transition";
            return k.to
              ? <Link key={k.label} to={k.to} data-testid={`kpi-${k.label}`} className={`block ${look}`}>{tile}</Link>
              : <div key={k.label} data-testid={`kpi-${k.label}`} className={look}>{tile}</div>;
          })}
        </div>
      </div>
      )}

      {canGrowth && (
      <div className="mt-8 border border-white/10 rounded-sm bg-[#121212] p-5" data-testid="dashboard-growth-widget">
        <div className="flex flex-wrap items-end justify-between gap-4 mb-4">
          <div>
            <div className="tls-type-label text-brand inline-flex items-center gap-2">
              <TrendingUp className="w-3.5 h-3.5" /> Wachstum · letzte 30 Tage
            </div>
            <h2 className="tls-type-section mt-1">Logins, Konten & Vereinsmitglieder</h2>
          </div>
          {/* Am Handy als Kacheln untereinander (2 x 2), ab sm in einer Zeile wie bisher. */}
          <div className="grid grid-cols-2 gap-4 w-full sm:w-auto sm:flex sm:gap-5 sm:text-right">
            <div>
              <div className="tls-type-label text-white/45">Logins</div>
              <div className="tls-type-section tls-type-num text-brand">{totalLogins30d}</div>
            </div>
            <div>
              <div className="tls-type-label text-white/45">Neue Konten</div>
              <div className="tls-type-section tls-type-num text-ok" data-testid="growth-new-accounts">{newUsers30d}</div>
            </div>
            <div>
              <div className="tls-type-label text-white/45">Konten gesamt</div>
              <div className="tls-type-section tls-type-num text-brand" data-testid="growth-total-accounts">{growthData.length ? growthData[growthData.length - 1].total_users : "—"}</div>
            </div>
            <div>
              <div className="tls-type-label text-white/45 hyphens-auto [overflow-wrap:anywhere]">Neue Vereinsmitglieder</div>
              <div className="tls-type-section tls-type-num text-white" data-testid="growth-new-club-members">{newClubMembers30d ?? "—"}</div>
            </div>
          </div>
        </div>
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={growthData} margin={{ top: 4, right: 4, bottom: 0, left: -18 }}>
              <defs>
                <linearGradient id="growthLogins" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#23AAE1" stopOpacity={0.35} />
                  <stop offset="100%" stopColor="#23AAE1" stopOpacity={0.02} />
                </linearGradient>
                <linearGradient id="growthUsers" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={ROLE_COLORS.ok} stopOpacity={0.3} />
                  <stop offset="100%" stopColor={ROLE_COLORS.ok} stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
              <XAxis dataKey="label" tick={{ fill: "rgba(255,255,255,0.4)", fontSize: 12 }} tickLine={false} axisLine={{ stroke: "rgba(255,255,255,0.1)" }} interval="preserveStartEnd" minTickGap={26} />
              <YAxis yAxisId="left" allowDecimals={false} tick={{ fill: "rgba(255,255,255,0.4)", fontSize: 12 }} tickLine={false} axisLine={false} />
              <YAxis yAxisId="right" orientation="right" allowDecimals={false} tick={{ fill: "rgba(35,170,225,0.55)", fontSize: 12 }} tickLine={false} axisLine={false} width={40} domain={["auto", "auto"]} />
              <Tooltip
                contentStyle={{ background: "#0A0A0A", border: "1px solid rgba(255,255,255,0.14)", borderRadius: 4, fontSize: 12 }}
                labelStyle={{ color: "rgba(255,255,255,0.6)", fontWeight: 700 }}
                formatter={(value, name) => [value, name === "logins" ? "Logins" : name === "new_users" ? "Neue Konten" : "Konten gesamt"]}
              />
              <Area yAxisId="left" type="monotone" dataKey="logins" name="logins" stroke="#23AAE1" strokeWidth={2} fill="url(#growthLogins)" />
              <Area yAxisId="left" type="monotone" dataKey="new_users" name="new_users" stroke={ROLE_COLORS.ok} strokeWidth={1.5} fill="url(#growthUsers)" />
              <Line yAxisId="right" type="monotone" dataKey="total_users" name="total_users" stroke={ROLE_COLORS.brand} strokeWidth={2} dot={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <div className="mt-3 flex flex-wrap gap-4 tls-type-label">
          <span className="inline-flex items-center gap-1.5 text-white/55"><span className="w-2.5 h-2.5 rounded-full bg-brand" /> Logins / Tag</span>
          <span className="inline-flex items-center gap-1.5 text-white/55"><span className="w-2.5 h-2.5 rounded-full bg-ok" /> Neue Konten / Tag</span>
          <span className="inline-flex items-center gap-1.5 text-white/55"><span className="w-2.5 h-2.5 rounded-full bg-brand" /> Konten gesamt</span>
        </div>
      </div>
      )}

      {settingsHub.length > 0 && (
      <div className="mt-8 border border-white/10 rounded-sm bg-[#121212] p-5" data-testid="dashboard-settings-hub">
        <div className="flex items-center justify-between gap-4 mb-4">
          <div>
            <div className="tls-type-label text-brand">Einstellungen-Zentrale</div>
            <h2 className="tls-type-section mt-1">Alles konfigurieren</h2>
          </div>
          {may("/admin/integrations") && <Link to="/admin/integrations" className="tls-type-label text-brand hover:text-white">Alle Einstellungen</Link>}
        </div>
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-3">
          {settingsHub.map((s) => (
            <Link key={s.label} to={s.to} data-testid={`settings-hub-${s.label}`} className="border border-white/10 bg-[#0A0A0A] rounded-sm p-4 hover:border-brand/50 transition group">
              <div className="flex items-center justify-between gap-2">
                <s.icon className="w-4 h-4 text-brand" />
                {s.ok !== undefined ? <StatusDot ok={s.ok} /> : <span className="text-brand opacity-0 group-hover:opacity-100 transition">→</span>}
              </div>
              <div className="mt-3 tls-type-label text-white hyphens-auto [overflow-wrap:anywhere]">{s.label}</div>
              <div className="mt-1 tls-type-small text-white/45 leading-relaxed tls-wrap">{s.detail}</div>
            </Link>
          ))}
        </div>
      </div>
      )}

      {/* Letzte Adminaktionen: nur, wenn der Server sie schickt - der Kassier bekommt sie nicht (#1353). */}
      {Array.isArray(data?.recent_audit_logs) && (
      <div className="mt-8 border border-white/10 rounded-sm bg-[#121212] p-5" data-testid="dashboard-audit-log">
        <div className="mb-3 flex items-center justify-between gap-3">
          <h2 className="tls-type-section flex items-center gap-2"><ShieldCheck className="w-4 h-4" /> Letzte Adminaktionen</h2>
          {may("/admin/ops") && <Link to="/admin/ops?tab=events" className="tls-type-label text-brand hover:text-white">Alle Logs</Link>}
        </div>
        <div className="space-y-2 tls-type-small">
          {(data?.recent_audit_logs || []).slice(0, 8).map((l, i) => (
            <div key={i} className="flex items-center justify-between gap-3 border-b border-white/5 pb-2">
              <span className="text-white/80 tls-wrap">{l.action}</span>
              <span className="text-quiet tls-type-small shrink-0">{l.created_at && formatWhen(l.created_at)}</span>
            </div>
          ))}
          {data.recent_audit_logs.length === 0 && <div className="text-white/40">Keine Einträge.</div>}
        </div>
      </div>
      )}
    </AdminLayout>
  );
}
