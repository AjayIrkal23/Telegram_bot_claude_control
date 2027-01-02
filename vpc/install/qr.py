"""A QR code with the standard library (ISO/IEC 18004): bytes, error correction M, versions 1 to 10, which hold 213
bytes; the links and codes of the setup are far shorter. The page and the terminal get the rows as "0" and "1"."""

# version: (error correction bytes of one block, data bytes of each block, positions of the small squares)
VERSIONS = {1: (10, (16,), ()), 2: (16, (28,), (6, 18)), 3: (26, (44,), (6, 22)), 4: (18, (32, 32), (6, 26)),
            5: (24, (43, 43), (6, 30)), 6: (16, (27,) * 4, (6, 34)), 7: (18, (31,) * 4, (6, 22, 38)),
            8: (22, (38, 38, 39, 39), (6, 24, 42)), 9: (22, (36, 36, 36, 37, 37), (6, 26, 46)),
            10: (26, (43, 43, 43, 43, 44), (6, 28, 50))}
MASKS = (lambda x, y: (x + y) % 2, lambda x, y: y % 2, lambda x, y: x % 3, lambda x, y: (x + y) % 3,
         lambda x, y: (x // 3 + y // 2) % 2, lambda x, y: x * y % 2 + x * y % 3,
         lambda x, y: (x * y % 2 + x * y % 3) % 2, lambda x, y: ((x + y) % 2 + x * y % 3) % 2)


def _times(x: int, y: int) -> int:
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _correction(data: list[int], length: int) -> list[int]:
    """Reed-Solomon: the remainder of the data by the generator of that length."""
    generator, root = [0] * (length - 1) + [1], 1
    for _ in range(length):
        for i in range(length):
            generator[i] = _times(generator[i], root) ^ (generator[i + 1] if i + 1 < length else 0)
        root = _times(root, 2)
    rest = [0] * length
    for byte in data:
        factor = byte ^ rest.pop(0)
        rest.append(0)
        rest = [have ^ _times(want, factor) for have, want in zip(rest, generator)]
    return rest


def _codewords(data: bytes) -> tuple[int, list[int]]:
    """(version, all bytes in the order in which they are drawn)."""
    for version, (ecc, sizes, _) in VERSIONS.items():
        head, room = 4 + (16 if version > 9 else 8), sum(sizes) * 8
        if head + 8 * len(data) <= room:
            break
    else:
        raise ValueError("too long for a code of this program")
    bits = f"0100{len(data):0{head - 4}b}" + "".join(f"{byte:08b}" for byte in data)
    bits += "0" * min(4, room - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    words += [(0xEC, 0x11)[i % 2] for i in range(room // 8 - len(words))]
    blocks, at = [], 0
    for size in sizes:
        blocks.append(words[at:at + size])
        at += size
    checks = [_correction(block, ecc) for block in blocks]
    mixed = [block[i] for i in range(max(sizes)) for block in blocks if i < len(block)]
    return version, mixed + [check[i] for i in range(ecc) for check in checks]


class _Picture:
    def __init__(self, version: int):
        self.size = 17 + 4 * version
        self.dark = [[False] * self.size for _ in range(self.size)]
        self.fixed = [[False] * self.size for _ in range(self.size)]

    def set(self, x: int, y: int, dark: bool) -> None:
        if 0 <= x < self.size and 0 <= y < self.size:
            self.dark[y][x], self.fixed[y][x] = bool(dark), True

    def patterns(self, version: int) -> None:
        for i in range(self.size):
            self.set(6, i, i % 2 == 0)
            self.set(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (self.size - 4, 3), (3, self.size - 4)):          # the three large squares
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    self.set(cx + dx, cy + dy, max(abs(dx), abs(dy)) not in (2, 4))
        centres = VERSIONS[version][2]
        for cx in centres:
            for cy in centres:
                if (cx, cy) not in ((6, 6), (6, centres[-1]), (centres[-1], 6)):
                    for dy in range(-2, 3):
                        for dx in range(-2, 3):
                            self.set(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)
        if version > 6:
            rest = version
            for _ in range(12):
                rest = (rest << 1) ^ ((rest >> 11) * 0x1F25)
            for i in range(18):
                bit = ((version << 12 | rest) >> i) & 1
                self.set(self.size - 11 + i % 3, i // 3, bit)
                self.set(i // 3, self.size - 11 + i % 3, bit)

    def format(self, mask: int) -> None:
        rest = mask                                                             # error correction M is 00
        for _ in range(10):
            rest = (rest << 1) ^ ((rest >> 9) * 0x537)
        bits = ((mask << 10) | rest) ^ 0x5412
        first = [(8, i) for i in range(6)] + [(8, 7), (8, 8), (7, 8)] + [(14 - i, 8) for i in range(9, 15)]
        second = [(self.size - 1 - i, 8) for i in range(8)] + [(8, self.size - 15 + i) for i in range(8, 15)]
        for i, ((x, y), (x2, y2)) in enumerate(zip(first, second)):
            self.set(x, y, (bits >> i) & 1)
            self.set(x2, y2, (bits >> i) & 1)
        self.set(8, self.size - 8, True)

    def fill(self, words: list[int]) -> None:
        """Two columns at a time from the right, up and down in turn, round what is fixed."""
        i, right = 0, self.size - 1
        while right >= 1:
            right = 5 if right == 6 else right
            upward = not (right + 1) & 2
            for step in range(self.size):
                y = self.size - 1 - step if upward else step
                for x in (right, right - 1):
                    if not self.fixed[y][x] and i < 8 * len(words):
                        self.dark[y][x] = bool((words[i >> 3] >> (7 - (i & 7))) & 1)
                        i += 1
            right -= 2

    def turn(self, mask: int) -> None:
        for y in range(self.size):
            for x in range(self.size):
                if not self.fixed[y][x] and not MASKS[mask](x, y):
                    self.dark[y][x] = not self.dark[y][x]

    def penalty(self) -> int:
        lines = ["".join("1" if dark else "0" for dark in row) for row in self.dark]
        lines += ["".join(column) for column in zip(*lines)]
        total = 0
        for text in lines:
            run = 1
            for before, now in zip(text, text[1:] + " "):
                if now == before:
                    run += 1
                    continue
                total += run - 2 if run >= 5 else 0
                run = 1
            padded = f"0000{text}0000"
            total += 40 * sum(padded.startswith("1011101", i) and ("0000" in (padded[i - 4:i], padded[i + 7:i + 11]))
                              for i in range(4, len(padded) - 10))
        for above, below in zip(self.dark, self.dark[1:]):
            total += 3 * sum(above[x] == above[x + 1] == below[x] == below[x + 1] for x in range(self.size - 1))
        dark = sum(map(sum, self.dark))
        return total + 10 * (abs(dark * 20 - self.size ** 2 * 10) // self.size ** 2)


def rows(text: str) -> list[str]:
    """The picture without its quiet border of four modules."""
    version, words = _codewords(text.encode())
    picture = _Picture(version)
    picture.patterns(version)
    picture.format(0)
    picture.fill(words)
    scored = []
    for mask in range(8):
        picture.turn(mask)
        picture.format(mask)
        scored.append((picture.penalty(), mask))
        picture.turn(mask)                      # turning twice gives the picture back
    mask = min(scored)[1]
    picture.turn(mask)
    picture.format(mask)
    return ["".join("1" if dark else "0" for dark in row) for row in picture.dark]
