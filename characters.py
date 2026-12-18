"""Layered character art. figure() returns a 600x700 RGBA drawing with the feet at (300, 640)."""
import math
from PIL import Image, ImageChops, ImageDraw

INK, SKIN, SHADE = (8, 4, 8), (214, 196, 206), (168, 132, 156)
LOOK = {
    "me":       dict(hair=(30, 20, 28), style="spiky", top=(40, 28, 38), pants=(24, 18, 28), strap=(112, 40, 36), scratch=True),
    "june":     dict(hair=(82, 30, 30), style="bun", top=(82, 40, 40), pants=(36, 28, 40), scarf=(40, 36, 54), blood=True),
    "old":      dict(hair=(150, 146, 156), style="short", top=(62, 66, 60), pants=(40, 36, 36), beard=True),
    "neighbor": dict(hair=(112, 78, 46), style="side", top=(48, 70, 62), pants=(30, 34, 44), glasses=True),
}
#            eye height, inner-brow drop, brow lift, mouth, head drop, shake, extras
EXPR = {"calm": (30, 4, 0, "flat", 0, 0, ""), "neutral": (30, 2, 0, "flat", 0, 0, ""), "serious": (26, 12, 0, "flat", 0, 0, ""), "happy": (26, -4, 6, "smile", -4, 0, ""), "smiling": (22, -2, 4, "smile", 0, 0, ""),
        "laughing": (5, -6, 8, "laugh", -6, 1, ""), "sad": (24, -24, 0, "frown", 16, 0, ""), "crying": (20, -26, 0, "cry", 20, 1, "tears"),
        "angry": (22, 30, 0, "snarl", 0, 1, ""), "fear": (34, -18, 14, "open_small", 0, 2, ""), "terrified": (42, -26, 28, "open_big", -6, 4, "sweat"),
        "panic": (38, -22, 20, "open_big", 0, 3, "sweat"), "worried": (28, -18, 10, "wavy", 6, 0, ""), "nervous": (28, -10, 8, "wavy", 4, 2, "sweat"),
        "confused": (30, 0, 6, "squig", 0, 0, "lopsided"), "shock": (42, -4, 26, "o_big", -4, 1, ""), "surprised": (36, -4, 20, "o_small", -2, 0, ""),
        "suspicious": (13, 18, 0, "flat", 0, 0, "side"), "exhausted": (11, -14, 0, "frown_small", 24, 0, "bags")}
ALIAS = {"scared": "fear", "shocked": "shock", "smile": "smiling", "laugh": "laughing", "cry": "crying", "tired": "exhausted", "afraid": "fear"}
LOOK["shade"] = dict(hair=(10, 10, 12), style="short", top=(14, 12, 16), pants=(10, 10, 12))
MOODS = tuple(EXPR) + tuple(ALIAS)

def shade(t, face):
    """A tall, thin black figure: too-long arms, a pale face, hollow eyes and a stitched grin."""
    im = Image.new("RGBA", (600, 700)); d = ImageDraw.Draw(im); K = (10, 8, 12); sway = math.sin(t * 1.3) * 7; cx = 300 + sway
    for s in (-1, 1): d.line([(cx + s * 18, 430), (cx + s * 22, 628)], fill=K, width=22); d.ellipse([cx + s * 22 - 24 + face * 8, 616, cx + s * 22 + 24 + face * 8, 640], fill=K)
    d.polygon([(cx - 44, 170), (cx + 44, 170), (cx + 62, 480), (cx - 62, 480)], fill=K)
    for s in (-1, 1):
        hx_ = cx + s * 92 + math.sin(t * 1.7 + s) * 9
        d.line([(cx + s * 44, 190), (cx + s * 86, 380), (hx_, 570)], fill=K, width=15, joint="curve")
        for k in (-12, -4, 4, 12): d.line([(hx_ + k * .5, 566), (hx_ + k * 1.3, 618 + abs(k) * 2)], fill=K, width=5)
    hx, hy = cx + face * 8 + sway * .5, 104
    d.ellipse([hx - 64, hy - 92, hx + 64, hy + 92], fill=(226, 226, 232), outline=K, width=7)
    for s in (-1, 1):
        d.ellipse([hx + s * 28 - 18, hy - 44, hx + s * 28 + 18, hy + 26], fill=K); d.ellipse([hx + s * 28 - 3, hy - 30, hx + s * 28 + 3, hy - 22], fill=(240, 240, 246))
    d.arc([hx - 48, hy + 6, hx + 48, hy + 76], 8, 172, fill=K, width=6)
    for k in range(-40, 41, 16): ya = hy + 41 + 35 * math.sqrt(max(0, 1 - (k / 48) ** 2)); d.line([(hx + k, ya - 9), (hx + k, ya + 9)], fill=K, width=4)
    alpha = im.getchannel("A"); rim = ImageChops.subtract(alpha, ImageChops.offset(alpha, -11, 5)).point(lambda v: 255 if v > 200 else 0)
    im.paste((255, 52, 62), (0, 0), rim)
    return im

