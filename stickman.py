#!/usr/bin/env python3
"""python stickman.py story.txt
Line: place|who:action,who:action|shot|narration      (old place|action|narration still works)
place: street room hall woods   who: me june old   shot: wide medium close (or auto)
action: stand walk run sit point phone scared back look reach kneel"""
import json, math, random, shutil, subprocess, sys, tempfile, textwrap, wave
from pathlib import Path
import numpy as np
import layout
import objects
import locales
import re
import props
import sound
from actions import MOTION, NAMES, assign, stage, tone, understand
from characters import MOODS, figure, paste, two_shot
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
W, H, FPS = 1280, 720, 24
FF = next((p for p in ("/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg", "/usr/local/opt/ffmpeg-full/bin/ffmpeg")
           if Path(p).exists()), shutil.which("ffmpeg"))
INK, WARM = (8, 8, 14), (255, 176, 80)
try: FONT = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 30)
except OSError: FONT = ImageFont.load_default(size=30)

def base(place):
    f = Path(place + ".png")
    if f.exists():
        return ImageOps.fit(Image.open(f).convert("RGB"), (W, H))
    im = Image.new("RGB", (W, H)); d = ImageDraw.Draw(im)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=(12 + y // 30, 18 + y // 20, 42 + y // 12))
    glow = Image.new("RGB", (W, H)); g = ImageDraw.Draw(glow)
    line = dict(outline=INK, width=3)
    if place == "street":
        sr = random.Random(5)
        for _ in range(90):
            x, y = sr.randrange(W), sr.randrange(260); d.point((x, y), fill=(220, 225, 255))
        d.ellipse([1050, 60, 1140, 150], fill=(225, 230, 240))
        for i, x in enumerate(range(20, W, 210)):
            top = 300 + (i % 3) * 30
            d.rectangle([x, top, x + 170, 560], fill=(34, 40, 66), **line)
            d.polygon([(x - 10, top), (x + 85, top - 70), (x + 180, top)], fill=(20, 22, 40), outline=INK)
            for by in range(top + 18, 555, 20):
                for bx in range(x + 8 + by % 40 // 2, x + 150, 40):
                    d.line([(bx, by), (bx + 18, by)], fill=(48, 55, 84), width=3)
            d.rectangle([x + 68, 490, x + 102, 560], fill=(56, 36, 34), **line)
            for wx in (x + 20, x + 108):
                box = [wx, top + 45, wx + 42, top + 100]
                lit = (i + wx) % 3 == 0
                d.rectangle(box, fill=WARM if lit else (40, 52, 84), **line)
                d.line([(wx + 21, top + 45), (wx + 21, top + 100)], fill=INK, width=3)
                if lit: g.rectangle(box, fill=(150, 90, 30))
        d.rectangle([0, 560, W, 600], fill=(60, 64, 82), **line)
        d.rectangle([0, 600, W, H], fill=(22, 26, 40))
        for x, w in ((120, 190), (470, 260), (900, 230)):
            d.ellipse([x, 630, x + w, 662], fill=(36, 48, 78))
            d.line([(x + 40, 646), (x + w - 50, 646)], fill=(180, 130, 80), width=3)
        for x in (190, 1090):
            d.line([(x, 590), (x, 250)], fill=INK, width=10)
            d.ellipse([x - 18, 232, x + 18, 262], fill=(255, 214, 140), **line)
            g.ellipse([x - 90, 170, x + 90, 330], fill=(120, 80, 35))
            g.ellipse([x - 130, 560, x + 130, 630], fill=(90, 60, 30))
    else:
        d.rectangle([0, 0, W, 520], fill=(38, 48, 78))
        for x in range(0, W, 64):
            d.rectangle([x, 0, x + 24, 520], fill=(44, 55, 88))
            for y in range(40, 500, 90): d.ellipse([x + 41, y, x + 49, y + 14], fill=(58, 70, 106))
        d.rectangle([0, 0, W, 34], fill=(60, 42, 48), **line)
        d.rectangle([0, 520, W, H], fill=(56, 38, 34))
        for x in range(-400, W + 400, 120):
            d.line([(640 + (x - 640) // 2, 520), (x, H)], fill=(40, 26, 24), width=3)
        d.rectangle([0, 495, W, 520], fill=(60, 42, 48), **line)
        d.rectangle([730, 150, 890, 520], fill=(84, 54, 44), **line)
        for y in (175, 345): d.rectangle([752, y, 868, y + 145], outline=(52, 32, 28), width=6)
        d.ellipse([858, 340, 876, 358], fill=WARM, **line)
        d.text((810, 125), "9", font=FONT, anchor="mm", fill=WARM)
        for x, y in ((470, 150), (560, 215)):
            d.rectangle([x, y, x + 75, y + 95], fill=(150, 130, 100), **line)
            d.rectangle([x + 10, y + 10, x + 65, y + 85], fill=(44, 62, 80), **line)
        d.ellipse([420, 560, 860, 650], fill=(104, 44, 56), **line)
        d.ellipse([460, 572, 820, 638], outline=(170, 120, 90), width=5)
        d.rectangle([110, 100, 400, 370], fill=(26, 46, 90), **line)
        d.line([(255, 100), (255, 370)], fill=INK, width=8)
        for x in (70, 390):
            d.rectangle([x, 80, x + 55, 430], fill=(70, 44, 66), **line)
        d.rounded_rectangle([60, 450, 470, 570], 20, fill=(54, 70, 110), **line)
        d.rounded_rectangle([80, 425, 190, 470], 18, fill=(170, 176, 196), **line)
        d.rectangle([930, 430, 1180, 455], fill=(90, 60, 44), **line)
        d.rectangle([950, 455, 970, 570], fill=(70, 46, 36), **line)
        d.rectangle([1140, 455, 1160, 570], fill=(70, 46, 36), **line)
        d.polygon([(1030, 340), (1100, 340), (1125, 395), (1005, 395)], fill=(255, 190, 100), outline=INK)
        d.line([(1065, 395), (1065, 430)], fill=INK, width=8)
        g.ellipse([900, 220, 1230, 520], fill=(130, 85, 40))
    im = ImageChops.screen(im, glow.filter(ImageFilter.GaussianBlur(35)))
    edge = Image.new("L", (W, H), 110); ImageDraw.Draw(edge).ellipse([-120, -150, W + 120, H + 150], fill=255)
    return ImageChops.multiply(im, edge.filter(ImageFilter.GaussianBlur(120)).convert("RGB"))

PLACES = ("street", "room", "bedroom", "hall", "woods", "kitchen", "rooftop", "ruins", "river")
ITEMS = ("bandage", "flashlight", "bottle", "key", "radio", "beans")

def scenery(place):
    im = Image.new("RGB", (W, H), (48, 56, 74)); d = ImageDraw.Draw(im)
    def box(b, fill, r=6): d.rounded_rectangle(b, r, fill=fill, outline=INK, width=4)
    if place in ("room", "bedroom"):
        d.polygon([(0, 500), (W, 500), (W, H), (0, H)], fill=(66, 66, 78))
        box([500, 40, 790, 450], (176, 194, 214)); d.line([(645, 40), (645, 450)], fill=INK, width=8)
        for x in range(520, 790, 45): d.line([(x, 350), (x, 440)], fill=(90, 100, 120), width=4)
        d.line([(500, 350), (790, 350)], fill=(90, 100, 120), width=8)
        for x in (420, 790):
            box([x, 20, x + 90, 500], (54, 68, 90))
            for fx in range(x + 18, x + 90, 20): d.line([(fx, 30), (fx - 6, 495)], fill=(38, 48, 68), width=5)
        box([90, 270, 130, 470], (62, 48, 50)); box([110, 360, 560, 520], (56, 70, 96), 18)
        for x in (135, 255): box([x, 320, x + 110, 385], (110, 126, 154), 24)
        d.polygon([(110, 410), (560, 400), (580, 520), (110, 530)], fill=(70, 88, 118), outline=INK)
        box([1000, 150, 1190, 275], (18, 20, 30)); box([960, 320, 1260, 520], (60, 52, 62))
        for y in (345, 405, 465): box([980, y, 1100, y + 45], (72, 62, 74)); d.line([(1020, y + 20), (1060, y + 20)], fill=INK, width=5)
        d.polygon([(560, 500), (760, 500), (960, H), (460, H)], fill=(92, 94, 110))
    elif place == "kitchen":
        for x in range(0, W, 60):
            for y in range(220, 400, 45): d.rectangle([x, y, x + 58, y + 43], fill=(120, 134, 140))
        for x in range(60, 900, 170): box([x, 40, x + 160, 220], (110, 76, 60)); d.ellipse([x + 130, 130, x + 145, 145], fill=WARM)
        box([40, 400, 920, 560], (96, 66, 54)); box([30, 385, 930, 410], (170, 170, 176))
        for x in range(60, 900, 170): box([x, 430, x + 150, 540], (110, 76, 60))
        box([980, 110, 1180, 560], (190, 198, 206), 16); d.line([(980, 270), (1180, 270)], fill=INK, width=5)
        box([180, 355, 300, 388], (60, 60, 68)); d.ellipse([600, 340, 660, 388], fill=(170, 40, 40), outline=INK, width=4)
        d.rectangle([0, 560, W, H], fill=(74, 62, 58))
    else:   # rooftop
        for y in range(H): d.line([(0, y), (W, y)], fill=(14 + y // 14, 20 + y // 16, 50 + y // 12))
        r = random.Random(7)
        for x in range(0, W, 90):
            top = r.randrange(200, 400); d.rectangle([x, top, x + 80, 520], fill=(24, 28, 48))
            for _ in range(7):
                wx, wy = x + r.randrange(8, 65), r.randrange(top + 10, 500); d.rectangle([wx, wy, wx + 8, wy + 12], fill=WARM)
        d.rectangle([0, 500, W, H], fill=(62, 62, 72)); box([0, 480, W, 515], (96, 96, 108))
        box([90, 200, 270, 400], (110, 84, 66), 30)
        for x in (110, 250): d.line([(x, 400), (x, 500)], fill=INK, width=10)
        box([990, 410, 1190, 540], (140, 146, 156)); d.ellipse([1040, 425, 1140, 525], outline=INK, width=6)
        d.line([(900, 500), (900, 150)], fill=INK, width=6)
        for y in (170, 210): d.line([(860, y), (940, y)], fill=INK, width=5)
    edge = Image.new("L", (W, H), 105); ImageDraw.Draw(edge).ellipse([-120, -150, W + 120, H + 150], fill=255)
    return ImageChops.multiply(im, edge.filter(ImageFilter.GaussianBlur(120)).convert("RGB"))

def city(place):
    im = Image.new("RGB", (W, H)); d = ImageDraw.Draw(im); r = random.Random(11)
    for y in range(H):
        k = max(0, 1 - abs(y - 330) / 330)
        d.line([(0, y), (W, y)], fill=(int(24 + 190 * k * k), int(10 + 30 * k * k), int(16 + 18 * k)))
    clouds = Image.new("L", (W, H)); c = ImageDraw.Draw(clouds)
    for _ in range(70):
        x, y = r.randrange(-100, W), r.randrange(0, 250); c.ellipse([x, y, x + r.randrange(120, 320), y + r.randrange(20, 60)], fill=150)
    im.paste((22, 8, 14), (0, 0), clouds.filter(ImageFilter.GaussianBlur(14))); d = ImageDraw.Draw(im)
    for layer, col in enumerate(((52, 18, 28), (20, 9, 16))):
        x = -20
        while x < W:
            w, top = r.randrange(60, 150), r.randrange(130, 330) + layer * 70
            if place == "river" and 420 < x < 800: top = 340
            d.polygon([(x, 440), (x, top), (x + w // 3, top - r.randrange(30)), (x + w // 2, top + 22), (x + w, top - 8), (x + w, 440)], fill=col)
            for wy in range(top + 30, 425, 26):
                for wx in range(x + 10, x + w - 12, 22):
                    if r.random() < 0.13: d.rectangle([wx, wy, wx + 8, wy + 12], fill=(255, 150, 70))
            x += w + r.randrange(0, 14)
    if place == "river":
        water = im.crop((0, 160, W, 440)).transpose(Image.FLIP_TOP_BOTTOM).filter(ImageFilter.GaussianBlur(3))
        im.paste(water, (0, 440)); d = ImageDraw.Draw(im)
        for _ in range(220):
            x, y = r.randrange(W), r.randrange(445, H); d.line([(x, y), (x + r.randrange(15, 70), y)], fill=(90, 28, 36), width=2)
        d.polygon([(780, 480), (960, 480), (930, 510), (810, 510)], fill=(12, 8, 12)); d.line([(870, 480), (870, 400)], fill=(12, 8, 12), width=5)
    else:
        d.rectangle([0, 440, W, H], fill=(30, 20, 26))
        for x in range(0, W, 160): d.line([(x, 640), (x + 70, 640)], fill=(120, 90, 70), width=7)
        for x, y, col in ((60, 500, (70, 30, 34)), (900, 470, (36, 44, 58)), (1120, 560, (50, 40, 30))):
            d.polygon([(x, y), (x + 40, y - 45), (x + 130, y - 38), (x + 160, y), (x + 210, y + 12), (x + 205, y + 55), (x, y + 48)], fill=col, outline=INK)
            for wx in (x + 40, x + 165): d.ellipse([wx - 24, y + 30, wx + 24, y + 78], fill=INK)
        for _ in range(90):
            x, y = r.randrange(W), r.randrange(560, H); d.polygon([(x, y), (x + 14, y - 9), (x + 24, y + 4)], fill=(62, 46, 50))
    mist = Image.new("L", (W, H)); m = ImageDraw.Draw(mist)
    for _ in range(25):
        x, y = r.randrange(W), r.randrange(380, 520); m.ellipse([x - 150, y - 30, x + 150, y + 30], fill=45)
    im.paste((150, 80, 86), (0, 0), mist.filter(ImageFilter.GaussianBlur(30)))
    return im

GRADE, VARIANT = [(255, 176, 182)], {}
GENRES = {"horror": (255, 176, 182), "zombie": (255, 176, 182), "comedy": (255, 246, 228), "scifi": (176, 216, 255), "fantasy": (206, 188, 255), "historical": (255, 226, 188),
          "mystery": (200, 206, 236), "emotional": (255, 218, 208), "adventure": (232, 246, 216), "survival": (226, 232, 214), "drama": (236, 230, 230)}

def background(place):
    if place in ("ruins", "river") and not Path(place + ".png").exists(): return city(place)
    im = plain_background(place) if place in PLACES or Path(place + ".png").exists() else locales.render(place, VARIANT.get(place, 0))   # any other word gets its own place
    from PIL import ImageEnhance
    return ImageEnhance.Brightness(ImageChops.multiply(im, Image.new("RGB", (W, H), GRADE[0]))).enhance(1.18)     # still night, but readable

def crowd(d, t):
    for i in range(7):
        x = (i * 211 + t * (230 + i * 17)) % (W + 200) - 100
        y, sw, k = 470 + (i % 3) * 30, math.sin(t * 11 + i), 0.8 + (i % 3) * 0.12
        ink = (8, 4, 8)
        d.ellipse([x + 4, y - 95 * k, x + 50 * k, y - 48 * k], fill=ink)
        d.line([(x + 25, y - 50 * k), (x, y + 20)], fill=ink, width=int(22 * k))
        for s in (1, -1):
            d.line([(x, y + 20), (x + s * sw * 40, y + 90 * k)], fill=ink, width=12)
            d.line([(x + 15, y - 30), (x + 15 - s * sw * 38, y)], fill=ink, width=10)

def shoulder(im):          # foreground back of "me" for over-the-shoulder shots
    d = ImageDraw.Draw(im)
    d.ellipse([-120, 500, 460, 1000], fill=(120, 22, 32), outline=INK, width=12)
    d.ellipse([40, 190, 360, 540], fill=(150, 136, 150), outline=INK, width=12)
    d.chord([34, 170, 366, 480], 160, 370, fill=(18, 70, 82), outline=INK, width=10)
    d.arc([70, 150, 350, 480], 200, 340, fill=(16, 12, 16), width=24)
    d.ellipse([275, 300, 385, 450], fill=(224, 108, 30), outline=INK, width=10)
    d.ellipse([305, 340, 360, 412], fill=(40, 30, 34))
    d.arc([40, 190, 360, 540], 300, 60, fill=(255, 50, 60), width=7)

def choice_screen(bg, a, b, t):
    im = bg.point(lambda v: int(v * 0.8))
    hot = 1 if b.startswith("*") else 0
    top = (300, 480)
    glow = Image.new("RGB", (W, H))
    ImageDraw.Draw(glow).rounded_rectangle([715, top[hot] - 8, 1255, top[hot] + 148], 12, fill=(int(220 + 35 * math.sin(t * 5)), 16, 28))
    im = ImageChops.screen(im, glow.filter(ImageFilter.GaussianBlur(20))); d = ImageDraw.Draw(im)
    for i, (y, text) in enumerate(zip(top, (a, b))):
        title, _, small = text.lstrip("*").partition("~")
        d.polygon([(730, y), (1245, y + 8), (1235, y + 140), (722, y + 132)], fill=(120, 8, 20) if i == hot else (16, 12, 18),
                  outline=(255, 80, 80) if i == hot else (100, 90, 100), width=5)
        for words, size, dy in ((title.upper(), 46, 52), (small, 26, 100)):
            f = FONT.font_variant(size=size)
            while f.getlength(words) > 470: f = f.font_variant(size=f.size - 2)
            d.text((983, y + dy), words, font=f, anchor="mm", fill="white", stroke_width=2, stroke_fill=INK)
    return im

def hall_bg():
    im = Image.new("RGB", (W, H), (60, 56, 70)); d = ImageDraw.Draw(im)
    d.polygon([(0, 0), (W, 0), (800, 220), (480, 220)], fill=(46, 44, 56))                                  # ceiling
    d.polygon([(0, 0), (480, 220), (480, 460), (0, H)], fill=(94, 88, 98)); d.polygon([(W, 0), (800, 220), (800, 460), (W, H)], fill=(76, 72, 84))   # side walls
    d.rectangle([480, 220, 800, 460], fill=(52, 58, 84), outline=INK, width=3)                              # far wall
    d.rectangle([600, 262, 680, 372], fill=(150, 176, 214), outline=INK, width=4); d.line([(640, 262), (640, 372)], fill=INK, width=3)   # moonlit window
    fl = Image.new("RGB", (W, H), (104, 72, 54)); fd = ImageDraw.Draw(fl)
    for x in range(-900, 2200, 150): fd.line([(x, H), (640 + (x - 640) * 0.32, 460)], fill=(84, 56, 42), width=3)                    # floor boards
    mask = Image.new("L", (W, H), 0); ImageDraw.Draw(mask).polygon([(0, H), (480, 460), (800, 460), (W, H)], fill=255); im.paste(fl, (0, 0), mask)
    d.polygon([(340, H), (548, 460), (732, 460), (940, H)], fill=(112, 40, 48), outline=(206, 164, 90))       # runner
    yt = lambda x: 220 * x / 480; yb = lambda x: H - 260 * x / 480                                         # wall top / floor line on the LEFT wall at x
    def wall(side, x1, x2, kind):
        X = (lambda x: x) if side == 0 else (lambda x: W - x)
        top = lambda x: yt(x) + 0.2 * (yb(x) - yt(x))
        if kind == "door":
            d.polygon([(X(x1) , top(x1) - 8), (X(x2), top(x2) - 8), (X(x2), yb(x2)), (X(x1), yb(x1))], fill=(150, 116, 86), outline=INK)       # frame
            a1, a2 = x1 + (x2 - x1) * .1, x2 - (x2 - x1) * .1
            d.polygon([(X(a1), top(a1)), (X(a2), top(a2)), (X(a2), yb(a2)), (X(a1), yb(a1))], fill=(98, 62, 46), outline=INK)
            for u, v in ((.2, .4), (.2, .72)):                                                              # raised panels
                p1, p2 = a1 + (a2 - a1) * .18, a2 - (a2 - a1) * .18; t0 = top(p1) + (yb(p1) - top(p1)) * u; t1 = top(p1) + (yb(p1) - top(p1)) * v
                u2 = top(p2) + (yb(p2) - top(p2)) * u; v2 = top(p2) + (yb(p2) - top(p2)) * v
                d.polygon([(X(p1), t0), (X(p2), u2), (X(p2), v2 - 6), (X(p1), t1 - 6)], outline=(66, 40, 30), fill=(112, 74, 54))
            kx = a2 - (a2 - a1) * .12; d.ellipse([X(kx) - 5, (top(kx) + yb(kx)) / 2 - 5, X(kx) + 5, (top(kx) + yb(kx)) / 2 + 5], fill=(226, 180, 80), outline=INK)
        else:       # wall light
            cx = (x1 + x2) / 2; cy = yt(cx) + 0.3 * (yb(cx) - yt(cx))
            d.polygon([(X(cx) - 12, cy), (X(cx) + 12, cy), (X(cx) + 8, cy - 34), (X(cx) - 8, cy - 34)], fill=(250, 214, 140), outline=INK)
    for side in (0, 1):
        for x1, x2 in ((30, 150), (230, 320), (370, 430)): wall(side, x1, x2, "door")
        wall(side, 170, 200, "light"); wall(side, 335, 360, "light")
        for x in (0, 470):   # wainscot rail
            pass
    glow = Image.new("RGB", (W, H)); g = ImageDraw.Draw(glow)
    for cx, cy in ((185, 330), (1095, 330), (347, 330), (933, 330)): g.ellipse([cx - 60, cy - 70, cx + 60, cy + 50], fill=(110, 80, 40))
    im = ImageChops.screen(im, glow.filter(ImageFilter.GaussianBlur(30)))
    d = ImageDraw.Draw(im); d.rectangle([0, 0, W, 8], fill=(36, 34, 44))
    return im

def plain_background(place):
    if Path(place + ".png").exists() or place in ("street", "hall", "woods"):
        return old_background("room" if place == "bedroom" else place)
    return scenery(place)

def old_background(place):
    if place in ("street", "room") or Path(place + ".png").exists():
        return base(place)
    im = Image.new("RGB", (W, H), (30, 30, 52)); d = ImageDraw.Draw(im)
    if place == "hall": return hall_bg()
    else:   # woods
        d.ellipse([160, 70, 260, 170], fill=(225, 230, 240))
        r = random.Random(3)
        for depth, col in enumerate(((36, 52, 70), (22, 36, 48), (10, 18, 26))):
            for _ in range(14):
                x, top = r.randrange(W), 90 + depth * 50 + r.randrange(120)
                d.polygon([(x, top), (x - 80, 540 + depth * 20), (x + 80, 540 + depth * 20)], fill=col)
        d.rectangle([0, 570, W, H], fill=(16, 24, 26))
    return im

CAST = {  # fixed looks, so characters never change between scenes
    "me":   dict(top=(160, 46, 54), hat=(32, 112, 108), pack=(190, 116, 40), hair=None, size=1.0),
    "june": dict(scarf=(40, 62, 110), top=(112, 76, 150), hat=None, pack=None, hair=(216, 130, 60), size=0.94),
    "old":  dict(top=(78, 82, 90), hat=(32, 112, 108), pack=None, hair=(190, 192, 196), size=1.04),
    "shade": dict(top=(14, 12, 16), hat=None, pack=None, hair=(10, 10, 12), size=1.1),
    "neighbor": dict(top=(74, 112, 70), hat=None, pack=None, hair=(70, 46, 34), size=1.02),
}

def person(im, who, act, x, t, face, items=(), mood=None, reach=1.0, lift=0):
    ImageDraw.Draw(im).ellipse([x - 72, 600 - lift, x + 72, 626 - lift], fill=(10, 6, 12))
    paste(im, figure(who, act, t, face, items, mood, reach), x, 622 - lift, 0.47 * (0.6 if lift else 1))

def sorted_box(x1, x2, y1, y2): return [min(x1, x2), y1, max(x1, x2), y2]

def soundtrack(path, voice, secs, place, acts):
    sr = 24000; n = int(secs * sr); t = np.arange(n) / sr; rng = np.random.default_rng(1)
    a = 0.018 * np.sin(2 * np.pi * 55 * t) + 0.012 * np.sin(2 * np.pi * 82.5 * t)   # low drone
    if place == "street": a += np.convolve(rng.standard_normal(n), np.ones(5) / 5, "same") * 0.025
    if place == "woods": a += np.convolve(rng.standard_normal(n), np.ones(200) / 200, "same") * 0.25
    step = 0.28 if "run" in acts else 0.52 if "walk" in acts else 0
    hits = list(np.arange(0.2, secs - 0.2, step)) if step else []
    if "scared" in acts: hits += [0.1, 0.38]           # heartbeat
    for h in hits:
        i = int(h * sr); m = min(n - i, 2000); k = np.arange(m)
        a[i:i + m] += 0.18 * np.sin(2 * np.pi * 70 * k / sr) * np.exp(-k / 400)
    start = int(0.2 * sr); a[start:start + len(voice)] += voice[:n - start]
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())

handling, extras = {}, {}

def choice_people(img, who_list, n, t):
    """Decision screens show the people from the scene before, in a different pose each time."""
    for i, who in enumerate((who_list or ["me"])[:2]):
        paste(img, figure(who, ("stand", "look", "back", "scared")[(n + i) % 4], t + i, 1, (), "worried"), 230 + i * 300, 1010 - i * 40, 1.3 - i * 0.15)

def storyboard(text):
    scenes, last, held, stock, fixtures = [], None, {}, {}, {}
    handling.clear(); extras.clear()
    for number, line in enumerate(text.splitlines(), 1):
        p = [x.strip() for x in line.split("|")]
        if p[0] == "genre" and len(p) == 2: GRADE[0] = GENRES.get(p[1].lower(), GRADE[0]); continue
        if len(p) < 3 and not (p[0] == "black" and len(p) == 2): continue
        if p[0] == "rule" and len(p) >= 3:
            scenes.append(("rule", [], p[1], p[2], [])); continue
        if p[0] == "black" and len(p) >= 2:
            scenes.append(("black", [], p[-1], p[-1], [])); continue
        if p[0] == "choice" and len(p) >= 4:
            scenes.append(("choice", [], p[1:3], p[3], [])); continue
        place, acts, shot, words = p[:4] if len(p) >= 4 else (p[0], p[1], "auto", p[2])
        cast = [(a.split(":") if ":" in a else ["me", a]) for a in acts.split(",") if a != "none" and not a.startswith("crowd")]
        mob = "crowd" in acts
        place = {"lobby": "hall", "foyer": "hall", "hallway": "hall", "corridor": "hall", "entrance": "hall"}.get(place.lower(), place)      # same room, same layout
        if not re.match(r"^[a-z][a-z _-]{1,30}$", place): sys.exit(f"Line {number}: bad place name '{place}'")
        carried = []
        for entry in cast:
            entry[1], _, feeling = entry[1].partition("~")
            entry[1], *changes = entry[1].split("+")
            if feeling and feeling not in MOODS: sys.exit(f"Line {number}: unknown emotion '{feeling}'")
            entry.append(feeling or None)
            who = entry[0]
            if who not in CAST: sys.exit(f"Line {number}: unknown character '{who}'. Use: {', '.join(CAST)}")
            verb, _, target = entry[1].partition("@")
            if target and (target not in CAST or verb not in MOTION + ("grab", "point")): sys.exit(f"Line {number}: bad target '{entry[1]}'")
            if verb not in "stand walk run sit point phone scared back look reach kneel grab".split() + list(MOTION) + ["pickup", "drop", "glance", "runglance"]:
                sys.exit(f"Line {number}: unknown action '{entry[1]}'")
            have = held.setdefault(who, set())
            for item in changes:
                if item.lstrip("-") not in ITEMS: sys.exit(f"Line {number}: unknown item '{item}'")
                have.discard(item[1:]) if item.startswith("-") else have.add(item)
            carried.append(tuple(sorted(have)))
        if len({e[0] for e in cast}) != len(cast): sys.exit(f"Line {number}: same character twice")
        cast = tone(words, understand(words, assign(cast, words)))
        moved = props.handled(words, NAMES)
        if moved:
            who, verb, item = moved
            entry = next((e for e in cast if e[0] == who), None)
            if entry: entry[1] = verb
            else: cast.append([who, verb, None])
        for e in cast:
            if e[1] in ("pickup", "drop"):
                have = held.setdefault(e[0], set())
                item = moved[2] if moved else next(iter(sorted(have - {"bandage"})), None)
                if item:
                    have.add(item) if e[1] == "pickup" else have.discard(item)
                    handling[len(scenes)] = (e[0], e[1], item)
                    here = stock.setdefault(place, {})
                    if e[1] == "pickup": here.pop(item, None)
        carried = [tuple(sorted(held.get(e[0], ()))) for e in cast]
        if any("@" in e[1] for e in cast):          # keep both people framed
            actor = next(e for e in cast if "@" in e[1])
            if any(actor[1].startswith(v) for v in MOTION): shot = "wide"
            elif not (shot == "ots" and actor[1] == "grab@me"): shot = "medium"
        if shot not in ("wide", "medium", "close", "ots", "pov", "detail"):
            shot = "close" if cast and cast[0][1] == "scared" else "medium" if len(scenes) % 2 else "wide"
        if (place, cast, shot) == last:              # quality check: never repeat a composition
            shot = {"wide": "medium", "medium": "close", "close": "wide"}.get(shot, shot)
        fx, focus = objects.update(fixtures.setdefault(place, {}), words, place)
        if focus and not any(w in p[2:3] for w in ("wide", "medium", "close", "ots", "pov", "detail")):
            shot, cast, carried = "detail", [], []            # the object is the subject: show it alone
        last = (place, cast, shot)
        try: things = props.update(stock.setdefault(place, {}), words, ",".join(e for e in p[4].split(",") if not e.strip().startswith(("!", "@"))) if len(p) > 4 else "", {i for c_ in carried for i in c_} | {h[2] for k, h in handling.items() if k == len(scenes)})
        except ValueError as err: sys.exit(f"Line {number}: {err}")
        extras[len(scenes)] = p[4] if len(p) > 4 else ""
        scenes.append((place, cast, (shot, mob, things, {k: dict(v) for k, v in fx.items()}, focus), words, carried))
        done = handling.get(len(scenes) - 1)
        if done and done[1] == "drop": stock[place][done[2]] = "floor"      # stays there in later scenes
    if not scenes: sys.exit("No scenes found. Lines need | marks.")
    if len(scenes[0][3].split()) > 20: print("Tip: shorten the first line for a faster hook.")
    return scenes

CLONE = [None]
def load_clone():
    """Optional: speak in YOUR voice. Needs my_voice.wav next to this file and the free coqui-tts package; otherwise the normal voice is used."""
    if not Path("my_voice.wav").exists() or "--no-clone" in sys.argv: return
    try:
        from TTS.api import TTS
        CLONE[0] = TTS("tts_models/multilingual/multi-dataset/xtts_v2"); print("Using your cloned voice")
    except Exception as e: print("Cloned voice not available, using the standard voice:", str(e)[:90])

def main():
    scenes = storyboard(Path(sys.argv[1]).read_text())
    load_clone()
    if "--preview" in sys.argv: scenes = scenes[:4]
    try: import storyvid
    except ImportError: storyvid = None
    with tempfile.TemporaryDirectory() as tmp:
        parts, where = [], {}
        tall, clock, rules = "--vertical" in sys.argv, layout.Counter(), 0
        layout.S = 1.5 if "--hd" in sys.argv else 1.0
        OW, OH = [int(v * layout.S) for v in layout.size(tall)]
        for n, (place, cast, shot, text, carried) in enumerate(scenes):
            options, mob, things, fx, subject = None, False, {}, {}, None; pc = []
            card = None
            if place in ("rule", "black"): card, place, shot = (place, shot), "bedroom", "wide"
            elif place == "choice": options, place, shot = shot, (scenes[n - 1][0] if n and scenes[n - 1][0] not in ("choice", "rule", "black") else "river"), "wide"; pc = [e[0] for e in scenes[n - 1][1]] if n else []
            else: shot, mob, things, fx, subject = shot
            if shot in ("ots", "pov"):
                keep = sorted((i for i, e in enumerate(cast) if e[0] != "me"), key=lambda i: "@" not in cast[i][1])
                cast, carried = [[cast[i][0], cast[i][1].split("@")[0], cast[i][2]] for i in keep], [carried[i] for i in keep]
            timeline = None
            if storyvid:
                def tts(t_, sp):
                    if CLONE[0]: return np.asarray(CLONE[0].tts(text=t_, speaker_wav="my_voice.wav", language="en", speed=min(1.3, max(0.9, sp))), dtype=np.float32)
                    setattr(storyvid, "SPEED", sp); setattr(storyvid, "VOICE", "am_michael"); return storyvid.kokoro_tts(t_)     # one voice, speed set per phrase
                lead = np.zeros(0, np.float32)
                if card and card[0] == "rule":           # each rule is spoken first, slowly, so it sinks in
                    intro, _ = sound.narrate(f"Rule {sound.RULE_WORDS[min(rules, 9)]}. {card[1]}.", tts, n / len(scenes), 0.08)
                    lead = np.concatenate([intro, np.zeros(int(0.55 * 24000), np.float32)])
                body, timeline = sound.speak(text, tts, n / len(scenes))
                timeline = [(w_, a_ + len(lead) / 24000, b_ + len(lead) / 24000) for w_, a_, b_ in timeline]
                voice = np.concatenate([lead, body])
            else: voice = np.zeros(int(len(text.split()) / 2.5 * 24000))
            for e_ in extras.get(n, "").split(","):
                if e_.strip().startswith("@"): clock.set(e_.strip()[1:].upper())
            if card and card[0] == "rule": rules += 1
            found = sound.cues(text, extras.get(n, ""))
            secs = sound.length(voice, found, 3.0 if options else 1.2 if card else 1.0 if shot in ("close", "detail") else 0.5)
            VARIANT[place] = VARIANT.get(place, -1) + 1
            frames, bg, out = int(secs * FPS), background(place).copy(), f"{tmp}/{n}.mp4"
            props.clutter(bg, place); props.destination(bg, text)
            sound.mix(f"{tmp}/{n}.wav", voice * (0 if "--no-voice" in sys.argv else 1), frames / FPS, place, [{"flee": "run", "chase": "run", "follow": "walk", "approach": "walk"}.get(e[1].split("@")[0], e[1]) for e in cast], found, n / len(scenes), bool(card and card[0] == "rule"), clock.left)
            knocks = [int(k_ * FPS) for k_ in sound.knock_times(voice, found)]
            p = subprocess.Popen([FF, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-", "-i", f"{tmp}/{n}.wav", "-shortest",
                "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-ar", "44100", out], stdin=subprocess.PIPE)
            lines = textwrap.wrap(text, 62)
            plan = [] if shot == "ots" or options else stage(cast[:3], where.get(place, {}))
            items_of = {e[0]: carried[i] for i, e in enumerate(cast)}
            if plan: where[place] = {p_[0]: p_[4] for p_ in plan}
            if len(plan) == 1 and plan[0][3] == plan[0][4] and "@" not in cast[0][1]:        # a lone character does not sit in the same spot every scene
                plan[0][3] = plan[0][4] = (640, 500, 790, 570, 730)[n % 5]; plan[0][5] = 1 if n % 2 == 0 else -1
            up_who, lift = None, objects.LANDING[1]                 # someone 'at the top of the stairs' stands on the landing
            if re.search(r"top of the (?:stairs|staircase)", text) and "stairs" in fx and plan:
                up_who = next((p_[0] for p_ in plan if p_[0] != "me"), plan[0][0])
            table = objects.avoid(940 if len(plan) == 1 else 640, fx, 60, 150)
            plan = [[p_[0], p_[1], p_[2], objects.avoid(p_[3], fx) if p_[3] == p_[4] else p_[3], objects.avoid(p_[4], fx) if p_[3] == p_[4] else p_[4], p_[5]] for p_ in plan]
            st_ = sorted((p_ for p_ in plan if p_[3] == p_[4] and p_[0] != up_who), key=lambda p_: p_[3])      # two people never overlap
            for a_, b_ in zip(st_, st_[1:]):
                if b_[4] - a_[4] < 170: b_[3] = b_[4] = min(1200, a_[4] + 170); a_[3] = a_[4] = min(a_[4], b_[4] - 170)
            if up_who:
                for p_ in plan:
                    if p_[0] == up_who: p_[3] = p_[4] = objects.LANDING[0]; p_[5] = -1        # stands on the landing, facing the room
            if up_who and shot in ("medium", "close"): shot = "wide"     # show the whole staircase
            if shot == "detail": plan = []
            spots = [840] if shot == "ots" else [640] if len(cast) <= 1 else [400, 880] if len(cast) == 2 else [300, 640, 980]
            for f in range(frames):
                t, q = f / FPS, f / frames
                im = bg.copy(); d = ImageDraw.Draw(im)
                if mob: crowd(d, t)
                if place not in ("choice",): objects.draw(im, fx, q, t, text, place)
                if shot == "detail" and subject == "phone": im = Image.new("RGB", (W, H), (6, 3, 8)); objects.big_phone(im, text, t)
                if shot != "ots" and not options: props.draw(im, things, table)
                d = ImageDraw.Draw(im)
                for i, (who, act, mood, x0, x1, face) in enumerate(plan):
                    reach = min(1, q / 0.35)
                    x = x0 + (x1 - x0) * (reach if act == "grab" else q)
                    items = items_of[who]
                    if act in ("glance", "runglance"): reach = min(1, max(0, math.sin(math.pi * q) * 1.6 - 0.2))
                    if act in ("pickup", "drop"):
                        item = handling.get(n, (0, 0, None))[2]
                        in_hand = (q >= 0.5) == (act == "pickup")
                        bending = 0.3 < q < 0.65
                        items = tuple(set(items) - {item} | ({item} if in_hand else set()))
                        if not in_hand and item:
                            props.one(ImageDraw.Draw(im), item, x + face * 95, 618)
                        act = "kneel" if bending else "stand"
                    person(im, who, act, x, t + i * 0.8, face, items, mood, reach, lift if who == up_who else 0)
                    if "--labels" in sys.argv:
                        d.text((x, 235), who.upper(), font=FONT, anchor="mm", fill="white", stroke_width=3, stroke_fill="black")
                if place in ("street", "woods", "ruins", "river", "rooftop"):
                    r = random.Random(1)
                    for _ in range(50 if place == "woods" else 220):
                        x, y = r.randrange(W), (r.randrange(H) + t * 900) % H
                        d.line([(x, y), (x - 4, y + 18)], fill=(110, 130, 170))
                z = {"wide": 1.0, "medium": 1.15, "close": 1.6, "ots": 1.0, "detail": (objects.SPOT[subject][2] if subject in objects.SPOT else 2.3), "pov": 1.2}[shot] + 0.09 * q
                if shot in ("medium", "close") and any(v.get("arch") == "cabinet" for v in fx.values()): z = min(z, 1.1)   # room to see the closet
                cw, ch = W / z, H / z
                focus = (plan[0][3] if plan else 640) if shot == "close" else 700 if shot == "ots" else 640 + (math.sin(t * 3) * 14 if shot == "pov" else 0)
                left = min(max(focus - cw / 2, 0), W - cw)
                if shot == "detail": left = min(max((objects.SPOT[subject][0] if subject in objects.SPOT else table) - cw / 2, 0), W - cw)
                top = (min(max(objects.SPOT[subject][1] - ch / 2, 0), H - ch) if subject in objects.SPOT else H - ch - 90) if shot == "detail" else min(max(((470 if cast and cast[0][1] in ("kneel", "sit") else 350) if shot == "close" else 420) - ch / 2, 0), H - ch)
                left, top = max(0, min(left, W - cw)), max(0, min(top, H - ch))
                im = im.resize((W, H), Image.BICUBIC, box=(left, top, left + cw, top + ch))
                if shot == "ots": two_shot(im, cast, carried, t)
                if options:
                    behind = bg.copy(); choice_people(behind, pc, n, t)
                    im = choice_screen(behind, *options, t)          # panels sit on top, never hidden
                if card:
                    im = Image.new("RGB", (W, H), (4, 2, 5))
                    if card[0] == "rule":
                        c_ = ImageDraw.Draw(im); slam = 1 + 0.35 * max(0, 1 - t / 0.2)
                        c_.rectangle([0, 0, W, 14], fill=(220, 20, 34)); c_.rectangle([0, H - 14, W, H], fill=(220, 20, 34))
                        c_.text((W / 2, 150), f"RULE {rules}", font=FONT.font_variant(size=int(96 * slam)), anchor="mm", fill=(255, 40, 52))
                        rows = textwrap.wrap(card[1].upper(), 14 if tall else 22)
                        for k_, row in enumerate(rows[:4]):
                            c_.text((W / 2, 310 + k_ * 92), row, font=FONT.font_variant(size=60 if tall else 80), anchor="mm", fill="white")
                fade = min(1, (f + 1) / 10 if n == 0 or scenes[n - 1][0] != scenes[n][0] else 1, (frames - f) / 10 if n == len(scenes) - 1 or scenes[n + 1][0] != scenes[n][0] else 1)
                d = ImageDraw.Draw(im)
                if options and tall:
                    people = bg.copy(); choice_people(people, pc, n, t)
                    im = layout.choice_tall(people, bg, *options, t, FONT)
                elif not tall and not card and not options and shot != "close" and subject != "phone": im = layout.lift(im)
                spot = (720 if tall else None) if options else (640 if tall else 360) if card and card[0] == "black" else 635 if card and not tall else None
                if tall and not options:      # cards and choices keep the full width; scenes crop to the people
                    xs = [490, 790] if card else [(p_[3] + (p_[4] - p_[3]) * q - left) * z for p_ in plan]
                    if shot == "ots" and not options: xs = [250, 820]
                    im = layout.reframe(im, xs)
                if layout.S > 1: im = layout.hd(im)
                if timeline and not options: layout.caption_timed(im, timeline, t - 0.2, FONT, tall, spot)
                elif not options: layout.caption(im, text, (t - 0.2) / max(0.5, len(voice) / 24000), FONT, tall, spot)
                else: layout.caption(im, text, min(0.99, t / max(0.5, len(voice) / 24000)), FONT, tall, spot)
                label = clock.tick(1 / FPS, knocks.count(f))
                layout.hud(im, label, FONT, tall, clock.age)
                if fade < 1: im = im.point(lambda v: int(v * fade))
                p.stdin.write(im.tobytes())
            p.stdin.close()
            if p.wait(): sys.exit("ffmpeg failed")
            parts.append(f"file '{out}'")
            print(f"scene {n + 1}/{len(scenes)} done")
        Path(f"{tmp}/list.txt").write_text("\n".join(parts))
        norm = "loudnorm=I=%d:TP=-1.5:LRA=11" % (-26 if "--no-voice" in sys.argv else -14)     # without narration the effects stay quiet, so your voice can sit on top
        probe = subprocess.run([FF, "-f", "concat", "-safe", "0", "-i", f"{tmp}/list.txt", "-vn", "-af", norm + ":print_format=json",
                                "-f", "null", "-"], capture_output=True, text=True).stderr
        m_ = json.loads(probe[probe.rindex("{"):probe.rindex("}") + 1])
        norm += (f":measured_I={m_['input_i']}:measured_TP={m_['input_tp']}:measured_LRA={m_['input_lra']}"
                 f":measured_thresh={m_['input_thresh']}:offset={m_['target_offset']}:linear=true")
        subprocess.run([FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", f"{tmp}/list.txt",
                        "-c:v", "copy", "-af", norm + ",aresample=44100,volume=6dB,alimiter=limit=0.65:level=false:attack=2", "-ar", "44100", "-c:a", "aac", "-b:a", "192k", "stickman_video.mp4"], check=True)
    print("Saved stickman_video.mp4")

main()
