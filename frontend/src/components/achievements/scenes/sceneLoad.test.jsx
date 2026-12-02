import { act, render, waitFor } from "@testing-library/react";
import { Badge } from "../Badge";
import codes from "./sceneCodes.json";
import { peekScene } from "./index";

// Nachprüfung #2741, Teil B: Ein Baustein (Szene, Wappen, Plakette) lädt nur, wenn die Medaille ihn auch zeigt. Eigene Datei,
// damit das Register leer beginnt - andere Tests laden alle Bausteine vorab.

const CREST = codes.legendary.ehrenloewe;
const PLAQUE = codes.negative.neg_afk;
const SECRET = codes.secret.snow_king;

const settle = () => act(async () => { await new Promise((resolve) => { setTimeout(resolve, 20); }); });

test("Gold-Stufe einer legendären Gruppe, offene Stufe und Bronze ohne `negative` laden keinen Baustein", async () => {
  render(<Badge material="gold" scene={CREST} size="xl" />);
  render(<Badge material="legendary" scene={CREST} earned={false} size="xl" />);
  render(<Badge material="bronze" scene={PLAQUE} size="xl" />);
  render(<Badge material="silver" scene={SECRET} size="xl" />);
  // Gegenprobe: ein Baustein, der gebraucht wird, ist inzwischen geladen - die übrigen hatten also Zeit genug.
  const control = codes.legendary.hall_of_fame;
  render(<Badge material="legendary" scene={control} size="xl" />);
  await waitFor(() => expect(peekScene(control)?.kind).toBe("legendary"), { timeout: 8000 });
  await settle();
  expect(peekScene(CREST)).toBeNull();
  expect(peekScene(PLAQUE)).toBeNull();
  expect(peekScene(SECRET)).toBeNull();
});

test("Legendär, Geheim und Plakette laden ihren Baustein", async () => {
  const { container } = render(
    <>
      <Badge material="legendary" scene={CREST} size="xl" />
      <Badge material="hidden" scene={SECRET} size="xl" />
      <Badge material="bronze" negative scene={PLAQUE} size="xl" />
    </>,
  );
  await waitFor(() => expect(peekScene(PLAQUE)?.kind).toBe("negative"), { timeout: 8000 });
  await waitFor(() => expect(peekScene(CREST)?.kind).toBe("legendary"), { timeout: 8000 });
  await settle();
  expect(peekScene(SECRET)?.kind).toBe("secret");
  expect(peekScene(PLAQUE)?.kind).toBe("negative");
  expect([...container.querySelectorAll("svg")].map((svg) => svg.getAttribute("data-shape"))).toEqual(["legendary", "secret", "plaque"]);
});
