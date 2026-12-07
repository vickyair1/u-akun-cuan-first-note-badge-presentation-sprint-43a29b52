#!/usr/bin/env python3
"""Screenshot-style FIRST NOTE badge presentation (push-1400).

Renders a profile-page style image: site header, Detail Passport card,
a large FIRST NOTE stamp, and the three passport details set big.
Standard library only; deterministic PNG output.

Layout rationale: the stamp takes 40% of the frame width so it stays the
unmistakable subject, the name/pass/melody sit beside it at cap heights
66/84/44 with numbered chips, and an annotation strip at the foot repeats
all three details in plain type for a fast first read. The melody staff is
drawn as correctly pitched treble-staff notation — five lines with a gold
clef, ledger lines where a note falls outside the staff, and stems and
flags set by pitch and duration — with each note's name printed beneath it.
"""
import math
import os
import struct
import zlib

W = 1024

INK = {
    'bg': (7, 14, 32),
    'bg2': (10, 20, 44),
    'card': (13, 27, 58),
    'card2': (17, 34, 70),
    'line': (44, 66, 110),
    'gold': (216, 178, 62),
    'gold2': (240, 205, 105),
    'goldd': (158, 124, 34),
    'cream': (246, 240, 220),
    'white': (252, 252, 250),
    'muted': (150, 164, 192),
    'red': (196, 64, 46),
    'green': (64, 190, 120),
}


class Pic:
    def __init__(self, over):
        self.over = over
        self.dev = W * over
        self.rows = [bytearray(self.dev * 3) for _ in range(self.dev)]

    def q(self, v):
        return int(round(v * self.over))

    def run(self, y, a, b, rgb):
        if y < 0 or y >= self.dev:
            return
        a = max(0, a)
        b = min(self.dev - 1, b)
        if b < a:
            return
        row = self.rows[y]
        row[a * 3:(b + 1) * 3] = bytes(rgb) * (b - a + 1)

    def box(self, x, y, w, h, rgb):
        a, b = self.q(x), self.q(x + w) - 1
        for yy in range(self.q(y), self.q(y + h)):
            self.run(yy, a, b, rgb)

    def disc(self, cx, cy, r, rgb):
        cx, cy, r = self.q(cx), self.q(cy), self.q(r)
        for yy in range(cy - r, cy + r + 1):
            dy = yy - cy
            dx = int(math.sqrt(max(0, r * r - dy * dy)))
            self.run(yy, cx - dx, cx + dx, rgb)

    def ring(self, cx, cy, r0, r1, rgb):
        cx, cy = self.q(cx), self.q(cy)
        r0, r1 = self.q(r0), self.q(r1)
        for yy in range(cy - r1, cy + r1 + 1):
            dy = yy - cy
            d2 = dy * dy
            if d2 > r1 * r1:
                continue
            xo = int(math.sqrt(r1 * r1 - d2))
            if d2 >= r0 * r0:
                self.run(yy, cx - xo, cx + xo, rgb)
            else:
                xi = int(math.sqrt(r0 * r0 - d2))
                self.run(yy, cx - xo, cx - xi - 1, rgb)
                self.run(yy, cx + xi + 1, cx + xo, rgb)

    def oval(self, cx, cy, rx, ry, rgb, rot=0.0):
        cx, cy, rx, ry = self.q(cx), self.q(cy), self.q(rx), self.q(ry)
        reach = int(math.sqrt(rx * rx + ry * ry)) + 1
        ca, sa = math.cos(rot), math.sin(rot)
        for yy in range(cy - reach, cy + reach + 1):
            dy = yy - cy
            a = (ca * ca) / (rx * rx) + (sa * sa) / (ry * ry)
            b = 2.0 * dy * ca * sa * (1.0 / (rx * rx) - 1.0 / (ry * ry))
            c = dy * dy * ((sa * sa) / (rx * rx) + (ca * ca) / (ry * ry)) - 1.0
            disc = b * b - 4 * a * c
            if disc < 0:
                continue
            root = math.sqrt(disc)
            self.run(yy, cx + int(math.ceil((-b - root) / (2 * a))),
                     cx + int(math.floor((-b + root) / (2 * a))), rgb)

    def line(self, x1, y1, x2, y2, w, rgb):
        x1, y1, x2, y2, w = self.q(x1), self.q(y1), self.q(x2), self.q(y2), self.q(w)
        r = max(1, w // 2)
        n = max(1, int(math.hypot(x2 - x1, y2 - y1) / max(1.0, r * 0.5)))
        for i in range(n + 1):
            t = i / n
            cx = int(round(x1 + (x2 - x1) * t))
            cy = int(round(y1 + (y2 - y1) * t))
            for yy in range(cy - r, cy + r + 1):
                dy = yy - cy
                dx = int(math.sqrt(max(0, r * r - dy * dy)))
                self.run(yy, cx - dx, cx + dx, rgb)

    def polyline(self, pts, w, rgb):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, rgb)

    def fill(self, pts, rgb):
        dp = [(self.q(x), self.q(y)) for x, y in pts]
        ys = [p[1] for p in dp]
        top, bot = max(0, min(ys)), min(self.dev - 1, max(ys))
        n = len(dp)
        for yy in range(top, bot + 1):
            xs = []
            for i in range(n):
                x1, y1 = dp[i]
                x2, y2 = dp[(i + 1) % n]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.run(yy, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])), rgb)

    def rbox(self, x, y, w, h, r, rgb):
        self.box(x + r, y, w - 2 * r, h, rgb)
        self.box(x, y + r, w, h - 2 * r, rgb)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.disc(cx, cy, r, rgb)

    def rframe(self, x, y, w, h, r, lw, rgb):
        self.line(x + r, y, x + w - r, y, lw, rgb)
        self.line(x + r, y + h, x + w - r, y + h, lw, rgb)
        self.line(x, y + r, x, y + h - r, lw, rgb)
        self.line(x + w, y + r, x + w, y + h - r, lw, rgb)
        for cx, cy, a0 in ((x + r, y + r, 180), (x + w - r, y + r, 270),
                           (x + w - r, y + h - r, 0), (x + r, y + h - r, 90)):
            pts = [(cx + r * math.cos(math.radians(a0 + k * 15)),
                    cy + r * math.sin(math.radians(a0 + k * 15)))
                   for k in range(7)]
            self.polyline(pts, lw, rgb)

    def star(self, cx, cy, r, rgb):
        pts = []
        for k in range(10):
            a = -math.pi / 2 + k * math.pi / 5
            rr = r if k % 2 == 0 else r * 0.44
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        self.fill(pts, rgb)


