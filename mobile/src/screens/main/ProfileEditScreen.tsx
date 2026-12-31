import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Alert, AppState, Linking, Pressable, ScrollView, StyleSheet, View } from "react-native";
import { useAuth } from "../../auth/AuthContext";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { ImagePickField } from "../../components/ImagePickField";
import { LINKABLE_PLATFORMS, PlatformLinkRows, type LinkedAccount } from "../../components/LinkedAccounts";
import { Screen } from "../../components/Screen";
import { Body, Heading, Muted } from "../../components/Text";
import { api, errorMessage } from "../../lib/api";
import { platformLinkUrl } from "../../lib/platformLinks";
import { ACCOUNT_CHANGED_MESSAGE, type SaveResult } from "../../lib/profileSaveQueue";
import { useProfileSaveQueue } from "../../lib/useProfileSaveQueue";
import { Field, labelFor, profileStyles, setField, Toggle, WEB_BASE_URL } from "./profile/parts";
import { colors, radius } from "../../theme";
import { SavedCheck, selectFeedback } from "../../components/motion";

// Profil bearbeiten (#1146): früher ein Reiter im Profil, jetzt eine eigene Seite - erreichbar über Einstellungen → Konto
// und über „Nur für dich“ im Profil, wenn noch etwas fehlt. Gespeichert wird nur, was hier steht.

const PROFILE_FIELDS = [
  "display_name", "first_name", "last_name", "bio", "country", "city", "avatar_url", "banner_url", "main_platform", "preferred_role",
  "discord_name", "twitch_handle", "youtube_handle", "tiktok_handle", "instagram_handle", "x_handle", "steam_id", "epic_id", "psn_id", "xbox_id",
  "nintendo_fc", "ea_id", "riot_id", "battlenet_id", "faceit_handle", "startgg_handle", "roblox_handle", "osu_handle", "lichess_handle",
  "github_handle", "kick_handle", "reddit_handle", "spotify_handle", "threads_handle", "facebook_handle", "linkedin_handle", "snapchat_handle",
  "pinterest_handle", "telegram_handle", "wargaming_handle", "bungie_handle", "mastodon_handle", "bluesky_handle", "website",
] as const;

export function profileEditForm(user: Record<string, any> | null | undefined): Record<string, any> {
  const u = user || {};
  const form: Record<string, any> = {};
  PROFILE_FIELDS.forEach((key) => { form[key] = u[key] || ""; });
  form.nintendo_fc = u.nintendo_fc || u.switch_code || "";
  form.favorite_games = Array.isArray(u.favorite_games) ? u.favorite_games.join(", ") : "";
  // Eingabegeräte (#2542, #2126): Mehrfachauswahl wie im Web. Der alte Einzelwert `input_device` wird sauber abgebildet
  // (legacyInputDevices) - Freitext wählt nichts unsichtbar vor, er steht nur als Hinweis da.
  form.input_devices = Array.isArray(u.input_devices) ? u.input_devices.map(String) : legacyInputDevices(u.input_device);
  // Spiel-Rollen im Discord (#629): Vorgabe an - wie im Web.
  form.discord_game_roles = u.discord_game_roles !== false;
  return form;
}

/** Formular → PATCH: Lieblingsspiele als Liste. */
export function profileEditPayload(form: Record<string, any>): Record<string, any> {
  return {
    ...form,
    favorite_games: String(form.favorite_games || "").split(",").map((value) => value.trim()).filter(Boolean),
  };
}

/** Die Eingabegeräte wie im Web (pages/user/profile/constants.js `INPUT_DEVICES`). */
export const INPUT_DEVICES: Array<{ value: string; label: string }> = [
  { value: "keyboard_mouse", label: "Tastatur + Maus" },
  { value: "controller", label: "Controller" },
  { value: "wheel", label: "Lenkrad" },
  { value: "fightstick", label: "Fightstick" },
  { value: "mobile_touch", label: "Touch / Mobile" },
  { value: "arcade", label: "Arcade Stick" },
];

