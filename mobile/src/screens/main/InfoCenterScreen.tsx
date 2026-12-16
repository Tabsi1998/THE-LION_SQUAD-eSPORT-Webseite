import { Ionicons } from "@expo/vector-icons";
import { openLink } from "../../lib/openLink";
import React, { useCallback, useEffect, useLayoutEffect, useMemo, useState } from "react";
import { Pressable, RefreshControl, ScrollView, StyleSheet, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { Card } from "../../components/Card";
import { platformColor, platformIcon } from "../../components/LinkedAccounts";
import { PlatformIcon } from "../../components/PlatformIcon";
import { API_BASE_URL } from "../../config";
import { ContentCard } from "../../components/ContentCard";
import { ClubSuccess } from "../../components/references/ClubSuccess";
import { EmptyState, ErrorState, PartialLoadNotice, SkeletonList, loadProblem, type LoadProblem } from "../../components/ListState";
import { LoewenRangFrame } from "../../components/LoewenRangFrame";
import { frameLabel } from "../../lib/loewenRang";
import { MediaImage } from "../../components/MediaImage";
import { Screen } from "../../components/Screen";
import { SegmentedTabs } from "../../components/SegmentedTabs";
import { Body, Heading, Muted, Title } from "../../components/Text";
import { useAuth } from "../../auth/AuthContext";
import { api } from "../../lib/api";
import { formatDate, formatMembershipStatus, formatMembershipType, formatRole, placeParts } from "../../lib/format";
import { groupSponsorsByTier } from "../../lib/sponsors";
import type { MoreStackParamList } from "../../navigation/types";
import { colors, radius, typeScale } from "../../theme";
import type { ClubReference, LineageItem, ReferenceSummaryData, SeasonTarget, Showcase } from "../../lib/references";
import { partnerSeries } from "../../lib/seriesPartners";

// Partnerseiten (#469) liegen im Web; die App zeigt je Partner die Kanäle und den Weg dorthin.
const WEB_BASE_URL = API_BASE_URL.replace(/\/api\/?$/, "");
type PartnerChannel = { key: string; label: string; url: string; handle?: string | null };

type Props = NativeStackScreenProps<MoreStackParamList, "InfoCenter">;
type SectionKey = NonNullable<NonNullable<MoreStackParamList["InfoCenter"]>["section"]>;

const sections: Array<{ key: SectionKey; label: string }> = [
  { key: "sponsors", label: "Sponsoren" },
  { key: "partners", label: "Partner" },
  { key: "events", label: "Events" },
  { key: "benefits", label: "Vorteile" },
  // Kopfzeile „Erfolge“ (Entscheidung zu #1945); der Seitenkopf darunter heißt „Erfolge & Referenzen“.
  { key: "references", label: "Erfolge" },
  { key: "profiles", label: "Profile" },
];

// Ein Satz je Bereich für Mitglieder - vorher stand hier ein Entwicklersatz
// über "native App-Module" (#246).
const SECTION_INTRO: Record<SectionKey, string> = {
  sponsors: "Die Unternehmen, die den Verein unterstützen.",
  partners: "Vereine und Projekte, mit denen wir zusammenarbeiten.",
  events: "Kommende Termine des Vereins.",
  benefits: "Was dir die Mitgliedschaft bringt.",
  references: "Externe Turniere und Ligen, bei denen THE LION SQUAD - eSPORTS angetreten ist.",
  profiles: "Öffentliche Spielerprofile der Community.",
};

// Aus "Mehr" kommt man mit einem Bereich; dann ist das hier dessen Seite -
// mit eigenem Titel und ohne die Verschiebeleiste des Infocenters (#243).
const SECTION_GROUP: Record<SectionKey, string> = {
  sponsors: "Verein",
  partners: "Verein",
  events: "Verein",
  benefits: "Verein",
  references: "Verein",
  profiles: "Gaming",
};

export function InfoCenterScreen({ navigation, route }: Props) {
  const { user } = useAuth();
  const [section, setSection] = useState<SectionKey>(route.params?.section || "sponsors");
  const [sponsors, setSponsors] = useState<any[]>([]);
  const [partners, setPartners] = useState<any[]>([]);
  const [events, setEvents] = useState<any[]>([]);
  const [profiles, setProfiles] = useState<any[]>([]);
  const [benefits, setBenefits] = useState<any[]>([]);
  const [references, setReferences] = useState<ClubReference[]>([]);
  const [referenceSummary, setReferenceSummary] = useState<ReferenceSummaryData>(null);
  // Hauptkarte der Vitrine (#1945): wie im Web aus /references - fest gewählt oder automatisch.
  const [showcase, setShowcase] = useState<Showcase>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  // Was beim letzten Laden nicht kam (#1001, #1152): der Bereich behält seinen letzten Stand; ohne Stand zeigt er den
  // Fehler mit „Nochmal versuchen“ statt „Keine Sponsoren“.
  const [failed, setFailed] = useState<Partial<Record<SectionKey, LoadProblem>>>({});
  const active = useMemo(() => sections.find((item) => item.key === section) || sections[0], [section]);
  const fixedSection = Boolean(route.params?.section);

  useLayoutEffect(() => {
    navigation.setOptions({ title: fixedSection ? active.label : "Info Center" });
  }, [active.label, fixedSection, navigation]);

  const loadLive = useCallback(async () => {
    try {
      const [liveSponsors, livePartners, liveEvents, liveProfiles, liveBenefits, liveReferences] = await Promise.allSettled([
        api.get<any[]>("/sponsors"),
        api.get<any[]>("/partners"),
        api.get<any[]>("/events"),
        api.get<any[]>("/users/public-list"),
        api.get<any[]>("/membership/benefits"),
        api.get<ClubReference[] | { items?: ClubReference[]; summary?: ReferenceSummaryData; showcase?: Showcase }>("/references"),
      ]);
      const problems: Partial<Record<SectionKey, LoadProblem>> = {};
      const list = <T,>(key: SectionKey, result: PromiseSettledResult<{ data: T[] }>, set: (items: T[]) => void) => {
        if (result.status === "fulfilled") set(Array.isArray(result.value.data) ? result.value.data : []);
        else problems[key] = loadProblem(result.reason);
      };
      list("sponsors", liveSponsors, setSponsors);
      list("partners", livePartners, setPartners);
      list("events", liveEvents, setEvents);
      list("profiles", liveProfiles, setProfiles);
      list("benefits", liveBenefits, setBenefits);
      if (liveReferences.status === "fulfilled") {
        // Der Server liefert { items, summary }; die Liste war leer, solange die
        // App ein Array erwartete (#252). Ein Array bleibt für ältere Server erlaubt.
        const referenceData = liveReferences.value.data;
        setReferences(Array.isArray(referenceData) ? referenceData : referenceData?.items ?? []);
        setReferenceSummary(Array.isArray(referenceData) ? null : referenceData?.summary ?? null);
        setShowcase(Array.isArray(referenceData) ? null : referenceData?.showcase ?? null);
      } else {
        problems.references = loadProblem(liveReferences.reason);
      }
      setFailed(problems);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadLive();
  }, [loadLive]);

  useEffect(() => {
    if (route.params?.section) setSection(route.params.section);
  }, [route.params?.section]);

  return (
    <Screen padded={false}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); loadLive(); }} tintColor={colors.cyan} />}
      >
        {/* Erfolge (#1945) bringen ihren eigenen Kopf mit („Erfolgswand“, „Erfolge & Referenzen“). */}
        {active.key === "references" ? null : (
          <View style={styles.header}>
            <Muted style={styles.eyebrow}>{SECTION_GROUP[active.key]}</Muted>
            <Title>{active.label}</Title>
            <Muted>{SECTION_INTRO[active.key]}</Muted>
          </View>
        )}

        {fixedSection ? null : <SegmentedTabs items={sections} value={section} onChange={setSection} />}

        {loading ? (
          <SkeletonList count={4} hasImage={false} />
        ) : failed[section] && !sectionHasData(section, { sponsors, partners, events, profiles, benefits, references }) ? (
          <ErrorState problem={failed[section]} title={`${active.label} nicht gefunden`} onRetry={() => { void loadLive(); }} testID="info-center-error" />
        ) : (
          <>
            {/* Nachladen gescheitert (#1001): der Bereich zeigt seinen letzten Stand - ausdrücklich so gekennzeichnet. */}
            {failed[section] ? <PartialLoadNotice problem={failed[section]} onRetry={() => { void loadLive(); }} testID="info-center-partial-load" /> : null}
            {section === "sponsors" ? <Sponsors items={sponsors} /> : null}
            {section === "partners" ? <Partners items={partners} onOpenSeason={(target) => navigation.navigate("ReferenceSeason", target)} /> : null}
            {section === "events" ? <Events items={events} onOpen={(event) => navigation.navigate("EventDetail", { id: event.slug || event.id })} /> : null}
            {section === "benefits" ? <Benefits isMember={Boolean(user?.is_club_member)} membership={user?.membership || null} items={benefits} /> : null}
            {section === "references" ? (
              <ClubSuccess items={references} summary={referenceSummary} showcase={showcase} onOpenSeason={(target) => navigation.navigate("ReferenceSeason", target)} />
            ) : null}
            {section === "profiles" ? <Profiles items={profiles} onOpen={(profile) => profile.username ? navigation.navigate("PublicProfile", { username: profile.username }) : undefined} /> : null}
          </>
        )}
      </ScrollView>
    </Screen>
  );
}

