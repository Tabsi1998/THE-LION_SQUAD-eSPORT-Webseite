import { fromViennaInput, viennaDay } from "@/lib/vienna";

// Formular eines Galerie-Albums - ohne React, damit Hin- und Rückweg testbar sind. „Aufgenommen am“ ist ein Tag: gesendet
// als Wiener Mitternacht mit Zone, zurückgelesen als Wiener Tag (#1568). Mit `slice(0, 10)` stünde nach dem Speichern der
// Vortag im Feld (der Server speichert UTC), und jedes weitere Speichern rückte das Datum einen Tag zurück.

export function slugFrom(txt) {
  return (txt || "")
    .toLowerCase()
    .normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/ß/g, "ss")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 80);
}

export function albumForm(album = {}) {
  return {
    title: album.title || "",
    slug: album.slug || "",
    description: album.description || "",
    cover_url: album.cover_url || "",
    event_id: album.event_id || "",
    visibility: album.visibility || "public",
    taken_at: album.taken_at ? viennaDay(album.taken_at) : "",
    published: album.published ?? true,
    order_index: album.order_index ?? 0,
  };
}

export function albumPayload(form) {
  const payload = { ...form };
  Object.keys(payload).forEach((k) => { if (payload[k] === "") payload[k] = null; });
  if (payload.taken_at) payload.taken_at = fromViennaInput(`${payload.taken_at}T00:00`);
  payload.order_index = parseInt(form.order_index, 10) || 0;
  if (payload.slug) payload.slug = slugFrom(payload.slug);
  return payload;
}
