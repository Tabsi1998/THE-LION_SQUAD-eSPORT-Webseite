import { useCallback, useEffect, useState } from "react";
import { Copy, RefreshCw, Search, Share2, UserPlus, X } from "lucide-react";
import { toast } from "sonner";
import { api, formatRequestError } from "@/lib/api";
import { searchLimitHint } from "@/lib/searchLimit";
import { SideSheet } from "@/components/tls/SideSheet";
import { BrandedQRCode } from "@/components/tls/BrandedQRCode";
import { AuthFormAlert } from "@/components/tls/AuthFormFields";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { useSubmissionGuard } from "@/hooks/useSubmissionGuard";
import { useLoad } from "@/hooks/useLoad";
import { LoadNotice } from "@/components/tls/LoadState";
import { formatWhen } from "@/lib/datetime";

// „Einladen“ auf der Team-Seite (#1191): Link mit QR-Code - wer ihn öffnet, landet im Team und tippt nur noch
// „Beitreten“. Neu erzeugen macht den alten Link ungültig. Darunter der Beitrittscode als Rückfall und die Suche nach
// Benutzern für eine persönliche Einladung.

async function copy(value, message) {
  try {
    await navigator.clipboard.writeText(value || "");
    toast.success(message);
  } catch {
    toast.error("Kopieren hat nicht geklappt.");
  }
}

export function TeamInviteSheet({ team, onClose, onCodeRenewed }) {
  const [link, setLink] = useState(null);
  const [joinCode, setJoinCode] = useState(team.join_code || "");
  const [error, setError] = useState("");
  const confirm = useConfirm();
  const { submitting, submitOnce } = useSubmissionGuard();

  const load = useCallback(async () => {
    try {
      const { data } = await api.get(`/teams/${team.id}/invite-link`);
      setLink(data);
      setError("");
    } catch (err) {
      setError(formatRequestError(err, "Der Einladungs-Link konnte nicht geladen werden."));
    }
  }, [team.id]);

  useEffect(() => { load(); }, [load]);

  const renew = async () => {
    if (!await confirm({
      title: "Neuen Link erzeugen?",
      description: "Der bisherige Link und sein QR-Code gelten danach nicht mehr. Wer schon im Team ist, bleibt drin.",
      confirmLabel: "Neuen Link erzeugen",
      tone: "info",
    })) return;
    const attempt = await submitOnce(async () => {
      const { data } = await api.post(`/teams/${team.id}/invite-link`);
      setLink(data);
      toast.success("Neuer Link ist da – der alte gilt nicht mehr.");
    });
    if (attempt.started && attempt.error) setError(formatRequestError(attempt.error, "Neuer Link hat nicht geklappt."));
  };

  // Beitrittscode erneuern (#2128, TM10): wie der Link - der alte Code gilt danach nicht mehr.
  const renewCode = async () => {
    if (!await confirm({
      title: "Neuen Beitrittscode erzeugen?",
      description: "Der bisherige Code gilt danach nicht mehr. Wer schon im Team ist, bleibt drin; der Einladungs-Link bleibt, wie er ist.",
      confirmLabel: "Neuen Code erzeugen",
      tone: "info",
    })) return;
    const attempt = await submitOnce(async () => {
      const { data } = await api.post(`/teams/${team.id}/join-code`);
      setJoinCode(data.join_code);
      toast.success("Neuer Beitrittscode ist da – der alte gilt nicht mehr.");
      onCodeRenewed?.();
    });
    if (attempt.started && attempt.error) setError(formatRequestError(attempt.error, "Neuer Beitrittscode hat nicht geklappt."));
  };

  const share = async () => {
    if (!link?.url) return;
    if (navigator.share) {
      try {
        await navigator.share({ title: `${team.name} – Einladung`, text: `Komm in unser Team ${team.name} bei THE LION SQUAD:`, url: link.url });
        return;
      } catch (err) {
        if (err?.name === "AbortError") return;
      }
    }
    copy(link.url, "Link kopiert.");
  };

  return (
    <SideSheet title="Ins Team einladen" eyebrow={`[${team.tag}] ${team.name}`} onClose={onClose} testId="team-invite-sheet">
      {error ? <AuthFormAlert id="team-invite-link-error">{error}</AuthFormAlert> : null}
      <section className="border border-white/10 bg-[#121212] rounded-sm p-4 space-y-4" data-testid="team-invite-link">
        <div className="flex flex-col sm:flex-row items-center gap-4">
          {link?.url ? <BrandedQRCode value={link.url} size={168} className="shrink-0" /> : <div className="w-[168px] h-[168px] bg-white/5 rounded-sm animate-pulse" />}
          <div className="min-w-0 text-center sm:text-left">
            <div className="font-bold">QR-Code zeigen oder Link teilen</div>
            <p className="mt-1 tls-type-small text-white/55">Wer den Link öffnet, landet hier im Team und tippt nur noch „Beitreten“ – in der App und auf der Website.</p>
          </div>
        </div>
        <div className="flex gap-2">
          <input readOnly value={link?.url || ""} aria-label="Einladungs-Link" data-testid="team-invite-url" className="flex-1 min-w-0 bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-xs text-white/75" />
          <button type="button" onClick={() => copy(link?.url, "Link kopiert.")} disabled={!link} aria-label="Link kopieren" data-testid="team-invite-copy" className="tls-btn tls-btn--secondary px-3 py-2 rounded-sm"><Copy className="w-4 h-4" /></button>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={share} disabled={!link} data-testid="team-invite-share" className="tls-btn tls-btn--primary inline-flex items-center gap-2 px-4 py-2 rounded-sm tls-type-label disabled:opacity-50">
            <Share2 className="w-3.5 h-3.5" /> Link teilen
          </button>
          <button type="button" onClick={renew} disabled={!link || submitting} data-testid="team-invite-renew" className="tls-btn tls-btn--quiet inline-flex items-center gap-2 px-4 py-2 rounded-sm tls-type-label disabled:opacity-50">
            <RefreshCw className="w-3.5 h-3.5" /> Neuen Link erzeugen
          </button>
        </div>
      </section>

      {joinCode ? (
        <section className="border border-brand/25 bg-brand/5 rounded-sm p-4" data-testid="team-join-code-box">
          <div className="tls-type-label text-brand">Beitrittscode</div>
          <p className="mt-1 tls-type-small text-white/55" data-testid="team-join-code-hint">
            {team.is_public === false
              ? "Das Team ist privat: Außenstehende sehen die Teamseite nicht und können den Code dort nicht eingeben. Lade über den Link oder persönlich ein."
              : "Falls der Link nicht geht: Code auf der Team-Seite unter „Team beitreten“ eingeben."}
          </p>
          <div className="mt-2 flex gap-2">
            <code className="flex-1 min-w-0 break-all bg-black/40 border border-white/10 px-3 py-2 rounded-sm tls-type-small" data-testid="team-join-code-value">{joinCode}</code>
            <button type="button" onClick={() => copy(joinCode, "Beitrittscode kopiert.")} aria-label="Beitrittscode kopieren" className="tls-btn tls-btn--secondary px-3 py-2 rounded-sm"><Copy className="w-4 h-4" /></button>
          </div>
          <button type="button" onClick={renewCode} disabled={submitting} data-testid="team-join-code-renew" className="tls-btn tls-btn--quiet mt-2 inline-flex items-center gap-2 px-4 py-2 rounded-sm tls-type-label disabled:opacity-50">
            <RefreshCw className="w-3.5 h-3.5" /> Beitrittscode erneuern
          </button>
        </section>
      ) : null}

      <InviteMemberPanel team={team} />
    </SideSheet>
  );
}

