"""Erfolge II (#619): die Teilen-Karte - ein 1200×630-PNG je Vergabe, serverseitig mit Pillow gezeichnet,
ohne Browser. Dazu die Daten für die Seite /achievements/a/<award_id> und die Open-Graph-Vorschau.

Geteilt wird nur, was das Profil auch öffentlich zeigt: das Profil ist öffentlich, die Erfolge sind
öffentlich, die Gruppe ist weder negativ noch geheim noch nur für Mitglieder (die Verein-Kategorie sehen
fremde Besucher nicht, also gehört sie auch auf keine Karte).

Seit „Erfolge neu, Stufe 5“ (#2743) steht die echte Medaille im Bild (services/achievement_art). Ein geheimer Erfolg hat
nur für jemanden eine Karte, der ihn selbst gefunden hat (``known_secrets``, wie überall) - nie öffentlich, nie für
Crawler, nie zwischengespeichert (die Route sagt „private, no-store“).
"""
from __future__ import annotations

from services.brand_colors import brand_or_default
import logging

from PIL import Image, ImageDraw, ImageFilter

from achievement_catalog import MATERIALS, category_v2
from services import achievement_art, achievement_band
from services import achievement_names as names
from services import share_image
from services.achievement_visibility import _group_is_member_only, achievements_public, known_secrets, rarity

logger = logging.getLogger("tls.achievements.share")

WIDTH, HEIGHT = share_image.WIDE
BACKGROUND = share_image.BACKGROUND
# Der Vereinsname exakt so, wie der Verein heißt - nie gekürzt, nie in Großbuchstaben (das „e“ bleibt klein).
CLUB_NAME = "THE LION SQUAD - eSPORTS"
ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 9: "?"}  # Rang 8 (Legendär) = gezeichneter Stern


# ------------------------------------------------------------------ Daten

def shareable(group: dict | None, user: dict | None, *, found: bool = False) -> bool:
    """Darf die Karte gezeigt werden? ``found``: die ansehende Person hat diese geheime Gruppe selbst gefunden."""
    if not group or not user:
        return False
    # Geheimes hat keine öffentliche Teilen-Karte: Name, Hinweis und Szene sähen sonst alle, die es nicht gefunden haben.
    if group.get("is_negative") or _group_is_member_only(group) or (group.get("hidden") and not found):
        return False
    if not user.get("privacy_public_profile") or user.get("is_active") is False or user.get("is_banned"):
        return False
    return achievements_public(user)


async def share_payload(db, award_id: str, viewer: dict | None = None) -> dict | None:
    """Die Karte als Daten - None, wenn es die Vergabe nicht gibt oder sie nicht geteilt werden darf. ``viewer``: wer
    ansieht (angemeldet); nur für geheime Erfolge von Belang - die zeigen sich nur, wer sie selbst gefunden hat."""
    award = await db.user_achievements.find_one({"id": award_id}, {"_id": 0})
    if not award:
        return None
    tier = await db.achievements.find_one({"code": award.get("tier_code")}, {"_id": 0})
    group = await db.achievement_groups.find_one({"code": tier.get("group_code")}, {"_id": 0}) if tier else None
    user = await db.users.find_one({"id": award.get("user_id")}, {"_id": 0, "id": 1, "username": 1, "display_name": 1, "avatar_url": 1,
                                                                   "privacy_public_profile": 1, "privacy_achievements_public": 1, "is_active": 1, "is_banned": 1,
                                                                   "achievement_name_form": 1})
    found = bool(group and group.get("hidden")) and group.get("code") in await known_secrets(db, viewer)
    if not tier or not shareable(group, user, found=found):
        return None
    band_year = None
    if tier.get("material") == "legendary" and group.get("scene_id"):
        # Das Band des Wappens (#2741): die Jahreszahl der Saison, wie Profil und Verleihung sie zeigen.
        band_year = await achievement_band.band_year(db, user["id"], award, group["code"])
    branding = await db.settings.find_one({"id": "branding"}, {"_id": 0, "club_name": 1}) or {}
    rare = (await rarity(db))["tiers"].get(tier["code"], {"holders": 0, "percent": 0.0})
    material = tier.get("material") or "bronze"
    # Der Name in der Form der Person, der die Vergabe gehört („Schneekönigin“) - die Einstellung selbst bleibt privat.
    form = names.form_of(user)
    return {
        "award_id": award_id, "tier_code": tier["code"], "name": names.name_for(tier, form), "description": tier.get("description"),
        "group_code": group["code"], "group_name": names.name_for(group, form), "category": category_v2(group.get("category")),
        "hidden": bool(group.get("hidden")), "icon": tier.get("icon") or group.get("icon"), "art": tier.get("art") or group.get("art"), **({"scene_id": group["scene_id"]} if group.get("scene_id") else {}),
        "material": material, "material_name": tier.get("material_name") or MATERIALS.get(material, {}).get("name"),
        "material_color": brand_or_default(tier.get("material_color"), MATERIALS.get(material, {}).get("color", "#FFD700")),
        **({"band_year": band_year} if band_year else {}),
        "rank": int(tier.get("rank") or 0), "level": tier.get("level"), "points": int(tier.get("points") or 0),
        "earned_at": award.get("earned_at"), "holders": rare["holders"], "percent": rare["percent"],
        "user": {"id": user["id"], "username": user.get("username"), "display_name": user.get("display_name") or user.get("username") or "Spieler", "avatar_url": user.get("avatar_url")},
        "club_name": branding.get("club_name") or CLUB_NAME,
        "path": f"/achievements/a/{award_id}", "image_path": f"/api/achievements/share/{award_id}.png",
    }