/** Hat der Bereich schon einen Stand? Dann bleibt er stehen, auch wenn das Nachladen scheiterte. */
function sectionHasData(section: SectionKey, data: Record<string, unknown[]>): boolean {
  return Array.isArray(data[section]) && data[section].length > 0;
}

// Nur ein eigenes Banner zählt: dieselbe Adresse wie das Logo wäre dasselbe Bild (TAB-548).
const ownBanner = (sponsor: { banner_url?: string | null; logo_url?: string | null }) =>
  sponsor.banner_url && sponsor.banner_url !== sponsor.logo_url ? sponsor.banner_url : null;

// Stufen wie auf der Webseite: Hauptsponsor volle Breite, Bronze zu viert, Logos
// ohne Boxen auf dem dunklen Grund (#244).
function Sponsors({ items }: { items: any[] }) {
  if (!items.length) return <EmptyState title="Keine Sponsoren" detail="Sobald Sponsoren auf der Website gepflegt sind, erscheinen ihre Logos hier." />;
  return (
    <View style={styles.sponsorGroups}>
      {groupSponsorsByTier(items).map(({ tier, items: rows }) => (
        <View key={tier.key} style={styles.sponsorGroup} testID={`sponsor-tier-${tier.key}`}>
          <Muted style={[styles.sponsorTierLabel, { color: tier.color }]}>{tier.label}</Muted>
          <View style={styles.sponsorGrid}>
            {rows.map((sponsor) => {
              const href = normalizeLink(sponsor.url || sponsor.link);
              return (
                <Pressable
                  key={sponsor.id}
                  onPress={href ? () => openLink(href) : undefined}
                  style={({ pressed }) => [styles.sponsorTile, { flexBasis: `${Math.floor(100 / tier.perRow) - 3}%` }, pressed && styles.pressed]}
                  accessibilityLabel={href ? `${sponsor.name} – Website öffnen` : sponsor.name}
                  accessibilityRole={href ? "link" : "image"}
                >
                  {/* Eine Kachel, ein Bild (TAB-745, wie im Web): mit eigenem Banner nur das Banner, sonst das Logo. */}
                  {ownBanner(sponsor) ? (
                    <View style={[styles.sponsorBanner, { height: tier.bannerHeight }]} testID={`sponsor-banner-${sponsor.id}`}>
                      <MediaImage uri={ownBanner(sponsor)} resizeMode="contain" style={styles.sponsorBannerImage} />
                    </View>
                  ) : (
                    <View style={styles.sponsorLogoBox} testID={`sponsor-logo-${sponsor.id}`}>
                      <MediaImage
                        uri={sponsor.logo_url}
                        resizeMode="contain"
                        style={[styles.sponsorLogo, { height: tier.logoHeight }]}
                        fallback={
                          <Body style={styles.sponsorFallback} numberOfLines={2}>
                            {sponsor.name || "?"}
                          </Body>
                        }
                      />
                    </View>
                  )}
                </Pressable>
              );
            })}
          </View>
        </View>
      ))}
    </View>
  );
}

