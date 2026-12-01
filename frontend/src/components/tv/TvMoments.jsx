import { useEffect, useState } from "react";
import { animate } from "framer-motion";
import { useTv } from "./TvScreen";
import { Trophy } from "lucide-react";
import { resolveMediaUrl } from "@/lib/api";
import { initials } from "@/lib/slotSource";
import { formatBracketSection, matchRoundLabel } from "@/lib/tournamentLabels";
import { matchName } from "@/lib/tvLive";
import { advancementsOf, outcomeLabel, rankingOf } from "@/lib/tvTravel";
import { isDuelMatch } from "@/lib/tvGrid";
import { MOTION } from "@/lib/motion";
import { RewardArt } from "@/components/tls/rewards/RewardArt";
import { PODIUM_STAGE, podiumArt, podiumLine, podiumPlaces } from "@/lib/tvPodium";

// Die Momente über dem Turnierbaum (#1116, #1118, #1119): „Jetzt live“, das Ergebnis groß (aus 5 Metern lesbar, etwa
// 3 Sekunden), die Sammelkarte für mehr als drei Ergebnisse auf einmal und die Siegerkarte. Alle Größen hängen an der
// TV-Schrift (tv.css) und halten die Untergrenze; ohne Bewegung erscheinen und verschwinden sie ohne Gleiten.

export function nameOfRegistration(registrations = []) {
  const byId = new Map((registrations || []).map((reg) => [reg.id, reg]));
  return (registrationId) => {
    const reg = byId.get(registrationId);
    return reg?.display_name || reg?.user?.display_name || reg?.ingame_name || "";
  };
}

export function avatarOfRegistration(registrations = []) {
  const byId = new Map((registrations || []).map((reg) => [reg.id, reg]));
  return (registrationId) => {
    const reg = byId.get(registrationId);
    return reg?.user?.avatar_url || reg?.avatar_url || "";
  };
}

function Avatar({ name, avatar, className = "" }) {
  return (
    <span className={`tv-mavatar ${className}`} aria-hidden="true">
      {avatar ? <img src={resolveMediaUrl(avatar)} alt="" /> : initials(name)}
    </span>
  );
}

// Zahlen zählen hoch (#1564): so lange wie die langsame Stufe plus etwas, ausfedernd - erst nach dem Einblenden der Zeile.
const COUNT_MS = 900;
const COUNT_DELAY_MS = 350;
const ROW_STAGGER_S = 0.09;

/** Eine Zahl, die einmal von 0 hochzählt (framer-motion `animate`, nur Text). Ohne Bewegung steht sie sofort da. */
function CountUp({ value, suffix = "", index = 0, testId }) {
  const { motionOn } = useTv();
  const target = Number(value);
  const counts = motionOn && Number.isFinite(target) && target > 0;
  const [shown, setShown] = useState(counts ? 0 : target);
  useEffect(() => {
    if (!counts) {
      setShown(target);
      return undefined;
    }
    const controls = animate(0, target, {
      duration: COUNT_MS / 1000,
      delay: COUNT_DELAY_MS / 1000 + index * ROW_STAGGER_S,
      ease: [...MOTION.ease],
      onUpdate: (latest) => setShown(Math.round(latest)),
    });
    return () => controls.stop();
  }, [counts, target, index]);
  const text = Number.isFinite(target) ? shown : value;
  return <span className="tv-result__score font-display" data-testid={testId} data-count={counts ? "up" : undefined}>{text}{suffix}</span>;
}

const TAG_KICKER = { walkover: "Kampflos", corrected: "Korrigiert" };
const TAG_TITLE = { walkover: "kampflos entschieden", corrected: "korrigiert" };

/** „Ergebnis · Winner Bracket · Viertelfinale“ - kampflos und korrigiert sagen es vorn (#1564). */
function resultKicker(match, tag) {
  return [TAG_KICKER[tag] || "Ergebnis", formatBracketSection(match.section), matchRoundLabel(match)].filter(Boolean).join(" · ");
}

