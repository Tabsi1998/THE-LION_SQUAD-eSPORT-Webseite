import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Turnier bearbeiten (#1938): „Planung prüfen“ warnt bei widersprüchlichen Zeiten - wie beim Anlegen. Gespeichert wird
// trotzdem; die Warnung sagt nur, was nicht zusammenpasst.

const apiMock = { get: vi.fn(() => Promise.resolve({ data: [] })), patch: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (e, f) => f || String(e), formatRequestError: (_e, f) => f, resolveMediaUrl: (u) => u }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ can: () => false }) }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => async () => true, usePrompt: () => async () => null }));

const { TournamentEditForm } = await import("./TournamentEditForm");
const { StaffelSeasonValues } = await import("./StaffelParts");

const BASE = { id: "t-1", title: "Probe-Cup", status: "check_in", format: "single_elim", team_mode: "solo", start_date: "2026-10-31T17:00:00+00:00" };

test("Check-in endet vor seiner Öffnung: die Warnung steht bei den Zeiten", async () => {
  render(<TournamentEditForm tournament={{ ...BASE, check_in_from: "2026-10-31T16:50:00+00:00", check_in_until: "2026-10-31T16:30:00+00:00" }} onSaved={() => {}} />);
  expect(await screen.findByTestId("tr-edit-planning-warnings")).toHaveTextContent("Der Check-in endet vor seiner Öffnung.");
});

test("stimmige Zeiten: keine Warnung - sie erscheint, sobald das Ende vor den Beginn rutscht", async () => {
  render(<TournamentEditForm tournament={{ ...BASE, check_in_from: "2026-10-31T16:00:00+00:00", check_in_until: "2026-10-31T16:45:00+00:00" }} onSaved={() => {}} />);
  const until = await screen.findByTestId("tr-edit-checkin-until");
  expect(screen.queryByTestId("tr-edit-planning-warnings")).toBeNull();
  fireEvent.change(until, { target: { value: "2026-10-31T19:30" } });
  expect(screen.getByTestId("tr-edit-planning-warnings")).toHaveTextContent("Der Check-in endet nach dem Turnierstart.");
});

// Liga-Staffel (#2109): was die Season vorgibt, steht nur lesend da; was es in der Liga nicht gibt, fehlt. Seit #2106
// gehört auch die Antwortfrist auf Terminvorschläge dazu. Das Feld „Status“ gibt es im Formular nicht mehr (alle Turniere).
const STAFFEL = {
  id: "t-s", title: "Probe-Liga Season 1 · Liga 1 · Staffel A", status: "draft", format: "league", team_mode: "team",
  team_size: 4, best_of: 3, max_participants: 8, min_participants: 2, start_date: "2026-11-09T23:00:00+00:00",
  matchday_days: 7, default_match_weekday: 6, default_match_time: "20:00", match_schedule_response_hours: 72,
  result_confirm_hours_league: 48, visibility: "internal", is_public: false, rules: "Fair spielen.",
  registration_enabled: false, discord_registration: false, discord_skip: true, season_weight: 0,
  league_context: { league_id: "l-1", season_id: "s-1", division_id: "d-1", staffel: "A" },
};

function renderStaffel(tournament = STAFFEL) {
  return render(<MemoryRouter><TournamentEditForm tournament={tournament} onSaved={() => {}} /></MemoryRouter>);
}

test("kein Statusfeld mehr im Formular - der Status steht nur oben", async () => {
  render(<TournamentEditForm tournament={BASE} onSaved={() => {}} />);
  await screen.findByTestId("tr-edit-title");
  expect(screen.queryByLabelText("Status")).toBeNull();
});

// Deutsch statt Technik (#2111, TA27): „Adresse“ statt „Slug“, Jahreswertung ohne „grosses/regulaeres“.
test("Adresse statt Slug, Jahreswertung in richtigem Deutsch", async () => {
  render(<TournamentEditForm tournament={BASE} onSaved={() => {}} />);
  expect(await screen.findByTestId("tr-edit-slug")).toHaveAccessibleName(expect.stringContaining("Adresse (URL)"));
  const weights = [...document.querySelectorAll("option")].map((option) => option.textContent).join(" | ");
  expect(weights).toContain("Major – großes Turnier (×3)");
  expect(weights).not.toMatch(/grosses|regulaeres|Slug|Seeding/);
});

