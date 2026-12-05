#!/usr/bin/env python3
"""One Egg, One Legendary Breakfast -- make.fun program/v1 entry.

A pure-stdlib procedural food photograph: the program paints a top-down
plate of a legendary one-egg breakfast (sunny-side-up egg as hero, sourdough
soldiers, crispy bacon, roasted tomato, avocado fan, herbs, chili-oil
drizzle, steam) on a warm wooden table, and writes it to /output/entry.png.

Deterministic: fixed seed, no clock, no network, no files read.
Writes a 1024x1024 PNG, well under the 1 MiB gate.
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
OUT = "/output/entry.png"
SEED = 20261205

rng = random.Random(SEED)

# ---------------------------------------------------------------- buffer
buf = bytearray(W * H * 3)


def _off(x, y):
    return (y * W + x) * 3


def put(x, y, r, g, b):
    if 0 <= x < W and 0 <= y < H:
        o = _off(x, y)
        buf[o] = r
        buf[o + 1] = g
        buf[o + 2] = b


def blend(x, y, r, g, b, a):
    """Alpha-blend one pixel; a in 0..255."""
    if a <= 0 or not (0 <= x < W and 0 <= y < H):
        return
    if a >= 255:
        put(x, y, r, g, b)
        return
    o = _off(x, y)
    ia = 255 - a
    buf[o] = (r * a + buf[o] * ia) // 255
    buf[o + 1] = (g * a + buf[o + 1] * ia) // 255
    buf[o + 2] = (b * a + buf[o + 2] * ia) // 255


def hline(y, x0, x1, r, g, b):
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    o = _off(x0, y)
    n = x1 - x0 + 1
    buf[o:o + n * 3] = bytes((r, g, b)) * n


def hline_a(y, x0, x1, r, g, b, a):
    if a <= 0 or y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    if a >= 255:
        hline(y, x0, x1, r, g, b)
        return
    ia = 255 - a
    o = _off(x0, y)
    for x in range(x0, x1 + 1):
        buf[o] = (r * a + buf[o] * ia) // 255
        buf[o + 1] = (g * a + buf[o + 1] * ia) // 255
        buf[o + 2] = (b * a + buf[o + 2] * ia) // 255
        o += 3


# ---------------------------------------------------------------- gradients
def make_lut(stops):
    """stops: [(t, (r,g,b)), ...] sorted by t in 0..1 -> 256-entry LUT."""
    lut = []
    for i in range(256):
        t = i / 255.0
        j = 0
        while j < len(stops) - 2 and t > stops[j + 1][0]:
            j += 1
        t0, c0 = stops[j]
        t1, c1 = stops[j + 1]
        f = 0.0 if t1 <= t0 else (t - t0) / (t1 - t0)
        f = max(0.0, min(1.0, f))
        lut.append((
            int(c0[0] + (c1[0] - c0[0]) * f),
            int(c0[1] + (c1[1] - c0[1]) * f),
            int(c0[2] + (c1[2] - c0[2]) * f),
        ))
    return lut


def hline_lut(y, x0, x1, lut, t0, t1):
    """Horizontal run whose colour walks lut from t0 to t1."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    span = x1 - x0
    o = _off(x0, y)
    for x in range(x0, x1 + 1):
        t = t0 if span == 0 else t0 + (t1 - t0) * (x - x0) / span
        c = lut[255 if t >= 1 else (0 if t <= 0 else int(t * 255))]
        buf[o] = c[0]
        buf[o + 1] = c[1]
        buf[o + 2] = c[2]
        o += 3


def hline_lut_a(y, x0, x1, lut, t0, t1, a):
    if a <= 0 or y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    span = x1 - x0
    ia = 255 - a
    o = _off(x0, y)
    for x in range(x0, x1 + 1):
        t = t0 if span == 0 else t0 + (t1 - t0) * (x - x0) / span
        c = lut[255 if t >= 1 else (0 if t <= 0 else int(t * 255))]
        buf[o] = (c[0] * a + buf[o] * ia) // 255
        buf[o + 1] = (c[1] * a + buf[o + 1] * ia) // 255
        buf[o + 2] = (c[2] * a + buf[o + 2] * ia) // 255
        o += 3


