import { Ionicons } from "@expo/vector-icons";
import { openLink } from "../lib/openLink";
import React from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withTiming } from "react-native-reanimated";
import { isImageUrl, parseContentTarget, type ContentTarget } from "../lib/contentLinks";
import { stripHeadingEmoji } from "../lib/headingEmoji";
import { ownPath } from "../lib/siteUrls";
import { colors, motion, radius, roles } from "../theme";
import type { ContentEmbed } from "../types";
import { ContentCard, type ContentCardKind } from "./ContentCard";
import { MediaImage } from "./MediaImage";
import { useReduceMotion } from "./motion/useReduceMotion";
import { Body, Heading, Muted, textStyles } from "./Text";

// Lesetext (#1308) wie im Web (.prose-cms): Ein Emoji am Anfang eines Zwischentitels fällt weg (lib/headingEmoji), Listen
// mit kurzem cyanem Strich, Zitate mit Goldstrich, Textblöcke auf dem Tablet höchstens READ_WIDTH breit (etwa 70 Zeichen
// je Zeile; Bilder und Verweise nehmen die ganze Spalte), ein Link allein im Absatz steht als „… →“ (fremde Seite „↗“).
// `compact` (Chat) bleibt, wie geschrieben: keine Emoji-Regel, kein „… →“.

/** Lesebreite: Absätze, Listen, Zitate und Zwischentitel - am Handy volle Breite, am Tablet nicht breiter. */
export const READ_WIDTH = 560;
const MORE_EASE = Easing.bezier(motion.ease[0], motion.ease[1], motion.ease[2], motion.ease[3]);

type RichTextProps = {
  text?: string | null;
  compact?: boolean;
  embeds?: ContentEmbed[];
  onOpenContent?: (target: ContentTarget) => void;
};

type RichBlock =
  | { type: "text"; value: string }
  | { type: "embed"; value: ContentEmbed };

type InlineToken =
  | { type: "text"; value: string }
  | { type: "bold"; value: string }
  | { type: "italic"; value: string }
  | { type: "code"; value: string }
  | { type: "link"; label: string; url: string }
  | { type: "mention"; value: string };

const EMBED_TOKEN_RE = /\[\[\s*(event|events|turnier|turniere|tournament|tournaments|fastlap|fast-lap|f1)\s*:\s*([^\]\s]+)\s*\]\]/gi;
const EMBED_TOKEN_PARSE_RE = /^\[\[\s*(event|events|turnier|turniere|tournament|tournaments|fastlap|fast-lap|f1)\s*:\s*([^\]\s]+)\s*\]\]$/i;

export function RichText({ text, compact = false, embeds = [], onOpenContent }: RichTextProps) {
  const blocks = buildRichBlocks(compact ? text : stripHeadingEmoji(text), embeds);
  if (!blocks.length) return null;
  const positions = listPositions(blocks.map((block) => (block.type === "text" ? block.value : "")));
  return (
    <View style={[styles.wrap, compact && styles.compactWrap]}>
      {blocks.map((block, index) => (
        block.type === "embed"
          ? renderEmbedCard(block.value, index, compact, onOpenContent)
          : renderBlock(block.value, index, compact, onOpenContent, positions[index])
      ))}
    </View>
  );
}

function buildRichBlocks(text?: string | null, embeds: ContentEmbed[] = []) {
  const source = String(text || "");
  if (!source.trim()) return [];
  const byToken = buildEmbedIndex(embeds);
  const blocks: RichBlock[] = [];
  let lastIndex = 0;

  for (const match of source.matchAll(EMBED_TOKEN_RE)) {
    const token = match[0];
    const index = match.index || 0;
    if (index > lastIndex) appendTextBlocks(blocks, source.slice(lastIndex, index));
    const embed = findEmbedForToken(token, byToken);
    if (embed) blocks.push({ type: "embed", value: embed });
    else appendTextBlocks(blocks, token);
    lastIndex = index + token.length;
  }

  if (lastIndex < source.length) appendTextBlocks(blocks, source.slice(lastIndex));
  return blocks;
}