/** Spuren mit ihren Veranstaltern (#1934) für „Ligen und Serien mit uns“ - ein älterer Server ohne sie zeigt nichts davon. */
function usePartnerLineages(): LineageItem[] {
  const [lineages, setLineages] = useState<LineageItem[]>([]);
  useEffect(() => {
    let alive = true;
    api.get<{ items?: LineageItem[] }>("/reference-series/public/lineages")
      .then(({ data }) => { if (alive) setLineages(Array.isArray(data?.items) ? data.items : []); })
      .catch(() => { if (alive) setLineages([]); });
    return () => { alive = false; };
  }, []);
  return lineages;
}

function Partners({ items, onOpenSeason }: { items: any[]; onOpenSeason: (target: SeasonTarget) => void }) {
  const lineages = usePartnerLineages();
  if (!items.length) return <EmptyState title="Keine Partner" detail="Kooperationen und Community-Partner werden hier gesammelt." />;
  return (
    <>
      {items.map((partner, index) => (
        <LinkedCard key={partner.id || partner.username || index} url={partner.url || partner.link}>
          <Card style={styles.card}>
            <View style={styles.logoRow}>
              <MediaImage
                uri={partner.logo_url || partner.avatar_url}
                resizeMode="contain"
                style={styles.logoBox}
                fallback={<Body style={styles.logoFallback}>{(partner.name || partner.display_name || partner.username || "?").slice(0, 2).toUpperCase()}</Body>}
              />
              <View style={styles.logoTextWrap}>
                <View style={styles.cardTop}>
                  <Heading>{partner.name || partner.display_name || partner.username}</Heading>
                  <Badge label={partner.kind || partner.internal_role || "Partner"} />
                </View>
                <Muted>{partner.description || `${partner.country || "Community"} · ${(partner.favorite_games || []).join(", ") || "THE LION SQUAD - eSPORTS"}`}</Muted>
                {Array.isArray(partner.channels) && partner.channels.length ? (
                  <View style={styles.channelRow}>
                    {(partner.channels as PartnerChannel[]).map((channel, index) => (
                      <Pressable
                        key={`${channel.key}-${index}`}
                        accessibilityRole="link"
                        accessibilityLabel={`${channel.label} von ${partner.name}`}
                        onPress={() => openLink(channel.url)}
                        testID={`partner-channel-${partner.id}-${channel.key}`}
                        style={({ pressed }) => [styles.channelChip, { borderColor: platformColor(channel.key) }, pressed && styles.pressed]}
                      >
                        <PlatformIcon name={channel.key === "website" ? "globe-outline" : platformIcon(channel.key)} color={platformColor(channel.key)} size={14} />
                        <Muted style={styles.channelText}>{channel.label}</Muted>
                      </Pressable>
                    ))}
                  </View>
                ) : null}
                {partner.slug || partner.id ? (
                  <Pressable accessibilityRole="link" onPress={() => openLink(`${WEB_BASE_URL}/partners/${partner.slug || partner.id}`)} testID={`partner-page-${partner.id}`}>
                    <Muted style={styles.link}>Partnerseite öffnen</Muted>
                  </Pressable>
                ) : partner.url || partner.link ? <Muted style={styles.link}>Website öffnen</Muted> : null}
              </View>
            </View>
            {/* Über die ganze Breite der Karte - die Saisons brauchen Platz. */}
            <PartnerSeriesList partner={partner} lineages={lineages} onOpenSeason={onOpenSeason} />
          </Card>
        </LinkedCard>
      ))}
    </>
  );
}

