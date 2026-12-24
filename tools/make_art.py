"""Draws the icon, the headline words and the background."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QFont, QFontMetricsF, QImage, QPainter
from PySide6.QtWidgets import QApplication

OUT = Path(__file__).resolve().parent.parent / "cdclauncher/resources"
RED, DARK_RED, INK, EDGE = "#c0271f", "#7d1512", "#17151a", "#3b3640"
BONE, SHADE, CYAN = "#e9e2d2", "#b9ad96", "#6fe3e8"
PLAYER = ["..#####..", ".#.....#.", "#..###..#", "#.#..#..#", "#.#..#..#",
          "#..####.#", "#......#.", ".#.......", "..######."]
WORDS = ["PLAY", "UPDATE", "INSTALL", "SWITCH", "CANCEL", "RUNNING",
         "WHAT'S NEW", "MODS", "BACKUPS", "SOUNDPACKS", "SETTINGS",
         "CATACLYSM", "Director's Cut"]


def clapperboard():
    im = Image.new("RGBA", (32, 32))
    d = ImageDraw.Draw(im)
    d.rectangle((2, 13, 29, 29), fill=INK, outline=EDGE)
    for x in range(2, 30):
        for y in range(13, 18):
            d.point((x, y), BONE if (x + y) // 4 % 2 else RED)
    d.line((2, 18, 29, 18), fill="#000000")
    for x in range(2, 30):
        top = 10 - round((x - 2) * 0.27)
        for k in range(5):
            d.point((x, top + k - 1), BONE if (x - k) // 4 % 2 else RED)
        d.point((x, top + 4), SHADE if (x - 4) // 4 % 2 else DARK_RED)
    d.rectangle((2, 10, 4, 13), fill="#8f8a80")
    for j, row in enumerate(PLAYER):
        for i, c in enumerate(row):
            if c == "#":
                d.point((12 + i, 20 + j), CYAN)
    for x, length in ((6, 4), (7, 7), (8, 3), (24, 3), (25, 5)):
        d.line((x, 18, x, 18 + length), fill=RED)
    d.point((7, 26), DARK_RED)
    d.point((25, 24), DARK_RED)
    return im


def small():
    """16 pixels need their own drawing."""
    im = Image.new("RGBA", (16, 16))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 6, 15, 15), fill=INK, outline=EDGE)
    for x in range(16):
        for y in range(3):
            stripe = BONE if (x + y) // 3 % 2 else RED
            d.point((x, 6 + y), stripe)
            d.point((x, 3 - round(x * 0.2) + y), stripe)
    d.rectangle((5, 10, 10, 14), outline=CYAN)
    d.point((8, 12), CYAN)
    d.line((3, 9, 3, 11), fill=RED)
    return im


def icon():
    im = clapperboard()
    im.save(OUT / "icon.png")
    sizes = [small()] + [im.resize((s, s), Image.NEAREST)
                         for s in (32, 64, 128, 256)]
    sizes.insert(2, im.resize((48, 48), Image.LANCZOS))
    sizes[-1].save(OUT / "launcher.ico", append_images=sizes[:-1],
                   sizes=[s.size for s in sizes])


def words():
    folder = OUT / "words"
    folder.mkdir(exist_ok=True)
    font = QFont("Rockwell Condensed")
    font.setPixelSize(160)
    font.setWeight(QFont.Weight.Bold)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 8)
    size = QFontMetricsF(font)
    for word in WORDS:
        im = QImage(int(size.horizontalAdvance(word)) + 8,
                    int(size.height()), QImage.Format.Format_ARGB32)
        im.fill(0)
        p = QPainter(im)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setFont(font)
        p.setPen(Qt.GlobalColor.white)
        p.drawText(QPointF(4, size.ascent()), word)
        p.end()
        name = "".join(c for c in word.lower() if c.isalnum())
        im.save(str(folder / f"{name}.png"))


def small_signs():
    """Tick and arrows for the controls, twice the size they're shown."""
    for name, points in (("check", [(7, 17), (14, 24), (27, 9)]),
                         ("up", [(9, 20), (16, 12), (23, 20)]),
                         ("down", [(9, 12), (16, 20), (23, 12)])):
        im = Image.new("RGBA", (128, 128))
        ImageDraw.Draw(im).line([(x * 4, y * 4) for x, y in points],
                                fill=BONE, width=16, joint="curve")
        im.resize((32, 32), Image.LANCZOS).save(OUT / f"{name}.png")


def background(game):
    art = Image.open(Path(game) / "gfx/loading_screens/loading_img_01.png")
    art.convert("RGB").save(OUT / "background.jpg", quality=88)


if __name__ == "__main__":
    app = QApplication([])
    icon()
    words()
    small_signs()
    background(sys.argv[1])
