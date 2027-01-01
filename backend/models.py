"""Pydantic v2 models for THE LION SQUAD - eSPORTS."""
from pydantic import BaseModel, Field, EmailStr, ConfigDict, PrivateAttr, field_validator, model_serializer, model_validator
from pydantic import AfterValidator
from typing import Annotated, Optional, List, Literal, Any, Dict
from datetime import datetime, timezone
import re
import unicodedata
import uuid

from match_rules import RESULT_MAX_SCORE, RESULT_MAX_TIME_MS
from services.date_text import from_input
# Der Passwortvertrag (#1033) steht in services/password_policy.py.
from services.password_policy import NewPassword
from services.game_plaque import clean_color as _clean_plaque_color
from services.usernames import username_problem
# Zeichen des Zwischenformats der Regelwerk-Bausteine (#2218) fallen aus eingegebenem Text weg (Prüfung Codex zu #2271).
from services.markdown_text import strip_protected
from services.gaming_platforms import (
    MAX_LENGTH as PLATFORM_MAX_LENGTH, MAX_PLATFORMS, clean_platforms, platform_label, platform_list, platform_text,
)


def now_utc():
    return datetime.now(timezone.utc)


def new_id():
    return str(uuid.uuid4())


def _club_moment(value: datetime) -> datetime:
    """Ein Zeitpunkt aus der Anfrage, immer mit Zone in UTC (#1568): ohne Zone gilt die Wiener Uhr - wie im Web
    (``fromViennaInput``) und beim Lesen (``date_text.as_utc``). Mit Zone bleibt der Zeitpunkt, wie er kam. Ein Zeitpunkt
    am Rand des Kalenders (Jahr 1 in Wien) ist ein Eingabefehler - 422 statt 500."""
    try:
        moment = from_input(value)
    except OverflowError:
        moment = None
    if moment is None:
        raise ValueError("Diesen Zeitpunkt gibt es nicht.")
    return moment


# Ein Datum mit Uhrzeit aus einer Anfrage (#1568) - statt ``datetime`` in allen Eingabe-Modellen.
ClubDateTime = Annotated[datetime, AfterValidator(_club_moment)]


# ---------- Users ----------
# Backward compatible Role - keeps old roles as primary key, additional roles via roles[] array
Role = Literal["player", "moderator", "tournament_admin", "club_admin", "superadmin"]
UserType = Literal["guest", "community_user", "club_member"]
VisibilityLevel = Literal["public", "community", "members", "admins", "private"]
DirectMessagePrivacy = Literal["everyone", "friends", "team_members", "club_members", "admins_only", "none"]


# Anzeigename (#2126): gleich in pages/user/profile/form.js. Gespeicherte längere Namen bleiben gültig.
DISPLAY_NAME_MAX = 50
PREFERRED_ROLE_MAX = 40


def _new_username(value: str) -> str:
    """Nur beim Anlegen (#2126) - ältere Konten behalten ihren Namen."""
    value = value.strip()
    problem = username_problem(value)
    if problem:
        raise ValueError(problem)
    return value


class UserRegister(BaseModel):
    username: str
    email: EmailStr
    password: NewPassword
    display_name: Optional[str] = None
    birth_date: Optional[str] = None  # ISO date string
    gender: Optional[Literal["male", "female", "diverse"]] = None
    discord_name: Optional[str] = None
    accept_privacy: bool = Field(..., description="Must be explicitly true")
    accept_terms: bool = Field(..., description="Must be explicitly true")
    newsletter_consent: bool = False  # explicitly opt-in, not auto-checked
    # Wohin es nach der Mail-Bestätigung geht (#1225) - der Server prüft es (services/return_path.py).
    next: Optional[str] = Field(default=None, max_length=2048)
    # Spamschutz (#2067): Formular-Token und unsichtbares Feld der Website, ggf. die Antwort von Turnstile.
    # Die App schickt nichts davon (Übergangsregel in services/spam_guard.py).
    form_token: Optional[str] = Field(default=None, max_length=300)
    hp_fax: Optional[str] = Field(default=None, max_length=300)
    turnstile_token: Optional[str] = Field(default=None, max_length=4096)

    _username_rule = field_validator("username")(_new_username)


class UserLogin(BaseModel):
    email: EmailStr
    password: str
    # „Angemeldet bleiben“ (#348). Standard an, damit App und ältere Clients nichts merken.
    remember: bool = True


class AdminUserCreate(BaseModel):
    username: str
    email: EmailStr
    password: Optional[NewPassword] = None
    display_name: Optional[str] = Field(default=None, max_length=DISPLAY_NAME_MAX)
    gender: Optional[Literal["male", "female", "diverse"]] = None
    role: Role = "player"
    is_active: bool = True
    privacy_public_profile: bool = False
    send_invite: bool = True

    _username_rule = field_validator("username")(_new_username)


class QuietHours(BaseModel):
    """Ruhezeit (#1206): von–bis in Wiener Zeit („HH:MM“), Standard aus. Ein Teil-PATCH schickt nur, was sich ändert - die
    Route führt es mit dem gespeicherten Stand zusammen und prüft dann das Ganze (Lücke zwischen Ende und Beginn)."""
    enabled: Optional[bool] = None
    start: Optional[str] = None
    end: Optional[str] = None

    @field_validator("start", "end")
    @classmethod
    def _clock(cls, value: Optional[str]) -> Optional[str]:
        from services.quiet_hours_rules import parse_time

        if value is None:
            return None
        if parse_time(value) is None:
            raise ValueError("Bitte eine Uhrzeit wie 22:00 angeben.")
        return value.strip()


class UserUpdate(BaseModel):
    """Profile update - all optional, both basic and extended fields."""
    # Basic
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None
    banner_url: Optional[str] = None
    bio: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    nickname: Optional[str] = None
    birth_date: Optional[str] = None
    gender: Optional[Literal["male", "female", "diverse"]] = None
    country: Optional[str] = None
    state: Optional[str] = None
    city: Optional[str] = None
    # Gaming meta
    favorite_games: Optional[List[str]] = None
    # Neue Turniere (#3298): Spiele aus dem Katalog (``db.games``), für die „Anmeldung offen“ kommt - privat, nur für Meldungen.
    followed_game_ids: Optional[List[str]] = Field(default=None, max_length=50)
    main_platform: Optional[str] = None  # PC / PS5 / Xbox / Switch / Mobile
    main_platforms: Optional[List[str]] = None  # multi-select
    preferred_role: Optional[str] = None
    input_device: Optional[str] = None  # legacy single value
    input_devices: Optional[List[str]] = None  # multi-select: keyboard_mouse / controller / wheel / mobile_touch / arcade
    gaming_subscriptions: Optional[List[str]] = None  # nintendo_online, ea_play, ps_plus, xbox_game_pass, ubisoft_plus, ea_pro, gog_galaxy
    website: Optional[str] = None
    game_ids: Optional[Dict[str, Dict[str, str]]] = None  # game_slug -> field_key -> value
    # Public profile features
    show_twitch_embed: Optional[bool] = None  # show live twitch on public profile
    show_steam_status: Optional[bool] = None  # „Gerade in Steam“ im Mitgliederbereich (#584), Opt-in
    discord_game_roles: Optional[bool] = None  # Spiel-Rollen im Discord (#629): aus heißt keine „CoD-Spieler“-Rollen
    seasonal_decorations: Optional[Literal["on", "subtle", "off"]] = None  # Saisonale Deko für mich (#632): an, dezent, aus
    # Zeremonien (E8, #618): Ton an/aus, Lautstärke 0–100, volle Bewegung oder dezent.
    ceremony_sound: Optional[bool] = None
    ceremony_volume: Optional[int] = Field(default=None, ge=0, le=100)
    ceremony_mode: Optional[Literal["full", "subtle"]] = None
    # Erfolgsnamen („Schneekönig“/„Schneekönigin“, services/achievement_names.py): männliche (heutige) oder weibliche Form,
    # ohne eigene Wahl die heutige. Privat - nach außen geht nur der aufgelöste Name.
    achievement_name_form: Optional[Literal["male", "female"]] = None
    # Socials (legacy fields for compatibility)
    discord_name: Optional[str] = None
    discord_id: Optional[str] = None
    switch_code: Optional[str] = None
    steam_id: Optional[str] = None
    epic_id: Optional[str] = None
    psn_id: Optional[str] = None
    xbox_id: Optional[str] = None
    riot_id: Optional[str] = None
    # Konten verknüpfen III (#547)
    faceit_handle: Optional[str] = None
    startgg_handle: Optional[str] = None
    roblox_handle: Optional[str] = None
    osu_handle: Optional[str] = None
    lichess_handle: Optional[str] = None
    github_handle: Optional[str] = None
    kick_handle: Optional[str] = None
    reddit_handle: Optional[str] = None
    spotify_handle: Optional[str] = None
    threads_handle: Optional[str] = None
    facebook_handle: Optional[str] = None
    linkedin_handle: Optional[str] = None
    snapchat_handle: Optional[str] = None
    pinterest_handle: Optional[str] = None
    telegram_handle: Optional[str] = None
    wargaming_handle: Optional[str] = None
    bungie_handle: Optional[str] = None
    mastodon_handle: Optional[str] = None
    bluesky_handle: Optional[str] = None
    # New socials
    twitch_handle: Optional[str] = None
    youtube_handle: Optional[str] = None
    tiktok_handle: Optional[str] = None
    instagram_handle: Optional[str] = None
    x_handle: Optional[str] = None
    nintendo_fc: Optional[str] = None
    ea_id: Optional[str] = None
    battlenet_id: Optional[str] = None
    # Privacy
    privacy_public_profile: Optional[bool] = None
    # Erfolge II (#619): „Erfolge öffentlich“ - Standard an; aus heißt: fremde sehen keine Erfolge.
    privacy_achievements_public: Optional[bool] = None
    # Aufstiegs-Meldung (#2238): „Aufstiege im Discord melden“ - Standard an; aus heißt: der Bot nennt die Person nie.
    privacy_rank_ups_public: Optional[bool] = None
    # Spiel-Ränge (#2243): „Spiel-Ränge im Profil zeigen“ - Standard an; aus heißt: nur die Person selbst sieht sie.
    privacy_game_ranks_public: Optional[bool] = None
    # Saison-Fundstücke (#678): auf dem öffentlichen Profil zeigen - Standard aus; nur Summen, nie „heute“.
    privacy_season_finds_public: Optional[bool] = None
    # Freunde beim Event (#1188): „Freunde sehen, wo ich angemeldet bin“ - Standard an, unter 14 Jahren aus.
    privacy_friends_see_registrations: Optional[bool] = None
    # Vereinsinterne Erfolge (#2516): „Vereinsinterne Erfolge zeigen“ - Standard an; aus heißt: andere Mitglieder sehen
    # bei dieser Person nur Öffentliches. Gäste sehen Internes nie (services/profile_visibility.py).
    privacy_members_see_internal: Optional[bool] = None
    profile_visibility: Optional[Dict[str, VisibilityLevel]] = None  # field_name -> level
    dm_privacy: Optional[DirectMessagePrivacy] = None
    newsletter_consent: Optional[bool] = None
    notification_preferences: Optional[Dict[str, bool]] = None
    quiet_hours: Optional[QuietHours] = None
    # Sammel-Mail (#1662): sofort, täglich oder wöchentlich - ohne Angabe gilt die Vorgabe der Verwaltung.
    mail_digest: Optional[Literal["instant", "daily", "weekly"]] = None


AdminResettableField = Literal["display_name", "bio", "avatar_url", "banner_url"]


