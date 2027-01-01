import { Ionicons } from "@expo/vector-icons";
import React, { useEffect, useRef, useState } from "react";
import { Alert, StyleSheet, View } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withSequence, withTiming } from "react-native-reanimated";
import { api } from "../lib/api";
import { idSegment } from "../lib/apiIds";
import {
  answered, euro, forgetTaps, listChip, needsAdminHint, normalizeTally, payChip, paymentLine, refusedByServer, stockHint, sumLine, tallyError,
  tapFor, windowNotice, type EventTally, type TallyDrink, type TallyMark, type TallyPayment, type TapStore,
} from "../lib/eventTally";
import { formatWhen } from "../lib/format";
import { colors, motion, radius, roles, surfaces, typeScale } from "../theme";
import { Button } from "./Button";
import { Card } from "./Card";
import { MediaImage } from "./MediaImage";
import { Glow, Press, StaggerIn, tapFeedback, useReduceMotion } from "./motion";
import { StatusBadge } from "./StatusBadge";
import { TallyCash } from "./TallyCash";
import { Body, Heading, Muted } from "./Text";

// Getränke-Strichliste am Event (#2616) in der App - wie im Web (components/tls/EventTally.jsx): die Getränke mit Preis
// für alle; wer angemeldet ist, setzt hier seine Striche selbst, sieht seine Summe mit „offen“/„bezahlt“ und nimmt eigene,
// am Handy gesetzte Striche zurück, bis die Liste abgeschlossen ist. Bezahlt wird vor Ort. Fremde Summen stehen nirgends.
// Jeder Tipp trägt eine Kennung (`tap_id`): ein Doppeltipp oder ein schneller zweiter Versuch zählt einmal. Außerhalb des
// Zeitfensters (zwei Stunden vor Beginn bis zwölf nach dem Ende) steht der Satz des Servers statt der Knöpfe.
// Getränkebilder (#2634): Bild, wenn der Server eins nennt, sonst ein Glas.
// Bestand (#2655): ab 5 Stück „Nur noch X“, bei 0 der schräge Stempel „Ausverkauft“ über dem Preis - die Kachel nimmt dann
// keinen Tipp. Wird ein Getränk zwischen Laden und Tippen leer, antwortet der Server mit 409, und die Karte lädt neu.
// Bewegung (Detail-Runde): die Kacheln steigen gestaffelt auf und geben beim Drücken nach; ein angekommener Strich lässt
// seine Kachel einmal aufleuchten, die Summe hebt sich kurz an und leuchtet grün, der neue Strich oben in der Liste
// leuchtet mit - dazu ein leichter Stoß (Schalter „Vibration“). „Bewegung reduzieren“: alles steht sofort, nur die Zahl ändert sich.
// Selbst einzahlen (#3317, wie im Web): „Geld eingeworfen?“ klappt passend, feste Beträge und einen eigenen Betrag auf. Mehr
// als offen wird Guthaben. Eigene Zahlungen stehen unter den Strichen; was am Handy eingetragen wurde, lässt sich zurücknehmen.

const EASE_OUT = Easing.bezier(motion.ease[0], motion.ease[1], motion.ease[2], motion.ease[3]);

type Props = {
  eventId: string;
  tally: unknown;
  signedIn: boolean;
  onSignIn: () => void;
  /** Zugang aus einem persönlichen Link (#2615) - wie bei den Abstimmungen mitgeschickt. */
  access?: string;
  /** Nur für Tests: die Uhr für „vor 5 Min.“. */
  now?: Date;
};

type Message = { text: string; ok: boolean } | null;