/** „Ligen und Serien mit uns“ (#1934): je Spur, die der Partner veranstaltet, die Saison mit „Läuft gerade“ und unserem
 * Stand - tippen öffnet die Saison in der App. Ohne solche Spuren nichts. */
function PartnerSeriesList({ partner, lineages, onOpenSeason }: { partner: any; lineages: LineageItem[]; onOpenSeason: (target: SeasonTarget) => void }) {
  const series = partnerSeries(partner, lineages);
  if (!series.length) return null;
  return (
    <View style={styles.partnerSeries} testID={`partner-series-${partner.id}`}>
      <Muted style={styles.partnerSeriesHead}>Ligen und Serien mit uns</Muted>
      {series.map((item) => (
        <Pressable
          key={item.key}
          onPress={item.target ? () => onOpenSeason(item.target as SeasonTarget) : undefined}
          disabled={!item.target}
          accessibilityRole="button"
          accessibilityLabel={[item.eyebrow, item.title, item.season, item.running ? "läuft gerade" : "", item.club].filter(Boolean).join(", ")}
          style={({ pressed }) => [styles.partnerSeason, pressed && styles.pressed]}
          testID={`partner-series-${partner.id}-${item.key}`}
        >
          <View style={styles.partnerSeasonText}>
            <Muted style={styles.partnerSeasonEyebrow}>{item.eyebrow}</Muted>
            <View style={styles.partnerSeasonTitleRow}>
              <Body style={styles.partnerSeasonTitle}>{item.title}</Body>
              {item.running ? <Muted style={styles.partnerRunning}>Läuft gerade</Muted> : null}
            </View>
            <Muted style={styles.partnerSeasonMeta}>{[item.season, item.club].filter(Boolean).join(" · ")}</Muted>
          </View>
          <Ionicons name="chevron-forward" size={16} color={colors.cyan} />
        </Pressable>
      ))}
    </View>
  );
}

