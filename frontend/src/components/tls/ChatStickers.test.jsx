import { render, screen } from "@testing-library/react";

// Sticker-Suche (#1243): Am Handy hat das Suchfeld 16 px (text-base), erst ab 768 px die kleine Schrift - kleiner zoomt
// iOS beim Antippen in die Seite und nicht wieder heraus, im Vollbild-Chat besonders störend.

vi.mock("@/lib/api", () => ({ api: { get: vi.fn(async () => ({ data: { packs: [] } })) } }));

const { ChatStickerPicker } = await import("./ChatStickers");

test("das Suchfeld hat am Handy 16 px und erst ab md die kleine Schrift", async () => {
  render(<ChatStickerPicker open onClose={() => {}} onPick={() => {}} />);
  const search = await screen.findByTestId("chat-sticker-search");
  expect(search.className.split(/\s+/)).toEqual(expect.arrayContaining(["text-base", "md:text-sm"]));
  expect(search.className.split(/\s+/)).not.toContain("text-sm");
});
