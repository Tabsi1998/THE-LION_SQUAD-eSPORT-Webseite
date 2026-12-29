import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Crown, ExternalLink, Gamepad2, Monitor, Radio, User as UserIcon } from "lucide-react";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { LazyImg } from "@/components/tls/LazyImg";
import { SizedImage } from "@/components/tls/SizedImage";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { RichContent } from "@/components/tls/RichContent";
import { StreamEmbed } from "@/components/tls/StreamEmbed";
import { AccountLevelPill, AccountLevelProgress, accountLevelFrameClass } from "@/components/tls/AccountLevel";
import { LevelAvatarFrame } from "@/components/tls/LevelAvatarFrame";
import { MemberReferences } from "@/components/tls/references/MemberReferences";
import { api } from "@/lib/api";
import { seoTextPreview } from "@/lib/textPreview";
import { headNameClass } from "@/lib/headName";
import { useCanonicalSlugRedirect, useRequestSlug } from "@/hooks/useCanonicalSlugRedirect";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { SkeletonDetailPage, SkeletonReveal } from "@/components/tls/Skeleton";

export default function MemberProfilePage() {
  const { slug: routeSlug } = useParams();
  // Umbenannt (#2709): nach dem Tausch der Adresse lädt die Seite weiter mit dem angefragten Slug - kein zweites Laden.
  const slug = useRequestSlug(routeSlug);
  const [loadedFor, setLoadedFor] = useState(null);
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const seoDescription = seoTextPreview(profile?.bio, "Vereinsmitglied bei THE LION SQUAD - eSPORTS aus Tirol.");
  useDocumentTitle(profile?.display_name || "Vereinsmitglied", seoDescription, {
    image: profile?.avatar_url || profile?.banner_url,
    type: "profile",
    canonical: profile?.slug ? `${window.location.origin}/members/${profile.slug}` : undefined,
  });
  useCanonicalSlugRedirect(routeSlug, profile?.slug, "/members", "", { loadedFor, id: profile?.id });

  useEffect(() => {
    setLoading(true);
    api.get(`/membership/profiles/${slug}`)
      .then(({ data }) => { setProfile(data); setLoadedFor(slug); })
      .catch(() => setProfile(null))
      .finally(() => setLoading(false));
  }, [slug]);

  return (
    <PublicLayout>
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
        <Breadcrumbs items={[{ label: "Start", to: "/" }, { label: "Vereinsmitglieder", to: "/members" }, { label: profile?.display_name || "Profil" }]} className="mb-6" />

        {/* Skelett in Form der Seite, danach weich einblenden (#1679); „nicht gefunden“ ist ein eigener Zustand. */}
        <SkeletonReveal loading={loading} fallback={<SkeletonDetailPage label="Lade Profil" className="min-h-[100svh]" />} testId="member-profile-content">
        {!profile ? (
          <div className="border border-dashed border-white/15 bg-[#121212] rounded-sm p-12 text-center">
            <UserIcon className="w-9 h-9 mx-auto text-quiet mb-3" />
            <h1 className="tls-type-title"><ShortCaps>Mitglied nicht gefunden</ShortCaps></h1>
            <Link to="/members" className="mt-4 inline-flex items-center gap-2 text-brand tls-type-label">
              <ArrowLeft className="w-4 h-4" /> Zur Übersicht
            </Link>
          </div>
        ) : (
          <>
            <MemberHero profile={profile} />

            <div className="mt-8 grid xl:grid-cols-[minmax(0,1fr)_21rem] gap-8 items-start">
              {/* Ohne Biografie fehlt der Absatz einfach (#1268) - kein Platzhaltertext. */}
              <div className="min-w-0" data-testid="member-bio">
                {profile.bio && <RichContent text={profile.bio} />}
              </div>
              <aside className="space-y-4">
                <InfoPanel title="Profil">
                  <InfoChips icon={Gamepad2} label="Games" values={profile.games} />
                  <InfoChips icon={Monitor} label="Plattformen" values={profile.platforms} />
                  {/* Weitere Angaben aus der Vereinsakte (Vereine 1.2): Zusatzfelder, die keiner Spalte zugeordnet sind. */}
                  {(profile.extra_fields || []).length > 0 && (
                    <dl className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2 tls-type-small" data-testid="member-extra-fields">
                      {profile.extra_fields.map((row) => (
                        <div key={row.code} className="flex gap-2">
                          <dt className="text-white/50 shrink-0">{row.label}:</dt>
                          <dd className="text-white/85">{row.value}</dd>
                        </div>
                      ))}
                    </dl>
                  )}
                  <LinkedAccountCard account={profile.linked_account} />
                </InfoPanel>
                <MemberTwitchEmbed account={profile.linked_account} />
                <Link to="/members" className="tls-btn tls-btn--quiet w-full inline-flex items-center justify-center gap-2 px-4 py-3 rounded-sm tls-type-label">
                  <ArrowLeft className="w-4 h-4" /> Alle Mitglieder
                </Link>
              </aside>
            </div>
            <MemberReferences profile={profile} />
          </>
        )}
        </SkeletonReveal>
      </section>
    </PublicLayout>
  );
}

function memberGamertag(profile) {
  return profile?.gamertag || profile?.linked_account?.username || profile?.display_name;
}

function memberRealName(profile) {
  const tag = memberGamertag(profile);
  return profile?.real_name || (profile?.display_name && profile.display_name !== tag ? profile.display_name : "");
}