function Events({ items, onOpen }: { items: any[]; onOpen: (event: any) => void }) {
  if (!items.length) return <EmptyState title="Keine Events" detail="Veröffentlichte Vereins- und Community-Events landen hier." />;
  return (
    <>
      {items.map((event) => (
        <ContentCard
          key={event.id}
          date={event.date || event.start_date}
          description={event.description}
          detail={placeParts(event.location, event.city, event.country).join(", ") || "Ort offen"}
          image={event.banner_url}
          kind="event"
          onPress={() => onOpen(event)}
          phase={event.public_phase}
          status={event.status}
          title={event.title || event.name}
        />
      ))}
    </>
  );
}

function Benefits({ isMember, membership, items }: { isMember: boolean; membership?: Record<string, unknown> | null; items: any[] }) {
  const status = String(membership?.member_status || membership?.status || (isMember ? "active" : "inactive"));
  const type = String(membership?.membership_type || membership?.type || "");
  // "active (ordinary)" stand vorher roh in der Karte (#246).
  const statusLabel = isMember ? formatMembershipStatus(status) : "Gesperrt";
  const typeLabel = formatMembershipType(type);
  return (
    <>
      <Card style={[styles.card, isMember ? styles.memberCard : styles.locked]}>
        <View style={styles.cardTop}>
          <Heading>{isMember ? "Mitgliedschaft aktiv" : "Mitgliedschaft erforderlich"}</Heading>
          <Badge label={statusLabel} />
        </View>
        <Muted>{isMember ? `Die Vorteile sind für dich freigeschaltet${typeLabel ? ` · ${typeLabel}` : ""}.` : "Diese Vorteile gibt es für Vereinsmitglieder."}</Muted>
      </Card>
      {items.map((benefit) => (
        <Card key={benefit.id || benefit.title} style={[styles.card, !isMember && (benefit.memberOnly || benefit.member_only) && styles.locked]}>
          <View style={styles.cardTop}>
            <Heading>{benefit.title}</Heading>
            <Badge label={benefit.category || benefit.kind || "Mitglieder"} />
          </View>
          <Muted>{benefit.description}</Muted>
          <Muted style={isMember ? styles.memberOk : styles.memberLocked}>{isMember ? "Freigeschaltet" : "Gesperrt"}</Muted>
        </Card>
      ))}
      {!items.length ? <EmptyState title="Noch keine Vorteile eingetragen" detail="Sobald der Verein Vorteile eingetragen hat, stehen sie hier." /> : null}
    </>
  );
}

