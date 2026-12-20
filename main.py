#!/usr/bin/env python3
"""Wordless picture: Santa's reindeer caught napping, harness half on,
sleigh waiting behind.

Pure Python standard library only (no third-party imaging library):
a small scanline rasterizer draws the scene into a 2048x2048 RGB
framebuffer, box-downsamples it to 1024x1024, and encodes the PNG
by hand (IHDR / IDAT / IEND with zlib + crc32).
"""
import math
import os
import random
import struct
import zlib

SS = 2                      # supersample factor
IMG = 1024                  # final image size
W = IMG * SS                # framebuffer size
fb = bytearray(W * W * 3)   # RGB framebuffer

# ------------------------------------------------------------ span fill
_tables = {}


def _blend_tables(color, alpha):
    """Per-channel 256-byte lookup tables for alpha blending `color`."""
    key = (color, alpha)
    tab = _tables.get(key)
    if tab is None:
        ia = 255 - alpha
        tab = tuple(
            bytes((color[i] * alpha + v * ia + 127) // 255 for v in range(256))
            for i in range(3)
        )
        _tables[key] = tab
    return tab


def span(y, x0, x1, color):
    """Fill framebuffer row y, columns [x0, x1), with an RGB(A) color."""
    if y < 0 or y >= W:
        return
    if x0 < 0:
        x0 = 0
    if x1 > W:
        x1 = W
    if x1 <= x0:
        return
    s = (y * W + x0) * 3
    e = s + (x1 - x0) * 3
    alpha = color[3] if len(color) > 3 else 255
    if alpha >= 255:
        fb[s:e] = bytes(color[:3]) * (x1 - x0)
    elif alpha > 0:
        seg = bytes(fb[s:e])
        tr, tg, tb = _blend_tables(color[:3], alpha)
        fb[s:e:3] = seg[0::3].translate(tr)
        fb[s + 1:e:3] = seg[1::3].translate(tg)
        fb[s + 2:e:3] = seg[2::3].translate(tb)


def _row_interval(y, cx, cy, rx, ry):
    """x-interval of an axis-aligned ellipse on framebuffer row y."""
    dy = (y + 0.5 - cy) / ry
    if dy <= -1.0 or dy >= 1.0:
        return None
    dx = rx * math.sqrt(1.0 - dy * dy)
    return int(math.ceil(cx - dx)), int(math.floor(cx + dx)) + 1


# ------------------------------------------------------------ primitives
# All public helpers take coordinates in the 1024x1024 scene space and
# scale internally by SS.

def ell(x0, y0, x1, y1, fill, outline=None, width=1):
    cx, cy = (x0 + x1) * SS / 2.0, (y0 + y1) * SS / 2.0
    rx, ry = (x1 - x0) * SS / 2.0, (y1 - y0) * SS / 2.0
    if outline is not None and fill is None:
        _ell_ring(cx, cy, rx, ry, width * SS, outline)
        return
    if outline is not None:
        _ell_fill(cx, cy, rx, ry, outline)
        w = width * SS
        _ell_fill(cx, cy, max(rx - w, 0.5), max(ry - w, 0.5), fill)
    elif fill is not None:
        _ell_fill(cx, cy, rx, ry, fill)


def _ell_fill(cx, cy, rx, ry, color):
    y0 = max(0, int(math.floor(cy - ry)))
    y1 = min(W - 1, int(math.ceil(cy + ry)))
    for y in range(y0, y1 + 1):
        iv = _row_interval(y, cx, cy, rx, ry)
        if iv:
            span(y, iv[0], iv[1], color)


def _ell_ring(cx, cy, rx, ry, w, color):
    y0 = max(0, int(math.floor(cy - ry)))
    y1 = min(W - 1, int(math.ceil(cy + ry)))
    for y in range(y0, y1 + 1):
        outer = _row_interval(y, cx, cy, rx, ry)
        if not outer:
            continue
        inner = _row_interval(y, cx, cy, max(rx - w, 0.5), max(ry - w, 0.5))
        if inner and inner[0] > outer[0]:
            span(y, outer[0], inner[0], color)
            span(y, inner[1], outer[1], color)
        else:
            span(y, outer[0], outer[1], color)


def circle(cx, cy, r, fill, outline=None, width=1):
    ell(cx - r, cy - r, cx + r, cy + r, fill, outline, width)


def rot_ell(cx, cy, w, h, angle, fill, outline=None, width=3):
    """Ellipse of size w x h rotated by `angle` degrees.

    Positive angle rotates counter-clockwise as seen on screen
    (matching the original composition's convention).
    """
    a, b = w * SS / 2.0, h * SS / 2.0
    cx, cy = cx * SS, cy * SS
    th = math.radians(-angle)          # screen y grows downward
    ct, st = math.cos(th), math.sin(th)
    if outline is not None and fill is None:
        _rot_ell_ring(cx, cy, a, b, ct, st, width * SS, outline)
        return
    if outline is not None:
        _rot_ell_fill(cx, cy, a, b, ct, st, outline)
        wd = width * SS
        _rot_ell_fill(cx, cy, max(a - wd, 0.5), max(b - wd, 0.5), ct, st, fill)
    elif fill is not None:
        _rot_ell_fill(cx, cy, a, b, ct, st, fill)


def _rot_interval(y, cx, cy, a, b, ct, st):
    """x-interval where row y crosses a rotated ellipse.

    Solves ((dx*ct + dy*st)/a)^2 + ((-dx*st + dy*ct)/b)^2 <= 1
    as a quadratic in dx = x - cx.
    """
    dy = y + 0.5 - cy
    ia2, ib2 = 1.0 / (a * a), 1.0 / (b * b)
    qa = ct * ct * ia2 + st * st * ib2
    qb = 2.0 * dy * ct * st * (ia2 - ib2)
    qc = dy * dy * (st * st * ia2 + ct * ct * ib2) - 1.0
    disc = qb * qb - 4.0 * qa * qc
    if disc < 0.0:
        return None
    root = math.sqrt(disc)
    x_lo = cx + (-qb - root) / (2.0 * qa)
    x_hi = cx + (-qb + root) / (2.0 * qa)
    return int(math.ceil(x_lo)), int(math.floor(x_hi)) + 1


def _rot_ell_fill(cx, cy, a, b, ct, st, color):
    ext = math.sqrt(a * a * st * st + b * b * ct * ct)
    y0 = max(0, int(math.floor(cy - ext)))
    y1 = min(W - 1, int(math.ceil(cy + ext)))
    for y in range(y0, y1 + 1):
        iv = _rot_interval(y, cx, cy, a, b, ct, st)
        if iv:
            span(y, iv[0], iv[1], color)


def _rot_ell_ring(cx, cy, a, b, ct, st, w, color):
    ext = math.sqrt(a * a * st * st + b * b * ct * ct)
    y0 = max(0, int(math.floor(cy - ext)))
    y1 = min(W - 1, int(math.ceil(cy + ext)))
    for y in range(y0, y1 + 1):
        outer = _rot_interval(y, cx, cy, a, b, ct, st)
        if not outer:
            continue
        inner = _rot_interval(y, cx, cy, max(a - w, 0.5), max(b - w, 0.5), ct, st)
        if inner and inner[0] > outer[0]:
            span(y, outer[0], inner[0], color)
            span(y, inner[1], outer[1], color)
        else:
            span(y, outer[0], outer[1], color)


def poly(pts, fill, outline=None, width=1):
    p = [(x * SS, y * SS) for x, y in pts]
    if fill is not None:
        _poly_fill(p, fill)
    if outline is not None:
        line(pts + [pts[0]], outline, width)


def _poly_fill(p, color):
    ys = [pt[1] for pt in p]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(W - 1, int(math.ceil(max(ys))))
    n = len(p)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1e = p[i]
            x2, y2e = p[(i + 1) % n]
            if (y1e <= yc < y2e) or (y2e <= yc < y1e):
                xs.append(x1 + (yc - y1e) * (x2 - x1) / (y2e - y1e))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(y, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])) + 1, color)


