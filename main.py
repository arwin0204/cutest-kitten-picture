#!/usr/bin/env python3
"""Cutest Kitten Picture Showdown — make.fun program/v1 entry.

One picture of a kitten, drawn entirely in code, written to
/output/entry.png (or $OUTPUT_PATH when set, for local testing).

The picture: a tiny ginger kitten peeking out of a big pastel-blue
polka-dot teacup, front paws draped over the rim, big amber eyes looking
straight at the viewer, heart-shaped puffs of steam above its head, a
small yellow butterfly hovering nearby, a ball of pink yarn and a daisy
on the saucer. Warm cream background, soft glow, no text in the image.

Why this implementation looks the way it does:
- Pure Python standard library ONLY. The grading sandbox runs Python
  with "sys.path otherwise the standard library's alone, no
  site-packages", so Pillow / numpy / anything third-party is NOT
  available there.
- The scene is rasterised by hand (scanline ellipse / polygon fills)
  at 2x supersampling, then averaged down for anti-aliasing.
- The PNG is encoded by hand with zlib + struct and carries no
  timestamp chunk, so the output is byte-for-byte deterministic:
  same input -> same file, every run.
- Fixed RNG seed; no clock, no network, no file reads besides this
  file. Output: 1024x1024 PNG, far under the 1 MiB gate cap.
"""

import math
import os
import random
import struct
import zlib

SIZE = 1024          # output is SIZE x SIZE
OVER = 2             # supersampling factor
SEED = 20261203

# ---------------------------------------------------------------- palette
PAL = {
    "cream_top": (255, 239, 214),
    "cream_bot": (255, 214, 163),
    "glow": (255, 253, 246),
    "ginger": (246, 165, 92),
    "ginger_dark": (224, 138, 66),
    "ginger_light": (252, 196, 130),
    "fur_cream": (255, 241, 220),
    "cup": (159, 211, 232),
    "cup_dark": (127, 184, 210),
    "cup_in": (110, 168, 196),
    "white": (255, 255, 255),
    "pink": (240, 140, 163),
    "pink_soft": (255, 217, 226),
    "brown": (122, 74, 33),
    "brown_soft": (138, 90, 59),
    "amber": (233, 161, 59),
    "amber_dark": (198, 128, 32),
    "ink": (30, 20, 16),
    "yarn": (242, 160, 181),
    "yarn_dark": (222, 128, 154),
    "butter": (255, 213, 74),
    "orange": (255, 190, 90),
    "leaf": (90, 140, 80),
    "shadow": (190, 130, 80),
}