// Die alten Kennungen des Einzelfelds (Liga-Plattform: controller, mouse_keyboard, both) in den neuen der Liste.
const LEGACY_INPUT_DEVICES: Record<string, string[]> = {
  controller: ["controller"],
  mouse_keyboard: ["keyboard_mouse"],
  keyboard_mouse: ["keyboard_mouse"],
  both: ["keyboard_mouse", "controller"],
};

/** Der alte Einzelwert als Vorauswahl - nur, was sich eindeutig abbilden lässt (eine Kennung der Liste oder eine alte), sonst nichts. */
export function legacyInputDevices(value: unknown): string[] {
  const key = String(value || "").trim();
  if (!key) return [];
  if (LEGACY_INPUT_DEVICES[key]) return LEGACY_INPUT_DEVICES[key];
  return INPUT_DEVICES.some((option) => option.value === key) ? [key] : [];
}

/** Der alte Freitext, der sich nicht abbilden lässt - er steht als Hinweis unter der Auswahl. Sonst leer. */
export function legacyInputDeviceText(user: Record<string, any> | null | undefined): string {
  if (!user || Array.isArray(user.input_devices)) return "";
  const text = String(user.input_device || "").trim();
  return text && !legacyInputDevices(text).length ? text : "";
}

/** Mehrfachauswahl als Chips: antippen wählt, noch einmal antippen nimmt es weg. Die Reihenfolge bleibt die der Liste. */
function InputDeviceChoice({ value, legacy, onChange }: { value: string[]; legacy?: string; onChange: (next: string[]) => void }) {
  const chosen = new Set(value);
  const toggle = (key: string) => {
    selectFeedback();
    onChange(INPUT_DEVICES.map((option) => option.value).filter((option) => (option === key ? !chosen.has(option) : chosen.has(option))));
  };
  return (
    <View style={styles.devices}>
      <Muted>Eingabegeräte</Muted>
      <View style={styles.chips} accessibilityLabel="Eingabegeräte">
        {INPUT_DEVICES.map((option) => {
          const on = chosen.has(option.value);
          return (
            <Pressable key={option.value} onPress={() => toggle(option.value)} accessibilityRole="checkbox" accessibilityState={{ checked: on }} accessibilityLabel={option.label}
              hitSlop={4} style={[styles.chip, on && styles.chipOn]} testID={`profile-input-device-${option.value}`}>
              <Body style={[styles.chipText, on && styles.chipTextOn]}>{option.label}</Body>
            </Pressable>
          );
        })}
      </View>
      {legacy ? <Muted testID="profile-input-device-legacy">Bisher eingetragen: „{legacy}“ – bitte oben auswählen.</Muted> : null}
    </View>
  );
}

function saveProblem(result: SaveResult) {
  if (result.reason === "account") return ACCOUNT_CHANGED_MESSAGE;
  if (result.error instanceof Error && result.error.message === ACCOUNT_CHANGED_MESSAGE) return ACCOUNT_CHANGED_MESSAGE;
  return errorMessage(result.error, "Profil konnte nicht gespeichert werden.");
}