def _stamp(cx, cy, r, color):
    """Filled disc in framebuffer coordinates (round line caps/joins)."""
    y0 = max(0, int(math.floor(cy - r)))
    y1 = min(W - 1, int(math.ceil(cy + r)))
    r2 = r * r
    for y in range(y0, y1 + 1):
        dy = y + 0.5 - cy
        d2 = r2 - dy * dy
        if d2 < 0.0:
            continue
        dx = math.sqrt(d2)
        span(y, int(math.ceil(cx - dx)), int(math.floor(cx + dx)) + 1, color)


def line(pts, fill, width=6, cap=True):
    """Thick polyline with round caps and joins, by disc stamping."""
    r = width * SS / 2.0
    step = max(1.5, r * 0.4)
    p = [(x * SS, y * SS) for x, y in pts]
    for i in range(len(p) - 1):
        x1, y1 = p[i]
        x2, y2 = p[i + 1]
        dist = math.hypot(x2 - x1, y2 - y1)
        n = max(1, int(dist / step))
        for j in range(n + 1):
            t = j / n
            _stamp(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, fill)
    if len(p) == 1:
        _stamp(p[0][0], p[0][1], r, fill)


def arc(x0, y0, x1, y1, a0, a1, fill, width=6):
    """Elliptical arc stroke; angles in degrees clockwise from 3 o'clock."""
    cx, cy = (x0 + x1) * SS / 2.0, (y0 + y1) * SS / 2.0
    rx, ry = (x1 - x0) * SS / 2.0, (y1 - y0) * SS / 2.0
    r = width * SS / 2.0
    sweep = a1 - a0
    steps = max(8, int(abs(sweep) / 180.0 * math.pi * max(rx, ry) / max(1.5, r * 0.4)))
    for i in range(steps + 1):
        th = math.radians(a0 + sweep * i / steps)
        _stamp(cx + rx * math.cos(th), cy + ry * math.sin(th), r, fill)