function appendTextBlocks(blocks: RichBlock[], value: string) {
  normalizeBlocks(value).forEach((block) => blocks.push({ type: "text", value: block }));
}

function renderEmbedCard(embed: ContentEmbed, index: number, compact: boolean, onOpenContent?: (target: ContentTarget) => void) {
  const item = embed.item;
  if (!item) return renderBlock(embed.token, index, compact, onOpenContent);
  const kind = normalizeEmbedKind(embed.kind);
  const title = item.title || item.name || labelForEmbedKind(kind);
  const id = item.slug || item.id || embed.ref;
  const target: ContentTarget | null = id ? { type: kind, id, label: title } : null;
  return (
    <ContentCard
      key={`${index}-${embed.token || `${kind}:${id || "embed"}`}`}
      compact={compact}
      date={item.start_date}
      description={item.description}
      detail={item.location}
      image={kind === "fastlap" ? item.track_image_url || item.track?.image_url || item.banner_url : item.banner_url}
      kind={kind}
      onPress={target && onOpenContent ? () => onOpenContent(target) : undefined}
      phase={item.public_phase}
      status={item.status}
      title={title}
    />
  );
}

const NUMBERED_ITEM = /^\d+[.)]\s+/;

/** Die Stelle jedes Eintrags in seiner nummerierten Liste - 0 für alles andere. Eine Liste endet am ersten Block, der keiner ist. */
export function listPositions(blocks: string[]): number[] {
  let count = 0;
  return blocks.map((block) => {
    count = NUMBERED_ITEM.test(block) ? count + 1 : 0;
    return count;
  });
}

/** Text zum Vorlesen: ohne Markdown-Zeichen, Links mit ihrer Beschriftung. */
function spokenText(value: string): string {
  return stripMarkdown(value.replace(/\[([^\]]+)]\([^)]+\)/g, "$1"));
}

function renderBlock(block: string, index: number, compact: boolean, onOpenContent?: (target: ContentTarget) => void, position = 0) {
  const image = parseImageBlock(block);
  if (image) {
    return (
      <MediaImage
        key={`${index}-${image.url}`}
        uri={image.url}
        style={[styles.image, compact && styles.compactImage]}
        fallback={<Ionicons name="image-outline" color={colors.cyan} size={28} />}
      />
    );
  }

  const table = parseTable(block);
  if (table) return renderTable(table, index, onOpenContent);

  const target = parseContentTarget(block);
  if (target) {
    const content = (
      <>
        <Ionicons name={iconForTarget(target.type)} color={colors.cyan} size={14} />
        <Muted style={styles.embedText}>{target.label || labelForTarget(target)}</Muted>
      </>
    );
    if (onOpenContent) {
      return (
        <Pressable key={`${index}-${block}`} onPress={() => onOpenContent(target)} style={({ pressed }) => [styles.embedHint, pressed && styles.pressed]}>
          {content}
        </Pressable>
      );
    }
    return (
      <View key={`${index}-${block}`} style={styles.embedHint}>
        {content}
      </View>
    );
  }

  const heading = block.match(/^(#{1,6})\s+(.+)/);
  if (heading) {
    return <Heading key={`${index}-${block}`} style={compact ? styles.compactHeading : styles.readable}>{stripMarkdown(heading[2])}</Heading>;
  }

  // Zitat (#1308): goldener Strich links, kursiv; aufeinanderfolgende „>“-Zeilen stehen in einem Zitat.
  if (QUOTE_LINE.test(block)) {
    return (
      <View key={`${index}-${block}`} style={[styles.quote, !compact && styles.readable]} testID="rich-quote">
        {block.split("\n").map((line, lineIndex) => (
          <Body key={lineIndex} style={styles.quoteText}>{renderInline(line.replace(QUOTE_LINE, ""), index, onOpenContent)}</Body>
        ))}
      </View>
    );
  }

  // Listen (#1308): kurzer cyaner Strich, Nummern in Cyan mit gleich breiten Ziffern - wie im Web.
  // Nummern zählen wie im Web nach der Stelle in der Liste („1. 1. 1.“ wird 1., 2., 3.) - `position` kommt von RichText.
  const numbered = NUMBERED_ITEM.test(block);
  if (/^[-*]\s+/.test(block) || numbered) {
    const content = block.replace(/^[-*]\s+/, "").replace(NUMBERED_ITEM, "");
    const number = position || 1;
    return (
      <View key={`${index}-${block}`} style={[styles.bullet, !compact && styles.readable]} testID={numbered ? "rich-list-number" : "rich-list-dash"}>
        {numbered ? (
          <Text style={styles.number} accessibilityElementsHidden importantForAccessibility="no">{number}.</Text>
        ) : (
          <View style={styles.dash} />
        )}
        {/* Die Nummer steht als Bild daneben - vorgelesen wird sie mit der Zeile: „2. Abstimmen“. */}
        <Body style={styles.bulletText} accessibilityLabel={numbered ? `${number}. ${spokenText(content)}` : undefined}>
          {renderInline(content, index, onOpenContent)}
        </Body>
      </View>
    );
  }

  // Ein Link allein im Absatz (#1308): „Zur Turnierseite →“, auf eine fremde Seite „↗“. Erwähnungen (/u/…) bleiben Links im Text.
  const alone = compact ? null : block.match(STANDALONE_LINK);
  if (alone && !/^\/u\//i.test(alone[2])) {
    return <MoreLink key={`${index}-${block}`} label={alone[1]} url={alone[2]} onOpenContent={onOpenContent} />;
  }

  return <Body key={`${index}-${block}`} style={compact ? styles.compactBody : styles.readable}>{renderInline(block, index, onOpenContent)}</Body>;
}

const QUOTE_LINE = /^>(?:\s+|$)/;
const STANDALONE_LINK = /^\[([^\]\n]+)\]\(([^)\s]+)\)$/;

