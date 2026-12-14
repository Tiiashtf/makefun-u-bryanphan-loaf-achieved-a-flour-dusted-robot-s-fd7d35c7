#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted kitchen robot hoists its first sourdough.

Pure-stdlib rasteriser: the scene is drawn with span-filled shapes on a
2048x2048 canvas, box-downsampled to 1024x1024 (which anti-aliases every
edge), and written as a PNG to /output/entry.png.  No assets, no fonts,
no randomness -- the same picture every run.
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W = H = 1024 * S           # working canvas; output is 1024x1024


def C(hexs):
    return bytes((int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16)))


# palette -- warm cream kitchen, mint robot, golden crust
CREAM, PEACH, WALL_LINE = C("#ffeeda"), C("#f6c489"), C("#eec39a")
WOOD, WOOD_D, WOOD_L = C("#b5793f"), C("#8a5527"), C("#d69a58")
MINT, MINT_D, MINT_L = C("#7fd1c0"), C("#4da893"), C("#b5ecdd")
SCREEN, GLOW, INK = C("#173f3d"), C("#8ff5e2"), C("#20302e")
ORANGE, PINK, RED = C("#f28c4b"), C("#ffb3a7"), C("#e4573d")
CRUST, CRUST_D, CRUST_L = C("#d98a3d"), C("#a85f22"), C("#f2b264")
DOUGH, FLOUR, WHITE = C("#ffe3b3"), C("#fffaf0"), C("#ffffff")
YELLOW, LEAF, SKY = C("#ffd95e"), C("#6db56d"), C("#bfe6f2")
SHADOW = C("#d99a63")


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, col):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0)); x1 = min(W, int(x1))
        if x1 <= x0:
            return
        i = (y * W + x0) * 3
        self.px[i:i + (x1 - x0) * 3] = col * (x1 - x0)

    def rect(self, x, y, w, h, col):
        for yy in range(int(y * S), int((y + h) * S)):
            self.span(yy, x * S, (x + w) * S, col)

    def ellipse(self, cx, cy, rx, ry, col):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(yy, cx - dx, cx + dx, col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def rrect(self, x, y, w, h, r, col):
        self.rect(x + r, y, w - 2 * r, h, col)
        self.rect(x, y + r, w, h - 2 * r, col)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, col)

    def polygon(self, pts, col):
        pts = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for a, b in zip(xs[::2], xs[1::2]):
                self.span(yy, a, b, col)

    def line(self, x0, y0, x1, y1, width, col):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) / 3))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, width / 2, col)

    def curve(self, p0, p1, p2, width, col):
        steps = 48
        prev = p0
        for i in range(1, steps + 1):
            t = i / steps
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            self.line(prev[0], prev[1], x, y, width, col)
            prev = (x, y)

    def arc(self, cx, cy, rx, ry, a0, a1, width, col):
        steps = 40
        prev = None
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], width, col)
            prev = p

    def blend_ellipse(self, cx, cy, rx, ry, col, alpha):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        r, g, b = col
        for yy in range(max(0, int(cy - ry)), min(H, int(cy + ry) + 1)):
            t = (yy - cy) / ry
            if abs(t) >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            base = yy * W * 3
            for xx in range(max(0, int(cx - dx)), min(W, int(cx + dx))):
                i = base + xx * 3
                self.px[i] += int((r - self.px[i]) * alpha)
                self.px[i + 1] += int((g - self.px[i + 1]) * alpha)
                self.px[i + 2] += int((b - self.px[i + 2]) * alpha)

    def star(self, cx, cy, r, col):
        pts = []
        for i in range(8):
            a = math.pi / 4 * i - math.pi / 2
            rad = r if i % 2 == 0 else r * 0.34
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
        self.polygon(pts, col)


def tilted_ellipse(cx, cy, rx, ry, deg, sag=0.0):
    """Outline points of a tilted ellipse; sag droops the lower-right."""
    a = math.radians(deg)
    pts = []
    for i in range(72):
        t = 2 * math.pi * i / 72
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        x = cx + ex * math.cos(a) - ey * math.sin(a)
        y = cy + ex * math.sin(a) + ey * math.cos(a)
        if sag and math.cos(t) > 0 and math.sin(t) > 0:
            y += sag * math.cos(t) * math.sin(t) * 2
            x += sag * 0.35 * math.cos(t) * math.sin(t)
        pts.append((x, y))
    return pts


def flour_puff(cv, cx, cy, scale):
    for dx, dy, r in ((-46, 8, 34), (-14, -16, 42), (24, -10, 38),
                      (52, 12, 28), (2, 16, 36)):
        cv.blend_ellipse(cx + dx * scale, cy + dy * scale,
                         r * scale, r * 0.78 * scale, WHITE, 0.82)


