#!/usr/bin/env python3
"""Render the FIRST NOTE badge presentation card (1024x1024 PNG).

The card presents the SYMPHONY Prelude FIRST NOTE Soundcheck stamp for the
Binance Agent ID kimia.ai: Prelude Pass #414 and the personal eight-note
melody C4 E5 C5 C4 A5 A4 A5 D5 (durations 0.5/0.5/1/0.5/1/0.5/0.5/1 beats).

Everything is drawn with the Python standard library only, because the
grading sandbox (python:3.13-slim) ships no imaging packages. The picture is
rasterised on a 3x supersampled canvas with a small stroke-vector typeface,
box-downsampled, and written by a deterministic PNG encoder. No network, no
randomness, no clocks: repeated runs produce identical bytes.
"""
import math
import os
import struct
import zlib

SIZE = 1024          # output is SIZE x SIZE
OVER = 3             # supersampling factor per axis

# Flat palette. Keeping the colour count low keeps the PNG small, and the
# smaller file wins exact ties in this competition.
TONE = {
    'navy': (10, 26, 56),
    'navy2': (18, 40, 78),
    'panel': (15, 32, 66),
    'gold': (212, 175, 55),
    'gold_d': (176, 141, 32),
    'cream': (247, 241, 222),
    'paper': (252, 249, 240),
    'ink': (16, 28, 52),
    'ink2': (52, 66, 92),
    'stamp': (27, 58, 107),
    'stamp_l': (232, 238, 248),
    'red': (168, 48, 38),
    'muted': (168, 178, 198),
}


