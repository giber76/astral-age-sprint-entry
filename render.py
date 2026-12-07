#!/usr/bin/env python3
"""Astral Age — pilot for an 80s New Age space-magic fantasy series.

Renders a 60-second vertical video (720x1280, 24 fps) entirely from code:
procedural nebula skies, chrome geometry, glowing sigils, a hooded traveller
who opens the film and returns for the final shot, and a synthesized ambient
soundtrack (sine-based synth pads, no borrowed music).

Run:  python3 render.py
Writes: video.mp4  (and audio.wav / frames/ as intermediates)
"""
import math
import os
import random
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 720, 1280
FPS = 24
DUR = 60.0
NFRAMES = int(FPS * DUR)
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
FRAMES_DIR = os.path.join(OUT_DIR, "frames")

SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SANS_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

rng = random.Random(19860711)
np_rng = np.random.default_rng(19860711)

# ---------------------------------------------------------------- palette
INK = (8, 6, 24)
MAGENTA = (255, 79, 216)
VIOLET = (123, 47, 255)
TEAL = (25, 227, 214)
PINK = (255, 122, 184)
GOLD = (255, 179, 71)
CYAN = (120, 220, 255)
PALE = (235, 225, 255)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def glow_layer(size, draw_fn, blur=6):
    """Draw on a transparent overlay, blur it, return RGBA image."""
    ov = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    draw_fn(d)
    return ov.filter(ImageFilter.GaussianBlur(blur))


# ---------------------------------------------------------------- nebula
def make_nebula():
    """Pre-render a large nebula canvas (pan window is cropped per frame)."""
    cw, ch = W + 160, H + 160
    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
    # vertical base gradient: deep indigo -> violet -> magenta dusk -> dark
    base = np.zeros((ch, cw, 3), np.float32)
    stops = [(0.0, (8, 5, 28)), (0.35, (28, 10, 60)), (0.62, (52, 14, 80)),
             (0.85, (30, 8, 50)), (1.0, (6, 4, 20))]
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        m = (yy / ch >= t0) & (yy / ch < t1)
        f = np.clip((yy / ch - t0) / max(t1 - t0, 1e-6), 0, 1)[..., None]
        for k in range(3):
            base[..., k] = np.where(m, c0[k] + (c1[k] - c0[k]) * f[..., 0], base[..., k])
    palette = [MAGENTA, VIOLET, TEAL, PINK, (255, 90, 120), (90, 60, 255), GOLD]
    for _ in range(30):
        cx = np_rng.uniform(-40, cw + 40)
        cy = np_rng.uniform(-40, ch + 40)
        sig = np_rng.uniform(70, 240)
        col = np.array(palette[int(np_rng.integers(0, len(palette)))], np.float32)
        amp = np_rng.uniform(0.12, 0.38)
        g = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * sig * sig))
        base += g[..., None] * col[None, None, :] * amp
    # fine dust speckle
    dust = np_rng.uniform(0, 1, (ch, cw, 1)).astype(np.float32)
    base += (dust > 0.997).astype(np.float32) * 26
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")
    return img


NEBULA = make_nebula()

# stars: (x, y, r, brightness, color, twinkle period, phase)
STARS = []
for _ in range(260):
    STARS.append((
        rng.uniform(0, W), rng.uniform(0, H),
        rng.choice([1, 1, 1, 2, 2, 3]),
        rng.uniform(0.35, 1.0),
        rng.choice([PALE, PALE, (255, 240, 210), (190, 220, 255), (255, 200, 230)]),
        rng.uniform(1.5, 5.0), rng.uniform(0, 6.28),
    ))

VIGNETTE = Image.new("L", (W, H), 0)
_vd = ImageDraw.Draw(VIGNETTE)
_vd.ellipse((-W * 0.25, -H * 0.18, W * 1.25, H * 1.18), fill=255)
VIGNETTE = VIGNETTE.filter(ImageFilter.GaussianBlur(120))

CHROME = None


def chrome_gradient():
    """Metallic vertical gradient tile used to fill chrome shapes."""
    global CHROME
    if CHROME is not None:
        return CHROME
    g = Image.new("RGB", (8, 256))
    gd = ImageDraw.Draw(g)
    bands = [(0, (24, 26, 44)), (0.18, (210, 220, 255)), (0.32, (70, 80, 120)),
             (0.5, (245, 245, 255)), (0.62, (140, 90, 180)), (0.78, (220, 230, 255)),
             (1.0, (16, 18, 40))]
    for i in range(len(bands) - 1):
        t0, c0 = bands[i]
        t1, c1 = bands[i + 1]
        for y in range(int(t0 * 255), int(t1 * 255) + 1):
            f = (y / 255 - t0) / max(t1 - t0, 1e-6)
            gd.line([(0, y), (7, y)], fill=lerp(c0, c1, min(max(f, 0), 1)))
    CHROME = g
    return g