/** Die Strichliste eines Events - nichts, wenn das Event keine hat. */
export function EventTallyCard({ eventId, tally: raw, signedIn, onSignIn, access = "", now }: Props) {
  const [tally, setTally] = useState<EventTally | null>(() => normalizeTally(raw));
  useEffect(() => { setTally(normalizeTally(raw)); }, [raw]);
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState<Message>(null);
  // Was zuletzt angekommen ist: lässt Kachel, Summe und den neuen Strich einmal aufleuchten.
  const [landed, setLanded] = useState<{ drink: string; mark: string; at: number } | null>(null);
  const [bump, setBump] = useState(0);
  const [cashOpen, setCashOpen] = useState(false);
  // Eine Kennung je Getränk, bis der Strich angekommen ist (wie im Web).
  const pending = useRef<TapStore>({});
  if (!tally) return null;

  const base = `/events/${idSegment(eventId)}/tally`;
  const config = access ? { params: { access } } : undefined;
  const own = tally.own;
  const chip = listChip(tally.status);
  const pay = own ? payChip(own) : null;
  const notice = windowNotice(tally);

  // Ist die Liste inzwischen zu (409: Zeitfenster vorbei, abgeschlossen), einmal den Stand holen - dann verschwinden die
  // Knöpfe, und der Satz des Servers steht da.
  const refresh = async () => {
    try {
      const { data } = await api.get(base, config);
      const next = normalizeTally(data);
      if (next) setTally(next);
    } catch {
      // Bleibt der alte Stand, steht wenigstens die Meldung da.
    }
  };

  const tap = async (drink: TallyDrink) => {
    if (busy) return;
    const tapId = tapFor(pending.current, drink.id);
    setBusy(drink.id);
    setMessage(null);
    try {
      const { data } = await api.post<{ mark?: { id?: string }; duplicate?: boolean; tally?: unknown }>(`${base}/marks`, { drink_id: drink.id, tap_id: tapId }, config);
      forgetTaps(pending.current, drink.id);
      const next = normalizeTally(data?.tally);
      if (next) setTally(next);
      if (data?.duplicate) {
        // Der Tipp war schon angekommen (Antwort ging vorher verloren) - kein zweiter Strich.
        setMessage({ ok: true, text: `${drink.name} war schon eingetragen.` });
        return;
      }
      setLanded({ drink: drink.id, mark: String(data?.mark?.id || ""), at: Date.now() });
      setBump((value) => value + 1);
      // Der Stoß im selben Moment, in dem Kachel und Summe aufleuchten.
      tapFeedback();
      setMessage({ ok: true, text: `${drink.name} eingetragen.` });
    } catch (err) {
      // Mit Antwort des Servers ist der Tipp entschieden - der nächste ist ein neuer. Ohne Verbindung gilt die Kennung
      // noch eine Minute: ein schneller zweiter Versuch zählt einmal, ein späterer Tipp ist ein neuer Strich.
      if (answered(err)) forgetTaps(pending.current, drink.id);
      setMessage({ ok: false, text: tallyError(err, "Der Strich ist nicht angekommen – bitte noch einmal tippen.") });
      if ((err as { response?: { status?: number } })?.response?.status === 409) await refresh();
    } finally {
      setBusy("");
    }
  };

  const revoke = async (mark: TallyMark) => {
    setBusy(`revoke-${mark.id}`);
    setMessage(null);
    try {
      const { data } = await api.post<{ tally?: unknown }>(`${base}/marks/${idSegment(mark.id)}/revoke`, {}, config);
      const next = normalizeTally(data?.tally);
      if (next) setTally(next);
      setBump((value) => value + 1);
      setMessage({ ok: true, text: "Strich zurückgenommen." });
    } catch (err) {
      setMessage({ ok: false, text: tallyError(err, "Zurücknehmen hat nicht geklappt – bitte noch einmal versuchen.") });
      if ((err as { response?: { status?: number } })?.response?.status === 409) await refresh();
    } finally {
      setBusy("");
    }
  };

  const payIn = async (amount: number): Promise<boolean> => {
    if (busy) return false;
    const slot = `cash|${amount}`;
    const tapId = tapFor(pending.current, slot);
    setBusy(slot);
    setMessage(null);
    try {
      const { data } = await api.post<{ duplicate?: boolean; tally?: unknown }>(`${base}/payments`, { cents: amount, tap_id: tapId }, config);
      forgetTaps(pending.current, slot);
      const next = normalizeTally(data?.tally);
      if (next) setTally(next);
      if (data?.duplicate) {
        setMessage({ ok: true, text: `${euro(amount)} waren schon eingetragen.` });
        return true;
      }
      setBump((value) => value + 1);
      tapFeedback();
      setMessage({ ok: true, text: `${euro(amount)} eingetragen, danke!` });
      return true;
    } catch (err) {
      // Nur eine klare Absage entscheidet: bei einer Störung kann die Zahlung schon gebucht sein - derselbe Betrag gleich
      // noch einmal trägt dann dieselbe Kennung und zählt einmal.
      if (refusedByServer(err)) forgetTaps(pending.current, slot);
      setMessage({ ok: false, text: tallyError(err, "Der Betrag ist vielleicht nicht angekommen – bitte denselben Betrag noch einmal tippen.") });
      if ((err as { response?: { status?: number } })?.response?.status === 409) await refresh();
      return false;
    } finally {
      setBusy("");
    }
  };

  const revokePayment = async (payment: TallyPayment) => {
    setBusy(`revoke-pay-${payment.id}`);
    setMessage(null);
    try {
      const { data } = await api.post<{ tally?: unknown }>(`${base}/payments/${idSegment(payment.id)}/revoke`, {}, config);
      const next = normalizeTally(data?.tally);
      if (next) setTally(next);
      setBump((value) => value + 1);
      setMessage({ ok: true, text: "Zahlung zurückgenommen." });
    } catch (err) {
      setMessage({ ok: false, text: tallyError(err, "Zurücknehmen hat nicht geklappt – bitte noch einmal versuchen.") });
      if ((err as { response?: { status?: number } })?.response?.status === 409) await refresh();
    } finally {
      setBusy("");
    }
  };

  const askRevokePayment = (payment: TallyPayment) => {
    Alert.alert(
      "Zahlung zurücknehmen?",
      `${euro(payment.cents)} zählen dann nicht mehr als bezahlt. Nimm das Geld auch wieder aus der Kassa.`,
      [
        { text: "Behalten", style: "cancel" },
        { text: "Zurücknehmen", onPress: () => { void revokePayment(payment); } },
      ],
    );
  };

  const askRevoke = (mark: TallyMark) => {
    const when = formatWhen(mark.created_at, { now: now || new Date() });
    Alert.alert(
      "Strich zurücknehmen?",
      `${mark.drink_name} (${euro(mark.price_cents)})${when ? ` von ${when}` : ""} kommt von deiner Liste.`,
      [
        { text: "Behalten", style: "cancel" },
        { text: "Zurücknehmen", onPress: () => { void revoke(mark); } },
      ],
    );
  };

  return (
    <Card style={styles.card} testID="event-tally">
      <View style={styles.titleRow}>
        <Ionicons name="beer-outline" size={18} color={roles.event} />
        <Heading style={styles.flex}>Getränke-Strichliste</Heading>
        <View testID="event-tally-status"><StatusBadge kind={chip.kind} label={chip.label} /></View>
      </View>
      <Muted>Bezahlt wird vor Ort in die Kassa. Deine Striche und deine Summe siehst nur du – am Terminal im Vereinsheim geht es auch.</Muted>

      {own && pay ? (
        <View style={styles.own} testID="event-tally-own">
          <Glow trigger={bump || undefined} tone="ok" peak={0.18} radius={radius.lg} />
          <View style={styles.flex}>
            <Muted style={styles.label}>Deine Summe</Muted>
            <Total value={euro(own.total_cents)} bump={bump} />
            <Muted testID="event-tally-sumline">{sumLine(own)}</Muted>
          </View>
          <View testID="event-tally-pay"><StatusBadge kind={pay.kind} variant={pay.variant} label={pay.label} /></View>
        </View>
      ) : null}

      {tally.drinks.length ? (
        <StaggerIn style={styles.drinks} itemStyle={styles.drinkItem} testID="event-tally-drinks">
          {tally.drinks.map((drink) => (
            <DrinkTile
              key={drink.id}
              drink={drink}
              canMark={tally.can_mark}
              busy={busy === drink.id}
              disabled={Boolean(busy)}
              flash={landed?.drink === drink.id ? landed.at : undefined}
              onTap={() => { void tap(drink); }}
            />
          ))}
        </StaggerIn>
      ) : (
        <Muted testID="event-tally-empty">Noch keine Getränke auf der Liste.</Muted>
      )}
      {tally.can_mark ? <Muted style={styles.quiet}>Tippen setzt einen Strich für dich.</Muted> : null}

      {tally.can_mark && own ? (
        <View style={styles.cash} testID="event-tally-cash">
          <Press
            onPress={() => setCashOpen((value) => !value)}
            accessibilityRole="button"
            accessibilityState={{ expanded: cashOpen }}
            style={styles.cashHead}
            testID="event-tally-cash-open"
          >
            <Ionicons name="cash-outline" size={20} color={roles.event} />
            <Body style={[styles.flex, styles.cashTitle]}>Geld eingeworfen? Hier eintragen</Body>
            <Ionicons name={cashOpen ? "chevron-up" : "chevron-down"} size={18} color={roles.quiet} />
          </Press>
          {cashOpen ? (
            <View style={styles.cashBody}>
              <Muted>Tipp an, wie viel du in die Kassa geworfen hast. Mehr als offen bleibt dein Guthaben.</Muted>
              <TallyCash balanceCents={own.balance_cents} busy={Boolean(busy)} onPay={payIn} testID="event-tally-pay-in" />
            </View>
          ) : null}
        </View>
      ) : null}

      {!tally.can_mark && tally.reason_text ? (
        <View style={styles.reason} testID="event-tally-reason">
          <Muted>{tally.reason_text}</Muted>
          {tally.reason === "login" && !signedIn ? (
            <Button compact variant="secondary" arrow={false} label="Anmelden" onPress={onSignIn} style={styles.start} testID="event-tally-sign-in" />
          ) : null}
        </View>
      ) : null}
      {tally.status === "closed" ? (
        <Muted testID="event-tally-closed">Die Liste ist abgeschlossen – neue Striche und Zurücknehmen gehen nicht mehr.</Muted>
      ) : null}
      {notice ? <Muted testID="event-tally-window">{notice}</Muted> : null}
      {needsAdminHint(tally) ? (
        <Muted style={styles.quiet} testID="event-tally-revoke-hint">Striche vom Terminal und von der Verwaltung korrigiert die Verwaltung.</Muted>
      ) : null}
      {message ? (
        <Muted style={message.ok ? styles.ok : styles.warn} accessibilityLiveRegion="polite" testID="event-tally-message">{message.text}</Muted>
      ) : null}

      {own?.marks.length ? (
        <View style={styles.marksBox}>
          <Muted style={styles.label}>Deine Striche</Muted>
          <View style={styles.marks} testID="event-tally-marks">
            {own.marks.map((mark, index) => (
              <MarkRow
                key={mark.id}
                mark={mark}
                first={index === 0}
                now={now}
                glow={landed?.mark === mark.id ? landed.at : undefined}
                busy={busy === `revoke-${mark.id}`}
                disabled={Boolean(busy)}
                onRevoke={() => askRevoke(mark)}
              />
            ))}
          </View>
        </View>
      ) : null}

      {own?.payments.length ? (
        <View style={styles.marksBox}>
          <Muted style={styles.label}>Deine Zahlungen</Muted>
          <View style={styles.marks} testID="event-tally-payments">
            {own.payments.map((payment, index) => (
              <PaymentRow
                key={payment.id}
                payment={payment}
                first={index === 0}
                now={now}
                busy={busy === `revoke-pay-${payment.id}`}
                disabled={Boolean(busy)}
                onRevoke={() => askRevokePayment(payment)}
              />
            ))}
          </View>
        </View>
      ) : null}
    </Card>
  );
}