/** Was ein Link im Text öffnet: einen Screen der App, sonst über den gemeinsamen Link-Weg. */
function followLink(url: string, onOpenContent?: (target: ContentTarget) => void) {
  const target = parseContentTarget(url);
  if (target && onOpenContent) {
    onOpenContent(target);
    return;
  }
  openLink(linkAddress(url));
}

/** „Zur Turnierseite →“ - der Pfeil rückt beim Drücken 3 Punkte vor (wie beim Zeigen im Web) und wird nicht vorgelesen. */
function MoreLink({ label, url, onOpenContent }: { label: string; url: string; onOpenContent?: (target: ContentTarget) => void }) {
  const reduce = useReduceMotion();
  const nudge = useSharedValue(0);
  const external = /^https?:/i.test(url);
  const arrow = useAnimatedStyle(() => ({ transform: [{ translateX: nudge.get() * 3 }] }));
  return (
    <Pressable
      onPress={() => followLink(url, onOpenContent)}
      onPressIn={() => { if (!reduce) nudge.set(withTiming(1, { duration: motion.fast, easing: MORE_EASE })); }}
      onPressOut={() => { nudge.set(reduce ? 0 : withTiming(0, { duration: motion.mid, easing: MORE_EASE })); }}
      accessibilityRole="link"
      accessibilityLabel={stripMarkdown(label)}
      hitSlop={8}
      style={styles.more}
      testID="rich-more-link"
    >
      <Body style={styles.moreText}>{stripMarkdown(label)}</Body>
      <Animated.Text style={[styles.moreText, styles.moreArrow, arrow]} accessibilityElementsHidden importantForAccessibility="no" testID="rich-more-arrow">
        {external ? "↗" : "→"}
      </Animated.Text>
    </Pressable>
  );
}