class AdminProfileReset(BaseModel):
    """Profil eines anderen Kontos (#2118): die Vereinsverwaltung setzt nur sichtbare Profilangaben zurück (Moderation),
    immer mit Grund. Alles andere - Einwilligungen, Datenschutz, Rollen - ändert nur die Person selbst."""
    model_config = ConfigDict(extra="forbid")
    reset: List[AdminResettableField] = Field(min_length=1, max_length=4)
    reason: str = Field(min_length=5, max_length=500)

    @field_validator("reason")
    @classmethod
    def _reason_text(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 5:
            raise ValueError("Bitte einen Grund angeben (mindestens 5 Zeichen).")
        return value


class UserPublic(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    username: str
    email: Optional[str] = None
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None
    role: Role = "player"
    roles: List[str] = []
    user_type: UserType = "community_user"
    discord_name: Optional[str] = None
    country: Optional[str] = None
    favorite_games: List[str] = []
    privacy_public_profile: bool = True
    is_active: bool = True
    is_banned: bool = False
    created_at: Optional[datetime] = None


# ---------- Membership ----------
MemberStatus = Literal[
    "none", "pending", "active", "inactive", "honorary", "former", "blocked"
]
MembershipType = Literal[
    "ordinary", "supporting", "honorary", "youth", "guest", "former"
]
MemberSincePrecision = Literal["year", "month", "day"]


class MembershipUpdate(BaseModel):
    """Admin sets / updates a user's membership."""
    member_status: Optional[MemberStatus] = None
    membership_type: Optional[MembershipType] = None
    member_number: Optional[str] = None
    member_since: Optional[str] = None  # ISO date
    member_since_precision: Optional[MemberSincePrecision] = None
    internal_role: Optional[str] = None
    notes: Optional[str] = None
    # Entscheidet das Mitglied selbst (#2125, PUT /membership/me/number-visibility); hier wird der Wert ignoriert.
    show_member_number_publicly: Optional[bool] = None
    # „Ohne Mail“ beim Statuswechsel (#2125): etwa um einen Fehlklick zu korrigieren.
    notify: Optional[bool] = None


class MemberBenefitCreate(BaseModel):
    title: str
    description: Optional[str] = None
    category: Optional[str] = None
    image_url: Optional[str] = None
    link_url: Optional[str] = None
    valid_from: Optional[str] = None
    valid_until: Optional[str] = None
    visible_for_membership_types: List[str] = []  # empty = all members
    is_active: bool = True
    order_index: int = 0


class MemberBenefitUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    image_url: Optional[str] = None
    link_url: Optional[str] = None
    valid_from: Optional[str] = None
    valid_until: Optional[str] = None
    visible_for_membership_types: Optional[List[str]] = None
    is_active: Optional[bool] = None
    order_index: Optional[int] = None


class ForgotPasswordBody(BaseModel):
    email: EmailStr
    # Spamschutz (#2067): nur von der Website; die App ruft dieselbe Adresse ohne beides auf.
    form_token: Optional[str] = Field(default=None, max_length=300)
    hp_fax: Optional[str] = Field(default=None, max_length=300)


class ResetPasswordBody(BaseModel):
    token: str
    new_password: NewPassword
    accept_privacy: bool = False
    accept_terms: bool = False


class ChangePasswordBody(BaseModel):
    current_password: str
    new_password: NewPassword


# ---------- Teams ----------
# Länge von Teamname und Kürzel (#2128, TM11). Beim Ändern prüft die Route nur neue Werte (``team_routes._team_label``):
# ein älteres, längeres Kürzel hält das Speichern anderer Felder nicht auf.
TEAM_NAME_MIN_LENGTH, TEAM_NAME_MAX_LENGTH = 2, 60
TEAM_TAG_MIN_LENGTH, TEAM_TAG_MAX_LENGTH = 2, 8


class TeamCreate(BaseModel):
    name: str = Field(min_length=TEAM_NAME_MIN_LENGTH, max_length=TEAM_NAME_MAX_LENGTH)
    tag: str = Field(min_length=TEAM_TAG_MIN_LENGTH, max_length=TEAM_TAG_MAX_LENGTH)
    description: Optional[str] = None
    logo_url: Optional[str] = None
    banner_url: Optional[str] = None
    discord_link: Optional[str] = None

    @field_validator("name", "tag", mode="before")
    @classmethod
    def _no_outer_spaces(cls, value):
        return value.strip() if isinstance(value, str) else value


class TeamUpdate(BaseModel):
    name: Optional[str] = None
    tag: Optional[str] = None
    description: Optional[str] = None
    logo_url: Optional[str] = None
    banner_url: Optional[str] = None
    discord_link: Optional[str] = None
    social_links: Optional[dict] = None
    # Privat (#2128, TM9): nicht in Liste, Suche und Profilen; die Teamseite sehen nur Mitglieder. Ändern darf nur die Teamleitung.
    is_public: Optional[bool] = None
    # Team-Farbe (#1347): eine von acht ruhigen Farben oder „auto“ (Farbe des Spiels) - Unbekanntes wird abgelehnt.
    color: Optional[str] = None

    @field_validator("color", mode="before")
    @classmethod
    def _team_color(cls, value):
        if value is None:
            return None
        from services.team_colors import clean_color
        return clean_color(value)


# ---------- Games ----------
GameKind = Literal["standalone", "series", "edition"]
GAME_MODES_MAX = 20
GAME_DEVICES_MAX = 10
GAME_POINTS_MAX = 64


def _game_key(value) -> str:
    """Kennung aus einem Namen: klein, ohne Umlaute und Sonderzeichen („Grand Prix (4 Rennen)“ → „grand_prix_4_rennen“)."""
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")[:40]


RESULT_RULE_KINDS = ("score", "rounds", "highest")
RESULT_TARGET_MAX = 100_000
MODE_DESCRIPTION_MAX = 500
MODE_FORMAT_MAX = 60
# Felder aus C.1 (#2206): fehlen sie, werden sie nicht geschrieben - alte Spiele bleiben Zeichen für Zeichen gleich.
MODE_RULES_TEXT_MAX = 1000
# Felder aus C.1 (#2206): fehlen sie, werden sie nicht geschrieben - alte Spiele bleiben Zeichen für Zeichen gleich. Dazu das
# Symbol (#2266), freie Einstellungen und der Regeltext je Modus (#2271).
MODE_EXTRA_FIELDS = ("status", "description", "players_per_side", "format", "result_rule", "icon_url", "settings", "rules_text")
# Zeiten der Ergebnisregel in Sekunden (#2271): Zeitlimit je Map bis 600 Minuten, Zeit je Runde bis eine Stunde.
TIME_LIMIT_SECONDS_MAX = 36_000
ROUND_TIME_SECONDS_MAX = 3_600
# Altbestand (vor #2271): Zeitlimit in ganzen Minuten. Beim Lesen in Sekunden umgerechnet, nie mehr geschrieben.
LEGACY_TIME_LIMIT = "time_limit_minutes"


def rule_time_limit_seconds(rule: dict | None) -> int | None:
    """Das Zeitlimit je Map einer gespeicherten Regel in Sekunden - auch aus dem Altbestand in Minuten (#2271)."""
    if not isinstance(rule, dict):
        return None
    seconds = rule.get("time_limit_seconds")
    if isinstance(seconds, (int, float)) and not isinstance(seconds, bool) and seconds > 0:
        return int(seconds)
    minutes = rule.get(LEGACY_TIME_LIMIT)
    if isinstance(minutes, (int, float)) and not isinstance(minutes, bool) and minutes > 0:
        return int(minutes * 60)
    return None


def normalize_rule(rule: dict | None) -> dict | None:
    """Eine gespeicherte Regel im heutigen Vertrag: das Zeitlimit in Sekunden statt in Minuten (Altbestand, #2271)."""
    if not isinstance(rule, dict) or LEGACY_TIME_LIMIT not in rule:
        return rule
    out = {key: value for key, value in rule.items() if key != LEGACY_TIME_LIMIT}
    seconds = rule_time_limit_seconds(rule)
    if seconds:
        out["time_limit_seconds"] = seconds
    return out


class GameModeResultRule(BaseModel):
    """Ergebnisregel eines Modus (#2206, C.1) - nur gespeichert und angezeigt; angewandt wird sie erst mit C.3 (#1617).
    ``score``: Punkte bis zum Ziel, ``rounds``: Runden gewinnen (höchstens ``round_limit``), ``highest``: höherer Endstand
    gewinnt. Keine Werte eines Titels: Ziel und Grenzen trägt die Verwaltung je Spiel ein.

    Zeiten in Sekunden (#2271): ``time_limit_seconds`` je Map, ``round_time_seconds`` je Runde (nur Angabe für Regelwerk und
    Anzeige). Ein Aufruf mit ``time_limit_minutes`` (Altbestand) wird umgerechnet - geschrieben werden nur Sekunden."""
    # Unbekannte Felder werden nicht still verworfen (Prüfung #2206): ``_known`` sagt es auf Deutsch, ``forbid`` sichert ab.
    model_config = ConfigDict(extra="forbid")

    kind: Literal["score", "rounds", "highest"]
    target: Optional[int] = Field(default=None, ge=1, le=RESULT_TARGET_MAX)
    round_limit: Optional[int] = Field(default=None, ge=1, le=999)
    time_limit_seconds: Optional[int] = Field(default=None, ge=1, le=TIME_LIMIT_SECONDS_MAX)
    round_time_seconds: Optional[int] = Field(default=None, ge=1, le=ROUND_TIME_SECONDS_MAX)
    draw_allowed: bool = False
    overtime: bool = False

    @model_validator(mode="before")
    @classmethod
    def _known(cls, value):
        if isinstance(value, dict):
            unknown = sorted(str(key) for key in value if key not in cls.model_fields and key != LEGACY_TIME_LIMIT)
            if unknown:
                names = ", ".join(f"„{key[:40]}“" for key in unknown[:5])
                raise ValueError(f"Ergebnisregel: unbekanntes Feld {names}. Erlaubt sind kind, target, round_limit, "
                                 "time_limit_seconds, round_time_seconds, draw_allowed und overtime.")
            if LEGACY_TIME_LIMIT in value:
                minutes = value.get(LEGACY_TIME_LIMIT)
                value = {key: item for key, item in value.items() if key != LEGACY_TIME_LIMIT}
                if minutes is not None and value.get("time_limit_seconds") is None:
                    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or not 1 <= minutes <= 600:
                        raise ValueError("Ergebnisregel: Zeitlimit von 1 bis 600 Minuten – oder leer lassen.")
                    value["time_limit_seconds"] = int(minutes * 60)
        return value

    @model_validator(mode="after")
    def _fits(self):
        if self.kind in ("score", "rounds") and self.target is None:
            raise ValueError("Ergebnisregel: Bitte das Ziel angeben (Punkte bzw. Rundensiege).")
        if self.kind == "highest" and self.target is not None:
            raise ValueError("Ergebnisregel: „Höherer Endstand“ hat kein Ziel - bitte das Ziel leeren oder eine andere Art wählen.")
        if self.round_limit is not None and self.kind != "rounds":
            raise ValueError("Ergebnisregel: Ein Rundenlimit gibt es nur bei der Art „Runden“.")
        if self.round_limit is not None and self.target is not None and self.round_limit < self.target:
            raise ValueError(f"Ergebnisregel: Das Rundenlimit ({self.round_limit}) ist kleiner als das Ziel ({self.target}).")
        return self

    @model_serializer(mode="wrap")
    def _dump(self, handler):
        return {key: value for key, value in handler(self).items() if value is not None}


MODE_SETTINGS_MAX = 40
SETTING_LABEL_MAX = 60
SETTING_TEXT_MAX = 120
SETTING_GROUP_MAX = 40
SETTING_UNITS = ("seconds", "minutes", "points", "toggle", "text")
SETTING_NUMBER_MAX = 1_000_000


class GameModeSetting(BaseModel):
    """Eine freie Einstellung eines Modus (#2271), etwa eine Lobby-Einstellung: Bezeichnung, Wert, Einheit und Gruppe. Keine Werte
    eines Titels im Code. ``key`` bleibt beim Umbenennen gleich (die Season vergleicht über ihn); fehlt er, kommt er aus dem Namen.

    Wert je Einheit: ``seconds`` ganze Sekunden, ``minutes`` und ``points`` Zahl, ``toggle`` an/aus, ``text`` oder ohne Einheit
    Text."""
    model_config = ConfigDict(extra="forbid")

    key: Optional[str] = Field(default=None, max_length=40)
    label: str = Field(min_length=1, max_length=SETTING_LABEL_MAX)
    value: Any = None
    unit: Optional[Literal["seconds", "minutes", "points", "toggle", "text"]] = None
    group: Optional[str] = Field(default=None, max_length=SETTING_GROUP_MAX)

    @field_validator("label", mode="before")
    @classmethod
    def _label(cls, value):
        return " ".join(strip_protected(value).split())

    @field_validator("group", mode="before")
    @classmethod
    def _group(cls, value):
        return (" ".join(strip_protected(value).split()) or None) if value is not None else None

    @model_validator(mode="after")
    def _fits(self):
        name = self.label
        value = self.value
        if self.unit == "toggle":
            if not isinstance(value, bool):
                raise ValueError(f"Einstellung „{name}“: bitte an oder aus wählen.")
        elif self.unit in ("seconds", "minutes", "points"):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"Einstellung „{name}“: bitte eine Zahl angeben.")
            if not -SETTING_NUMBER_MAX <= value <= SETTING_NUMBER_MAX:
                raise ValueError(f"Einstellung „{name}“: Zahl zu groß.")
            if self.unit == "seconds":
                if not float(value).is_integer() or value < 0:
                    raise ValueError(f"Einstellung „{name}“: Sekunden als ganze Zahl ab 0 (z. B. 1:30 = 90).")
                self.value = int(value)
            elif float(value).is_integer():
                self.value = int(value)
        else:
            if isinstance(value, bool) or value is None or isinstance(value, (dict, list)):
                raise ValueError(f"Einstellung „{name}“: bitte einen Wert angeben.")
            text = " ".join(strip_protected(value).split())
            if not text:
                raise ValueError(f"Einstellung „{name}“: bitte einen Wert angeben.")
            if len(text) > SETTING_TEXT_MAX:
                raise ValueError(f"Einstellung „{name}“: Wert höchstens {SETTING_TEXT_MAX} Zeichen.")
            self.value = text
        given = _game_key(self.key)
        self.key = given or _game_key(name) or "einstellung"
        return self

    @model_serializer(mode="wrap")
    def _dump(self, handler):
        return {key: value for key, value in handler(self).items() if key in ("key", "label", "value") or value is not None}


def clean_mode_settings(value):
    """Die Einstellungen eines Modus: höchstens ``MODE_SETTINGS_MAX``, jeder Schlüssel einmal - ein neuer, gleich lautender Name
    bekommt eine Nummer dazu. Leer heißt: nicht schreiben."""
    if value is None:
        return None
    if len(value) > MODE_SETTINGS_MAX:
        raise ValueError(f"Höchstens {MODE_SETTINGS_MAX} Einstellungen je Modus.")
    seen: set[str] = set()
    for setting in value:
        key, number = setting.key, 2
        while key in seen:
            key = f"{setting.key[:36]}_{number}"
            number += 1
        setting.key = key
        seen.add(key)
    return value or None


class GameMatchMode(BaseModel):
    """Ein Spielmodus mit Dauer (#1554): „Grand Prix 4 Rennen“ 12 Min. je Spiel, oder 4 Min. je Einzelspiel (``per_game``),
    dann zählt Best-of als Erwartungswert (siehe ``services/match_duration.py``). Die Minuten sind freiwillig (#1616):
    ein Modus nur für Maps hat keine Dauer, dann plant das Turnier mit der nächsten Ebene. Die Kennung ``mode`` bleibt
    beim Umbenennen gleich - Maps und Map-Pools zeigen auf sie.

    C.1 (#2206): Zustand, Beschreibung, Spielerzahl je Seite, Format und Ergebnisregel, alle freiwillig (docs/LIGA.md).
    ``status`` fehlt = aktiv; „aktiv“ wird nicht geschrieben."""
    mode: Optional[str] = None
    label: str = Field(min_length=1, max_length=60)
    minutes: Optional[int] = Field(default=None, ge=1, le=600)
    per_game: bool = False
    status: Optional[Literal["active", "inactive", "archived"]] = None
    description: Optional[str] = Field(default=None, max_length=MODE_DESCRIPTION_MAX)
    players_per_side: Optional[int] = Field(default=None, ge=1, le=64)
    format: Optional[str] = Field(default=None, max_length=MODE_FORMAT_MAX)
    result_rule: Optional[GameModeResultRule] = None
    # Quadratisches Symbol (#2266): nur eigener Upload, geprüft in ``services/mode_icons.py``. Fehlt = Platzhalter.
    icon_url: Optional[str] = Field(default=None, max_length=300)
    # Freie Einstellungen und kurzer Regeltext (#2271) - die Season übernimmt beides als Kopie (C.3).
    settings: Optional[List[GameModeSetting]] = None
    rules_text: Optional[str] = Field(default=None, max_length=MODE_RULES_TEXT_MAX)
    # Kam die Kennung mit der Anfrage? Ohne sie sucht ``update_game`` einen bestehenden Modus gleichen Namens (#2206).
    _key_given: bool = PrivateAttr(default=False)

    @field_validator("label", mode="before")
    @classmethod
    def _label(cls, value):
        return str(value or "").strip()

    @field_validator("icon_url", mode="before")
    @classmethod
    def _icon(cls, value):
        return (str(value).strip() or None) if value is not None else None

    @field_validator("rules_text", mode="before")
    @classmethod
    def _rules_text(cls, value):
        return (strip_protected(value).strip() or None) if value is not None else None

    @field_validator("settings", mode="after")
    @classmethod
    def _settings(cls, value):
        return clean_mode_settings(value)

    @field_validator("description", mode="before")
    @classmethod
    def _description(cls, value):
        return (str(value).strip() or None) if value is not None else None

    @field_validator("format", mode="before")
    @classmethod
    def _format(cls, value):
        return (" ".join(str(value).split()) or None) if value is not None else None

    @field_validator("status", mode="after")
    @classmethod
    def _status(cls, value):
        return None if value == "active" else value

    @model_validator(mode="after")
    def _key(self):
        given = _game_key(self.mode)
        self._key_given = bool(given)
        self.mode = given or _game_key(self.label)
        if not self.mode:
            raise ValueError("Der Modus braucht einen Namen aus Buchstaben oder Ziffern.")
        return self

    @model_serializer(mode="wrap")
    def _dump(self, handler):
        data = handler(self)
        return {key: value for key, value in data.items() if key not in MODE_EXTRA_FIELDS or value is not None}


def _clean_game_modes(value):
    if value is None:
        return value
    if len(value) > GAME_MODES_MAX:
        raise ValueError(f"Höchstens {GAME_MODES_MAX} Modi je Spiel.")
    keys = [mode.mode for mode in value]
    if len(keys) != len(set(keys)):
        raise ValueError("Jeder Modus braucht einen eigenen Namen.")
    return value


def _clean_station_devices(value):
    """Geräte wie bei den Stationen (``stations.device_type``): klein, ohne Leerzeichen, jedes nur einmal."""
    if value is None:
        return value
    cleaned: list[str] = []
    for raw in value:
        key = str(raw or "").strip().lower()
        if not key:
            continue
        if not re.fullmatch(r"[a-z0-9_]{1,32}", key):
            raise ValueError(f"Gerät „{raw}“: nur Kleinbuchstaben, Ziffern und _ (z. B. switch, switch2, pc, ps5, xbox).")
        if key not in cleaned:
            cleaned.append(key)
    if len(cleaned) > GAME_DEVICES_MAX:
        raise ValueError(f"Höchstens {GAME_DEVICES_MAX} Geräte je Spiel.")
    return cleaned


def _clean_points_table(value):
    if value is None:
        return value
    if len(value) > GAME_POINTS_MAX:
        raise ValueError(f"Höchstens {GAME_POINTS_MAX} Plätze in der Punktetabelle.")
    if any(points < 0 or points > 1000 for points in value):
        raise ValueError("Punkte je Platz: 0 bis 1000.")
    return value


class GameMatchData(BaseModel):
    """Spiel-Daten für Turniere (#1554) - alles freiwillig, alte Spiele ohne diese Felder bleiben gültig."""
    # Dauer je Modus; das Turnier wählt einen (``game_mode``), sonst gilt der erste.
    match_modes: Optional[List[GameMatchMode]] = None
    # Spieler je Lauf (Rennen, Lobby) vor Ort und online - füllt die Laufgröße im Turnierformular vor.
    players_per_run_local: Optional[int] = Field(default=None, ge=1, le=64)
    players_per_run_online: Optional[int] = Field(default=None, ge=1, le=64)
    # Geräte für Stationen, passend zu ``stations.device_type`` - der Planer nimmt nur passende Stationen.
    station_devices: Optional[List[str]] = None
    # Aufbau-/Wechselzeit je Spiel an einer Station in Minuten - kommt zur Dauer aus dem Modus dazu.
    setup_minutes: Optional[int] = Field(default=None, ge=0, le=120)
    # Punkte je Platz, z. B. 15-12-10-9-… oder 4-3-2-1.
    points_table: Optional[List[int]] = None
    # Best-of-Vorgabe - füllt das Turnierformular vor.
    default_best_of: Optional[int] = Field(default=None, ge=1, le=15)

    @field_validator("match_modes")
    @classmethod
    def _modes(cls, value):
        return _clean_game_modes(value)

    @field_validator("station_devices")
    @classmethod
    def _devices(cls, value):
        return _clean_station_devices(value)

    @field_validator("points_table")
    @classmethod
    def _points(cls, value):
        return _clean_points_table(value)


class GameCreate(GameMatchData):
    name: str
    slug: Optional[str] = None
    kind: GameKind = "standalone"
    parent_game_id: Optional[str] = None
    identity_source_game_id: Optional[str] = None
    inherit_player_ids: bool = True
    short_name: Optional[str] = None
    logo_url: Optional[str] = None
    cover_url: Optional[str] = None
    # Altfelder (#2111 W1, #2129 SP5): wirken nirgends und stehen nicht mehr in der Verwaltung - sie bleiben nur, damit
    # ältere Aufrufe und gespeicherte Spiele unverändert durchgehen.
    platforms: List[str] = []
    genre: Optional[str] = None
    supports_solo: bool = True
    supports_teams: bool = True
    supports_ffa: bool = False
    supports_time_trial: bool = False
    supports_grand_prix: bool = False
    default_team_size: int = 1
    default_format: str = "single_elim"
    player_id_fields: List[dict] = []
    # Discord-Server dieses Spiels (#626) - leer: der des Hauptspiels, sonst der Hauptserver.
    discord_guild_id: Optional[str] = None
    # Spiel-Rolle im Discord (#629) - leer: „<Kurzname>-Spieler“.
    discord_role_name: Optional[str] = Field(default=None, max_length=100)
    # Farbe der Spiel-Plakette (#1317) als #RRGGBB - leer: eine Ersatzfarbe aus der Spiel-ID (services/game_plaque.py).
    plaque_color: Optional[str] = None
    # Server-Emoji des Spiels für {spiel_emoji} (#2239) - leer: „game_<kurzname>“.
    discord_emoji_name: Optional[str] = Field(default=None, pattern=r"^([A-Za-z0-9_]{2,32})?$")

    @field_validator("plaque_color")
    @classmethod
    def _plaque_color(cls, value):
        return _clean_plaque_color(value)


class GameUpdate(GameMatchData):
    # Archiviert (#2129, SP1): beim Anlegen nicht mehr zur Wahl, alles Bestehende zeigt das Spiel weiter.
    status: Optional[Literal["active", "archived"]] = None
    name: Optional[str] = None
    slug: Optional[str] = None
    kind: Optional[GameKind] = None
    parent_game_id: Optional[str] = None
    identity_source_game_id: Optional[str] = None
    inherit_player_ids: Optional[bool] = None
    short_name: Optional[str] = None
    logo_url: Optional[str] = None
    cover_url: Optional[str] = None
    platforms: Optional[List[str]] = None
    genre: Optional[str] = None
    supports_solo: Optional[bool] = None
    supports_teams: Optional[bool] = None
    supports_ffa: Optional[bool] = None
    supports_time_trial: Optional[bool] = None
    supports_grand_prix: Optional[bool] = None
    default_team_size: Optional[int] = None
    default_format: Optional[str] = None
    player_id_fields: Optional[List[dict]] = None
    # Schlüssel, unter denen schon Spieler-IDs stehen und die trotzdem wegfallen dürfen (#2249) - nur eine Bestätigung, wird nie
    # gespeichert.
    confirm_removed_keys: Optional[List[str]] = None
    discord_guild_id: Optional[str] = None
    discord_role_name: Optional[str] = Field(default=None, max_length=100)
    plaque_color: Optional[str] = None
    discord_emoji_name: Optional[str] = Field(default=None, pattern=r"^([A-Za-z0-9_]{2,32})?$")

    @field_validator("plaque_color")
    @classmethod
    def _plaque_color(cls, value):
        return _clean_plaque_color(value)


# ---------- Events ----------
EventType = Literal[
    "club_evening", "lan_party", "public_event", "community_evening",
    "grill_evening", "mario_kart_event", "f1_event", "expo", "online_event",
    "internal", "sponsor_action", "tournament_finals", "general",
]
EventStatus = Literal[
    "draft", "scheduled", "registration_open", "registration_closed",
    "checkin_open", "live", "paused", "completed", "results_published",
    "archived", "cancelled",
]
EventVisibility = Literal["public", "community", "members", "internal"]


class BillingPosition(BaseModel):
    """Eine Kostenposition (#315): typisiert, kein Freitext-Geld. Beträge kommen als Zahl oder Cent."""
    key: Optional[str] = Field(default=None, max_length=40)
    label: str = Field(..., max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    amount: Optional[str | float | int] = None
    amount_cents: Optional[int] = Field(default=None, ge=0)
    currency: str = "EUR"
    basis: Literal["per_registration", "per_person", "per_team"] = "per_person"
    tax_profile: Literal["none", "standard", "reduced"] = "none"
    optional: bool = False
    dolibarr_product_id: Optional[int] = Field(default=None, ge=1)


class BillingConfig(BaseModel):
    """Abrechnung eines Angebots. Standard: aus - bestehende Angebote bleiben kostenlos."""
    enabled: bool = False
    positions: List[BillingPosition] = []
    invoice_timing: Literal["on_confirm", "manual"] = "on_confirm"
    # Turniere (#319): zählen Ersatzspieler bei „je Person“? Ist das Startgeld im Eventbeitrag enthalten?
    count_substitutes: bool = False
    included_in_event: bool = False
    # Turniere (#2869): Zahlweise - „invoice“ (Rechnung vorab), „onsite“ (bar oder Karte beim Check-in) oder „choice“.
    payment_mode: Optional[str] = Field(default=None, max_length=20)


class EventSitePlan(BaseModel):
    """Ein Plan eines Standorts (#2636, Plan A/B/C): Ort, Adresse und Hinweis, optional eigene Zeiten. Der Zustand
    (abgesagt, festgelegt) kommt nie über die Maske - geprüft in services/event_sites."""
    key: Optional[str] = Field(default=None, max_length=40)
    name: Optional[str] = Field(default=None, max_length=120)
    address: Optional[str] = Field(default=None, max_length=120)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    city: Optional[str] = Field(default=None, max_length=120)
    country: Optional[str] = Field(default=None, max_length=120)
    note: Optional[str] = Field(default=None, max_length=300)
    start_date: Optional[ClubDateTime] = None
    end_date: Optional[ClubDateTime] = None
    door_time: Optional[ClubDateTime] = None


class EventLocation(BaseModel):
    """Ein Standort eines Events (#203): Name optional, Adresse, eigene Zeiten, Platzzahl als Hinweis. Fix oder mit
    Plänen A, B, C (#2636)."""
    key: Optional[str] = Field(default=None, max_length=40)
    name: Optional[str] = Field(default=None, max_length=120)
    address: Optional[str] = Field(default=None, max_length=120)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    city: Optional[str] = Field(default=None, max_length=120)
    country: Optional[str] = Field(default=None, max_length=120)
    start_date: Optional[ClubDateTime] = None
    end_date: Optional[ClubDateTime] = None
    door_time: Optional[ClubDateTime] = None
    max_participants: Optional[int] = Field(default=None, ge=0)
    note: Optional[str] = Field(default=None, max_length=500)
    # Pläne A/B/C (#2636); leer = fixer Standort. Zwei bis fünf - die Grenze prüft services/event_sites mit eigenem Satz.
    plans: Optional[List[EventSitePlan]] = Field(default=None, max_length=20)


class EventPlacePlan(BaseModel):
    """Ein Ort-Plan (#2613, Plan A/B/C): eine Alternative für den Ort - geprüft in services/event_place_plans."""
    key: Optional[str] = Field(default=None, max_length=40)
    name: Optional[str] = Field(default=None, max_length=120)
    address: Optional[str] = Field(default=None, max_length=120)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    city: Optional[str] = Field(default=None, max_length=120)
    country: Optional[str] = Field(default=None, max_length=120)
    note: Optional[str] = Field(default=None, max_length=300)


class EventDay(BaseModel):
    """Ein Tag eines mehrtägigen Events (#884): Datum und Uhrzeiten in Wiener Zeit; geprüft in services/event_days."""
    date: str = Field(max_length=10)
    start: str = Field(max_length=5)
    end: str = Field(max_length=5)
    door: Optional[str] = Field(default=None, max_length=5)
    title: Optional[str] = Field(default=None, max_length=60)
    location_key: Optional[str] = Field(default=None, max_length=40)


class EventHighlight(BaseModel):
    """Eine Highlight-Kachel (#1346): Symbol aus der festen Liste und ein kurzer Text; geprüft in services/event_facts."""
    icon: str = Field(max_length=20)
    text: str = Field(default="", max_length=120)


class EventExternalEntry(BaseModel):
    """Eintritt bei einem anderen Veranstalter (#1689): frei, kostenpflichtig oder noch nicht bekannt, dazu Preis als
    kurzer Text, Ticket-Link (nur https) und ein Hinweis. Geprüft in services/event_entry."""
    model_config = ConfigDict(extra="forbid")
    mode: Literal["free", "paid", "unknown"] = "unknown"
    price: Optional[str] = Field(default=None, max_length=200)
    ticket_url: Optional[str] = Field(default=None, max_length=1000)
    note: Optional[str] = Field(default=None, max_length=300)


class EventMinimum(BaseModel):
    """Mindestanzahl bis zu einer Frist (#2614): findet nur statt, wenn bis ``deadline`` mindestens ``count`` dabei sind.
    Geprüft in services/event_minimum; nie automatisch abgesagt."""
    model_config = ConfigDict(extra="forbid")
    count: int = Field(ge=1, le=10000)
    deadline: ClubDateTime
    # Begleitpersonen zählen mit (Vorgabe) - sonst nur die Anmeldungen selbst.
    count_companions: bool = True
    # Die Event-Seite zeigt „Findet ab 8 Anmeldungen statt – noch 3 bis …“ (Vorgabe); aus: nur die Verwaltung sieht den Stand.
    public: bool = True


class EventPackingGame(BaseModel):
    """Packliste für ein Spiel (#1676): was mitkommt, wer bei einem Turnier dieses Spiels am Event angemeldet ist."""
    model_config = ConfigDict(extra="forbid")
    game_id: str = Field(max_length=64)
    items: List[str] = Field(default_factory=list, max_length=20)


class EventDayBefore(BaseModel):
    """Erinnerung am Tag vorher (#1676): an oder aus, ein kurzer Gruß, Anfahrt und Parken, Packliste je Spiel.
    Geprüft in services/event_day_before."""
    model_config = ConfigDict(extra="forbid")
    enabled: bool = False
    message: Optional[str] = Field(default=None, max_length=1000)
    arrival: Optional[str] = Field(default=None, max_length=1000)
    packing: Optional[List[EventPackingGame]] = Field(default=None, max_length=20)


EventBannerStyle = Literal["auto", "photo", "logo"]


class EventCreate(BaseModel):
    name: str
    slug: Optional[str] = None
    description: Optional[str] = None
    event_type: EventType = "general"
    visibility: EventVisibility = "public"
    status: EventStatus = "draft"
    # „Ohne Discord ankündigen“ (#303)
    discord_skip: bool = False
    # Link-Vorschau beim Teilen (#347): Titel, Datum und Bild zeigen, obwohl nicht öffentlich.
    share_preview: bool = False
    start_date: Optional[ClubDateTime] = None
    end_date: Optional[ClubDateTime] = None
    door_time: Optional[ClubDateTime] = None
    registration_opens_at: Optional[ClubDateTime] = None
    registration_closes_at: Optional[ClubDateTime] = None
    has_registration: bool = False
    registration_url: Optional[str] = None
    allow_companions: bool = False
    max_companions_per_registration: int = Field(0, ge=0, le=20)
    # Anmeldung über Discord (#885): Vorgabe an; ohne Wirkung bei externem Link oder Begleitpersonen.
    discord_registration: bool = True
    location: Optional[str] = None
    address: Optional[str] = None
    postal_code: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    show_map: bool = True
    organizer_name: Optional[str] = None
    organizer_url: Optional[str] = None
    owned_by_club: bool = True
    # Eintritt beim fremden Veranstalter (#1689); nur mit owned_by_club = false sichtbar.
    external_entry: Optional[EventExternalEntry] = None
    show_sponsors: bool = True
    sponsor_ids: List[str] = []
    partner_ids: List[str] = []  # Partner II (#469): Partnervereine beim Event
    is_online: bool = False
    is_hybrid: bool = False
    banner_url: Optional[str] = None
    contact: Optional[str] = None
    # Leer heißt unbegrenzt (#2118); 0 oder weniger schickte jede Anmeldung auf die Warteliste.
    max_participants: Optional[int] = Field(default=None, ge=1)
    show_participants: bool = True
    program: Optional[str] = None  # markdown / freitext mit Tagesablauf
    has_live_stream: bool = False
    stream_platform: Optional[str] = None
    stream_url: Optional[str] = None
    billing: Optional[BillingConfig] = None
    # Mehrere Standorte (#203); leer = ein Standort aus den Feldern oben.
    locations: Optional[List[EventLocation]] = None
    # Plan A/B/C beim Ort (#2613); leer = nur der Ort oben. Der aktive Plan wird umgeschaltet, nicht hier gesetzt.
    place_plans: Optional[List[EventPlacePlan]] = Field(default=None, max_length=20)
    # Mehrere Tage mit eigenen Zeiten (#884); leer = ein Tag aus start_date und end_date.
    days: Optional[List[EventDay]] = None
    # Fakten-Kasten (#1346): „Mitbringen“ (eine Zeile je Punkt) und Highlights als Kacheln über dem Text.
    bring_along: Optional[List[str]] = None
    highlights: Optional[List[EventHighlight]] = None
    # Kopfbild (#1273): Foto füllt das Banner (Fokuspunkt in Prozent), Logo steht klein auf einer Fläche; „auto“ schätzt.
    banner_style: Optional[EventBannerStyle] = None
    banner_focus_x: Optional[int] = Field(default=None, ge=0, le=100)
    banner_focus_y: Optional[int] = Field(default=None, ge=0, le=100)
    # Mindestanzahl bis zu einer Frist (#2614); leer = findet in jedem Fall statt (wie bisher).
    min_registrations: Optional[EventMinimum] = None
    # Gehört zu Event (#2663): die Kennung des Haupt-Events, etwa die interne LAN nach der Messe; leer = eigenständig.
    parent_event_id: Optional[str] = Field(default=None, max_length=64)
    # Erinnerung am Tag vorher (#1676): Packliste je Spiel, Anfahrt und Parken; leer = keine Erinnerung.
    day_before: Optional[EventDayBefore] = None


class EventUpdate(BaseModel):
    name: Optional[str] = None
    slug: Optional[str] = None
    description: Optional[str] = None
    event_type: Optional[EventType] = None
    visibility: Optional[EventVisibility] = None
    discord_skip: Optional[bool] = None
    share_preview: Optional[bool] = None
    start_date: Optional[ClubDateTime] = None
    end_date: Optional[ClubDateTime] = None
    door_time: Optional[ClubDateTime] = None
    registration_opens_at: Optional[ClubDateTime] = None
    registration_closes_at: Optional[ClubDateTime] = None
    has_registration: Optional[bool] = None
    registration_url: Optional[str] = None
    allow_companions: Optional[bool] = None
    discord_registration: Optional[bool] = None
    max_companions_per_registration: Optional[int] = Field(default=None, ge=0, le=20)
    location: Optional[str] = None
    address: Optional[str] = None
    postal_code: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    show_map: Optional[bool] = None
    organizer_name: Optional[str] = None
    organizer_url: Optional[str] = None
    owned_by_club: Optional[bool] = None
    # Eintritt beim fremden Veranstalter (#1689); null leert die Angabe („noch nicht bekannt“).
    external_entry: Optional[EventExternalEntry] = None
    show_sponsors: Optional[bool] = None
    sponsor_ids: Optional[List[str]] = None
    partner_ids: Optional[List[str]] = None
    is_online: Optional[bool] = None
    is_hybrid: Optional[bool] = None
    banner_url: Optional[str] = None
    contact: Optional[str] = None
    max_participants: Optional[int] = Field(default=None, ge=1)  # null leert das Feld: unbegrenzt (#2118)
    show_participants: Optional[bool] = None
    program: Optional[str] = None
    has_live_stream: Optional[bool] = None
    stream_platform: Optional[str] = None
    stream_url: Optional[str] = None
    status: Optional[EventStatus] = None
    billing: Optional[BillingConfig] = None
    locations: Optional[List[EventLocation]] = None
    # Plan A/B/C beim Ort (#2613); leere Liste entfernt die Pläne, der Ort bleibt, wie er gerade ist.
    place_plans: Optional[List[EventPlacePlan]] = Field(default=None, max_length=20)
    # Mehrere Tage mit eigenen Zeiten (#884); leer = ein Tag aus start_date und end_date.
    days: Optional[List[EventDay]] = None
    # Fakten-Kasten (#1346): „Mitbringen“ (eine Zeile je Punkt) und Highlights als Kacheln über dem Text.
    bring_along: Optional[List[str]] = None
    highlights: Optional[List[EventHighlight]] = None
    # Kopfbild (#1273): Foto füllt das Banner (Fokuspunkt in Prozent), Logo steht klein auf einer Fläche; „auto“ schätzt.
    banner_style: Optional[EventBannerStyle] = None
    banner_focus_x: Optional[int] = Field(default=None, ge=0, le=100)
    banner_focus_y: Optional[int] = Field(default=None, ge=0, le=100)
    # Neuer Termin oder Ort (#2118): die Angemeldeten und die Warteliste informieren - wird nicht gespeichert.
    notify_registrants: Optional[bool] = None
    # Mindestanzahl bis zu einer Frist (#2614); null leert sie - dann findet das Event in jedem Fall statt.
    min_registrations: Optional[EventMinimum] = None
    # Grund der Absage (#2614): nur zusammen mit dem Status „Abgesagt“; steht in der Nachricht an alle und auf der Event-Seite.
    # Pflicht, wenn das Event eine Mindestzahl hat.
    cancel_reason: Optional[str] = Field(default=None, max_length=500)
    # Gehört zu Event (#2663): null löst den Bezug - das Event steht wieder für sich.
    parent_event_id: Optional[str] = Field(default=None, max_length=64)
    # Erinnerung am Tag vorher (#1676): null schaltet sie ab und leert die Texte.
    day_before: Optional[EventDayBefore] = None


EventRegistrationStatus =Literal["registered", "waitlist", "checked_in", "cancelled", "no_show"]


class EventCompanionIn(BaseModel):
    """Eine Begleitperson mit Namen (#2615): Name Pflicht, E-Mail freiwillig. ``id`` nennt eine schon eingetragene
    Begleitung (beim Ändern) - ein Konto verknüpft nur die Begleitung selbst über ihren Link."""
    model_config = ConfigDict(extra="forbid")
    id: Optional[str] = Field(default=None, max_length=64)
    name: str = Field(default="", max_length=200)
    email: Optional[str] = Field(default=None, max_length=320)


class EventRegistrationCreate(BaseModel):
    companion_count: int = Field(0, ge=0, le=20)
    note: Optional[str] = Field(default=None, max_length=500)
    # Gewählte optionale Kostenpositionen (#318); Pflichtpositionen zählen immer.
    selected_positions: List[str] = []
    # Begleitpersonen mit Namen (#2615): ohne Liste bleibt es bei der Zahl; mit Liste ist die Zahl ihre Länge.
    companions: Optional[List[EventCompanionIn]] = Field(default=None, max_length=20)
    # „Komme nur zu …“ (#2636): die abgewählten Standorte; leer = überall dabei. Begleitpersonen folgen der Auswahl.
    skipped_locations: Optional[List[str]] = Field(default=None, max_length=12)


class EventPlayAlongCreate(BaseModel):
    """„Spielst du auch mit?“ (#1184): die gewählten Turniere des Events - je Turnier eine normale Anmeldung."""
    tournament_ids: List[str] = Field(default_factory=list, max_length=20)
    accept_rules: bool = False
    accept_privacy: bool = False
    # Startgeld (#319): wie auf der Turnierseite übernimmt die anmeldende Person die Kosten ausdrücklich.
    accept_costs: bool = False


class EventRegistrationSelfUpdate(BaseModel):
    """Die eigene Event-Anmeldung ändern (#2113, L-A3): nur Begleitpersonen und Hinweis - Status und interne Notiz
    bleiben bei der Turnierleitung."""
    model_config = ConfigDict(extra="forbid")
    companion_count: Optional[int] = Field(default=None, ge=0, le=20)
    note: Optional[str] = Field(default=None, max_length=500)
    # Begleitpersonen mit Namen (#2615): die ganze Liste - fehlt eine, ist sie entfernt.
    companions: Optional[List[EventCompanionIn]] = Field(default=None, max_length=20)
    # „Komme nur zu …“ (#2636): die ganze Auswahl der abgewählten Standorte; leere Liste = wieder überall dabei.
    skipped_locations: Optional[List[str]] = Field(default=None, max_length=12)


class EventCompanionLinkCreate(BaseModel):
    """Den persönlichen Link einer Begleitperson erzeugen (#2615) - ein neuer ersetzt den alten. Eine Mail geht nur,
    wenn die anmeldende Person sie hier ausdrücklich auslöst."""
    model_config = ConfigDict(extra="forbid")
    send_mail: bool = False
    # Ist die Begleitung mit einem Konto verknüpft, gilt der neue Link sonst nur mit diesem Konto (Review 3).
    unlink_account: bool = False


class EventRegistrationUpdate(BaseModel):
    status: Optional[EventRegistrationStatus] = None
    companion_count: Optional[int] = Field(default=None, ge=0, le=20)
    note: Optional[str] = Field(default=None, max_length=500)
    internal_note: Optional[str] = Field(default=None, max_length=1000)


# ---------- Tournaments ----------
TournamentFormat = Literal[
    "single_elim", "double_elim", "round_robin", "swiss",
    "groups", "ffa", "battle_royale", "league", "time_trial", "grand_prix",
    "custom_bracket", "ffa_custom_bracket",
]
# Unified status vocabulary across Events / Tournaments / Challenges / Fast-Lap.
# `scheduled` = announced but not open/live yet.
TournamentStatus = Literal[
    "draft", "scheduled", "registration_open", "registration_closed",
    "check_in", "live", "paused", "completed", "results_published",
    "archived", "cancelled",
]
TeamMode = Literal["solo", "team"]
StreamPlatform = Literal["twitch", "youtube", "kick", "custom"]
TournamentEventMode = Literal["local", "online", "hybrid"]
TournamentResultEntryMode = Literal["staff_only", "player_confirmed", "hybrid"]
TournamentScheduleMode = Literal["fixed_by_staff", "player_proposal", "hybrid"]


def _empty_stream_platform_to_none(value):
    if value == "":
        return None
    return value


def _strip_text(value):
    return value.strip() if isinstance(value, str) else value


PLATFORM_TOO_LONG = f"Die Plattform darf höchstens {PLATFORM_MAX_LENGTH} Zeichen haben."


def _tournament_platform(value):
    """Plattform eines Turniers (#1282): bekannte Schreibweisen werden zum Namen aus der Liste, leer wird ``None``."""
    if value is None or not isinstance(value, str):
        return value
    label = platform_label(value)
    if label and len(label) > PLATFORM_MAX_LENGTH:
        raise ValueError(PLATFORM_TOO_LONG)
    return label


def _platform_entries(value):
    """Mehrere Plattformen (Crossplay, #2679): jeder Eintrag wie ``platform``, geordnet wie die Liste, Freitext danach."""
    if value is None:
        return None
    if len(value) > MAX_PLATFORMS:
        raise ValueError(f"Höchstens {MAX_PLATFORMS} Plattformen.")
    for entry in value:
        _tournament_platform(entry)
    return clean_platforms(value)


def _sync_platform_fields(model):
    """``platform`` (Text, für die App) folgt der Liste. Schickt ein Aufrufer nur den Text, folgt die Liste dem Text - so
    bleibt keine alte Liste stehen, die beim Lesen vorginge. Ohne beides bleibt alles unberührt (#2679)."""
    sent = model.model_fields_set
    if "platforms" in sent and model.platforms is not None:
        model.platform = platform_text(model.platforms)
    elif "platform" in sent:
        model.platforms = platform_list(model.platform)
        model.platform = platform_text(model.platforms)
    return model


# Grenzen für Turnierzahlen (#2111, TA3): geprüft wird nur, was eine Anfrage schickt - gespeicherte Turniere laden und
# speichern weiter, auch wenn sie aus der Zeit davor andere Werte haben.
PARTICIPANT_LIMIT = 4096
# Höchstens so viele Gruppen hat ein Turnier: Die Auslosung gibt jeder Gruppe mindestens zwei Teilnehmer (#2216).
GROUP_LIMIT = PARTICIPANT_LIMIT // 2
# So viele Anmeldungen eines Turniers liest eine Seite höchstens (#2216): alle Plätze und noch einmal so viele auf der
# Warteliste, abgelehnt oder ausgetreten.
REGISTRATION_LIMIT = 2 * PARTICIPANT_LIMIT
BEST_OF_LIMIT = 99
SEASON_WEIGHT_LIMIT = 10
MIN_OVER_MAX = "Min. Teilnehmer darf nicht größer als Max. Teilnehmer sein."

# Schweizer System und Tabellen (#1559). Dieselben Werte wie in ``services/graph_swiss.py`` (END_RULES, TIEBREAKERS) und
# ``services/competition_standings.py`` (TOURNAMENT_TABLE_TIEBREAKERS) - ein Test hält sie beisammen.
SwissEndRule = Literal["manual", "rounds", "wins_losses"]
SwissTiebreaker = Literal["median_buchholz", "buchholz", "head_to_head", "wins"]
TableTiebreaker = Literal["head_to_head", "score_diff", "score_for", "wins"]


def _each_once(values):
    """Eine Reihenfolge nennt jedes Kriterium höchstens einmal - das erste Vorkommen zählt."""
    if not isinstance(values, (list, tuple)):
        return values
    seen = []
    for value in values:
        if value not in seen:
            seen.append(value)
    return seen


class SwissSettings(BaseModel):
    """Vorgaben für ein Turnier im Schweizer System (#1559) - alles einstellbar, ohne Feld läuft es wie vorher.

    ``end_rule``: ``manual`` (kein festes Ende), ``rounds`` (nach ``rounds`` Runden ist Schluss, leer = nach der Größe des
    Felds; die besten ``top_n`` kommen weiter) oder ``wins_losses`` (``wins_to_advance`` Siege weiter,
    ``losses_to_exit`` Niederlagen raus). ``auto_next_round``: die nächste Runde entsteht mit dem letzten Ergebnis der
    laufenden. ``tiebreakers``: Reihenfolge bei Punktgleichheit - zuerst zählen immer die Punkte."""
    end_rule: SwissEndRule = "manual"
    rounds: Optional[int] = Field(default=None, ge=1, le=30)
    top_n: Optional[int] = Field(default=None, ge=1, le=PARTICIPANT_LIMIT)
    wins_to_advance: int = Field(default=3, ge=1, le=20)
    losses_to_exit: int = Field(default=3, ge=1, le=20)
    auto_next_round: bool = False
    tiebreakers: List[SwissTiebreaker] = Field(default_factory=lambda: ["buchholz", "wins"], max_length=8)

    _tiebreakers_once = field_validator("tiebreakers", mode="before")(_each_once)


class TournamentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    slug: Optional[str] = None
    description: Optional[str] = None
    game_id: str
    partner_ids: List[str] = []  # Partner II (#469): Partnervereine am Turnier
    # Plattform (#1282): ein Name aus der Liste oder Freitext unter „Andere“ - bekannte Schreibweisen werden zum Namen.
    platform: Optional[str] = None
    # Mehrere Plattformen (Crossplay, #2679): Namen aus der Liste und Freitext - ``platform`` wird daraus gebildet.
    platforms: Optional[List[str]] = None
    event_id: Optional[str] = None
    format: TournamentFormat = "single_elim"
    format_label: Optional[str] = None
    team_mode: TeamMode = "solo"
    team_size: int = 1
    substitutes_allowed: bool = False
    billing: Optional[BillingConfig] = None
    max_participants: int = Field(default=32, ge=1, le=PARTICIPANT_LIMIT)
    min_participants: int = Field(default=2, ge=1, le=PARTICIPANT_LIMIT)
    registration_enabled: bool = True
    block_club_member_registration: bool = False
    # Turnier nur mit Event-Anmeldung (#875): wirkt nur mit `event_id`.
    requires_event_registration: bool = False
    # Anmeldung über Discord (#885): Vorgabe an.
    discord_registration: bool = True
    registration_open_from: Optional[ClubDateTime] = None
    registration_open_until: Optional[ClubDateTime] = None
    check_in_from: Optional[ClubDateTime] = None
    check_in_until: Optional[ClubDateTime] = None
    start_date: Optional[ClubDateTime] = None
    end_date: Optional[ClubDateTime] = None
    is_public: bool = True
    is_invite_only: bool = False
    rules: Optional[str] = None
    prize_pool: Optional[str] = None
    prize_places: Optional[List[dict]] = None  # [{"group":"overall|winner|loser","place":1,"label":"1. Platz","value":"…"}]
    best_of: int = Field(default=1, ge=1, le=BEST_OF_LIMIT)
    bronze_match: bool = False
    # Doppel-K.-o. (#1549): kein Grand Final, eines, oder mit Reset-Spiel (Vorgabe).
    grand_final_mode: Literal["none", "single", "reset"] = "reset"
    # FFA-Läufe zusammenlegen (#1550, Entscheidung E13): Vorschlag für die Turnierleitung (Vorgabe) oder automatisch.
    heat_rebuild_mode: Literal["suggest", "auto"] = "suggest"
    # Schweizer System (#1559): Abschlussregel, nächste Runde automatisch, Reihenfolge bei Punktgleichheit.
    swiss_settings: Optional[SwissSettings] = None
    # Gruppenphase und Jeder gegen jeden (#1559): Reihenfolge bei Punktgleichheit, auch mit direktem Vergleich wie in der
    # Liga. Leer: wie bisher Siege, dann Differenz.
    table_tiebreakers: Optional[List[TableTiebreaker]] = Field(default=None, max_length=8)
    # Leer: die Dauer kommt vom Spiel (Modus, #1554), sonst 30 Minuten - siehe services/match_duration.py.
    match_duration_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    # Puffer je Spiel (#1557): kommt auf die Dauer aus Spiel, Phase oder Turnier - siehe services/match_duration.py.
    match_buffer_minutes: Optional[int] = Field(default=None, ge=0, le=120)
    # Spielmodus des Games (``games.match_modes[].mode``) - leer: der erste Modus.
    game_mode: Optional[str] = Field(default=None, max_length=40)
    stream_link: Optional[str] = None
    twitch_channel: Optional[str] = None
    twitch_enabled: bool = False
    discord_link: Optional[str] = None
    location: Optional[str] = None
    banner_url: Optional[str] = None
    # Auszeichnungen (#230): gestaltete Bilder für Platz 1 bis 3 ({"1": url, ...}); ohne Bild gilt die feste Vorlage.
    award_images: Optional[dict] = None
    seeding_mode: Literal["manual", "random", "ranking"] = "random"
    # Weiterkommen in vier Modi (#1590); der alte Schalter bleibt als Spiegel (services/advancement_draw).
    advancement_mode: Optional[Literal["fixed", "draw_round", "draw_show", "instant"]] = None
    randomize_advancement_rounds: Optional[bool] = None
    # Show-Auslosung: Minuten bis zur Erinnerung an die Turnierleitung; nach noch einmal so vielen lost der Server.
    draw_show_minutes: Optional[int] = Field(default=None, ge=1, le=240)
    # Phase 5: unified stream-per-object
    has_live_stream: bool = False
    stream_platform: Optional[StreamPlatform] = None
    stream_url: Optional[str] = None
    stream_title: Optional[str] = None
    show_chat: bool = False
    event_mode: TournamentEventMode = "online"
    result_entry_mode: Optional[TournamentResultEntryMode] = None
    schedule_mode: Optional[TournamentScheduleMode] = None
    # Spielwochen: ein Spieltag dauert so viele Tage, und wenn sich niemand auf
    # eine Zeit einigt, gilt dieser Wochentag (0 = Montag) zu dieser Uhrzeit.
    matchday_days: int = Field(default=7, ge=1, le=31)
    default_match_weekday: int = Field(default=6, ge=0, le=6)
    default_match_time: str = "20:00"
    # Antwortfrist für Terminvorschläge in Stunden (#1552) - vorher fest 72.
    match_schedule_response_hours: int = Field(default=72, ge=1, le=720)
    # Mindestpause eines Spielers zwischen zwei Spielen, in Minuten - der Planer hält sie ein (#1552).
    match_break_minutes: int = Field(default=5, ge=0, le=240)
    auto_start_enabled: bool = False
    # Selbst-Check-in an der Station per QR (#1654): nur vor Ort, Standard aus (services/station_checkin.py).
    station_self_checkin: bool = False
    # Fristen (#1551), leer = Standard (services/match_deadlines): nicht erschienen vor Ort 10 / online 15 Minuten,
    # Ergebnis gilt online nach 15 Minuten, in der Liga nach 48 Stunden. Je Phase überschreibbar (settings).
    no_show_minutes_on_site: Optional[int] = Field(default=None, ge=1, le=120)
    no_show_minutes_online: Optional[int] = Field(default=None, ge=1, le=240)
    result_confirm_minutes_online: Optional[int] = Field(default=None, ge=1, le=1440)
    result_confirm_hours_league: Optional[int] = Field(default=None, ge=1, le=336)
    # Phase 7
    season_weight: float = Field(default=2.0, ge=0, le=SEASON_WEIGHT_LIMIT)
    visibility: Literal["public", "community", "members", "internal"] = "public"
    site_banner_enabled: bool = False
    # „Ohne Discord“ (#572): keine Meldung, kein Thread, kein Bracket, kein Termin im Discord.
    discord_skip: bool = False
    # Optional initial status — admin can publish straight to 'scheduled'.
    status: Optional[TournamentStatus] = None

    _normalize_stream_platform = field_validator("stream_platform", mode="before")(_empty_stream_platform_to_none)
    _normalize_platform = field_validator("platform", mode="before")(_tournament_platform)
    _normalize_platforms = field_validator("platforms")(_platform_entries)
    _sync_platforms = model_validator(mode="after")(_sync_platform_fields)
    _strip_title = field_validator("title", mode="before")(_strip_text)
    _table_tiebreakers_once = field_validator("table_tiebreakers", mode="before")(_each_once)

    @model_validator(mode="after")
    def _min_not_over_max(self):
        # Nur, wenn das Minimum ausdrücklich mitkommt (#2111, TA3) - die Vorgabe 2 bei einem Turnier für 1 bleibt erlaubt.
        if "min_participants" in self.model_fields_set and self.min_participants > self.max_participants:
            raise ValueError(MIN_OVER_MAX)
        return self


class TournamentUpdate(BaseModel):
    # Liga (docs/LIGA.md): ``league_context`` und die Liga-Vorgaben einer Staffel (``round_robin_legs``,
    # ``matchday_blocked_weeks``, ``matchday_weeks_total``, ``scoring_rules``, ``game_mode_order``,
    # ``lineup_amend_hours``) setzt nur der Liga-Service - wie bei ``TournamentCreate`` bewusst kein Feld hier,
    # unbekannte Felder verwirft Pydantic.
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    slug: Optional[str] = None
    description: Optional[str] = None
    game_id: Optional[str] = None
    partner_ids: Optional[List[str]] = None
    platform: Optional[str] = None
    # Mehrere Plattformen (Crossplay, #2679): Namen aus der Liste und Freitext - ``platform`` wird daraus gebildet.
    platforms: Optional[List[str]] = None
    event_id: Optional[str] = None
    format: Optional[TournamentFormat] = None
    format_label: Optional[str] = None
    status: Optional[TournamentStatus] = None
    team_mode: Optional[TeamMode] = None
    team_size: Optional[int] = None
    substitutes_allowed: Optional[bool] = None
    billing: Optional[BillingConfig] = None
    max_participants: Optional[int] = Field(default=None, ge=1, le=PARTICIPANT_LIMIT)
    min_participants: Optional[int] = Field(default=None, ge=1, le=PARTICIPANT_LIMIT)
    registration_enabled: Optional[bool] = None
    block_club_member_registration: Optional[bool] = None
    requires_event_registration: Optional[bool] = None
    discord_registration: Optional[bool] = None
    is_invite_only: Optional[bool] = None
    registration_open_from: Optional[ClubDateTime] = None
    registration_open_until: Optional[ClubDateTime] = None
    check_in_from: Optional[ClubDateTime] = None
    check_in_until: Optional[ClubDateTime] = None
    start_date: Optional[ClubDateTime] = None
    end_date: Optional[ClubDateTime] = None
    is_public: Optional[bool] = None
    rules: Optional[str] = None
    prize_pool: Optional[str] = None
    prize_places: Optional[List[dict]] = None
    best_of: Optional[int] = Field(default=None, ge=1, le=BEST_OF_LIMIT)
    bronze_match: Optional[bool] = None
    grand_final_mode: Optional[Literal["none", "single", "reset"]] = None
    heat_rebuild_mode: Optional[Literal["suggest", "auto"]] = None
    swiss_settings: Optional[SwissSettings] = None
    table_tiebreakers: Optional[List[TableTiebreaker]] = Field(default=None, max_length=8)
    match_duration_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    match_buffer_minutes: Optional[int] = Field(default=None, ge=0, le=120)
    game_mode: Optional[str] = Field(default=None, max_length=40)
    stream_link: Optional[str] = None
    twitch_channel: Optional[str] = None
    twitch_enabled: Optional[bool] = None
    discord_link: Optional[str] = None
    location: Optional[str] = None
    banner_url: Optional[str] = None
    award_images: Optional[dict] = None
    seeding_mode: Optional[Literal["manual", "random", "ranking"]] = None
    advancement_mode: Optional[Literal["fixed", "draw_round", "draw_show", "instant"]] = None
    randomize_advancement_rounds: Optional[bool] = None
    draw_show_minutes: Optional[int] = Field(default=None, ge=1, le=240)
    has_live_stream: Optional[bool] = None
    stream_platform: Optional[StreamPlatform] = None
    stream_url: Optional[str] = None
    stream_title: Optional[str] = None
    show_chat: Optional[bool] = None
    event_mode: Optional[TournamentEventMode] = None
    result_entry_mode: Optional[TournamentResultEntryMode] = None
    schedule_mode: Optional[TournamentScheduleMode] = None
    matchday_days: Optional[int] = Field(default=None, ge=1, le=31)
    default_match_weekday: Optional[int] = Field(default=None, ge=0, le=6)
    default_match_time: Optional[str] = None
    match_schedule_response_hours: Optional[int] = Field(default=None, ge=1, le=720)
    match_break_minutes: Optional[int] = Field(default=None, ge=0, le=240)
    auto_start_enabled: Optional[bool] = None
    station_self_checkin: Optional[bool] = None
    no_show_minutes_on_site: Optional[int] = Field(default=None, ge=1, le=120)
    no_show_minutes_online: Optional[int] = Field(default=None, ge=1, le=240)
    result_confirm_minutes_online: Optional[int] = Field(default=None, ge=1, le=1440)
    result_confirm_hours_league: Optional[int] = Field(default=None, ge=1, le=336)
    season_weight: Optional[float] = Field(default=None, ge=0, le=SEASON_WEIGHT_LIMIT)
    visibility: Optional[Literal["public", "community", "members", "internal"]] = None
    site_banner_enabled: Optional[bool] = None
    discord_skip: Optional[bool] = None

    _normalize_stream_platform = field_validator("stream_platform", mode="before")(_empty_stream_platform_to_none)
    _normalize_platform = field_validator("platform", mode="before")(_tournament_platform)
    _normalize_platforms = field_validator("platforms")(_platform_entries)
    _sync_platforms = model_validator(mode="after")(_sync_platform_fields)
    _strip_title = field_validator("title", mode="before")(_strip_text)
    _table_tiebreakers_once = field_validator("table_tiebreakers", mode="before")(_each_once)


class RegistrationCreate(BaseModel):
    team_id: Optional[str] = None
    ingame_name: Optional[str] = None
    discord: Optional[str] = None
    platform_id: Optional[str] = None
    player_ids: Optional[Dict[str, str]] = None
    notes: Optional[str] = None
    accept_rules: bool = Field(..., description="Must be explicitly true")
    accept_privacy: bool = Field(..., description="Must be explicitly true")
    # Startgeld (#319): die anmeldende Person übernimmt die Kosten - bei Teams die Teamleitung.
    accept_costs: bool = False
    selected_positions: List[str] = []
    # Zahlweise „wählbar“ (#2869): vor Ort (bar oder Karte beim Check-in) statt Rechnung vorab.
    pay_onsite: Optional[bool] = None


class RegistrationUpdate(BaseModel):
    # ``withdrawn`` (Austritt) und ``disqualified`` (#1553) setzt nur der Umbauplan über
    # ``POST /registrations/{id}/removal`` - die Statusroute lehnt sie mit einem Hinweis ab.
    status: Optional[Literal["pending", "approved", "rejected", "waitlist", "checked_in", "no_show",
                             "withdrawn", "disqualified"]] = None
    # Setzplatz (#2111, TA15): ab 1; null nimmt ihn weg.
    seed: Optional[int] = Field(default=None, ge=1, le=9999)
    ingame_name: Optional[str] = None
    # Grund einer Absage (#1133): steht nur in der Nachricht an die Person, nicht an der Anmeldung.
    status_reason: Optional[str] = Field(default=None, max_length=300)
    # Über die Höchstzahl hinaus bestätigen (#2904), etwa von der Warteliste - nur nach der Rückfrage in der Verwaltung.
    allow_overbooking: bool = False


class RegistrationAdminCreate(BaseModel):
    user_id: Optional[str] = None
    team_id: Optional[str] = None
    display_name: Optional[str] = None
    ingame_name: Optional[str] = None
    discord: Optional[str] = None
    platform_id: Optional[str] = None
    player_ids: Optional[Dict[str, str]] = None
    notes: Optional[str] = None
    status: Literal["pending", "approved", "waitlist", "checked_in"] = "approved"
    seed: Optional[int] = None
    replace_registration_id: Optional[str] = None
    # Über die Höchstzahl hinaus eintragen (#2904) - nur nach der Rückfrage in der Verwaltung.
    allow_overbooking: bool = False
    # Startgeld vor Ort (#2903): Nachzügler mit Konto zahlen beim Check-in - nur bei Zahlweise „vor Ort“ oder „wählbar“.
    collect_fee_onsite: bool = False


TournamentStaffRole = Literal["organizer", "referee", "scorekeeper", "station_manager", "stream_operator"]
TournamentStaffScope = Literal["tournament", "stage", "group", "station", "match"]


class TournamentStaffAssignmentCreate(BaseModel):
    user_id: str
    role: TournamentStaffRole
    scope: TournamentStaffScope = "tournament"
    scope_id: Optional[str] = None
    notes: Optional[str] = None
    is_active: bool = True


class TournamentStaffAssignmentUpdate(BaseModel):
    role: Optional[TournamentStaffRole] = None
    scope: Optional[TournamentStaffScope] = None
    scope_id: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None


# ---------- Tournament v2 groundwork ----------
StageMatchType = Literal["duel", "ffa"]
StageType = Literal[
    "single_elimination", "double_elimination", "custom_bracket",
    "round_robin_groups", "swiss", "league", "simple",
    "ffa_single_elimination", "ffa_custom_bracket", "ffa_league",
]
TournamentStageStatus = Literal["pending", "ready", "running", "completed", "archived"]


class TournamentStageCreate(BaseModel):
    name: str = "Stage 1"
    number: Optional[int] = None
    match_type: StageMatchType = "duel"
    stage_type: StageType = "single_elimination"
    settings: Dict[str, Any] = Field(default_factory=dict)
    status: TournamentStageStatus = "pending"


class TournamentStageUpdate(BaseModel):
    name: Optional[str] = None
    number: Optional[int] = None
    match_type: Optional[StageMatchType] = None
    stage_type: Optional[StageType] = None
    settings: Optional[Dict[str, Any]] = None
    status: Optional[TournamentStageStatus] = None


# ---------- Matches ----------
MatchStatus = Literal[
    "pending", "ready", "scheduled", "in_progress",
    "waiting_result", "disputed", "completed", "forfeit", "cancelled"
]


# Ergebnis-Vertrag (#1035): Werte sind endliche Zahlen ab 0 bis zur Obergrenze (match_rules). Was danach gilt - alle
# Teilnehmer genau einmal, Plätze passend zum Stand, kein Gleichstand im K.-o., Best-of -, prüft
# services/match_v2_results für jeden Weg gleich.
RESULT_MAX_ENTRIES = 256


# Liga (docs/LIGA.md, #1650): höchstens Best of 9 Maps je Spiel, Aufstellungen in Teamgröße.
MATCH_GAMES_MAX = 9
MATCH_LINEUP_MAX = 20
# Teilnehmerliste einmal je Spiel (#2204): nach oben offen, höchstens so groß wie der größte Kader.
MATCH_PARTICIPANTS_MAX = 200


class MatchScoreReport(BaseModel):
    # Klassische Duelle melden zwei Punktstände. Graph-Matches können mehr als
    # zwei Teilnehmer haben und melden deshalb eine Platzierungsliste; welches
    # Feld gilt, entscheidet die Engine des Matches.
    score_a: int = Field(default=0, ge=0)
    score_b: int = Field(default=0, ge=0)
    results: Optional[List["MatchV2ResultEntry"]] = Field(default=None, max_length=RESULT_MAX_ENTRIES)
    screenshot_url: Optional[str] = Field(default=None, max_length=2048)
    note: Optional[str] = Field(default=None, max_length=1000)
    # Foto vom Ergebnis (#1157): vorher über /matches/{id}/proof-photos hochgeladen.
    photo_id: Optional[str] = None
    # Liga (docs/LIGA.md, #1650): je Map Modus, Map, Sieger, Punkte und die eigene Aufstellung - sonst unbeachtet.
    games: Optional[List["MatchGameReport"]] = Field(default=None, max_length=MATCH_GAMES_MAX)
    # Teilnehmerliste der eigenen Seite (#2204), nur in Staffeln mit ``lineup_mode: series``.
    lineup: Optional[List[str]] = Field(default=None, max_length=MATCH_PARTICIPANTS_MAX)


class MatchGameExtras(BaseModel):
    """Zusatzfelder einer Map (C.3, #1617), alle freiwillig - geprüft mit deutschem Satz in services/league_result_rules.py."""
    status: Optional[str] = Field(default=None, max_length=20)
    replay_reason: Optional[str] = Field(default=None, max_length=500)
    decision: Optional[str] = Field(default=None, max_length=20)
    host_registration_id: Optional[str] = Field(default=None, max_length=100)
    proof_id: Optional[str] = Field(default=None, max_length=100)


class MatchGameReport(MatchGameExtras):
    """Eine Map einer Meldung - ``lineup`` ist die eigene Seite."""
    position: int = Field(ge=1, le=MATCH_GAMES_MAX)
    mode: Optional[str] = Field(default=None, max_length=40)
    map_id: str = Field(min_length=1, max_length=100)
    winner_registration_id: str = Field(min_length=1, max_length=100)
    scores: Optional[Dict[str, Optional[float]]] = None
    lineup: Optional[List[str]] = Field(default=None, max_length=MATCH_LINEUP_MAX)


class MatchGameAdmin(MatchGameExtras):
    """Eine Map der Turnierleitung - Aufstellungen beider Seiten, je Seite freiwillig."""
    position: int = Field(ge=1, le=MATCH_GAMES_MAX)
    mode: Optional[str] = Field(default=None, max_length=40)
    map_id: str = Field(min_length=1, max_length=100)
    winner_registration_id: str = Field(min_length=1, max_length=100)
    scores: Optional[Dict[str, Optional[float]]] = None
    lineups: Optional[Dict[str, List[str]]] = None


class MatchLineupAmendGame(BaseModel):
    position: int = Field(ge=1, le=MATCH_GAMES_MAX)
    lineup: List[str] = Field(min_length=1, max_length=MATCH_LINEUP_MAX)


class MatchLineupAmend(BaseModel):
    """Aufstellung nachtragen (``PUT /api/matches/{id}/lineups``): je Map die eigene Seite (``games``) oder die Teilnehmerliste
    (``lineup``, #2204). Die Turnierleitung nennt die Seite (``registration_id``) und einen Grund."""
    games: Optional[List[MatchLineupAmendGame]] = Field(default=None, max_length=MATCH_GAMES_MAX)
    lineup: Optional[List[str]] = Field(default=None, max_length=MATCH_PARTICIPANTS_MAX)
    registration_id: Optional[str] = Field(default=None, max_length=100)
    reason: Optional[str] = Field(default=None, max_length=500)
    # Notausnahme des Superadmins bei Befangenheit (#2203, docs/LIGA.md Abschnitt 12).
    conflict_reason: Optional[str] = Field(default=None, max_length=500)


class MatchV2ResultEntry(BaseModel):
    registration_id: str = Field(max_length=100)
    rank: Optional[int] = Field(default=None, ge=1, le=RESULT_MAX_ENTRIES)
    score: Optional[float] = Field(default=None, ge=0, le=RESULT_MAX_SCORE, allow_inf_nan=False)
    points: Optional[float] = Field(default=None, ge=0, le=RESULT_MAX_SCORE, allow_inf_nan=False)
    time_ms: Optional[int] = Field(default=None, ge=0, le=RESULT_MAX_TIME_MS)
    dnf: bool = False
    forfeit: bool = False
    note: Optional[str] = Field(default=None, max_length=500)


class MatchV2ResultSubmit(BaseModel):
    results: List[MatchV2ResultEntry] = Field(min_length=1, max_length=RESULT_MAX_ENTRIES)
    proof_url: Optional[str] = Field(default=None, max_length=2048)
    note: Optional[str] = Field(default=None, max_length=1000)
    # Ergebnis-Fenster (#1156, #1370): 10 Sekunden „Rückgängig“, erst danach geht es raus; Korrektur nur mit Grund.
    hold: bool = False
    # Bis 2000 Zeichen: Die Korrektur zu einem Liga-Verfahren trägt die Begründung der Entscheidung (#1619, E.2).
    reason: Optional[str] = Field(default=None, max_length=2000)
    # Liga (#1650): Maps samt Aufstellungen beider Seiten - freiwillig, sonst bleiben die Maps des Spiels.
    games: Optional[List[MatchGameAdmin]] = Field(default=None, max_length=MATCH_GAMES_MAX)
    # Teilnehmerlisten beider Seiten (#2204), je Seite freiwillig - nur in Staffeln mit ``lineup_mode: series``.
    lineups: Optional[Dict[str, List[str]]] = None
    # Notausnahme des Superadmins bei Befangenheit (#2203).
    conflict_reason: Optional[str] = Field(default=None, max_length=500)
    # Ergebnisregel übergehen (C.3, #1617): nur der Superadmin, mit Grund im Protokoll.
    rule_override_reason: Optional[str] = Field(default=None, max_length=500)


class MatchResultUndo(BaseModel):
    # Das „Rückgängig“ nennt den Eintrag, den es zurücknehmen will - nur der letzte eines Spiels zählt.
    hold_id: Optional[str] = None
    # Notausnahme des Superadmins bei Befangenheit (#2203).
    conflict_reason: Optional[str] = Field(default=None, max_length=500)


MatchScoreReport.model_rebuild()

# „withdraw“ (#2110): wer vorgeschlagen hat, zieht den eigenen, noch offenen Vorschlag zurück.
ScheduleProposalAction = Literal["accept", "decline", "counter", "withdraw"]


class MatchScheduleProposalCreate(BaseModel):
    scheduled_at: ClubDateTime
    note: Optional[str] = Field(default=None, max_length=500)


class MatchScheduleProposalDecision(BaseModel):
    action: ScheduleProposalAction
    scheduled_at: Optional[ClubDateTime] = None
    note: Optional[str] = Field(default=None, max_length=500)


# Mehrere Termine auf einmal (#2325): höchstens so viele je Vorschlag oder Gegenvorschlag.
SCHEDULE_PROPOSAL_MAX_TIMES = 3


class MatchScheduleProposalGroupCreate(BaseModel):
    """Bis zu drei Termine mit einer gemeinsamen Notiz - die Gegenseite nimmt einen davon an (#2325)."""
    scheduled_ats: list[ClubDateTime] = Field(min_length=1, max_length=SCHEDULE_PROPOSAL_MAX_TIMES)
    note: Optional[str] = Field(default=None, max_length=500)


# Für die ganze Gruppe: alle ablehnen, alle zurückziehen oder mit bis zu drei Terminen antworten. Angenommen wird ein
# einzelner Termin über die bestehende Entscheidung.
ScheduleProposalGroupAction = Literal["decline", "counter", "withdraw"]


class MatchScheduleProposalGroupDecision(BaseModel):
    action: ScheduleProposalGroupAction
    scheduled_ats: list[ClubDateTime] = Field(default_factory=list, max_length=SCHEDULE_PROPOSAL_MAX_TIMES)
    note: Optional[str] = Field(default=None, max_length=500)


class MatchChatCreate(BaseModel):
    message: str = Field(default="", max_length=1500)
    # Höchstens vier, wie services.chat_attachments.MAX_ATTACHMENTS_PER_MESSAGE.
    attachment_ids: list[str] = Field(default_factory=list, max_length=4)
    sticker_id: Optional[str] = Field(default=None, max_length=80)


class MatchUpdate(BaseModel):
    status: Optional[MatchStatus] = None
    score_a: Optional[int] = None
    score_b: Optional[int] = None
    winner_id: Optional[str] = None
    scheduled_at: Optional[ClubDateTime] = None
    station_id: Optional[str] = None
    admin_note: Optional[str] = None
    map: Optional[str] = None
    best_of: Optional[int] = None
    duration_minutes: Optional[int] = None
    # Notausnahme des Superadmins bei Befangenheit (#2203) - geht ins Protokoll, nicht ans Spiel.
    conflict_reason: Optional[str] = Field(default=None, max_length=500)
    # Grund zum Termin der Leitung (Liga, #2194) - in Historie und Protokoll, nicht ans Spiel.
    schedule_reason: Optional[str] = Field(default=None, max_length=500)


class MatchV2Update(BaseModel):
    status: Optional[MatchStatus] = None
    scheduled_at: Optional[ClubDateTime] = None
    station_id: Optional[str] = None
    admin_note: Optional[str] = None
    map: Optional[str] = None
    best_of: Optional[int] = None
    duration_minutes: Optional[int] = None


class MatchDispute(BaseModel):
    reason: str = Field(max_length=1000)  # wie das Formular der Website
    # „Problem melden“ (#1158): Grund zum Antippen und ein Foto, vorher über /matches/{id}/proof-photos hochgeladen.
    category: Optional[str] = Field(default=None, max_length=40)
    photo_id: Optional[str] = Field(default=None, max_length=120)
    # Liga-Staffel (#1619, E.2): Grund aus der Liste der Season, das abweichende Ergebnis, die Pflichtfrage „sofort hingewiesen?“
    # und der Vorfall, aus dem das Verfahren folgt. Ohne diese Felder (App ohne neuen Build) gilt ``category``.
    reason_key: Optional[str] = Field(default=None, max_length=40)
    claimed: Optional[dict] = None
    notified_immediately: Optional[bool] = None
    incident_id: Optional[str] = Field(default=None, max_length=120)


class MatchDisputeDecision(BaseModel):
    # Die Turnierleitung entscheidet (#1158): „keep“ = das Ergebnis bleibt (ohne Ergebnis: weiter wie bisher).
    # „Ergebnis ändern“ läuft über das Ergebnis-Fenster (Korrektur mit Grund).
    decision: Literal["keep"]
    # Liga-Verfahren (#1619, E.2): dort Pflicht (mindestens zehn Zeichen). Überall dieselbe Länge wie an der Karte des Verfahrens.
    note: Optional[str] = Field(default=None, max_length=2000)
    # Notausnahme des Superadmins bei Befangenheit (#2203).
    conflict_reason: Optional[str] = Field(default=None, max_length=500)
    # Liga (#1619): welches Verfahren, wenn an dem Spiel mehrere offen sind.
    procedure_id: Optional[str] = Field(default=None, max_length=120)


# ---------- F1 ----------
class F1TrackCreate(BaseModel):
    name: str
    image_url: Optional[str] = None
    country: Optional[str] = None
    order_index: int = 0
    # Zielzeit der Strecke in Millisekunden (#613, „Zielzeit geknackt“) - leer heißt: keine Zielzeit.
    target_time_ms: Optional[int] = Field(default=None, ge=0)
    # Plausibilität je Strecke (#1584): Zeiten außerhalb brauchen beim Eintragen eine Bestätigung; leer = Standard
    # (20 Sekunden bis 10 Minuten, services/laptime.py).
    min_plausible_ms: Optional[int] = Field(default=None, ge=0)
    max_plausible_ms: Optional[int] = Field(default=None, ge=0)


class F1TrackUpdate(BaseModel):
    name: Optional[str] = None
    image_url: Optional[str] = None
    country: Optional[str] = None
    order_index: Optional[int] = None
    target_time_ms: Optional[int] = Field(default=None, ge=0)
    min_plausible_ms: Optional[int] = Field(default=None, ge=0)
    max_plausible_ms: Optional[int] = Field(default=None, ge=0)


def _points_per_position(value):
    """Punkte je Platz (#2130): einstellbar, aber eine Liste aus ganzen Zahlen - leer hieße still die Vorgabe."""
    if value is None:
        return value
    if not value or len(value) > 100 or any(point < 0 or point > 10000 for point in value):
        raise ValueError("Punkte je Platz: mindestens ein Wert, höchstens 100, jeweils 0 bis 10000.")
    return value


class F1ChallengeCreate(BaseModel):
    title: str
    slug: Optional[str] = None
    description: Optional[str] = None
    game_id: Optional[str] = None
    event_id: Optional[str] = None
    vehicle: Optional[str] = None
    weather: Optional[str] = None
    assists_allowed: Optional[str] = None
    controller_type: Optional[str] = None
    platform: Optional[str] = None
    # Mehrere Plattformen (Crossplay, #2679): Namen aus der Liste und Freitext - ``platform`` wird daraus gebildet.
    platforms: Optional[List[str]] = None
    # Vor Ort (#1585): 3 Versuche je Person und Strecke als Vorgabe, einstellbar (leer bzw. unbegrenzt = keine Grenze).
    # Online-Einreichen gibt es noch nicht (#1278) - neue Challenges zeigen es nicht an.
    max_attempts: Optional[int] = Field(default=3, ge=1, le=100)
    unlimited_attempts: bool = False
    registration_enabled: bool = False
    block_club_member_results: bool = False
    allow_club_reference_times: bool = True
    show_club_reference_times: bool = True
    online_registration_enabled: bool = False
    registration_open_from: Optional[ClubDateTime] = None
    registration_open_until: Optional[ClubDateTime] = None
    start_date: Optional[ClubDateTime] = None
    end_date: Optional[ClubDateTime] = None
    is_championship: bool = False
    points_per_position: List[int] = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]
    prize_places: Optional[List[dict]] = None
    banner_url: Optional[str] = None
    twitch_channel: Optional[str] = None
    twitch_enabled: bool = False
    # Unified stream-per-object (Phase 5)
    has_live_stream: bool = False
    stream_platform: Optional[StreamPlatform] = None
    stream_url: Optional[str] = None
    stream_title: Optional[str] = None
    show_chat: bool = False
    # Phase 7 weighting
    season_weight: float = 1.0  # default = "Fast-Lap-Challenge"
    visibility: Literal["public", "community", "members", "internal"] = "public"
    site_banner_enabled: bool = False
    status: Optional[TournamentStatus] = None

    _normalize_stream_platform = field_validator("stream_platform", mode="before")(_empty_stream_platform_to_none)
    _check_points = field_validator("points_per_position")(_points_per_position)
    _normalize_platform = field_validator("platform", mode="before")(_tournament_platform)
    _normalize_platforms = field_validator("platforms")(_platform_entries)
    _sync_platforms = model_validator(mode="after")(_sync_platform_fields)


class F1ChallengeUpdate(BaseModel):
    title: Optional[str] = None
    slug: Optional[str] = None
    description: Optional[str] = None
    status: Optional[TournamentStatus] = None
    event_id: Optional[str] = None
    vehicle: Optional[str] = None
    weather: Optional[str] = None
    assists_allowed: Optional[str] = None
    controller_type: Optional[str] = None
    platform: Optional[str] = None
    # Mehrere Plattformen (Crossplay, #2679): Namen aus der Liste und Freitext - ``platform`` wird daraus gebildet.
    platforms: Optional[List[str]] = None
    max_attempts: Optional[int] = Field(default=None, ge=1, le=100)
    unlimited_attempts: Optional[bool] = None
    registration_enabled: Optional[bool] = None
    block_club_member_results: Optional[bool] = None
    allow_club_reference_times: Optional[bool] = None
    show_club_reference_times: Optional[bool] = None
    online_registration_enabled: Optional[bool] = None
    registration_open_from: Optional[ClubDateTime] = None
    registration_open_until: Optional[ClubDateTime] = None
    start_date: Optional[ClubDateTime] = None
    end_date: Optional[ClubDateTime] = None
    is_championship: Optional[bool] = None
    points_per_position: Optional[List[int]] = None
    prize_places: Optional[List[dict]] = None
    banner_url: Optional[str] = None
    twitch_channel: Optional[str] = None
    twitch_enabled: Optional[bool] = None
    has_live_stream: Optional[bool] = None
    stream_platform: Optional[StreamPlatform] = None
    stream_url: Optional[str] = None
    stream_title: Optional[str] = None
    show_chat: Optional[bool] = None
    season_weight: Optional[float] = None
    visibility: Optional[Literal["public", "community", "members", "internal"]] = None
    site_banner_enabled: Optional[bool] = None
    # Begründung, wenn nach der Veröffentlichung die Wertung geändert wird (#1584).
    change_reason: Optional[str] = Field(default=None, max_length=500)

    _normalize_stream_platform = field_validator("stream_platform", mode="before")(_empty_stream_platform_to_none)
    _check_points = field_validator("points_per_position")(_points_per_position)
    _normalize_platform = field_validator("platform", mode="before")(_tournament_platform)
    _normalize_platforms = field_validator("platforms")(_platform_entries)
    _sync_platforms = model_validator(mode="after")(_sync_platform_fields)


class F1LapTimeCreate(BaseModel):
    # Genau eins von beiden: ein Konto oder ein Gast ohne Konto (#1585).
    user_id: Optional[str] = None
    guest_id: Optional[str] = None
    track_id: str
    time_ms: int = Field(ge=0, description="Lap time in milliseconds")
    penalty_seconds: float = 0.0
    is_invalid: bool = False
    score_scope: Literal["official", "club_reference"] = "official"
    proof_url: Optional[str] = None
    admin_note: Optional[str] = None
    # Unplausible Zeit bewusst bestätigt (#1584) und die Begründung einer Änderung nach der Veröffentlichung.
    confirm_implausible: bool = False
    change_reason: Optional[str] = Field(default=None, max_length=500)


class F1LapTimeUpdate(BaseModel):
    time_ms: Optional[int] = None
    penalty_seconds: Optional[float] = None
    is_invalid: Optional[bool] = None
    score_scope: Optional[Literal["official", "club_reference"]] = None
    proof_url: Optional[str] = None
    admin_note: Optional[str] = None
    confirm_implausible: bool = False
    change_reason: Optional[str] = Field(default=None, max_length=500)


class F1LapTimeDelete(BaseModel):
    change_reason: Optional[str] = Field(default=None, max_length=500)


class F1GuestCreate(BaseModel):
    """Ein Gast ohne Konto (#1585): nur ein Anzeigename - geprüft wird er in ``services.fastlap_guests``."""
    display_name: str = Field(max_length=200)


class F1GuestRename(F1GuestCreate):
    """Umbenennen (#1585) - nach der Veröffentlichung wie eine Zeitkorrektur nur mit Begründung."""
    change_reason: Optional[str] = Field(default=None, max_length=500)


class F1GuestDelete(BaseModel):
    """Gast ohne Zeiten löschen (#2112) - nach der Veröffentlichung wie Umbenennen nur mit Begründung."""
    change_reason: Optional[str] = Field(default=None, max_length=500)


class F1GuestLink(BaseModel):
    """Gast mit Konto verknüpfen (#1585): das Konto aus der Personensuche, nach der Veröffentlichung mit Begründung."""
    user_id: str
    change_reason: Optional[str] = Field(default=None, max_length=500)


class F1QueueCreate(BaseModel):
    """„Am Start / Als Nächstes“ (#1585): ein Konto oder ein Gast, auf einer Strecke, an einer Station (Freitext)."""
    user_id: Optional[str] = None
    guest_id: Optional[str] = None
    track_id: Optional[str] = None
    station: Optional[str] = Field(default=None, max_length=40)


class F1QueueStart(BaseModel):
    station: Optional[str] = Field(default=None, max_length=40)


class F1QueueNext(BaseModel):
    """„Nächster Fahrer“: wer gerade fertig ist (``done_id``) verlässt die Liste, der Nächste geht an die Station."""
    done_id: Optional[str] = None
    station: Optional[str] = Field(default=None, max_length=40)
    track_id: Optional[str] = None


# ---------- Stations ----------
class StationCreate(BaseModel):
    name: str
    device_type: str  # switch | switch2 | pc | racing_rig | beamer | stream_setup | admin_desk
    tournament_id: Optional[str] = None
    event_id: Optional[str] = None
    game_id: Optional[str] = None
    notes: Optional[str] = None
    sponsor_id: Optional[str] = None  # Sponsor der Station auf dem Aufsteller (#2781)


class StationUpdate(BaseModel):
    name: Optional[str] = None
    device_type: Optional[str] = None
    tournament_id: Optional[str] = None
    event_id: Optional[str] = None
    game_id: Optional[str] = None
    status: Optional[Literal["free", "busy", "broken", "reserved"]] = None
    current_match_id: Optional[str] = None
    current_match_type: Optional[Literal["matches", "matches_v2"]] = None
    notes: Optional[str] = None
    sponsor_id: Optional[str] = None


# ---------- News & Sponsors ----------
NewsCategory = Literal[
    "club", "tournaments", "events", "community", "sponsors",
    "members", "teams", "announcement", "recap", "maintenance",
    "video",  # YouTube-Videos des Vereinskanals (#578)
]
NewsVisibility = Literal["public", "community", "members", "internal"]
# Wo die News erscheint (#1532): Website, App oder beides. Ohne Feld gilt beides (services/news_channels.py).
NewsChannel = Literal["web", "app"]


class NewsCreate(BaseModel):
    title: str
    slug: Optional[str] = None
    excerpt: Optional[str] = None
    content: str
    banner_url: Optional[str] = None
    # Video zur News (#578): YouTube-Link, auf der News-Seite als Player (erst nach Zustimmung).
    video_url: Optional[str] = None
    category: NewsCategory = "club"
    visibility: NewsVisibility = "public"
    channels: List[NewsChannel] = Field(default_factory=lambda: ["web", "app"], min_length=1, max_length=2)
    published: bool = True
    published_at: Optional[ClubDateTime] = None
    # „Jetzt veröffentlichen“ (#2122): den Zeitpunkt setzt der Server, nicht die Uhr des Browsers.
    publish_now: Optional[bool] = None
    # „Ohne Discord veröffentlichen“ (#303)
    discord_skip: bool = False
    # Link-Vorschau beim Teilen (#347)
    share_preview: bool = False
    pinned: bool = False
    # Ende der Anheftung (#1263): Wiener Kalendertag „JJJJ-MM-TT“; ohne Angabe beim Anheften heute + 14 Tage.
    pinned_until: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    linked_event_ids: List[str] = []
    linked_tournament_ids: List[str] = []
    linked_f1_challenge_ids: List[str] = []
    linked_team_ids: List[str] = []
    mentioned_user_ids: List[str] = []


class NewsUpdate(BaseModel):
    title: Optional[str] = None
    slug: Optional[str] = None
    excerpt: Optional[str] = None
    content: Optional[str] = None
    banner_url: Optional[str] = None
    video_url: Optional[str] = None
    category: Optional[NewsCategory] = None
    visibility: Optional[NewsVisibility] = None
    channels: Optional[List[NewsChannel]] = Field(default=None, min_length=1, max_length=2)
    published: Optional[bool] = None
    published_at: Optional[ClubDateTime] = None
    publish_now: Optional[bool] = None
    discord_skip: Optional[bool] = None
    share_preview: Optional[bool] = None
    pinned: Optional[bool] = None
    pinned_until: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    linked_event_ids: Optional[List[str]] = None
    linked_tournament_ids: Optional[List[str]] = None
    linked_f1_challenge_ids: Optional[List[str]] = None
    linked_team_ids: Optional[List[str]] = None
    mentioned_user_ids: Optional[List[str]] = None
    # Autor ändern (#2122 NW3): Kennung eines Kontos, der Name kommt aus dem Konto.
    author_id: Optional[str] = Field(default=None, max_length=80)


SponsorTier = Literal["main", "platinum", "gold", "silver", "bronze"]


class SponsorCreate(BaseModel):
    name: str
    logo_url: Optional[str] = None
    link: Optional[str] = None
    description: Optional[str] = None
    tier: SponsorTier = "bronze"
    # Ausblenden geht über ``is_active`` (#2130); die Laufzeit zählt zusätzlich, weil Dolibarr sie führt.
    is_active: bool = True
    contract_start: Optional[str] = None
    contract_end: Optional[str] = None
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    internal_notes: Optional[str] = None
    show_on_home: Optional[bool] = None
    show_on_footer: Optional[bool] = None
    show_on_events: Optional[bool] = None
    show_on_tv: Optional[bool] = None
    show_on_pdf: Optional[bool] = None
    show_in_emails: Optional[bool] = None
    show_on_stream: Optional[bool] = None  # #2783: Stream-System des Vereins
    event_ids: List[str] = []
    order_index: int = 0


class SponsorUpdate(BaseModel):
    name: Optional[str] = None
    logo_url: Optional[str] = None
    link: Optional[str] = None
    description: Optional[str] = None
    tier: Optional[SponsorTier] = None
    is_active: Optional[bool] = None
    contract_start: Optional[str] = None
    contract_end: Optional[str] = None
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    internal_notes: Optional[str] = None
    show_on_home: Optional[bool] = None
    show_on_footer: Optional[bool] = None
    show_on_events: Optional[bool] = None
    show_on_tv: Optional[bool] = None
    show_on_pdf: Optional[bool] = None
    show_in_emails: Optional[bool] = None
    show_on_stream: Optional[bool] = None  # #2783: Stream-System des Vereins
    event_ids: Optional[List[str]] = None
    order_index: Optional[int] = None


class PartnerTool(BaseModel):
    """Ein Tool oder Projekt des Partners (#469): Link, Beschreibung, Bild; `embed` bettet die Seite ein."""
    id: Optional[str] = None
    title: str
    url: str
    description: Optional[str] = None
    image_url: Optional[str] = None
    embed: bool = False


class PartnerSocialLink(BaseModel):
    """Ein Social eines Partners (#967): Plattform aus der Liste, Adresse, auf Wunsch eine eigene Beschriftung."""
    platform: str = "custom"
    url: str = ""
    label: Optional[str] = None


class PartnerCreate(BaseModel):
    name: str
    slug: Optional[str] = None
    logo_url: Optional[str] = None
    link: Optional[str] = None
    description: Optional[str] = None
    kind: str = "verein"
    is_active: bool = True
    order_index: int = 0
    # Partnerseite (#469): Text, seit wann, Kanäle, Discord-Server (Widget), Tools und Projekte
    about: Optional[str] = None
    since: Optional[str] = None
    discord_invite: Optional[str] = None
    discord_guild_id: Optional[str] = None
    twitch_channel: Optional[str] = None
    youtube_url: Optional[str] = None
    x_url: Optional[str] = None
    instagram_url: Optional[str] = None
    tiktok_url: Optional[str] = None
    social_links: Optional[list[PartnerSocialLink]] = None
    tools: list[PartnerTool] = []


class PartnerUpdate(BaseModel):
    name: Optional[str] = None
    slug: Optional[str] = None
    logo_url: Optional[str] = None
    link: Optional[str] = None
    description: Optional[str] = None
    kind: Optional[str] = None
    is_active: Optional[bool] = None
    order_index: Optional[int] = None
    about: Optional[str] = None
    since: Optional[str] = None
    discord_invite: Optional[str] = None
    discord_guild_id: Optional[str] = None
    twitch_channel: Optional[str] = None
    youtube_url: Optional[str] = None
    x_url: Optional[str] = None
    instagram_url: Optional[str] = None
    tiktok_url: Optional[str] = None
    social_links: Optional[list[PartnerSocialLink]] = None
    tools: Optional[list[PartnerTool]] = None


# ---------- External tournament references ----------
ReferenceVisibility = Literal["public", "community", "members", "internal"]
ReferenceMode = Literal["online", "offline", "hybrid"]
# Ausblenden geht über ``is_active`` (#2130) - der Status sagt nur, wie weit die Teilnahme ist.
ReferenceStatus = Literal["planned", "active", "completed"]


ReferenceEntryKind = Literal["team", "solo"]


class ReferenceCheckSettings(BaseModel):
    """Grenzen der Prüfung beim Speichern einer Referenz (#1755): ab wie vielen Tagen zwischen Start und Ende gewarnt
    wird, und ob eine abgeschlossene Teilnahme mit Ende in der Zukunft auffällt."""
    max_duration_days: Optional[int] = Field(default=None, ge=1, le=3650)
    warn_future_end: Optional[bool] = None


class ReferenceEntry(BaseModel):
    """Ein Eintrag einer Turnierteilnahme (#409): entweder ein Team (Spieler treten gemeinsam an,
    eine Platzierung) oder ein Einzelstarter mit eigener Platzierung."""
    id: Optional[str] = None
    kind: ReferenceEntryKind = "team"
    team_name: Optional[str] = None
    team_id: Optional[str] = None
    member_profile_ids: List[str] = Field(default_factory=list)
    lineup: List[str] = Field(default_factory=list)
    lineup_members: List[dict] = Field(default_factory=list)
    placement: Optional[int] = Field(default=None, ge=1)
    placement_label: Optional[str] = None
    participant_count: Optional[int] = Field(default=None, ge=1)
    team_count: Optional[int] = Field(default=None, ge=1)


class ReferenceCreate(BaseModel):
    title: str
    organizer: Optional[str] = None
    league: Optional[str] = None
    season: Optional[str] = None
    format: Optional[str] = None
    platforms: List[str] = Field(default_factory=list)
    partner_ids: List[str] = Field(default_factory=list)  # Partner II (#469): Partnerverein als Veranstalter oder Mitwirkender
    game_id: Optional[str] = None
    game_name: Optional[str] = None
    entries: List[ReferenceEntry] = Field(default_factory=list)
    # Alte Felder: eine Platzierung je Referenz. Bleiben als Spiegel des besten Eintrags.
    team_name: Optional[str] = None
    lineup: List[str] = Field(default_factory=list)
    member_profile_ids: List[str] = Field(default_factory=list)
    lineup_members: List[dict] = Field(default_factory=list)
    placement: Optional[int] = Field(default=None, ge=1)
    placement_label: Optional[str] = None
    participant_count: Optional[int] = Field(default=None, ge=1)
    team_count: Optional[int] = Field(default=None, ge=1)
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    location: Optional[str] = None
    mode: ReferenceMode = "online"
    external_url: Optional[str] = None
    bracket_url: Optional[str] = None
    match_url: Optional[str] = None
    result_url: Optional[str] = None
    description: Optional[str] = None
    highlights: Optional[str] = None
    # Nur für die Verwaltung (#2130); Beschreibung und Highlights sind öffentlich.
    internal_notes: Optional[str] = None
    visibility: ReferenceVisibility = "public"
    status: ReferenceStatus = "completed"
    is_active: bool = True
    order_index: int = 0
    # Externe Serien (#1741): optional gehört die Teilnahme zu einer Serie (Stufe 2: Saisonende als Referenz).
    series_id: Optional[str] = None


class ReferenceUpdate(BaseModel):
    title: Optional[str] = None
    organizer: Optional[str] = None
    league: Optional[str] = None
    season: Optional[str] = None
    format: Optional[str] = None
    platforms: Optional[List[str]] = None
    partner_ids: Optional[List[str]] = None
    game_id: Optional[str] = None
    game_name: Optional[str] = None
    entries: Optional[List[ReferenceEntry]] = None
    team_name: Optional[str] = None
    lineup: Optional[List[str]] = None
    member_profile_ids: Optional[List[str]] = None
    lineup_members: Optional[List[dict]] = None
    placement: Optional[int] = Field(default=None, ge=1)
    placement_label: Optional[str] = None
    participant_count: Optional[int] = Field(default=None, ge=1)
    team_count: Optional[int] = Field(default=None, ge=1)
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    location: Optional[str] = None
    mode: Optional[ReferenceMode] = None
    external_url: Optional[str] = None
    bracket_url: Optional[str] = None
    match_url: Optional[str] = None
    result_url: Optional[str] = None
    description: Optional[str] = None
    highlights: Optional[str] = None
    internal_notes: Optional[str] = None
    visibility: Optional[ReferenceVisibility] = None
    status: Optional[ReferenceStatus] = None
    is_active: Optional[bool] = None
    order_index: Optional[int] = None
    series_id: Optional[str] = None


class ReferenceShowcaseSettings(BaseModel):
    """Hauptkarte der Vitrine (#1878): „auto“ (höchster Platz in der höchsten Stufe, bei Gleichstand der neueste)
    oder eine fest gewählte Referenz."""
    mode: Literal["auto", "pinned"] = "auto"
    reference_id: Optional[str] = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def _pinned_needs_reference(self):
        if self.mode == "pinned" and not (self.reference_id or "").strip():
            raise ValueError("Für eine fest gewählte Hauptkarte bitte eine Referenz wählen.")
        return self


# ---------- Externe Serien (#1741): Spur, Serie, Termine, Teilnehmer, Ergebnisse, Stände, Aliase, Captains ----------
# Eine Spur (``reference_lineages``) ist die Klammer, darunter je Saison und Stufe eine Serie (``reference_series``).
# Gerechnet wird mit ``services/scoring_rules.py`` und ``services/series_standings.py``; Routen in
# ``routes/reference_series_routes.py``. Alle Werte einer Serie sind einstellbar, nichts ist fest verdrahtet.
# Turnierserie, Rennliga, Team-Liga - die Team-Liga nur noch als gespeicherte Art alter Spuren (#2025, ausgebaut).
ReferenceSeriesKind = Literal["series", "racing", "team_league"]
# #1960: „cancelled“ = Saison abgebrochen (Ergebnisse bleiben sichtbar, kein Meister, keine Platzierung).
ReferenceSeriesStatus = Literal["planned", "active", "completed", "cancelled", "archived"]
ReferenceSeriesOpenStatus = Literal["planned", "active", "completed"]
# #1960: Grund, warum ein Termin ohne Wertung bleibt (unterschieden von „abgesagt“).
ReferenceNoScoreReason = Literal["too_few", "outage", "restart", "other"]
ReferenceSeriesPublishMode = Literal["review", "direct"]  # Captain: Entwurf mit Freigabe des Vorstands oder direkt
ReferenceRoundStatus = Literal["planned", "scored", "cancelled", "postponed"]
# Ergebnis der Saison (#1898): Aufstieg, Abstieg, Klassenerhalt, Meister - leer heißt: aus dem Stufennamen ableiten.
ReferenceSeasonResult = Literal["promoted", "relegated", "stayed", "champion"]
TIER_ORDER_MAX = 30


def _result_image_template(value: Optional[str]) -> Optional[str]:
    """Vorlage für Ergebnis-Bilder (#1756): eine mitgelieferte Vorlage, „none“ (abgeschaltet) oder leer (Vorgabe)."""
    from services import result_image_templates

    text = (value or "").strip()
    if not text:
        return None
    if text != result_image_templates.NONE and text not in result_image_templates.ids():
        raise ValueError("Unbekannte Vorlage für Ergebnis-Bilder.")
    return text


def _tier_order(value):
    """Reihenfolge der Stufen einer Spur (#1898), höchste zuerst: getrimmt, ohne Leere und Doppelte (Groß/klein egal).
    Leer heißt ``None`` - dann gilt die Vorgabe aus der Zahl im Stufennamen."""
    if value is None:
        return None
    out, seen = [], set()
    for item in value:
        name = " ".join(str(item or "").split())
        if not name or name.casefold() in seen:
            continue
        if len(name) > 60:
            raise ValueError("Eine Stufe hat höchstens 60 Zeichen.")
        seen.add(name.casefold())
        out.append(name)
    if len(out) > TIER_ORDER_MAX:
        raise ValueError(f"Höchstens {TIER_ORDER_MAX} Stufen.")
    return out or None
ReferenceRoundKind = Literal["regular", "final"]
ReferenceParticipantKind = Literal["person", "team"]
ReferenceParticipantLink = Literal["member", "guest", "external"]
ReferenceResultMark = Literal["dnf", "dns", "dsq", "fastest_lap", "pole", "left"]  # left: ausgestiegen (#1961)
ReferencePointsSource = Literal["scheme", "organizer", "manual"]
ReferenceResultStatus = Literal["draft", "published"]
ReferenceStandingScope = Literal["drivers", "teams", "table"]
ReferenceAliasTarget = Literal["member", "guest"]
ReferenceAliasSource = Literal["manual", "game_id", "suggestion", "import"]
ReferenceStaffRole = Literal["captain"]
# #1934: Rolle eines Partners an Spur bzw. Saison - Veranstalter oder Mitwirkender (services/series_partners.py).
ReferencePartnerRole = Literal["organizer", "contributor"]

_CLOCK_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _series_rules(value: Optional[dict]) -> Optional[dict]:
    """Regeln werden hier nur geprüft; vervollständigt (Vorlage + Standards) werden sie in der Route."""
    if value is None:
        return None
    from services.scoring_rules import normalize_rules

    normalize_rules(value)
    return value


def _weekend(value: Optional[dict]) -> Optional[dict]:
    """Ablauf je Runde (#1930) - geprüft und vervollständigt in ``services/race_weekend.py``."""
    from services.race_weekend import normalize_weekend

    return normalize_weekend(value)


def _session(value: Optional[str]) -> Optional[str]:
    from services.race_weekend import clean_session

    return clean_session(value)


def _series_logo(value: Optional[str]) -> Optional[str]:
    """Logo der Spur bzw. Saison (#2014): nur eine eigene Upload-Adresse."""
    from services.series_logo import clean

    return clean(value)


def _clock(value: Optional[str]) -> Optional[str]:
    text = (value or "").strip()
    if not text:
        return None
    if not _CLOCK_RE.match(text):
        raise ValueError("Uhrzeit als HH:MM (Wiener Zeit), etwa 20:30.")
    return text


class ReferenceLineageCreate(BaseModel):
    """Spur: die Klammer über den Saisons, etwa „Lion Racing F1“ oder ein Monatscup."""
    title: str = Field(min_length=1, max_length=160)
    kind: ReferenceSeriesKind
    organizer: Optional[str] = Field(default=None, max_length=160)
    label: Optional[str] = Field(default=None, max_length=60)  # Spur-Bezeichnung: 4vs4, F1 …
    game_id: Optional[str] = None
    game_name: Optional[str] = Field(default=None, max_length=120)
    partner_ids: List[str] = Field(default_factory=list)
    partner_roles: Dict[str, ReferencePartnerRole] = Field(default_factory=dict)  # #1934, ohne Eintrag: Mitwirkender
    external_url: Optional[str] = Field(default=None, max_length=500)
    description: Optional[str] = Field(default=None, max_length=4000)
    visibility: ReferenceVisibility = "public"
    slug: Optional[str] = Field(default=None, max_length=90)
    order_index: int = 0
    tier_order: Optional[List[str]] = None  # #1898: eigene Reihenfolge der Stufen, höchste zuerst
    result_image_template: Optional[str] = Field(default=None, max_length=60)  # #1756: Vorlage für Ergebnis-Bilder
    logo_url: Optional[str] = Field(default=None, max_length=300)  # #2014: nur aus dem eigenen Upload

    @field_validator("logo_url")
    @classmethod
    def _logo(cls, value):
        return _series_logo(value)

    @field_validator("tier_order")
    @classmethod
    def _tiers(cls, value):
        return _tier_order(value)

    @field_validator("result_image_template")
    @classmethod
    def _image_template(cls, value):
        return _result_image_template(value)


class ReferenceLineageUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    kind: Optional[ReferenceSeriesKind] = None
    organizer: Optional[str] = Field(default=None, max_length=160)
    label: Optional[str] = Field(default=None, max_length=60)
    game_id: Optional[str] = None
    game_name: Optional[str] = Field(default=None, max_length=120)
    partner_ids: Optional[List[str]] = None
    partner_roles: Optional[Dict[str, ReferencePartnerRole]] = None  # #1934
    external_url: Optional[str] = Field(default=None, max_length=500)
    description: Optional[str] = Field(default=None, max_length=4000)
    visibility: Optional[ReferenceVisibility] = None
    slug: Optional[str] = Field(default=None, max_length=90)
    order_index: Optional[int] = None
    tier_order: Optional[List[str]] = None
    result_image_template: Optional[str] = Field(default=None, max_length=60)  # #1756: Vorlage für Ergebnis-Bilder
    logo_url: Optional[str] = Field(default=None, max_length=300)  # #2014

    @field_validator("logo_url")
    @classmethod
    def _logo(cls, value):
        return _series_logo(value)

    @field_validator("tier_order")
    @classmethod
    def _tiers(cls, value):
        return _tier_order(value)

    @field_validator("result_image_template")
    @classmethod
    def _image_template(cls, value):
        return _result_image_template(value)


class ReferenceOwnTeam(BaseModel):
    """Ein eigenes Team der Saison (#1926): Name wie beim Veranstalter und weitere Schreibweisen (Alias)."""
    name: str = Field(min_length=1, max_length=120)
    aliases: List[str] = Field(default_factory=list, max_length=10)

    @field_validator("aliases")
    @classmethod
    def _aliases(cls, value):
        if any(len(str(alias)) > 120 for alias in value):
            raise ValueError("Schreibweise höchstens 120 Zeichen.")
        return value


class ReferenceSeriesCreate(BaseModel):
    """Eine Saison einer Spur in einer Stufe. ``points_scheme_id`` kopiert eine Vorlage, ``rules`` überschreibt sie."""
    lineage_id: str
    season: str = Field(min_length=1, max_length=60)
    tier: Optional[str] = Field(default=None, max_length=60)  # Ligastufe, etwa „Division 1“
    title: Optional[str] = Field(default=None, max_length=160)
    status: ReferenceSeriesOpenStatus = "planned"
    publish_mode: ReferenceSeriesPublishMode = "review"
    default_weekday: Optional[int] = Field(default=None, ge=0, le=6)  # 0 = Montag
    default_time: Optional[str] = None  # HH:MM, Wiener Zeit
    points_scheme_id: Optional[str] = None
    rules: Optional[Dict[str, Any]] = None
    team_name: Optional[str] = Field(default=None, max_length=120)  # früher das eine eigene Team - heute own_teams
    own_teams: Optional[List[ReferenceOwnTeam]] = Field(default=None, max_length=20)  # #1926: alle eigenen Teams
    official_table_url: Optional[str] = Field(default=None, max_length=500)
    external_url: Optional[str] = Field(default=None, max_length=500)
    visibility: ReferenceVisibility = "public"
    description: Optional[str] = Field(default=None, max_length=4000)
    reference_id: Optional[str] = None  # Stufe 2: Saisonende als Referenz (#1750)
    order_index: int = 0
    season_result: Optional[ReferenceSeasonResult] = None  # #1898: Vermerk statt Ableitung aus dem Stufennamen
    # #1934: Partner nur dieser Saison (etwa ein Sponsor) - die Partner der Spur erbt sie ohnehin.
    partner_ids: List[str] = Field(default_factory=list)
    partner_roles: Dict[str, ReferencePartnerRole] = Field(default_factory=dict)
    result_image_template: Optional[str] = Field(default=None, max_length=60)  # #1756: Vorlage für Ergebnis-Bilder
    weekend: Optional[Dict[str, Any]] = None  # #1930: Ablauf je Runde, auch ab Runde X wechselnd
    hide_name_tags: bool = False  # #1961: Namen öffentlich ohne Tag der Spielkennung („Name#TLS“ → „Name“)
    logo_url: Optional[str] = Field(default=None, max_length=300)  # #2014: eigenes Saison-Logo, sonst das der Spur

    @field_validator("logo_url")
    @classmethod
    def _logo(cls, value):
        return _series_logo(value)

    # #2015: geplante Termine der Saison (etwa 9 Turniere) - Fortschritt und Streichergebnisse, solange der Kalender
    # kürzer ist; „fehlende Termine anlegen“ füllt bis dahin auf.
    planned_rounds: Optional[int] = Field(default=None, ge=1, le=200)

    @field_validator("rules")
    @classmethod
    def _rules(cls, value):
        return _series_rules(value)

    @field_validator("weekend")
    @classmethod
    def _check_weekend(cls, value):
        return _weekend(value)

    @field_validator("default_time")
    @classmethod
    def _time(cls, value):
        return _clock(value)

    @field_validator("result_image_template")
    @classmethod
    def _image_template(cls, value):
        return _result_image_template(value)


class ReferenceSeriesUpdate(BaseModel):
    season: Optional[str] = Field(default=None, min_length=1, max_length=60)
    tier: Optional[str] = Field(default=None, max_length=60)
    title: Optional[str] = Field(default=None, max_length=160)
    status: Optional[ReferenceSeriesStatus] = None
    publish_mode: Optional[ReferenceSeriesPublishMode] = None
    default_weekday: Optional[int] = Field(default=None, ge=0, le=6)
    default_time: Optional[str] = None
    rules: Optional[Dict[str, Any]] = None
    rules_note: Optional[str] = Field(default=None, max_length=500)  # Hinweis zur Regeländerung
    team_name: Optional[str] = Field(default=None, max_length=120)
    own_teams: Optional[List[ReferenceOwnTeam]] = Field(default=None, max_length=20)
    official_table_url: Optional[str] = Field(default=None, max_length=500)
    external_url: Optional[str] = Field(default=None, max_length=500)
    visibility: Optional[ReferenceVisibility] = None
    description: Optional[str] = Field(default=None, max_length=4000)
    reference_id: Optional[str] = None
    order_index: Optional[int] = None
    season_result: Optional[ReferenceSeasonResult] = None
    partner_ids: Optional[List[str]] = None  # #1934
    partner_roles: Optional[Dict[str, ReferencePartnerRole]] = None
    result_image_template: Optional[str] = Field(default=None, max_length=60)  # #1756: Vorlage für Ergebnis-Bilder
    weekend: Optional[Dict[str, Any]] = None
    hide_name_tags: Optional[bool] = None  # #1961
    planned_rounds: Optional[int] = Field(default=None, ge=1, le=200)  # #2015: null heißt keine geplante Zahl
    # #1960: Saison abgebrochen - Tag (Wiener Tag, leer = heute) und Grund; Nachfolger = die neue Saison (Neustart).
    cancelled_on: Optional[str] = Field(default=None, max_length=10)
    cancel_reason: Optional[str] = Field(default=None, max_length=300)
    successor_id: Optional[str] = Field(default=None, max_length=80)
    logo_url: Optional[str] = Field(default=None, max_length=300)  # #2014
    # #2012: gelernte Team-Schreibweisen aus Bildern, die bleiben sollen (gelesene Schreibweise) - nur entfernen.
    read_team_aliases: Optional[List[str]] = Field(default=None, max_length=200)

    @field_validator("logo_url")
    @classmethod
    def _logo(cls, value):
        return _series_logo(value)

    @field_validator("rules")
    @classmethod
    def _rules(cls, value):
        return _series_rules(value)

    @field_validator("weekend")
    @classmethod
    def _check_weekend(cls, value):
        return _weekend(value)

    @field_validator("default_time")
    @classmethod
    def _time(cls, value):
        return _clock(value)

    @field_validator("result_image_template")
    @classmethod
    def _image_template(cls, value):
        return _result_image_template(value)

    @field_validator("cancelled_on")
    @classmethod
    def _cancelled_on(cls, value):
        text = (value or "").strip()
        if not text:
            return None
        try:
            return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
        except ValueError as exc:
            raise ValueError("Abgebrochen am: Tag als JJJJ-MM-TT.") from exc


def _round_country(value):
    """Land eines Termins (#1925): ein Code aus der Auswahl, groß geschrieben; leer heißt ohne."""
    from services.round_countries import clean_code

    return clean_code(value)


class ReferenceRoundCreate(BaseModel):
    """Termin einer Serie (#1742): Zeit in UTC, der Vereinstag in Wien wird daraus gerechnet."""
    order: int = Field(default=0, ge=0)
    code: Optional[str] = Field(default=None, max_length=20)  # Kürzel, etwa „R3“ oder „ST5“
    title: Optional[str] = Field(default=None, max_length=160)
    venue: Optional[str] = Field(default=None, max_length=160)  # Strecke oder Ort
    starts_at: Optional[ClubDateTime] = None
    status: ReferenceRoundStatus = "planned"
    original_starts_at: Optional[ClubDateTime] = None  # bei „verschoben“: der ursprüngliche Termin
    kind: ReferenceRoundKind = "regular"
    counts: bool = True  # zählt zur Wertung
    note: Optional[str] = Field(default=None, max_length=1000)
    # #1925: Land des Termins (ISO 3166-1 alpha-2) für die Flagge. ``country_auto``: aus Ort bzw. Titel erkannt;
    # ``False`` heißt von Hand gewählt (auch „ohne Flagge“) - dann bleibt es, auch wenn sich die Strecke ändert.
    country_code: Optional[str] = Field(default=None, max_length=2)
    country_auto: bool = True
    # #1930: Lauf einer Runde („Qualifying“, „Sprint“ …); leer heißt Rennen. Ohne Angabe von ``counts`` zählt
    # ein Qualifying nicht zur Wertung.
    session: Optional[str] = Field(default=None, max_length=30)
    # #1960: Termin ohne Wertung mit Grund (zu wenig Fahrer, Serverausfall bzw. Nachholung, Neustart, anderer) und
    # kurzem Text - öffentlich, unterschieden von „abgesagt“. Ein Grund nimmt den Termin aus der Wertung.
    no_score_reason: Optional[ReferenceNoScoreReason] = None
    no_score_note: Optional[str] = Field(default=None, max_length=200)

    @field_validator("country_code")
    @classmethod
    def _country(cls, value):
        return _round_country(value)

    @field_validator("session")
    @classmethod
    def _check_session(cls, value):
        return _session(value)


class ReferenceRoundUpdate(BaseModel):
    order: Optional[int] = Field(default=None, ge=0)
    code: Optional[str] = Field(default=None, max_length=20)
    title: Optional[str] = Field(default=None, max_length=160)
    venue: Optional[str] = Field(default=None, max_length=160)
    starts_at: Optional[ClubDateTime] = None
    status: Optional[ReferenceRoundStatus] = None
    original_starts_at: Optional[ClubDateTime] = None
    kind: Optional[ReferenceRoundKind] = None
    counts: Optional[bool] = None
    note: Optional[str] = Field(default=None, max_length=1000)
    country_code: Optional[str] = Field(default=None, max_length=2)
    country_auto: Optional[bool] = None
    session: Optional[str] = Field(default=None, max_length=30)
    no_score_reason: Optional[ReferenceNoScoreReason] = None  # #1960
    no_score_note: Optional[str] = Field(default=None, max_length=200)

    @field_validator("country_code")
    @classmethod
    def _country(cls, value):
        return _round_country(value)

    @field_validator("session")
    @classmethod
    def _check_session(cls, value):
        return _session(value)


class ReferenceParticipantCreate(BaseModel):
    """Teilnehmer einer Serie (#1743): der Name wie beim Veranstalter, verknüpft mit einem Vereinsprofil, als Gast oder
    extern. Fremde erscheinen nur in Tabellen und lassen sich ausblenden (Entscheidung 2)."""
    name: str = Field(min_length=1, max_length=120)
    start_number: Optional[str] = Field(default=None, max_length=10)
    default_team: Optional[str] = Field(default=None, max_length=120)
    kind: ReferenceParticipantKind = "person"
    link: ReferenceParticipantLink = "external"
    profile_id: Optional[str] = None  # Vereinsprofil (club_member_profiles), nur bei „member“
    guest_name: Optional[str] = Field(default=None, max_length=120)
    is_club_member: bool = False
    name_hidden: bool = False


class ReferenceParticipantUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    start_number: Optional[str] = Field(default=None, max_length=10)
    default_team: Optional[str] = Field(default=None, max_length=120)
    # #1960: aktuelles Team von Hand (Teamwertung „aktuelle Besetzung“) - geht der letzten Fahrt vor; „Ersatzfahrer“
    # bzw. ein anderer Eintrag „kein Team“ heißt: in keinem Team.
    current_team: Optional[str] = Field(default=None, max_length=120)
    kind: Optional[ReferenceParticipantKind] = None
    link: Optional[ReferenceParticipantLink] = None
    profile_id: Optional[str] = None
    guest_name: Optional[str] = Field(default=None, max_length=120)
    is_club_member: Optional[bool] = None
    name_hidden: Optional[bool] = None
    # #2012: gelernte Schreibweisen aus Bildern, die bleiben sollen - entfernen, nie hinzufügen (``read_spellings``).
    read_aliases: Optional[List[str]] = Field(default=None, max_length=50)


class ReferenceResultRow(BaseModel):
    """Zeile eines Ergebnisblatts (#1744): Platz, Team in diesem Rennen, Punkte samt Herkunft, Marken, Strafpunkte."""
    participant_id: str
    place: Optional[int] = Field(default=None, ge=1, le=1000)
    team: Optional[str] = Field(default=None, max_length=120)
    points: Optional[float] = Field(default=None, ge=-10000, le=10000)
    points_source: ReferencePointsSource = "scheme"
    marks: List[ReferenceResultMark] = Field(default_factory=list)
    penalty_points: float = Field(default=0, ge=0, le=10000)
    note: Optional[str] = Field(default=None, max_length=300)


class ReferenceRoundResultSave(BaseModel):
    """Genau ein Blatt je Termin. ``expected_version`` schützt vor gleichzeitigem Überschreiben (409)."""
    rows: List[ReferenceResultRow] = Field(default_factory=list)
    official_totals: Dict[str, float] = Field(default_factory=dict)  # offizieller Stand je Teilnehmer nach der Runde
    official_team_totals: Dict[str, float] = Field(default_factory=dict)
    status: ReferenceResultStatus = "draft"
    expected_version: Optional[int] = Field(default=None, ge=0)
    note: Optional[str] = Field(default=None, max_length=1000)


class ReferenceAliasCreate(BaseModel):
    """Alias über alle Serien (#1743): ein Name (optional je Spiel) zeigt auf ein Vereinsprofil oder einen Gast."""
    name: str = Field(min_length=1, max_length=120)
    game_id: Optional[str] = None
    target: ReferenceAliasTarget
    profile_id: Optional[str] = None
    guest_name: Optional[str] = Field(default=None, max_length=120)
    source: ReferenceAliasSource = "manual"


def _staff_day(value: str) -> str:
    """Ein Kalendertag JJJJ-MM-TT (Wiener Tag) - als Text gespeichert, damit Vergleiche mit ``club_today`` passen."""
    text = (value or "").strip()
    try:
        return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
    except ValueError as exc:
        raise ValueError("Ablauf als Tag (JJJJ-MM-TT).") from exc


class ReferenceSeriesStaffCreate(BaseModel):
    """Captain einer Serie (#1749), aufgebaut wie die Turnier-Leitung. ``valid_until`` ist Pflicht (Wiener Tag,
    einschließlich) - ein Recht ohne Ende gibt es nicht. Veröffentlichen ist aus, bis der Vorstand es einschaltet."""
    user_id: str = Field(min_length=1, max_length=80)
    role: ReferenceStaffRole = "captain"
    can_publish: bool = False
    valid_until: str

    @field_validator("valid_until")
    @classmethod
    def _until(cls, value):
        return _staff_day(value)


class ReferenceSeriesStaffUpdate(BaseModel):
    can_publish: Optional[bool] = None
    valid_until: Optional[str] = None

    @field_validator("valid_until")
    @classmethod
    def _until(cls, value):
        if value is None:
            raise ValueError("Ablauf als Tag (JJJJ-MM-TT) - ein Recht ohne Ende gibt es nicht.")
        return _staff_day(value)


# ---------- Gallery ----------
GalleryVisibility = Literal["public", "community", "members"]
GalleryMediaType = Literal["image", "video", "embed"]
GalleryMediaSource = Literal["upload", "external"]
GalleryEmbedProvider = Literal["youtube", "twitch", "kick", "vimeo", "generic"]


# ---------- Documents (members area) ----------
DocumentVisibility = Literal["public", "community", "members", "internal"]
DocumentCategory = Literal[
    "statutes", "minutes", "form", "regulations", "guideline",
    "download", "media_kit", "presentation", "template", "other",
]


class DocumentCreate(BaseModel):
    title: str
    description: Optional[str] = None
    category: DocumentCategory = "other"
    visibility: DocumentVisibility = "members"
    file_url: str
    storage_key: Optional[str] = None
    original_filename: Optional[str] = None
    file_size: Optional[int] = None
    mime: Optional[str] = None
    tags: List[str] = []
    order_index: int = 0
    pinned: bool = False
    allow_download: bool = False


class DocumentUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[DocumentCategory] = None
    visibility: Optional[DocumentVisibility] = None
    file_url: Optional[str] = None
    storage_key: Optional[str] = None
    original_filename: Optional[str] = None
    file_size: Optional[int] = None
    mime: Optional[str] = None
    tags: Optional[List[str]] = None
    order_index: Optional[int] = None
    pinned: Optional[bool] = None
    allow_download: Optional[bool] = None


class GalleryAlbumCreate(BaseModel):
    title: str
    slug: Optional[str] = None
    description: Optional[str] = None
    cover_url: Optional[str] = None
    event_id: Optional[str] = None
    tournament_id: Optional[str] = None
    visibility: GalleryVisibility = "public"
    taken_at: Optional[ClubDateTime] = None
    published: bool = True
    order_index: int = 0


class GalleryAlbumUpdate(BaseModel):
    title: Optional[str] = None
    slug: Optional[str] = None
    description: Optional[str] = None
    cover_url: Optional[str] = None
    event_id: Optional[str] = None
    tournament_id: Optional[str] = None
    visibility: Optional[GalleryVisibility] = None
    taken_at: Optional[ClubDateTime] = None
    published: Optional[bool] = None
    order_index: Optional[int] = None


class GallerySectionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    description: Optional[str] = Field(default=None, max_length=500)
    order_index: int = 0


class GallerySectionUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=80)
    description: Optional[str] = Field(default=None, max_length=500)
    order_index: Optional[int] = None