/** Die Summe: hebt sich bei jeder Änderung kurz an (6 px, 1,06) und setzt sich wieder - nur Transform, UI-Thread. */
function Total({ value, bump }: { value: string; bump: number }) {
  const reduce = useReduceMotion();
  const lift = useSharedValue(0);
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    if (reduce) return;
    lift.set(withSequence(withTiming(1, { duration: motion.fast, easing: EASE_OUT }), withTiming(0, { duration: motion.mid, easing: EASE_OUT })));
  }, [bump, lift, reduce]);
  const animated = useAnimatedStyle(() => ({ transform: [{ translateY: -6 * lift.get() }, { scale: 1 + 0.06 * lift.get() }] }));
  return (
    <Animated.View style={[styles.totalBox, animated]}>
      <Body style={styles.total} testID="event-tally-total">{value}</Body>
    </Animated.View>
  );
}

/** Bild des Getränks (#2634) - ohne Bild oder wenn es nicht lädt, ein Glas. */
function DrinkImage({ uri, size }: { uri: string | null; size: number }) {
  const glass = (
    <View style={[styles.glass, { height: size, width: size }]} testID="event-tally-glass">
      <Ionicons name="beer-outline" size={Math.round(size * 0.55)} color={roles.quiet} />
    </View>
  );
  if (!uri) return glass;
  return <MediaImage uri={uri} fallback={glass} resizeMode="contain" style={[styles.image, { height: size, width: size }]} />;
}