# ---------------------------------------------------------------- raster
class Img:
    """Supersampled RGB buffer with span-based fills and alpha blending."""

    def __init__(self, size, over):
        self.size = size
        self.over = over
        self.big = size * over
        self.pix = bytearray(self.big * self.big * 3)

    # -- low level ------------------------------------------------------
    def span(self, row, x0, x1, colour, alpha=1.0):
        """Fill supersampled row `row`, columns [x0, x1), colour+alpha."""
        big = self.big
        if row < 0 or row >= big or x1 <= x0:
            return
        x0 = max(0, x0)
        x1 = min(big, x1)
        if x1 <= x0:
            return
        base = (row * big + x0) * 3
        n = x1 - x0
        r, g, b = colour
        if alpha >= 0.999:
            self.pix[base:base + n * 3] = bytes((r, g, b)) * n
        else:
            inv = 1.0 - alpha
            buf = self.pix
            for i in range(n):
                o = base + i * 3
                buf[o] = int(r * alpha + buf[o] * inv + 0.5)
                buf[o + 1] = int(g * alpha + buf[o + 1] * inv + 0.5)
                buf[o + 2] = int(b * alpha + buf[o + 2] * inv + 0.5)

    # -- shapes (coordinates in logical 1024 space) ----------------------
    def blob(self, cx, cy, rx, ry, colour, alpha=1.0):
        """Filled axis-aligned ellipse."""
        ov = self.over
        cx, cy, rx, ry = cx * ov, cy * ov, rx * ov, ry * ov
        y0 = max(0, int(cy - ry))
        y1 = min(self.big - 1, int(cy + ry) + 1)
        for y in range(y0, y1 + 1):
            dy = (y + 0.5 - cy) / ry
            if abs(dy) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - dy * dy)
            self.span(y, int(cx - dx), int(cx + dx) + 1, colour, alpha)

    def disc(self, cx, cy, r, colour, alpha=1.0):
        self.blob(cx, cy, r, r, colour, alpha)

    def gon(self, pts, colour, alpha=1.0):
        """Scanline fill of a polygon; pts in logical coords."""
        ov = self.over
        pts = [(x * ov, y * ov) for x, y in pts]
        if len(pts) < 3:
            return
        y0 = max(0, int(min(p[1] for p in pts)))
        y1 = min(self.big - 1, int(max(p[1] for p in pts)) + 1)
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    t = (yc - y1p) / (y2p - y1p)
                    xs.append(x1 + t * (x2 - x1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, int(xs[i]), int(xs[i + 1]) + 1, colour, alpha)

    def rot_blob(self, cx, cy, rx, ry, deg, colour, alpha=1.0, steps=40):
        """A rotated ellipse, filled as a polygon."""
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(steps):
            t = 2.0 * math.pi * i / steps
            x = rx * math.cos(t)
            y = ry * math.sin(t)
            pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
        self.gon(pts, colour, alpha)

    def stroke(self, x0, y0, x1, y1, width, colour, alpha=1.0):
        """Thick line as a chain of overlapping discs."""
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist / max(1.0, width * 0.4)) + 1)
        for i in range(steps + 1):
            t = i / steps
            self.disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                      width / 2.0, colour, alpha)

    def quad(self, p0, p1, p2, width, colour, alpha=1.0, steps=24):
        """Quadratic bezier stroke."""
        prev = p0
        for i in range(1, steps + 1):
            t = i / steps
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            self.stroke(prev[0], prev[1], x, y, width, colour, alpha)
            prev = (x, y)

    @staticmethod
    def spline(pts, closed=False, samples=16):
        """Smooth a point list into dense points (Catmull-Rom)."""
        src = list(pts)
        if closed:
            src = [src[-1]] + src + [src[0], src[1]]
        else:
            src = [src[0]] + src + [src[-1]]
        out = []
        for i in range(len(src) - 3):
            p0, p1, p2, p3 = src[i], src[i + 1], src[i + 2], src[i + 3]
            for j in range(samples):
                t = j / samples
                t2, t3 = t * t, t * t * t
                x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                           + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                           + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
                y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                           + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                           + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
                out.append((x, y))
        out.append(src[-2])
        return out

    def halo(self, cx, cy, rx, ry, colour, alpha=0.10):
        """Soft radial glow over the plain gradient background.

        Drawn row by row with the blend precomputed against the known
        background gradient colour, so each span is an opaque C-speed
        fill instead of a per-pixel alpha loop (the naive version cost
        ~40 s of the 60 s wall budget).
        """
        ov = self.over
        top, bot = PAL["cream_top"], PAL["cream_bot"]
        cx, cy, rx, ry = cx * ov, cy * ov, rx * ov, ry * ov
        y0 = max(0, int(cy - ry))
        y1 = min(self.big - 1, int(cy + ry) + 1)
        for y in range(y0, y1 + 1):
            dy = (y + 0.5 - cy) / ry
            if abs(dy) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - dy * dy)
            # background gradient colour of this supersampled row
            t = (y / ov) / (self.size - 1)
            br = int(top[0] + (bot[0] - top[0]) * t)
            bg = int(top[1] + (bot[1] - top[1]) * t)
            bb = int(top[2] + (bot[2] - top[2]) * t)
            a = alpha * (1.0 - dy * dy)
            r = int(colour[0] * a + br * (1.0 - a) + 0.5)
            g = int(colour[1] * a + bg * (1.0 - a) + 0.5)
            b = int(colour[2] * a + bb * (1.0 - a) + 0.5)
            self.span(y, int(cx - dx), int(cx + dx) + 1, (r, g, b))

    def heart(self, cx, cy, s, colour, alpha=1.0):
        """Small heart centred at (cx, cy), size s."""
        self.disc(cx - s * 0.32, cy - s * 0.18, s * 0.36, colour, alpha)
        self.disc(cx + s * 0.32, cy - s * 0.18, s * 0.36, colour, alpha)
        self.gon([(cx - s * 0.62, cy - s * 0.05),
                  (cx + s * 0.62, cy - s * 0.05),
                  (cx, cy + s * 0.75)], colour, alpha)

    # -- output ----------------------------------------------------------
    def flatten(self):
        """Average each OVER x OVER block into one pixel -> bytes."""
        ov = self.over
        size = self.size
        out = bytearray(size * size * 3)
        buf = self.pix
        big = self.big
        for y in range(size):
            for x in range(size):
                r = g = b = 0
                for dy in range(ov):
                    base = ((y * ov + dy) * big + x * ov) * 3
                    for dx in range(ov):
                        o = base + dx * 3
                        r += buf[o]
                        g += buf[o + 1]
                        b += buf[o + 2]
                n = ov * ov
                o = (y * size + x) * 3
                out[o] = r // n
                out[o + 1] = g // n
                out[o + 2] = b // n
        return bytes(out)