class GalleryPhotoCreate(BaseModel):
    image_url: Optional[str] = None
    video_url: Optional[str] = None
    media_type: GalleryMediaType = "image"
    source_type: GalleryMediaSource = "upload"
    external_url: Optional[str] = None
    embed_url: Optional[str] = None
    embed_provider: Optional[GalleryEmbedProvider] = None
    thumbnail_url: Optional[str] = None
    original_url: Optional[str] = None
    original_filename: Optional[str] = None
    original_mime: Optional[str] = None
    original_file_size: Optional[int] = None
    caption: Optional[str] = None
    order_index: int = 0
    section_id: Optional[str] = None
    mime: Optional[str] = None
    file_size: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None

    @model_validator(mode="after")
    def ensure_media_source(self):
        if self.media_type == "image" and not self.image_url:
            raise ValueError("image_url ist für Bilder erforderlich.")
        if self.media_type == "video" and not (self.video_url or self.external_url):
            raise ValueError("video_url oder external_url ist für Videos erforderlich.")
        if self.media_type == "embed" and not (self.embed_url or self.external_url):
            raise ValueError("embed_url oder external_url ist für eingebettete Videos erforderlich.")
        if self.media_type == "video" and not self.video_url and self.external_url:
            self.video_url = self.external_url
        if self.media_type == "embed" and not self.embed_url and self.external_url:
            self.embed_url = self.external_url
        return self


