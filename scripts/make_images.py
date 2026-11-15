#!/usr/bin/env python3
"""
Maakt alle beelden voor De week in commentaren uit één foto van Wikimedia Commons.

Bron:   "Binnenhof, Den Haag 2019" door Frans Berkelaar, CC BY 2.0
        https://commons.wikimedia.org/wiki/File:Binnenhof,_Den_Haag_2019.jpg
Uitvoer:
  app/img/hero.jpg            startpagina (titel komt er in HTML/CSS overheen)
  app/img/cover.jpg           podcastcover 3000x3000 met titel (feed, min. 1400x1400)
  app/icons/icon-192.png      PWA-icoon
  app/icons/icon-512.png      PWA-icoon
  app/icons/icon-maskable-512.png  PWA-icoon met veilige marge (Android)
  app/icons/apple-touch-icon.png   iPhone-beginscherm (180x180)

Gebruik:  python scripts/make_images.py      (eenmalig; de beelden staan in de repo)
Vereist:  pip install pillow
"""
from __future__ import annotations

import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SRC_URL = "https://upload.wikimedia.org/wikipedia/commons/7/7f/Binnenhof%2C_Den_Haag_2019.jpg"
SRC = ROOT / "assets" / "binnenhof-original.jpg"   # niet in git (10 MB); wordt opnieuw gedownload
TITLE = ["De week in", "commentaren"]
CREAM = (246, 240, 228)


def font(size: int) -> ImageFont.FreeTypeFont:
    for name in ("georgiab.ttf", "DejaVuSerif-Bold.ttf", "LiberationSerif-Bold.ttf"):
        for base in ("C:/Windows/Fonts/", "/usr/share/fonts/truetype/dejavu/", ""):
            try:
                return ImageFont.truetype(base + name, size)
            except OSError:
                continue
    return ImageFont.load_default()


def source() -> Image.Image:
    if not SRC.exists():
        SRC.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(SRC_URL, headers={"User-Agent": "week-in-commentaren/1.0"})
        SRC.write_bytes(urllib.request.urlopen(req).read())
    return Image.open(SRC).convert("RGB")


def square(im: Image.Image, center_x: float = 0.56) -> Image.Image:
    """Square crop around the Mauritshuis/Torentje, away from the people at the far left."""
    w, h = im.size
    side = h
    left = int(min(max(w * center_x - side / 2, 0), w - side))
    return im.crop((left, 0, left + side, side))


def darken(im: Image.Image, top: float, bottom: float, base: float = 0.0) -> Image.Image:
    """Vertical dark gradient: opacity `top` at the top, `bottom` at the bottom, at least `base`."""
    w, h = im.size
    shade = Image.new("L", (1, h))
    for y in range(h):
        t = y / (h - 1)
        a = top * (1 - t) ** 1.6 + bottom * t ** 2.2
        shade.putpixel((0, y), int(255 * min(0.92, max(base, a))))
    shade = shade.resize((w, h))
    black = Image.new("RGB", (w, h), (8, 10, 16))
    return Image.composite(black, im, shade)


def title_block(im: Image.Image, top_frac: float, size_frac: float, lines=TITLE) -> Image.Image:
    d = ImageDraw.Draw(im)
    w, h = im.size
    f = font(int(w * size_frac))
    y = h * top_frac
    for line in lines:
        box = d.textbbox((0, 0), line, font=f)
        tw, th = box[2] - box[0], box[3] - box[1]
        x = (w - tw) / 2 - box[0]
        # soft shadow for legibility on any part of the photo
        for dx, dy in ((0, 3), (2, 2), (-2, 2)):
            d.text((x + dx * w / 1000, y + dy * w / 1000), line, font=f, fill=(0, 0, 0))
        d.text((x, y), line, font=f, fill=CREAM)
        y += th * 1.28
    return im


def main() -> None:
    im = source()
    im = ImageEnhance.Contrast(im).enhance(1.04)

    img_dir = ROOT / "app" / "img"
    icon_dir = ROOT / "app" / "icons"
    img_dir.mkdir(parents=True, exist_ok=True)
    icon_dir.mkdir(parents=True, exist_ok=True)

    # Hero: wide crop; the dark layer and title are added in CSS so the text stays sharp.
    hero = im.crop((int(im.width * 0.12), 0, im.width, im.height))
    hero.thumbnail((2000, 2000))
    hero.save(img_dir / "hero.jpg", quality=82, optimize=True, progressive=True)

    # Podcast cover, 3000x3000 (Apple asks for 1400-3000 px, RGB jpg).
    sq = square(im)
    cover = sq.resize((3000, 3000), Image.LANCZOS)
    cover = darken(cover, top=0.80, bottom=0.35, base=0.18)
    cover = title_block(cover, top_frac=0.075, size_frac=0.105)
    cover.save(img_dir / "cover.jpg", quality=88, optimize=True)

    # Icons: same picture, title in big letters, stronger dark layer (small sizes).
    def icon(size: int, pad: float = 0.0) -> Image.Image:
        base = sq.resize((size, size), Image.LANCZOS)
        base = darken(base, top=0.88, bottom=0.55, base=0.35)
        inner = 1 - 2 * pad
        return title_block(base, top_frac=pad + 0.12 * inner, size_frac=0.112 * inner)

    icon(192).save(icon_dir / "icon-192.png", optimize=True)
    icon(512).save(icon_dir / "icon-512.png", optimize=True)
    icon(512, pad=0.1).save(icon_dir / "icon-maskable-512.png", optimize=True)
    icon(180).save(icon_dir / "apple-touch-icon.png", optimize=True)
    print("Beelden gemaakt in app/img en app/icons")


if __name__ == "__main__":
    main()