function renderInline(value: string, blockIndex: number, onOpenContent?: (target: ContentTarget) => void) {
  return tokenizeInline(value).map((token, index) => {
    const key = `${blockIndex}-${index}-${token.type}`;
    if (token.type === "bold") return <Text key={key} style={styles.bold}>{token.value}</Text>;
    if (token.type === "italic") return <Text key={key} style={styles.italic}>{token.value}</Text>;
    if (token.type === "code") return <Text key={key} style={styles.code}>{token.value}</Text>;
    if (token.type === "mention") {
      const username = token.value.startsWith("@") ? token.value.slice(1) : "";
      return (
        <Text
          key={key}
          style={styles.mention}
          onPress={() => {
            if (username && onOpenContent) onOpenContent({ type: "profile", id: username, label: token.value });
          }}
        >
          {token.value}
        </Text>
      );
    }
    if (token.type === "link") {
      return (
        <Text
          key={key}
          style={styles.link}
          onPress={() => followLink(token.url, onOpenContent)}
        >
          {renderLinkLabel(token.label, key)}
        </Text>
      );
    }
    return <Text key={key}>{token.value}</Text>;
  });
}

/** Beschriftung eines Links (#2939): Fett, kursiv und Code wie im Web, ohne sichtbare `**`; Erwähnungen und Links darin bleiben Text. */
function renderLinkLabel(label: string, key: string) {
  return tokenizeInline(label).map((token, index) => {
    const style = token.type === "bold" ? styles.bold : token.type === "italic" ? styles.italic : token.type === "code" ? styles.code : undefined;
    const value = token.type === "link" ? token.label : token.value;
    return <Text key={`${key}-${index}`} style={style}>{value}</Text>;
  });
}

type RichTable = { head: string[]; rows: string[][] };

const TABLE_LINE = /^\|/;
const TABLE_SEPARATOR_CELL = /^:?-{3,}:?$/;

/** Eine Tabellenzeile in Zellen: Rand-Striche fallen weg, „\|“ bleibt ein Strich in der Zelle. */
function tableCells(line: string): string[] {
  const inner = line.trim().replace(/^\|/, "").replace(/(?<!\\)\|$/, "");
  return inner.split(/(?<!\\)\|/).map((cell) => cell.replace(/\\\|/g, "|").trim());
}

/** Markdown-Tabelle (#2939): Kopfzeile, Trennzeile „| --- |“, Zeilen - wie im Web. Alles andere ist keine Tabelle. */
function parseTable(block: string): RichTable | null {
  const lines = block.split("\n");
  if (lines.length < 2 || !lines.every((line) => TABLE_LINE.test(line))) return null;
  const head = tableCells(lines[0]);
  const separator = tableCells(lines[1]);
  if (separator.length !== head.length || !separator.every((cell) => TABLE_SEPARATOR_CELL.test(cell))) return null;
  const rows = lines.slice(2).map((line) => {
    const cells = tableCells(line).slice(0, head.length);
    while (cells.length < head.length) cells.push("");
    return cells;
  });
  return { head, rows };
}

/** Spaltenbreite nach dem längsten Inhalt - so stehen die Spalten untereinander; breite Tabellen scrollen waagrecht. */
function columnWidths(table: RichTable): number[] {
  return table.head.map((cell, column) => {
    const longest = Math.max(...[cell, ...table.rows.map((row) => row[column])].map((value) => spokenText(value).length));
    return Math.min(TABLE_CELL_MAX, Math.max(TABLE_CELL_MIN, Math.round(longest * 8.5) + 24));
  });
}

/**
 * Tabelle (#2939): am Handy waagrecht scrollbar statt gestaucht, Schrift nicht unter 14. Der Screenreader liest je Zeile
 * „Spalte: Wert, …“ und am Kopf „Tabelle: Spalten“.
 */