class GalleryPhotoUpdate(BaseModel):
    caption: Optional[str] = None
    order_index: Optional[int] = None
    section_id: Optional[str] = None
    thumbnail_url: Optional[str] = None
    original_url: Optional[str] = None
    original_filename: Optional[str] = None
    original_mime: Optional[str] = None
    original_file_size: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None


# Mehr Einträge lädt die Verwaltung je Album nicht - „Alle auswählen“ schickt höchstens so viele.
GALLERY_ALBUM_MAX_PHOTOS = 2000


class GalleryPhotoBulk(BaseModel):
    """Mehrere Einträge eines Albums auf einmal (#2122): aus dem Album nehmen oder in einen Abschnitt verschieben."""
    ids: List[str] = Field(min_length=1, max_length=GALLERY_ALBUM_MAX_PHOTOS)
    action: Literal["delete", "move"]
    section_id: Optional[str] = None


# ---------- Admin ----------
class RoleUpdate(BaseModel):
    role: Role


class AreasUpdate(BaseModel):
    """Freigaben je Bereich (#287): Turnierleitung, Redaktion, Vereinsverwaltung."""
    areas: List[str] = []


# ---------- Liga (docs/LIGA.md) ----------
# Liga (je Spiel) → Season → Liga N → Staffel A/B (ein Turnier mit ``league_context``). Logik und Prüfungen in
# ``services/league_service.py``; hier nur Form und Grenzen der Eingaben.
LeagueVisibility = Literal["off", "admins", "members", "public"]
# „cancelled“ (#2607) nimmt die Verwaltung nur an, um ihn unverändert stehen zu lassen - setzen geht nur über „Season absagen“.
LeagueSeasonStatus = Literal["draft", "active", "completed", "archived", "cancelled"]
LeagueStatus = Literal["active", "archived"]
_CALENDAR_DAY = r"^\d{4}-\d{2}-\d{2}$"
_CLOCK_TIME = r"^([01]\d|2[0-3]):[0-5]\d$"


