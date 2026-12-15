import { cloudflareTest } from "@cloudflare/vitest-plugin";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [cloudflareTest({
      wrangler: { configPath: "./wrangler.toml" },
      // Die lokale workerd-Version kennt das Datum aus wrangler.toml oft noch nicht.
      miniflare: { compatibilityDate: "2026-08-01", compatibilityFlags: ["nodejs_compat"] },
    })],
  test: { include: ["test-worker/**/*.test.js"] },
});