def rrect(x0, y0, x1, y1, r, fill, outline=None, width=1):
    if outline is not None and fill is None:
        rrect_ring(x0, y0, x1, y1, r, width, outline)
        return
    if outline is not None:
        _rrect_fill(x0, y0, x1, y1, r, outline)
        w = width
        _rrect_fill(x0 + w, y0 + w, x1 - w, y1 - w, max(r - w, 0), fill)
    elif fill is not None:
        _rrect_fill(x0, y0, x1, y1, r, fill)


def _rrect_row_span(y, x0, x1, y0, y1, r):
    """x-interval (scene coords) of a rounded rect on scene row y."""
    if y < y0 + r:
        dy = y0 + r - y
    elif y > y1 - r:
        dy = y - (y1 - r)
    else:
        return x0, x1
    if dy >= r:
        return None
    dx = r - math.sqrt(max(r * r - dy * dy, 0.0))
    return x0 + dx, x1 - dx


def _rrect_fill(x0, y0, x1, y1, r, color):
    r = min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0)
    fy0 = max(0, int(math.floor(y0 * SS)))
    fy1 = min(W - 1, int(math.ceil(y1 * SS)))
    for fy in range(fy0, fy1 + 1):
        iv = _rrect_row_span((fy + 0.5) / SS, x0, x1, y0, y1, r)
        if iv:
            span(fy, int(math.ceil(iv[0] * SS)), int(math.floor(iv[1] * SS)) + 1, color)


def curve(p0, p1, p2, n=40):
    pts = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def star(cx, cy, r, fill):
    pts = []
    for i in range(8):
        ang = math.pi / 4 * i - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.32
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    poly(pts, fill)