def write_png(rgb, w, h):
    """Minimal deterministic PNG encoder (filter-0 rows, zlib level 9)."""
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    idat = zlib.compress(bytes(raw), 9)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", idat) + chunk(b"IEND", b""))


# ---------------------------------------------------------------- scene
def paint_background(img):
    """Warm vertical gradient + soft glow + ground shadow."""
    top, bot = PAL["cream_top"], PAL["cream_bot"]
    for y in range(SIZE):
        t = y / (SIZE - 1)
        r = int(top[0] + (bot[0] - top[0]) * t)
        g = int(top[1] + (bot[1] - top[1]) * t)
        b = int(top[2] + (bot[2] - top[2]) * t)
        img.span(y * OVER, 0, SIZE * OVER, (r, g, b))
        img.span(y * OVER + 1, 0, SIZE * OVER, (r, g, b))
    img.halo(512, 480, 470, 430, PAL["glow"], alpha=0.10)
    img.halo(512, 480, 300, 280, PAL["glow"], alpha=0.10)
    img.blob(512, 905, 330, 42, PAL["shadow"], alpha=0.20)
    img.blob(512, 900, 280, 32, PAL["shadow"], alpha=0.14)


def paint_props(img):
    """Yarn ball (left) and little daisy (right), clear of the saucer."""
    # yarn ball
    img.disc(182, 892, 42, PAL["yarn"])
    for k, yy in enumerate((872, 892, 912)):
        img.quad((142, yy - 6), (182, yy - 26 + k * 8), (222, yy - 6),
                 4, PAL["yarn_dark"], alpha=0.55)
    img.quad((222, 876), (280, 846), (330, 880), 4, PAL["yarn_dark"], alpha=0.6)
    img.quad((330, 880), (380, 906), (420, 890), 4, PAL["yarn_dark"], alpha=0.6)
    # daisy
    img.stroke(852, 892, 852, 926, 5, PAL["leaf"], alpha=0.9)
    for a in range(5):
        ang = math.radians(a * 72 - 90)
        img.disc(852 + 20 * math.cos(ang), 880 + 20 * math.sin(ang),
                 12, PAL["white"])
    img.disc(852, 880, 10, PAL["butter"])


