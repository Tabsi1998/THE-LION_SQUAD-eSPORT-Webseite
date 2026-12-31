import { friendsSharing } from "@/lib/eventRecap";
import { quietHoursForm, quietHoursProblem } from "@/lib/notificationLevels";


export function dateInputValue(value) {
  if (!value) return "";
  const raw = String(value).trim();
  if (/^\d{4}-\d{2}-\d{2}/.test(raw)) return raw.slice(0, 10);
  const date = new Date(raw);
  return Number.isNaN(date.getTime()) ? "" : date.toISOString().slice(0, 10);
}

export function profileToForm(user) {
  return {
    // basic
    display_name: user.display_name || "",
    first_name: user.first_name || "",
    last_name: user.last_name || "",
    bio: user.bio || "",
    birth_date: dateInputValue(user.birth_date),
    gender: user.gender || "",
    // Erfolgsnamen: ohne eigene Wahl die heutige (männliche) Form.
    achievement_name_form: user.achievement_name_form === "female" ? "female" : "male",
    country: user.country || "",
    city: user.city || "",
    avatar_url: user.avatar_url || "",
    banner_url: user.banner_url || "",
    // gaming
    favorite_games: (user.favorite_games || []).join(", "),
    main_platform: user.main_platform || "",
    main_platforms: user.main_platforms || (user.main_platform ? [user.main_platform] : []),
    preferred_role: user.preferred_role || "",
    input_device: user.input_device || "",
    input_devices: user.input_devices || (user.input_device ? [user.input_device] : []),
    gaming_subscriptions: user.gaming_subscriptions || [],
    game_ids: user.game_ids || {},
    // Neue Turniere (#3298): Spiele aus dem Katalog, für die „Anmeldung offen“ kommt.
    followed_game_ids: Array.isArray(user.followed_game_ids) ? user.followed_game_ids : [],
    // socials
    discord_name: user.discord_name || "",
    twitch_handle: user.twitch_handle || "",
    show_twitch_embed: user.show_twitch_embed ?? false,
    show_steam_status: user.show_steam_status ?? false,
    // Spiel-Rollen im Discord (#629): Vorgabe an - aus heißt keine „CoD-Spieler“-Rollen.
    discord_game_roles: user.discord_game_roles !== false,
    youtube_handle: user.youtube_handle || "",
    tiktok_handle: user.tiktok_handle || "",
    instagram_handle: user.instagram_handle || "",
    x_handle: user.x_handle || "",
    steam_id: user.steam_id || "",
    epic_id: user.epic_id || "",
    psn_id: user.psn_id || "",
    xbox_id: user.xbox_id || "",
    nintendo_fc: user.nintendo_fc || user.switch_code || "",
    ea_id: user.ea_id || "",
    riot_id: user.riot_id || "",
    battlenet_id: user.battlenet_id || "",
    faceit_handle: user.faceit_handle || "",
    startgg_handle: user.startgg_handle || "",
    roblox_handle: user.roblox_handle || "",
    osu_handle: user.osu_handle || "",
    lichess_handle: user.lichess_handle || "",
    github_handle: user.github_handle || "",
    kick_handle: user.kick_handle || "",
    reddit_handle: user.reddit_handle || "",
    spotify_handle: user.spotify_handle || "",
    threads_handle: user.threads_handle || "",
    facebook_handle: user.facebook_handle || "",
    linkedin_handle: user.linkedin_handle || "",
    snapchat_handle: user.snapchat_handle || "",
    pinterest_handle: user.pinterest_handle || "",
    telegram_handle: user.telegram_handle || "",
    wargaming_handle: user.wargaming_handle || "",
    bungie_handle: user.bungie_handle || "",
    mastodon_handle: user.mastodon_handle || "",
    bluesky_handle: user.bluesky_handle || "",
    website: user.website || "",
    // privacy
    privacy_public_profile: user.privacy_public_profile ?? true,
    // Erfolge II (#619): Standard an - fehlt das Feld, gilt „öffentlich“.
    privacy_achievements_public: user.privacy_achievements_public ?? true,
    // Aufstiegs-Meldung im Discord (#2238): Standard an - fehlt das Feld, darf der Bot den neuen Löwenrang melden.
    privacy_rank_ups_public: user.privacy_rank_ups_public ?? true,
    // Spiel-Ränge im Profil (#2243): Standard an - fehlt das Feld, sehen andere die Ränge aus Discord.
    privacy_game_ranks_public: user.privacy_game_ranks_public ?? true,
    // Vereinsinterne Erfolge (#2516): Standard an - fehlt das Feld, sehen Mitglieder auch Internes (Gäste nie).
    privacy_members_see_internal: user.privacy_members_see_internal ?? true,
    // Saison-Fundstücke (#678): Standard aus - erst mit dem Schalter sehen andere die Summen.
    privacy_season_finds_public: user.privacy_season_finds_public ?? false,
    // Freunde beim Event (#1188): Standard an, mit Geburtsdatum unter 14 Jahren aus - der wirksame Stand wie am Server.
    privacy_friends_see_registrations: friendsSharing(user),
    // Zeremonien (E8, #618): Ton an, volle Lautstärke, volle Bewegung - außer die Person will es dezent.
    ceremony_sound: user.ceremony_sound ?? true,
    ceremony_volume: Number.isFinite(Number(user.ceremony_volume)) && user.ceremony_volume !== null && user.ceremony_volume !== undefined ? Number(user.ceremony_volume) : 80,
    ceremony_mode: user.ceremony_mode || "full",
    newsletter_consent: !!user.newsletter_consent,
    notification_preferences: user.notification_preferences || {},
    // Ruhezeit (#1206): Standard aus, Vorschlag 22:00 bis 7:00 - ohne gespeicherten Wert genau dieser Stand.
    quiet_hours: quietHoursForm(user.quiet_hours),
    // Sammel-Mail (#1662): sofort, täglich oder wöchentlich - ohne eigene Wahl gilt die Vorgabe des Vereins (null).
    mail_digest: ["instant", "daily", "weekly"].includes(user.mail_digest) ? user.mail_digest : null,
    profile_visibility: user.profile_visibility || {},
    dm_privacy: user.dm_privacy || "everyone",
  };
}