def crescent(cx, cy, r, fill, bg=None):
    """Crescent moon: outer disc minus an offset inner disc, per row,
    so the sky gradient shows through the bite (no bg-colour disc)."""
    ocx, ocy, orr = cx * SS, cy * SS, r * SS
    icx, icy, irr = (cx + r * 0.55) * SS, (cy - r * 0.3) * SS, r * 0.82 * SS
    y0 = max(0, int(math.floor(ocy - orr)))
    y1 = min(W - 1, int(math.ceil(ocy + orr)))
    for y in range(y0, y1 + 1):
        outer = _row_interval(y, ocx, ocy, orr, orr)
        if not outer:
            continue
        inner = _row_interval(y, icx, icy, irr, irr)
        if inner and inner[0] > outer[0]:
            span(y, outer[0], inner[0], fill)
            if inner[1] < outer[1]:
                span(y, inner[1], outer[1], fill)
        elif not inner:
            span(y, outer[0], outer[1], fill)


def glow_circle(cx, cy, r, rgb, peak_alpha):
    """Soft radial glow: concentric translucent discs, alpha stacking
    toward the centre, so there is no hard rim."""
    layers = 10
    per = max(1, int(round(peak_alpha / layers * 1.6)))
    for i in range(layers):
        rr = r * (1.0 - i * 0.085)
        circle(cx, cy, rr, (rgb[0], rgb[1], rgb[2], per))


# ---------------------------------------------------------------- sky
top, bottom = (13, 28, 76), (62, 96, 160)
for fy in range(W):
    t = fy / W
    c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    span(fy, 0, W, c)

rng = random.Random(20251224)
for _ in range(150):
    x, y = rng.uniform(8, 1016), rng.uniform(8, 600)
    r = rng.uniform(1.2, 3.4)
    circle(x, y, r, (255, 248, 214, rng.randint(120, 255)))
for x, y, r in [(90, 300, 13), (520, 110, 15), (700, 210, 11), (950, 90, 14),
                (430, 250, 10), (60, 470, 10)]:
    star(x, y, r, (255, 240, 180))

# moon with warm halo, upper left
glow_circle(150, 145, 118, (255, 236, 170), 40)
circle(150, 145, 82, (252, 238, 192))
circle(118, 118, 15, (238, 220, 168))
circle(178, 168, 11, (238, 220, 168))
circle(160, 105, 8, (240, 224, 174))
# sleepy closed eye + smile on the moon
arc(112, 128, 152, 162, 15, 165, (150, 124, 78), 5)
arc(150, 150, 196, 188, 20, 140, (150, 124, 78), 5)
circle(196, 158, 10, (244, 190, 150, 160))

# ------------------------------------------------------- distant pines
def pine(cx, base, h, col):
    w = h * 0.34
    poly([(cx - w, base), (cx + w, base), (cx, base - h)], col)
    poly([(cx - w * 0.78, base - h * 0.34), (cx + w * 0.78, base - h * 0.34),
          (cx, base - h * 1.08)], col)
    poly([(cx - w * 0.5, base - h * 0.62), (cx + w * 0.5, base - h * 0.62),
          (cx, base - h * 1.2)], col)
    # snow dusting
    line([(cx - w * 0.35, base - h * 0.52), (cx, base - h * 0.66),
          (cx + w * 0.35, base - h * 0.52)], (210, 228, 248, 170), 5)


for cx, base, h in [(30, 720, 210), (105, 730, 160), (585, 715, 150),
                    (660, 725, 195), (975, 730, 215), (905, 720, 150),
                    (520, 725, 120)]:
    pine(cx, base, h, (22, 58, 74))

# ---------------------------------------------------------------- snow
hill = [(-20, 740), (180, 688), (430, 706), (700, 682), (1044, 724),
        (1044, 1044), (-20, 1044)]
poly(hill, (232, 242, 252))
line(hill[:5], (255, 255, 255), 7)
# soft blue drifts / sparkle shadows
ell(60, 900, 430, 985, (205, 224, 246, 130))
ell(600, 915, 1010, 1000, (205, 224, 246, 110))
ell(330, 790, 760, 850, (196, 216, 242, 90))