function DrinkTile({ drink, canMark, busy, disabled, flash, onTap }: {
  drink: TallyDrink; canMark: boolean; busy: boolean; disabled: boolean; flash?: number; onTap: () => void;
}) {
  // Bestand (#2655): ab 5 „Nur noch X“, bei 0 der Stempel - dann nimmt die Kachel keinen Tipp.
  const stock = stockHint(drink);
  const body = (
    <>
      <Glow trigger={flash} tone="brand" peak={0.22} radius={radius.lg} />
      <View style={[styles.tileContent, stock.soldOut && styles.soldOutContent]}>
        <DrinkImage uri={drink.image_url} size={40} />
        <View style={styles.flex}>
          <Body style={[styles.drinkName, !canMark && styles.drinkNameQuiet]} numberOfLines={2}>{drink.name}</Body>
          {!stock.soldOut && stock.left !== null ? <Muted style={styles.left} testID={`event-tally-drink-left-${drink.id}`}>{stock.label}</Muted> : null}
        </View>
        <Muted style={styles.price}>{euro(drink.price_cents)}</Muted>
      </View>
      {stock.soldOut ? <SoldOutStamp testID={`event-tally-drink-stamp-${drink.id}`} /> : null}
    </>
  );
  if (stock.soldOut) {
    return (
      <View
        style={[styles.tile, !canMark && styles.tileStill]}
        accessible
        accessibilityLabel={`${drink.name}, ausverkauft`}
        accessibilityState={{ disabled: true }}
        testID={`event-tally-drink-${drink.id}`}
      >
        {body}
      </View>
    );
  }
  if (!canMark) {
    return <View style={[styles.tile, styles.tileStill]} testID={`event-tally-drink-${drink.id}`}>{body}</View>;
  }
  return (
    <Press
      onPress={onTap}
      disabled={disabled}
      scale={0.97}
      accessibilityRole="button"
      // Knapper Bestand (#2655) wird mit vorgelesen: „Mineralwasser, 2,00 €, Nur noch 3 – Strich setzen“.
      accessibilityLabel={`${drink.name}, ${euro(drink.price_cents)}${stock.label ? `, ${stock.label}` : ""} – Strich setzen`}
      accessibilityState={{ disabled, busy }}
      style={[styles.tile, disabled && !busy && styles.dim]}
      testID={`event-tally-drink-${drink.id}`}
    >
      {body}
    </Press>
  );
}