FONT = {
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    " ": ["00000"] * 7,
}


def draw_text(cv, text, cx, y, cell, col):
    width = len(text) * 6 * cell - cell
    x = cx - width / 2
    for ch in text:
        glyph = FONT[ch]
        for row in range(7):
            for col_i in range(5):
                if glyph[row][col_i] == "1":
                    cv.rrect(x + col_i * cell, y + row * cell,
                             cell * 0.92, cell * 0.92, cell * 0.3, col)
        x += 6 * cell


def kitchen(cv):
    # warm wall gradient
    for yy in range(H):
        t = yy / H
        col = bytes(int(CREAM[i] + (PEACH[i] - CREAM[i]) * t) for i in range(3))
        cv.span(yy, 0, W, col)
    # faint wall tiles
    for y in range(70, 800, 92):
        cv.rect(0, y, 1024, 3, WALL_LINE)
    for row, y in enumerate(range(70, 800, 92)):
        off = 60 if row % 2 else 0
        for x in range(off, 1024, 124):
            cv.rect(x, y, 3, 92, WALL_LINE)
    # arched window, left, with morning sun
    cv.rrect(56, 120, 210, 330, 100, WOOD_L)
    cv.rrect(72, 136, 178, 298, 86, SKY)
    cv.circle(196, 216, 42, YELLOW)
    cv.ellipse(128, 330, 74, 30, WHITE)
    cv.ellipse(206, 356, 62, 26, WHITE)
    cv.rect(156, 136, 10, 298, WOOD_L)
    cv.rect(72, 282, 178, 10, WOOD_L)
    # shelf with jars, right
    cv.rect(782, 300, 206, 16, WOOD)
    cv.rect(782, 452, 206, 16, WOOD)
    for x, col, h in ((800, RED, 74), (856, YELLOW, 92), (916, LEAF, 66)):
        cv.rrect(x, 300 - h, 46, h, 10, col)
        cv.rect(x + 4, 300 - h - 12, 38, 14, WOOD_D)
    for x, col in ((806, MINT), (872, ORANGE), (930, PINK)):
        cv.rrect(x, 452 - 58, 42, 58, 10, col)
        cv.rect(x + 3, 452 - 70, 36, 13, WOOD_D)
    # bunting across the top corners
    for x0, x1 in ((0, 330), (694, 1024)):
        cv.curve((x0, 26), ((x0 + x1) / 2, 96), (x1, 26), 4, WOOD_D)
        cols = [RED, YELLOW, MINT, ORANGE, PINK]
        for i in range(5):
            t = 0.12 + 0.19 * i
            x = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * (x0 + x1) / 2 + t * t * x1
            y = (1 - t) ** 2 * 26 + 2 * (1 - t) * t * 96 + t * t * 26
            cv.polygon([(x - 24, y), (x + 24, y), (x, y + 52)], cols[i])
    # pendant lamps
    for x in (150, 874):
        cv.line(x, 0, x, 74, 5, INK)
        cv.polygon([(x - 46, 122), (x + 46, 122), (x + 20, 70), (x - 20, 70)], RED)
        cv.circle(x, 128, 15, YELLOW)
        cv.blend_ellipse(x, 150, 74, 44, YELLOW, 0.20)
    # counter
    cv.rect(0, 812, 1024, 212, WOOD)
    cv.rect(0, 812, 1024, 26, WOOD_L)
    for x in range(40, 1024, 128):
        cv.rect(x, 846, 4, 178, WOOD_D)
    cv.rect(0, 838, 1024, 5, WOOD_D)


def counter_props(cv):
    # flour sack, left -- the other contestant in the fight
    cv.ellipse(150, 828, 96, 20, SHADOW)
    cv.polygon([(88, 700), (212, 700), (228, 826), (72, 826)], C("#e8d3ae"))
    cv.rrect(84, 676, 132, 42, 16, C("#d9bd8a"))
    cv.ellipse(150, 682, 52, 18, FLOUR)
    cv.circle(150, 764, 34, WHITE)
    cv.line(150, 792, 150, 740, 6, C("#c9a24d"))
    for dy in (0, 14, 28):
        cv.line(150, 748 + dy, 132, 734 + dy, 6, C("#c9a24d"))
        cv.line(150, 748 + dy, 168, 734 + dy, 6, C("#c9a24d"))
    cv.blend_ellipse(150, 838, 120, 16, WHITE, 0.55)
    # rolling pin + eggs, right
    cv.ellipse(884, 832, 104, 18, SHADOW)
    cv.rrect(796, 788, 178, 40, 20, WOOD_L)
    cv.rrect(764, 798, 40, 20, 10, WOOD_D)
    cv.rrect(966, 798, 40, 20, 10, WOOD_D)
    cv.ellipse(876, 764, 58, 24, MINT_D)
    cv.ellipse(876, 756, 58, 22, MINT_L)
    for x in (846, 878, 908):
        cv.ellipse(x, 748, 17, 22, C("#fff3dd"))