# ------------------------------------------------------------- sleigh
# (waiting, upper right, slightly nose-down in the snow)
# gift sack behind the seat
ell(735, 395, 965, 610, (46, 112, 74), (30, 78, 52), 5)
ell(770, 420, 900, 540, (58, 130, 86))
# presents poking out of the sack
rrect(770, 352, 852, 440, 8, (200, 48, 58), (140, 28, 38), 4)
line([(811, 352), (811, 440)], (250, 205, 90), 12)
line([(770, 396), (852, 396)], (250, 205, 90), 12)
circle(792, 348, 16, (250, 205, 90)); circle(830, 348, 16, (250, 205, 90))
rrect(852, 372, 940, 452, 8, (52, 96, 178), (34, 66, 128), 4)
line([(896, 372), (896, 452)], (255, 240, 200), 11)
circle(878, 368, 14, (255, 240, 200)); circle(914, 368, 14, (255, 240, 200))
rrect(812, 318, 884, 392, 8, (245, 176, 60), (190, 128, 34), 4)
line([(848, 318), (848, 392)], (200, 48, 58), 11)
# sack tie
poly([(812, 452), (888, 452), (868, 500), (832, 500)], (38, 96, 62))
# sleigh body: swooping red hull
hull = [(628, 585), (665, 660), (730, 705), (880, 712), (955, 672),
        (982, 588), (962, 552), (900, 578), (760, 580), (680, 560)]
poly(hull, (196, 38, 48), (128, 22, 32), 6)
line([(645, 600), (740, 628), (900, 626), (968, 590)], (250, 205, 90), 9)
# curled prow
arc(588, 520, 690, 622, 90, 330, (196, 38, 48), 30)
arc(588, 520, 690, 622, 90, 330, (250, 205, 90), 7)
circle(640, 528, 17, (250, 205, 90), (190, 140, 40), 3)
# seat cushion + Santa hat left waiting on it
rrect(700, 540, 850, 592, 20, (122, 26, 36), (90, 16, 26), 4)
poly([(742, 548), (800, 478), (838, 540), (812, 556), (762, 560)],
     (214, 44, 54), (150, 26, 36), 4)
line([(738, 552), (842, 546)], (255, 252, 246), 22)
circle(802, 472, 19, (255, 252, 246), (220, 214, 200), 3)
# runners + struts
line([(700, 700), (700, 742)], (150, 104, 44), 12)
line([(905, 700), (905, 742)], (150, 104, 44), 12)
line(curve((610, 742), (800, 772), (985, 736)), (222, 166, 62), 13)
line(curve((985, 736), (1010, 712), (1002, 688)), (222, 166, 62), 13)
ell(600, 738, 1000, 782, (205, 224, 246, 120))
# lantern set down on the snow beside the runner, lit and waiting:
# grounded with a contact shadow and a little snow banked at its base
# so it reads as an object in the scene, not a floating icon
ell(838, 916, 940, 946, (168, 196, 232, 170))
glow_circle(888, 880, 72, (255, 196, 80), 42)
arc(868, 818, 908, 858, 180, 360, (90, 60, 30), 6)
rrect(862, 838, 914, 924, 10, (70, 48, 34), (46, 30, 20), 4)
rrect(871, 849, 905, 913, 8, (255, 206, 96))
circle(888, 881, 13, (255, 244, 190))
line([(862, 838), (914, 838)], (46, 30, 20), 9)
ell(850, 912, 928, 940, (244, 248, 254, 220))

# loose rein: one line sagging from sleigh prow down toward the reindeer
line(curve((640, 600), (560, 700), (470, 668)), (120, 66, 36), 8)

