import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { nameWrapClass } from "@/lib/headName";
import { problemKind } from "@/lib/loadProblem";
import { PublicErrorState } from "@/components/tls/PublicEmptyState";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { LazyImg } from "@/components/tls/LazyImg";
import { SkeletonList } from "@/components/tls/Skeleton";
import { useAuth } from "@/context/AuthContext";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { Crown, Gamepad2, Monitor, ArrowRight, UserRound, Users as UsersIcon } from "lucide-react";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { BreakableName } from "@/components/tls/BreakableName";

function memberGamertag(member) {
  return member.gamertag || member.linked_account?.username || member.display_name;
}

function memberRealName(member) {
  const tag = memberGamertag(member);
  return member.real_name || (member.display_name && member.display_name !== tag ? member.display_name : "");
}

export function memberInitials(member) {
  const source = String(member.display_name || memberGamertag(member) || "?").trim();
  const parts = source.split(/\s+/).filter(Boolean);
  return (parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : source.slice(0, 2)).toUpperCase();
}

// Mitgliederverzeichnis (#410, #1536): wer Vereinsmitglied ist und der Nennung auf der Website zugestimmt hat, steht
// hier; das Profil pflegt der Vorstand. Mitglieder ohne Zustimmung zählen anonym, ohne Namen und Bild. Kein Alter auf
// der Karte (es stand als „Level“ da), Foto in einem festen Porträt-Rahmen, ohne Foto Initialen.

// So viele anonyme Figuren stehen höchstens da, der Rest als Zahl.
const ANONYMOUS_FIGURES = 24;

export function anonymousText(count, withNamed) {
  const people = count === 1 ? "1 Mitglied" : `${count} Mitglieder`;
  const lead = withNamed ? (count === 1 ? "Dazu 1 weiteres Mitglied" : `Dazu ${count} weitere Mitglieder`) : people;
  return `${lead} ohne Namen und Bild – ${count === 1 ? "es hat" : "sie haben"} der Nennung hier nicht zugestimmt.`;
}

function AnonymousMembers({ count, withNamed }) {
  return (
    <div className="mt-16 border border-white/10 rounded-sm bg-[#121212] p-5" data-testid="members-anonymous">
      <div className="flex flex-wrap items-center gap-2" aria-hidden="true">
        {Array.from({ length: Math.min(count, ANONYMOUS_FIGURES) }, (_, index) => (
          <span key={index} className="inline-flex w-9 h-9 items-center justify-center rounded-full bg-white/5 border border-white/10">
            <UserRound className="w-4 h-4 text-white/50" />
          </span>
        ))}
        {count > ANONYMOUS_FIGURES && <span className="tls-type-label text-white/45">+{count - ANONYMOUS_FIGURES}</span>}
      </div>
      <p className="mt-3 tls-type-body text-white/65">{anonymousText(count, withNamed)}</p>
    </div>
  );
}