def _calendar_day(value):
    """Kalendertag ``YYYY-MM-DD`` (Wiener Kalender) - leer heißt keiner."""
    if value in (None, ""):
        return None
    text = str(value).strip()[:10]
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError("Bitte ein Datum im Format JJJJ-MM-TT angeben.") from exc
    return text


class LeagueBlockedPeriod(BaseModel):
    """Sperrzeit einer Season, z. B. die Weihnachtspause - beide Tage einschließlich."""
    start_date: str
    end_date: str
    label: str = Field(default="", max_length=60)

    _days = field_validator("start_date", "end_date", mode="before")(_calendar_day)

    @model_validator(mode="after")
    def _ordered(self):
        if not self.start_date or not self.end_date:
            raise ValueError("Eine Sperrzeit braucht Beginn und Ende.")
        if self.end_date < self.start_date:
            raise ValueError("Eine Sperrzeit endet nicht vor ihrem Beginn.")
        self.label = " ".join(self.label.split())
        return self


class LeagueBannerFocus(BaseModel):
    """Fokuspunkt des Banners (#2107) in Prozent: ``x``/``y`` für den breiten Zuschnitt (Desktop), ``mobile_*`` für
    den höheren am Handy - der Punkt bleibt beim Zuschneiden sichtbar."""
    x: int = Field(default=50, ge=0, le=100)
    y: int = Field(default=50, ge=0, le=100)
    mobile_x: int = Field(default=50, ge=0, le=100)
    mobile_y: int = Field(default=50, ge=0, le=100)


