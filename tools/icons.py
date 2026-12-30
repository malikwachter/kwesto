"""Creates the web app's icons (PNG) from the pixel hero, the same one as the game's (SPRITES.hero and HERO_COLORS in
app/static/sprites.js). A test compares the two, so the icons can't stay behind when the hero changes.
- the installed app and the home screen: the whole hero on the default scheme's dark red (icon-192, icon-512, maskable-512)
- the browser tab: only his head on a clear background, the whole hero is too tall for 16 pixels (tab-16, tab-32, tab-48)
Every hero pixel is a square of whole pixels, so nothing gets soft. Standard library only.
Run:  python3 tools/icons.py
"""
import struct
import zlib
from pathlib import Path

# The usual colors the hero uses (k, w, n), then its own body part letters (HERO_COLORS).
COLORS = {"k": "#0e1024", "w": "#e8e8f0", "n": "#8a5a3b",
          "s": "#f2c29b", "S": "#d9a07a", "t": "#856b55", "u": "#775843", "h": "#8a5a3b", "H": "#5a3a24",
          "i": "#4c3220", "I": "#322014", "c": "#4a7fb5", "C": "#2c4f7c", "d": "#294664", "D": "#182b44",
          "L": "#5a3a24", "l": "#322014", "F": "#3b2a22", "f": "#201713"}
HERO = ["......iiiiiiii......", ".....ihhhhhhhhi.....", "....ihhhhhhhhhhi....", "....ihHhhhhhhHhi....",
        "....ihkksssskkhi....", "....tskwsssskwst....", "....uSssssssssSu....", "....tsssskksssst....",
        ".....uSssssssSu.....", "......ukSSSSku......", ".....dkcccccckd.....", "....dccccccccccd....",
        "....dcCccccccCcd....", "...dckcccccccckcd...", "...dckCccccccCkcd...", "...dckCCCCCCCCkcd...",
        "...tsknnnnnnnnkst...", "...ttdccccccccdtt...", "......DCCCCCCD......", "......lLLkkLLl......",
        "......lLLkkLLl......", ".....fFFFkkFFFf.....", ".....ffffffffff....."]
HEAD = [row[4:16] for row in HERO[:10]]   # 12 x 10
GLUT, GOLD, CLEAR = (0x1c, 0x0a, 0x0e, 255), (0xff, 0xc5, 0x3d, 255), (0, 0, 0, 0)
ICONS = Path(__file__).resolve().parent.parent / "app" / "static" / "icons"


def rgba(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5)) + (255,)


def draw(size, rows, dot, background, border=0):
    """The picture in the middle of a square, with a golden frame if border is not 0."""
    pixels = [[background] * size for _ in range(size)]
    for y in range(size):
        for x in range(size):
            if border and (x < border or y < border or x >= size - border or y >= size - border):
                pixels[y][x] = GOLD
    left, top = (size - len(rows[0]) * dot) // 2, (size - len(rows) * dot) // 2
    for gy, row in enumerate(rows):
        for gx, char in enumerate(row):
            if char in COLORS:
                for y in range(dot):
                    for x in range(dot):
                        pixels[top + gy * dot + y][left + gx * dot + x] = rgba(COLORS[char])
    return pixels


def png(pixels):
    size = len(pixels)
    raw = b"".join(b"\x00" + bytes(c for p in row for c in p) for row in pixels)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def pictures():
    """{file name: pixels} of every icon."""
    return {"icon-192.png": draw(192, HERO, 6, GLUT, border=8),
            "icon-512.png": draw(512, HERO, 17, GLUT, border=20),
            "maskable-512.png": draw(512, HERO, 13, GLUT),   # Android cuts the edge off in a circle
            **{f"tab-{size}.png": draw(size, HEAD, size // len(HEAD[0]), CLEAR) for size in (16, 32, 48)}}


if __name__ == "__main__":
    ICONS.mkdir(parents=True, exist_ok=True)
    for name, pixels in pictures().items():
        (ICONS / name).write_bytes(png(pixels))
    print("Icons created in", ICONS)
