import type React from "react";
import { AchievementShowcaseScreen } from "../screens/main/AchievementShowcaseScreen";
import { AdmissionScreen } from "../screens/main/AdmissionScreen";
import { AdventCalendarScreen } from "../screens/main/AdventCalendarScreen";
import { ClubAboutScreen } from "../screens/main/ClubAboutScreen";
import { YearReviewScreen } from "../screens/main/YearReviewScreen";
import { CommunityScreen } from "../screens/main/CommunityScreen";
import { DashboardScreen } from "../screens/main/DashboardScreen";
import { DirectThreadScreen } from "../screens/main/DirectThreadScreen";
import { EasterHuntScreen } from "../screens/main/EasterHuntScreen";
import { EventDetailScreen } from "../screens/main/EventDetailScreen";
import { EventDutyScreen } from "../screens/main/EventDutyScreen";
import { FaqScreen } from "../screens/main/FaqScreen";
import { FastLapDetailScreen } from "../screens/main/FastLapDetailScreen";
import { GalleryAlbumScreen } from "../screens/main/GalleryAlbumScreen";
import { GalleryScreen } from "../screens/main/GalleryScreen";
import { GalleryViewerScreen } from "../screens/main/GalleryViewerScreen";
import { InfoCenterScreen } from "../screens/main/InfoCenterScreen";
import { MatchDetailScreen } from "../screens/main/MatchDetailScreen";
import { MeinBereichGruppeScreen } from "../screens/main/MeinBereichGruppeScreen";
import { MeinBereichScreen } from "../screens/main/MeinBereichScreen";
import { MemberCardScreen } from "../screens/main/MemberCardScreen";
import { MemberDocumentsScreen } from "../screens/main/MemberDocumentsScreen";
import { MyDocumentsScreen } from "../screens/main/MyDocumentsScreen";
import { MemberHelperShiftsScreen } from "../screens/main/MemberHelperShiftsScreen";
import { MemberMeetingsScreen } from "../screens/main/MemberMeetingsScreen";
import { MyInvoicesScreen } from "../screens/main/MyInvoicesScreen";
import { MyMembershipScreen } from "../screens/main/MyMembershipScreen";
import { MyPrizesScreen } from "../screens/main/MyPrizesScreen";
import { MyLeaguesScreen } from "../screens/main/MyLeaguesScreen";
import { MyRequestsScreen } from "../screens/main/MyRequestsScreen";
import { NewsDetailScreen } from "../screens/main/NewsDetailScreen";
import { NewsScreen } from "../screens/main/NewsScreen";
import { NotificationsScreen } from "../screens/main/NotificationsScreen";
import { ProfileEditScreen } from "../screens/main/ProfileEditScreen";
import { ProfileScreen } from "../screens/main/ProfileScreen";
import { PublicProfileScreen } from "../screens/main/PublicProfileScreen";
import { ReferenceRoundScreen } from "../screens/main/ReferenceRoundScreen";
import { LeagueOverallScreen } from "../screens/main/LeagueOverallScreen";
import { LeagueApplyScreen } from "../screens/main/LeagueApplyScreen";
import { ReferenceSeasonScreen } from "../screens/main/ReferenceSeasonScreen";
import { SearchScreen } from "../screens/main/SearchScreen";
import { SeasonPassScreen } from "../screens/main/SeasonPassScreen";
import { CalendarSubscriptionScreen } from "../screens/main/CalendarSubscriptionScreen";
import { TeamChatScreen } from "../screens/main/TeamChatScreen";
import { TeamDetailScreen } from "../screens/main/TeamDetailScreen";
import { TournamentChatScreen } from "../screens/main/TournamentChatScreen";
import { TournamentDetailScreen } from "../screens/main/TournamentDetailScreen";
import { TournamentLeadScreen } from "../screens/main/TournamentLeadScreen";
import { StationCheckinScreen } from "../screens/main/StationCheckinScreen";
import { TournamentsScreen } from "../screens/main/TournamentsScreen";
import { VereinScreen } from "../screens/main/VereinScreen";
import type { DetailScreenName, TabRootParamList } from "./types";

// Welche Datei hinter welchem Screen steht (#1143, #1144) - an einer Stelle, damit der Navigator und die Tests dieselbe
// Liste sehen. Die Übersicht jedes Tabs und die Detail-Screens, die in jedem Tab-Stapel liegen.

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Screen = React.ComponentType<any>;

export const TAB_ROOT_SCREENS: Record<keyof TabRootParamList, Screen> = {
  Dashboard: DashboardScreen,
  TournamentList: TournamentsScreen,
  CommunityHub: CommunityScreen,
  VereinHub: VereinScreen,
  MeinBereich: MeinBereichScreen,
};

export const DETAIL_SCREENS: Record<DetailScreenName, Screen> = {
  TournamentDetail: TournamentDetailScreen,
  EventDetail: EventDetailScreen,
  EventDuty: EventDutyScreen,
  FastLapDetail: FastLapDetailScreen,
  MatchDetail: MatchDetailScreen,
  TournamentLead: TournamentLeadScreen,
  StationCheckin: StationCheckinScreen,
  TournamentChat: TournamentChatScreen,
  TeamDetail: TeamDetailScreen,
  TeamChat: TeamChatScreen,
  PublicProfile: PublicProfileScreen,
  DirectThread: DirectThreadScreen,
  NewsList: NewsScreen,
  NewsDetail: NewsDetailScreen,
  Gallery: GalleryScreen,
  GalleryAlbum: GalleryAlbumScreen,
  GalleryViewer: GalleryViewerScreen,
  Notifications: NotificationsScreen,
  Search: SearchScreen,
  SeasonPass: SeasonPassScreen,
  AchievementShowcase: AchievementShowcaseScreen,
  AdventCalendar: AdventCalendarScreen,
  EasterHunt: EasterHuntScreen,
  MyInvoices: MyInvoicesScreen,
  MyPrizes: MyPrizesScreen,
  MyLeagues: MyLeaguesScreen,
  MyRequests: MyRequestsScreen,
  MyMembership: MyMembershipScreen,
  MemberDocuments: MemberDocumentsScreen,
  MyDocuments: MyDocumentsScreen,
  MemberMeetings: MemberMeetingsScreen,
  MemberHelperShifts: MemberHelperShiftsScreen,
  MemberCard: MemberCardScreen,
  Admission: AdmissionScreen,
  InfoCenter: InfoCenterScreen,
  ReferenceSeason: ReferenceSeasonScreen,
  ReferenceRound: ReferenceRoundScreen,
  LeagueOverall: LeagueOverallScreen,
  LeagueApply: LeagueApplyScreen,
  ClubAbout: ClubAboutScreen,
  YearReview: YearReviewScreen,
  OwnProfile: ProfileScreen,
  MeinBereichGruppe: MeinBereichGruppeScreen,
  ProfileEdit: ProfileEditScreen,
  CalendarSubscription: CalendarSubscriptionScreen,
  Faq: FaqScreen,
};
