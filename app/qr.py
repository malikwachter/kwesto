"""QR codes, standard library only: for the two-factor setup the authenticator app on the phone
scans the otpauth:// link (totp.py) from the screen.

Only what that needs: byte mode, error correction level M (15 % may be damaged), versions 1-20
(up to 666 bytes). The steps follow the QR standard (ISO/IEC 18004):
  1. the text as bits (mode, length, bytes, padding)
  2. split into blocks, each with Reed-Solomon error correction
  3. place the fixed patterns (finders, timing, alignment) and the bits in a zigzag
  4. try all 8 masks and keep the one a scanner reads best (lowest penalty)

encode() returns the rows as strings of "1" (dark) and "0" (light), without the quiet zone:
the page draws them (settings.js, qrSvg).
"""

# Level M per version: (error correction codewords per block, [(blocks, data codewords per block), ...])
BLOCKS = {
    1: (10, [(1, 16)]), 2: (16, [(1, 28)]), 3: (26, [(1, 44)]), 4: (18, [(2, 32)]),
    5: (24, [(2, 43)]), 6: (16, [(4, 27)]), 7: (18, [(4, 31)]), 8: (22, [(2, 38), (2, 39)]),
    9: (22, [(3, 36), (2, 37)]), 10: (26, [(4, 43), (1, 44)]), 11: (30, [(1, 50), (4, 51)]),
    12: (22, [(6, 36), (2, 37)]), 13: (22, [(8, 37), (1, 38)]), 14: (24, [(4, 40), (5, 41)]),
    15: (24, [(5, 41), (5, 42)]), 16: (28, [(7, 45), (3, 46)]), 17: (28, [(10, 46), (1, 47)]),
    18: (26, [(9, 43), (4, 44)]), 19: (26, [(3, 44), (11, 45)]), 20: (26, [(3, 41), (13, 42)]),
}
LEVEL_M = 0b00   # the two "error correction level" bits of the format information
MASKS = [
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0,
    lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
]