# Glyphs: strokes in a 12-wide, 16-tall box (baseline 0, cap top 16).
# Encoding: "advance|stroke;stroke" stroke = space-separated x,y points,
# "C:cx,cy,rx,ry,a0,a1" expands an arc.
G = {
    'A': "12|1,0 6,16 11,0;3.2,6 8.8,6",
    'B': "11|1,0 1,16;1,16 6,16 8.6,14.4 9,11.6 8.2,9.4 5.6,8.2 1,8.2;1,8.2 6.4,8.2 9,6.6 9.6,3.8 8.8,1.4 6,0 1,0",
    'C': "12|C:6.2,8,5.2,7.8,50,310",
    'D': "12|1,0 1,16 6,16 9.6,13 11,8 9.6,3 6,0 1,0",
    'E': "11|10.4,16 1,16 1,0 10.4,0;1,8.2 8.4,8.2",
    'F': "10|10,16 1,16 1,0;1,8.2 8.2,8.2",
    'G': "12.5|C:6.3,8,5.4,7.8,50,320;6.4,7.2 11.8,7.2 11.8,3",
    'H': "12|1,0 1,16;11,0 11,16;1,8 11,8",
    'I': "5|2.5,0 2.5,16;0.4,16 4.6,16;0.4,0 4.6,0",
    'J': "9|8.4,16 8.4,4.4 7,1.6 4.4,0.2 1.6,0.8 0.4,2.6",
    'K': "12|1,0 1,16;11,16 2.4,7.8;4.2,9.8 11.6,0",
    'L': "10|1,16 1,0 10,0",
    'M': "15|1,0 1,16 7.5,5.4 14,16 14,0",
    'N': "12.5|1,0 1,16 11.5,0 11.5,16",
    'O': "12.5|C:6.25,8,5.7,7.9,0,360",
    'P': "11.5|1,0 1,16;1,16 6.2,16 9,14.2 9.6,11.4 9,8.8 6.2,7.8 1,7.8",
    'Q': "12.5|C:6.25,8,5.7,7.9,0,360;8,4 12.2,-1.2",
    'R': "12|1,0 1,16;1,16 6.2,16 9,14.2 9.6,11.4 9,8.8 6.2,7.8 1,7.8;6.2,7.8 11.6,0",
    'S': "11|10,13.8 8,15.8 4.8,16 2.2,14.6 1.2,11.6 2.4,9.4 5.6,8 8.8,6.6 10,4.4 9,1.8 6,0 2.6,0.2 1,2.2",
    'T': "11|0.4,16 10.6,16;5.5,16 5.5,0",
    'U': "12.5|1,16 1,5.4 C:6.25,5.4,5.25,5.4,180,360 11.5,16",
    'V': "12.5|0.6,16 6.25,0 11.9,16",
    'W': "16|0.6,16 4,0 8,12 12,0 15.4,16",
    'X': "12|1,0 11,16;1,16 11,0",
    'Y': "12|0.6,16 6,8.4 11.4,16;6,8.4 6,0",
    'Z': "11|1,16 10.6,16 1,0 10.6,0",
    '0': "11|C:5.5,8,4.9,7.9,0,360",
    '1': "7|1.4,12.8 4.4,16 4.4,0;1,0 6.8,0",
    '2': "10.5|1.6,13.2 3.8,15.8 7,16 9.2,14.4 9.6,11.4 7.8,8.4 1.2,0 10,0",
    '3': "10.5|1.8,14.2 4.2,16 7.2,15.8 9.2,13.6 8.4,10.8 5.4,9.4;5.4,9.4 8.6,8.2 9.8,5.2 8.8,1.8 5.8,0 2.6,0.2 1,1.8",
    '4': "11|8,0 8,16 1,5.2 10.6,5.2",
    '5': "10.5|9.8,16 1.6,16 1.4,9.8 4.6,10.6 8,9.8 9.6,6.8 9.2,3 6.8,0.4 3,0.2 1,1.8",
    '6': "10.5|9.2,14 6.8,15.8 3.8,15 1.8,11.8 1.4,7;C:5.5,5.2,4.5,5.2,0,360",
    '7': "10.5|1,16 10,16 4.4,0",
    '8': "10.5|C:5.25,12.2,3.7,3.9,0,360;C:5.25,4.7,4.5,4.7,0,360",
    '9': "10.5|C:5.1,10.8,4.5,5.2,0,360;9.4,10.8 9.2,4.8 7.6,1.4 4.4,0.2 1.6,1.6",
    ' ': "5.5|",
    '.': "4.5|2.2,1.4 2.2,0.2",
    ',': "5|3,1.8 2,-1.8",
    ':': "4.5|2.2,12.8 2.2,11.6;2.2,1.4 2.2,0.2",
    '-': "7|0.8,6 6.2,6",
    '/': "8|1.2,0 6.8,16",
    '#': "13|4,0 5.6,16;8.6,0 10.2,16;0.8,5.2 12.2,5.2;0.8,10.8 12.2,10.8",
    '(': "6|5,16 2.4,11.6 1.6,8 2.4,4.4 5,0",
    ')': "6|1,16 3.6,11.6 4.4,8 3.6,4.4 1,0",
    "'": "4|2.2,16 1.8,12.6",
    '+': "9|4.5,1.8 4.5,14.2;1,8 8,8",
    '=': "9|1,10.6 8,10.6;1,5.4 8,5.4",
    '!': "4.5|2.2,16 2.2,5.2;2.2,1.4 2.2,0.2",
    '·': "4.5|2.2,6.4 2.2,5.6",
    '—': "14|0.6,6 13.4,6",
    'a': "10.5|C:4.7,5.8,4.2,5.8,0,360;8.9,11.6 8.9,0",
    'b': "11|1.2,16 1.2,0;C:6,5.8,4.5,5.8,0,360",
    'c': "10|C:5.1,5.8,4.4,5.8,50,310",
    'd': "11|C:5,5.8,4.5,5.8,0,360;9.7,16 9.7,0",
    'e': "10.5|1.2,7.2 9.8,7.2;C:5.4,5.8,4.6,5.9,8,338",
    'f': "6.5|5.7,15.9 3.8,15.4 3,12.8 3,0;0.8,10.8 6,10.8",
    'g': "11|C:5,5.8,4.5,5.8,0,360;9.7,11.6 9.7,-1.2 8.2,-3.6 4.6,-4.6 1.6,-3.8 0.6,-1.6",
    'h': "11|1.2,16 1.2,0;1.2,6.2 2.4,10 5.4,11.6 8.6,10 9.7,6.2 9.7,0",
    'i': "4.5|2.2,15.6 2.2,14.2;2.2,11.6 2.2,0",
    'j': "5.5|3.8,15.6 3.8,14.2;3.8,11.6 3.8,-2 2.4,-3.8 0.4,-3",
    'k': "10.5|1.2,16 1.2,0;9.6,11.6 2.2,5.6;4,7.4 10,0",
    'l': "4.5|2.2,16 2.2,0",
    'm': "16|1.2,11.6 1.2,0;1.2,6.2 2.4,10 5.2,11.6 7.8,10 8.6,6.2 8.6,0;8.6,6.2 9.8,10 12.6,11.6 15,10 15.7,6.2 15.7,0",
    'n': "11|1.2,11.6 1.2,0;1.2,6.2 2.4,10 5.4,11.6 8.6,10 9.7,6.2 9.7,0",
    'o': "11|C:5.5,5.8,5,5.8,0,360",
    'p': "11|1.2,11.6 1.2,-4.6;C:6,5.8,4.5,5.8,0,360",
    'q': "11|C:5,5.8,4.5,5.8,0,360;9.7,11.6 9.7,-4.6;9.7,-2.8 11,-4.6",
    'r': "7.5|1.2,11.6 1.2,0;1.2,6.6 2.4,10 5.2,11.6 7.2,10.6",
    's': "10|8.8,10 6.8,11.6 4,11.6 2,10.4 1.2,8.2 2.2,6.6 5,5.8 7.8,4.8 8.8,3.2 7.8,1.2 5,0 2.2,0.2 0.8,1.6",
    't': "7|3.5,15 3.5,2.8 4.4,1 6.4,0.8;0.8,11 6.4,11",
    'u': "11|1.2,11.6 1.2,5 C:5.4,5,4.3,5,180,360 9.7,11.6;9.7,11.6 9.7,0",
    'v': "10.5|0.4,11.6 5.25,0 10.1,11.6",
    'w': "15|0.4,11.6 3.4,0 7.5,8.4 11.6,0 14.6,11.6",
    'x': "10|0.6,0 9.4,11.6;0.6,11.6 9.4,0",
    'y': "10.5|0.4,11.6 5.25,3.6 10.1,11.6;5.25,3.6 5.25,-1.8 3.8,-3.8 1.6,-4 0.4,-2.8",
    'z': "10|0.6,11.6 9.4,11.6 0.6,0 9.4,0",
}
CAP = 16.0
PAD = 0.6