export function profileFormPayload(form) {
  const payload = { ...(form || {}) };
  if (!payload.gender) payload.gender = null;
  if (typeof payload.favorite_games === "string") {
    payload.favorite_games = payload.favorite_games
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  }
  return payload;
}

// Längengrenzen (#2126), gleich in backend/routes/user_routes.py. Ein schon längerer Wert bleibt, bis er geändert wird.
export const PROFILE_LIMITS = { display_name: 50, bio: 1000, preferred_role: 40 };

// Der Server schneidet Leerzeichen am Rand ab (#2126). Mitten im Tippen („Hallo “, Pause, „Welt“) bleiben sie im Feld, sonst
// fehlte nach dem Speichern von selbst das Leerzeichen zwischen den Wörtern.
export function keepTypedSpaces(form, typed) {
  const out = { ...form };
  ["display_name", "bio", "preferred_role"].forEach((key) => {
    if (typeof typed?.[key] === "string" && typed[key].trim() === out[key]) out[key] = typed[key];
  });
  return out;
}

// Eine Website-Adresse: mit oder ohne https://, mit Punkt im Namen, ohne Leerzeichen.
const WEBSITE_PATTERN = /^(https?:\/\/)?[\p{L}\p{N}-]+(\.[\p{L}\p{N}-]+)*\.\p{L}{2,}(:\d+)?([/?#]\S*)?$/iu;

/**
 * Prüfung vor dem Speichern von selbst (#1048): was hier einen Hinweis hat, geht nicht an den Server. Der Hinweis steht
 * am Feld, die Eingabe bleibt stehen.
 */
export function profileFieldErrors(form) {
  const errors = {};
  if (!form) return errors;
  if (typeof form.display_name === "string" && !form.display_name.trim()) {
    errors.display_name = "Bitte gib einen Anzeigenamen ein – so heißt du überall.";
  } else if (typeof form.display_name === "string" && form.display_name.trim().length > PROFILE_LIMITS.display_name) {
    errors.display_name = `Höchstens ${PROFILE_LIMITS.display_name} Zeichen.`;
  }
  if (typeof form.bio === "string" && form.bio.trim().length > PROFILE_LIMITS.bio) {
    errors.bio = `Höchstens ${PROFILE_LIMITS.bio} Zeichen.`;
  }
  const website = typeof form.website === "string" ? form.website.trim() : "";
  if (website && !WEBSITE_PATTERN.test(website)) {
    errors.website = "Bitte gib eine Adresse wie https://lionsquad.at ein.";
  }
  // Ruhezeit (#1206): ein geleertes oder halbes Zeitfeld bleibt Entwurf und geht nicht an den Server - sonst scheiterte jede
  // weitere Änderung der Seite. Wie am Server: mindestens 15 Minuten Lücke zwischen Ende und Beginn.
  const quietProblem = form.quiet_hours ? quietHoursProblem(form.quiet_hours) : null;
  if (quietProblem) errors.quiet_hours = quietProblem;
  return errors;
}

export function flattenAchievementTiers(data) {
  return (data?.groups || []).flatMap((group) =>
    (group.tiers || []).map((tier) => ({
      ...tier,
      group_code: group.code,
      group_name: group.name,
      group_category: group.category,
      group_accent: group.accent_color || "#23AAE1",
    }))
  );
}

export function achievementInsights(data) {
  // Nicht mehr Erreichbares (#2339) zählt in keinem „x von y“ - auch nicht, wenn man es hat.
  const tiers = flattenAchievementTiers(data).filter((tier) => !tier.retired);
  const earned = tiers.filter((tier) => tier.earned);
  const openProgress = tiers
    .filter((tier) => !tier.earned && !tier.manual_only && tier.condition_status !== "planned" && Number(tier.target || 0) > 0)
    .sort((a, b) => {
      const byPercent = Number(b.percent || 0) - Number(a.percent || 0);
      if (byPercent) return byPercent;
      const aMissing = Number(a.target || 0) - Number(a.current || 0);
      const bMissing = Number(b.target || 0) - Number(b.current || 0);
      if (aMissing !== bMissing) return aMissing - bMissing;
      return Number(b.points || 0) - Number(a.points || 0);
    });
  const manual = tiers.filter((tier) => !tier.earned && tier.manual_only);
  const planned = tiers.filter((tier) => !tier.earned && tier.condition_status === "planned");
  const points = (data?.awards || []).reduce((sum, award) => sum + Number(award.points || 0), 0);
  return {
    tiers,
    earned,
    openProgress,
    manual,
    planned,
    points,
    total: tiers.length,
    earnedPercent: tiers.length ? Math.round((earned.length / tiers.length) * 100) : 0,
  };
}