# ---------------------------------------------------------------------------
# Reed-Solomon error correction (in the field GF(256) the QR standard uses)
# ---------------------------------------------------------------------------
def gf_multiply(x, y):
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def rs_divisor(degree):
    """The generator polynomial (x - 1)(x - 2)(x - 4)… with `degree` factors, highest term left out."""
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = gf_multiply(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = gf_multiply(root, 0x02)
    return result


def rs_remainder(data, divisor):
    result = [0] * len(divisor)
    for byte in data:
        factor = byte ^ result.pop(0)
        result.append(0)
        for i, coefficient in enumerate(divisor):
            result[i] ^= gf_multiply(coefficient, factor)
    return result


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
def pick_version(length):
    for version, (_, groups) in BLOCKS.items():
        length_bits = 8 if version < 10 else 16
        if 4 + length_bits + 8 * length <= 8 * sum(n * k for n, k in groups):
            return version
    raise ValueError("too long for a QR code")


def codewords(data, version):
    """The bytes in the order they are placed: data and error correction, block by block interleaved."""
    ecc_length, groups = BLOCKS[version]
    capacity = sum(n * k for n, k in groups)
    bits = [0, 1, 0, 0]   # byte mode
    length_bits = 8 if version < 10 else 16
    bits += [(len(data) >> i) & 1 for i in reversed(range(length_bits))]
    for byte in data:
        bits += [(byte >> i) & 1 for i in reversed(range(8))]
    bits += [0] * min(4, capacity * 8 - len(bits))   # terminator
    bits += [0] * (-len(bits) % 8)
    full = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0
    while len(full) < capacity:
        full.append((0xEC, 0x11)[pad % 2])
        pad += 1
    divisor = rs_divisor(ecc_length)
    blocks, start = [], 0
    for count, size in groups:
        for _ in range(count):
            block = full[start:start + size]
            blocks.append((block, rs_remainder(block, divisor)))
            start += size
    result = []
    for i in range(max(len(b) for b, _ in blocks)):
        result += [b[i] for b, _ in blocks if i < len(b)]
    for i in range(ecc_length):
        result += [e[i] for _, e in blocks]
    return result


# ---------------------------------------------------------------------------
# The picture
# ---------------------------------------------------------------------------
class Matrix:
    def __init__(self, version):
        self.version = version
        self.size = 17 + 4 * version
        self.dark = [[False] * self.size for _ in range(self.size)]
        self.fixed = [[False] * self.size for _ in range(self.size)]   # patterns: no data, no mask

    def put(self, x, y, dark):
        self.dark[y][x] = dark
        self.fixed[y][x] = True

    def draw_patterns(self):
        size = self.size
        for i in range(size):   # timing lines
            self.put(6, i, i % 2 == 0)
            self.put(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):   # the three big squares in the corners
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < size and 0 <= y < size:
                        self.put(x, y, max(abs(dx), abs(dy)) not in (2, 4))
        positions = self.alignment_positions()
        last = len(positions) - 1
        for i, cx in enumerate(positions):   # the small squares, except where a big one is
            for j, cy in enumerate(positions):
                if (i, j) in ((0, 0), (0, last), (last, 0)):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self.put(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)
        self.draw_format(0)   # reserves its place; drawn for real once the mask is chosen
        self.draw_version()

    def alignment_positions(self):
        if self.version == 1:
            return []
        count = self.version // 7 + 2
        step = (self.version * 8 + count * 3 + 5) // (count * 4 - 4) * 2
        return [6] + sorted(self.size - 7 - i * step for i in range(count - 1))

    def draw_format(self, mask):
        data = LEVEL_M << 3 | mask
        rest = data
        for _ in range(10):
            rest = (rest << 1) ^ ((rest >> 9) * 0x537)
        bits = (data << 10 | rest) ^ 0x5412
        bit = lambda i: (bits >> i) & 1 == 1
        size = self.size
        for i in range(6):
            self.put(8, i, bit(i))
        self.put(8, 7, bit(6))
        self.put(8, 8, bit(7))
        self.put(7, 8, bit(8))
        for i in range(9, 15):
            self.put(14 - i, 8, bit(i))
        for i in range(8):
            self.put(size - 1 - i, 8, bit(i))
        for i in range(8, 15):
            self.put(8, size - 15 + i, bit(i))
        self.put(8, size - 8, True)   # always dark

    def draw_version(self):
        if self.version < 7:
            return
        rest = self.version
        for _ in range(12):
            rest = (rest << 1) ^ ((rest >> 11) * 0x1F25)
        bits = self.version << 12 | rest
        for i in range(18):
            dark = (bits >> i) & 1 == 1
            a, b = self.size - 11 + i % 3, i // 3
            self.put(a, b, dark)
            self.put(b, a, dark)

    def draw_data(self, data):
        """Two columns at a time from the right, up and down in turns; column 6 is the timing line."""
        size, i, total = self.size, 0, len(data) * 8
        right = size - 1
        while right >= 1:
            if right == 6:
                right = 5
            upward = (right + 1) & 2 == 0
            for v in range(size):
                y = size - 1 - v if upward else v
                for x in (right, right - 1):
                    if not self.fixed[y][x] and i < total:
                        self.dark[y][x] = (data[i >> 3] >> (7 - (i & 7))) & 1 == 1
                        i += 1
            right -= 2

    def apply_mask(self, mask):
        test = MASKS[mask]
        for y in range(self.size):
            for x in range(self.size):
                if not self.fixed[y][x] and test(x, y):
                    self.dark[y][x] = not self.dark[y][x]

    def penalty(self):
        """How hard the picture is for a scanner: long runs, 2×2 blocks, finder-like stripes, imbalance."""
        size, grid = self.size, self.dark
        lines = grid + [list(column) for column in zip(*grid)]
        score = 0
        for line in lines:
            run = 1
            for a, b in zip(line, line[1:]):
                if a == b:
                    run += 1
                else:
                    score += run - 2 if run >= 5 else 0
                    run = 1
            score += run - 2 if run >= 5 else 0
            padded = [False] * 4 + line + [False] * 4
            for k in range(len(padded) - 10):
                part = padded[k:k + 11]
                if part in (FINDER_LEFT, FINDER_RIGHT):
                    score += 40
        for y in range(size - 1):
            for x in range(size - 1):
                if grid[y][x] == grid[y][x + 1] == grid[y + 1][x] == grid[y + 1][x + 1]:
                    score += 3
        dark = sum(map(sum, grid))
        total = size * size
        score += int(abs(dark * 100 / total - 50) // 5) * 10   # every 5 % away from half dark
        return score


FINDER_LEFT = [True, False, True, True, True, False, True, False, False, False, False]
FINDER_RIGHT = FINDER_LEFT[::-1]


def encode(text):
    data = text.encode()
    version = pick_version(len(data))
    words = codewords(data, version)
    best = None
    for mask in range(8):
        matrix = Matrix(version)
        matrix.draw_patterns()
        matrix.draw_data(words)
        matrix.apply_mask(mask)
        matrix.draw_format(mask)
        score = matrix.penalty()
        if best is None or score < best[0]:
            best = (score, matrix)
    return ["".join("1" if dark else "0" for dark in row) for row in best[1].dark]
