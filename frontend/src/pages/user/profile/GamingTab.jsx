import { MultiSelect } from "@/components/tls/MultiSelect";
import { HelpLink } from "@/components/tls/HelpLink";
import { followableGames } from "@/lib/followedGames";
import { INPUT_DEVICES, PLATFORMS, SUBSCRIPTIONS } from "./constants";
import { Field, Input, Row, Section } from "./fields";
import { PROFILE_LIMITS } from "./form";
import { LeagueEligibilityNotice } from "./LeagueEligibilityNotice";
import { LeagueIdNotice } from "./LeagueIdNotice";

export function GamingTab({ form, set, setNow = set, setGameId, gameIdGroups, games = [] }) {
  const followable = followableGames(games, form.followed_game_ids);
  return (
    <>
                <Section>
                  <Field label="Lieblingsspiele (Komma-getrennt)">
                    <Input value={form.favorite_games} onChange={(v) => set("favorite_games", v)} placeholder="Mario Kart, F1, Rocket League" testId="profile-fav-games" />
                  </Field>
                  {/* Neue Turniere (#3298): aus dem Spielekatalog - öffnet dafür eine Anmeldung, kommt eine Meldung. */}
                  {followable.length > 0 && (
                    <Field label="Benachrichtige mich bei neuen Turnieren für …" group>
                      <MultiSelect options={followable} value={form.followed_game_ids} onChange={(v) => setNow("followed_game_ids", v)} testId="profile-followed-games" />
                      <p className="tls-type-small text-white/45 mt-1.5" data-testid="profile-followed-games-hint">
                        {(form.followed_game_ids || []).length
                          ? "Öffnet für eines davon eine Anmeldung, sagen wir dir Bescheid. Wie, stellst du unter Benachrichtigungen → Neue Turniere ein."
                          : "Wähl deine Spiele – dann sagen wir dir Bescheid, sobald dafür eine Anmeldung öffnet."}
                      </p>
                    </Field>
                  )}
                  <Field label="Plattformen (mehrere möglich)" group>
                    <MultiSelect options={PLATFORMS} value={form.main_platforms} onChange={(v) => setNow("main_platforms", v)} testId="profile-platforms" />
                  </Field>
                  <Field label="Eingabegeräte (mehrere möglich)" group>
                    <MultiSelect options={INPUT_DEVICES} value={form.input_devices} onChange={(v) => setNow("input_devices", v)} testId="profile-input-devices" />
                  </Field>
                  <Field label="Gaming-Abos (Game Pass, PS Plus, EA Play, …)" group>
                    <MultiSelect options={SUBSCRIPTIONS} value={form.gaming_subscriptions} onChange={(v) => setNow("gaming_subscriptions", v)} testId="profile-subs" />
                  </Field>
                  <Field label="Bevorzugte Rolle">
                    <Input value={form.preferred_role} onChange={(v) => set("preferred_role", v)} placeholder="z.B. IGL, Support, Driver" maxLength={PROFILE_LIMITS.preferred_role} testId="profile-preferred-role" />
                    <p className="tls-type-small text-white/45 mt-1.5">Erscheint auf deinem Profil, sobald du sie unter Privatsphäre → Sonstiges freigibst. Ohne Freigabe siehst nur du sie.</p>
                  </Field>
                  {/* Liga (#2204): ob ich in meiner Season spielen darf und was ich tun muss. */}
                  <LeagueEligibilityNotice />
                  {gameIdGroups.length > 0 && (
                    <div className="border border-white/10 rounded-sm bg-[#0A0A0A] p-5 space-y-4">
                      <div>
                        <div className="flex items-center gap-1">
                          <h3 className="tls-type-card">Spiel-IDs</h3>
                          <HelpLink thema="konto-und-profil" schritt="spiel-ids" className="-my-2" />
                        </div>
                        <p className="tls-type-small text-white/50 mt-1">IDs können für Hauptspiele gelten und automatisch bei passenden Spielversionen verwendet werden, z.B. Activision ID für Call of Duty und BO6/BO7.</p>
                      </div>
                      {/* Liga (#2108): welche ID in einer laufenden Season gilt - live zum Formular. */}
                      <LeagueIdNotice gameIds={form.game_ids} />
                      {gameIdGroups.map((group) => (
                        <div key={group.slug} className="border-t border-white/10 pt-4 first:border-t-0 first:pt-0">
                          <div className="tls-type-label text-brand mb-1">{group.title}</div>
                          {group.games.length > 1 && <div className="tls-type-small text-quiet mb-3">Gilt für: {group.games.join(", ")}</div>}
                          <Row>
                            {group.fields.map((field) => (
                              <Field key={field.key} label={`${field.label}${field.required !== false ? " *" : ""}`}>
                                {(field.options || []).length ? (
                                  <select value={form.game_ids?.[group.slug]?.[field.key] || ""} onChange={(event) => setGameId(group.slug, field.key, event.target.value)} className="input" data-testid={`profile-game-id-${group.slug}-${field.key}`}>
                                    <option value="">Bitte wählen</option>
                                    {field.options.map((option) => <option key={option} value={option}>{option}</option>)}
                                  </select>
                                ) : (
                                  <Input value={form.game_ids?.[group.slug]?.[field.key] || ""} onChange={(v) => setGameId(group.slug, field.key, v)} placeholder={field.help_text || field.label} testId={`profile-game-id-${group.slug}-${field.key}`} />
                                )}
                                {field.format_hint ? <p className="tls-type-small text-white/45 mt-1.5" data-testid={`profile-game-id-hint-${group.slug}-${field.key}`}>So soll es aussehen: {field.format_hint}</p> : null}
                                {/* Plattform-Feld (#2281): danach richtet sich, in welcher Liga-Season du spielen darfst. */}
                                {field.platform === true ? (
                                  <p className="tls-type-small text-white/45 mt-1.5" data-testid={`profile-game-id-platform-${group.slug}-${field.key}`}>
                                    Deine Plattform – Liga-Seasons mit Plattform-Regel prüfen diesen Wert.{field.required === false ? " Du kannst ihn jederzeit ändern; es zählt der aktuelle Wert." : ""}
                                  </p>
                                ) : null}
                              </Field>
                            ))}
                          </Row>
                        </div>
                      ))}
                    </div>
                  )}
                </Section>
    </>
  );
}