export function InviteMemberPanel({ team }) {
  const [query, setQuery] = useState("");
  const { submitting: inviting, submitOnce } = useSubmissionGuard();
  const [inviteError, setInviteError] = useState("");
  // Offene Einladungen (#2113, L-A1): wer schon eingeladen ist, steht darunter - mit „Zurückziehen“.
  const pending = useLoad(["team-invites", team.id], ({ signal }) => (
    api.get(`/teams/${team.id}/invites`, { signal }).then(({ data }) => (Array.isArray(data) ? data : []))
  ));

  // Nur die Antwort auf den aktuellen Begriff zählt (#985): ein neuer Begriff oder ein leeres Feld lässt eine laufende
  // Suche verfallen. Ein Fehler ist kein „Keine passenden Benutzer“.
  const needle = query.trim();
  const search = useLoad(needle.length >= 2 ? ["invite-candidates", team.id, needle] : null, ({ signal }) => (
    api.get(`/teams/${team.id}/invite-candidates?q=${encodeURIComponent(needle)}`, { signal }).then(({ data }) => (Array.isArray(data) ? data : []))
  ), { debounceMs: 220 });
  const candidates = search.data || [];
  const loading = search.status === "loading";

  const invite = async (user) => {
    setInviteError("");
    const attempt = await submitOnce(async () => {
      await api.post(`/teams/${team.id}/invites`, { user_id: user.id });
      toast.success(`${user.display_name || user.username} eingeladen.`);
      search.mutate((rows) => rows.map((row) => row.id === user.id ? { ...row, has_pending_invite: true } : row));
      pending.reload();
    });
    if (attempt.started && attempt.error) {
      const message = formatRequestError(attempt.error, "Einladung konnte nicht gesendet werden.");
      setInviteError(message);
      toast.error(message);
    }
  };

  return (
    <section className="border border-[#29B6E8]/25 bg-[#29B6E8]/5 rounded-sm p-4 space-y-3" data-testid="team-invite-members">
      <div>
        <div className="tls-type-label text-[#29B6E8]">Persönlich einladen</div>
        <p className="mt-1 tls-type-small text-white/45">Benutzer suchen – die Einladung landet bei ihnen in der Glocke.</p>
      </div>
      <div className="relative">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-white/35" />
        <input
          value={query}
          onChange={(e) => { setQuery(e.target.value); setInviteError(""); }}
          placeholder="Username suchen"
          className="w-full bg-[#0A0A0A] border border-white/10 pl-9 pr-3 py-2 rounded-sm text-sm"
        />
      </div>
      <div className="space-y-2">
        {loading && <div className="tls-type-small text-quiet">Suche läuft...</div>}
        {candidates.map((candidate) => (
          <div key={candidate.id} className="flex items-center gap-2 border border-white/10 bg-[#0A0A0A] rounded-sm p-2">
            <div className="min-w-0 flex-1">
              <div className="font-bold tls-type-small tls-wrap tls-wrap--name">{candidate.display_name || candidate.username}</div>
              <div className="tls-type-small text-quiet tls-wrap tls-wrap--name">@{candidate.username}</div>
            </div>
            <button
              type="button"
              disabled={candidate.has_pending_invite || inviting}
              onClick={() => invite(candidate)}
              className="tls-btn tls-btn--secondary shrink-0 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-sm tls-type-label disabled:opacity-45 disabled:pointer-events-none"
            >
              <UserPlus className="w-3.5 h-3.5" /> {candidate.has_pending_invite ? "Offen" : "Einladen"}
            </button>
          </div>
        ))}
        {search.status === "empty" && <div className="tls-type-small text-quiet">Keine passenden Benutzer gefunden.</div>}
        {/* Suchgrenze (#2700): bei 429 der Satz des Servers, wie lange es dauert - sonst der allgemeine Hinweis. */}
        {search.status === "error" && (searchLimitHint(search.error)
          ? <div role="status" data-testid="team-invite-search-limit" className="tls-type-small text-warn">{searchLimitHint(search.error)}</div>
          : <LoadNotice testId="team-invite-search-error" message="Die Suche hat nicht geklappt." onRetry={search.reload} />)}
        {inviteError && <AuthFormAlert id="team-invite-error">{inviteError}</AuthFormAlert>}
      </div>
      <PendingInvites team={team} load={pending} onWithdrawn={(invite) => search.mutate((rows) => (rows || []).map((row) => (
        row.id === invite.user?.id ? { ...row, has_pending_invite: false } : row
      )))} />
    </section>
  );
}