/** Ein Ergebnis groß über dem Baum: Spiel, Plätze mit Punkten, wer weiterkommt. `tag`: „walkover“ oder „corrected“. */
export function TvResultCard({ match, matches, registrations, lastStage = true, table = false, tag = "" }) {
  const nameOf = nameOfRegistration(registrations);
  const avatarOf = avatarOfRegistration(registrations);
  const outcomes = advancementsOf(match, matches, { lastStage, table });
  const duel = isDuelMatch(match);
  return (
    <div className="tv-moment tv-result" role="status" data-testid="tv-result-card" data-match={match.id} data-tag={tag || undefined}>
      <div className="tv-kicker tv-t-info">{resultKicker(match, tag)}</div>
      <div className="tv-result__title tv-t-title font-heading">{matchName(match)} {TAG_TITLE[tag] || "entschieden"}</div>
      <div className="tv-result__rows">
        {outcomes.map((entry, index) => {
          const label = outcomeLabel(entry);
          const name = nameOf(entry.registrationId);
          return (
            // Gestaffelt (#1564): Platz für Platz, 90 ms Versatz.
            <div key={entry.registrationId} className={`tv-result__row tv-result__row--${entry.kind}`} data-testid={`tv-result-row-${entry.registrationId}`} style={{ "--tv-i": index }}>
              <span className="tv-result__place font-display">{entry.rank}.</span>
              <Avatar name={name} avatar={avatarOf(entry.registrationId)} className="tv-result__avatar" />
              <span className="tv-result__name" data-tv-name="1">{name}</span>
              {entry.score !== null && entry.score !== undefined
                ? <CountUp value={entry.score} suffix={duel ? "" : " Pkt."} index={index} testId={`tv-result-score-${entry.registrationId}`} />
                : <span />}
              {label ? <span className={`tv-chip tv-chip--${entry.kind}`}>{label}</span> : <span />}
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** Mehr als drei Ergebnisse auf einmal: eine Karte, je Spiel eine Zeile mit den Weiterkommern. */
export function TvCollectiveCard({ matches: shown, allMatches, registrations, isLastStage = () => true, isTable = () => false, max = 8 }) {
  const nameOf = nameOfRegistration(registrations);
  const list = shown.slice(0, max);
  const hidden = shown.length - list.length;
  return (
    <div className="tv-moment tv-result tv-result--many" role="status" data-testid="tv-collective-card">
      <div className="tv-kicker tv-t-info">Ergebnisse</div>
      <div className="tv-result__title tv-t-title font-heading">{shown.length} Spiele entschieden</div>
      <div className="tv-result__many">
        {list.map((match) => {
          const outcomes = advancementsOf(match, allMatches, { lastStage: isLastStage(match), table: isTable(match) });
          const ranking = rankingOf(match);
          const duel = isDuelMatch(match);
          const forward = outcomes.filter((entry) => entry.kind === "win" || (entry.kind === "place" && entry.place === 1));
          const text = duel && ranking.length >= 2
            ? `${nameOf(ranking[0].registration_id)} ${ranking[0].score ?? ""} : ${ranking[1].score ?? ""} ${nameOf(ranking[1].registration_id)}`.replace(/\s+/g, " ")
            : (forward.length ? forward : outcomes.slice(0, 1)).map((entry) => nameOf(entry.registrationId)).join(", ");
          const label = forward.length && !duel ? outcomeLabel(forward[0]) : "";
          return (
            <div key={match.id} className="tv-result__line" data-testid={`tv-collective-${match.id}`}>
              <span className="tv-result__match tv-t-info">{matchName(match)}</span>
              <span className="tv-result__who" data-tv-name="1">{text}</span>
              {label ? <span className="tv-chip tv-chip--win">{label}</span> : <span />}
            </div>
          );
        })}
        {hidden > 0 ? <div className="tv-result__more tv-t-info">+ {hidden} weitere</div> : null}
      </div>
    </div>
  );
}

/**
 * „Jetzt live: Spiel B an PC 5“ - oben mittig über dem Baum, solange der Moment läuft. Seit #1564 auch für die anderen
 * Ereignisse (`kind` „event“: Auslosung, zusammengelegt, entfällt) - ohne Live-Punkt; `note` leuchtet kurz (die Station,
 * die frei wird). `kind` „ready“ (#1634): „Auslosung bereit · 8 Namen“ in Gold - steht, bis gelost ist.
 */
export function TvLiveBanner({ text, kind = "live", note = "", leaving = false }) {
  const live = kind === "live";
  return (
    <div className={`tv-live-banner tv-t-info ${live ? "" : "tv-live-banner--event"} ${kind === "ready" ? "tv-live-banner--ready" : ""}`} role="status" data-testid="tv-live-banner" data-kind={kind} data-leaving={leaving ? "1" : undefined}>
      {live ? <span className="tv-live-dot-tv tv-live-dot" aria-hidden="true" /> : <span className="tv-live-banner__mark" aria-hidden="true" />}
      <span>{live ? `Jetzt live: ${text}` : text}</span>
      {note ? <span className="tv-live-banner__note" data-testid="tv-freed">{note}</span> : null}
    </div>
  );
}

function championSubline(champion, tournamentTitle) {
  // Aus der Tabelle (#2121): es gibt kein Finale - der Sieger steht auf Platz 1.
  return [tournamentTitle, champion.viaLoser ? "über das Loser Bracket zurückgekommen" : "", champion.fromTable ? "Platz 1 der Tabelle" : ""].filter(Boolean).join(" · ");
}

/**
 * Die Siegerkarte: groß in der Mitte (Bild, Name, Turnier, Platz 2 und 3 klein dazu) oder geparkt - dann klein in einer
 * freien Ecke oder in der Kopfleiste, ohne einen Namen zu verdecken. Auch geparkt hält jede Schrift die Untergrenze.
 */
// Podest beim Saisonabschluss (#2410): Platz 3, 2 und 1 steigen nacheinander auf, je Platz hebt sich die Belohnung an, ihr Glanz zieht
// nach und die Kante leuchtet kurz auf - zuletzt kommt der Meister. Wann was kommt, steht als `--tv-league-podium-at` am Platz (tv.css);
// nur Verschieben und Deckkraft. Mit „Bewegung aus“ bzw. „Bewegung reduzieren“ steht sofort das Endbild.
const PODIUM_AT = { 3: "0.3s", 2: "0.75s", 1: "1.2s" };

/**
 * Lange Meisternamen eine Stufe kleiner, sehr lange zwei, überlange drei - so passt der Name in zwei Zeilen und das
 * Podest bleibt im Bild, ohne dass der Name mit „…“ endet (#1314, tv.css).
 */
export function heroFit(name) {
  const length = String(name || "").length;
  return length > 44 ? "micro" : length > 26 ? "tiny" : length > 14 ? "small" : undefined;
}

/** Teamname am Podest (#1314): lang eine Stufe kleiner (`.tv-t-name[data-fit="small"]`), statt nach zwei Zeilen „…“. */
export function podiumNameFit(name) {
  return String(name || "").length > 22 ? "small" : undefined;
}

function TvChampionPodium({ champion, places, podium, registrations, testId }) {
  const { motionOn } = useTv();
  const nameOf = nameOfRegistration(registrations);
  const avatarOf = avatarOfRegistration(registrations);
  const name = nameOf(champion.winnerId);
  const play = motionOn ? "run" : undefined;
  const line = podiumLine(podium);
  const stage = PODIUM_STAGE.map((rank) => places.find((place) => place.rank === rank)).filter(Boolean);
  return (
    <div className="tv-moment tv-champion tv-league-podium" role="status" data-testid={testId} data-podium="1">
      <div className="tv-champion__top tv-t-info">
        <span className="tv-champion__cup-shine" aria-hidden="true"><Trophy className="tv-icon tv-champion__trophy" /></span> Meister
      </div>
      {line ? <div className="tv-league-podium__line tv-t-info" data-testid="tv-podium-line">{line}</div> : null}
      <div className="tv-league-podium__winner" data-testid="tv-podium-winner">
        <Avatar name={name} avatar={avatarOf(champion.winnerId)} className="tv-league-podium__photo" />
        <div className="tv-champion__big font-heading" data-tv-name="1" data-fit={heroFit(name)}>{name}</div>
      </div>
      <div className="tv-league-podium__stage" aria-label="Podest">
        {stage.map((place) => {
          const rewards = [place.main, ...place.extras].filter(Boolean);
          return (
            <div key={place.rank} className="tv-league-podium__col" data-place={place.rank} style={{ "--tv-league-podium-at": PODIUM_AT[place.rank] }}
              data-testid={`tv-podium-place-${place.rank}`}>
              <div className="tv-league-podium__arts">
                {place.main ? (
                  <span className="tv-league-podium__main">
                    <RewardArt reward={podiumArt(place.main, podium)} size="lg" play={play} testId={`tv-podium-art-${place.main.id}`} />
                  </span>
                ) : null}
                {place.extras.length ? (
                  <span className="tv-league-podium__extras">
                    {place.extras.map((reward, index) => (
                      <RewardArt key={reward.id} reward={podiumArt(reward, podium)} size="sm" play={play} index={index + 1} testId={`tv-podium-art-${reward.id}`} />
                    ))}
                  </span>
                ) : null}
              </div>
              <div className="tv-league-podium__team tv-t-name" data-tv-name="1" data-fit={podiumNameFit(nameOf(place.registrationId))}>{nameOf(place.registrationId)}</div>
              {rewards.length ? (
                <div className="tv-league-podium__rewards tv-t-meta">
                  {rewards.map((reward) => reward.name).join(" · ")}{place.more ? ` · +${place.more}` : ""}
                </div>
              ) : null}
              <div className="tv-league-podium__clip" aria-hidden="true">
                <div className="tv-league-podium__block"><span className="tv-league-podium__rank font-display">{place.rank}</span></div>
              </div>
            </div>
          );
        })}
        <span className="tv-league-podium__floor" aria-hidden="true" />
      </div>
    </div>
  );
}

export function TvChampionCard({ champion, registrations, tournamentTitle = "", parked = false, spot = "", testId = "tv-champion", podium = null }) {
  const nameOf = nameOfRegistration(registrations);
  const avatarOf = avatarOfRegistration(registrations);
  const name = nameOf(champion.winnerId);
  const others = champion.podium.filter((entry) => entry.rank > 1);
  // Saisonabschluss mit Belohnungen (#2410): das Podest. Ohne Belohnung auf Platz 1 bis 3 bleibt die Karte, wie sie war.
  const places = parked ? null : podiumPlaces(champion, podium);
  if (places) return <TvChampionPodium champion={champion} places={places} podium={podium} registrations={registrations} testId={testId} />;
  if (parked) {
    return (
      <div className={`tv-champion tv-champion--parked ${spot ? `tv-champion--${spot}` : ""}`} data-testid={testId} data-spot={spot || undefined}>
        <Trophy className="tv-icon tv-gold tv-champion__cup" aria-hidden="true" />
        <Avatar name={name} avatar={avatarOf(champion.winnerId)} className="tv-champion__avatar" />
        <span className="tv-champion__text">
          <span className="tv-kicker tv-t-meta tv-gold">Champion</span>
          <span className="tv-t-name tv-champion__name" data-tv-name="1">{name}</span>
        </span>
      </div>
    );
  }
  return (
    <div className="tv-moment tv-champion" role="status" data-testid={testId}>
      <div className="tv-champion__top tv-t-info">
        {/* Der Pokal glänzt einmal (#1564) - ein Lichtstreif, nur Verschieben. */}
        <span className="tv-champion__cup-shine" aria-hidden="true"><Trophy className="tv-icon tv-champion__trophy" /></span> Champion
      </div>
      <Avatar name={name} avatar={avatarOf(champion.winnerId)} className="tv-champion__photo" />
      <div className="tv-champion__big font-heading" data-tv-name="1">{name}</div>
      <div className="tv-champion__sub tv-t-info">{championSubline(champion, tournamentTitle)}</div>
      {others.length ? (
        <div className="tv-champion__podium tv-t-info">
          {others.map((entry) => <span key={entry.rank}>Platz {entry.rank}: <span data-tv-name="1">{nameOf(entry.registrationId)}</span></span>)}
        </div>
      ) : null}
    </div>
  );
}
