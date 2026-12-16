import { render, screen } from "@testing-library/react";
import { DiscordMessagePreview, discordTime, embedColor, renderDiscordText } from "./DiscordMessagePreview";

// Discord-Nachbildung (#583): Bot-Name mit BOT-Plakette, Farbleiste, Titel als Link, Fettschrift im
// Text, Felder, Bild und Fußzeile - alles aus dem Embed, das der Server auch wirklich schickt.

test("die Farbe des Embeds wird zu einer CSS-Farbe", () => {
  expect(embedColor(0x23aae1)).toBe("#23aae1");
  expect(embedColor(255)).toBe("#0000ff");
  expect(embedColor(undefined)).toBe("#23aae1");
});

test("Fettschrift und Zeilenumbrüche wie im Discord", () => {
  render(<div data-testid="text">{renderDiscordText("**Paula** führt\nauf **Spa**!")}</div>);
  const text = screen.getByTestId("text");
  expect(text.querySelectorAll("strong")).toHaveLength(2);
  expect(text.querySelector("br")).not.toBeNull();
  expect(text).toHaveTextContent("Paula führt");
  expect(text).toHaveTextContent("auf Spa!");
});

test("Titel, Felder, Bild und Fußzeile stehen im Kasten; der Titel ist ein Link, wenn es einen gibt", () => {
  render(
    <DiscordMessagePreview
      botName="LION Bot"
      testId="msg"
      embed={{
        title: "🏆 Sommer-Cup · Jetzt live", description: "Zwei Tage zocken.", color: 0x00ff88, url: "https://lionsquad.at/tournaments/sommer-cup",
        fields: [{ name: "Spiel", value: "Rocket League", inline: true }, { name: "Hinweis", value: "Ganze Breite", inline: false }],
        image: { url: "https://lionsquad.at/api/static/uploads/public/cup.webp" }, footer: { text: "Test · nicht an die Community" },
      }}
    />,
  );
  const message = screen.getByTestId("msg");
  expect(message).toHaveTextContent("LION Bot");
  expect(message).toHaveTextContent("APP");
  const embed = screen.getByTestId("msg-embed");
  expect(embed).toHaveStyle({ borderLeftColor: "#00ff88" });
  expect(embed.querySelector("a")).toHaveAttribute("href", "https://lionsquad.at/tournaments/sommer-cup");
  expect(embed).toHaveTextContent("Rocket League");
  expect(embed.querySelector("img")).toHaveAttribute("src", expect.stringContaining("cup.webp"));
  expect(embed).toHaveTextContent("Test · nicht an die Community");
  expect(screen.getByText("Ganze Breite").parentElement).toHaveClass("sm:col-span-3");
});

test("ohne Link ist der Titel nur Text", () => {
  render(<DiscordMessagePreview embed={{ title: "📝 Neuer Mitgliedsantrag", color: 0xffd700 }} embedTestId="custom-embed" />);
  const embed = screen.getByTestId("custom-embed");
  expect(embed.querySelector("a")).toBeNull();
  expect(embed).toHaveTextContent("Neuer Mitgliedsantrag");
});

// Gestaltung (#866): was ein Discord-Embed kann, zeigt auch die Vorschau.
test("Text über dem Kasten mit Rollen-Erwähnung, Autorzeile, Bild rechts, großes Bild und Fußzeile mit Symbol und Uhrzeit", () => {
  render(
    <DiscordMessagePreview
      testId="stream"
      content="🔴 **Paula** ist jetzt live! <@&300>"
      roles={{ 300: "Stream-Ping" }}
      embed={{
        color: 0x9146ff, title: "Finale!", url: "https://twitch.tv/paula",
        author: { name: "Paula", url: "https://lionsquad.at/members/paula", icon_url: "https://lionsquad.at/a.png" },
        fields: [{ name: "Zuschauer", value: "12", inline: true }],
        thumbnail: { url: "https://lionsquad.at/t.png" }, image: { url: "https://lionsquad.at/preview.jpg" },
        footer: { text: "Twitch", icon_url: "https://lionsquad.at/f.png" }, timestamp: "2026-10-03T17:15:00+00:00",
      }}
    />,
  );
  expect(screen.getByTestId("stream-content")).toHaveTextContent("Paula ist jetzt live! @Stream-Ping");
  expect(screen.getByTestId("stream-content").querySelector("strong")).toHaveTextContent("Paula");
  expect(screen.getByTestId("stream-author").querySelector("a")).toHaveAttribute("href", "https://lionsquad.at/members/paula");
  expect(screen.getByTestId("stream-thumbnail")).toHaveAttribute("src", "https://lionsquad.at/t.png");
  expect(screen.getByTestId("stream-image")).toHaveAttribute("src", "https://lionsquad.at/preview.jpg");
  expect(screen.getByTestId("stream-footer")).toHaveTextContent("Twitch •");
  expect(screen.getByTestId("stream-footer").querySelector("img")).toHaveAttribute("src", "https://lionsquad.at/f.png");
});