class Canvas:
    """Supersampled RGB framebuffer with scanline drawing primitives.

    Public coordinates are in final-image pixels; every primitive converts
    to supersampled device pixels with q() before touching rows.
    """

    def __init__(self, size, over):
        self.size = size
        self.over = over
        self.dev = size * over
        self.rows = [bytearray(self.dev * 3) for _ in range(self.dev)]

    def q(self, v):
        return int(round(v * self.over))

    def span(self, y, x0, x1, rgb):
        """Paint the inclusive horizontal run x0..x1 on device row y."""
        if y < 0 or y >= self.dev:
            return
        lo = 0 if x0 < 0 else x0
        hi = self.dev - 1 if x1 >= self.dev else x1
        if hi < lo:
            return
        row = self.rows[y]
        row[lo * 3:(hi + 1) * 3] = bytes(rgb) * (hi - lo + 1)

    def rect(self, x, y, w, h, rgb):
        left = self.q(x)
        right = self.q(x + w) - 1
        for yy in range(self.q(y), self.q(y + h)):
            self.span(yy, left, right, rgb)

    def disc(self, cx, cy, r, rgb):
        cx, cy, r = self.q(cx), self.q(cy), self.q(r)
        rr = r * r
        for yy in range(cy - r, cy + r + 1):
            dy = yy - cy
            dx = int(math.sqrt(max(0, rr - dy * dy)))
            self.span(yy, cx - dx, cx + dx, rgb)

    def annulus(self, cx, cy, r_in, r_out, rgb):
        cx, cy = self.q(cx), self.q(cy)
        r_in, r_out = self.q(r_in), self.q(r_out)
        for yy in range(cy - r_out, cy + r_out + 1):
            dy = yy - cy
            d2 = dy * dy
            if d2 > r_out * r_out:
                continue
            xo = int(math.sqrt(r_out * r_out - d2))
            if d2 >= r_in * r_in:
                self.span(yy, cx - xo, cx + xo, rgb)
            else:
                xi = int(math.sqrt(r_in * r_in - d2))
                self.span(yy, cx - xo, cx - xi - 1, rgb)
                self.span(yy, cx + xi + 1, cx + xo, rgb)

    def ellipse(self, cx, cy, rx, ry, rgb, rot=0.0):
        """Filled ellipse; rot rotates it by that many radians on screen."""
        cx, cy, rx, ry = self.q(cx), self.q(cy), self.q(rx), self.q(ry)
        reach = int(math.sqrt(rx * rx + ry * ry)) + 1
        ca, sa = math.cos(rot), math.sin(rot)
        for yy in range(cy - reach, cy + reach + 1):
            dy = yy - cy
            # Row-wise solution of the rotated quadratic form for dx.
            a = (ca * ca) / (rx * rx) + (sa * sa) / (ry * ry)
            b = 2.0 * dy * ca * sa * (1.0 / (rx * rx) - 1.0 / (ry * ry))
            c = dy * dy * ((sa * sa) / (rx * rx) + (ca * ca) / (ry * ry)) - 1.0
            disc = b * b - 4.0 * a * c
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x0 = int(math.ceil((-b - root) / (2.0 * a)))
            x1 = int(math.floor((-b + root) / (2.0 * a)))
            self.span(yy, cx + x0, cx + x1, rgb)

    def segment(self, x1, y1, x2, y2, width, rgb):
        """Thick line with round caps, stamped from overlapping discs."""
        x1, y1, x2, y2, width = (self.q(x1), self.q(y1), self.q(x2),
                                 self.q(y2), self.q(width))
        r = max(1, width // 2)
        length = math.hypot(x2 - x1, y2 - y1)
        stamps = max(1, int(length / max(1.0, r * 0.55)))
        rr = r * r
        for i in range(stamps + 1):
            t = i / stamps
            cx = int(round(x1 + (x2 - x1) * t))
            cy = int(round(y1 + (y2 - y1) * t))
            for yy in range(cy - r, cy + r + 1):
                dy = yy - cy
                dx = int(math.sqrt(max(0, rr - dy * dy)))
                self.span(yy, cx - dx, cx + dx, rgb)

    def path(self, points, width, rgb):
        for i in range(len(points) - 1):
            (ax, ay), (bx, by) = points[i], points[i + 1]
            self.segment(ax, ay, bx, by, width, rgb)

    def poly(self, points, rgb):
        """Even-odd scanline polygon fill."""
        dev_pts = [(self.q(x), self.q(y)) for x, y in points]
        ys = [p[1] for p in dev_pts]
        top = max(0, min(ys))
        bottom = min(self.dev - 1, max(ys))
        n = len(dev_pts)
        for yy in range(top, bottom + 1):
            crossings = []
            for i in range(n):
                x1, y1 = dev_pts[i]
                x2, y2 = dev_pts[(i + 1) % n]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    crossings.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            crossings.sort()
            for i in range(0, len(crossings) - 1, 2):
                self.span(yy, int(math.ceil(crossings[i])),
                          int(math.floor(crossings[i + 1])), rgb)

    def rounded(self, x, y, w, h, r, rgb):
        self.rect(x + r, y, w - 2 * r, h, rgb)
        self.rect(x, y + r, w, h - 2 * r, rgb)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.disc(cx, cy, r, rgb)

    def rounded_outline(self, x, y, w, h, r, lw, rgb):
        self.segment(x + r, y, x + w - r, y, lw, rgb)
        self.segment(x + r, y + h, x + w - r, y + h, lw, rgb)
        self.segment(x, y + r, x, y + h - r, lw, rgb)
        self.segment(x + w, y + r, x + w, y + h - r, lw, rgb)
        corners = ((x + r, y + r, 180), (x + w - r, y + r, 270),
                   (x + w - r, y + h - r, 0), (x + r, y + h - r, 90))
        for cx, cy, start in corners:
            arc_pts = []
            for k in range(9):
                a = math.radians(start + k * 11.25)
                arc_pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
            self.path(arc_pts, lw, rgb)

    def star(self, cx, cy, r, rgb):
        pts = []
        for k in range(10):
            a = -math.pi / 2 + k * math.pi / 5
            rr = r if k % 2 == 0 else r * 0.45
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        self.poly(pts, rgb)


# ------------------------------------------------------------ typeface -----
# Stroke glyphs in a compact text encoding. Coordinates live in glyph space:
# baseline y=0, cap height 14, x-height 10, descenders down to -4, y up.
# Each entry is "ADVANCE|STROKE;STROKE;..." where a stroke is a run of
# space-separated items: "x,y" is a point and "A:cx,cy,rx,ry,a0,a1,n" expands
# to an elliptical arc of n+1 points from angle a0 to a1 (degrees).
GLYPH_SRC = {
    'A': "10|0,0 5,14 10,0;2.3,5 7.7,5",
    'B': "9.5|0,0 0,14;0,14 4.6,14 6.8,12.7 7.4,10.5 6.8,8.3 4.6,7 0,7;0,7 5.2,7 7.6,5.6 8.2,3.5 7.6,1.4 5.2,0 0,0",
    'C': "10|A:5.1,7,4.5,6.8,52,308,16",
    'D': "10|0,0 0,14 4.8,14 7.9,11.4 9.1,7 7.9,2.6 4.8,0 0,0",
    'E': "9|8.6,14 0,14 0,0 8.6,0;0,7.1 7,7.1",
    'F': "8.5|8.5,14 0,14 0,0;0,7.1 6.8,7.1",
    'G': "10.5|A:5.2,7,4.7,6.8,52,318,16;5.4,6.3 10.1,6.3 10.1,2.6",
    'H': "10|0,0 0,14;10,0 10,14;0,7 10,7",
    'I': "4.6|2.3,0 2.3,14;0.2,14 4.4,14;0.2,0 4.4,0",
    'J': "8|7.6,14 7.6,3.8 6.4,1.3 3.8,0 1.2,0.6 0.1,2.2",
    'K': "10|0,0 0,14;9.4,14 1.6,6.9;3.4,8.7 10,0",
    'L': "8.5|0,14 0,0 8.5,0",
    'M': "13|0,0 0,14 6.5,4.6 13,14 13,0",
    'N': "10.5|0,0 0,14 10.5,0 10.5,14",
    'O': "10.5|A:5.25,7,4.9,6.9,0,360,22",
    'P': "9.5|0,0 0,14;0,14 5,14 7.2,12.6 7.8,10.2 7.2,7.9 5,6.9 0,6.9",
    'Q': "10.5|A:5.25,7,4.9,6.9,0,360,22;6.6,3.4 10.4,-1",
    'R': "10|0,0 0,14;0,14 5,14 7.2,12.6 7.8,10.2 7.2,7.9 5,6.9 0,6.9;4.9,6.9 9.8,0",
    'S': "9.5|8.7,12.1 6.9,13.8 4.1,14 1.9,12.9 1,10.3 2,8.3 4.8,7 7.6,5.8 8.7,3.9 7.9,1.5 5.2,0 2.2,0.2 0.7,1.9",
    'T': "9.5|0,14 9.5,14;4.75,14 4.75,0",
    'U': "10.5|0,14 0,4.6 A:5.25,4.6,5.25,4.6,180,360,12 10.5,14",
    'V': "10.5|0,14 5.25,0 10.5,14",
    'W': "14|0,14 3.2,0 7,10.4 10.8,0 14,14",
    'X': "10|0,0 10,14;0,14 10,0",
    'Y': "10|0,14 5,7.4 10,14;5,7.4 5,0",
    'Z': "9.5|0.4,14 9.5,14 0.4,0 9.5,0",
    '0': "9.5|A:4.75,7,4.2,6.9,0,360,22",
    '1': "6.4|1,11.3 3.8,14 3.8,0;0.6,0 6.2,0",
    '2': "9|1.2,11.6 3.2,13.8 6,14 8,12.6 8.4,10 6.8,7.4 0.8,0 8.8,0",
    '3': "9|1.4,12.4 3.6,14 6.2,13.8 8,11.8 7.2,9.4 4.6,8.2;4.6,8.2 7.4,7.2 8.4,4.6 7.6,1.6 5,0 2.2,0.2 0.8,1.6",
    '4': "9.5|6.8,0 6.8,14 0.6,4.6 9.2,4.6",
    '5': "9|8.4,14 1.2,14 1,8.5 4,9.3 7,8.5 8.4,6 8,2.6 5.8,0.4 2.6,0.2 0.8,1.6",
    '6': "9|8,12.2 5.8,13.8 3.2,13.2 1.4,10.4 1,6.2;A:4.7,4.6,3.9,4.6,0,360,18",
    '7': "9|0.6,14 8.8,14 3.8,0",
    '8': "9|A:4.5,10.6,3.2,3.4,0,360,16;A:4.5,4.1,3.9,4.1,0,360,18",
    '9': "9|A:4.4,9.4,3.9,4.6,0,360,18;8.2,9.4 8,4.2 6.6,1.2 3.8,0.2 1.2,1.4",
    ' ': "5|",
    '#': "11|3.4,0 4.8,14;7.4,0 8.8,14;0.6,4.6 10.4,4.6;0.6,9.4 10.4,9.4",
    '.': "4|2,1.1 2,0.1",
    ',': "4.5|2.7,1.5 1.8,-1.6",
    ':': "4|2,11.2 2,10.2;2,1.1 2,0.1",
    ';': "4.5|2.2,11.2 2.2,10.2;2.7,1.5 1.8,-1.6",
    '-': "6|0.6,5.2 5.4,5.2",
    '—': "12|0.4,5.2 11.6,5.2",
    '/': "7|1,0 6,14",
    '(': "5|4.4,14 2.1,10.2 1.3,7 2.1,3.8 4.4,0",
    ')': "5|0.6,14 2.9,10.2 3.7,7 2.9,3.8 0.6,0",
    "'": "3.5|1.9,14 1.5,11",
    '"': "5.5|1.4,14 1.1,11.2;4.2,14 3.9,11.2",
    '&': "10|7.8,11.8 5.8,13.8 3.4,13.4 2.2,11.4 3,9.2 6.8,4.4 8.6,1.6;3.4,8.8 1.2,5.6 1,2.4 2.6,0.4 5.6,0.2 8.4,2.2;6.8,4.4 9.6,0.4",
    '+': "8|4,1.5 4,12.5;0.8,7 7.2,7",
    '*': "8|4,2 4,12;1.2,4.2 6.8,9.8;6.8,4.2 1.2,9.8",
    '=': "8|0.8,9.4 7.2,9.4;0.8,4.6 7.2,4.6",
    '!': "4|2,14 2,4.6;2,1.1 2,0.1",
    '?': "9|1.4,11.8 3.4,13.8 6.2,13.8 8,11.8 7.4,9.4 4.6,7.6 4.6,5.4;4.6,1.1 4.6,0.1",
    '%': "11|A:2.8,11.2,2.1,2.4,0,360,12;9.2,14 1.8,0;A:8.2,2.8,2.1,2.4,0,360,12",
    '@': "13|A:6.5,7,6,6.9,0,360,22;A:6.2,5.6,2.6,3.4,0,360,14;8.8,9 8.8,3.4 10.2,2.2",
    '•': "5|2.5,5.8 2.5,4.6",
    '·': "4|2,5.6 2,4.8",
    'a': "9|A:4,5,3.6,5,0,360,18;7.6,10 7.6,0",
    'b': "9.5|0.9,14 0.9,0;A:5.2,5,3.9,5,0,360,18",
    'c': "8.5|A:4.4,5,3.8,5,50,310,14",
    'd': "9.5|A:4.3,5,3.9,5,0,360,18;8.4,14 8.4,0",
    'e': "9|0.9,6.3 8.5,6.3;A:4.6,5,4,5.1,8,338,16",
    'f': "5.5|4.9,13.9 3.3,13.5 2.5,11.4 2.5,0;0.6,9.5 5.2,9.5",
    'g': "9.5|A:4.3,5,3.9,5,0,360,18;8.4,10 8.4,-1 7,-3.2 4,-4 1.2,-3.2 0.4,-1.3",
    'h': "9.5|0.9,14 0.9,0;0.9,5.4 1.9,8.8 4.6,10 7.4,8.8 8.4,5.4 8.4,0",
    'i': "4|2,13.7 2,12.3;2,10 2,0",
    'j': "5|3.3,13.7 3.3,12.3;3.3,10 3.3,-1.8 2,-3.4 0.2,-2.6",
    'k': "9|0.9,14 0.9,0;8.4,10 1.7,4.9;3.5,6.5 8.8,0",
    'l': "4|2,14 2,0",
    'm': "14|0.9,10 0.9,0;0.9,5.4 1.9,8.8 4.4,10 6.6,8.8 7.3,5.4 7.3,0;7.3,5.4 8.3,8.8 10.8,10 13,8.8 13.7,5.4 13.7,0",
    'n': "9.5|0.9,10 0.9,0;0.9,5.4 1.9,8.8 4.6,10 7.4,8.8 8.4,5.4 8.4,0",
    'o': "9.5|A:4.75,5,4.3,5,0,360,18",
    'p': "9.5|0.9,10 0.9,-4;A:5.2,5,3.9,5,0,360,18",
    'q': "9.5|A:4.3,5,3.9,5,0,360,18;8.4,10 8.4,-4;8.4,-2.4 9.6,-4",
    'r': "6.5|0.9,10 0.9,0;0.9,5.8 2,8.8 4.4,10 6.2,9.2",
    's': "8.5|7.6,8.7 5.9,10 3.5,10 1.7,9 1,7.2 1.8,5.8 4.2,5 6.6,4.2 7.6,2.8 6.8,1 4.4,0 1.9,0.2 0.6,1.4",
    't': "6|3,13.2 3,2.4 3.8,0.8 5.5,0.6;0.6,9.6 5.6,9.6",
    'u': "9.5|0.9,10 0.9,4.3 A:4.65,4.3,3.75,4.3,180,360,10 8.4,10;8.4,10 8.4,0",
    'v': "9|0,10 4.5,0 9,10",
    'w': "13|0,10 3,0 6.5,7.4 10,0 13,10",
    'x': "8.5|0.4,0 8.1,10;0.4,10 8.1,0",
    'y': "9|0,10 4.5,3.2 9,10;4.5,3.2 4.5,-1.6 3.2,-3.4 1.2,-3.6 0.2,-2.4",
    'z': "8.5|0.4,10 8.1,10 0.4,0 8.1,0",
}

CAP_H = 14.0
SIDE = 0.55  # side bearing in glyph units, applied on both sides


def _arc_points(cx, cy, rx, ry, a0, a1, n):
    pts = []
    for k in range(n + 1):
        ang = math.radians(a0 + (a1 - a0) * k / n)
        pts.append((cx + rx * math.cos(ang), cy + ry * math.sin(ang)))
    return pts


def _parse_glyph(spec):
    adv_txt, _, body = spec.partition('|')
    strokes = []
    if body:
        for stroke_txt in body.split(';'):
            pts = []
            for item in stroke_txt.split(' '):
                if item.startswith('A:'):
                    vals = item[2:].split(',')
                    pts.extend(_arc_points(float(vals[0]), float(vals[1]),
                                           float(vals[2]), float(vals[3]),
                                           float(vals[4]), float(vals[5]),
                                           int(vals[6])))
                else:
                    xs, ys = item.split(',')
                    pts.append((float(xs), float(ys)))
            strokes.append(pts)
    return float(adv_txt), strokes


GLYPHS = {ch: _parse_glyph(spec) for ch, spec in GLYPH_SRC.items()}
MISSING = (6.0, [[(0, 0), (6, 0), (6, 14), (0, 14), (0, 0)]])


def _advance(ch):
    return GLYPHS.get(ch, (6.0, []))[0] + 2 * SIDE


def measure(s, cap, tracking=0.0):
    sc = cap / CAP_H
    total = 0.0
    for ch in s:
        total += _advance(ch) * sc + tracking
    return total - (tracking if s else 0.0)


def text(cv, x, baseline, s, cap, rgb, weight=None, tracking=0.0, align='l'):
    """Draw a string with its baseline at y=baseline (screen coords)."""
    if weight is None:
        weight = max(1.6, cap * 0.135)
    sc = cap / CAP_H
    width = measure(s, cap, tracking)
    if align == 'c':
        x = x - width / 2.0
    elif align == 'r':
        x = x - width
    cursor = x
    for ch in s:
        adv, strokes = GLYPHS.get(ch, MISSING)
        for stroke in strokes:
            pts = [(cursor + (gx + SIDE) * sc, baseline - gy * sc)
                   for gx, gy in stroke]
            if len(pts) == 1:
                cv.disc(pts[0][0], pts[0][1], weight / 2.0, rgb)
            else:
                cv.path(pts, weight, rgb)
        cursor += (adv + 2 * SIDE) * sc + tracking
    return width


def fitted_text(cv, x, baseline, s, cap, maxw, rgb, weight=None,
                tracking=0.0, align='l'):
    """Draw text, shrinking the cap height until it fits maxw pixels."""
    while cap > 8 and measure(s, cap, tracking) > maxw:
        cap *= 0.96
    drawn = text(cv, x, baseline, s, cap, rgb, weight=weight,
                 tracking=tracking, align=align)
    return drawn, cap


def _arc_glyph(cv, cx, cy, radius, ch, sc, weight, rgb, ang, flip):
    adv, strokes = GLYPHS.get(ch, (6.0, []))
    ca, sa = math.cos(ang), math.sin(ang)
    if not flip:
        # Top arc: glyphs stand on the circle, heads pointing outward.
        ux, uy = -sa, ca
        vx, vy = ca, sa
        base_r = radius - 7.0 * sc
    else:
        # Bottom arc: glyphs hang from the circle, heads pointing inward.
        ux, uy = sa, -ca
        vx, vy = -ca, -sa
        base_r = radius + 7.0 * sc
    ox, oy = cx + base_r * ca, cy + base_r * sa
    for stroke in strokes:
        pts = []
        for gx, gy in stroke:
            lx = (gx - adv / 2.0) * sc
            ly = gy * sc
            pts.append((ox + ux * lx + vx * ly, oy + uy * lx + vy * ly))
        cv.path(pts, weight, rgb)


def arc_text(cv, cx, cy, radius, s, cap, rgb, weight, center_deg, flip=False):
    """Set a string along a circular arc centred at center_deg (screen
    angle: 0 = east, -90 = top, 90 = bottom). flip suits bottom arcs."""
    sc = cap / CAP_H
    widths = [_advance(ch) * sc for ch in s]
    total = sum(widths) + (len(s) - 1) * cap * 0.16
    span = total / radius
    a_center = math.radians(center_deg)
    if not flip:
        a = a_center - span / 2.0
        for ch, chw in zip(s, widths):
            _arc_glyph(cv, cx, cy, radius, ch, sc, weight, rgb,
                       a + (chw / 2.0) / radius, flip)
            a += (chw + cap * 0.16) / radius
    else:
        a = a_center + span / 2.0
        for ch, chw in zip(s, widths):
            _arc_glyph(cv, cx, cy, radius, ch, sc, weight, rgb,
                       a - (chw / 2.0) / radius, flip)
            a -= (chw + cap * 0.16) / radius


# --------------------------------------------------------------- scene -----
# (note name, treble staff position with the E4 line at 0, length in beats)
MELODY = [('C4', -2, 0.5), ('E5', 7, 0.5), ('C5', 5, 1.0), ('C4', -2, 0.5),
          ('A5', 10, 1.0), ('A4', 3, 0.5), ('A5', 10, 0.5), ('D5', 6, 1.0)]


def note_glyph(cv, cx, cy, scale, rgb):
    """Bold eighth-note symbol centred near (cx, cy)."""
    cv.ellipse(cx - 10 * scale, cy + 12 * scale, 18 * scale, 12.5 * scale,
               rgb, rot=-0.35)
    stem_x = cx + 6 * scale
    cv.segment(stem_x, cy + 10 * scale, stem_x, cy - 44 * scale,
               6.5 * scale, rgb)
    flag = [(stem_x, cy - 44 * scale), (stem_x, cy - 18 * scale),
            (stem_x + 22 * scale, cy - 6 * scale),
            (stem_x + 24 * scale, cy - 28 * scale),
            (stem_x + 13 * scale, cy - 40 * scale)]
    cv.poly(flag, rgb)


def stamp(cv, cx, cy, r):
    gold = TONE['gold']
    # Perforated edge: a ring of small dots just outside the stamp body.
    for k in range(48):
        a = 2 * math.pi * k / 48
        cv.disc(cx + (r + 13) * math.cos(a), cy + (r + 13) * math.sin(a),
                3.4, TONE['gold_d'])
    cv.disc(cx, cy, r, TONE['stamp'])
    cv.annulus(cx, cy, r - 5, r, gold)
    cv.annulus(cx, cy, r - 40, r - 36, gold)
    ring_r = r - 20
    arc_text(cv, cx, cy, ring_r, 'FIRST NOTE', 28, gold, 4.0, -90, flip=False)
    arc_text(cv, cx, cy, ring_r, 'SOUNDCHECK', 28, gold, 4.0, 90, flip=True)
    cv.star(cx - ring_r, cy, 10, gold)
    cv.star(cx + ring_r, cy, 10, gold)
    cv.disc(cx, cy, r - 40, TONE['stamp_l'])
    cv.annulus(cx, cy, r - 44, r - 40, TONE['stamp'])
    note_glyph(cv, cx, cy - 76, 0.95, TONE['stamp'])
    cv.star(cx - 60, cy - 80, 8, TONE['gold_d'])
    cv.star(cx + 60, cy - 80, 8, TONE['gold_d'])
    text(cv, cx, cy + 14, 'FIRST', 58, TONE['stamp'], weight=9.6,
         tracking=2, align='c')
    text(cv, cx, cy + 74, 'NOTE', 58, TONE['stamp'], weight=9.6,
         tracking=2, align='c')
    cv.segment(cx - 56, cy + 90, cx + 56, cy + 90, 2.6, TONE['gold_d'])
    earned_w = measure('EARNED', 27, 5)
    tick = [(cx - earned_w / 2 - 30, cy + 110),
            (cx - earned_w / 2 - 24, cy + 117),
            (cx - earned_w / 2 - 11, cy + 99)]
    cv.path(tick, 4.6, TONE['red'])
    text(cv, cx + 7, cy + 120, 'EARNED', 27, TONE['red'], weight=4.8,
         tracking=5, align='c')


def field(cv, chip_cy, num, label, value, value_cap):
    """One numbered passport field: gold chip, label, big value, gold rule."""
    cv.disc(557, chip_cy, 17, TONE['gold'])
    text(cv, 557, chip_cy + 9, num, 24, TONE['navy'], weight=4.2, align='c')
    label_base = chip_cy + 9
    text(cv, 588, label_base, label, 25, TONE['ink2'], weight=3.8, tracking=3)
    value_base = label_base + value_cap + 16
    fitted_text(cv, 544, value_base, value, value_cap, 384, TONE['ink'],
                weight=value_cap * 0.15, tracking=1)
    cv.segment(544, value_base + 18, 928, value_base + 18, 2.2, TONE['gold_d'])
    return value_base + 18


def clef(cv, cx, g_y):
    """Stylised treble clef centred on the G line at g_y."""
    pts = []
    for k in range(13):
        t = k / 12.0
        pts.append((cx + 11 * math.sin(t * math.pi * 0.9) - 2,
                    g_y - 62 + t * 52))
    for k in range(1, 17):
        a = -math.pi / 2 + (k / 16.0) * math.pi * 1.85
        rr = 17 - 5 * (k / 16.0)
        pts.append((cx + rr * math.cos(a), g_y + rr * math.sin(a) * 0.92))
    cv.path(pts, 5.2, TONE['gold'])
    cv.segment(cx - 1, g_y - 64, cx - 1, g_y + 38, 5.2, TONE['gold'])
    tail = [(cx - 1 + 7 * math.sin((k / 10.0) * math.pi),
             g_y + 38 + (k / 10.0) * 16) for k in range(11)]
    tail += [(cx - 8, g_y + 52), (cx - 12, g_y + 46)]
    cv.path(tail, 4.8, TONE['gold'])


def staff(cv, px, py, pw, ph):
    cv.rounded(px, py, pw, ph, 14, TONE['panel'])
    cv.rounded_outline(px, py, pw, ph, 14, 2.0, TONE['gold'])
    text(cv, px + pw / 2, py + 28, 'PERSONAL 8-NOTE MELODY', 20,
         TONE['gold'], weight=3.4, tracking=3, align='c')
    x0, x1 = px + 64, px + pw - 24
    spacing = 10.5
    bottom_y = py + 94  # E4 line, staff position 0
    for i in range(5):
        y = bottom_y - i * spacing
        cv.segment(x0, y, x1, y, 1.7, TONE['cream'])
    clef(cv, px + 92, bottom_y - spacing)
    nx0 = px + 178
    step = (px + pw - 60 - nx0) / 7.0
    for i, (name, pos, dur) in enumerate(MELODY):
        cx = nx0 + i * step
        cy = bottom_y - pos * (spacing / 2.0)
        # Ledger lines sit on even positions outside the 0..8 staff span.
        ledgers = []
        p = pos
        while p < 0:
            if p % 2 == 0:
                ledgers.append(p)
            p += 1
        p = pos
        while p > 8:
            if p % 2 == 0:
                ledgers.append(p)
            p -= 1
        for lp in ledgers:
            ly = bottom_y - lp * spacing / 2.0
            cv.segment(cx - 17, ly, cx + 17, ly, 1.7, TONE['cream'])
        if dur >= 1.0:  # half note: open head
            cv.ellipse(cx, cy, 10.5, 7.2, TONE['cream'], rot=-0.32)
            cv.ellipse(cx, cy, 5.6, 3.4, TONE['panel'], rot=-0.32)
        else:  # quarter note: filled head
            cv.ellipse(cx, cy, 10.5, 7.2, TONE['cream'], rot=-0.32)
        if pos < 4:  # stem up
            sx = cx + 9.4
            cv.segment(sx, cy - 1, sx, cy - 44, 3.0, TONE['cream'])
            if dur < 1.0:
                cv.poly([(sx, cy - 44), (sx, cy - 24), (sx + 15, cy - 14),
                         (sx + 16, cy - 30), (sx + 7, cy - 40)], TONE['cream'])
        else:  # stem down
            sx = cx - 9.4
            cv.segment(sx, cy + 1, sx, cy + 44, 3.0, TONE['cream'])
            if dur < 1.0:
                cv.poly([(sx, cy + 44), (sx, cy + 24), (sx + 15, cy + 34),
                         (sx + 16, cy + 18), (sx + 7, cy + 40)], TONE['cream'])
        text(cv, cx, py + ph - 18, name, 24, TONE['cream'], weight=4.2,
             align='c')
        frac = '1' if dur >= 1.0 else '1/2'
        text(cv, cx, py + ph - 4, frac, 13.5, TONE['gold'], weight=2.2,
             align='c')


def render(cv):
    gold = TONE['gold']
    cv.rect(0, 0, SIZE, SIZE, TONE['navy'])
    # Double gold frame with corner brackets.
    cv.rounded_outline(24, 24, SIZE - 48, SIZE - 48, 6, 3.0, gold)
    cv.rounded_outline(38, 38, SIZE - 76, SIZE - 76, 4, 1.3, gold)
    brackets = ((58, 58, 1, 1), (SIZE - 58, 58, -1, 1),
                (58, SIZE - 58, 1, -1), (SIZE - 58, SIZE - 58, -1, -1))
    for cx, cy, dx, dy in brackets:
        cv.path([(cx + dx * 30, cy), (cx, cy), (cx, cy + dy * 30)], 3.0, gold)
    # Header.
    text(cv, SIZE / 2, 104, 'SYMPHONY', 46, gold, weight=7.5, tracking=14,
         align='c')
    cv.segment(372, 124, 652, 124, 2.2, gold)
    text(cv, SIZE / 2, 154, 'PRELUDE · SOUNDCHECK', 23, TONE['cream'],
         weight=3.6, tracking=4, align='c')
    # Passport card with a navy title band.
    cv.rounded(60, 176, 904, 712, 30, gold)
    cv.rounded(64, 180, 896, 704, 26, TONE['paper'])
    cv.rounded(64, 180, 896, 66, 26, TONE['navy'])
    cv.rect(64, 220, 896, 26, TONE['navy'])
    cv.rounded_outline(64, 180, 896, 704, 26, 3.0, TONE['ink'])
    cv.segment(64, 246, 960, 246, 2.2, gold)
    cv.disc(112, 213, 22, gold)
    text(cv, 112, 222, 'K', 26, TONE['navy'], weight=4.6, align='c')
    text(cv, 148, 224, 'kimia.ai', 30, TONE['cream'], weight=5.0)
    text(cv, 928, 216, 'Detail Passport', 28, gold, weight=4.8, align='r')
    text(cv, 928, 240, 'SOUNDCHECK', 16, TONE['muted'], weight=2.6,
         tracking=3, align='r')
    # Stamp on the left, numbered fields on the right.
    stamp(cv, 302, 492, 190)
    field(cv, 286, '1', 'NAME', 'kimia.ai', 70)
    field(cv, 431, '2', 'PRELUDE PASS', '#414', 82)
    cv.disc(557, 588, 17, gold)
    text(cv, 557, 597, '3', 24, TONE['navy'], weight=4.2, align='c')
    text(cv, 588, 597, '8-NOTE MELODY', 25, TONE['ink2'], weight=3.8,
         tracking=3)
    fitted_text(cv, 544, 650, 'C4 E5 C5 C4', 44, 384, TONE['ink'],
                weight=6.8, tracking=2)
    fitted_text(cv, 544, 706, 'A5 A4 A5 D5', 44, 384, TONE['ink'],
                weight=6.8, tracking=2)
    # Melody staff panel.
    staff(cv, 84, 724, 856, 152)
    # Footer captions restate the three passport details.
    fitted_text(cv, SIZE / 2, 920, 'FIRST NOTE STAMP — DETAIL PASSPORT', 27,
                900, gold, weight=4.6, tracking=2, align='c')
    fitted_text(cv, SIZE / 2, 950,
                'Name kimia.ai · Pass #414 · Melody C4 E5 C5 C4 A5 A4 A5 D5',
                23, 920, TONE['cream'], weight=3.8, align='c')
    fitted_text(cv, SIZE / 2, 976,
                'Binance Agent ID · Soundcheck check-in complete', 19, 900,
                TONE['muted'], weight=3.0, align='c')


# ------------------------------------------------------------ PNG output ---
def shrink(cv):
    """Box-downsample the supersampled canvas to SIZE x SIZE RGB rows."""
    n = cv.over * cv.over
    half = n // 2
    rows = []
    for y in range(SIZE):
        out = bytearray(SIZE * 3)
        src = [cv.rows[y * cv.over + k] for k in range(cv.over)]
        for x in range(SIZE):
            r = g = b = 0
            bx = x * cv.over * 3
            for row in src:
                for k in range(cv.over):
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


def _filter_scanline(ftype, row, prev, bpp):
    out = bytearray(len(row))
    if ftype == 0:
        out[:] = row
    elif ftype == 1:
        for i, v in enumerate(row):
            out[i] = (v - (row[i - bpp] if i >= bpp else 0)) & 0xFF
    elif ftype == 2:
        for i, v in enumerate(row):
            out[i] = (v - (prev[i] if prev else 0)) & 0xFF
    elif ftype == 3:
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


_ABS_TABLE = bytes(min(v, 256 - v) for v in range(256))


def _filter_all(rows, bpp):
    """Pick, per row, the filter whose bytes have the smallest absolute sum."""
    parts = []
    prev = None
    for row in rows:
        best_type, best_data, best_score = None, None, None
        for ftype in (0, 1, 2, 3, 4):
            cand = _filter_scanline(ftype, row, prev, bpp)
            score = sum(cand.translate(_ABS_TABLE))
            if best_score is None or score < best_score:
                best_type, best_data, best_score = ftype, cand, score
        parts.append(bytes([best_type]) + best_data)
        prev = row
    return b''.join(parts)


def _chunk(tag, data):
    return (struct.pack('>I', len(data)) + tag + data +
            struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF))