# ------------------------------------------------------------------ Zeichnen
# Die Werkzeuge stehen im gemeinsamen Bild-Baustein (#1194) - Ergebnis-Bild, Jahresrückblick und Vorschaubilder
# zeichnen mit denselben. Die alten Namen bleiben, damit Turnierbaum-Bild und Tests weiter funktionieren.
_font = share_image.font
_hex = share_image.hex_color
_blend = share_image.blend
_wrap = share_image.wrap
_star = share_image.star
_fit = share_image.fit
_ellipsis = share_image.ellipsis
_date_label = share_image.date_label


def render_card(payload: dict) -> bytes:
    """Die Teilen-Karte (#2743): mit der echten Medaille, wenn ihre Bilder da sind - sonst der bisherige Stil."""
    try:
        art = achievement_art.medal_image(payload, award_year=_award_year(payload.get("earned_at")))
        if art is not None:
            return _medal_card(payload, art)
    except Exception:  # noqa: BLE001 - lieber der alte Stil als gar kein Bild
        logger.exception("[achievements] Teilen-Karte mit Medaille fehlgeschlagen - Rückfall auf den alten Stil")
    return render_classic_card(payload)


def _club(payload: dict) -> str:
    """Der Vereinsname aus dem Branding, exakt wie gespeichert - kein ``upper()``: aus „eSPORTS“ würde sonst „ESPORTS“."""
    return str(payload.get("club_name") or "").strip() or CLUB_NAME


def _award_year(earned_at) -> str | None:
    """Das Jahr der Vergabe in Wien - für Wappen, deren Band das Jahr der Vergabe trägt."""
    from services.date_text import as_utc

    moment = as_utc(earned_at)
    return str(moment.astimezone(share_image.VIENNA).year) if moment else None


# Glutpunkte über der legendären Karte: fest verteilt, damit gleiche Daten dasselbe Bild ergeben (Zwischenspeicher #1412).
EMBERS = ((60, 560, 3), (118, 498, 2), (170, 590, 2), (236, 470, 3), (302, 545, 2), (356, 600, 3), (418, 486, 2),
          (470, 566, 2), (540, 515, 3), (610, 594, 2), (690, 512, 2), (760, 597, 3), (842, 505, 2), (918, 595, 2),
          (996, 516, 3), (1064, 594, 2), (1128, 500, 2), (1170, 575, 3))


def _look(payload: dict) -> dict:
    """Farben und Etikett der Karte je Art: Holz bis Diamant in der Materialfarbe mit dem Materialnamen, Geheim in der Farbe
    der Szene, Legendär in den Flammen des Wappens - ohne Schriftzug „Legendär“."""
    manifest = achievement_art.manifest() or {}
    material = str(payload.get("material") or "")
    if material == "legendary":
        scene = achievement_art.scene_of(payload, "legendary") or {}
        flames = list(scene.get("flames") or manifest.get("legendary", {}).get("flame") or ["#b3150c", "#ff5a2e", "#ffd27a"])
        return {"accent": _hex(flames[1]), "glow": _hex(scene.get("ray") or flames[2]), "kicker": _hex(flames[2]), "label": None,
                "label_color": None, "flames": [_hex(c) for c in flames]}
    if material == "hidden":
        scene = achievement_art.scene_of(payload, "secret") or {}
        secret = manifest.get("secret") or {}
        accent = _hex(scene.get("accent") or secret.get("text"))
        return {"accent": accent, "glow": _hex(secret.get("text")), "kicker": _hex(secret.get("text")),
                "label": secret.get("name") or payload.get("material_name"), "label_color": _hex(secret.get("text")), "flames": None}
    info = (manifest.get("materials") or {}).get(material) or {}
    accent = _hex(payload.get("material_color"))
    text = _hex(info.get("text")) if info.get("text") else accent
    return {"accent": accent, "glow": accent, "kicker": text, "label": payload.get("material_name") or info.get("name"),
            "label_color": text, "flames": None}