def _arc(cx, cy, rx, ry, a0, a1, n=18):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * k / n)))
            for k in range(n + 1)]


def _parse(spec):
    adv, _, body = spec.partition('|')
    strokes = []
    if body:
        for st in body.split(';'):
            pts = []
            for tok in st.split(' '):
                if tok.startswith('C:'):
                    v = [float(x) for x in tok[2:].split(',')]
                    pts.extend(_arc(*v))
                else:
                    xs, ys = tok.split(',')
                    pts.append((float(xs), float(ys)))
            strokes.append(pts)
    return float(adv), strokes


GL = {c: _parse(s) for c, s in G.items()}


def twidth(s, cap, track=0.0):
    sc = cap / CAP
    return sum((GL.get(c, (6, []))[0] + 2 * PAD) * sc + track for c in s) - (track if s else 0)


def put(pic, x, base, s, cap, rgb, wgt=None, track=0.0, align='l'):
    if wgt is None:
        wgt = max(1.7, cap * 0.145)
    sc = cap / CAP
    wd = twidth(s, cap, track)
    if align == 'c':
        x -= wd / 2
    elif align == 'r':
        x -= wd
    cur = x
    for ch in s:
        adv, strokes = GL.get(ch, (6, [[(0, 0), (6, 0), (6, 16), (0, 16), (0, 0)]]))
        for st in strokes:
            pts = [(cur + (gx + PAD) * sc, base - gy * sc) for gx, gy in st]
            if len(pts) == 1:
                pic.disc(pts[0][0], pts[0][1], wgt / 2, rgb)
            else:
                pic.polyline(pts, wgt, rgb)
        cur += (adv + 2 * PAD) * sc + track
    return wd