function renderTable(table: RichTable, index: number, onOpenContent?: (target: ContentTarget) => void) {
  const widths = columnWidths(table);
  const heads = table.head.map(spokenText);
  return (
    <ScrollView key={`${index}-table`} horizontal showsHorizontalScrollIndicator testID="rich-table-scroll" style={styles.tableScroll}>
      <View style={styles.table} testID="rich-table">
        <View style={[styles.tableRow, styles.tableHead]} accessible accessibilityRole="header" accessibilityLabel={`Tabelle: ${heads.join(", ")}`} testID="rich-table-head">
          {table.head.map((cell, column) => (
            <Text key={column} testID="rich-table-cell" style={[textStyles.body, styles.tableCell, styles.tableHeadText, { width: widths[column] }]}>{renderInline(cell, index, onOpenContent)}</Text>
          ))}
        </View>
        {table.rows.map((row, rowIndex) => (
          <View
            key={rowIndex}
            style={[styles.tableRow, rowIndex % 2 === 1 && styles.tableRowAlt]}
            accessible
            accessibilityLabel={row.map((cell, column) => `${heads[column]}: ${spokenText(cell)}`).join(", ")}
            testID="rich-table-row"
          >
            {row.map((cell, column) => (
              <Text key={column} testID="rich-table-cell" style={[textStyles.body, styles.tableCell, { width: widths[column] }]}>{renderInline(cell, index, onOpenContent)}</Text>
            ))}
          </View>
        ))}
      </View>
    </ScrollView>
  );
}

const TABLE_CELL_MIN = 56;
const TABLE_CELL_MAX = 240;

function tokenizeInline(value: string): InlineToken[] {
  const tokens: InlineToken[] = [];
  const pattern = /(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\[[^\]]+\]\([^)]+\)|https?:\/\/[^\s<>()]+|www\.[^\s<>()]+|(^|\s)@[a-zA-Z0-9_.-]{2,32}|(^|\s)#[\p{L}\p{N}_-]{2,40}|\*[^*\n]+\*)/gu;
  let last = 0;
  for (const match of value.matchAll(pattern)) {
    const raw = match[0];
    const index = match.index || 0;
    if (index > last) tokens.push({ type: "text", value: value.slice(last, index) });
    const leading = raw.match(/^\s/)?.[0] || "";
    const trimmed = raw.trimStart();
    if (leading) tokens.push({ type: "text", value: leading });
    if (trimmed.startsWith("**") || trimmed.startsWith("__")) {
      tokens.push({ type: "bold", value: trimmed.slice(2, -2) });
    } else if (trimmed.startsWith("*")) {
      tokens.push({ type: "italic", value: trimmed.slice(1, -1) });
    } else if (trimmed.startsWith("`")) {
      tokens.push({ type: "code", value: trimmed.slice(1, -1) });
    } else if (trimmed.startsWith("[")) {
      const link = trimmed.match(/^\[([^\]]+)]\(([^)]+)\)$/);
      if (link) tokens.push({ type: "link", label: link[1], url: link[2] });
      else tokens.push({ type: "text", value: trimmed });
    } else if (/^(https?:\/\/|www\.)/i.test(trimmed)) {
      tokens.push({ type: "link", label: trimmed.replace(/^https?:\/\//i, ""), url: trimmed });
    } else if (trimmed.startsWith("@") || trimmed.startsWith("#")) {
      tokens.push({ type: "mention", value: trimmed });
    } else {
      tokens.push({ type: "text", value: trimmed });
    }
    last = index + raw.length;
  }
  if (last < value.length) tokens.push({ type: "text", value: value.slice(last) });
  return tokens;
}

/**
 * Wohin ein Link im Text zeigt (#998): eine volle Webadresse bleibt, ein Pfad der eigenen Seite geht als Pfad an
 * `openLink`, eine protokoll-relative Adresse („//host/…“) ist ein fremder Host und bekommt https davor - so wie
 * „www.…“ und jede andere nackte Adresse. Ob daraus ein Screen der App wird, entscheidet allein `openLink`.
 */
function linkAddress(url: string) {
  if (/^https?:\/\//i.test(url)) return url;
  if (ownPath(url) !== null) return url;
  return url.startsWith("//") ? `https:${url}` : `https://${url}`;
}

function normalizeBlocks(text?: string | null) {
  return decodeEntities(String(text || ""))
    .replace(/!\[([^\]]*)]\(([^)]+)\)/g, "\n{{image:$2|$1}}\n")
    .replace(/<img[^>]+src=["']([^"']+)["'][^>]*alt=["']([^"']*)["'][^>]*>/gi, "\n{{image:$1|$2}}\n")
    .replace(/<img[^>]+alt=["']([^"']*)["'][^>]*src=["']([^"']+)["'][^>]*>/gi, "\n{{image:$2|$1}}\n")
    .replace(/<img[^>]+src=["']([^"']+)["'][^>]*>/gi, "\n{{image:$1}}\n")
    .replace(/<br\s*\/?>/gi, "\n")
    .replace(/<\/p>/gi, "\n\n")
    .replace(/<li>/gi, "\n- ")
    .replace(/<\/li>/gi, "\n")
    .replace(/<strong>(.*?)<\/strong>/gi, "**$1**")
    .replace(/<b>(.*?)<\/b>/gi, "**$1**")
    .replace(/<em>(.*?)<\/em>/gi, "*$1*")
    .replace(/<i>(.*?)<\/i>/gi, "*$1*")
    .replace(/<a[^>]+href=["']([^"']+)["'][^>]*>(.*?)<\/a>/gi, "[$2]($1)")
    .replace(/<[^>]+>/g, " ")
    .replace(/\r\n/g, "\n")
    .split("\n")
    .map((item) => item.replace(/\s+/g, " ").trim())
    .reduce<{ blocks: string[]; quote: boolean; table: boolean }>((acc, line) => {
      // Eine Leerzeile trennt; aufeinanderfolgende „>“-Zeilen bilden ein Zitat (#1308), „|“-Zeilen eine Tabelle (#2939).
      if (!line) return { ...acc, quote: false, table: false };
      const quote = QUOTE_LINE.test(line);
      const table = TABLE_LINE.test(line);
      if ((quote && acc.quote) || (table && acc.table)) acc.blocks[acc.blocks.length - 1] += `\n${line}`;
      else acc.blocks.push(line);
      return { blocks: acc.blocks, quote, table };
    }, { blocks: [], quote: false, table: false }).blocks
    // Ohne Trennzeile ist es keine Tabelle: jede Zeile bleibt ihr eigener Absatz wie bisher.
    .flatMap((block) => (TABLE_LINE.test(block) && block.includes("\n") && !parseTable(block) ? block.split("\n") : [block]));
}

