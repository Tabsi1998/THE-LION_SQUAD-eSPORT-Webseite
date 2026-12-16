import { defineConfig } from "vitest/config";

// Schnelle Tests mit nachgestelltem fetch (Node). Die Tests in test-worker/ laufen im echten Worker (Miniflare/workerd).
export default defineConfig({ test: { include: ["test/**/*.test.js"] } });