def fit(pic, x, base, s, cap, maxw, rgb, wgt=None, track=0.0, align='l'):
    while cap > 9 and twidth(s, cap, track) > maxw:
        cap *= 0.96
    put(pic, x, base, s, cap, rgb, wgt=wgt, track=track, align=align)
    return cap


def arc_glyph(pic, cx, cy, radius, ch, sc, wgt, rgb, ang, flip):
    adv, strokes = GL.get(ch, (6, []))
    ca, sa = math.cos(ang), math.sin(ang)
    if not flip:
        ux, uy, vx, vy = -sa, ca, ca, sa
        base_r = radius - 8 * sc
    else:
        ux, uy, vx, vy = sa, -ca, -ca, -sa
        base_r = radius + 8 * sc
    ox, oy = cx + base_r * ca, cy + base_r * sa
    for st in strokes:
        pts = []
        for gx, gy in st:
            lx = (gx - adv / 2) * sc
            ly = gy * sc
            pts.append((ox + ux * lx + vx * ly, oy + uy * lx + vy * ly))
        pic.polyline(pts, wgt, rgb)


def arc_text(pic, cx, cy, radius, s, cap, rgb, wgt, center_deg, flip=False):
    sc = cap / CAP
    widths = [(GL.get(c, (6, []))[0] + 2 * PAD) * sc for c in s]
    total = sum(widths) + (len(s) - 1) * cap * 0.18
    span = total / radius
    ac = math.radians(center_deg)
    if not flip:
        a = ac - span / 2
        for ch, chw in zip(s, widths):
            arc_glyph(pic, cx, cy, radius, ch, sc, wgt, rgb, a + (chw / 2) / radius, flip)
            a += (chw + cap * 0.18) / radius
    else:
        a = ac + span / 2
        for ch, chw in zip(s, widths):
            arc_glyph(pic, cx, cy, radius, ch, sc, wgt, rgb, a - (chw / 2) / radius, flip)
            a -= (chw + cap * 0.18) / radius