function Profiles({ items, onOpen }: { items: any[]; onOpen: (profile: any) => void }) {
  if (!items.length) return <EmptyState title="Keine Profile" detail="Öffentliche Profile werden hier angezeigt, sobald sie sichtbar freigegeben sind." />;
  return (
    <>
      {items.map((profile) => (
        <Pressable
          key={profile.id}
          onPress={() => onOpen(profile)}
          accessibilityRole="button"
          // Der Rahmen ist nur Schmuck - Level und Rang stehen im Namen des Eintrags, ein Halt je Person (#1457).
          accessibilityLabel={[
            profile.name || profile.display_name || profile.username,
            frameLabel(profile.achievement_level?.level, { rankName: profile.achievement_level?.rank_name, prestige: profile.achievement_level?.prestige }),
            formatRole(profile.user_type || profile.role),
            (profile.games || profile.favorite_games || []).join(", "),
          ].filter(Boolean).join(", ")}
          style={({ pressed }) => [pressed && styles.pressed]}
        >
          <Card style={styles.card}>
            <View style={styles.profileRow}>
            {/* Löwen-Rang (#1457): der Rahmen des Rangs, in Listen ruhig und ohne Schild. */}
            <LoewenRangFrame level={profile.achievement_level?.level} prestige={profile.achievement_level?.prestige} rankName={profile.achievement_level?.rank_name} size="list">
              <MediaImage
                uri={profile.avatar_url}
                style={styles.framedAvatar}
                fallback={<Body style={styles.avatarText}>{(profile.name || profile.display_name || profile.username || "?").slice(0, 1).toUpperCase()}</Body>}
              />
            </LoewenRangFrame>
            <View style={styles.profileText}>
              <Heading>{profile.name || profile.display_name || profile.username}</Heading>
              {/* "community_user" stand vorher roh neben dem Namen (#246). */}
              <Muted>@{profile.username} · {formatRole(profile.user_type || profile.role) || profile.achievement_level?.title || "Community"}</Muted>
            </View>
            <Ionicons name="chevron-forward" color={colors.muted} size={18} />
          </View>
          <View style={styles.wrap}>
            {(profile.games || profile.favorite_games || []).map((game: string) => <Badge key={game} label={game} />)}
          </View>
          {achievementLine(profile) ? <Muted>{achievementLine(profile)}</Muted> : null}
          <Muted style={styles.link}>Profil öffnen</Muted>
          </Card>
        </Pressable>
      ))}
    </>
  );
}

/** "3 Erfolge · 120 Punkte" - bei null Erfolgen nichts, statt "0 Achievements hinterlegt". */
export function achievementLine(profile: { achievements_count?: number | null; achievements?: unknown[] | null; achievement_points?: number | null; points?: number | null }) {
  const count = Number(profile.achievements_count ?? profile.achievements?.length ?? 0);
  if (!count) return "";
  const points = Number(profile.achievement_points ?? profile.points ?? 0);
  return `${count} ${count === 1 ? "Erfolg" : "Erfolge"}${points ? ` · ${points} Punkte` : ""}`;
}

function LinkedCard({ url, children }: { url?: string | null; children: React.ReactNode }) {
  const href = normalizeLink(url);
  if (!href) return <>{children}</>;
  return (
    <Pressable onPress={() => openLink(href)} style={({ pressed }) => [pressed && styles.pressed]}>
      {children}
    </Pressable>
  );
}

function normalizeLink(url?: string | null) {
  const value = String(url || "").trim();
  if (!value) return "";
  return /^https?:\/\//i.test(value) ? value : `https://${value}`;
}

function Badge({ label }: { label: string }) {
  return (
    <View style={styles.badge}>
      <Muted style={styles.badgeText}>{label}</Muted>
    </View>
  );
}