# ------------------------------------------- gift used as a pillow
rrect(150, 700, 400, 838, 16, (52, 96, 178), (34, 66, 128), 5)
line([(275, 700), (275, 838)], (255, 240, 200), 20)
line([(150, 769), (400, 769)], (255, 240, 200), 20)
circle(246, 694, 24, (255, 240, 200), (220, 204, 160), 3)
circle(304, 694, 24, (255, 240, 200), (220, 204, 160), 3)
# a second, squashed gift under the cheek
rrect(96, 778, 240, 866, 14, (200, 48, 58), (140, 28, 38), 5)
line([(168, 778), (168, 866)], (250, 205, 90), 16)

# ------------------------------------------------------------ reindeer
BROWN = (146, 92, 54)
DARK = (104, 62, 36)
CREAM = (248, 228, 196)
OUT = (84, 48, 28)

# shadow
ell(150, 812, 760, 892, (168, 196, 232, 150))

# far legs splayed out behind / under
line([(610, 780), (716, 838)], DARK, 52)
rot_ell(738, 848, 74, 44, -18, (62, 42, 34), OUT, 4)          # hoof
line([(430, 812), (400, 892)], DARK, 50)
rot_ell(396, 904, 76, 42, 6, (62, 42, 34), OUT, 4)

# body: big chubby oval lying on its side
rot_ell(480, 712, 520, 300, 4, BROWN, OUT, 6)
rot_ell(500, 762, 380, 190, 4, CREAM)                          # belly
# spots on the rump
for x, y, r in [(300, 648, 17), (352, 612, 13), (262, 700, 12), (398, 640, 10)]:
    circle(x, y, r, (196, 142, 96, 190))
# fluffy tail
for x, y, r in [(228, 640, 34), (252, 612, 28), (206, 676, 26)]:
    circle(x, y, r, CREAM, OUT, 4)

# near legs: one stretched straight out, one bent up in the air
line([(560, 800), (700, 812)], OUT, 64)
line([(560, 800), (700, 812)], BROWN, 54)
rot_ell(726, 814, 80, 46, -6, (62, 42, 34), OUT, 4)
line([(650, 756), (756, 730)], OUT, 62)
line([(650, 756), (756, 730)], BROWN, 52)                      # hind leg flopped out
rot_ell(782, 726, 78, 44, -10, (62, 42, 34), OUT, 4)

# neck into the drooped head
line([(420, 668), (340, 640)], BROWN, 130)

# antlers (behind head): two branching, one drooping lower
def antler(base, tip, bend, col=(120, 84, 52)):
    pts = curve(base, bend, tip)
    line(pts, col, 17)
    for t, dx, dy in [(0.38, -34, -52), (0.62, -18, -62), (0.85, 6, -54)]:
        i = int(t * (len(pts) - 1))
        x, y = pts[i]
        line([(x, y), (x + dx, y + dy)], col, 12)


antler((352, 478), (300, 300), (300, 392))                     # far antler, upright
antler((420, 486), (512, 356), (486, 430), (132, 94, 58))      # near antler, flopped sideways

# bauble hanging off the near antler + tiny bird asleep on it
line([(500, 372), (500, 408)], (250, 205, 90), 4)
circle(500, 432, 25, (214, 44, 54), (150, 26, 36), 4)
circle(491, 422, 7, (255, 210, 200))
# bird: round body, closed eye, tucked on the antler
rot_ell(452, 398, 66, 52, -14, (84, 140, 196), (52, 96, 140), 4)
circle(478, 382, 20, (104, 162, 216), (52, 96, 140), 4)
poly([(494, 380), (514, 388), (494, 396)], (245, 176, 60))
arc(468, 374, 490, 392, 15, 165, (30, 50, 80), 4)
line([(438, 420), (436, 436)], (245, 176, 60), 5)
line([(458, 422), (458, 438)], (245, 176, 60), 5)

# ears: one flopped flat over the head
rot_ell(452, 540, 118, 52, -38, BROWN, OUT, 5)
rot_ell(452, 540, 76, 28, -38, (232, 168, 150))
rot_ell(318, 462, 104, 48, 32, DARK, OUT, 5)
rot_ell(318, 462, 64, 26, 32, (214, 150, 134))

