#!/usr/bin/env python3
"""Wordless picture: Santa's reindeer caught napping, harness half on,
sleigh waiting behind. Drawn with Pillow at 2x, downscaled to 1024."""
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter

S = 2                      # supersample factor
W = 1024 * S
img = Image.new("RGB", (W, W), (16, 32, 78))
d = ImageDraw.Draw(img, "RGBA")


def sc(v):
    return v * S


def box(x0, y0, x1, y1):
    return [sc(x0), sc(y0), sc(x1), sc(y1)]


def ell(x0, y0, x1, y1, fill, outline=None, width=1):
    d.ellipse(box(x0, y0, x1, y1), fill=fill, outline=outline,
              width=int(sc(width)) if outline else 1)


def circle(cx, cy, r, fill, outline=None, width=1):
    ell(cx - r, cy - r, cx + r, cy + r, fill, outline, width)


def poly(pts, fill, outline=None, width=1):
    p = [(sc(x), sc(y)) for x, y in pts]
    d.polygon(p, fill=fill)
    if outline:
        d.line(p + [p[0]], fill=outline, width=int(sc(width)), joint="curve")


def line(pts, fill, width=6, cap=True):
    p = [(sc(x), sc(y)) for x, y in pts]
    d.line(p, fill=fill, width=int(sc(width)), joint="curve")
    if cap:
        for x, y in (pts[0], pts[-1]):
            circle(x, y, width / 2, fill)


def arc(x0, y0, x1, y1, a0, a1, fill, width=6):
    d.arc(box(x0, y0, x1, y1), a0, a1, fill=fill, width=int(sc(width)))


def rrect(x0, y0, x1, y1, r, fill, outline=None, width=1):
    d.rounded_rectangle(box(x0, y0, x1, y1), radius=sc(r), fill=fill,
                        outline=outline, width=int(sc(width)) if outline else 1)


def rot_ell(cx, cy, w, h, angle, fill, outline=None, width=3):
    """Ellipse rotated by angle degrees (counter-clockwise in image space)."""
    pad = int(sc(max(w, h))) + 8
    layer = Image.new("RGBA", (pad * 2, pad * 2), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.ellipse([pad - sc(w) / 2, pad - sc(h) / 2, pad + sc(w) / 2, pad + sc(h) / 2],
               fill=fill, outline=outline, width=int(sc(width)) if outline else 1)
    layer = layer.rotate(angle, resample=Image.BICUBIC, expand=False)
    img.paste(layer, (int(sc(cx)) - pad, int(sc(cy)) - pad), layer)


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


def crescent(cx, cy, r, fill, bg):
    circle(cx, cy, r, fill)
    circle(cx + r * 0.55, cy - r * 0.3, r * 0.82, bg)


# ---------------------------------------------------------------- sky
top, bottom = (13, 28, 76), (62, 96, 160)
for y in range(1024):
    t = y / 1024
    c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    d.line([(0, sc(y)), (W, sc(y) + S)], fill=c, width=S + 1)

rng = random.Random(20251224)
for _ in range(150):
    x, y = rng.uniform(8, 1016), rng.uniform(8, 600)
    r = rng.uniform(1.2, 3.4)
    circle(x, y, r, (255, 248, 214, rng.randint(120, 255)))
for x, y, r in [(90, 300, 13), (520, 110, 15), (700, 210, 11), (950, 90, 14),
                (430, 250, 10), (60, 470, 10)]:
    star(x, y, r, (255, 240, 180))

# moon with warm halo, upper left
for r, a in [(104, 36)]:
    circle(150, 145, r, (255, 236, 170, a))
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
for r, a in [(64, 22), (44, 34)]:
    circle(888, 880, r, (255, 196, 80, a))
arc(868, 818, 908, 858, 180, 360, (90, 60, 30), 6)
rrect(862, 838, 914, 924, 10, (70, 48, 34), (46, 30, 20), 4)
rrect(871, 849, 905, 913, 8, (255, 206, 96))
circle(888, 881, 13, (255, 244, 190))
line([(862, 838), (914, 838)], (46, 30, 20), 9)
ell(850, 912, 928, 940, (244, 248, 254, 220))

# loose rein: one line sagging from sleigh prow down toward the reindeer
line(curve((640, 600), (560, 700), (470, 668)), (120, 66, 36), 8)
# second rein dropped, coiled on the snow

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
for r, a in [(64, 34), (46, 52)]:
    circle(168, 636, r, (255, 90, 80, a))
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
# open buckle hanging empty at the end of the slipped strap
rrect(592, 742, 640, 788, 8, None, GOLD, 9)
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
# snow caps settled on body, sleigh and pillow


# warm vignette glow low in the frame
glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
gd = ImageDraw.Draw(glow)
gd.ellipse(box(120, 560, 980, 1120), fill=(255, 180, 90, 42))
glow = glow.filter(ImageFilter.GaussianBlur(sc(60)))
img.paste(Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB"), (0, 0))

out = img.resize((1024, 1024), Image.LANCZOS)
os.makedirs("/output", exist_ok=True)
out.save("/output/entry.png", optimize=True)
print("wrote /output/entry.png", out.size)