// Ein Weg für den Stream (#2111, F5): ein älteres Turnier mit Twitch-Kanal steht als „Twitch“ mit Kanal da und geht
// unverändert nicht mit; „Alter Stream-Verweis“ nur, solange er befüllt ist.
test("Stream: Plattform und Kanal statt drei Wege, alter Verweis nur wenn befüllt", async () => {
  apiMock.patch.mockReset();
  apiMock.patch.mockResolvedValue({ data: {} });
  const legacy = { ...BASE, twitch_channel: "lion", twitch_enabled: true };
  const { unmount } = render(<TournamentEditForm tournament={legacy} onSaved={() => {}} />);
  expect(await screen.findByTestId("tr-edit-stream-platform")).toHaveValue("twitch");
  expect(screen.getByTestId("tr-edit-stream-url")).toHaveValue("lion");
  expect(screen.getByTestId("tr-edit-stream-embed")).toBeChecked();
  expect(screen.queryByTestId("tr-edit-stream")).toBeNull();
  expect(screen.queryByTestId("tr-edit-twitch")).toBeNull();
  fireEvent.change(screen.getByTestId("tr-edit-title"), { target: { value: "Probe-Cup 2" } });
  fireEvent.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-1", { title: "Probe-Cup 2" }));
  fireEvent.change(screen.getByTestId("tr-edit-stream-url"), { target: { value: "lion_tv" } });
  fireEvent.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenLastCalledWith("/tournaments/t-1", expect.objectContaining({
    stream_url: "https://www.twitch.tv/lion_tv", twitch_channel: "lion_tv",
  })));
  unmount();
  render(<TournamentEditForm tournament={{ ...BASE, stream_link: "https://example.org/stream" }} onSaved={() => {}} />);
  expect(await screen.findByTestId("tr-edit-stream")).toHaveValue("https://example.org/stream");
});

// Paket D (#2262): Nur noch die Staffel-Seite zeigt das Formular einer Staffel - „Aus der Season“ steht dort als eigener Abschnitt
// (StaffelSeasonValues), das Formular selbst nur, was die Staffel ändern darf.
test("Staffel: „Aus der Season“ nur lesend mit Weg zur Season", async () => {
  render(<MemoryRouter><StaffelSeasonValues tournament={STAFFEL} /></MemoryRouter>);
  const values = await screen.findByTestId("tr-edit-season-values");
  expect(values).toHaveTextContent("Aus der Season");
  expect(screen.getByTestId("tr-edit-season-bo")).toHaveTextContent("Best of 3");
  expect(screen.getByTestId("tr-edit-season-team-size")).toHaveTextContent("4");
  expect(screen.getByTestId("tr-edit-season-default-match")).toHaveTextContent("Sonntag · 20:00");
  expect(screen.getByTestId("tr-edit-season-rules")).toHaveTextContent("Fair spielen.");
  expect(within(values).getByRole("link", { name: "Season öffnen" })).toHaveAttribute("href", "/admin/leagues/seasons/s-1");
});

test("Staffel: Liga-fremde Felder fehlen, das Formular zeigt weder „Aus der Season“ noch „Vorschau neu mischen“", async () => {
  renderStaffel();
  await screen.findByTestId("tr-edit-title");
  expect(screen.queryByTestId("tr-edit-season-values")).toBeNull();
  for (const testId of ["tr-edit-start", "tr-edit-reg-from", "tr-edit-checkin-from", "tr-edit-discord-registration", "tr-edit-auto-start",
    "tr-edit-discord-skip", "tr-edit-team-size", "tr-edit-max", "tr-edit-min", "tr-edit-bo", "tr-edit-season-weight", "tr-edit-advancement",
    "tr-edit-matchday-days", "tr-edit-matchday-time", "tr-edit-rules", "tr-edit-prizes", "tr-edit-create-prizes", "tr-edit-award-1",
    "tr-edit-deadlines", "tr-edit-discord", "tr-edit-save-rebuild"]) {
    expect(screen.queryByTestId(testId)).toBeNull();
  }
  for (const label of ["Turnierstruktur", "Teilnahme", "Spiel", "Sichtbarkeit", "Austragung", "Ergebniserfassung", "Terminplanung", "Seeding"]) {
    expect(screen.queryByLabelText(label)).toBeNull();
  }
  expect(screen.queryByTestId("tr-edit-staffel-remix")).toBeNull();
  expect(screen.getByText("Banner der Staffel")).toBeInTheDocument();
});