MELODY = [('C4', -2, 0.5), ('E5', 7, 0.5), ('C5', 5, 1.0), ('C4', -2, 0.5),
          ('A5', 10, 1.0), ('A4', 3, 0.5), ('A5', 10, 0.5), ('D5', 6, 1.0)]


def big_note(pic, cx, cy, s, rgb):
    pic.oval(cx - 11 * s, cy + 13 * s, 19 * s, 13 * s, rgb, rot=-0.35)
    sx = cx + 7 * s
    pic.line(sx, cy + 11 * s, sx, cy - 46 * s, 7 * s, rgb)
    pic.fill([(sx, cy - 46 * s), (sx, cy - 19 * s), (sx + 23 * s, cy - 6 * s),
              (sx + 25 * s, cy - 29 * s), (sx + 14 * s, cy - 42 * s)], rgb)


def stamp(pic, cx, cy, r, style=0):
    gold, gold2 = INK['gold'], INK['gold2']
    pic.disc(cx, cy, r + 7, INK['goldd'])
    pic.disc(cx, cy, r, INK['bg2'])
    pic.ring(cx, cy, r - 6, r, gold)
    # laurel ticks
    for k in range(36):
        a = 2 * math.pi * k / 36
        if abs(math.degrees(a) % 360 - 270) < 34 or abs(math.degrees(a) % 360 - 90) < 34:
            continue
        pic.disc(cx + (r - 18) * math.cos(a), cy + (r - 18) * math.sin(a), 3.2, gold)
    arc_text(pic, cx, cy, r - 30, 'FIRST NOTE', r * 0.14, gold2, r * 0.020, -90)
    arc_text(pic, cx, cy, r - 30, 'SOUNDCHECK', r * 0.14, gold2, r * 0.020, 90, flip=True)
    pic.star(cx - (r - 34), cy, r * 0.05, gold)
    pic.star(cx + (r - 34), cy, r * 0.05, gold)
    pic.ring(cx, cy, r * 0.66 - 3, r * 0.66, gold)
    big_note(pic, cx, cy - r * 0.26, r / 190.0, gold2)
    put(pic, cx, cy + r * 0.22, 'FIRST NOTE', r * 0.20, INK['white'],
        wgt=r * 0.030, track=1, align='c')
    pic.line(cx - r * 0.26, cy + r * 0.33, cx + r * 0.26, cy + r * 0.33, 2.4, gold)
    put(pic, cx, cy + r * 0.46, 'DAY 1 · EARNED', r * 0.09, gold2,
        wgt=r * 0.015, track=2, align='c')