// Offene Einladungen (#2113, L-A1): wen das Team eingeladen hat und wer es war; „Zurückziehen“ nimmt die Einladung
// nach einer Rückfrage zurück - sie verschwindet bei der Person aus der Glocke. Ohne offene Einladung kein Abschnitt.
export function PendingInvites({ team, load, onWithdrawn }) {
  const confirm = useConfirm();
  const { submitting, submitOnce } = useSubmissionGuard();
  const [error, setError] = useState("");
  const rows = load.data || [];

  const withdraw = async (invite) => {
    const name = invite.user?.display_name || invite.user?.username || "diese Person";
    if (!await confirm({
      title: "Einladung zurückziehen?",
      description: `${name} kann der Einladung dann nicht mehr folgen. Du kannst später neu einladen.`,
      confirmLabel: "Zurückziehen",
      cancelLabel: "Behalten",
      tone: "danger",
    })) return;
    setError("");
    const attempt = await submitOnce(async () => {
      await api.delete(`/teams/${team.id}/invites/${invite.id}`);
      toast.success(`Einladung an ${name} zurückgezogen.`);
      load.mutate((current) => (current || []).filter((row) => row.id !== invite.id));
      onWithdrawn?.(invite);
    });
    if (attempt.started && attempt.error) {
      const message = formatRequestError(attempt.error, "Die Einladung konnte nicht zurückgezogen werden.");
      setError(message);
      toast.error(message);
      load.reload();
    }
  };

  if (load.status === "error") {
    return <LoadNotice testId="team-pending-invites-error" message="Die offenen Einladungen konnten nicht geladen werden." onRetry={load.reload} />;
  }
  if (!rows.length) return null;
  return (
    <div className="space-y-2 border-t border-white/10 pt-3" data-testid="team-pending-invites">
      <div className="tls-type-label text-white/55">Offene Einladungen ({rows.length})</div>
      {rows.map((invite) => (
        <div key={invite.id} className="flex items-center gap-2 border border-white/10 bg-[#0A0A0A] rounded-sm p-2" data-testid={`team-pending-invite-${invite.id}`}>
          <div className="min-w-0 flex-1">
            <div className="font-bold tls-type-small tls-wrap tls-wrap--name">{invite.user?.display_name || invite.user?.username || "Unbekannt"}</div>
            <div className="tls-type-small text-quiet tls-wrap tls-wrap--name">
              {invite.inviter ? `eingeladen von ${invite.inviter.display_name || invite.inviter.username}` : "wartet auf Antwort"}
              {invite.created_at ? ` · ${formatWhen(invite.created_at, { time: false })}` : ""}
            </div>
          </div>
          <button
            type="button"
            disabled={submitting}
            onClick={() => withdraw(invite)}
            data-testid={`team-pending-invite-withdraw-${invite.id}`}
            className="tls-btn tls-btn--quiet shrink-0 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-sm tls-type-label disabled:opacity-45"
          >
            <X className="w-3.5 h-3.5" /> Zurückziehen
          </button>
        </div>
      ))}
      {error && <AuthFormAlert id="team-pending-invite-error">{error}</AuthFormAlert>}
    </div>
  );
}

export default TeamInviteSheet;