def fill_poly_chrome(img, pts, tint=None):
    """Fill a polygon with the chrome gradient (stretched to its bbox)."""
    x0 = max(0, int(min(p[0] for p in pts)))
    x1 = min(W, int(max(p[0] for p in pts)) + 1)
    y0 = max(0, int(min(p[1] for p in pts)))
    y1 = min(H, int(max(p[1] for p in pts)) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    grad = chrome_gradient().resize((x1 - x0, y1 - y0))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    img.paste(grad, (x0, y0), mask.crop((x0, y0, x1, y1)))
    if tint:
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(ov).polygon(pts, fill=tint + (36,))
        img.alpha_composite(ov) if img.mode == "RGBA" else None


# ---------------------------------------------------------------- traveller
def draw_traveller(img, cx, base_y, h, t, staff=True, flip=False, rim=CYAN,
                   cloak=(16, 12, 34), glow=(150, 240, 255)):
    """Hooded traveller silhouette standing on base_y, height h, centred cx."""
    d = ImageDraw.Draw(img, "RGBA")
    s = h / 420.0
    sway = math.sin(t * 0.9) * 3 * s
    # cloak: hooded figure, hood connected to shoulders, hem flaring, slight sway
    hem_y = base_y
    shoulder_y = base_y - h * 0.62
    hood_cy = base_y - h * 0.86
    neck_y = hood_cy + 12 * s
    pts = [
        (cx - 30 * s + sway * 0.3, neck_y),
        (cx + 30 * s + sway * 0.3, neck_y),
        (cx + 26 * s + sway * 0.4, shoulder_y),
        (cx + 58 * s + sway, hem_y - 6 * s),
        (cx + 40 * s + sway, hem_y),
        (cx + 12 * s, hem_y - 8 * s),
        (cx - 14 * s, hem_y - 4 * s),
        (cx - 44 * s + sway, hem_y),
        (cx - 62 * s + sway, hem_y - 6 * s),
        (cx - 26 * s + sway * 0.4, shoulder_y),
    ]
    d.polygon(pts, fill=cloak + (255,))
    # hood
    hr = 34 * s
    hx = cx + (6 * s if not flip else -6 * s)
    d.ellipse([hx - hr, hood_cy - hr, hx + hr, hood_cy + hr * 0.9], fill=cloak + (255,))
    # face shadow + glowing eyes
    fx = hx + (10 * s if not flip else -10 * s)
    d.ellipse([fx - 13 * s, hood_cy - 8 * s, fx + 13 * s, hood_cy + 14 * s], fill=(4, 2, 10, 255))
    for ex in (-5, 5):
        d.ellipse([fx + ex * s - 2.2 * s, hood_cy + 1 * s, fx + ex * s + 2.2 * s,
                   hood_cy + 5 * s], fill=glow + (255,))
    # rim light on the cloak edge
    rim_pts = [(cx - 26 * s + sway * 0.4, shoulder_y),
               (cx - 62 * s + sway, hem_y - 6 * s),
               (cx - 58 * s + sway, hem_y - 2 * s)]
    d.line(rim_pts, fill=rim + (200,), width=max(2, int(3 * s)))
    # staff with glowing orb
    if staff:
        sx = cx + (52 * s if not flip else -52 * s)
        d.line([(sx, base_y - 6 * s), (sx, base_y - h * 1.02)], fill=(30, 24, 52, 255),
               width=max(3, int(5 * s)))
        oy = base_y - h * 1.06
        orb = glow_layer((W, H), lambda dd: dd.ellipse(
            [sx - 16 * s, oy - 16 * s, sx + 16 * s, oy + 16 * s], fill=glow + (255,)), blur=10)
        img.alpha_composite(orb)
        d = ImageDraw.Draw(img, "RGBA")
        d.ellipse([sx - 9 * s, oy - 9 * s, sx + 9 * s, oy + 9 * s], fill=(255, 255, 255, 255))
        d.ellipse([sx - 4 * s, oy - 4 * s, sx + 4 * s, oy + 4 * s], fill=glow + (255,))


# ---------------------------------------------------------------- helpers
def draw_stars(img, t):
    d = ImageDraw.Draw(img, "RGBA")
    for (x, y, r, b, col, per, ph) in STARS:
        tw = 0.55 + 0.45 * math.sin(2 * math.pi * t / per + ph)
        a = int(255 * b * tw)
        if r <= 1:
            d.point([(x, y)], fill=col + (a,))
        else:
            d.ellipse([x - r, y - r, x + r, y + r], fill=col + (a,))


def sigil(img, cx, cy, R, t, color=MAGENTA, alpha=200, runes=24):
    """Glowing circular sigil: rings, radial ticks, rune dots."""
    def _draw(dd):
        dd.ellipse([cx - R, cy - R, cx + R, cy + R], outline=color + (alpha,), width=3)
        dd.ellipse([cx - R * 0.78, cy - R * 0.78, cx + R * 0.78, cy + R * 0.78],
                   outline=color + (int(alpha * 0.7),), width=2)
        for k in range(runes):
            a = 2 * math.pi * k / runes + t * 0.12
            r1, r2 = R * 0.82, R * 0.96
            dd.line([(cx + r1 * math.cos(a), cy + r1 * math.sin(a)),
                     (cx + r2 * math.cos(a), cy + r2 * math.sin(a))],
                    fill=color + (int(alpha * 0.8),), width=2)
            if k % 3 == 0:
                dd.ellipse([cx + R * 0.89 * math.cos(a) - 3, cy + R * 0.89 * math.sin(a) - 3,
                            cx + R * 0.89 * math.cos(a) + 3, cy + R * 0.89 * math.sin(a) + 3],
                           fill=(255, 255, 255, int(alpha * 0.9)))
    img.alpha_composite(glow_layer((W, H), _draw, blur=8))
    d = ImageDraw.Draw(img, "RGBA")
    _draw(d)


def text_glow(img, text, font, cx, y, color=(255, 240, 255), glowcol=MAGENTA):
    d = ImageDraw.Draw(img, "RGBA")
    bbox = d.textbbox((0, 0), text, font=font)
    w = bbox[2] - bbox[0]
    x = cx - w // 2
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.text((x, y), text, font=font, fill=glowcol + (255,))
    img.alpha_composite(ov.filter(ImageFilter.GaussianBlur(10)))
    d.text((x, y), text, font=font, fill=color + (255,))


def spaced_text(img, text, font, cx, y, color=(220, 210, 240), spacing=14):
    d = ImageDraw.Draw(img, "RGBA")
    widths = [d.textlength(ch, font=font) for ch in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x = cx - total / 2
    for ch, wd in zip(text, widths):
        d.text((x, y), ch, font=font, fill=color + (255,))
        x += wd + spacing


def fade(img, u, fin=0.12, fout=0.12):
    """Fade a full-frame overlay in/out by shot-local u (0..1)."""
    a = 1.0
    if u < fin:
        a = u / fin
    if u > 1 - fout:
        a = max(0.0, (1 - u) / fout)
    if a < 1.0:
        black = Image.new("RGBA", (W, H), (0, 0, 0, int(255 * (1 - a))))
        img.alpha_composite(black)
    return img

# ---------------------------------------------------------------- shots
TITLE_FONT = ImageFont.truetype(SERIF, 96)
SUB_FONT = ImageFont.truetype(SANS, 26)
SMALL_FONT = ImageFont.truetype(SANS_B, 26)


def base_frame(t, pan_x, pan_y):
    """Nebula background cropped with a slow pan, plus stars."""
    img = NEBULA.crop((int(pan_x), int(pan_y), int(pan_x) + W, int(pan_y) + H)).convert("RGBA")
    draw_stars(img, t)
    return img


def ridge(img, y, color=(30, 16, 54)):
    """A dark ridge line across the lower frame."""
    d = ImageDraw.Draw(img, "RGBA")
    pts = [(0, y + 30), (90, y - 18), (220, y + 6), (360, y - 26), (520, y + 2),
           (640, y - 14), (720, y + 22), (720, H), (0, H)]
    d.polygon(pts, fill=color + (255,))


def shot0(img, t, u):
    """THE ARRIVAL — traveller + sigil + title. The opening grab."""
    sigil(img, W // 2, 560, 300, t, color=MAGENTA, alpha=220)
    sigil(img, W // 2, 560, 190, t, color=TEAL, alpha=150, runes=16)
    ridge(img, 1080)
    draw_traveller(img, W // 2, 1080, 430, t)
    a = min(1.0, u / 0.25)
    if a > 0:
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        text_glow(ov, "ASTRAL AGE", TITLE_FONT, W // 2, 130, glowcol=MAGENTA)
        spaced_text(ov, "A PILOT IN STAR MAGIC", SUB_FONT, W // 2, 250, spacing=8)
        img.alpha_composite(Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 0)), ov, a))
    return img


def shot1(img, t, u):
    """CHROME SPIRES — traveller walks a chrome pyramid field over a grid."""
    d = ImageDraw.Draw(img, "RGBA")
    # retro grid floor
    horizon = 880
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for k in range(-6, 7):
        od.line([(W // 2 + k * 40, horizon), (W // 2 + k * 260, H)], fill=TEAL + (110,), width=2)
    for j in range(6):
        yy = horizon + int((H - horizon) * (j / 5) ** 1.8)
        od.line([(0, yy), (W, yy)], fill=TEAL + (90,), width=2)
    img.alpha_composite(ov.filter(ImageFilter.GaussianBlur(1)))
    # chrome pyramids, receding
    for (bx, bw, bh, tint) in [(60, 300, 420, None), (430, 340, 520, (255, 120, 200)),
                               (250, 200, 300, (40, 200, 220))]:
        fill_poly_chrome(img, [(bx, horizon), (bx + bw // 2, horizon - bh), (bx + bw, horizon)], tint)
        d.line([(bx, horizon), (bx + bw // 2, horizon - bh)], fill=(255, 255, 255, 160), width=3)
    ridge(img, 1080)
    draw_traveller(img, W // 2 - 40, 1080, 300, t, flip=False)
    return img


def shot2(img, t, u):
    """NEBULA SEA — ringed planet, traveller small on a ridge."""
    # planet with bands, clipped to its disc
    px, py, pr = 500, 380, 190
    planet = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(planet)
    pd.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(210, 120, 190, 255))
    for j, col in enumerate([(255, 170, 220), (150, 70, 180), (255, 210, 150), (120, 60, 160)]):
        yy = py - pr + (j + 1) * (2 * pr) // 5
        pd.rectangle([px - pr, yy - 10, px + pr, yy + 10], fill=col + (130,))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse([px - pr, py - pr, px + pr, py + pr], fill=255)
    planet.putalpha(Image.composite(planet.split()[3], Image.new("L", (W, H), 0), mask))
    img.alpha_composite(planet.filter(ImageFilter.GaussianBlur(1)))
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([px - pr, py - pr, px + pr, py + pr], outline=(255, 220, 240, 220), width=3)
    # ring
    d.ellipse([px - pr - 130, py - 46, px + pr + 130, py + 46], outline=GOLD + (200,), width=5)
    d.ellipse([px - pr - 90, py - 30, px + pr + 90, py + 30], outline=(255, 230, 170, 150), width=3)
    ridge(img, 1060)
    draw_traveller(img, 200, 1060, 260, t)
    spaced_text(img, "THE NEBULA SEA", SMALL_FONT, W // 2, 1180)
    return img


def shot3(img, t, u):
    """THE SIGIL WAKENS — big sigil, staff raised, orb flare."""
    pulse = 1 + 0.06 * math.sin(t * 2.2)
    sigil(img, W // 2, 520, int(280 * pulse), t, color=VIOLET, alpha=230, runes=32)
    sigil(img, W // 2, 520, int(170 * pulse), t, color=GOLD, alpha=180, runes=12)
    # light beams from the sigil
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for k in range(12):
        a = 2 * math.pi * k / 12 + t * 0.1
        od.line([(W // 2 + 60 * math.cos(a), 520 + 60 * math.sin(a)),
                 (W // 2 + 420 * math.cos(a), 520 + 420 * math.sin(a))],
                fill=MAGENTA + (60,), width=4)
    img.alpha_composite(ov.filter(ImageFilter.GaussianBlur(4)))
    ridge(img, 1080)
    draw_traveller(img, W // 2, 1080, 380, t)
    return img


def shot4(img, t, u):
    """CRYSTAL CITY — aurora bands over crystal spires."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for j, col in enumerate([TEAL, MAGENTA, VIOLET, PINK]):
        pts = []
        for x in range(0, W + 40, 40):
            pts.append((x, 300 + j * 55 + 40 * math.sin(x / 130 + t * 0.5 + j)))
        od.line(pts, fill=col + (120,), width=26)
    img.alpha_composite(ov.filter(ImageFilter.GaussianBlur(14)))
    # crystal spires
    for (bx, bw, bh, tint) in [(40, 130, 560, (40, 220, 220)), (200, 110, 700, None),
                               (360, 150, 620, (255, 120, 200)), (540, 120, 480, (40, 200, 220))]:
        fill_poly_chrome(img, [(bx, 1080), (bx + bw // 2, 1080 - bh), (bx + bw, 1080)], tint)
        d = ImageDraw.Draw(img, "RGBA")
        d.line([(bx, 1080), (bx + bw // 2, 1080 - bh)], fill=(255, 255, 255, 170), width=3)
    ridge(img, 1080)
    draw_traveller(img, W // 2 + 120, 1080, 280, t, flip=True)
    return img


def shot5(img, t, u):
    """THE STAR-BEING — a glowing orb entity faces the traveller."""
    # star-being: radiant orb with orbiting sparks
    ox, oy = 500, 480
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.ellipse([ox - 110, oy - 110, ox + 110, oy + 110], fill=(255, 240, 200, 255))
    od.ellipse([ox - 70, oy - 70, ox + 70, oy + 70], fill=(255, 255, 255, 255))
    for k in range(10):
        a = 2 * math.pi * k / 10 + t * 0.8
        r = 150 + 20 * math.sin(t * 2 + k)
        od.ellipse([ox + r * math.cos(a) - 5, oy + r * math.sin(a) - 5,
                    ox + r * math.cos(a) + 5, oy + r * math.sin(a) + 5],
                   fill=GOLD + (255,))
    img.alpha_composite(ov.filter(ImageFilter.GaussianBlur(16)))
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([ox - 62, oy - 62, ox + 62, oy + 62], fill=(255, 250, 230, 255))
    # light bridge between being and traveller
    d.line([(ox - 60, oy + 40), (230, 1000)], fill=(255, 240, 190, 120), width=6)
    ridge(img, 1080)
    draw_traveller(img, 220, 1080, 330, t)
    return img


def shot6(img, t, u):
    """THE GATE — a portal of light; the traveller steps through."""
    cx, cy = W // 2, 600
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for j, (rx, ry, col, al) in enumerate([
            (300, 430, MAGENTA, 200), (240, 350, VIOLET, 220),
            (180, 270, TEAL, 220), (120, 190, (255, 255, 255), 255)]):
        od.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=col + (al,))
    img.alpha_composite(ov.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([cx - 120, cy - 190, cx + 120, cy + 190], outline=(255, 255, 255, 230), width=4)
    # streaks rushing into the gate
    for k in range(24):
        ang = (k * 137.5 + t * 40) % 360
        r1 = 300 + (t * 60 + k * 37) % 260
        x1 = cx + r1 * math.cos(math.radians(ang))
        y1 = cy + r1 * 1.3 * math.sin(math.radians(ang))
        d.line([(x1, y1), (cx + 130 * math.cos(math.radians(ang)),
                            cy + 170 * math.sin(math.radians(ang)))],
               fill=TEAL + (140,), width=3)
    ridge(img, 1080)
    # traveller mid-step toward the gate, slightly transparent as he crosses
    draw_traveller(img, W // 2, 1080, 340, t)
    return img


def shot7(img, t, u):
    """REMEMBERED — the traveller back under the nebula; the pilot's promise."""
    sigil(img, W // 2, 300, 150, t, color=GOLD, alpha=170, runes=16)
    ridge(img, 1080)
    draw_traveller(img, W // 2, 1080, 430, t)
    # twin moons
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([110, 180, 170, 240], fill=(255, 240, 210, 230))
    d.ellipse([560, 130, 600, 170], fill=(200, 230, 255, 200))
    a = min(1.0, u / 0.25)
    if a > 0:
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        text_glow(ov, "ASTRAL AGE", TITLE_FONT, W // 2, 130, glowcol=TEAL)
        spaced_text(ov, "THE PILOT  ·  COMING SOON", SUB_FONT, W // 2, 250, spacing=8)
        img.alpha_composite(Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 0)), ov, a))
    return img


SHOTS = [shot0, shot1, shot2, shot3, shot4, shot5, shot6, shot7]
TINTS = [(255, 80, 200), (40, 220, 220), (255, 120, 180), (150, 80, 255),
         (40, 200, 200), (255, 200, 100), (180, 80, 255), (255, 140, 200)]


def render_frame(i):
    t = i / FPS
    shot = min(7, int(t // 7.5))
    u = (t - shot * 7.5) / 7.5
    pan_x = 40 + 40 * math.sin(t * 0.021)
    pan_y = 60 + 40 * math.sin(t * 0.017 + 1.3)
    img = base_frame(t, pan_x, pan_y)
    # subtle per-shot tint
    tint = TINTS[shot]
    ov = Image.new("RGBA", (W, H), tint + (14,))
    img.alpha_composite(ov)
    img = SHOTS[shot](img, t, u)
    fade(img, u, fin=0.10, fout=0.10)
    # vignette
    img = Image.composite(img, Image.new("RGBA", (W, H), (0, 0, 0, 255)), VIGNETTE)
    return img.convert("RGB")


# ---------------------------------------------------------------- audio
def midi(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


def make_audio():
    sr = 44100
    n = int(sr * DUR)
    t = np.arange(n) / sr
    out = np.zeros(n, np.float32)
    # chord progression: Am9 - Fmaj7 - Cmaj7 - Gadd9, 15 s each
    chords = [
        [57, 60, 64, 67, 71],   # A2 C3 E3 G3 B3  (Am9)
        [53, 57, 60, 64],      # F2 A2 C3 E3     (Fmaj7)
        [48, 55, 59, 64, 71],  # C2 G2 B2 E3 B3  (Cmaj7)
        [55, 59, 62, 69],      # G2 B2 D3 A4     (Gadd9)
    ]
    for ci, chord in enumerate(chords):
        start = ci * 15.0
        seg = np.zeros(n, np.float32)
        for m in chord:
            f = midi(m)
            for det in (-1.0, 1.0):
                fd = f * 2 ** (det * 4 / 1200)
                seg += np.sin(2 * np.pi * fd * t) * 0.5
                seg += np.sin(2 * np.pi * fd * 2 * t) * 0.12
                seg += np.sin(2 * np.pi * fd * 3 * t) * 0.05
        env = np.zeros(n, np.float32)
        s0, s1 = int(start * sr), int(min((start + 15.0) * sr, n))
        e = np.ones(s1 - s0, np.float32)
        a = int(3.0 * sr)
        r = int(3.0 * sr)
        e[:a] *= np.linspace(0, 1, a)
        e[-r:] *= np.linspace(1, 0, r)
        env[s0:s1] = e
        # slow breathing LFO on the pad
        env *= (0.85 + 0.15 * np.sin(2 * np.pi * t / 7.0 + ci))
        out += seg * env * 0.16
    # sub drone
    out += np.sin(2 * np.pi * 55 * t) * 0.05 * (0.8 + 0.2 * np.sin(2 * np.pi * t / 11))
    # sparse pentatonic plucks (A minor pentatonic)
    pent = [69, 72, 74, 76, 79, 81, 84]
    prng = np.random.default_rng(7)
    tt = 2.0
    while tt < DUR - 2:
        m = pent[int(prng.integers(0, len(pent)))]
        f = midi(m)
        idx = int(tt * sr)
        L = int(1.8 * sr)
        seg = np.sin(2 * np.pi * f * t[idx:idx + L]) * np.exp(-np.arange(L) / (sr * 0.5))
        seg += 0.3 * np.sin(2 * np.pi * f * 2 * t[idx:idx + L]) * np.exp(-np.arange(L) / (sr * 0.3))
        out[idx:idx + L] += seg * 0.10
        tt += float(prng.uniform(1.6, 3.4))
    # master: soft clip + fade in/out
    out = np.tanh(out * 1.4)
    out *= np.clip(np.minimum(t / 2.0, (DUR - t) / 2.0), 0, 1)
    peak = np.max(np.abs(out))
    out = (out / peak * 0.85 * 32767).astype(np.int16)
    stereo = np.stack([out, out], axis=1)
    import wave
    with wave.open(os.path.join(OUT_DIR, "audio.wav"), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())
    print("wrote audio.wav")


# ---------------------------------------------------------------- main
def main():
    os.makedirs(FRAMES_DIR, exist_ok=True)
    print("rendering %d frames ..." % NFRAMES)
    for i in range(NFRAMES):
        img = render_frame(i)
        img.save(os.path.join(FRAMES_DIR, "frame_%04d.png" % i))
        if i % 120 == 0:
            print("  frame %d/%d" % (i, NFRAMES), flush=True)
    make_audio()
    vp = os.path.join(OUT_DIR, "video.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-framerate", str(FPS), "-i", os.path.join(FRAMES_DIR, "frame_%04d.png"),
        "-i", os.path.join(OUT_DIR, "audio.wav"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", vp,
    ], check=True)
    print(vp)


if __name__ == "__main__":
    main()