test("Staffel: die Antwortfrist auf Terminvorschläge kommt seit #2106 aus der Season - nur lesend", async () => {
  apiMock.patch.mockResolvedValue({ data: {} });
  const { unmount } = render(<MemoryRouter><StaffelSeasonValues tournament={{ ...STAFFEL, match_schedule_response_hours: 24 }} /></MemoryRouter>);
  expect(await screen.findByTestId("tr-edit-season-response")).toHaveTextContent("24 Std.");
  unmount();
  renderStaffel({ ...STAFFEL, match_schedule_response_hours: 24 });
  await screen.findByTestId("tr-edit-title");
  expect(screen.queryByTestId("tr-edit-response-hours")).toBeNull();
  expect(screen.queryByTestId("tr-edit-staffel-matchdays")).toBeNull();
  fireEvent.change(screen.getByTestId("tr-edit-title"), { target: { value: "Staffel A (Probe)" } });
  fireEvent.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-s", { title: "Staffel A (Probe)" }));
});

test("Staffel: Liga-Wörter statt Turnier-Beispiel und kein Event-Satz - normale Turniere unverändert", async () => {
  const { unmount } = renderStaffel();
  await screen.findByTestId("tr-edit-title");
  expect(screen.getByTestId("tr-edit-format-label")).toHaveAttribute("placeholder", "z. B. Liga · Staffel A");
  expect(screen.queryByTestId("tr-edit-event")).toBeNull();
  unmount();
  render(<MemoryRouter><TournamentEditForm tournament={BASE} onSaved={() => {}} /></MemoryRouter>);
  await screen.findByTestId("tr-edit-title");
  expect(screen.getByTestId("tr-edit-format-label")).toHaveAttribute("placeholder", "z.B. Gamers Heaven F1 Heat");
  expect(screen.getByTestId("tr-edit-event")).toHaveTextContent("Gehört zu keinem Event");
});

test("Staffel nach dem Start: kein Neu-Mischen und kein „Struktur anwenden“", async () => {
  renderStaffel({ ...STAFFEL, status: "live" });
  await screen.findByTestId("tr-edit-title");
  expect(screen.queryByTestId("tr-edit-staffel-remix")).toBeNull();
  expect(screen.queryByTestId("tr-edit-save-rebuild")).toBeNull();
});
// Gewinne erst nach dem Ergebnis (#2123, TA23): vor „Beendet“ ist der Knopf gesperrt und sagt warum.
test("„Gewinne erzeugen“ erst ab Beendet", async () => {
  const prizes = [{ group: "overall", place: 1, label: "1. Platz", value: "Pokal" }];
  const { unmount } = render(<TournamentEditForm tournament={{ ...BASE, status: "live", prize_places: prizes }} onSaved={() => {}} />);
  expect(await screen.findByTestId("tr-edit-create-prizes")).toBeDisabled();
  expect(screen.getByTestId("tr-edit-create-prizes-hint")).toHaveTextContent("sobald das Turnier beendet ist");
  unmount();
  render(<TournamentEditForm tournament={{ ...BASE, status: "completed", prize_places: prizes }} onSaved={() => {}} />);
  expect(await screen.findByTestId("tr-edit-create-prizes")).toBeEnabled();
  expect(screen.getByTestId("tr-edit-create-prizes-hint")).toHaveTextContent("Sonderpreise vergebt ihr dort von Hand");
});

// Zeitfahren und Rennserie (#2111, TA6): ein bestehendes Turnier behält sein Format, darunter steht der Weg zu Fast Lap
// und Serien - es bekommt im Turnier keine Spiele.
test("Zeitfahren: das Format bleibt wählbar, mit Hinweis auf Fast Lap und Serien", async () => {
  render(<MemoryRouter><TournamentEditForm tournament={{ ...BASE, status: "draft", format: "time_trial" }} onSaved={() => {}} /></MemoryRouter>);
  const format = await screen.findByTestId("tr-edit-format");
  expect(format).toHaveValue("time_trial");
  expect(screen.getByTestId("tr-edit-format-hint")).toHaveTextContent("keine Spiele");
  expect(screen.getByRole("link", { name: "Fast Lap" })).toHaveAttribute("href", "/admin/f1");
  expect(screen.getByRole("link", { name: "Serien" })).toHaveAttribute("href", "/admin/reference-series");
  // Ohne Spiele kein Best of, keine Matchdauer und kein „Struktur anwenden“ (TA4).
  expect(screen.queryByTestId("tr-edit-bo")).toBeNull();
  expect(screen.queryByTestId("tr-edit-duration")).toBeNull();
  expect(screen.queryByTestId("tr-edit-save-rebuild")).toBeNull();
});