def paint_cup(img):
    """Saucer, handle, body with polka dots, rim and inside."""
    # saucer
    img.blob(512, 872, 312, 54, PAL["white"])
    img.blob(512, 868, 312, 54, (214, 236, 242), alpha=0.55)
    img.blob(512, 866, 268, 44, PAL["white"])
    # handle (attached to the body, drawn behind it)
    outer, inner = [], []
    for i in range(25):
        t = math.radians(-68 + 136 * i / 24.0)
        outer.append((735 + 110 * math.cos(t), 745 + 110 * math.sin(t)))
        inner.append((735 + 68 * math.cos(t), 745 + 68 * math.sin(t)))
    img.gon(outer + inner[::-1], PAL["cup"])
    # body (smooth spline silhouette)
    body = Img.spline([
        (250, 648), (262, 730), (300, 812), (360, 852),
        (512, 862), (664, 852), (724, 812), (762, 730), (774, 648),
    ])
    img.gon(body, PAL["cup"])
    # decorative band + polka dots
    img.gon([(272, 692), (752, 692), (736, 730), (288, 730)],
            PAL["white"], alpha=0.35)
    for (dx, dy) in ((330, 768), (430, 800), (540, 762), (640, 800),
                     (700, 758), (372, 826), (600, 828), (480, 838)):
        img.disc(dx, dy, 13, PAL["white"], alpha=0.85)
    # bottom shading
    img.blob(512, 845, 200, 26, PAL["cup_dark"], alpha=0.35)
    # rim + inside
    img.blob(512, 648, 264, 58, PAL["cup_dark"])
    img.blob(512, 646, 246, 50, PAL["cup_in"])
    img.blob(512, 646, 246, 50, PAL["white"], alpha=0.12)


def paint_kitten(img, rng):
    """Ears, head, muzzle, big amber eyes, whiskers, chest, paws."""
    # --- ears: short, wide triangles hugging the head ------------------
    for sgn in (-1, 1):
        ex = 512 + sgn * 108
        img.gon([(ex - 66, 458), (ex + sgn * 2, 350), (ex + 64, 450)],
                PAL["ginger"])
        img.gon([(ex - 38, 438), (ex + sgn * 2, 384), (ex + 36, 432)],
                PAL["pink_soft"])
    # ear fur strokes
    for _ in range(30):
        sgn = rng.choice((-1, 1))
        ex = 512 + sgn * 108
        a = rng.uniform(-0.5, 0.5)
        img.stroke(ex + sgn * 20 + a * 30, 408, ex + sgn * 20 + a * 44, 436,
                   3, PAL["ginger_dark"], alpha=0.45)
    # --- head ----------------------------------------------------------
    img.disc(512, 512, 152, PAL["ginger"])
    # fur edge strokes around the head
    for _ in range(260):
        ang = rng.uniform(0, 2 * math.pi)
        r0 = 146
        x0 = 512 + r0 * math.cos(ang)
        y0 = 512 + r0 * math.sin(ang)
        ln = rng.uniform(7, 15)
        col = PAL["ginger_dark"] if rng.random() < 0.6 else PAL["ginger_light"]
        img.stroke(x0, y0, x0 + ln * math.cos(ang), y0 + ln * math.sin(ang),
                   3, col, alpha=0.5)
    # cheek fluff
    img.blob(392, 596, 52, 34, PAL["ginger_light"], alpha=0.8)
    img.blob(632, 596, 52, 34, PAL["ginger_light"], alpha=0.8)
    # --- muzzle, nose, mouth ------------------------------------------
    img.blob(512, 604, 74, 48, PAL["fur_cream"])
    img.gon([(497, 578), (527, 578), (512, 597)], PAL["pink"])
    img.disc(508, 584, 4, PAL["white"], alpha=0.7)
    img.quad((512, 597), (500, 612), (488, 614), 4, PAL["brown_soft"])
    img.quad((512, 597), (524, 612), (536, 614), 4, PAL["brown_soft"])
    # blush
    img.blob(428, 592, 26, 15, PAL["pink"], alpha=0.35)
    img.blob(596, 592, 26, 15, PAL["pink"], alpha=0.35)
    # --- eyes: big, amber, looking up at the viewer --------------------
    for sgn in (-1, 1):
        ex = 512 + sgn * 62
        ey = 508
        img.disc(ex, ey, 38, (255, 250, 238))          # eye white
        img.disc(ex, ey, 33, PAL["amber"])              # iris
        img.disc(ex, ey, 33, PAL["amber_dark"], alpha=0.18)
        img.disc(ex, ey, 15, PAL["ink"])                # pupil
        img.disc(ex - 11, ey - 12, 9, PAL["white"])     # main highlight
        img.disc(ex + 9, ey + 10, 4, PAL["white"], alpha=0.85)
        # upper lash line
        pts = []
        for i in range(13):
            t = math.pi * (1.05 + 0.9 * i / 12.0)
            pts.append((ex + 36 * math.cos(t), ey - 6 + 34 * math.sin(t)))
        for a, b in zip(pts, pts[1:]):
            img.stroke(a[0], a[1], b[0], b[1], 5, PAL["brown"], alpha=0.9)
    # --- whiskers -------------------------------------------------------
    for sgn in (-1, 1):
        for k, (dy, spread) in enumerate(((-14, 104), (2, 114), (18, 102))):
            img.stroke(512 + sgn * 62, 592 + dy,
                       512 + sgn * (62 + spread), 592 + dy + (k - 1) * 16,
                       3, PAL["brown_soft"], alpha=0.6)
    # --- chest tuft peeking above the rim -------------------------------
    img.blob(512, 668, 78, 42, PAL["fur_cream"])
    for _ in range(40):
        ang = rng.uniform(math.pi, 2 * math.pi)
        x0 = 512 + 70 * math.cos(ang)
        y0 = 668 + 36 * math.sin(ang)
        img.stroke(x0, y0, x0 + 8 * math.cos(ang), y0 + 8 * math.sin(ang),
                   3, PAL["ginger_light"], alpha=0.6)
    # --- paws draped over the rim ----------------------------------------
    for sgn in (-1, 1):
        px = 512 + sgn * 118
        img.blob(px, 668, 58, 32, PAL["ginger"])
        img.blob(px, 668, 58, 32, PAL["ginger_dark"], alpha=0.12)
        for off in (-24, 0, 24):
            img.blob(px + off, 652, 9, 12, PAL["pink"], alpha=0.9)
        for _ in range(14):
            a = rng.uniform(0, 2 * math.pi)
            img.stroke(px + 40 * math.cos(a), 668 + 22 * math.sin(a),
                       px + 48 * math.cos(a), 668 + 28 * math.sin(a),
                       3, PAL["ginger_dark"], alpha=0.4)