def figure(who, act, t, face=1, items=(), mood=None, reach=1.0):
    if who == "shade": return shade(t, face)
    c = LOOK[who]
    im = Image.new("RGBA", (600, 700)); d = ImageDraw.Draw(im)
    mood = ALIAS.get(mood, mood)
    mood = mood or {"scared": "fear", "run": "panic", "back": "shock", "point": "angry", "grab": "angry"}.get(act, "calm")
    sw = math.sin(t * (11 if act in ("run", "chase", "runglance") else 6)) if act in ("walk", "run", "chase", "runglance") else 0
    E = EXPR.get(mood, EXPR["calm"])
    cx = 300 + math.sin(t * 40) * max(E[5], 3 if act == "scared" else 0) * 1.1
    y = 300 + {"sit": 125, "kneel": 100}.get(act, 0) + math.sin(t * 2.2) * 4
    lean = {"runglance": 50, "chase": 60, "run": 50, "reach": 22, "kneel": 35, "back": -40, "walk": 10, "grab": 20}.get(act, 0) * face
    def P(pts, fill): d.polygon(pts, fill=fill); d.line(pts + [pts[0]], fill=INK, width=7, joint="curve")
    def tube(pts, col, w):
        for colour, width in ((INK, w + 14), (col, w)):
            d.line(pts, fill=colour, width=width, joint="curve")
            for px, py in pts: d.ellipse([px - width / 2, py - width / 2, px + width / 2, py + width / 2], fill=colour)
    nx, hip = cx + lean * .7, y + 150
    turn = reach if act in ("glance", "runglance") else 0     # 0 = facing forward, 1 = looking back
    hx, hy = cx + lean * (1 - turn) + math.sin(t * 1.1) * 4, y - 105 + E[4]
    FLOOR = 640                                          # every pose is built from this line
    for s in (-1, 1):                                   # legs and boots
        if act == "sit":                                # cross-legged on the floor
            knee, foot = (cx + s * 120, hip + 24), (cx - s * 22, FLOOR - 26)
        elif act == "kneel":
            knee, foot = (cx + s * 62, FLOOR - 30), (cx + s * 36 - face * 85, FLOOR - 24)
        else:
            step = s * sw * (115 if act in ("run", "chase", "runglance") else 70)
            lift = max(0, s * sw) * (40 if act in ("run", "chase", "runglance") else 22)
            knee, foot = (cx + s * 26 + step * .5, hip + 82 - lift * .6), (cx + s * 38 + step, FLOOR - 26 - lift)
        tube([(cx + s * 24, hip - 10), knee, foot], c["pants"], 34)
        d.rounded_rectangle([foot[0] - 36 + face * 6, foot[1] - 8, foot[0] + 36 + face * 6, foot[1] + 26], 16,
                            fill=(190, 100, 36) if who == "me" else (58, 34, 30), outline=INK, width=7)
    if c["style"] == "bun":                             # hair behind the head
        d.ellipse([hx - face * 150 - 65, hy - 165, hx - face * 150 + 65, hy - 45], fill=c["hair"], outline=INK, width=8)
        P([(hx - 135, hy - 40), (hx - 165, hy + 110), (hx - 90, hy + 85), (hx, hy + 120), (hx + 90, hy + 85), (hx + 165, hy + 110), (hx + 135, hy - 40)], c["hair"])
    if "strap" in c: d.rounded_rectangle([nx - face * 115 - 45, y, nx - face * 115 + 45, y + 135], 30, fill=(70, 30, 32), outline=INK, width=8)
    P([(nx - 52, y - 5), (nx + 52, y - 5), (nx + 88, y + 45), (cx + 68, hip + 12), (cx - 68, hip + 12), (nx - 88, y + 45)], c["top"])
    d.line([(nx, y + 40), (cx, hip)], fill=INK, width=5)
    if "strap" in c:
        for s in (-1, 1): d.line([(nx + s * 45, y), (cx + s * 55, y + 120)], fill=c["strap"], width=18)
    hands = []
    for s in (-1, 1):                                   # arms and hands
        front = s == face
        el, hand = (nx + s * 108, y + 100), (nx + s * 100 - s * sw * 55, y + 180)
        if act in ("run", "runglance"): el, hand = (nx + s * 105, y + 80), (nx + s * (95 + 55 * sw), y + 30)
        elif act == "chase": el, hand = (nx + face * 80 + s * 40, y + 70 + s * 15), (nx + face * 185 + s * 20, y + 40 + s * 30)
        if turn and not front:             # trailing arm swings back with the shoulders
            el, hand = (el[0] - face * 40 * turn, el[1] - 40 * turn), (hand[0] - face * 90 * turn, hand[1] - 75 * turn)
        if act == "scared": el, hand = (nx + s * 125, y + 85), (nx + s * 75, y + 5)
        elif act == "back": el, hand = (nx + s * 130, y + 50), (nx + s * 170, y)
        elif act == "point" and front: el, hand = (nx + s * 135, y + 50), (nx + s * 245, y + 15)
        elif act == "grab" and front:      # arm extends to shoulder height
            el = (el[0] + (nx + s * 130 - el[0]) * reach, el[1] + (y + 65 - el[1]) * reach)
            hand = (hand[0] + (nx + s * 225 - hand[0]) * reach, hand[1] + (y + 30 - hand[1]) * reach)
        elif act == "reach" and front: el, hand = (nx + s * 130, y + 85), (nx + s * 225, y + 65)
        elif act == "kneel" and front: el, hand = (nx + s * 130, y + 120), (nx + s * 160, 600)
        elif act == "phone": el, hand = (nx + s * 115, y + 110), (nx + s * 28, y + 75)
        tube([(nx + s * 66, y + 28), el, hand], c["top"], 42)
        tube([hand, (hand[0] + s * 6, hand[1] + 6)], SKIN, 34); hands.append(hand)
        if s == 1 and "bandage" in items:
            m = ((nx + s * 66 + el[0]) / 2, (y + 28 + el[1]) / 2)
            tube([(m[0] - 8, m[1] - 8), (m[0] + 8, m[1] + 8)], (214, 204, 190), 44); d.ellipse([m[0] - 10, m[1] - 8, m[0] + 10, m[1] + 8], fill=(130, 16, 24))
    px, py = hands[0]
    if "flashlight" in items:
        d.polygon([(px, py), (px - 170, py - 60), (px - 170, py + 70)], fill=(255, 225, 150, 70)); tube([(px - 40, py), (px + 15, py)], (70, 70, 84), 22)
    if "beans" in items: d.rounded_rectangle([px - 24, py - 40, px + 24, py + 18], 8, fill=(176, 52, 40), outline=INK, width=7)
    if "bottle" in items: tube([(px, py - 45), (px, py + 15)], (90, 140, 180), 32)
    if "key" in items: tube([(px, py), (px, py + 45)], (220, 170, 50), 10)
    if "radio" in items: tube([(px, py - 35), (px, py + 25)], (62, 82, 62), 40); d.line([(px + 10, py - 50), (px + 28, py - 105)], fill=INK, width=8)
    if act == "phone": d.rounded_rectangle([nx - 38, y + 25, nx + 38, y + 112], 9, fill=(150, 215, 255), outline=INK, width=7)
    if c["style"] == "spiky" or "scarf" in c:           # hood or scarf collar
        col = c.get("scarf", (52, 36, 48))
        P([(nx - 95, y - 5), (nx - 40, y - 30), (nx + 40, y - 30), (nx + 95, y - 5), (nx + 45, y + 45), (nx, y + 25), (nx - 45, y + 45)], col)
    d.ellipse([hx - 122, hy - 118, hx + 122, hy + 112], fill=SKIN, outline=INK, width=9)
    d.chord([hx - 115, hy - 112, hx + 115, hy + 106], 100 if face > 0 else -20, 200 if face > 0 else 80, fill=SHADE)
    if act != "look":                                   # face
        gx = hx + face * (22 - 80 * turn)
        eh, brow_in, lift, mouth, _, _, extra = E
        if t % 3.7 < 0.13: eh = 4
        for s_ in (-1, 1):
            ex = gx + s_ * 44
            e_h = eh * (0.8 if extra == "lopsided" and s_ > 0 else 1)
            cy = hy + 22; hh = 8 + e_h * .3
            d.ellipse([ex - 16, cy - hh, ex + 16, cy + hh], fill=(255, 255, 255), outline=INK, width=3)
            if e_h > 7:
                pr = min(8, hh * .7); px_ = ex + face * 5; d.ellipse([px_ - pr, cy - pr, px_ + pr, cy + pr], fill=(60, 40, 34)); d.ellipse([px_ - pr * .55, cy - pr * .7, px_ - pr * .1, cy - pr * .25], fill=(255, 255, 255))
            if mood in ("exhausted", "suspicious"): d.rectangle([ex - 19, hy + 22 - 8 - e_h * .3 - 2, ex + 19, hy + 22 - (8 + e_h * .3) * .2], fill=SKIN if mood == "suspicious" else SHADE)
            bi = brow_in + (18 if extra == "lopsided" and s_ > 0 else 0)
            d.line([(ex + s_ * 34, hy - 38 - lift), (ex - s_ * 22, hy - 38 - lift + bi)], fill=INK, width=13)
            if extra == "bags": d.arc([ex - 20, hy + 10, ex + 20, hy + 40], 20, 160, fill=(120, 90, 120), width=5)
        my = hy + 66; x0 = gx
        if mouth in ("smile", "laugh"):
            d.chord([x0 - 36, my - 22, x0 + 36, my + (36 if mouth == "laugh" else 20)], 0, 180, fill=(80, 8, 20) if mouth == "laugh" else None, outline=INK, width=8)
        elif mouth in ("frown", "frown_small", "cry"):
            w_ = 20 if mouth == "frown_small" else 30
            d.arc([x0 - w_, my, x0 + w_, my + 34], 200, 340, fill=INK, width=9)
            if mouth == "cry": d.ellipse([x0 - 14, my + 4, x0 + 14, my + 26], fill=(80, 8, 20))
        elif mouth == "snarl": d.polygon([(x0 - 34, my - 4), (x0 + 34, my - 4), (x0 + 24, my + 20), (x0 - 24, my + 20)], fill=(80, 8, 20), outline=INK)
        elif mouth in ("open_small", "open_big", "o_big", "o_small"):
            w_, h_ = {"open_small": (16, 22), "open_big": (22, 30), "o_big": (17, 26), "o_small": (11, 15)}[mouth]
            d.ellipse([x0 - w_, my - 8, x0 + w_, my - 8 + 2 * h_ * .8], fill=(80, 8, 20), outline=INK, width=6)
        elif mouth in ("wavy", "squig"):
            pts = [(x0 - 30 + i * 10, my + (7 if i % 2 else -7)) for i in range(7)]; d.line(pts, fill=INK, width=8)
        elif extra == "side": d.line([(x0 - 22, my), (x0 + 14, my - 4)], fill=INK, width=9)
        else: d.line([(x0 - 22, my), (x0 + 22, my - 2)], fill=INK, width=9)       # neutral by default, never a smile
        if extra == "tears":
            for s_ in (-1, 1): d.polygon([(gx + s_ * 52, hy + 40), (gx + s_ * 62, hy + 64), (gx + s_ * 46, hy + 66)], fill=(140, 190, 240))
        if extra == "sweat": d.polygon([(hx + 100, hy - 60), (hx + 114, hy - 30), (hx + 90, hy - 30)], fill=(140, 190, 240), outline=INK)
        if c.get("scratch"):
            for a in (-1, 1): d.line([(gx + 66, hy + 38 + a * 12), (gx + 90, hy + 38 - a * 12)], fill=(120, 20, 30), width=6)
        if c.get("glasses"):
            for s in (-1, 1): d.ellipse([gx + s * 44 - 38, hy - 30, gx + s * 44 + 38, hy + 46], outline=(40, 30, 40), width=8)
    if c.get("beard"): P([(hx - 75, hy + 55), (hx, hy + 85), (hx + 75, hy + 55), (hx + 40, hy + 135), (hx, hy + 150), (hx - 40, hy + 135)], c["hair"])
    H = lambda pts: P([(hx + a, hy + b) for a, b in pts], c["hair"])   # front hair, strand by strand
    if act == "look": d.ellipse([hx - 125, hy - 125, hx + 125, hy + 95], fill=c["hair"], outline=INK, width=8)
    if c["style"] == "spiky":
        H([(-130, 40), (-160, -60), (-118, -52), (-145, -132), (-78, -112), (-70, -175), (-10, -130), (38, -180), (55, -125), (128, -150), (112, -90), (160, -60), (115, -48), (128, 30), (88, -20), (70, -58), (40, -20), (20, -70), (-30, -5), (-35, -62), (-95, 10), (-92, -35)])
    elif c["style"] == "bun":
        H([(-128, 55), (-135, -60), (-70, -128), (30, -138), (115, -90), (138, 60), (95, -5), (70, -62), (15, -92), (-35, -45), (-62, -80), (-100, -20)])
        for s in (-1, 1): tube([(hx + s * 100, hy - 40), (hx + s * 128, hy + 40), (hx + s * 108, hy + 120)], c["hair"], 12)
    elif c["style"] == "side": H([(-122, -5), (-115, -88), (-40, -140), (70, -132), (132, -70), (122, -5), (80, -75), (-10, -45), (10, -90), (-80, -30)])
    else: H([(-120, -20), (-100, -95), (0, -135), (100, -95), (120, -20), (75, -78), (0, -92), (-75, -78)])
    if c.get("blood"):
        for a, b, r in ((55, 150, 8), (78, 172, 5), (40, 190, 4), (-60, 120, 5)): d.ellipse([nx + a - r, y + b - r, nx + a + r, y + b + r], fill=(130, 12, 24))
    alpha = im.getchannel("A")                          # red rim light from the right, soft shadow on the left
    shadow = Image.linear_gradient("L").rotate(-90).resize(im.size).point(lambda v: 255 - v // 3)
    lit = ImageChops.multiply(im.convert("RGB"), Image.merge("RGB", (shadow,) * 3))
    rim = ImageChops.subtract(alpha, ImageChops.offset(alpha, -11, 5)).point(lambda v: 255 if v > 200 else 0)
    lit.paste((255, 52, 62), (0, 0), rim)
    lit.putalpha(alpha)
    return lit

def paste(im, art, x, base, k):
    small = art.resize((int(600 * k), int(700 * k)), Image.LANCZOS)
    im.paste(small, (int(x - 300 * k), int(base - 640 * k)), small)

def two_shot(im, cast, carried, t):
    """Over-the-shoulder: others behind, 'me' large in front, a grabbing hand on top."""
    for (who, act, mood), items in list(zip(cast, carried))[:1]:
        paste(im, figure(who, act, t + 1, -1, items, mood), 640, 960, 1.12)
    paste(im, figure("me", "stand", t, 1, (), "angry"), 250, 1080, 1.4)
    if cast and cast[0][1] == "grab":
        d = ImageDraw.Draw(im); y = 600 + math.sin(t * 2.2) * 5
        for col, w in ((INK, 66), (cast and LOOK[cast[0][0]]["top"], 50)):
            d.line([(560, y + 70), (430, y + 20), (360, y - 5)], fill=col, width=w, joint="curve")
        d.ellipse([300, y - 38, 375, y + 20], fill=SKIN, outline=INK, width=7)
        for i in range(3): d.line([(305, y - 20 + i * 14), (335, y - 16 + i * 14)], fill=INK, width=4)