function MemberHero({ profile }) {
  const name = memberGamertag(profile);
  return (
    <div className="relative min-h-[25rem] overflow-visible bg-[#0D0D0D] rounded-sm">
      {profile.cover_url && (
        <LazyImg src={profile.cover_url} alt="" priority sizes="100vw" className="absolute inset-0 w-full h-full object-cover opacity-30" />
      )}
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_25%_25%,rgba(255,215,0,0.13),rgba(35,170,225,0.07)_36%,rgba(10,10,10,0)_70%)]" />
      <div className="absolute inset-0 bg-gradient-to-t from-[#0A0A0A] via-[#0A0A0A]/70 to-[#0A0A0A]/10" />
      <div className="relative z-10 min-h-[25rem] grid md:grid-cols-[18rem_1fr] gap-4 items-end p-5 sm:p-8">
        <div className="relative h-80 md:h-[22rem] flex items-end justify-center md:justify-start -mb-10 md:-mb-12">
          <div className="absolute inset-x-8 bottom-5 h-10 bg-black/50 blur-2xl rounded-full" />
          {profile.photo_url ? (
            <LazyImg src={profile.photo_url} alt="" priority sizes="(min-width: 768px) 18rem, 90vw" className="relative z-10 max-h-[122%] w-full object-contain object-bottom drop-shadow-[0_30px_48px_rgba(0,0,0,0.62)]" />
          ) : (
            <div className="relative z-10 w-44 h-56 flex items-center justify-center text-quiet"><UserIcon className="w-12 h-12" /></div>
          )}
        </div>
        <div className="pb-3 md:pb-8 min-w-0">
          <span className="tls-type-label text-honor">Vereinsmitglied</span>
          {/* Langer Name (#1218): höchstens zwei Zeilen, eine Stufe kleiner, erst dann „…“. */}
          <h1 className={`mt-2 tls-type-title ${headNameClass(name)}`} title={name} data-testid="member-head-name">{name}</h1>
          {memberRealName(profile) && <p className="mt-2 text-white/60 font-bold">{memberRealName(profile)}</p>}
          {profile.role_title && <p className="mt-2 text-honor font-bold uppercase tracking-wider">{profile.role_title}</p>}
        </div>
      </div>
    </div>
  );
}

function MemberTwitchEmbed({ account }) {
  if (!account?.show_twitch_embed || !account?.twitch_handle) return null;
  const twitchUrl = `https://www.twitch.tv/${account.twitch_handle}`;
  return (
    <div data-testid="member-profile-twitch-embed" className="border border-white/10 bg-[#121212] rounded-sm p-4">
      <div className="mb-3">
        <div className="flex items-center gap-2 tls-type-label text-[#9146FF]">
          <Radio className="w-3 h-3" /> Twitch
        </div>
        <div className="mt-1 tls-type-label">Stream</div>
      </div>
      <StreamEmbed source={{
        twitch_enabled: true,
        twitch_channel: account.twitch_handle,
        stream_platform: "twitch",
        stream_title: account.username ? `@${account.username}` : "Twitch",
        stream_url: twitchUrl,
      }} compact showExternalLink={false} />
    </div>
  );
}

function LinkedAccountCard({ account }) {
  if (!account?.profile_url) return null;
  const level = account.achievement_level?.level || 1;
  const progress = account.achievement_level?.progress || 0;
  const prestige = account.achievement_level?.prestige || 0;
  return (
    <div>
      <div className="tls-type-label text-quiet">Plattformkonto</div>
      <Link
        to={account.profile_url}
        className={`tls-card mt-2 group block border ${accountLevelFrameClass(level)} bg-[#08151A] rounded-sm p-3`}
      >
        <div className="flex items-center gap-3">
          <LevelAvatarFrame level={level} prestige={prestige} size="list" className="shrink-0">
            {account.avatar_url ? (
              <SizedImage src={account.avatar_url} size={72} alt="" className="w-full h-full" />
            ) : (
              <div className="w-full h-full flex items-center justify-center text-quiet"><UserIcon className="w-6 h-6" /></div>
            )}
          </LevelAvatarFrame>
          <div className="min-w-0 flex-1">
            <div className="font-black tls-wrap tls-wrap--name text-white group-hover:text-brand">{account.display_name || account.username}</div>
            <div className="tls-type-small text-white/45 tls-wrap tls-wrap--name">@{account.username}</div>
            <div className="mt-2 flex items-center gap-2">
              <AccountLevelPill level={level} className="shrink-0 px-1.5 py-0 tls-type-small" />
              <div className="flex-1"><AccountLevelProgress level={level} progress={progress} compact /></div>
            </div>
          </div>
          <ExternalLink className="w-4 h-4 text-quiet group-hover:text-brand shrink-0" />
        </div>
      </Link>
    </div>
  );
}

function InfoPanel({ title, children }) {
  return (
    <div className="border border-white/10 bg-[#121212] rounded-sm p-5">
      <div className="font-black uppercase flex items-center gap-2">
        <Crown className="w-4 h-4 text-honor" /> {title}
      </div>
      <div className="mt-4 space-y-4">{children}</div>
    </div>
  );
}

function InfoChips({ icon: Icon, label, values }) {
  if (!values?.length) return null;
  return (
    <div>
      <div className="tls-type-label text-quiet flex items-center gap-1.5"><Icon className="w-3 h-3" /> {label}</div>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {values.map((value) => <span key={value} className="px-2 py-1 bg-white/5 border border-white/10 rounded-sm tls-type-small text-white/70">{value}</span>)}
      </div>
    </div>
  );
}