const styles = StyleSheet.create({
  content: {
    gap: 14,
    padding: 18,
    paddingBottom: 30,
  },
  header: {
    gap: 6,
  },
  card: {
    gap: 10,
  },
  // „Ligen und Serien mit uns“ (#1934).
  partnerSeries: { borderTopColor: colors.border, borderTopWidth: 1, gap: 6, paddingTop: 10 },
  partnerSeasonTitleRow: { alignItems: "center", flexDirection: "row", flexWrap: "wrap", gap: 6 },
  partnerSeriesHead: { color: colors.muted, fontSize: typeScale.label, fontWeight: "800", letterSpacing: 1.6, textTransform: "uppercase" },
  partnerSeason: { alignItems: "center", flexDirection: "row", gap: 8, minHeight: 44, paddingVertical: 4 },
  partnerSeasonText: { flex: 1, minWidth: 0 },
  partnerSeasonEyebrow: { color: colors.muted, fontSize: typeScale.label },
  partnerSeasonTitle: { color: colors.white, fontSize: 14, fontWeight: "700" },
  partnerSeasonMeta: { color: colors.muted, fontSize: 12 },
  partnerRunning: { backgroundColor: "rgba(35,170,225,0.14)", borderRadius: 4, color: colors.cyan, fontSize: typeScale.label, fontWeight: "800", overflow: "hidden", paddingHorizontal: 6, paddingVertical: 1, textTransform: "uppercase" },
  channelRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
    marginTop: 8,
  },
  channelChip: {
    alignItems: "center",
    backgroundColor: "rgba(0,0,0,0.25)",
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 5,
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  channelText: {
    fontSize: 12,
  },
  cardTop: {
    alignItems: "flex-start",
    flexDirection: "row",
    gap: 10,
    justifyContent: "space-between",
  },
  badge: {
    backgroundColor: "rgba(35, 170, 225, 0.12)",
    borderColor: "rgba(35, 170, 225, 0.3)",
    borderRadius: radius.lg,
    borderWidth: 1,
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  badgeText: {
    color: colors.cyan,
    fontSize: typeScale.label,
    fontWeight: "900",
  },
  link: {
    color: colors.cyan,
    fontWeight: "800",
  },
  logoRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
  },
  logoBox: {
    borderRadius: radius.lg,
    height: 58,
    width: 76,
  },
  logoFallback: {
    color: colors.cyan,
    fontWeight: "900",
  },
  logoTextWrap: {
    flex: 1,
    gap: 8,
  },
  strong: {
    fontWeight: "900",
  },
  locked: {
    opacity: 0.56,
  },
  memberCard: {
    borderColor: "rgba(0, 255, 136, 0.32)",
  },
  memberOk: {
    color: colors.success,
    fontWeight: "900",
  },
  memberLocked: {
    color: colors.live,
    fontWeight: "900",
  },
  profileRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 12,
  },
  framedAvatar: {
    alignItems: "center",
    backgroundColor: "rgba(255, 255, 255, 0.06)",
    height: "100%",
    justifyContent: "center",
    width: "100%",
  },
  pressed: {
    opacity: 0.72,
  },
  avatarText: {
    fontWeight: "900",
  },
  profileText: {
    flex: 1,
    gap: 2,
  },
  wrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  // Sponsoren-Grid: nur Logos, klickbar
  sponsorGroups: {
    gap: 18,
  },
  sponsorGroup: {
    gap: 8,
  },
  sponsorTierLabel: {
    fontSize: typeScale.label,
    fontWeight: "900",
    letterSpacing: 1,
    textTransform: "uppercase",
  },
  sponsorGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
  },
  sponsorTile: {
    alignItems: "center",
    flexGrow: 1,
    justifyContent: "center",
    paddingVertical: 6,
  },
  sponsorLogo: {
    backgroundColor: "transparent",
    borderWidth: 0,
    width: "100%",
  },
  sponsorBanner: {
    borderRadius: radius.lg,
    overflow: "hidden",
    width: "100%",
  },
  sponsorLogoBox: {
    width: "100%",
  },
  sponsorBannerImage: {
    backgroundColor: "transparent",
    borderWidth: 0,
    height: "100%",
    width: "100%",
  },
  sponsorFallback: {
    color: colors.white,
    fontWeight: "900",
    textAlign: "center",
  },
  eyebrow: {
    color: colors.cyan,
    fontWeight: "900",
    textTransform: "uppercase",
  },
});