export function ProfileEditScreen() {
  const { user, refreshMe } = useAuth();
  // Speicher-Warteschlange (#1061): „Profil speichern“, der Discord-Schalter und neue Bilder schreiben nacheinander,
  // nur Geändertes und nie ins falsche Konto. Was beim Speichern noch getippt wird, bleibt stehen.
  const saver = useProfileSaveQueue<Record<string, any>>({
    user: user as Record<string, any> | null,
    fromServer: profileEditForm,
    toPayload: profileEditPayload,
    onSaved: () => { void refreshMe().catch(() => {}); },
  });
  const { form, setForm, queue } = saver;
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [message, setMessage] = useState("");
  const [failed, setFailed] = useState(false);
  // Haken nach dem Speichern (#1680): jede gespeicherte Änderung zählt hoch und zeichnet ihn neu, mit Erfolgs-Vibration.
  const [savedRound, setSavedRound] = useState(0);
  const [justSaved, setJustSaved] = useState(false);
  // Verknüpfte Konten (#459): nur lesen; verknüpfen läuft im Web (Rückruf der Plattform im Browser).
  const [links, setLinks] = useState<LinkedAccount[]>([]);
  // Welche Plattformen die Website eingerichtet hat (#521): nur dort gibt es den Knopf.
  const [linkAvailable, setLinkAvailable] = useState<Record<string, boolean>>({});
  // Abgehakt vom Verein (#558): weder Zeile noch Textfeld.
  const [linkDisabled, setLinkDisabled] = useState<string[]>([]);

  const loadLinks = useCallback(() => {
    api.get<{ links?: LinkedAccount[]; available?: Record<string, boolean>; disabled?: string[] }>("/me/platform-links")
      .then(({ data }) => {
        setLinks(Array.isArray(data?.links) ? data.links : []);
        setLinkAvailable(data?.available || {});
        setLinkDisabled(Array.isArray(data?.disabled) ? data.disabled : []);
      })
      .catch(() => {});
  }, []);
  useEffect(() => { loadLinks(); }, [loadLinks]);
  // Zurück von der Website (#2059): wer verknüpfen war, sieht gleich das neue Konto - einmal, sobald die App wieder vorn ist
  // (auch wenn der Rücksprung der Plattform über /profile?tab=socials&linked=… die App öffnet).
  const linking = useRef(false);
  useEffect(() => {
    const subscription = AppState.addEventListener("change", (next) => {
      if (next !== "active" || !linking.current) return;
      linking.current = false;
      loadLinks();
    });
    return () => subscription?.remove?.();
  }, [loadLinks]);

  const linkedPlatforms = useMemo(() => new Set(links.map((row) => String(row.platform || "").toLowerCase())), [links]);
  // Getippt wird nur, was keine Anmeldung bietet oder was die Website nicht eingerichtet hat (#521).
  const manualSocialKeys = useMemo(() => {
    const fieldOf: Record<string, string> = { discord: "discord_name", twitch: "twitch_handle", youtube: "youtube_handle", tiktok: "tiktok_handle", x: "x_handle", steam: "steam_id", epic: "epic_id", xbox: "xbox_id", riot: "riot_id", battlenet: "battlenet_id", faceit: "faceit_handle", startgg: "startgg_handle", roblox: "roblox_handle", osu: "osu_handle", lichess: "lichess_handle", github: "github_handle", kick: "kick_handle", reddit: "reddit_handle", spotify: "spotify_handle", threads: "threads_handle", facebook: "facebook_handle", linkedin: "linkedin_handle", snapchat: "snapchat_handle", pinterest: "pinterest_handle", telegram: "telegram_handle", wargaming: "wargaming_handle", bungie: "bungie_handle", mastodon: "mastodon_handle", bluesky: "bluesky_handle" };
    const off = new Set(linkDisabled);
    const manualOf: Record<string, string> = { instagram_handle: "instagram", psn_id: "psn", nintendo_fc: "nintendo", ea_id: "ea" };
    const notReady = LINKABLE_PLATFORMS.filter((platform) => !off.has(platform) && !linkedPlatforms.has(platform) && !linkAvailable[platform]).map((platform) => fieldOf[platform]);
    const manual = ["instagram_handle", "psn_id", "nintendo_fc", "ea_id"].filter((key) => !off.has(manualOf[key]));
    return [...notReady, ...manual, "website"];
  }, [linkAvailable, linkDisabled, linkedPlatforms]);

  // Verknüpfen läuft auf der Website (#521) - über eine Adresse, die kein App-Link ist (lib/platformLinks.ts), sonst käme
  // wieder die App statt der Plattform.
  const startPlatformLink = useCallback((platform: string) => {
    linking.current = true;
    Linking.openURL(platformLinkUrl(platform)).catch(() => {});
  }, []);
  const unlinkPlatform = useCallback((platform: string) => {
    Alert.alert("Verknüpfung lösen?", "Der Name bleibt im Profil, das Häkchen „verifiziert“ ist weg.", [
      { text: "Abbrechen", style: "cancel" },
      { text: "Lösen", style: "destructive", onPress: () => {
        api.delete(`/me/platform-links/${platform}`)
          .then(() => setLinks((rows) => rows.filter((row) => String(row.platform || "").toLowerCase() !== platform)))
          .catch((err) => Alert.alert("Das hat nicht geklappt", errorMessage(err)));
      } },
    ]);
  }, []);

  // Speichern (Knopf und „Erneut versuchen“): reiht sich hinter einen laufenden Lauf. Zweimal tippen,
  // bevor der erste fertig ist, schickt nichts doppelt.
  const report = useCallback((result: SaveResult, done: string) => {
    setFailed(!result.ok);
    const stored = result.ok && !result.nothing && Boolean(done);
    setJustSaved(stored);
    if (stored) setSavedRound((round) => round + 1);
    if (result.ok) setMessage(result.nothing ? "Keine Änderungen zum Speichern." : done);
    else setMessage(saveProblem(result));
  }, []);
  const save = useCallback(async () => {
    if (savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    setMessage("");
    setFailed(false);
    setJustSaved(false);
    try {
      report(await saver.save(), "Profil gespeichert.");
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }, [report, saver]);
  // Bilder vom Handy (#1153): hochgeladen wird sofort gespeichert. Scheitert nur das Speichern, ist das Bild schon
  // hochgeladen - die neue Adresse bleibt als ungespeicherte Änderung stehen, und „Erneut versuchen“ speichert sie.
  const saveImage = useCallback(async (key: "avatar_url" | "banner_url", url: string) => {
    queue.edit({ [key]: url });
    const result = await saver.save();
    if (!result.ok) {
      report(result, "");
      throw result.error instanceof Error ? result.error : new Error(saveProblem(result));
    }
  }, [queue, report, saver]);
  const initials = String(form.display_name || user?.username || "?").trim().slice(0, 2).toUpperCase();

  return (
    <Screen padded={false}>
      <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled" testID="profile-edit-screen">
        <Card style={profileStyles.card}>
          <Heading>Bilder</Heading>
          <ImagePickField
            label="Profilbild"
            shape="round"
            value={form.avatar_url}
            onUploaded={(url) => saveImage("avatar_url", url)}
            fallback={<Body style={styles.initials}>{initials}</Body>}
            testID="profile-avatar"
          />
          {/* Ein Ort für „Banner“ (#1153): hochladen; „Vorlage wählen“ aus den Vereins-Vorlagen (#1344) kommt hier daneben. */}
          <View testID="profile-banner-place">
            <ImagePickField label="Banner" shape="banner" value={form.banner_url} onUploaded={(url) => saveImage("banner_url", url)} testID="profile-banner" />
          </View>
        </Card>
        <Card style={profileStyles.card}>
          <Field label="Anzeigename" value={form.display_name} onChangeText={(v) => setField(setForm, "display_name", v)} />
          <Muted>So heißt du überall: im Profil, in Teams, Turnieren und Ranglisten.</Muted>
          <Field label="Vorname" value={form.first_name} onChangeText={(v) => setField(setForm, "first_name", v)} />
          <Field label="Nachname" value={form.last_name} onChangeText={(v) => setField(setForm, "last_name", v)} />
          <Field label="Bio" value={form.bio} multiline onChangeText={(v) => setField(setForm, "bio", v)} />
          <Field label="Land" value={form.country} onChangeText={(v) => setField(setForm, "country", v)} />
          <Field label="Stadt" value={form.city} onChangeText={(v) => setField(setForm, "city", v)} />
          <Field label="Lieblingsspiele, getrennt mit Komma" value={form.favorite_games} onChangeText={(v) => setField(setForm, "favorite_games", v)} />
          <Field label="Hauptplattform" value={form.main_platform} onChangeText={(v) => setField(setForm, "main_platform", v)} />
          <Field label="Bevorzugte Rolle" value={form.preferred_role} onChangeText={(v) => setField(setForm, "preferred_role", v)} />
          {/* Ohne gewählte Stufe privat (#2126, #2173 Teil 2): der Server zeigt die Rolle anderen erst mit Stufe. */}
          <Muted testID="profile-edit-role-hint">Andere sehen deine Rolle erst, wenn du ihr auf der Website eine Stufe gibst: Einstellungen → Datenschutz → Sichtbarkeit der Felder.</Muted>
          <InputDeviceChoice value={form.input_devices || []} legacy={legacyInputDeviceText(user as Record<string, any> | null)} onChange={(next) => setField(setForm, "input_devices", next)} />
        </Card>
        <Card style={profileStyles.card}>
          <Heading>Konten</Heading>
          <Muted>Verknüpfen läuft im Browser: die Plattform bestätigt dein Konto, der Name kommt von dort. Wer welches Konto sieht, regelst du unter Einstellungen → Datenschutz.</Muted>
          <PlatformLinkRows links={links} available={linkAvailable} disabled={linkDisabled} onLink={startPlatformLink} onUnlink={unlinkPlatform} />
          {/* Spiel-Rollen im Discord (#629): wie im Web nur mit verknüpftem Discord; der Schalter speichert sofort. */}
          {linkedPlatforms.has("discord") ? (
            <Toggle
              label="Spiel-Rollen im Discord"
              detail="Mit Spielprofil (Spieler-ID) oder Team-Kader gibt dir der Bot die passende Rolle, etwa „CoD-Spieler“ – auf dem Server des Spiels und am Hauptserver. Aus: keine Spiel-Rollen; Vereinsrollen wie „Mitglied“ bleiben."
              value={form.discord_game_roles !== false}
              onValueChange={(v) => {
                setField(setForm, "discord_game_roles", v);
                // Speichert sofort - läuft gerade „Profil speichern“, im Lauf danach.
                void saver.save().then((result) => report(result, "Gespeichert."));
              }}
            />
          ) : null}
          <Muted>Von Hand – diese Plattformen bieten keine Anmeldung:</Muted>
          {manualSocialKeys.map((key) => (
            <Field key={key} label={labelFor(key)} value={form[key]} onChangeText={(v) => setField(setForm, key, v)} />
          ))}
        </Card>
        {/* Die Zeile bleibt stehen (ohne Meldung ausgeblendet): so bemerkt der Haken jedes neue Speichern. */}
        <View style={[styles.message, message ? null : styles.hidden]}>
          <SavedCheck saved={justSaved} trigger={savedRound} haptic testID="profile-edit-saved" />
          {message ? <Muted style={[styles.messageText, failed ? profileStyles.error : profileStyles.success]} testID="profile-edit-message">{message}</Muted> : null}
        </View>
        {failed ? (
          <Pressable onPress={() => { void save(); }} accessibilityRole="button" style={styles.retry} testID="profile-edit-retry">
            <Body style={styles.retryText}>Erneut versuchen – deine Eingaben sind noch da</Body>
          </Pressable>
        ) : null}
        <Button label={saving ? "Speichert ..." : "Profil speichern"} onPress={() => { void save(); }} disabled={saving} testID="profile-edit-save" />
      </ScrollView>
    </Screen>
  );
}

const styles = StyleSheet.create({
  devices: { gap: 6 },
  message: { alignItems: "center", flexDirection: "row", gap: 8 },
  messageText: { flexShrink: 1 },
  hidden: { display: "none" },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: { borderColor: colors.border, borderRadius: radius.sm, borderWidth: 1, justifyContent: "center", minHeight: 40, paddingHorizontal: 12, paddingVertical: 8 },
  chipOn: { backgroundColor: "rgba(35,170,225,0.14)", borderColor: colors.cyan },
  chipText: { fontSize: 14 },
  chipTextOn: { color: colors.white, fontWeight: "800" },
  initials: {
    color: colors.cyan,
    fontSize: 26,
    fontWeight: "900",
  },
  content: {
    gap: 16,
    padding: 18,
    paddingBottom: 36,
  },
  retry: {
    minHeight: 44,
    justifyContent: "center",
  },
  retryText: {
    color: colors.cyan,
    fontWeight: "700",
  },
});