function parseImageBlock(block: string) {
  const image = block.match(/^\{\{image:([^|}]+)(?:\|([^}]+))?}}$/i);
  if (image) return { url: image[1].trim(), alt: image[2]?.trim() };
  return isImageUrl(block) ? { url: block } : null;
}

function stripMarkdown(value: string) {
  return value.replace(/[*_`]/g, "");
}

function decodeEntities(value: string) {
  return value
    .replace(/&nbsp;/g, " ")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, "\"")
    .replace(/&#39;/g, "'")
    .replace(/&amp;/g, "&");
}

function labelForTarget(target: ContentTarget) {
  const prefix: Record<ContentTarget["type"], string> = {
    event: "Event",
    fastlap: "Fast Lap",
    news: "News",
    profile: "Profil",
    team: "Team",
    tournament: "Turnier",
  };
  return `${prefix[target.type]}: ${target.id}`;
}

function buildEmbedIndex(embeds: ContentEmbed[] = []) {
  const byToken = new Map<string, ContentEmbed>();
  embeds.forEach((embed) => {
    if (!embed) return;
    if (embed.token) byToken.set(normalizeEmbedToken(embed.token), embed);
    if (embed.kind && embed.ref) byToken.set(embedKey(embed.kind, embed.ref), embed);
    const itemId = embed.item?.slug || embed.item?.id;
    if (embed.kind && itemId) byToken.set(embedKey(embed.kind, itemId), embed);
  });
  return byToken;
}

function findEmbedForToken(token: string, byToken: Map<string, ContentEmbed>) {
  return byToken.get(normalizeEmbedToken(token));
}

function normalizeEmbedToken(token: string) {
  const match = String(token || "").match(EMBED_TOKEN_PARSE_RE);
  if (!match) return String(token || "").trim().toLowerCase();
  return embedKey(match[1], match[2]);
}

function embedKey(kind?: string | null, ref?: string | number | null) {
  return `${normalizeEmbedKind(kind)}:${String(ref || "").trim().toLowerCase()}`;
}

function normalizeEmbedKind(kind?: string | null): ContentCardKind {
  const value = String(kind || "").toLowerCase();
  if (value === "event" || value === "events") return "event";
  if (["turnier", "turniere", "tournament", "tournaments"].includes(value)) return "tournament";
  if (value === "news") return "news";
  if (value === "team" || value === "teams") return "team";
  return "fastlap";
}

function labelForEmbedKind(kind: ContentCardKind) {
  if (kind === "event") return "Event";
  if (kind === "tournament") return "Turnier";
  if (kind === "news") return "News";
  if (kind === "team") return "Team";
  return "Fast Lap";
}

function iconForTarget(type: ContentTarget["type"]) {
  if (type === "event") return "calendar-outline";
  if (type === "fastlap") return "speedometer-outline";
  if (type === "news") return "newspaper-outline";
  if (type === "profile") return "person-circle-outline";
  if (type === "team") return "people-outline";
  return "trophy-outline";
}

const styles = StyleSheet.create({
  wrap: {
    gap: 10,
  },
  compactWrap: {
    gap: 4,
  },
  compactBody: {
    fontSize: 14,
    lineHeight: 20,
  },
  compactHeading: {
    fontSize: 16,
  },
  bold: {
    fontWeight: "900",
  },
  italic: {
    fontStyle: "italic",
  },
  code: {
    backgroundColor: "rgba(255,255,255,0.08)",
    color: colors.gold,
    fontFamily: "monospace",
  },
  mention: {
    color: colors.cyan,
    fontWeight: "900",
  },
  link: {
    color: colors.cyan,
    fontWeight: "900",
    textDecorationLine: "underline",
  },
  image: {
    borderRadius: radius.lg,
    height: 190,
    width: "100%",
  },
  compactImage: {
    height: 130,
  },
  readable: {
    maxWidth: READ_WIDTH,
  },
  quote: {
    borderLeftColor: roles.honor,
    borderLeftWidth: 3,
    gap: 4,
    paddingLeft: 12,
    paddingVertical: 2,
  },
  quoteText: {
    color: "rgba(255,255,255,0.9)",
    fontStyle: "italic",
  },
  bullet: {
    alignItems: "flex-start",
    flexDirection: "row",
    gap: 10,
  },
  dash: {
    backgroundColor: colors.cyan,
    borderRadius: 1,
    height: 2,
    marginTop: 10,
    width: 9,
  },
  number: {
    color: colors.cyan,
    fontVariant: ["tabular-nums"],
    fontWeight: "800",
    minWidth: 18,
  },
  more: {
    alignItems: "center",
    alignSelf: "flex-start",
    flexDirection: "row",
    gap: 6,
    minHeight: 44,
  },
  moreText: {
    color: colors.cyan,
    fontWeight: "800",
  },
  moreArrow: {
    fontSize: 16,
  },
  bulletText: {
    flex: 1,
  },
  tableScroll: {
    flexGrow: 0,
  },
  table: {
    borderColor: "rgba(255,255,255,0.12)",
    borderRadius: radius.lg,
    borderWidth: 1,
    overflow: "hidden",
  },
  tableRow: {
    borderTopColor: "rgba(255,255,255,0.08)",
    borderTopWidth: 1,
    flexDirection: "row",
  },
  tableRowAlt: {
    backgroundColor: "rgba(255,255,255,0.03)",
  },
  tableHead: {
    backgroundColor: "rgba(35,170,225,0.1)",
    borderTopWidth: 0,
  },
  tableCell: {
    paddingHorizontal: 10,
    paddingVertical: 8,
  },
  tableHeadText: {
    color: colors.cyan,
    fontWeight: "800",
  },
  embedHint: {
    alignItems: "center",
    alignSelf: "flex-start",
    backgroundColor: "rgba(35,170,225,0.1)",
    borderColor: "rgba(35,170,225,0.28)",
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 6,
    paddingHorizontal: 9,
    paddingVertical: 6,
  },
  pressed: {
    opacity: 0.72,
  },
  embedText: {
    color: colors.cyan,
    fontWeight: "900",
  },
});