# head: big, drooped sideways onto the gift pillow
rot_ell(330, 588, 300, 262, -12, BROWN, OUT, 6)
# cream muzzle, low and squished against the pillow
rot_ell(238, 664, 190, 132, -14, CREAM, OUT, 5)
# glowing red nose
glow_circle(168, 636, 70, (255, 90, 80), 60)
circle(168, 636, 33, (226, 40, 48), (150, 24, 32), 4)
circle(156, 622, 10, (255, 196, 190))
# closed eye: happy downward curve with lashes
arc(268, 540, 348, 606, 18, 162, (52, 32, 22), 9)
for x, y, dx, dy in [(280, 580, -6, 12), (336, 580, 7, 11)]:
    line([(x, y), (x + dx, y + dy)], (52, 32, 22), 6)
# raised sleepy brow
arc(272, 508, 344, 552, 200, 335, DARK, 8)
# rosy cheek + contented mouth + tongue tip
circle(300, 646, 30, (244, 150, 140, 170))
arc(196, 676, 262, 724, 25, 130, (120, 66, 44), 7)
rot_ell(222, 722, 44, 58, 12, (240, 130, 150), (190, 90, 112), 4)
# tuft of hair
for dx in (-26, 0, 26):
    line([(372 + dx, 472), (380 + dx, 428)], DARK, 13)

# ------------------------------------------- harness, HALF on (the gag)
RED, GOLD = (206, 36, 48), (250, 205, 90)
# collar askew around the neck, slipped up toward one ear
line(curve((398, 540), (470, 640), (446, 752)), RED, 34)
line(curve((398, 540), (470, 640), (446, 752)), GOLD, 6)
# chest strap properly on, with bells
line(curve((520, 580), (586, 700), (548, 826)), RED, 32)
line(curve((520, 580), (586, 700), (548, 826)), GOLD, 6)
for x, y in [(548, 646), (566, 716), (556, 786)]:
    circle(x, y, 17, GOLD, (190, 140, 40), 3)
    line([(x - 10, y + 8), (x + 10, y + 8)], (150, 104, 30), 4)
    circle(x, y + 13, 4, (150, 104, 30))
# the other strap: slipped clean off the shoulder, dangling in a loose
# loop down to the snow, tangled round the stretched-out hoof
line(curve((470, 600), (600, 760), (712, 806)), RED, 26)
arc(676, 770, 776, 858, 0, 360, RED, 15)
arc(676, 770, 776, 858, 0, 360, GOLD, 4)
# open buckle hanging empty at the end of the slipped strap:
# drawn as a true ring (outer rounded rect minus inner rounded rect)
def rrect_ring(x0, y0, x1, y1, r, w, color):
    fy0 = max(0, int(math.floor(y0 * SS)))
    fy1 = min(W - 1, int(math.ceil(y1 * SS)))
    for fy in range(fy0, fy1 + 1):
        y = (fy + 0.5) / SS
        outer = _rrect_row_span(y, x0, x1, y0, y1, r)
        if not outer:
            continue
        inner = _rrect_row_span(y, x0 + w, x1 - w, y0 + w, y1 - w,
                                max(r - w, 0))
        if inner and inner[0] > outer[0]:
            span(fy, int(math.ceil(outer[0] * SS)),
                 int(math.floor(inner[0] * SS)) + 1, color)
            span(fy, int(math.ceil(inner[1] * SS)),
                 int(math.floor(outer[1] * SS)) + 1, color)
        else:
            span(fy, int(math.ceil(outer[0] * SS)),
                 int(math.floor(outer[1] * SS)) + 1, color)


rrect_ring(592, 742, 640, 788, 8, 9, GOLD)
line([(616, 742), (616, 788)], GOLD, 7)
# one bell muffled in a fallen scarf on the snow
circle(566, 862, 18, GOLD, (190, 140, 40), 3)
line([(552, 870), (580, 870)], (150, 104, 30), 4)