/**
 * Der schräge Stempel „Ausverkauft“ (#2655, wie SoldOutStamp im Web): liegt rechts über dem Preis, damit der Name lesbar
 * bleibt. Setzt einmal auf - 240 ms, von 1,32 über 0,96 auf 1, dabei blendet er ein; nur Transform und Deckkraft auf dem
 * UI-Thread. „Bewegung reduzieren“: er steht einfach da. Was er sagt, steht im Namen der Kachel - er selbst ist Bild.
 */
function SoldOutStamp({ testID }: { testID: string }) {
  const reduce = useReduceMotion();
  const [still] = useState(reduce);
  const scale = useSharedValue(still ? 1 : STAMP_FROM);
  const shown = useSharedValue(still ? 1 : 0);
  useEffect(() => {
    if (still) return;
    // 65 % der Zeit bis knapp unter die Endgröße (wie die Keyframes im Web), der Rest setzt sich.
    scale.set(withSequence(
      withTiming(STAMP_UNDER, { duration: Math.round(motion.mid * 0.65), easing: EASE_OUT }),
      withTiming(1, { duration: motion.mid - Math.round(motion.mid * 0.65), easing: EASE_OUT }),
    ));
    shown.set(withTiming(1, { duration: Math.round(motion.mid * 0.65), easing: EASE_OUT }));
    // Nur beim Erscheinen.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const animated = useAnimatedStyle(() => ({ opacity: shown.get(), transform: [{ rotate: STAMP_TURN }, { scale: scale.get() }] }));
  return (
    <View pointerEvents="none" style={styles.stampLayer} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <Animated.View style={[styles.stamp, animated]} testID={testID}>
        <Body style={styles.stampText}>AUSVERKAUFT</Body>
      </Animated.View>
    </View>
  );
}

const STAMP_TURN = "-12deg";
const STAMP_FROM = 1.32;
const STAMP_UNDER = 0.96;

function MarkRow({ mark, first, now, glow, busy, disabled, onRevoke }: {
  mark: TallyMark; first: boolean; now?: Date; glow?: number; busy: boolean; disabled: boolean; onRevoke: () => void;
}) {
  const when = formatWhen(mark.created_at, { now: now || new Date() });
  return (
    <View style={[styles.mark, !first && styles.markBorder]} testID={`event-tally-mark-${mark.id}`}>
      {/* Die neue Zeile kommt mit dem Strich erst ins Bild - `active`, damit sie schon beim ersten Zeichnen aufleuchtet. */}
      <Glow trigger={glow} active={glow !== undefined} tone="ok" peak={0.16} radius={0} testID={glow !== undefined ? `event-tally-mark-glow-${mark.id}` : undefined} />
      <DrinkImage uri={mark.drink_image_url} size={28} />
      <View style={styles.flex}>
        <Body style={styles.markText}>{mark.drink_name} · {euro(mark.price_cents)}</Body>
        <Muted style={styles.quiet}>{[when, mark.via_label].filter(Boolean).join(" · ")}</Muted>
      </View>
      {mark.can_revoke ? (
        <Button
          compact
          variant="secondary"
          icon="arrow-undo-outline"
          arrow={false}
          label="Zurück"
          accessibilityLabel={`${mark.drink_name} zurücknehmen`}
          onPress={onRevoke}
          disabled={disabled}
          busy={busy}
          testID={`event-tally-revoke-${mark.id}`}
        />
      ) : null}
    </View>
  );
}

function PaymentRow({ payment, first, now, busy, disabled, onRevoke }: {
  payment: TallyPayment; first: boolean; now?: Date; busy: boolean; disabled: boolean; onRevoke: () => void;
}) {
  const when = formatWhen(payment.paid_at, { now: now || new Date() });
  return (
    <View style={[styles.mark, !first && styles.markBorder]} testID={`event-tally-payment-${payment.id}`}>
      <Ionicons name="cash-outline" size={22} color={roles.quiet} />
      <View style={styles.flex}>
        <Body style={[styles.markText, styles.payText]}>{paymentLine(payment)}</Body>
        <Muted style={styles.quiet}>{[when, payment.kind ? "" : payment.via_label].filter(Boolean).join(" · ")}</Muted>
      </View>
      {payment.can_revoke ? (
        <Button
          compact
          variant="secondary"
          icon="arrow-undo-outline"
          arrow={false}
          label="Zurück"
          accessibilityLabel={`Zahlung über ${euro(payment.cents)} zurücknehmen`}
          onPress={onRevoke}
          disabled={disabled}
          busy={busy}
          testID={`event-tally-payment-revoke-${payment.id}`}
        />
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { gap: 12, marginHorizontal: 18 },
  titleRow: { alignItems: "center", flexDirection: "row", gap: 8 },
  flex: { flex: 1, gap: 2, minWidth: 0 },
  label: { fontSize: typeScale.label, fontWeight: "800", letterSpacing: 1, textTransform: "uppercase" },
  quiet: { color: roles.quiet },
  own: { alignItems: "center", backgroundColor: surfaces.s2, borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, flexDirection: "row", gap: 12, padding: 14 },
  totalBox: { alignSelf: "flex-start" },
  total: { color: colors.white, fontSize: 26, fontVariant: ["tabular-nums"], fontWeight: "900" },
  // Am Handy eine Spalte wie im Web: lange Namen („Mineralwasser“) bleiben ganz, die Kachel bleibt groß genug zum Tippen.
  drinks: { gap: 8 },
  drinkItem: { width: "100%" },
  tile: { alignItems: "center", backgroundColor: "rgba(255,255,255,0.04)", borderColor: "rgba(255,255,255,0.14)", borderRadius: radius.lg, borderWidth: 1, flexDirection: "row", gap: 10, minHeight: 60, paddingHorizontal: 10, paddingVertical: 8 },
  tileStill: { backgroundColor: "transparent", borderColor: colors.border },
  tileContent: { alignItems: "center", flex: 1, flexDirection: "row", gap: 10, minWidth: 0 },
  // Ausverkauft (#2655): alles außer dem Stempel tritt zurück, wie im Web (0,42).
  soldOutContent: { opacity: 0.42 },
  left: { color: roles.warn, fontVariant: ["tabular-nums"], fontWeight: "700" },
  stampLayer: { alignItems: "flex-end", bottom: 0, justifyContent: "center", left: 0, paddingRight: 10, position: "absolute", right: 0, top: 0 },
  stamp: { backgroundColor: "rgba(8,10,14,0.72)", borderColor: roles.warn, borderRadius: 6, borderWidth: 2, paddingHorizontal: 9, paddingVertical: 4 },
  stampText: { color: roles.warn, fontSize: 12, fontWeight: "800", letterSpacing: 1.4, lineHeight: 14 },
  dim: { opacity: 0.45 },
  glass: { alignItems: "center", backgroundColor: "rgba(255,255,255,0.05)", borderRadius: radius.lg, justifyContent: "center" },
  image: { backgroundColor: "rgba(255,255,255,0.05)", borderRadius: radius.lg },
  drinkName: { color: colors.white, flex: 1, fontWeight: "800", minWidth: 0 },
  drinkNameQuiet: { color: "rgba(255,255,255,0.85)", fontWeight: "700" },
  price: { color: "rgba(255,255,255,0.7)", fontVariant: ["tabular-nums"] },
  reason: { gap: 8 },
  start: { alignSelf: "flex-start" },
  ok: { color: colors.success, fontWeight: "800" },
  warn: { color: roles.warn, fontWeight: "800" },
  marksBox: { gap: 8 },
  marks: { borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, overflow: "hidden" },
  mark: { alignItems: "center", flexDirection: "row", gap: 10, minHeight: 52, paddingHorizontal: 12, paddingVertical: 8 },
  markBorder: { borderTopColor: colors.border, borderTopWidth: 1 },
  markText: { color: "rgba(255,255,255,0.88)" },
  payText: { fontVariant: ["tabular-nums"] },
  cash: { borderColor: colors.border, borderRadius: radius.lg, borderWidth: 1, overflow: "hidden" },
  cashHead: { alignItems: "center", flexDirection: "row", gap: 10, minHeight: 56, paddingHorizontal: 14 },
  cashTitle: { color: colors.white, fontWeight: "800" },
  cashBody: { gap: 10, paddingBottom: 14, paddingHorizontal: 14 },
});