def staff(pic, x, y, w, h, label_cap=21):
    pic.rbox(x, y, w, h, 12, INK['bg2'])
    pic.rframe(x, y, w, h, 12, 1.8, INK['line'])
    put(pic, x + 16, y + 22, 'YOUR MELODY', 15, INK['gold'], wgt=2.6, track=2)
    put(pic, x + w - 16, y + 22, '8 NOTES', 14, INK['muted'], wgt=2.3, track=2, align='r')
    x0, x1 = x + 58, x + w - 22
    sp = 9.5
    base_y = y + h - 44
    for i in range(5):
        pic.line(x0, base_y - i * sp, x1, base_y - i * sp, 1.6, INK['cream'])
    # clef
    gx, gy = x + 84, base_y - sp
    pts = [(gx + 8 * math.sin((k / 12) * math.pi * 0.9) - 2, gy - 46 + (k / 12) * 38)
           for k in range(13)]
    pts += [(gx + (13 - 4 * (k / 16)) * math.cos(-math.pi / 2 + (k / 16) * math.pi * 1.85),
             gy + (13 - 4 * (k / 16)) * math.sin(-math.pi / 2 + (k / 16) * math.pi * 1.85) * 0.92)
            for k in range(1, 17)]
    pic.polyline(pts, 4.2, INK['gold'])
    pic.line(gx - 1, gy - 48, gx - 1, gy + 28, 4.2, INK['gold'])
    nx0 = x + 158
    step = (x + w - 52 - nx0) / 7.0
    for i, (name, pos, dur) in enumerate(MELODY):
        cx = nx0 + i * step
        cy = base_y - pos * sp / 2
        p = pos
        while p < 0:
            if p % 2 == 0:
                pic.line(cx - 16, base_y - p * sp / 2, cx + 16, base_y - p * sp / 2, 1.6, INK['cream'])
            p += 1
        p = pos
        while p > 8:
            if p % 2 == 0:
                pic.line(cx - 16, base_y - p * sp / 2, cx + 16, base_y - p * sp / 2, 1.6, INK['cream'])
            p -= 1
        pic.oval(cx, cy, 10, 7, INK['cream'], rot=-0.32)
        if dur >= 1.0:
            pic.oval(cx, cy, 5.2, 3.2, INK['bg2'], rot=-0.32)
        if pos < 4:
            sx = cx + 9
            pic.line(sx, cy - 1, sx, cy - 42, 2.8, INK['cream'])
            if dur < 1.0:
                pic.fill([(sx, cy - 42), (sx, cy - 23), (sx + 14, cy - 13),
                          (sx + 15, cy - 28), (sx + 7, cy - 38)], INK['cream'])
        else:
            sx = cx - 9
            pic.line(sx, cy + 1, sx, cy + 42, 2.8, INK['cream'])
            if dur < 1.0:
                pic.fill([(sx, cy + 42), (sx, cy + 23), (sx + 14, cy + 33),
                          (sx + 15, cy + 17), (sx + 7, cy + 38)], INK['cream'])
        put(pic, cx, y + h - 14, name, label_cap, INK['white'], wgt=3.6, align='c')