def robot(cv):
    # soft shadow + stubby feet on the counter
    cv.blend_ellipse(512, 842, 238, 34, C("#7c4a20"), 0.35)
    for x in (432, 592):
        cv.rrect(x - 30, 786, 60, 44, 14, MINT_D)
        cv.rrect(x - 52, 822, 104, 30, 15, ORANGE)
        cv.blend_ellipse(x - 18, 830, 26, 9, WHITE, 0.75)
    # body
    cv.rrect(382, 596, 260, 226, 72, MINT)
    cv.rrect(382, 596, 260, 226, 72, MINT)
    cv.ellipse(512, 640, 112, 46, MINT_L)
    # apron, already losing to the flour
    cv.polygon([(424, 618), (600, 618), (636, 812), (388, 812)], FLOUR)
    cv.polygon([(424, 618), (600, 618), (610, 672), (414, 672)], C("#f3e3c2"))
    cv.line(452, 618, 470, 560, 15, FLOUR)
    cv.line(572, 618, 554, 560, 15, FLOUR)
    cv.rrect(466, 716, 92, 66, 14, C("#f3e3c2"))
    cv.polygon([(512, 758), (486, 732), (512, 724), (538, 732)], RED)  # heart-ish patch
    cv.circle(499, 734, 13, RED); cv.circle(525, 734, 13, RED)
    for x, y, r in ((448, 690, 22), (584, 700, 17), (500, 800, 15), (610, 786, 12)):
        cv.blend_ellipse(x, y, r, r * 0.7, WHITE, 0.9)
    # flour handprint on the apron
    cv.circle(446, 752, 13, WHITE)
    for dx, dy in ((-16, -16), (-6, -22), (6, -22), (16, -14)):
        cv.ellipse(446 + dx, 752 + dy, 6, 11, WHITE)
    # neck + head
    cv.rrect(478, 552, 68, 52, 14, MINT_D)
    cv.circle(512, 578, 17, YELLOW)
    cv.circle(512, 578, 9, ORANGE)
    cv.rrect(318, 336, 388, 252, 96, MINT)
    cv.ellipse(512, 372, 168, 42, MINT_L)
    # face screen
    cv.rrect(352, 368, 320, 192, 78, SCREEN)
    cv.blend_ellipse(430, 402, 92, 30, WHITE, 0.14)
    # hopeful round eye (left), proud squint (right) -- both glowing
    cv.blend_ellipse(440, 458, 52, 52, GLOW, 0.30)
    cv.ellipse(440, 458, 30, 38, GLOW)
    cv.ellipse(440, 466, 17, 24, SCREEN)
    cv.circle(430, 442, 10, WHITE)
    cv.circle(452, 478, 5, WHITE)
    cv.blend_ellipse(586, 458, 54, 40, GLOW, 0.30)
    cv.arc(586, 466, 34, 26, 195, 345, 15, GLOW)          # squinting happy arc
    cv.line(548, 420, 578, 408, 11, GLOW)                  # raised brow
    cv.line(398, 414, 452, 404, 11, GLOW)
    # cheeks + open proud smile with a tiny tongue
    cv.blend_ellipse(396, 512, 34, 20, PINK, 0.75)
    cv.blend_ellipse(632, 512, 34, 20, PINK, 0.75)
    cv.arc(512, 492, 42, 36, 25, 155, 14, GLOW)
    # flour dusted across face and screen corner
    for x, y, r in ((382, 396, 30), (648, 392, 24), (620, 540, 20),
                    (404, 546, 16), (512, 382, 18)):
        cv.blend_ellipse(x, y, r, r * 0.66, WHITE, 0.85)
    for x, y in ((420, 420), (606, 500), (470, 548), (660, 470), (366, 486)):
        cv.circle(x, y, 5, WHITE)


