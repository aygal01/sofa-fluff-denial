#!/usr/bin/env python3
"""Sofa Fluff Denial: a proud golden retriever, one exploded cushion,
and absolutely no confession. Pure-stdlib deterministic cartoon renderer:
draws a 1024x1024 editorial-cartoon scene (supersampled 2x, box-downsampled
for anti-aliasing) and writes /output/entry.png."""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W = H = 1024
IW = W * S

INK = (74, 44, 32)         # warm brown cartoon outline
CREAM = (255, 243, 214)
WHITE = (255, 252, 244)
FLUFF = (255, 253, 248)
FLUFF_SH = (203, 220, 235)
GOLD = (232, 164, 62)
GOLD_D = (196, 122, 38)
GOLD_L = (250, 205, 118)
TEAL = (31, 122, 128)
TEAL_D = (20, 88, 97)
TEAL_L = (74, 163, 168)
RED = (205, 72, 58)


class Canvas:
    def __init__(self):
        self.px = bytearray(IW * IW * 3)

    def _span(self, y, x0, x1, col):
        if y < 0 or y >= IW:
            return
        x0 = max(0, x0)
        x1 = min(IW - 1, x1)
        if x1 < x0:
            return
        i = (y * IW + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(col) * n

    def rect(self, x, y, w, h, col):
        x0, x1 = int(x * S), int((x + w) * S) - 1
        for yy in range(int(y * S), int((y + h) * S)):
            self._span(yy, x0, x1, col)

    def ellipse(self, cx, cy, rx, ry, col, outline=None, ow=5):
        if outline:
            self.ellipse(cx, cy, rx + ow, ry + ow, outline)
        for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
            t = ((yy / S) - cy) / ry
            if abs(t) >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(yy, int((cx - dx) * S), int((cx + dx) * S), col)

    def circle(self, cx, cy, r, col, outline=None, ow=5):
        self.ellipse(cx, cy, r, r, col, outline, ow)

    def poly(self, pts, col, outline=None, ow=5):
        if outline:
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            big = []
            for x, y in pts:
                dx, dy = x - cx, y - cy
                d = math.hypot(dx, dy) or 1
                big.append((x + dx / d * ow, y + dy / d * ow))
            self.poly(big, outline)
        ys = [p[1] for p in pts]
        n = len(pts)
        for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
            y = yy / S
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(yy, int(xs[i] * S), int(xs[i + 1] * S), col)

    def line(self, x1, y1, x2, y2, width, col):
        steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 2))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2, col)

    def arc(self, cx, cy, rx, ry, a0, a1, width, col):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 3))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], width, col)
            prev = p

    def rrect(self, x, y, w, h, r, col, outline=None, ow=5):
        if outline:
            self.rrect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow, outline)
        self.rect(x + r, y, w - 2 * r, h, col)
        self.rect(x, y + r, w, h - 2 * r, col)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, col)

    def downsample(self):
        out = bytearray(W * H * 3)
        px, iw = self.px, IW
        for y in range(H):
            r0 = (2 * y) * iw * 3
            r1 = r0 + iw * 3
            o = y * W * 3
            for x in range(W):
                i0 = r0 + x * 6
                i1 = r1 + x * 6
                j = o + x * 3
                out[j] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) >> 2
                out[j + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) >> 2
                out[j + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) >> 2
        return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)

FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "D": ["###..", "#..#.", "#...#", "#...#", "#...#", "#..#.", "###.."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "X": ["#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    " ": ["....."] * 7,
}


def text(c, s, cx, y, scale, col):
    w = len(s) * 6 * scale - scale
    x = cx - w / 2
    for ch in s:
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "#":
                    c.rrect(x + gx * scale, y + gy * scale, scale, scale,
                            scale * 0.32, col)
        x += 6 * scale
    return w


def puff(c, cx, cy, r, seed=0):
    """One cloud of cushion stuffing: shadow lobe, white lobes, ink flecks."""
    lobes = [(0, 0, 1.0), (-0.62, 0.18, 0.66), (0.62, 0.16, 0.7),
             (-0.3, -0.42, 0.62), (0.34, -0.4, 0.66), (0.02, 0.34, 0.72)]
    for dx, dy, k in lobes:
        c.circle(cx + dx * r, cy + dy * r + r * 0.14, r * k, FLUFF_SH)
    for dx, dy, k in lobes:
        c.circle(cx + dx * r, cy + dy * r, r * k, FLUFF)
    for i in range(3):
        a = seed * 1.7 + i * 2.1
        fx, fy = cx + math.cos(a) * r * 0.45, cy + math.sin(a) * r * 0.35
        c.arc(fx, fy, r * 0.22, r * 0.14, a, a + 2.2, max(2.0, r * 0.07),
              (176, 198, 216))


def burst_lines(c, cx, cy):
    for i in range(14):
        a = i * math.pi / 7 + 0.22
        if 0.5 < a < 2.6:            # keep the top clear for the dog's head
            continue
        r0, r1 = 120, 205 + (i % 3) * 34
        c.line(cx + math.cos(a) * r0, cy + math.sin(a) * r0 * 0.72,
               cx + math.cos(a) * r1, cy + math.sin(a) * r1 * 0.72,
               7, (244, 183, 64))


def room(c):
    # wall: warm bands + picture rail + skirting
    for i in range(16):
        t = i / 15
        col = (int(255 - 26 * t), int(238 - 34 * t), int(205 - 52 * t))
        c.rect(0, i * 44, W, 44, col)
    c.rect(0, 690, W, 14, (214, 164, 116))
    # floor boards
    c.rect(0, 704, W, 320, (176, 116, 72))
    for i in range(7):
        y = 704 + i * 46
        c.rect(0, y, W, 5, (146, 90, 54))
        for x in range((i % 3) * 170, W, 340):
            c.rect(x, y, 5, 46, (146, 90, 54))
    for i in range(40):              # wood grain flecks
        x = (i * 263) % 1000 + 8
        y = 722 + (i * 97) % 280
        c.line(x, y, x + 34, y + 2, 3, (196, 138, 90))
    # rug with rings and diamonds
    c.ellipse(512, 912, 470, 104, (172, 62, 66), INK, 5)
    c.ellipse(512, 912, 428, 88, (232, 196, 140))
    c.ellipse(512, 912, 384, 74, (46, 128, 134))
    for i in range(9):
        x = 168 + i * 86
        c.poly([(x, 886), (x + 20, 912), (x, 938), (x - 20, 912)],
               (240, 205, 130))
    # window, left: sky, sun, hills, curtains
    c.rrect(52, 66, 238, 300, 14, (168, 220, 240), INK, 6)
    c.circle(228, 138, 36, (255, 214, 84), (240, 170, 40), 4)
    c.ellipse(120, 330, 120, 52, (132, 196, 120))
    c.ellipse(258, 344, 110, 46, (104, 178, 104))
    puff(c, 128, 150, 30, 3)
    c.rect(164, 66, 10, 300, INK)
    c.rect(52, 208, 238, 10, INK)
    for side in (0, 1):
        x = 40 if side == 0 else 262
        c.poly([(x, 48), (x + 52, 48), (x + 34, 380), (x + 6, 380)],
               (222, 96, 84), INK, 5)
        for i in range(4):
            c.line(x + 12 + i * 11, 62, x + 10 + i * 8, 366, 4, (190, 66, 58))
    c.rect(34, 40, 274, 14, INK)
    # crooked picture frame, right (the explosion knocked it)
    cx, cy, ang = 852, 168, 0.21
    pts = []
    for dx, dy in ((-104, -76), (104, -76), (104, 76), (-104, 76)):
        pts.append((cx + dx * math.cos(ang) - dy * math.sin(ang),
                    cy + dx * math.sin(ang) + dy * math.cos(ang)))
    c.poly(pts, (250, 240, 214), INK, 7)
    inner = [(cx + (x - cx) * 0.82, cy + (y - cy) * 0.8) for x, y in pts]
    c.poly(inner, (176, 222, 232))
    c.circle(cx + 44, cy - 26, 24, (255, 214, 84))
    c.poly([(cx - 78, cy + 48), (cx - 18, cy - 22), (cx + 26, cy + 48)],
           (96, 160, 110))
    c.poly([(cx - 6, cy + 48), (cx + 40, cy - 6), (cx + 80, cy + 48)],
           (70, 138, 96))
    # wall clock, hands at five past chaos
    c.circle(512, 104, 56, WHITE, INK, 7)
    for i in range(12):
        a = i * math.pi / 6
        c.line(512 + math.cos(a) * 42, 104 + math.sin(a) * 42,
               512 + math.cos(a) * 50, 104 + math.sin(a) * 50, 5, INK)
    c.line(512, 104, 512, 68, 8, INK)
    c.line(512, 104, 544, 122, 8, RED)
    c.circle(512, 104, 8, INK)

def sofa(c):
    # shadow, legs
    c.ellipse(512, 796, 452, 44, (120, 76, 48))
    for x in (128, 856):
        c.poly([(x, 742), (x + 34, 742), (x + 26, 800), (x + 6, 800)],
               (110, 70, 44), INK, 4)
    # backrest
    c.rrect(104, 330, 816, 330, 64, TEAL, INK, 7)
    c.rrect(104, 330, 816, 66, 32, TEAL_L)
    for x in (330, 512, 694):        # back seams + buttons
        c.line(x, 356, x, 620, 5, TEAL_D)
    for x in (220, 420, 604, 806):
        for y in (430, 530):
            c.circle(x, y, 9, TEAL_D)
            c.circle(x - 3, y - 3, 3, TEAL_L)
    # seat base
    c.rrect(96, 612, 832, 146, 40, TEAL_D, INK, 7)
    c.rrect(96, 612, 832, 44, 22, TEAL)
    # intact side cushions, both knocked askew
    c.poly([(150, 586), (368, 560), (382, 676), (158, 700)], TEAL_L, INK, 6)
    c.poly([(656, 560), (874, 586), (866, 700), (642, 676)], TEAL_L, INK, 6)
    for pts in ([(150, 586), (368, 560)], [(656, 560), (874, 586)]):
        c.line(pts[0][0] + 14, pts[0][1] + 16, pts[1][0] - 14,
               pts[1][1] + 16, 5, TEAL_D)
    # THE exploded middle cushion: torn shell, dark crater, fabric flaps
    c.poly([(382, 566), (642, 566), (652, 692), (372, 692)], TEAL, INK, 6)
    crater = [(512, 574), (566, 596), (612, 590), (600, 638), (634, 668),
              (566, 676), (540, 700), (492, 678), (438, 692), (452, 646),
              (408, 632), (448, 606), (430, 582), (486, 592)]
    c.poly(crater, (38, 52, 58), INK, 5)
    for flap in ([(430, 582), (386, 540), (452, 560)],
                 [(612, 590), (664, 546), (600, 556)],
                 [(438, 692), (402, 738), (486, 700)],
                 [(634, 668), (684, 706), (574, 694)]):
        c.poly(flap, TEAL_L, INK, 5)
        c.line(flap[0][0], flap[0][1], flap[1][0], flap[1][1], 4, TEAL_D)
    # torn crater wedges spilling out either side of the suspect
    for s in (-1, 1):
        cx0 = 512 + s * 150
        c.poly([(cx0, 566), (cx0 + s * 118, 590), (cx0 + s * 96, 664),
                (cx0 + s * 128, 700), (cx0, 692)], (38, 52, 58), INK, 5)
        c.poly([(cx0 + s * 104, 584), (cx0 + s * 168, 528),
                (cx0 + s * 62, 548)], TEAL_L, INK, 5)
        c.poly([(cx0 + s * 112, 690), (cx0 + s * 176, 736),
                (cx0 + s * 52, 706)], TEAL_L, INK, 5)
    # springs boinging out of the crater, visible beside the dog
    for sx, lean in ((314, -40), (710, 40)):
        pts = []
        for i in range(41):
            t = i / 40
            pts.append((sx + lean * t + math.sin(t * math.pi * 7) * 17,
                        664 - t * 118))
        for a, b in zip(pts, pts[1:]):
            c.line(a[0], a[1], b[0], b[1], 9, INK)
        for a, b in zip(pts, pts[1:]):
            c.line(a[0], a[1], b[0], b[1], 5, (196, 208, 218))
    # stuffing erupting from the crater (behind the dog)
    for cx, cy, r, sd in ((512, 566, 74, 1), (386, 606, 54, 2),
                          (640, 602, 58, 4), (292, 528, 44, 5),
                          (736, 524, 46, 6), (512, 640, 58, 7),
                          (404, 676, 40, 8), (624, 680, 42, 10)):
        puff(c, cx, cy, r, sd)
    # arms (front), with rolled tops
    for x in (64, 856):
        c.rrect(x, 470, 104, 292, 44, TEAL, INK, 7)
        c.ellipse(x + 52, 478, 58, 40, TEAL_L, INK, 6)
        c.arc(x + 52, 486, 34, 24, 0.2, 5.6, 5, TEAL_D)
    # a throw pillow that fled to the floor, also torn
    c.poly([(96, 806), (238, 780), (262, 876), (116, 902)], (240, 178, 74),
           INK, 6)
    c.poly([(160, 820), (196, 806), (206, 842), (232, 852), (196, 866),
            (182, 892), (162, 862), (132, 856), (156, 840)], (120, 84, 40),
           INK, 4)
    puff(c, 184, 838, 34, 9)
    # shredded fabric scraps
    for x, y, a in ((300, 760, 0.4), (724, 772, -0.3), (820, 842, 0.9),
                    (214, 928, -0.6), (640, 906, 0.2)):
        pts = [(x + math.cos(a + k * 2.4) * (26 if k % 2 else 12),
                y + math.sin(a + k * 2.4) * (16 if k % 2 else 8))
               for k in range(6)]
        c.poly(pts, TEAL_L, INK, 4)


def cat_witness(c):
    """The cat saw everything. The cat is saying nothing either."""
    cx, cy = 124, 414
    c.poly([(cx - 44, cy - 30), (cx - 50, cy - 86), (cx - 8, cy - 52)],
           (96, 96, 110), INK, 5)
    c.poly([(cx + 44, cy - 30), (cx + 50, cy - 86), (cx + 8, cy - 52)],
           (96, 96, 110), INK, 5)
    c.poly([(cx - 38, cy - 44), (cx - 42, cy - 72), (cx - 16, cy - 50)],
           (244, 168, 178))
    c.poly([(cx + 38, cy - 44), (cx + 42, cy - 72), (cx + 16, cy - 50)],
           (244, 168, 178))
    c.ellipse(cx, cy, 58, 50, (128, 128, 144), INK, 6)
    for dx in (-24, 0, 24):          # tabby stripes
        c.line(cx + dx, cy - 48, cx + dx, cy - 30, 6, (84, 84, 100))
    for dx in (-26, 26):             # huge shocked eyes, staring at the dog
        c.circle(cx + dx, cy - 8, 17, WHITE, INK, 4)
        c.circle(cx + dx + 7, cy - 6, 7, INK)
        c.circle(cx + dx + 9, cy - 10, 2.5, WHITE)
    c.poly([(cx - 7, cy + 12), (cx + 7, cy + 12), (cx, cy + 21)],
           (232, 120, 140), INK, 3)
    c.ellipse(cx, cy + 34, 10, 13, (70, 40, 44), INK, 4)   # tiny "o" mouth
    for s in (-1, 1):
        for i in range(3):
            c.line(cx + s * 30, cy + 14 + i * 8, cx + s * 78,
                   cy + 4 + i * 13, 3, INK)
    # one paw raised, pointing at the culprit
    c.line(cx + 44, cy + 44, cx + 108, cy + 22, 26, (128, 128, 144))
    c.circle(cx + 112, cy + 21, 17, (150, 150, 166), INK, 4)
    c.line(cx + 122, cy + 16, cx + 146, cy + 12, 9, (150, 150, 166))


def side_props(c):
    # floor lamp, leaning away in alarm, shade askew, fluff on top
    c.line(946, 792, 918, 470, 13, INK)
    c.ellipse(950, 800, 52, 14, (90, 64, 48), INK, 4)
    c.poly([(862, 470), (972, 438), (946, 338), (886, 356)],
           (250, 196, 92), INK, 6)
    c.poly([(886, 356), (946, 338), (938, 372), (892, 386)], (255, 226, 150))
    for i in range(4):
        c.line(878 + i * 24, 462 - i * 7, 896 + i * 15, 362 - i * 5, 4,
               (222, 160, 66))
    puff(c, 922, 330, 30, 11)
    # tipped plant pot, soil spill, leaves everywhere
    c.poly([(806, 884), (884, 858), (906, 922), (828, 950)], (196, 96, 62),
           INK, 6)
    c.poly([(806, 884), (884, 858), (892, 880), (814, 906)], (222, 126, 84),
           INK, 4)
    c.ellipse(778, 934, 74, 20, (96, 64, 42))
    for x, y, a in ((742, 896, -0.7), (788, 872, -0.2), (836, 886, 0.5),
                    (700, 928, -1.1), (884, 936, 0.9)):
        c.ellipse(x, y, 34, 13, (74, 160, 92), INK, 4)
        c.line(x - math.cos(a) * 26, y - math.sin(a) * 8,
               x + math.cos(a) * 26, y + math.sin(a) * 8, 4, (46, 118, 64))

def dog(c):
    cx = 512
    # tail thumping the floor, wag arcs (proud, not sorry)
    c.poly([(640, 820), (792, 862), (838, 826), (742, 764), (656, 762)],
           GOLD, INK, 6)
    for i in range(5):
        c.line(688 + i * 30, 806 - i * 6, 716 + i * 30, 838 - i * 4, 5,
               GOLD_D)
    for r in (52, 82):
        c.arc(806, 806, r, r * 0.62, -1.15, 0.5, 6, (150, 104, 64))
    # haunches + sitting body
    c.ellipse(cx, 784, 216, 138, GOLD, INK, 7)
    c.ellipse(cx - 168, 806, 84, 104, GOLD, INK, 6)
    c.ellipse(cx + 168, 806, 84, 104, GOLD, INK, 6)
    c.poly([(cx - 132, 884), (cx - 104, 560), (cx + 104, 560),
            (cx + 132, 884)], GOLD, INK, 7)
    c.ellipse(cx, 716, 104, 168, GOLD_L)              # cream chest
    for i in range(6):                                # chest fur zigzags
        y = 612 + i * 44
        c.poly([(cx - 58, y), (cx, y + 30), (cx + 58, y), (cx + 40, y - 6),
                (cx, y + 16), (cx - 40, y - 6)], (252, 222, 158))
    for s in (-1, 1):                                 # side fur strokes
        for i in range(5):
            c.line(cx + s * (118 - i * 4), 640 + i * 52,
                   cx + s * (96 - i * 4), 676 + i * 52, 6, GOLD_D)
    # hind paws splayed in the fluff, toe beans and all
    for s in (-1, 1):
        c.ellipse(cx + s * 196, 900, 74, 36, GOLD_L, INK, 6)
        for i in (-1, 0, 1):
            c.line(cx + s * 196 + i * 30, 878, cx + s * 196 + i * 30, 900,
                   5, GOLD_D)
    # left front leg planted straight and proud
    c.rrect(cx - 118, 664, 66, 216, 30, GOLD, INK, 6)
    c.ellipse(cx - 85, 892, 56, 32, GOLD_L, INK, 6)
    for i in (-1, 0, 1):
        c.line(cx - 85 + i * 26, 872, cx - 85 + i * 26, 894, 5, GOLD_D)
    # right paw raised in a solemn oath: "scout's honour"
    c.line(cx + 96, 668, cx + 196, 566, 62, GOLD)
    c.line(cx + 96, 668, cx + 196, 566, 62, GOLD)
    c.arc(cx + 150, 622, 62, 62, 2.4, 4.4, 6, INK)
    c.ellipse(cx + 214, 532, 52, 62, GOLD_L, INK, 6)
    for dx, dy in ((-34, -52), (-12, -66), (12, -66), (34, -50)):
        c.ellipse(cx + 214 + dx, 532 + dy, 15, 24, GOLD_L, INK, 5)
    c.ellipse(cx + 214, 544, 24, 19, (232, 140, 140))       # paw pad
    for dx in (-30, -11, 11, 30):
        c.circle(cx + 214 + dx, 512, 9, (232, 140, 140))
    # red collar, gold tag, and a very official good-boy rosette
    c.arc(cx, 548, 118, 62, 0.25, math.pi - 0.25, 30, RED)
    c.arc(cx, 548, 118, 62, 0.25, math.pi - 0.25, 30, RED)
    c.circle(cx, 614, 21, (250, 205, 84), INK, 4)
    c.poly([(cx, 600), (cx + 5, 610), (cx + 15, 610), (cx + 7, 617),
            (cx + 10, 628), (cx, 621), (cx - 10, 628), (cx - 7, 617),
            (cx - 15, 610), (cx - 5, 610)], (214, 150, 40))
    rx, ry = cx - 128, 668
    c.poly([(rx - 16, ry + 22), (rx - 34, ry + 88), (rx - 4, ry + 72),
            (rx + 4, ry + 92), (rx + 18, ry + 24)], (64, 110, 200), INK, 4)
    for i in range(12):
        a = i * math.pi / 6
        c.circle(rx + math.cos(a) * 30, ry + math.sin(a) * 30, 15,
                 (84, 140, 226), INK, 3)
    c.circle(rx, ry, 30, (250, 205, 84), INK, 4)
    c.poly([(rx, ry - 19), (rx + 6, ry - 6), (rx + 19, ry - 5),
            (rx + 9, ry + 4), (rx + 12, ry + 18), (rx, ry + 10),
            (rx - 12, ry + 18), (rx - 9, ry + 4), (rx - 19, ry - 5),
            (rx - 6, ry - 6)], (214, 150, 40))
    # ---- head ----
    for s in (-1, 1):                                 # floppy ears
        c.poly([(cx + s * 96, 318), (cx + s * 196, 360), (cx + s * 188, 540),
                (cx + s * 128, 584), (cx + s * 92, 470)], GOLD_D, INK, 7)
        for i in range(4):
            c.line(cx + s * (128 + i * 14), 386 + i * 8,
                   cx + s * (122 + i * 12), 520, 6, (164, 96, 30))
    c.ellipse(cx, 424, 158, 144, GOLD, INK, 7)
    c.ellipse(cx, 356, 132, 82, GOLD_L)               # forehead sheen
    for i in range(3):                                # soft cheek tufts
        for s in (-1, 1):
            y = 500 + i * 26
            c.poly([(cx + s * 138, y), (cx + s * 168, y + 16),
                    (cx + s * 134, y + 30)], GOLD, INK, 4)
    # muzzle, turned up in noble denial
    c.ellipse(cx - 8, 500, 92, 66, (252, 228, 176), INK, 6)
    c.ellipse(cx - 8, 462, 44, 30, (52, 36, 34), INK, 4)   # nose
    c.ellipse(cx - 24, 452, 15, 9, (140, 116, 110))
    c.line(cx - 8, 490, cx - 8, 514, 6, INK)
    # whistling lips, off to one side: nothing to see here
    c.circle(cx + 38, 528, 17, (252, 228, 176), INK, 5)
    c.circle(cx + 38, 528, 7, (120, 64, 56))
    c.arc(cx - 52, 508, 40, 26, 0.5, 2.2, 6, INK)     # smug half-smile
    # eyes sliding up-left, away from the evidence; brows raised high
    for s in (-1, 1):
        ex = cx + s * 66
        c.ellipse(ex, 404, 34, 38, WHITE, INK, 5)
        c.circle(ex - 15, 390, 15, (66, 42, 26))
        c.circle(ex - 15, 390, 8, INK)
        c.circle(ex - 20, 384, 4, WHITE)
        c.arc(ex, 398, 40, 42, math.pi * 1.08, math.pi * 1.92, 7, INK)
        c.arc(ex - 4, 344, 42, 20, math.pi * 1.12, math.pi * 1.9, 9, GOLD_D)
    c.ellipse(cx - 112, 482, 30, 17, (246, 168, 140))  # blush
    c.ellipse(cx + 104, 482, 30, 17, (246, 168, 140))
    # halo, tilted: innocence, slightly crooked
    hx, hy, tilt = cx + 16, 238, -0.16
    for width, col in ((17, (214, 150, 40)), (10, (255, 222, 96))):
        pts = []
        for i in range(49):
            a = i / 48 * math.pi * 2
            x, y = math.cos(a) * 104, math.sin(a) * 27
            pts.append((hx + x * math.cos(tilt) - y * math.sin(tilt),
                        hy + x * math.sin(tilt) + y * math.cos(tilt)))
        for a, b in zip(pts, pts[1:]):
            c.line(a[0], a[1], b[0], b[1], width, col)
    for dx, dy in ((-150, -18), (158, -30), (120, 34)):
        sx, sy = hx + dx, hy + dy                     # halo sparkles
        c.poly([(sx, sy - 20), (sx + 6, sy - 6), (sx + 20, sy),
                (sx + 6, sy + 6), (sx, sy + 20), (sx - 6, sy + 6),
                (sx - 20, sy), (sx - 6, sy - 6)], (255, 222, 96), INK, 3)
    # fluff worn as a wig, a puff on one ear, one stuck to the chest
    puff(c, cx - 74, 292, 42, 13)
    puff(c, cx + 168, 392, 30, 14)
    puff(c, cx + 66, 690, 30, 15)
    # whistle notes drifting away from the lips
    for nx, ny, k in ((cx + 196, 446, 0.8), (cx + 262, 386, 0.64),
                      (cx + 318, 318, 0.5)):
        c.ellipse(nx, ny, 17 * k, 13 * k, INK)
        c.line(nx + 15 * k, ny - 2, nx + 15 * k, ny - 58 * k, 7 * k, INK)
        c.poly([(nx + 15 * k, ny - 58 * k), (nx + 44 * k, ny - 46 * k),
                (nx + 15 * k, ny - 32 * k)], INK)

def speech(c):
    # the official statement, delivered with a straight face
    c.poly([(664, 168), (726, 186), (612, 322)], WHITE, INK, 5)
    c.ellipse(766, 102, 242, 88, WHITE, INK, 7)
    c.ellipse(766, 102, 242, 88, WHITE)
    c.arc(766, 102, 242, 88, 0, math.pi * 2, 7, INK)
    text(c, "IT EXPLODED", 766, 52, 6, INK)
    text(c, "ALL BY ITSELF!", 766, 110, 5, RED)


def fluff_field(c):
    # airborne stuffing, deterministic scatter, kept off the dog's face
    for i in range(40):
        x = (i * 173 + 61) % 980 + 22
        y = (i * 211 + 37) % 640 + 30
        if ((x - 512) / 220) ** 2 + ((y - 430) / 220) ** 2 < 1:
            continue
        if x > 520 and y < 220:      # keep the speech bubble readable
            continue
        if x < 260 and 300 < y < 540:  # keep the cat witness visible
            continue
        puff(c, x, y, 11 + (i * 7) % 16, i)
    # drifts piled on the floor and rug
    for cx, cy, r, sd in ((104, 972, 46, 21), (282, 986, 52, 22),
                          (512, 994, 56, 23), (736, 986, 50, 24),
                          (922, 972, 44, 25), (210, 902, 32, 26),
                          (392, 946, 36, 28), (640, 948, 38, 29)):
        puff(c, cx, cy, r, sd)
    # stray puffs on the sofa arms and back
    for cx, cy, r, sd in ((908, 452, 30, 32),
                          (238, 352, 26, 33), (792, 348, 26, 34)):
        puff(c, cx, cy, r, sd)
    # a guilty paw-print trail across the rug, ending at the suspect
    for i in range(4):
        x, y = 300 + i * 52, 958 - (i % 2) * 22
        c.ellipse(x, y, 14, 11, (240, 220, 180))
        for dx in (-15, -5, 5, 15):
            c.circle(x + dx, y - 15, 5, (240, 220, 180))


def render():
    c = Canvas()
    room(c)
    burst_lines(c, 512, 612)
    sofa(c)
    cat_witness(c)
    side_props(c)
    dog(c)
    speech(c)
    fluff_field(c)
    return c.downsample()


def main():
    rgb = render()
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
        n = write_png(out, rgb)
    except OSError:
        out = os.path.join(os.getcwd(), "entry.png")
        n = write_png(out, rgb)
    print(f"wrote {out} ({n} bytes, {W}x{H})")


if __name__ == "__main__":
    main()