test("Markdown wie im Discord: Links mit Text, kursiv, Escapes zeigen das Zeichen", () => {
  render(<div data-testid="md">{renderDiscordText("[Sommer-Cup](https://lionsquad.at/cup) *bald* \\*\\*kein fett\\*\\* \\[x\\]")}</div>);
  const md = screen.getByTestId("md");
  expect(md.querySelector("a")).toHaveAttribute("href", "https://lionsquad.at/cup");
  expect(md.querySelector("em")).toHaveTextContent("bald");
  expect(md.querySelector("strong")).toBeNull();
  expect(md).toHaveTextContent("**kein fett** [x]");
});

test("die Uhrzeit heißt heute „Heute um …“, sonst steht das Datum da", () => {
  const now = new Date("2026-10-03T18:00:00+02:00");
  expect(discordTime("2026-10-03T17:15:00+02:00", now)).toMatch(/^Heute um 17:15 Uhr$/);
  expect(discordTime("2026-10-01T17:15:00+02:00", now)).toMatch(/^01\.10\.2026 17:15$/);
  // „Heute“ ist der Wiener Tag: zehn nach Mitternacht in Wien ist es in UTC noch der Vortag.
  expect(discordTime("2026-10-03T00:10:00+02:00", now)).toMatch(/^Heute um 00:10 Uhr$/);
  expect(discordTime("2026-10-02T23:50:00+02:00", now)).toMatch(/^02\.10\.2026 23:50$/);
  expect(discordTime("kein Datum", now)).toBe("");
});

test("Aktionsknöpfe mit Kennung (#885) stehen wie im Discord da - farbig, ohne Link", () => {
  render(<DiscordMessagePreview embed={{ title: "LAN" }} buttons={[
    { label: "Anmelden", custom_id: "tls:show:event:e1", style: "primary" },
    { label: "Event ansehen", url: "https://lionsquad.at/events/lan" },
    { label: "kaputt" },
  ]} />);
  const row = screen.getByTestId("discord-message-buttons");
  expect(row).toHaveTextContent("Anmelden");
  expect(row).toHaveTextContent("Event ansehen");
  expect(row).not.toHaveTextContent("kaputt");
  const action = screen.getByTestId("discord-message-action");
  expect(action.tagName).toBe("SPAN");
  expect(action).toHaveClass("bg-[#5865F2]");
  expect(screen.getByRole("link", { name: "Event ansehen" })).toHaveAttribute("href", "https://lionsquad.at/events/lan");
});

test("Server-Emojis (#2239) erscheinen als Bild - in Text, Titel und Feldern; ein noch nicht eingesetztes als :name:", () => {
  render(
    <DiscordMessagePreview
      testId="emo"
      content="<a:anmeldung_offen:444444> Neu!"
      embed={{
        title: "<:turnier:111111> Sommer-Cup", description: "{emoji:fehlt} Zwei Tage zocken.",
        fields: [{ name: "<:game_rl:333333> Spiel", value: "<:game_rl:333333> Rocket League", inline: true }],
      }}
    />,
  );
  const images = screen.getAllByTestId("discord-emoji");
  expect(images.map((image) => image.getAttribute("src"))).toEqual([
    "https://cdn.discordapp.com/emojis/444444.gif?size=48",
    "https://cdn.discordapp.com/emojis/111111.webp?size=48",
    "https://cdn.discordapp.com/emojis/333333.webp?size=48",
    "https://cdn.discordapp.com/emojis/333333.webp?size=48",
  ]);
  expect(images[1]).toHaveAttribute("alt", ":turnier:");
  expect(screen.getByTestId("discord-emoji-pending")).toHaveTextContent(":fehlt:");
  expect(screen.getByTestId("emo")).not.toHaveTextContent("<:turnier");
});