export default function MembersDirectoryPage() {
  useDocumentTitle(
    "Vereinsmitglieder",
    "Offizielle Vereinsmitglieder von THE LION SQUAD - eSPORTS: Gaming Profile, Rollen, Teams und Community aus Tirol."
  );

  const { isClubMember } = useAuth();
  const [members, setMembers] = useState([]);
  const [loading, setLoading] = useState(true);
  // Ladefehler (#2412): ohne Liste steht der Fehler mit „Nochmal versuchen“ da, nicht „noch nichts da“.
  const [problem, setProblem] = useState(null);

  const load = useCallback(() => {
    setLoading(true);
    api.get("/membership/profiles").then(({ data }) => { setMembers(data); setProblem(null); }).catch((error) => setProblem(problemKind(error))).finally(() => setLoading(false));
  }, []);
  useEffect(() => { load(); }, [load]);
  useApiInvalidation(load, ["membership", "users"]);
  // Anonyme Mitglieder (#1536): nur eine Zahl. Kommt sie nicht, fehlt nur diese Zeile.
  const [anonymous, setAnonymous] = useState(0);
  useEffect(() => {
    api.get("/membership/count").then(({ data }) => setAnonymous(Number.isInteger(data?.anonymous) ? data.anonymous : 0)).catch(() => setAnonymous(0));
  }, []);

  return (
    <PublicLayout>
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
        <div className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-4 mb-10 min-w-0">
          <div className="min-w-0">
            <span className="tls-type-label text-honor">DAS RUDEL</span>
            <h1 className="tls-type-title mt-2" data-testid="members-heading"><ShortCaps>Vereins&shy;mitglieder</ShortCaps></h1>
            <p className="mt-3 text-white/60 max-w-2xl">
              Die Mitglieder von THE LION SQUAD - eSPORTS: Wer dabei ist und der Nennung auf der Website zugestimmt hat, steht hier mit Namen und Foto. Die Profile pflegt der Vorstand.
            </p>
          </div>
          {isClubMember ? (
            <Link to="/einstellungen/mitgliedschaft" data-testid="members-own-entry" className="tls-btn tls-btn--secondary inline-flex items-center self-start shrink-0 gap-2 px-5 py-3 font-bold uppercase tracking-wider rounded-sm">
              <Crown className="w-4 h-4" /> Mein Eintrag
            </Link>
          ) : (
            <Link to="/membership/join" data-testid="members-join-cta" className="tls-btn tls-btn--primary inline-flex items-center self-start shrink-0 gap-2 px-5 py-3 font-bold uppercase tracking-wider rounded-sm">
              <Crown className="w-4 h-4" /> Mitglied werden
            </Link>
          )}
        </div>

        {loading ? (
          <SkeletonList rows={6} label="Lade Mitglieder" />
        ) : problem && members.length === 0 ? (
          <PublicErrorState kind={problem} onRetry={load} />
        ) : members.length === 0 ? (
          anonymous > 0 ? <AnonymousMembers count={anonymous} withNamed={false} /> : (
            <div className="border border-dashed border-white/15 rounded-sm p-10 text-center text-white/50">
              <UsersIcon className="w-8 h-8 mx-auto opacity-40 mb-3" />
              <div className="tls-type-card">Noch keine öffentlichen Mitglieder</div>
              <div className="tls-type-small mt-2">Sobald Mitglieder der Nennung zustimmen, erscheinen sie hier.</div>
            </div>
          )
        ) : (
          <>
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4 gap-x-8 gap-y-16 pt-8 min-w-0">
              {members.map((m) => (
                <Link
                  key={m.slug}
                  to={`/members/${m.slug}`}
                  data-testid={`member-card-${m.slug}`}
                  className="group relative flex flex-col min-h-[30rem] sm:min-h-[33rem] overflow-visible min-w-0"
                >
                  <div className="absolute inset-x-4 top-10 bottom-20 bg-[radial-gradient(circle_at_50%_18%,rgba(255,215,0,0.16),rgba(35,170,225,0.08)_35%,rgba(10,10,10,0)_72%)] opacity-90 group-hover:opacity-100 transition" />
                  <div className="absolute inset-x-8 bottom-[5.4rem] h-10 bg-black/45 blur-2xl rounded-full" />
                  <div className="relative h-[24rem] sm:h-[27rem] shrink-0 overflow-hidden rounded-sm border border-white/10 bg-[#111]">
                    {m.photo_url ? (
                      <LazyImg
                        src={m.photo_url}
                        alt=""
                        sizes="(min-width: 1536px) 25vw, (min-width: 1024px) 33vw, (min-width: 640px) 50vw, 100vw"
                        className="absolute inset-0 z-10 w-full h-full object-cover object-top group-hover:scale-[1.03] transition duration-500"
                      />
                    ) : (
                      <div className="absolute inset-0 z-10 flex items-center justify-center bg-gradient-to-b from-honor/10 via-[#121212] to-[#0A0A0A]" data-testid={`member-card-initials-${m.slug}`}>
                        <span className="tls-type-section text-honor/70">{memberInitials(m)}</span>
                      </div>
                    )}
                  </div>
                  {/* Der Kasten zieht über die ganze Höhe der Karte, „Profil ansehen“ steht unten - in einer Reihe gleich hoch, auch wenn
                      Spiele und Plattformen ganz dastehen (#1314). */}
                  <div className="relative z-20 -mt-14 mx-3 flex flex-1 flex-col bg-gradient-to-t from-black via-black/90 to-black/55 px-4 py-4 shadow-[0_-18px_38px_rgba(0,0,0,0.55)]">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className={`tls-type-section text-white group-hover:text-honor leading-tight ${nameWrapClass(memberGamertag(m))}`}>
                          <BreakableName>{memberGamertag(m)}</BreakableName>
                        </div>
                        {memberRealName(m) && (
                          <div className={`mt-1 tls-type-small font-semibold text-white/55 ${nameWrapClass(memberRealName(m))}`}><BreakableName>{memberRealName(m)}</BreakableName></div>
                        )}
                      </div>
                      <Crown className="w-4 h-4 mt-1 text-honor shrink-0" />
                    </div>
                    {m.role_title && (
                      <div className="mt-2 tls-type-label text-honor/90">{m.role_title}</div>
                    )}
                    <div className="mt-4 space-y-2">
                      {!!m.games?.length && (
                        <div className="flex items-start gap-2 tls-type-small text-white/55">
                          <Gamepad2 className="w-3.5 h-3.5 mt-0.5 text-brand" />
                          <span className="tls-wrap">{m.games.join(", ")}</span>
                        </div>
                      )}
                      {!!m.platforms?.length && (
                        <div className="flex items-start gap-2 tls-type-small text-white/55">
                          <Monitor className="w-3.5 h-3.5 mt-0.5 text-brand" />
                          <span className="tls-wrap">{m.platforms.join(", ")}</span>
                        </div>
                      )}
                      <div className="flex items-center justify-between gap-2 pt-1">
                        {m.linked_account?.achievement_level && (
                          <div className="tls-type-label text-brand">
                            Konto-Level {m.linked_account.achievement_level.level}
                          </div>
                        )}
                      </div>
                    </div>
                    <div className="mt-auto pt-4 inline-flex self-start items-center gap-2 tls-type-label text-white/45 group-hover:text-honor transition">
                      Profil ansehen <ArrowRight className="w-3.5 h-3.5" />
                    </div>
                  </div>
                </Link>
              ))}
            </div>
            {anonymous > 0 && <AnonymousMembers count={anonymous} withNamed />}
          </>
        )}
      </section>
    </PublicLayout>
  );
}
