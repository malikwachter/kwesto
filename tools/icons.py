"""Creates the app icons (PNG) from the pixel hero. Standard library only.
Run:  python3 tools/icons.py
"""
import struct
import zlib
from pathlib import Path

COLORS = {"k": (14, 16, 36), "s": (242, 194, 155), "n": (138, 90, 59), "N": (90, 58, 36),
          "r": (226, 73, 47), "b": (74, 127, 181), "y": (245, 197, 66), "w": (232, 232, 240)}
HERO = ["......kkkk......", "....kknnnnkk....", "...knnnnnnnnk...", "...knssssssnk...",
        "...kskssssksk...", "...kssssssssk...", "...kssrrrrssk...", "....kksssskk....",
        "...kbbbbbbbbk...", "..kbbbbyybbbbk..", "..ksbbbbbbbbsk..", "...kbbbbbbbbk...",
        "...kNNNkkNNNk...", "...kNNk..kNNk...", "..kkkkk..kkkkk.."]
NIGHT, GOLD = (27, 31, 58), (245, 197, 66)


def png(path, size, border, content_share):
    pixels = [[NIGHT] * size for _ in range(size)]
    for y in range(size):            # golden frame
        for x in range(size):
            if border and (x < border or y < border or x >= size - border or y >= size - border):
                pixels[y][x] = GOLD
    grid = 16
    dot = int(size * content_share / grid)
    offset_x = (size - grid * dot) // 2
    offset_y = (size - len(HERO) * dot) // 2
    for gy, row in enumerate(HERO):
        for gx, char in enumerate(row):
            if char in COLORS:
                for y in range(dot):
                    for x in range(dot):
                        pixels[offset_y + gy * dot + y][offset_x + gx * dot + x] = COLORS[char]
    raw = b"".join(b"\x00" + bytes(c for p in row for c in p) for row in pixels)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    content = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    Path(path).write_bytes(content)


target = Path(__file__).resolve().parent.parent / "app" / "static" / "icons"
target.mkdir(parents=True, exist_ok=True)
png(target / "icon-192.png", 192, 8, 0.75)
png(target / "icon-512.png", 512, 20, 0.75)
png(target / "maskable-512.png", 512, 0, 0.55)   # Android cuts the edge off in a circle
print("Icons created in", target)