def _legendary_frame(image: Image.Image, flames: list[tuple]) -> None:
    """Flammen-Rahmen: Glut von unten, aufsteigende Funken, der Rahmen im Verlauf von Gold oben zu Rot unten mit Schein."""
    fire = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    fire_draw = ImageDraw.Draw(fire)
    fire_draw.ellipse((-140, 470, 760, 860), fill=flames[0][:3] + (150,))
    fire_draw.ellipse((120, 540, 900, 820), fill=flames[1][:3] + (90,))
    fire_draw.ellipse((660, 560, 1380, 860), fill=flames[0][:3] + (70,))
    image.alpha_composite(fire.filter(ImageFilter.GaussianBlur(70)))

    sparks = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    sparks_draw = ImageDraw.Draw(sparks)
    for x, y, r in EMBERS:
        sparks_draw.ellipse((x - r * 3, y - r * 3, x + r * 3, y + r * 3), fill=flames[1][:3] + (120,))
    image.alpha_composite(sparks.filter(ImageFilter.GaussianBlur(5)))
    dots = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    dots_draw = ImageDraw.Draw(dots)
    for x, y, r in EMBERS:
        dots_draw.ellipse((x - r, y - r, x + r, y + r), fill=flames[2][:3] + (235,))
    image.alpha_composite(dots)

    mask = Image.new("L", (WIDTH, HEIGHT), 0)
    ImageDraw.Draw(mask).rounded_rectangle((24, 24, WIDTH - 24, HEIGHT - 24), radius=10, outline=255, width=4)
    glow = Image.new("RGBA", (WIDTH, HEIGHT), flames[1][:3] + (0,))
    glow.putalpha(mask.filter(ImageFilter.GaussianBlur(9)).point(lambda v: min(255, v * 2)))
    image.alpha_composite(glow)
    gradient = Image.new("RGBA", (1, HEIGHT))
    top, middle, bottom = flames[2], flames[1], flames[0]
    for y in range(HEIGHT):
        t = y / (HEIGHT - 1)
        a, b, u = (top, middle, t * 2) if t < 0.5 else (middle, bottom, (t - 0.5) * 2)
        gradient.putpixel((0, y), tuple(int(round(a[i] + (b[i] - a[i]) * u)) for i in range(3)) + (255,))
    gradient = gradient.resize((WIDTH, HEIGHT))
    gradient.putalpha(mask)
    image.alpha_composite(gradient)
    ImageDraw.Draw(image).rounded_rectangle((38, 38, WIDTH - 38, HEIGHT - 38), radius=7, outline=_blend(flames[2], 70), width=1)