def arms_and_loaf(cv):
    # arms bent wide, hoisting with everything it has
    for sx, ex, hx, hy in ((400, 292, 344, 352), (624, 732, 680, 316)):
        cv.line(sx, 640, ex, 512, 54, MINT_D)
        cv.line(ex, 512, hx, hy + 30, 48, MINT)
        cv.circle(ex, 512, 32, ORANGE)
        cv.circle(ex, 512, 16, YELLOW)
    # board, tilted hard -- the loaf is already sliding right
    board = [(216, 356), (792, 252), (810, 300), (234, 408)]
    cv.polygon([(x, y + 18) for x, y in board], WOOD_D)
    cv.polygon(board, WOOD_L)
    cv.line(248, 368, 788, 272, 6, WOOD)
    cv.line(256, 392, 796, 294, 6, WOOD)
    cv.circle(840, 262, 27, WOOD_L)
    cv.circle(840, 262, 12, WOOD_D)
    # the loaf: golden, lopsided, sagging off the right side
    cv.polygon(tilted_ellipse(536, 204, 238, 128, -9, sag=52), CRUST_D)
    cv.polygon(tilted_ellipse(528, 190, 238, 128, -9, sag=52), CRUST)
    cv.polygon(tilted_ellipse(492, 152, 188, 86, -11, sag=22), CRUST_L)
    cv.polygon(tilted_ellipse(458, 126, 128, 50, -12), DOUGH)
    # drooping flap sliding over the board's edge
    cv.polygon(tilted_ellipse(752, 276, 70, 56, 26), CRUST)
    cv.polygon(tilted_ellipse(744, 262, 52, 40, 26), CRUST_L)
    cv.ellipse(786, 330, 19, 30, CRUST)      # a drip of dough about to fall
    cv.circle(790, 374, 11, CRUST_L)
    # diagonal scoring slashes, opened up in the oven
    for x, y in ((396, 150), (502, 124), (608, 122)):
        cv.line(x - 44, y + 34, x + 40, y - 30, 20, DOUGH)
        cv.line(x - 44, y + 40, x + 40, y - 24, 6, CRUST_D)
    # flour dust + crust freckles
    for x, y, r in ((360, 206, 36), (668, 168, 30), (548, 84, 26)):
        cv.blend_ellipse(x, y, r, r * 0.55, WHITE, 0.75)
    for x, y in ((348, 248), (452, 264), (596, 240), (700, 212), (500, 206)):
        cv.circle(x, y, 7, CRUST_D)
    # mitten hands gripping the board's front edge, in front of it
    for hx, hy in ((344, 382), (680, 322)):
        cv.circle(hx, hy, 36, MINT)
        for dx in (-24, 0, 24):
            cv.ellipse(hx + dx, hy - 32, 12, 18, MINT_L)
        cv.blend_ellipse(hx, hy - 10, 27, 15, WHITE, 0.85)
    # flour clouds bursting at both ends of the board
    flour_puff(cv, 214, 322, 0.8)
    flour_puff(cv, 824, 216, 0.75)
    flour_puff(cv, 512, 52, 0.6)
    # falling flour + crumbs
    for x, y in ((272, 446), (756, 424), (668, 462),
                    (348, 482), (512, 330), (836, 348)):
        cv.circle(x, y, 7, WHITE)
    for x, y in ((292, 478), (728, 462), (632, 392)):
        cv.circle(x, y, 8, CRUST)
    # sparkles of triumph
    for x, y, r in ((188, 158, 24), (866, 128, 28), (892, 338, 20),
                    (146, 478, 18), (512, 34, 20)):
        cv.star(x, y, r, YELLOW)


def banner(cv):
    # ribbon sign on the counter front: the punchline, spelled out
    cv.polygon([(150, 918), (214, 896), (214, 972), (150, 950), (180, 934)], RED)
    cv.polygon([(874, 918), (810, 896), (810, 972), (874, 950), (844, 934)], RED)
    cv.rrect(206, 888, 612, 92, 26, FLOUR)
    for x in (238, 786):
        cv.circle(x, 934, 10, ORANGE)
    draw_text(cv, "LOAF ACHIEVED!", 512, 910, 6.6, C("#8a4b1d"))


def render():
    cv = Canvas()
    kitchen(cv)
    counter_props(cv)
    robot(cv)
    arms_and_loaf(cv)
    banner(cv)
    # box-downsample 2048 -> 1024
    src, out = cv.px, bytearray(1024 * 1024 * 3)
    row = W * 3
    for y in range(1024):
        a = (2 * y) * row
        b = a + row
        o = y * 1024 * 3
        for x in range(1024):
            i = a + x * 6
            j = b + x * 6
            out[o] = (src[i] + src[i + 3] + src[j] + src[j + 3]) >> 2
            out[o + 1] = (src[i + 1] + src[i + 4] + src[j + 1] + src[j + 4]) >> 2
            out[o + 2] = (src[i + 2] + src[i + 5] + src[j + 2] + src[j + 5]) >> 2
            o += 3
    return out


def write_png(path, rgb):
    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    os.makedirs("/output", exist_ok=True)
    write_png("/output/entry.png", render())


if __name__ == "__main__":
    main()