class LeaguePrize(BaseModel):
    """Ein Gewinn (#2107): Platz → Preis, optional mit Bild. Reine Anzeige - kein Bezug zu XP oder Pokalen."""
    place: int = Field(ge=1, le=64)
    text: str = Field(min_length=1, max_length=160)
    image_url: Optional[str] = Field(default=None, max_length=300)


class LeagueLookFields(BaseModel):
    """Gestaltung (#2107): Emblem und Banner aus der eigenen Mediathek (geprüft in ``services/league_look.py``)."""
    emblem_url: Optional[str] = Field(default=None, max_length=300)
    banner_url: Optional[str] = Field(default=None, max_length=300)
    banner_focus: Optional[LeagueBannerFocus] = None


class LeagueCreate(LeagueLookFields):
    name: str = Field(min_length=2, max_length=80)
    slug: Optional[str] = Field(default=None, max_length=80)
    game_id: str
    # Teilnehmerart (#1629, P1): Co-Teams oder Spieler (1 gegen 1) - steht ab dem Anlegen fest, Solo nur mit ``games.supports_solo``.
    participant_kind: Literal["team", "solo"] = "team"
    description: Optional[str] = Field(default=None, max_length=2000)
    status: LeagueStatus = "active"
    accent_color: Optional[str] = Field(default=None, max_length=9)