def _assemble(color_type, extra_chunks, raw):
    comp = zlib.compressobj(9, zlib.DEFLATED, 15)
    idat = comp.compress(raw) + comp.flush()
    out = [b'\x89PNG\r\n\x1a\n',
           _chunk(b'IHDR',
                  struct.pack('>IIBBBBB', SIZE, SIZE, 8, color_type, 0, 0, 0))]
    out.extend(extra_chunks)
    for i in range(0, len(idat), 65536):
        out.append(_chunk(b'IDAT', idat[i:i + 65536]))
    out.append(_chunk(b'IEND', b''))
    return b''.join(out)


def encode_truecolor(rows):
    return _assemble(2, [], _filter_all(rows, 3))


def encode_palette(rows):
    counts = {}
    for row in rows:
        for i in range(0, len(row), 3):
            px = (row[i], row[i + 1], row[i + 2])
            counts[px] = counts.get(px, 0) + 1
    # Palette: most frequent colours first, colour value breaks ties.
    palette = sorted(counts, key=lambda c: (-counts[c], c))[:256]
    index_of = {c: i for i, c in enumerate(palette)}
    cache = {}

    def nearest(px):
        hit = cache.get(px)
        if hit is not None:
            return hit
        if px in index_of:
            cache[px] = index_of[px]
            return index_of[px]
        best, best_d = 0, None
        for i, c in enumerate(palette):
            d = (px[0] - c[0]) ** 2 + (px[1] - c[1]) ** 2 + (px[2] - c[2]) ** 2
            if best_d is None or d < best_d:
                best, best_d = i, d
        cache[px] = best
        return best

    idx_rows = []
    for row in rows:
        idx = bytearray(SIZE)
        for x in range(SIZE):
            i = x * 3
            idx[x] = nearest((row[i], row[i + 1], row[i + 2]))
        idx_rows.append(bytes(idx))
    plte = b''.join(bytes(c) for c in palette)
    return _assemble(3, [_chunk(b'PLTE', plte)], _filter_all(idx_rows, 1))


def main():
    cv = Canvas(SIZE, OVER)
    render(cv)
    rows = shrink(cv)
    truecolor = encode_truecolor(rows)
    paletted = encode_palette(rows)
    data = paletted if len(paletted) < len(truecolor) else truecolor
    out_dir = os.environ.get('MAKEFUN_OUTPUT_DIR') or '/output'
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'entry.png')
    with open(path, 'wb') as fh:
        fh.write(data)
    kind = 'indexed' if data is paletted else 'rgb'
    print('wrote %s (%d bytes, %s)' % (path, len(data), kind))


if __name__ == '__main__':
    main()
