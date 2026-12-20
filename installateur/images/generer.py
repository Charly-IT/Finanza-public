"""Dessine les images de l'installateur aux couleurs du thème Améthyste (Pillow).

  python installateur/images/generer.py   → fond.png, panneau.png, logo.png dans ce dossier"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
ICON = HERE.parents[1] / "src" / "finanza" / "web" / "icons" / "icon-512.png"
BG = (14, 13, 17)
ACC = (207, 166, 223)
ACC2 = (167, 127, 186)


def _font(size: int, bold: bool = True):
    for name in (("seguisb.ttf", "segoeuib.ttf") if bold else ("segoeui.ttf",)):
        p = Path("C:/Windows/Fonts") / name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default(size)


def _glow(size, spots):
    """Fond sombre avec halos de couleur très doux."""
    w, h = size
    img = Image.new("RGB", size, BG)
    layer = Image.new("RGB", size, (0, 0, 0))
    d = ImageDraw.Draw(layer)
    for (cx, cy, r, col) in spots:
        d.ellipse([cx * w - r, cy * h - r, cx * w + r, cy * h + r], fill=col)
    layer = layer.filter(ImageFilter.GaussianBlur(max(w, h) / 7))
    return Image.blend(img, Image.composite(layer, img, Image.new("L", size, 255)), 0.55)


def _curve(img, y0, amp, col, width, k=3):
    """Courbe lissée : dessinée 3 fois plus grande puis réduite (bords nets, sans escaliers)."""
    w, h = img.size
    big = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    pts = [(x * k, (y0 - amp * (0.35 * math.sin(x / w * 7.5) + x / w * 0.9 + 0.12 * math.sin(x / w * 23))) * k)
           for x in [i / 2 for i in range(0, 2 * w + 1)]]
    ImageDraw.Draw(big).line(pts, fill=col, width=width * k, joint="curve")
    img.paste(big.resize((w, h), Image.LANCZOS), (0, 0), big.resize((w, h), Image.LANCZOS))


def fond():
    """Fond de toutes les pages : sombre, un halo violet en haut à gauche, une courbe très discrète en bas."""
    w, h = 1600, 1200
    img = _glow((w, h), [(0.12, 0.05, 520, (90, 58, 110)), (0.95, 1.0, 600, (60, 40, 80))])
    img.save(HERE / "fond.png", optimize=True)


def panneau():
    """Panneau de gauche (bienvenue et fin) : logo, nom, courbe montante."""
    w, h = 410, 797
    img = _glow((w, h), [(0.5, 0.32, 260, (120, 78, 140)), (0.2, 1.0, 300, (70, 45, 90))])
    _curve(img, h * 0.92, h * 0.25, (*ACC, 90), 4)
    _curve(img, h * 0.97, h * 0.18, (*ACC2, 50), 3)
    d = ImageDraw.Draw(img, "RGBA")
    ic = Image.open(ICON).convert("RGBA").resize((168, 168), Image.LANCZOS)
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([w / 2 - 84, 196, w / 2 + 84, 364], 40, fill=(0, 0, 0, 140))
    img.paste(sh.filter(ImageFilter.GaussianBlur(18)), (0, 0), sh.filter(ImageFilter.GaussianBlur(18)))
    img.paste(ic, (int(w / 2 - 84), 180), ic)
    f = _font(58)
    t = "Finanza"
    tw = d.textlength(t, font=f)
    d.text(((w - tw) / 2, 388), t, font=f, fill=(245, 240, 248))
    img.save(HERE / "panneau.png", optimize=True)


def logo():
    """Petit logo en haut à droite des autres pages."""
    ic = Image.open(ICON).convert("RGBA").resize((140, 140), Image.LANCZOS)
    ic.save(HERE / "logo.png", optimize=True)


if __name__ == "__main__":
    fond()
    panneau()
    logo()
    print("Images prêtes dans", HERE)