class LeagueUpdate(LeagueLookFields):
    name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    slug: Optional[str] = Field(default=None, max_length=80)
    game_id: Optional[str] = None
    # Nur zum Abweisen (#1629): Die Teilnehmerart steht ab dem Anlegen fest - ein anderer Wert ergibt 409 mit Satz.
    participant_kind: Optional[Literal["team", "solo"]] = None
    description: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[LeagueStatus] = None
    # Akzentfarbe je Liga (#2107): „#RRGGBB“, Kontrast prüft der Service; leer = Vereinsfarbe.
    accent_color: Optional[str] = Field(default=None, max_length=9)


class LeagueTransferWindow(BaseModel):
    """Ein Transferfenster einer Season (#2204): Wiener Kalendertage."""
    start_date: str
    end_date: str
    label: Optional[str] = Field(default=None, max_length=60)

    _days = field_validator("start_date", "end_date", mode="before")(_calendar_day)


class LeaguePoolMinimum(BaseModel):
    """Mindestens so viele Maps braucht der Pool in diesem Modus (#2207)."""
    model_config = ConfigDict(extra="forbid")
    mode: Optional[str] = Field(default=None, max_length=40)
    min_maps: int = Field(ge=1, le=50)


class LeagueSeasonFields(LeagueLookFields):
    """Die Vorgaben einer Season (docs/LIGA.md, Abschnitt 2 und 3) - gemeinsam für Anlegen und Ändern. Dazu die
    Gestaltung (#2107): Emblem und Banner überschreiben die der Liga, ``prizes`` sind die Gewinne der Season."""
    prizes: Optional[List[LeaguePrize]] = Field(default=None, max_length=20)
    name: Optional[str] = Field(default=None, max_length=80)
    slug: Optional[str] = Field(default=None, max_length=80)
    start_date: Optional[ClubDateTime] = None
    weeks_total: Optional[int] = Field(default=None, ge=1, le=52)
    blocked_periods: Optional[List[LeagueBlockedPeriod]] = Field(default=None, max_length=20)
    matchday_days: Optional[int] = Field(default=None, ge=1, le=31)
    default_match_weekday: Optional[int] = Field(default=None, ge=0, le=6)
    default_match_time: Optional[str] = Field(default=None, pattern=_CLOCK_TIME)
    round_robin_legs: Optional[Literal[1, 2]] = None
    max_staffel_size: Optional[int] = Field(default=None, ge=2, le=20)
    best_of: Optional[Literal[1, 3, 5, 7]] = None
    team_size: Optional[int] = Field(default=None, ge=1, le=20)
    min_squad_size: Optional[int] = Field(default=None, ge=1, le=40)
    # Spielberechtigung (#2204, docs/LIGA.md Abschnitt 12).
    max_squad_size: Optional[int] = Field(default=None, ge=1, le=200)
    one_team_per_season: Optional[bool] = None
    new_player_wait_days: Optional[int] = Field(default=None, ge=0, le=60)
    transfer_windows: Optional[List[LeagueTransferWindow]] = Field(default=None, max_length=10)
    min_age: Optional[int] = Field(default=None, ge=0, le=99)
    unique_game_ids: Optional[bool] = None
    lineup_mode: Optional[Literal["series", "per_map"]] = None
    lineup_min_players: Optional[int] = Field(default=None, ge=1, le=20)
    # Selbstanmeldung (#2205, docs/LIGA.md Abschnitt 12): ohne Fenster gibt es sie nicht.
    application_opens_at: Optional[ClubDateTime] = None
    application_closes_at: Optional[ClubDateTime] = None
    application_slots: Optional[int] = Field(default=None, ge=1, le=500)
    application_waitlist: Optional[bool] = None
    application_waitlist_limit: Optional[int] = Field(default=None, ge=1, le=500)
    application_waitlist_note: Optional[str] = Field(default=None, max_length=500)
    application_privacy_text: Optional[str] = Field(default=None, max_length=2000)
    entry_policy: Optional[Literal["all", "members"]] = None
    sibling_squads_in_staffel: Optional[bool] = None
    # Neue Co-Teams starten in der untersten Liga N (#1623): höher nur mit Grund. Fehlt das Feld, teilt die Leitung frei zu.
    new_squads_lowest_division: Optional[bool] = None
    # Anmeldungen automatisch annehmen (#2348): Vorgabe aus, dann prüft die Leitung jede Anmeldung.
    application_auto_accept: Optional[bool] = None
    # Nachmeldefrist (#2422, Nr. 184): Tage nach dem Season-Start, leer = Vorgabe 14.
    late_registration_days: Optional[int] = Field(default=None, ge=0, le=365)
    # Plattform je Season (#2270, docs/LIGA.md B.3): Feld mit der Plattform, erlaubte Plattformen (leer = alle), Crossplay und
    # Eingabegerät als Angabe. Geprüft wird in ``league_platform.clean_season``; ``null`` heißt: keine Angabe.
    platform_field: Optional[str] = Field(default=None, max_length=80)
    allowed_platforms: Optional[List[str]] = Field(default=None, max_length=30)
    crossplay: Optional[bool] = None
    input_device: Optional[Literal["controller", "mouse_keyboard", "both"]] = None
    game_mode_order: Optional[List[str]] = Field(default=None, max_length=7)
    # Map-Wiederholung in einer Serie (#2096): nie, nur in anderem Modus (Vorgabe) oder immer.
    map_repeat: Optional[Literal["never", "other_mode", "always"]] = None
    scoring_rules: Optional[dict] = None
    result_confirm_hours: Optional[int] = Field(default=None, ge=1, le=336)
    lineup_amend_hours: Optional[int] = Field(default=None, ge=1, le=336)
    # Vorfälle im Spiel (D.5, #1619; docs/LIGA.md „D.5/E.2-Vertrag“): Standardpause, Antwortzeit der Gegenseite, Kontingent je Team
    # und Map, Serie bei einer Map „in Klärung“. Ohne Feld gilt die Vorgabe aus ``league_presets.PRESETS``.
    map_break_after: Optional[int] = Field(default=None, ge=1, le=7)
    map_break_minutes: Optional[int] = Field(default=None, ge=0, le=60)
    incident_answer_minutes: Optional[int] = Field(default=None, ge=1, le=120)
    incident_quota_per_map: Optional[int] = Field(default=None, ge=0, le=5)
    clarification_mode: Optional[Literal["continue", "pause_series"]] = None
    # Antwortfrist auf Terminvorschläge (#2106, F3) - wie ``TournamentCreate.match_schedule_response_hours``.
    match_schedule_response_hours: Optional[int] = Field(default=None, ge=1, le=720)
    rules_text: Optional[str] = Field(default=None, max_length=20000)
    registration_deadline: Optional[str] = None
    visibility: Optional[LeagueVisibility] = None
    status: Optional[LeagueSeasonStatus] = None
    # Startseite (#2324): „Nächste Termine“ und Hinweis bei offener Anmeldung; Vorgabe an.
    promote_on_home: Optional[bool] = None

    # Mindestgröße je Modus im Map-Pool (#2207, C.2): überschreibt die Ableitung; ``mode: null`` bei Spielen ohne Modi.
    pool_min_maps: Optional[List[LeaguePoolMinimum]] = Field(default=None, max_length=GAME_MODES_MAX)
    # Notausnahme des Superadmins beim Veröffentlichen trotz Problemen (#2207) - kein Feld der Season, nur fürs Protokoll.
    readiness_override_reason: Optional[str] = Field(default=None, max_length=500)

    _deadline = field_validator("registration_deadline", mode="before")(_calendar_day)