def _medal_card(payload: dict, art: Image.Image) -> bytes:
    """Die Karte wie die Banner-Karte der Demo (01.12.2026): dunkler Grund mit Schein, links groß die Medaille, rechts Gruppe,
    Name, Material (ohne Zahl), Beschreibung, Person und Datum, unten Verein und Seltenheit. Legendär mit Glut und
    Flammen-Rahmen. Keine Rang-Kerben."""
    look = _look(payload)
    image = Image.new("RGBA", (WIDTH, HEIGHT), BACKGROUND + (255,))
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse((-40, -20, 640, 650), fill=look["glow"][:3] + (88,))
    glow_draw.ellipse((800, 320, 1400, 900), fill=look["accent"][:3] + (24,))
    image.alpha_composite(glow.filter(ImageFilter.GaussianBlur(110)))

    if look["flames"]:
        _legendary_frame(image, look["flames"])
    else:
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((24, 24, WIDTH - 24, HEIGHT - 24), radius=8, outline=_blend(look["accent"], 150), width=3)
        draw.rounded_rectangle((36, 36, WIDTH - 36, HEIGHT - 36), radius=6, outline=_blend(look["accent"], 60), width=1)

    # Die Medaille: Leinwand 560² mit der Medaille (420) in der Mitte - auf 500 verkleinert, Mitte bei (300|315).
    side = 500
    medal = art.resize((side, side), Image.Resampling.LANCZOS)
    image.alpha_composite(medal, (300 - side // 2, 315 - side // 2))

    # Schrift mit echter Deckkraft: auf dem fertigen Grund (RGB) mischt ImageDraw im Modus „RGBA“ selbst.
    image = image.convert("RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    left, right = 600, WIDTH - 72
    max_width = right - left
    kicker_font = _font(26)
    name = str(payload.get("name") or "")
    group = str(payload.get("group_name") or "Erfolg")
    # Heißt die Gruppe wie die Stufe (Legendär „Ehrenlöwe“), stünde der Name zweimal da - dann ohne Kicker.
    kicker = "" if group.strip().casefold() == name.strip().casefold() else \
        _ellipsis(draw, share_image.spaced(group).upper(), kicker_font, max_width)
    name_font = _fit(draw, name, 78, max_width, min_size=42)
    name_text = _ellipsis(draw, name, name_font, max_width)
    label = str(look["label"] or "")
    label_font = _font(26)
    description = str(payload.get("description") or "")
    body_font = _font(26, bold=False)
    lines = _wrap(draw, description, body_font, max_width, max_lines=2) if description else []
    person_font = _font(34)
    date_font = _font(26, bold=False)

    name_box = draw.textbbox((0, 0), name_text or "M", font=name_font)
    heights = [34 if kicker else 0, name_box[3] + 18, (54 if label else 0), len(lines) * 36 + (14 if lines else 0), 44]
    y = max(70, 300 - sum(heights) // 2)
    if kicker:
        draw.text((left, y), kicker, font=kicker_font, fill=look["kicker"])
    y += heights[0]
    draw.text((left, y), name_text, font=name_font, fill=(255, 255, 255, 255))
    y += heights[1]
    if label:
        width = int(draw.textlength(label, font=label_font))
        draw.rounded_rectangle((left, y, left + width + 32, y + 40), radius=20, fill=look["label_color"][:3] + (40,),
                               outline=look["label_color"][:3] + (150,), width=2)
        box = draw.textbbox((0, 0), label, font=label_font)
        draw.text((left + 16, y + 20 - (box[1] + box[3]) / 2), label, font=label_font, fill=look["label_color"])
        y += heights[2]
    for line in lines:
        draw.text((left, y), line, font=body_font, fill=(255, 255, 255, 160))
        y += 36
    if lines:
        y += 14
    user = payload.get("user") or {}
    person = _ellipsis(draw, str(user.get("display_name") or "Spieler"), person_font, max_width - 300)
    draw.text((left, y), person, font=person_font, fill=(255, 255, 255, 235))
    date_text = _date_label(payload.get("earned_at"))
    year = _award_year(payload.get("earned_at"))
    if date_text:
        stamp = f"{date_text} {year}" if year and year not in date_text else date_text
        draw.text((left + draw.textlength(person, font=person_font) + 22, y + 9), stamp, font=date_font, fill=(255, 255, 255, 135))

    foot_font = _font(22)
    draw.text((left, HEIGHT - 86), _club(payload), font=foot_font, fill=(255, 255, 255, 150))
    percent = float(payload.get("percent") or 0.0)
    holders = int(payload.get("holders") or 0)
    points = int(payload.get("points") or 0)
    rare_text = f"+{points} Punkte · {('%.1f' % percent).replace('.', ',')} % haben das" if holders else f"+{points} Punkte"
    rare_font = _font(22, bold=False)
    draw.text((right - draw.textlength(rare_text, font=rare_font), HEIGHT - 86), rare_text, font=rare_font, fill=_blend(look["kicker"], 220))
    return share_image.png(image)


def render_classic_card(payload: dict) -> bytes:
    """Der bisherige Stil (Rückfall, #619): dunkler Grund mit Schein in der Materialfarbe, links das Emblem mit Rangzeichen,
    rechts Gruppe, Name, Material, Person und Datum, unten Verein und Seltenheit."""
    color = _hex(payload.get("material_color"))
    image = Image.new("RGBA", (WIDTH, HEIGHT), BACKGROUND + (255,))

    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse((-160, -220, 620, 520), fill=color[:3] + (70,))
    glow_draw.ellipse((760, 300, 1400, 900), fill=color[:3] + (28,))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    image.alpha_composite(glow)

    draw = ImageDraw.Draw(image)
    # Rahmen mit doppelter Linie in der Materialfarbe
    draw.rounded_rectangle((24, 24, WIDTH - 24, HEIGHT - 24), radius=8, outline=_blend(color, 150), width=3)
    draw.rounded_rectangle((36, 36, WIDTH - 36, HEIGHT - 36), radius=6, outline=_blend(color, 60), width=1)

    # Emblem links: drei Ringe (außen zart, innen satt), dunkle Fläche mit Materialschimmer, Rangzeichen
    cx, cy, radius = 250, 300, 150
    for offset, alpha in ((22, 40), (12, 90), (0, 255)):
        draw.ellipse((cx - radius - offset, cy - radius - offset, cx + radius + offset, cy + radius + offset), outline=_blend(color, alpha), width=4)
    draw.ellipse((cx - radius + 10, cy - radius + 10, cx + radius - 10, cy + radius - 10), fill=_blend(color, 34))
    draw.ellipse((cx - radius + 26, cy - radius + 26, cx + radius - 26, cy + radius - 26), outline=_blend(color, 70), width=1)
    rank = int(payload.get("rank") or 0)
    if rank == 8:
        draw.polygon(_star(cx, cy + 4, 78, 34), fill=color)
        draw.polygon(_star(cx, cy + 4, 46, 20), fill=_blend(color, 60))
    else:
        glyph = ROMAN.get(rank, str(rank or "•"))
        glyph_font = _font(120 if len(glyph) < 3 else 92)
        box = draw.textbbox((0, 0), glyph, font=glyph_font)
        draw.text((cx - (box[2] - box[0]) / 2 - box[0], cy - (box[3] - box[1]) / 2 - box[1] - 6), glyph, font=glyph_font, fill=color)
    material_font = _font(26)
    material = str(payload.get("material_name") or "").upper()
    mbox = draw.textbbox((0, 0), material, font=material_font)
    draw.text((cx - (mbox[2] - mbox[0]) / 2, cy + radius + 26), material, font=material_font, fill=color)

    # Text rechts
    left, right = 470, WIDTH - 70
    max_width = right - left
    kicker_font = _font(24)
    draw.text((left, 96), "ERFOLG FREIGESCHALTET", font=kicker_font, fill=color)
    group_font = _font(30, bold=False)
    draw.text((left, 140), _ellipsis(draw, str(payload.get("group_name") or ""), group_font, max_width), font=group_font, fill=(255, 255, 255, 170))
    name = str(payload.get("name") or "")
    name_font = _fit(draw, name, 84, max_width, min_size=44)
    draw.text((left, 186), _ellipsis(draw, name, name_font, max_width), font=name_font, fill=(255, 255, 255, 255))
    name_height = draw.textbbox((0, 0), name, font=name_font)[3]
    y = 186 + name_height + 30
    description = str(payload.get("description") or "")
    if description:
        body_font = _font(28, bold=False)
        for line in _wrap(draw, description, body_font, max_width, max_lines=2):
            draw.text((left, y), line, font=body_font, fill=(255, 255, 255, 150))
            y += 40
        y += 12
    user = payload.get("user") or {}
    person_font = _font(36)
    person = _ellipsis(draw, str(user.get("display_name") or "Spieler"), person_font, max_width - 260)
    draw.text((left, y + 12), person, font=person_font, fill=(255, 255, 255, 235))
    date_label = _date_label(payload.get("earned_at"))
    if date_label:
        date_font = _font(26, bold=False)
        draw.text((left + draw.textlength(person, font=person_font) + 24, y + 22), date_label, font=date_font, fill=(255, 255, 255, 120))

    # Fußzeile: Verein links, Punkte und Seltenheit rechts
    foot_font = _font(24)
    draw.text((70, HEIGHT - 92), _club(payload), font=foot_font, fill=(255, 255, 255, 160))
    percent = float(payload.get("percent") or 0.0)
    holders = int(payload.get("holders") or 0)
    rare_text = f"+{int(payload.get('points') or 0)} Punkte · {('%.1f' % percent).replace('.', ',')} % haben das" if holders else f"+{int(payload.get('points') or 0)} Punkte"
    rare_font = _font(24, bold=False)
    draw.text((right - draw.textlength(rare_text, font=rare_font), HEIGHT - 92), rare_text, font=rare_font, fill=_blend(color, 220))

    return share_image.png(image)