# ---------------------------------------------------------------- shapes
def ellipse(cx, cy, rx, ry, lut, alpha=255):
    """Filled ellipse; colour = lut[q] with q = squared normalised radius."""
    y0 = max(0, int(cy - ry))
    y1 = min(H - 1, int(cy + ry))
    for y in range(y0, y1 + 1):
        ny = (y - cy) / ry
        rem = 1.0 - ny * ny
        if rem <= 0:
            continue
        hw = rx * math.sqrt(rem)
        xa = int(cx - hw)
        xb = int(cx + hw)
        if alpha >= 255:
            # per-pixel radial colour
            o = _off(max(0, xa), y)
            for x in range(max(0, xa), min(W - 1, xb) + 1):
                nx = (x - cx) / rx
                q = nx * nx + ny * ny
                c = lut[255 if q >= 1 else int(q * 255)]
                buf[o] = c[0]
                buf[o + 1] = c[1]
                buf[o + 2] = c[2]
                o += 3
        else:
            ia = 255 - alpha
            o = _off(max(0, xa), y)
            for x in range(max(0, xa), min(W - 1, xb) + 1):
                nx = (x - cx) / rx
                q = nx * nx + ny * ny
                c = lut[255 if q >= 1 else int(q * 255)]
                buf[o] = (c[0] * alpha + buf[o] * ia) // 255
                buf[o + 1] = (c[1] * alpha + buf[o + 1] * ia) // 255
                buf[o + 2] = (c[2] * alpha + buf[o + 2] * ia) // 255
                o += 3


def disc(cx, cy, r, rgb, alpha=255):
    lut = [rgb] * 256
    ellipse(cx, cy, r, r, lut, alpha)


def ellipse_solid(cx, cy, rx, ry, rgb, alpha=255):
    lut = [rgb] * 256
    ellipse(cx, cy, rx, ry, lut, alpha)


def soft_disc(cx, cy, r, rgb, alpha):
    """Disc whose alpha fades to 0 at the rim (soft shadow / glow)."""
    lut = make_lut([(0.0, rgb), (0.7, rgb), (1.0, rgb)])
    # alpha falloff handled by per-pixel alpha LUT baked into colour mix:
    # simpler: draw concentric discs with decreasing alpha
    steps = 6
    for i in range(steps, 0, -1):
        rr = r * i / steps
        a = int(alpha * (1.0 - (i - 1) / steps) * 0.55)
        disc(cx, cy, rr, rgb, max(0, min(255, a)))


def blob(cx, cy, base_r, harmonics, lut, alpha=255, squash=1.0):
    """Organic blob: radius r(theta) = base_r * (1 + sum a*sin(k*theta+p))."""
    x0 = int(cx - base_r * 1.25)
    x1 = int(cx + base_r * 1.25)
    y0 = int(cy - base_r * 1.25 * squash)
    y1 = int(cy + base_r * 1.25 * squash)
    for y in range(max(0, y0), min(H - 1, y1) + 1):
        dy = (y - cy) / squash
        for x in range(max(0, x0), min(W - 1, x1) + 1):
            dx = x - cx
            th = math.atan2(dy, dx)
            rr = base_r
            for (amp, k, ph) in harmonics:
                rr *= 1.0 + amp * math.sin(k * th + ph)
            d = math.hypot(dx, dy)
            if d > rr:
                continue
            q = d / rr
            # soft rim: fade alpha over outer 6%
            a = alpha
            if q > 0.94:
                a = int(alpha * (1.0 - q) / 0.06)
            c = lut[255 if q >= 1 else int(q * 255)]
            blend(x, y, c[0], c[1], c[2], a)