class LeagueSeasonCreate(LeagueSeasonFields):
    number: Optional[int] = Field(default=None, ge=1, le=999)
    start_date: ClubDateTime


class LeagueSeasonUpdate(LeagueSeasonFields):
    number: Optional[int] = Field(default=None, ge=1, le=999)


class LeagueMapRemove(BaseModel):
    """Map in einem Schritt aus dem Pool der Season nehmen und übertragen (#2207). Ohne ``mode``: aus allen Modi."""
    model_config = ConfigDict(extra="forbid")
    map_id: str = Field(min_length=1, max_length=80)
    mode: Optional[str] = Field(default=None, max_length=40)
    reason: Optional[str] = Field(default=None, max_length=500)
    expected_version: Optional[int] = Field(default=None, ge=0)


class LeagueDivisionOverrides(BaseModel):
    """Abweichung einer Liga N von ihrer Season - nur diese Felder (docs/LIGA.md, Abschnitt 2)."""
    model_config = ConfigDict(extra="forbid")
    best_of: Optional[Literal[1, 3, 5, 7]] = None
    team_size: Optional[int] = Field(default=None, ge=1, le=20)
    min_squad_size: Optional[int] = Field(default=None, ge=1, le=40)
    max_staffel_size: Optional[int] = Field(default=None, ge=2, le=20)
    scoring_rules: Optional[dict] = None
    match_schedule_response_hours: Optional[int] = Field(default=None, ge=1, le=720)
    # Plattform je Season (#2270): fehlt = wie Season, ``allowed_platforms: []`` = alle erlaubt. Werte prüft ``league_platform``.
    allowed_platforms: Optional[List[str]] = Field(default=None, max_length=30)
    crossplay: Optional[bool] = None
    input_device: Optional[Literal["controller", "mouse_keyboard", "both"]] = None


class LeagueDivisionZones(BaseModel):
    """Zonen für Auf- und Abstieg einer Liga N (F.2, #1627, Nr. 158): Anzahl je Staffel. Fehlt ein Wert, gilt 1/1 ohne Relegation;
    die oberste Liga N steigt nie auf, die unterste nie ab (``league_zones``)."""
    model_config = ConfigDict(extra="forbid")
    promote: Optional[int] = Field(default=None, ge=0, le=10)
    relegate: Optional[int] = Field(default=None, ge=0, le=10)
    playoff_promote: Optional[int] = Field(default=None, ge=0, le=10)
    playoff_relegate: Optional[int] = Field(default=None, ge=0, le=10)
    # Zielregel über Staffeln hinweg (#1627): die N besten Nächstplatzierten aller Staffeln steigen zusätzlich auf, spiegelbildlich
    # beim Abstieg. Fehlt bzw. 0: nur die festen Plätze je Staffel, wie bisher.
    promote_best: Optional[int] = Field(default=None, ge=0, le=10)
    relegate_worst: Optional[int] = Field(default=None, ge=0, le=10)


class LeagueDivisionCreate(BaseModel):
    level: Optional[int] = Field(default=None, ge=1, le=20)
    nickname: Optional[str] = Field(default=None, max_length=40)
    # Freier Name statt „Liga N“ (#2405), z. B. „Premier Division“ - leer heißt „Liga N“. Die Stufe bleibt ``level``.
    display_name: Optional[str] = Field(default=None, max_length=40)
    overrides: Optional[LeagueDivisionOverrides] = None
    status: Literal["active", "archived"] = "active"
    # Eigene Gewinne der Liga N (#2107) - leer heißt: wie die Season.
    prizes: Optional[List[LeaguePrize]] = Field(default=None, max_length=20)
    zones: Optional[LeagueDivisionZones] = None


class LeagueDivisionUpdate(BaseModel):
    nickname: Optional[str] = Field(default=None, max_length=40)
    display_name: Optional[str] = Field(default=None, max_length=40)
    overrides: Optional[LeagueDivisionOverrides] = None
    status: Optional[Literal["active", "archived"]] = None
    prizes: Optional[List[LeaguePrize]] = Field(default=None, max_length=20)
    zones: Optional[LeagueDivisionZones] = None


class LeagueSuccessorCreate(BaseModel):
    """Neue Season aus der Vorgänger-Season (F.2, #1627): Zeitraum neu, alles andere als Entwurf übernommen."""
    model_config = ConfigDict(extra="forbid")
    start_date: ClubDateTime
    name: Optional[str] = Field(default=None, max_length=80)
    confirm: bool = False
    # Startrechte der neuen Season (#1627, F.2a): fehlt das Feld, gilt die Einstellung des Vorgängers. Geprüft in
    # ``league_start_rights.normalize`` (deutsche Meldung).
    start_rights: Optional[dict] = None


class LeagueSuccessorRecompute(BaseModel):
    """Übernahme neu berechnen (F.2, Nr. 162): ``stamp`` aus der Vorschau ist Pflicht - fehlt er, 422; hat sich der Endstand seitdem
    geändert, 409."""
    model_config = ConfigDict(extra="forbid")
    confirm: bool = False
    stamp: str = Field(min_length=1, max_length=40)


class LeagueStaffelCreate(BaseModel):
    """Staffel anlegen: ohne Buchstaben die nächste freie (A, B, …)."""
    staffel: Optional[str] = Field(default=None, pattern=r"^[A-Za-z]$")


class LeagueSuggestedStaffeln(BaseModel):
    """Vorgeschlagene Staffeln anlegen (#2539): ``missing`` aus der Vorschau - hat sich der Vorschlag seitdem geändert, entsteht nichts."""
    missing: int = Field(ge=0, le=26)
    confirm: bool = False


class LeagueStaffUpdate(BaseModel):
    """Zuständigkeiten einer Person in einer Liga (#2203). Geprüft wird in der Route: mindestens eine, nur bekannte."""
    model_config = ConfigDict(extra="forbid")

    capabilities: List[str] = Field(default_factory=list, max_length=20)


class LeagueDelete(BaseModel):
    """Liga, Season, Liga N oder Staffel löschen (#2106): der Grund kommt ins Protokoll (geprüft im Liga-Service)."""
    reason: Optional[str] = Field(default=None, max_length=500)


class LeagueApplicationSubmit(BaseModel):
    """Selbstanmeldung einreichen (#2205): das Co-Team, die gezeigte Fassung und beide ausdrücklichen Zustimmungen. In der Solo-Liga
    (#1629, P2) meldet sich die Person selbst an - dann ohne ``squad_id``; der Dienst sagt mit Satz, was fehlt bzw. zu viel ist."""
    model_config = ConfigDict(extra="forbid")

    squad_id: Optional[str] = Field(default=None, min_length=1, max_length=64)
    rule_version_id: Optional[str] = Field(default=None, max_length=64)
    accept_rules: bool = False
    accept_privacy: bool = False


class LeagueDrawRequest(BaseModel):
    """Los auf mehrere Staffeln einer Liga N (#1623): Auslosen, neu auslosen, Tausch, Verwerfen, Übernehmen. Was Pflicht ist, prüft der Dienst."""
    model_config = ConfigDict(extra="forbid")

    reason: Optional[str] = Field(default=None, max_length=500)
    squad_id: Optional[str] = Field(default=None, max_length=64)
    other_squad_id: Optional[str] = Field(default=None, max_length=64)
    fingerprint: Optional[str] = Field(default=None, max_length=64)
    confirm: Optional[bool] = None
    # Notausnahme des Superadmins, wenn sein eigenes Team im Los steht (Nr. 73).
    conflict_reason: Optional[str] = Field(default=None, max_length=500)


class LeagueApplicationDecision(BaseModel):
    """Entscheidung der Leitung über einen Antrag (#2205). Was davon Pflicht ist, prüft der Liga-Service."""
    model_config = ConfigDict(extra="forbid")

    reason: Optional[str] = Field(default=None, max_length=500)
    tournament_id: Optional[str] = Field(default=None, max_length=64)
    # Notausnahme des Superadmins beim eigenen Team (#2245): Pflicht ab fünf Zeichen, sonst nicht gebraucht.
    conflict_reason: Optional[str] = Field(default=None, max_length=500)
    # Übernommenes Co-Team (F.2, #1627) in eine andere Liga N, neues Co-Team in eine höhere als die unterste (#1623): Pflichtgrund.
    deviation_reason: Optional[str] = Field(default=None, max_length=500)


class GuestTeamOrg(BaseModel):
    """Gastteam (#1665): Verein oder Schule, wie die Teamleitung sie angibt. ``kind`` leer nimmt die Angabe weg; geprüft in
    ``services/league_guests.org_fields``."""
    model_config = ConfigDict(extra="forbid")

    kind: Optional[Literal["club", "school"]] = None
    name: Optional[str] = Field(default=None, max_length=200)
    school_name_public: bool = False


class LeaguePrivacyRelease(BaseModel):
    """Hinweis zum Datenschutz der Season für Gäste freigeben (#1665, Nr. 1) - nur der Superadmin, nach der rechtlichen Prüfung."""
    model_config = ConfigDict(extra="forbid")

    released: bool


class GuestTeamConfirm(BaseModel):
    """Gastteam (#1665): Die Liga-Leitung setzt bzw. bestätigt das Kennzeichen oder nimmt es zurück. ``season_id``: die Season, aus der sie
    es tut (Protokoll des Leitstands)."""
    model_config = ConfigDict(extra="forbid")

    confirmed: bool
    season_id: Optional[str] = Field(default=None, max_length=64)
    # Notausnahme des Superadmins beim eigenen Team (Nr. 73).
    conflict_reason: Optional[str] = Field(default=None, max_length=500)
