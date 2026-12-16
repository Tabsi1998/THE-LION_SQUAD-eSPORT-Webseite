import { render, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// #1804: Kopf, Statistik, Logo und Seiten holten /settings/public je einzeln - fünf gleiche Anfragen je
// Seitenaufruf. Jetzt teilen sie sich eine Anfrage (lib/publicSettings).
const { get } = vi.hoisted(() => ({ get: vi.fn(async () => ({ data: { site_name: "Test" } })) }));
vi.mock("@/lib/api", () => ({ api: { get }, resolveMediaUrl: (value) => value || "" }));

import { AnalyticsHead } from "@/components/tls/AnalyticsHead";
import { BrandingHead } from "@/components/tls/BrandingHead";
import { Logo } from "@/components/tls/Logo";
import { usePublicSiteSettings } from "@/hooks/usePublicSiteSettings";
import { resetPublicSettingsForTests } from "@/lib/publicSettings";

function PageUsingSettings() {
  const settings = usePublicSiteSettings();
  return <p data-testid="site-name">{settings.site_name || ""}</p>;
}

beforeEach(() => {
  resetPublicSettingsForTests();
  get.mockClear();
});

test("ein Seitenaufruf holt die öffentlichen Einstellungen nur einmal", async () => {
  const view = render(
    <MemoryRouter>
      <BrandingHead />
      <AnalyticsHead />
      <Logo variant="wordmark" />
      <Logo variant="mascot" />
      <PageUsingSettings />
    </MemoryRouter>
  );
  await waitFor(() => expect(view.getByTestId("site-name")).toHaveTextContent("Test"));
  const settingsCalls = get.mock.calls.filter(([path]) => path === "/settings/public");
  expect(settingsCalls).toHaveLength(1);
});