def paint_air(img):
    """Heart-shaped steam + hovering butterfly."""
    img.heart(452, 296, 30, PAL["pink_soft"], alpha=0.9)
    img.heart(452, 296, 30, PAL["white"], alpha=0.25)
    img.heart(566, 246, 21, PAL["pink_soft"], alpha=0.8)
    img.heart(516, 196, 16, PAL["pink_soft"], alpha=0.8)
    # butterfly
    bx, by = 782, 306
    img.rot_blob(bx - 24, by - 14, 26, 15, -32, PAL["butter"])
    img.rot_blob(bx - 20, by + 14, 17, 11, -52, PAL["orange"])
    img.rot_blob(bx + 24, by - 14, 26, 15, 32, PAL["butter"])
    img.rot_blob(bx + 20, by + 14, 17, 11, 52, PAL["orange"])
    img.blob(bx, by, 5, 15, PAL["brown"])
    img.quad((bx - 3, by - 12), (bx - 12, by - 26), (bx - 18, by - 30),
             3, PAL["brown"], alpha=0.85)
    img.quad((bx + 3, by - 12), (bx + 12, by - 26), (bx + 18, by - 30),
             3, PAL["brown"], alpha=0.85)


def draw_scene(img, rng):
    paint_background(img)
    paint_props(img)
    paint_cup(img)
    paint_kitten(img, rng)
    paint_air(img)


def main():
    out = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    parent = os.path.dirname(out)
    if parent:
        os.makedirs(parent, exist_ok=True)
    rng = random.Random(SEED)
    img = Img(SIZE, OVER)
    draw_scene(img, rng)
    rgb = img.flatten()
    png = write_png(rgb, SIZE, SIZE)
    with open(out, "wb") as f:
        f.write(png)
    print("wrote %s (%d bytes, %dx%d)" % (out, len(png), SIZE, SIZE))


if __name__ == "__main__":
    main()
