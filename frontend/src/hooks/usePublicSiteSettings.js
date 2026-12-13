import { useCallback, useEffect, useState } from "react";
import { loadPublicSettings } from "@/lib/publicSettings";
import { devWarn } from "@/lib/devWarn";
import { getCachedBranding, onBrandingUpdated, setCachedBranding } from "@/lib/brandingEvents";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";

/** Shared read path for the canonical public branding/contact/legal contract. */
export function usePublicSiteSettings() {
  const [settings, setSettings] = useState(() => getCachedBranding() || {});
  const load = useCallback(async () => {
    try {
      setCachedBranding(await loadPublicSettings());
    } catch (error) {
      // Das Branding aus dem Zwischenspeicher bleibt stehen - ein Fehlschlag soll keine Seite stören (#937).
      devWarn("Branding nicht nachgeladen", error);
    }
  }, []);

  useEffect(() => {
    const unsubscribe = onBrandingUpdated((next) => setSettings(next || {}));
    load();
    return unsubscribe;
  }, [load]);
  useApiInvalidation(load, ["settings", "branding"]);

  return settings;
}