def scene(pic, P):
    gold, gold2 = INK['gold'], INK['gold2']
    pic.box(0, 0, W, W, INK['bg'])
    # site header (screenshot chrome)
    pic.box(0, 0, W, 64, INK['bg2'])
    pic.line(0, 64, W, 64, 1.6, INK['line'])
    pic.disc(40, 32, 15, gold)
    big_note(pic, 40, 34, 0.16, INK['bg'])
    put(pic, 66, 42, 'SYMPHONY', 25, gold2, wgt=4.2, track=3)
    put(pic, 300, 41, 'My Profile', 20, INK['white'], wgt=3.2)
    put(pic, 440, 41, 'Songbook', 20, INK['muted'], wgt=3.2)
    put(pic, 575, 41, 'Leaderboard', 20, INK['muted'], wgt=3.2)
    pic.rbox(836, 14, 160, 36, 18, INK['card2'])
    pic.rframe(836, 14, 160, 36, 18, 1.6, INK['line'])
    pic.disc(858, 32, 5, INK['green'])
    put(pic, 872, 40, 'kimia.ai', 19, INK['white'], wgt=3.2)
    # page title row
    put(pic, 36, 116, 'Detail Passport', 34, INK['white'], wgt=5.4)
    put(pic, 36, 142, 'SYMPHONY Prelude · Soundcheck profile', 18, INK['muted'], wgt=2.8)
    pic.rbox(792, 84, 196, 34, 17, INK['card2'])
    pic.rframe(792, 84, 196, 34, 17, 1.6, gold)
    put(pic, 890, 107, 'PRELUDE MEMBER', 14.5, gold2, wgt=2.6, track=1, align='c')
    # passport card
    cy0 = 158
    ch = P['card_h']
    pic.rbox(28, cy0, W - 56, ch, 18, INK['card'])
    pic.rframe(28, cy0, W - 56, ch, 18, 2.2, INK['line'])
    put(pic, 56, cy0 + 44, 'SYMPHONY IDENTITY', 16, INK['muted'], wgt=2.6, track=3)
    put(pic, 56, cy0 + 86, 'Music Passport', 40, gold2, wgt=6.4)
    put(pic, 56, cy0 + 112, 'Rhapsody No. 1 · BNB Chain · Detail Passport', 17, INK['muted'], wgt=2.7)
    put(pic, W - 56, cy0 + 46, 'Passport No.', 15, INK['muted'], wgt=2.5, align='r')
    put(pic, W - 56, cy0 + 100, '414', 44, INK['white'], wgt=7.2, align='r')
    pic.line(56, cy0 + 130, W - 56, cy0 + 130, 1.6, INK['line'])
    # stamp + fields
    r = P['stamp_r']
    if P['layout'] == 'left':
        sx, sy = 56 + r + 8, cy0 + 140 + r
        fx = sx + r + 44
        fw = W - 56 - fx
    else:  # center-top
        sx, sy = W / 2, cy0 + 140 + r
        fx = 56
        fw = W - 112
    stamp(pic, sx, sy, r)
    if P['layout'] == 'left':
        fy = cy0 + 162
        rows = [('NAME', 'kimia.ai', P['name_cap']),
                ('PRELUDE PASS', 'No. 414', P['pass_cap']),
                ('8-NOTE MELODY', None, 0)]
        for i, (lab, val, cap) in enumerate(rows):
            if P['chips']:
                pic.disc(fx + 13, fy - 8, 13, gold)
                put(pic, fx + 13, fy - 1, str(i + 1), 18, INK['bg'], wgt=3.2, align='c')
                put(pic, fx + 38, fy, lab, 19, INK['muted'], wgt=3.0, track=2)
            else:
                put(pic, fx, fy, lab, 19, INK['muted'], wgt=3.0, track=2)
            if val:
                fit(pic, fx, fy + cap + 12, val, cap, fw, INK['white'],
                    wgt=cap * 0.155)
                fy = fy + cap + 36
            else:
                fit(pic, fx, fy + P['mel_cap'] + 10, 'C4 E5 C5 C4', P['mel_cap'], fw,
                    INK['white'], wgt=P['mel_cap'] * 0.15)
                fit(pic, fx, fy + 2 * P['mel_cap'] + 22, 'A5 A4 A5 D5', P['mel_cap'], fw,
                    INK['white'], wgt=P['mel_cap'] * 0.15)
                fy = fy + 2 * P['mel_cap'] + 32
            pic.line(fx, fy - 12, fx + fw, fy - 12, 1.6, INK['line'])
            fy += 12
        staff_y = max(sy + r + 22, fy + 2)
    else:
        fy = sy + r + 40
        put(pic, W / 2, fy, 'kimia.ai', P['name_cap'], INK['white'],
            wgt=P['name_cap'] * 0.155, align='c')
        put(pic, W / 2, fy + P['pass_cap'] + 22, 'Prelude Pass No. 414', P['pass_cap'] * 0.72,
            INK['white'], wgt=P['pass_cap'] * 0.11, align='c')
        fit(pic, W / 2, fy + P['pass_cap'] + P['mel_cap'] + 44,
            'C4 E5 C5 C4 A5 A4 A5 D5', P['mel_cap'], W - 160, INK['white'],
            wgt=P['mel_cap'] * 0.15, align='c')
        staff_y = fy + P['pass_cap'] + P['mel_cap'] + 66
    staff_h = P['staff_h']
    staff(pic, 56, staff_y, W - 112, staff_h, label_cap=P['staff_label'])
    bot = staff_y + staff_h
    if P.get('stamps_line'):
        ly = bot + 24
        put(pic, 56, ly, 'SOUNDCHECK STAMPS:', 16, gold, wgt=2.6, track=2)
        put(pic, 330, ly, 'FIRST NOTE earned', 17, INK['white'], wgt=2.8)
        put(pic, W - 56, ly, 'TUNING · REHEARSAL · FULL SCORE — not yet', 15,
            INK['muted'], wgt=2.4, align='r')
        bot = ly + 8
    if P['stamps_row']:
        ry = bot + 18
        put(pic, 56, ry + 16, 'SOUNDCHECK STAMPS', 16, gold, wgt=2.6, track=3)
        stamp(pic, 110, ry + 66, 44)
        put(pic, 172, ry + 52, 'FIRST NOTE', 24, INK['white'], wgt=4.0)
        put(pic, 172, ry + 78, 'Day 1 · Earned · Soundcheck check-in complete', 16,
            INK['muted'], wgt=2.6)
        for j, nm in enumerate(['TUNING', 'REHEARSAL', 'FULL SCORE']):
            cx = 640 + j * 118
            pic.ring(cx, ry + 66, 34, 38, INK['line'])
            put(pic, cx, ry + 62, nm, 11.5, INK['muted'], wgt=2.0, align='c')
            put(pic, cx, ry + 80, 'NOT YET', 10.5, INK['muted'], wgt=1.8, align='c')
        bot = ry + 122
    # annotation strip below the screenshot
    if P['annot']:
        ay = cy0 + ch + 16
        pic.rbox(28, ay, W - 56, W - ay - 28, 14, INK['bg2'])
        pic.rframe(28, ay, W - 56, W - ay - 28, 14, 1.8, gold)
        put(pic, W / 2, ay + 27, 'FIRST NOTE STAMP — DETAIL PASSPORT', 23, gold2,
            wgt=3.9, track=1, align='c')
        fit(pic, W / 2, ay + 58, 'Name: kimia.ai · Prelude Pass #414', 24, W - 120,
            INK['white'], wgt=4.0, align='c')
        fit(pic, W / 2, ay + 89, 'Melody: C4 E5 C5 C4 A5 A4 A5 D5', 24, W - 120,
            INK['white'], wgt=4.0, align='c')
    return bot