# --------------------------------------------- sleep cues (no letters)
# snore bubbles swelling from the nose, biggest last: the classic
# cartoon "fast asleep" cue, sized to read at thumbnail scale
circle(122, 586, 23, (210, 235, 255, 150), (255, 255, 255, 210), 4)
circle(112, 576, 6, (255, 255, 255, 190))
circle(84, 530, 36, (210, 235, 255, 120), (255, 255, 255, 195), 4)
circle(68, 514, 9, (255, 255, 255, 180))
circle(128, 452, 54, (210, 235, 255, 95), (255, 255, 255, 180), 4)
circle(106, 430, 14, (255, 255, 255, 190))
# floating crescents + stars drifting up from the head
crescent(250, 392, 26, (255, 232, 160), (38, 62, 118))
crescent(168, 330, 18, (255, 232, 160), (30, 52, 104))
star(330, 338, 16, (255, 240, 180))
star(206, 420, 12, (255, 240, 180))

# alarm clock on the snow, hands near midnight, ignored
circle(112, 916, 56, (252, 246, 230), (150, 40, 48), 12)
for i in range(12):
    a = math.pi / 6 * i
    circle(112 + 40 * math.sin(a), 916 - 40 * math.cos(a), 4, (90, 70, 60))
line([(112, 916), (112, 882)], (52, 40, 36), 8)                # minute hand ~12
line([(112, 916), (96, 892)], (52, 40, 36), 10)                # hour hand ~12
circle(112, 916, 7, (200, 48, 58))
circle(66, 862, 20, GOLD, (190, 140, 40), 4)                   # bells
circle(158, 862, 20, GOLD, (190, 140, 40), 4)
line([(84, 968), (72, 992)], (90, 60, 40), 8)
line([(140, 968), (152, 992)], (90, 60, 40), 8)
# little motion arcs: it is ringing, nobody cares
arc(28, 856, 76, 916, 120, 240, (255, 220, 130), 6)
arc(148, 856, 196, 916, -60, 60, (255, 220, 130), 6)

# falling snow, foreground
rng2 = random.Random(7)
for _ in range(110):
    x, y = rng2.uniform(0, 1024), rng2.uniform(0, 1024)
    r = rng2.uniform(2.0, 5.2)
    circle(x, y, r, (255, 255, 255, rng2.randint(90, 220)))

# warm vignette glow low in the frame: concentric translucent ellipses
# (cumulative alpha peaks at the centre, fading to the rim)
for i in range(16):
    s = 1.0 - i * 0.045
    cx, cy = 550, 840
    ell(cx - 430 * s, cy - 280 * s, cx + 430 * s, cy + 280 * s,
        (255, 180, 90, 3))

# ------------------------------------------------- downsample + encode
def downsample():
    """Box-downsample the 2048 framebuffer to 1024x1024 RGB bytes."""
    out = bytearray(IMG * IMG * 3)
    row = W * 3
    for y in range(IMG):
        r0 = (2 * y) * row
        r1 = r0 + row
        o = y * IMG * 3
        for x in range(IMG):
            i = x * 6
            j = o + x * 3
            out[j] = (fb[r0 + i] + fb[r0 + i + 3] +
                      fb[r1 + i] + fb[r1 + i + 3] + 2) >> 2
            out[j + 1] = (fb[r0 + i + 1] + fb[r0 + i + 4] +
                          fb[r1 + i + 1] + fb[r1 + i + 4] + 2) >> 2
            out[j + 2] = (fb[r0 + i + 2] + fb[r0 + i + 5] +
                          fb[r1 + i + 2] + fb[r1 + i + 5] + 2) >> 2
    return bytes(out)


def png_bytes(rgb, size):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    stride = size * 3
    raw = bytearray()
    for y in range(size):
        raw.append(0)                       # filter type: None
        raw += rgb[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    data = png_bytes(downsample(), IMG)
    with open(path, "wb") as f:
        f.write(data)
    print("wrote", path, IMG, "x", IMG, len(data), "bytes")


if __name__ == "__main__":
    main()