// Nur, was wirkt (#2111, TA4): Mindestpause nur, wo der Stationsplaner plant; in Läufen heißt „Best of“ „Runden je Lauf“;
// beim Schweizer System gibt es keinen Turnierbaum zum Vorausbauen.
test("Mindestpause nur vor Ort und hybrid, Runden je Lauf bei Mehrspieler, kein Struktur-Knopf beim Schweizer System", async () => {
  const { unmount } = render(<TournamentEditForm tournament={{ ...BASE, status: "draft", event_mode: "online" }} onSaved={() => {}} />);
  await screen.findByTestId("tr-edit-title");
  expect(screen.queryByTestId("tr-edit-break")).toBeNull();
  expect(screen.getByTestId("tr-edit-save-rebuild")).toBeInTheDocument();
  unmount();
  const second = render(<TournamentEditForm tournament={{ ...BASE, status: "draft", event_mode: "local", format: "ffa" }} onSaved={() => {}} />);
  expect(await screen.findByTestId("tr-edit-break")).toBeInTheDocument();
  expect(screen.getByTestId("tr-edit-bo")).toHaveAccessibleName(expect.stringContaining("Runden je Lauf"));
  second.unmount();
  render(<TournamentEditForm tournament={{ ...BASE, status: "draft", format: "swiss" }} onSaved={() => {}} />);
  await screen.findByTestId("tr-edit-title");
  expect(screen.queryByTestId("tr-edit-save-rebuild")).toBeNull();
  expect(screen.getByTestId("tr-edit-bo")).toHaveAccessibleName(/^Best of/);
});

// Setzliste (#2111, T3): „Ranking“ verhielt sich wie „Manuell“ - es steht als „Manuell“ da und geht unverändert nicht mit.
test("Setzliste: ein altes „Ranking“ steht als „Manuell“ da, ohne Ranking zur Wahl", async () => {
  apiMock.patch.mockReset();
  apiMock.patch.mockResolvedValue({ data: {} });
  render(<TournamentEditForm tournament={{ ...BASE, status: "draft", seeding_mode: "ranking" }} onSaved={() => {}} />);
  const seeding = await screen.findByTestId("tr-edit-seeding");
  expect(seeding).toHaveValue("manual");
  expect([...seeding.querySelectorAll("option")].map((option) => option.value)).toEqual(["random", "manual"]);
  fireEvent.change(screen.getByTestId("tr-edit-title"), { target: { value: "Probe-Cup 2" } });
  fireEvent.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-1", { title: "Probe-Cup 2" }));
});

// Automatisch live (#2111, W4): vor Ort startet die Turnierleitung selbst - der Schalter steht dort nur, solange er an ist.
test("Automatisch live/beendet: vor Ort nur, solange es an ist", async () => {
  const { unmount } = render(<TournamentEditForm tournament={{ ...BASE, event_mode: "local" }} onSaved={() => {}} />);
  await screen.findByTestId("tr-edit-title");
  expect(screen.queryByTestId("tr-edit-auto-start")).toBeNull();
  unmount();
  render(<TournamentEditForm tournament={{ ...BASE, event_mode: "local", auto_start_enabled: true }} onSaved={() => {}} />);
  expect(await screen.findByTestId("tr-edit-auto-start")).toBeChecked();
  expect(screen.getByTestId("tr-edit-auto-start").closest("label")).toHaveTextContent("besser ausschalten");
});

// Selbst-Check-in an der Station (#1654): nur vor Ort, Standard aus - eingeschaltet wird genau dieses Feld geschickt.
test("Selbst-Check-in an der Station: nur vor Ort, Standard aus", async () => {
  apiMock.patch.mockClear();
  apiMock.patch.mockResolvedValue({ data: {} });
  const { unmount } = render(<TournamentEditForm tournament={{ ...BASE, event_mode: "online" }} onSaved={() => {}} />);
  await screen.findByTestId("tr-edit-title");
  expect(screen.queryByTestId("tr-edit-station-checkin")).toBeNull();
  unmount();
  render(<TournamentEditForm tournament={{ ...BASE, event_mode: "local" }} onSaved={() => {}} />);
  const toggle = await screen.findByTestId("tr-edit-station-checkin");
  expect(toggle).not.toBeChecked();
  fireEvent.click(toggle);
  fireEvent.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-1", { station_self_checkin: true }));
});

