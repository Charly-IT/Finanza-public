"""Dessine les images de l'installateur aux couleurs du thème Améthyste (Pillow).

  python installateur/images/generer.py   → fond.png, panneau.png, logo.png dans ce dossier ; finanza.ico et desinstaller.ico au-dessus"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
ICON = HERE.parents[1] / "src" / "finanza" / "web" / "icons" / "icon-512.png"
BG = (14, 13, 17)
ACC = (207, 166, 223)
ACC2 = (167, 127, 186)
TAILLES = (256, 128, 64, 48, 40, 32, 24, 20, 16)      # celles que Windows demande selon l'endroit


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


def _ico(nom, images):
    images[0].save(HERE.parent / nom, sizes=[i.size for i in images], append_images=images[1:])


def finanza():
    """Icône de l'app, nette dans chaque taille."""
    ic = Image.open(ICON).convert("RGBA")
    _ico("finanza.ico", [ic.resize((n, n), Image.LANCZOS) for n in TAILLES])


def desinstaller():
    """Icône de « Désinstaller Finanza » : la corbeille de l'app sur une tuile sombre, dessinée pour chaque taille."""
    traits = [[(4, 7), (20, 7)], [(10, 11), (10, 17)], [(14, 11), (14, 17)], [(6, 7), (7, 20), (17, 20), (18, 7)], [(9, 7), (9, 4), (15, 4), (15, 7)]]
    images = []
    for n in TAILLES:
        k = n * 8                                                      # dessinée huit fois plus grande, puis réduite
        img = Image.new("RGBA", (k, k), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([0, 0, k - 1, k - 1], k * 0.22, fill=(56, 50, 68, 255))
        e = k * (0.62 if n > 24 else 0.74) / 24                        # échelle du dessin, un peu plus grand quand l'icône est petite
        gros = max(e * 1.9, 1.25 * 8)
        for t in traits:
            if n < 24 and t[0][1] == 11:                               # trop petit pour les deux rayures
                continue
            p = [(k / 2 + (x - 12) * e, k / 2 + (y - 12) * e) for x, y in t]
            d.line(p, fill=ACC, width=round(gros), joint="curve")
            for x, y in p:
                d.ellipse([x - gros / 2, y - gros / 2, x + gros / 2, y + gros / 2], fill=ACC)
        images.append(img.resize((n, n), Image.LANCZOS))
    _ico("desinstaller.ico", images)


if __name__ == "__main__":
    fond()
    panneau()
    logo()
    finanza()
    desinstaller()
    print("Images prêtes dans", HERE)