def poly(points, rgb, alpha=255):
    """Scanline polygon fill."""
    if not points:
        return
    ys = [p[1] for p in points]
    y0 = max(0, int(min(ys)))
    y1 = min(H - 1, int(max(ys)))
    n = len(points)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, y1p = points[i]
            x2, y2p = points[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                t = (y - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            if alpha >= 255:
                hline(y, int(xs[i]), int(xs[i + 1]), rgb[0], rgb[1], rgb[2])
            else:
                hline_a(y, int(xs[i]), int(xs[i + 1]), rgb[0], rgb[1], rgb[2], alpha)


def rounded_rect(x0, y0, x1, y1, rad, rgb, alpha=255):
    poly([(x0 + rad, y0), (x1 - rad, y0), (x1, y0 + rad), (x1, y1 - rad),
          (x1 - rad, y1), (x0 + rad, y1), (x0, y1 - rad), (x0, y0 + rad)],
         rgb, alpha)
    for (cx, cy) in [(x0 + rad, y0 + rad), (x1 - rad, y0 + rad),
                     (x1 - rad, y1 - rad), (x0 + rad, y1 - rad)]:
        disc(cx, cy, rad, rgb, alpha)
    hline_a(y0, x0 + rad, x1 - rad, rgb[0], rgb[1], rgb[2], alpha)
    hline_a(y1, x0 + rad, x1 - rad, rgb[0], rgb[1], rgb[2], alpha)


def thick_line(pts, width, rgb, alpha=255):
    """Polyline drawn as discs along the path (round caps/joins)."""
    r = width / 2.0
    steps_per_seg = 24
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        for s in range(steps_per_seg + 1):
            t = s / steps_per_seg
            disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, rgb, alpha)


def speckle(cx, cy, rx, ry, count, colors, size=2, alpha=255):
    for _ in range(count):
        # random point inside ellipse (rejection-free via sqrt)
        th = rng.random() * 2 * math.pi
        rr = math.sqrt(rng.random())
        x = int(cx + math.cos(th) * rr * rx)
        y = int(cy + math.sin(th) * rr * ry)
        c = colors[rng.randrange(len(colors))]
        disc(x, y, size, c, alpha)


# ---------------------------------------------------------------- value noise
_NOISE_N = 128
_noise_grid = [[rng.random() for _ in range(_NOISE_N + 1)]
               for _ in range(_NOISE_N + 1)]


def vnoise(x, y):
    """Smooth value noise in 0..1 for non-negative coords (tileable-ish)."""
    xi = int(x) % _NOISE_N
    yi = int(y) % _NOISE_N
    xf = x - int(x)
    yf = y - int(y)
    sx = xf * xf * (3 - 2 * xf)
    sy = yf * yf * (3 - 2 * yf)
    g = _noise_grid
    a = g[yi][xi]
    b = g[yi][xi + 1]
    c = g[yi + 1][xi]
    d = g[yi + 1][xi + 1]
    return (a + (b - a) * sx) + ((c + (d - c) * sx) - (a + (b - a) * sx)) * sy


# ---------------------------------------------------------------- 5x7 font
FONT = {
    'A': ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    'B': ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    'C': ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    'D': ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    'E': ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    'F': ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    'G': ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    'H': ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    'I': ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    'J': ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    'K': ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    'L': ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    'M': ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    'N': ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    'O': ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    'P': ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    'Q': ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    'R': ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    'S': ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    'T': ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    'U': ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    'V': ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    'W': ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    'X': ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    'Y': ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    'Z': ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    '0': ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    '1': ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    '2': ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    '3': ("11111", "00010", "00100", "00010", "00001", "10001", "01110"),
    '4': ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    '5': ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    '6': ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    '7': ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    '8': ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    '9': ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    ' ': ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    ',': ("00000", "00000", "00000", "00000", "00100", "00100", "01000"),
    '.': ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    '-': ("00000", "00000", "00000", "01110", "00000", "00000", "00000"),
    "'": ("00100", "00100", "01000", "00000", "00000", "00000", "00000"),
    '!': ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    ':': ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
    '/': ("00001", "00010", "00010", "00100", "01000", "01000", "10000"),
}


def draw_text(cx, y, text, scale, rgb, alpha=255):
    """Centre `text` at x=cx, top at y. Returns text height in px."""
    gw = 5 * scale
    gh = 7 * scale
    gap = scale
    total = len(text) * (gw + gap) - gap
    x = cx - total // 2
    for ch in text:
        g = FONT.get(ch.upper(), FONT[' '])
        for row in range(7):
            bits = g[row]
            for col in range(5):
                if bits[col] == '1':
                    for dy in range(scale):
                        hline_a(y + row * scale + dy,
                                x + col * scale, x + col * scale + scale - 1,
                                rgb[0], rgb[1], rgb[2], alpha)
        x += gw + gap
    return gh


# ---------------------------------------------------------------- PNG encode
def write_png(path, data, w, h):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        row = data[y * stride:(y + 1) * stride]
        raw.append(1)  # Sub filter
        for i in range(stride):
            left = row[i - 3] if i >= 3 else 0
            raw.append((row[i] - left) & 0xFF)
    comp = zlib.compress(bytes(raw), 9)

    def chunk(typ, payload):
        c = struct.pack(">I", len(payload)) + typ + payload
        c += struct.pack(">I", zlib.crc32(typ + payload) & 0xFFFFFFFF)
        return c

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# ================================================================ SCENE
def paint_table():
    # warm wood base
    base = make_lut([(0.0, (122, 78, 40)), (1.0, (146, 98, 54))])
    for y in range(H):
        hline_lut(y, 0, W - 1, base, 0.0, 1.0)
    # planks: horizontal bands with seams + grain streaks
    plank_h = 171
    for p in range(0, H, plank_h):
        tone = rng.uniform(-8, 10)
        for y in range(p, min(H, p + plank_h)):
            # gentle vertical shading inside the plank
            f = vnoise(0.5, y * 0.02) * 0.5 + 0.5
            sh = int(tone * f)
            if sh:
                col = (255, 220, 170) if sh > 0 else (40, 18, 4)
                hline_a(y, 0, W - 1, col[0], col[1], col[2], abs(sh))
        # seam
        hline(p, 0, W - 1, 74, 44, 20)
        hline(p + 1, 0, W - 1, 96, 60, 30)
        # grain streaks: long wavy thin lines
        for _ in range(26):
            gy = p + rng.randrange(6, plank_h - 6)
            gx0 = rng.randrange(0, W - 300)
            glen = rng.randrange(180, 420)
            dark = rng.random() < 0.6
            col = (96, 58, 26) if dark else (168, 118, 70)
            a = rng.randrange(18, 46)
            pts = []
            for s in range(9):
                pts.append((gx0 + glen * s / 8,
                            gy + math.sin(s * 1.3 + p) * 3))
            thick_line(pts, 1.6, col, a)
    # a couple of knots
    for (kx, ky, kr) in [(150, 120, 26), (905, 905, 30)]:
        ellipse_solid(kx, ky, kr, kr * 0.7, (88, 52, 24), 90)
        ellipse_solid(kx, ky, kr * 0.55, kr * 0.38, (70, 40, 18), 90)
        ellipse_solid(kx, ky, kr * 0.25, kr * 0.16, (58, 32, 14), 110)


def paint_napkin():
    # folded linen napkin, bottom-left, slightly rotated quad
    # soft shadow under napkin first
    soft_disc(220, 900, 190, (40, 20, 8), 22)
    pts = [(52, 812), (330, 762), (392, 1006), (96, 1024)]
    poly(pts, (238, 230, 208))
    # woven texture: faint lines
    for i in range(12):
        t = i / 11.0
        x0 = int(52 + (330 - 52) * t)
        y0 = int(812 + (762 - 812) * t)
        x1 = int(96 + (392 - 96) * t)
        y1 = 1024
        thick_line([(x0, y0), (x1, y1)], 1.2, (200, 188, 164), 60)
    for j in range(9):
        t = j / 8.0
        x0 = int(52 + (96 - 52) * t)
        y0 = int(812 + (1024 - 812) * t)
        x1 = int(330 + (392 - 330) * t)
        y1 = int(762 + (1006 - 762) * t)
        thick_line([(x0, y0), (x1, y1)], 1.2, (200, 188, 164), 55)
    # folded edge highlight
    thick_line([(52, 812), (330, 762)], 3, (250, 242, 226), 200)


def paint_fork():
    # simple elegant fork, right side, vertical
    fx = 905
    metal = make_lut([(0.0, (168, 174, 182)), (0.5, (226, 230, 236)),
                      (1.0, (150, 156, 164))])
    for y in range(300, 700):
        hline_lut(y, fx - 9, fx + 9, metal, 0.0, 1.0)
    disc(fx, 700, 10, (200, 204, 210))
    # neck + head
    poly([(fx - 9, 300), (fx + 9, 300), (fx + 22, 246), (fx - 22, 246)],
         (196, 200, 206))
    # tines
    for dx in (-18, -6, 6, 18):
        rounded_rect(fx + dx - 4, 196, fx + dx + 4, 252, 3, (210, 214, 220))
    # highlight line
    hline_a(320, fx - 5, fx - 5, 255, 255, 255, 90)
    hline_a(321, fx - 5, fx - 5, 255, 255, 255, 90)
    # soft shadow
    soft_disc(fx + 14, 470, 150, (40, 20, 8), 22)


def paint_plate():
    cx, cy, R = 512, 500, 332
    # soft drop shadow (offset down-right)
    soft_disc(cx + 16, cy + 24, R + 6, (46, 24, 10), 70)
    # plate body: warm white, light from top-left
    plate = make_lut([(0.0, (252, 248, 240)), (0.55, (244, 238, 226)),
                      (1.0, (214, 204, 188))])
    ellipse(cx, cy, R, R, plate)
    # rim ring: thin cool line + inner well shading
    ellipse_solid(cx, cy, R - 14, R - 14, (238, 230, 214), 255)
    # rim ring: a clean thin groove drawn as two nested ellipses
    ellipse_solid(cx, cy, R - 16, R - 16, (196, 186, 166), 255)
    ellipse_solid(cx, cy, R - 20, R - 20, (240, 232, 216), 255)
    # inner well: gentle radial shade, brighter top-left
    well = make_lut([(0.0, (250, 246, 236)), (0.7, (240, 232, 216)),
                     (1.0, (222, 210, 190))])
    ellipse(cx, cy, R - 46, R - 46, well)
    # speckles on the glaze
    speckle(cx, cy, R - 60, R - 60, 260, [(226, 216, 196), (252, 250, 242)],
            size=1, alpha=90)


def paint_bacon():
    # two gently wavy crispy strips, top of the plate, side by side
    def strip(x0, y0, x1, y1, amp, waves, phase):
        pts = []
        n = 48
        for s in range(n + 1):
            t = s / n
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t + math.sin(t * waves * math.pi * 2 + phase) * amp
            pts.append((x, y))
        # meat base, slightly wider
        thick_line(pts, 52, (118, 42, 24), 255)
        thick_line(pts, 44, (146, 58, 32), 255)
        # fat ribbons running along the strip: two pale wavy lines
        for off in (-13, 9):
            fat = []
            for (x, y) in pts[::2]:
                fat.append((x, y + off))
            thick_line(fat, 8, (238, 182, 132), 240)
        # crispy dark edge on one side
        edge = []
        for (x, y) in pts[::3]:
            edge.append((x, y + 22))
        thick_line(edge, 4, (72, 24, 12), 190)
        # glisten dots
        speckle(int((x0 + x1) / 2), int((y0 + y1) / 2), 120, 22, 34,
                [(90, 32, 16), (210, 120, 64)], size=2, alpha=150)

    strip(560, 316, 800, 330, 7, 1.4, 0.3)
    strip(556, 386, 796, 398, 6, 1.6, 2.0)


def paint_toast():
    # two sourdough soldiers leaning on the plate's right side
    def soldier(x0, y0, x1, y1, wdt):
        # crust (slightly bigger, darker) then crumb
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        nx, ny = -dy / ln, dx / ln
        pts = [(x0 + nx * wdt / 2, y0 + ny * wdt / 2),
               (x1 + nx * wdt / 2, y1 + ny * wdt / 2),
               (x1 - nx * wdt / 2, y1 - ny * wdt / 2),
               (x0 - nx * wdt / 2, y0 - ny * wdt / 2)]
        poly(pts, (176, 116, 44))
        inner = [(x0 + nx * (wdt / 2 - 7), y0 + ny * (wdt / 2 - 7)),
                 (x1 + nx * (wdt / 2 - 7), y1 + ny * (wdt / 2 - 7)),
                 (x1 - nx * (wdt / 2 - 7), y1 - ny * (wdt / 2 - 7)),
                 (x0 - nx * (wdt / 2 - 7), y0 - ny * (wdt / 2 - 7))]
        poly(inner, (243, 221, 176))
        # golden toasted patches along the crumb
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        for (px, py, pr) in [(mx - 14, my - 52, 16), (mx + 10, my + 6, 20),
                             (mx - 6, my + 58, 14)]:
            ellipse_solid(int(px), int(py), pr, int(pr * 0.7),
                          (216, 164, 88), 120)
        speckle(int(mx), int(my), 46, 80, 60,
                [(214, 170, 100), (190, 140, 70), (250, 232, 196)],
                size=2, alpha=150)
        # melting butter pat near the top
        ellipse_solid(int(mx - 4), int(my - 66), 20, 11, (255, 240, 170), 235)
        ellipse_solid(int(mx - 4), int(my - 66), 12, 6, (255, 250, 210), 220)
        ellipse_solid(int(mx - 2), int(my - 40), 8, 16, (252, 230, 150), 90)

    soldier(648, 392, 742, 596, 74)
    soldier(706, 372, 800, 566, 70)


def paint_tomato():
    # two roasted tomato halves, bottom-left of the plate
    def half(cx, cy, r):
        # shadow on plate
        ellipse_solid(cx + 5, cy + 7, r, r * 0.9, (120, 90, 60), 60)
        tom = make_lut([(0.0, (226, 92, 58)), (0.6, (196, 52, 34)),
                        (1.0, (150, 32, 20))])
        ellipse(cx, cy, r, r * 0.92, tom)
        # juicy centre
        ellipse_solid(cx, cy, r * 0.55, r * 0.5, (238, 128, 88), 220)
        ellipse_solid(cx, cy, r * 0.34, r * 0.3, (244, 164, 120), 220)
        # seed pockets: pale flesh, tiny seeds
        for (sx, sy) in [(-r * 0.2, -r * 0.12), (r * 0.22, -r * 0.08),
                         (0, r * 0.2)]:
            ellipse_solid(int(cx + sx), int(cy + sy), 10, 6, (248, 196, 140), 200)
            disc(int(cx + sx - 2), int(cy + sy), 1, (214, 150, 90), 180)
            disc(int(cx + sx + 3), int(cy + sy + 1), 1, (214, 150, 90), 180)
        # charred skin flecks + gloss
        speckle(cx, cy, r * 0.9, r * 0.85, 26, [(110, 24, 12), (230, 120, 70)],
                size=2, alpha=170)
        ellipse_solid(int(cx - r * 0.3), int(cy - r * 0.35), 16, 8,
                      (255, 210, 170), 90)

    half(330, 640, 74)
    half(452, 668, 62)


def paint_avocado():
    # fan of avocado slices, bottom-right of the plate
    for i in range(5):
        cx = 556 + i * 36
        cy = 662 + (i % 2) * 8
        # shadow
        ellipse_solid(cx + 4, cy + 6, 30, 54, (90, 80, 40), 50)
        # dark skin edge on the left side of each slice
        ellipse_solid(cx - 6, cy, 30, 52, (74, 104, 44), 255)
        avo = make_lut([(0.0, (202, 218, 116)), (0.55, (156, 182, 88)),
                        (1.0, (110, 142, 60))])
        ellipse(cx + 2, cy, 26, 50, avo)
        ellipse_solid(cx + 4, cy, 9, 32, (228, 234, 152), 210)
    # lime wedge
    lx, ly = 742, 664
    ellipse_solid(lx + 3, ly + 4, 34, 20, (90, 90, 40), 60)
    lime = make_lut([(0.0, (214, 232, 120)), (1.0, (150, 190, 70))])
    ellipse(lx, ly, 32, 18, lime)
    for a in (-50, -10, 30):
        rad = math.radians(a)
        thick_line([(lx, ly),
                    (lx + math.cos(rad) * 28, ly + math.sin(rad) * 15)],
                   2, (240, 246, 180), 220)


def paint_egg():
    # hero: one sunny-side-up egg, centre-left of the plate
    cx, cy = 470, 470
    # soft shadow under the white
    soft_disc(cx + 10, cy + 14, 200, (90, 60, 30), 40)
    # egg white: organic blob, milky with a faint golden tinge near the yolk
    white = make_lut([(0.0, (255, 252, 244)), (0.55, (250, 244, 230)),
                      (0.85, (240, 228, 204)), (1.0, (228, 210, 180))])
    blob(cx, cy, 185, [(0.05, 3, 1.2), (0.045, 5, 0.5), (0.03, 8, 2.1)],
         white, squash=0.82)
    # lacy browned crisps at the white's edge
    for _ in range(14):
        th = rng.random() * 2 * math.pi
        rr = 185 * (0.86 + rng.random() * 0.12)
        x = cx + math.cos(th) * rr
        y = cy + math.sin(th) * rr * 0.82
        disc(x, y, rng.randrange(3, 8), (206, 164, 110), rng.randrange(90, 170))
    # a couple of little white drips
    disc(cx - 150, cy + 96, 16, (250, 244, 232))
    disc(cx + 168, cy - 60, 12, (250, 244, 232))
    # yolk: glossy dome
    yx, yy, yr = 470, 462, 80
    soft_disc(yx + 6, yy + 8, yr + 4, (120, 60, 10), 60)
    yolk = make_lut([(0.0, (255, 214, 92)), (0.45, (250, 176, 44)),
                     (0.8, (238, 138, 18)), (1.0, (214, 110, 8))])
    ellipse(yx, yy, yr, yr * 0.94, yolk)
    # yolk gloss: bright specular + soft sheen
    ellipse_solid(yx - 26, yy - 30, 26, 14, (255, 240, 180), 150)
    ellipse_solid(yx - 30, yy - 32, 12, 6, (255, 252, 220), 200)
    ellipse_solid(yx + 18, yy + 26, 30, 12, (255, 196, 90), 60)


def paint_garnish():
    # chili-oil drizzle: short glossy arcs hugging the yolk, never crossing it
    for (sx, sy, ex, ey, bend) in [(386, 428, 452, 392, -12),
                                    (512, 528, 566, 486, 12),
                                    (392, 540, 452, 566, 10)]:
        pts = []
        for s in range(20):
            t = s / 19.0
            pts.append((sx + (ex - sx) * t,
                        sy + (ey - sy) * t + math.sin(t * math.pi) * bend))
        thick_line(pts, 3, (198, 64, 20), 190)
        thick_line(pts, 1.4, (236, 116, 44), 150)
    # tiny oil droplets on the white
    for _ in range(8):
        th = rng.random() * 2 * math.pi
        rr = 100 + rng.random() * 70
        disc(470 + math.cos(th) * rr, 470 + math.sin(th) * rr * 0.8,
             rng.randrange(2, 4), (220, 90, 30), 170)
    # chives + parsley
    for _ in range(46):
        x = rng.randrange(300, 660)
        y = rng.randrange(330, 650)
        if math.hypot(x - 470, (y - 470) / 0.82) > 185:
            continue
        ln = rng.randrange(6, 12)
        ang = rng.random() * math.pi
        col = (46, 110, 44) if rng.random() < 0.6 else (86, 150, 60)
        thick_line([(x, y),
                    (x + math.cos(ang) * ln, y + math.sin(ang) * ln)],
                   2.4, col, 235)
    for _ in range(10):
        x = rng.randrange(320, 640)
        y = rng.randrange(340, 640)
        if math.hypot(x - 470, (y - 470) / 0.82) > 180:
            continue
        disc(x, y, rng.randrange(4, 7), (34, 96, 40), 220)
        disc(x + 3, y - 2, 2, (60, 130, 58), 200)
    # flaky salt + cracked pepper over the whole plate
    speckle(512, 500, 280, 280, 42, [(255, 255, 250)], size=2, alpha=170)
    speckle(512, 500, 280, 280, 34, [(30, 20, 14)], size=2, alpha=160)
    # steam wisps above the egg: tapering, faint, S-curved
    for (sx, base_y, amp, ph) in [(420, 330, 24, 0.0), (470, 308, 28, 1.4),
                                  (520, 330, 22, 2.6)]:
        for s in range(26):
            t = s / 25.0
            x = sx + math.sin(t * 6.0 + ph) * amp * t
            y = base_y - t * 115
            r = 6.0 * (1.0 - t * 0.55)
            disc(x, y, r, (255, 255, 255), 24)
            disc(x, y, r * 0.45, (255, 255, 255), 30)


def paint_card():
    # little kraft menu card on the table, bottom-right
    x0, y0, x1, y1 = 636, 862, 984, 992
    # soft shadow
    poly([(x0 + 8, y0 + 10), (x1 + 8, y0 + 10), (x1 + 8, y1 + 10),
          (x0 + 8, y1 + 10)], (52, 30, 14), 70)
    rounded_rect(x0, y0, x1, y1, 10, (216, 186, 138))
    rounded_rect(x0 + 5, y0 + 5, x1 - 5, y1 - 5, 8, (224, 196, 150))
    # ruled border
    for (bx0, by0, bx1, by1) in [(x0 + 12, y0 + 12, x1 - 12, y0 + 12),
                                 (x0 + 12, y1 - 12, x1 - 12, y1 - 12)]:
        hline_a(by0, bx0, bx1, 120, 90, 50, 160)
    ink = (74, 52, 28)
    draw_text((x0 + x1) // 2, y0 + 20, "ONE EGG,", 3, ink)
    draw_text((x0 + x1) // 2, y0 + 52, "ONE LEGENDARY", 3, ink)
    draw_text((x0 + x1) // 2, y0 + 84, "BREAKFAST", 3, ink)


def paint_vignette():
    # soft dark corners, warm light kept in the middle
    for (cx, cy) in [(-60, -60), (W + 60, -60), (-60, H + 60), (W + 60, H + 60)]:
        soft_disc(cx, cy, 560, (30, 14, 4), 34)


def main():
    paint_table()
    paint_napkin()
    paint_fork()
    paint_plate()
    paint_bacon()
    paint_toast()
    paint_tomato()
    paint_avocado()
    paint_egg()
    paint_garnish()
    paint_card()
    paint_vignette()
    os.makedirs("/output", exist_ok=True)
    size = write_png(OUT, buf, W, H)
    print(f"wrote {OUT} {size} bytes")
    assert size <= 1048576, "over the 1 MiB gate"


if __name__ == "__main__":
    main()