// Schweizer System und Gleichstand (#1559): die Einstellungen stehen im Abschnitt Struktur beim passenden Format. Ohne
// gespeicherte Einstellung zeigt das Formular den bisherigen Stand und schickt nichts, solange niemand etwas ändert.
test("Schweizer System: Abschlussregel, automatische Runde und Reihenfolge - geschickt wird erst nach einer Änderung", async () => {
  apiMock.patch.mockClear();
  apiMock.patch.mockResolvedValue({ data: {} });
  render(<TournamentEditForm tournament={{ ...BASE, status: "draft", format: "swiss", max_participants: 16 }} onSaved={() => {}} />);
  const rule = await screen.findByTestId("tr-edit-swiss-end-rule");
  // Wie bisher: kein festes Ende, von Hand, Buchholz vor Siegen.
  expect(rule).toHaveValue("manual");
  expect(screen.getByTestId("tr-edit-swiss-auto")).not.toBeChecked();
  expect(screen.getByTestId("tr-edit-swiss-tiebreaker-buchholz")).toBeChecked();
  expect(screen.getByTestId("tr-edit-swiss-tiebreaker-median_buchholz")).not.toBeChecked();
  expect(screen.queryByTestId("tr-edit-swiss-rounds")).toBeNull();
  expect(screen.queryByTestId("tr-edit-table-settings")).toBeNull();

  fireEvent.change(rule, { target: { value: "rounds" } });
  expect(screen.getByTestId("tr-edit-swiss-rounds")).toHaveAccessibleDescription(expect.stringContaining("bei 16 Teilnehmern 4"));
  fireEvent.change(screen.getByTestId("tr-edit-swiss-rounds"), { target: { value: "5" } });
  fireEvent.change(screen.getByTestId("tr-edit-swiss-top-n"), { target: { value: "8" } });
  fireEvent.click(screen.getByTestId("tr-edit-swiss-auto"));
  fireEvent.click(screen.getByTestId("tr-edit-swiss-tiebreaker-median_buchholz"));
  fireEvent.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledTimes(1));
  expect(apiMock.patch.mock.calls[0][1]).toEqual({ swiss_settings: {
    end_rule: "rounds", rounds: 5, top_n: 8, wins_to_advance: 3, losses_to_exit: 3, auto_next_round: true,
    tiebreakers: ["buchholz", "wins", "median_buchholz"],
  } });
});

test("Schweizer System: Siege und Niederlagen haben eigene Felder, Unsinn wird vor dem Speichern gemeldet", async () => {
  const { toast } = await import("sonner");
  apiMock.patch.mockClear();
  render(<TournamentEditForm tournament={{ ...BASE, status: "draft", format: "swiss",
    swiss_settings: { end_rule: "wins_losses", wins_to_advance: 3, losses_to_exit: 3, auto_next_round: true, tiebreakers: ["median_buchholz"] } }} onSaved={() => {}} />);
  const wins = await screen.findByTestId("tr-edit-swiss-wins");
  expect(wins).toHaveValue(3);
  expect(screen.getByTestId("tr-edit-swiss-losses")).toHaveValue(3);
  expect(screen.getByTestId("tr-edit-swiss-auto")).toBeChecked();
  expect(screen.queryByTestId("tr-edit-swiss-rounds")).toBeNull();
  fireEvent.change(wins, { target: { value: "0" } });
  fireEvent.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(toast.error).toHaveBeenCalledWith(expect.stringMatching(/Siege zum Weiterkommen/)));
  expect(apiMock.patch).not.toHaveBeenCalled();
});

test("Gruppenphase und Jeder gegen jeden: Reihenfolge bei Punktgleichheit mit direktem Vergleich - in der Staffel nicht", async () => {
  apiMock.patch.mockClear();
  apiMock.patch.mockResolvedValue({ data: {} });
  const { unmount } = render(<TournamentEditForm tournament={{ ...BASE, status: "draft", format: "groups" }} onSaved={() => {}} />);
  // Wie bisher: Siege, dann Differenz.
  expect(await screen.findByTestId("tr-edit-table-tiebreaker-wins")).toBeChecked();
  expect(screen.getByTestId("tr-edit-table-tiebreaker-score_diff")).toBeChecked();
  expect(screen.getByTestId("tr-edit-table-tiebreaker-head_to_head")).not.toBeChecked();
  expect(screen.queryByTestId("tr-edit-swiss-settings")).toBeNull();
  fireEvent.click(screen.getByTestId("tr-edit-table-tiebreaker-head_to_head"));
  fireEvent.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledTimes(1));
  expect(apiMock.patch.mock.calls[0][1]).toEqual({ table_tiebreakers: ["wins", "score_diff", "head_to_head"] });
  unmount();

  renderStaffel();
  await screen.findByTestId("tr-edit-title");
  expect(screen.queryByTestId("tr-edit-table-settings")).toBeNull();
});