def shrink(pic):
    n = pic.over * pic.over
    half = n // 2
    rows = []
    for y in range(W):
        out = bytearray(W * 3)
        src = [pic.rows[y * pic.over + k] for k in range(pic.over)]
        for x in range(W):
            r = g = b = 0
            bx = x * pic.over * 3
            for row in src:
                for k in range(pic.over):
                    i = bx + k * 3
                    r += row[i]
                    g += row[i + 1]
                    b += row[i + 2]
            o = x * 3
            out[o] = (r + half) // n
            out[o + 1] = (g + half) // n
            out[o + 2] = (b + half) // n
        rows.append(bytes(out))
    return rows


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _filt(ft, row, prev, bpp):
    out = bytearray(len(row))
    if ft == 0:
        out[:] = row
    elif ft == 1:
        for i, v in enumerate(row):
            out[i] = (v - (row[i - bpp] if i >= bpp else 0)) & 0xFF
    elif ft == 2:
        for i, v in enumerate(row):
            out[i] = (v - (prev[i] if prev else 0)) & 0xFF
    elif ft == 3:
        for i, v in enumerate(row):
            a = row[i - bpp] if i >= bpp else 0
            b = prev[i] if prev else 0
            out[i] = (v - ((a + b) // 2)) & 0xFF
    else:
        for i, v in enumerate(row):
            a = row[i - bpp] if i >= bpp else 0
            b = prev[i] if prev else 0
            c = prev[i - bpp] if (prev and i >= bpp) else 0
            out[i] = (v - _paeth(a, b, c)) & 0xFF
    return bytes(out)


_ABS = bytes(min(v, 256 - v) for v in range(256))


def _fall(rows, bpp):
    parts = []
    prev = None
    for row in rows:
        bt, bd, bs = None, None, None
        for ft in (0, 1, 2, 3, 4):
            cand = _filt(ft, row, prev, bpp)
            sc = sum(cand.translate(_ABS))
            if bs is None or sc < bs:
                bt, bd, bs = ft, cand, sc
        parts.append(bytes([bt]) + bd)
        prev = row
    return b''.join(parts)


def _chunk(tag, data):
    return (struct.pack('>I', len(data)) + tag + data +
            struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF))


def _asm(ctype, extra, raw):
    comp = zlib.compressobj(9, zlib.DEFLATED, 15)
    idat = comp.compress(raw) + comp.flush()
    out = [b'\x89PNG\r\n\x1a\n',
           _chunk(b'IHDR', struct.pack('>IIBBBBB', W, W, 8, ctype, 0, 0, 0))]
    out.extend(extra)
    for i in range(0, len(idat), 65536):
        out.append(_chunk(b'IDAT', idat[i:i + 65536]))
    out.append(_chunk(b'IEND', b''))
    return b''.join(out)


def encode(rows):
    tc = _asm(2, [], _fall(rows, 3))
    counts = {}
    for row in rows:
        for i in range(0, len(row), 3):
            px = (row[i], row[i + 1], row[i + 2])
            counts[px] = counts.get(px, 0) + 1
    pal = sorted(counts, key=lambda c: (-counts[c], c))[:256]
    idx = {c: i for i, c in enumerate(pal)}
    cache = {}

    def near(px):
        if px in cache:
            return cache[px]
        if px in idx:
            cache[px] = idx[px]
            return idx[px]
        best, bd = 0, None
        for i, c in enumerate(pal):
            d = (px[0] - c[0]) ** 2 + (px[1] - c[1]) ** 2 + (px[2] - c[2]) ** 2
            if bd is None or d < bd:
                best, bd = i, d
        cache[px] = best
        return best

    irows = []
    for row in rows:
        ib = bytearray(W)
        for x in range(W):
            i = x * 3
            ib[x] = near((row[i], row[i + 1], row[i + 2]))
        irows.append(bytes(ib))
    pl = _asm(3, [_chunk(b'PLTE', b''.join(bytes(c) for c in pal))], _fall(irows, 1))
    return pl if len(pl) < len(tc) else tc


def render(P, over=3):
    pic = Pic(over)
    scene(pic, P)
    return encode(shrink(pic))


BASE = dict(layout='left', stamp_r=205, name_cap=66, pass_cap=84, mel_cap=44,
            staff_h=118, staff_label=24, card_h=724, chips=True,
            stamps_row=False, annot=True, stamps_line=True)


def main():
    data = render(BASE, over=3)
    out_dir = os.environ.get('MAKEFUN_OUTPUT_DIR') or '/output'
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'entry.png')
    with open(path, 'wb') as fh:
        fh.write(data)
    print('wrote %s (%d bytes)' % (path, len(data)))


if __name__ == '__main__':
    main()
