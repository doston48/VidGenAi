"""Procedural places for ANY location word. Known kinds get a fitting look; unknown words get their own palette and layout."""
import hashlib, random, re
from PIL import Image, ImageChops, ImageDraw, ImageFilter

W, H, INK = 1280, 720, (8, 4, 8)
KINDS = {  # word: (wall, floor, features)   *outdoor kinds use sky + features*
    "hospital": ((172, 192, 188), (116, 134, 134), "lights curtain bed monitor"), "school": ((190, 184, 146), (142, 122, 96), "lights lockers board"),
    "classroom": ((190, 184, 146), (142, 122, 96), "lights board lockers"), "office": ((184, 188, 200), (96, 98, 108), "lights cubicles windows"),
    "basement": ((66, 60, 58), (52, 48, 46), "bricks pipes smallwindow boxes"), "garage": ((104, 106, 114), (66, 68, 74), "pillars cars lines lights"),
    "parking": ((104, 106, 114), (66, 68, 74), "pillars cars lines lights"), "warehouse": ((84, 80, 82), (62, 56, 54), "beams boxes smallwindow broken"),
    "abandoned": ((78, 74, 76), (56, 50, 50), "broken smallwindow debris"), "factory": ((84, 80, 82), (62, 56, 54), "pipes beams boxes broken"),
    "church": ((120, 104, 96), (84, 70, 64), "arches candles"), "library": ((120, 92, 70), (88, 66, 52), "lights shelves"),
    "lab": ((176, 186, 196), (96, 106, 116), "lights windows panels"), "cave": ((60, 54, 64), (46, 42, 50), "stalactites debris"),
    "spaceship": ((54, 66, 86), (40, 48, 66), "panels lights windows"), "station": ((54, 66, 86), (40, 48, 66), "panels lights"),
    "subway": ((120, 124, 128), (70, 72, 76), "pillars lights lines"), "store": ((196, 176, 140), (120, 100, 80), "lights shelves"),
    "shop": ((196, 176, 140), (120, 100, 80), "lights shelves"), "bathroom": ((170, 196, 200), (120, 140, 146), "tiles lights"),
    "attic": ((92, 72, 58), (70, 54, 44), "beams boxes smallwindow"), "castle": ((84, 82, 90), (60, 58, 64), "bricks torches arches"),
    "dungeon": ((70, 68, 76), (50, 48, 54), "bricks torches"), "forest": ("sky", (22, 38, 30), "trees"), "jungle": ("sky", (22, 44, 28), "trees"),
    "park": ("sky", (34, 62, 40), "trees"), "garden": ("sky", (34, 62, 40), "trees"), "beach": ("sky", (176, 156, 112), "sea"), "desert": ("sky", (176, 140, 90), "dunes"),
    "mountain": ("sky", (70, 76, 84), "peaks"), "village": ("sky", (60, 74, 50), "houses"), "farm": ("sky", (84, 96, 52), "houses"), "cemetery": ("sky", (40, 52, 40), "tombs trees")}
INDOOR_RANDOM = "lights windows boxes pillars shelves bricks pipes curtain cubicles".split()

def render(place, variant=0):
    name = place.replace("_", " ")
    kind = next((k for k in KINDS if k in name), None)
    r = random.Random(hashlib.md5(f"{name}{variant}".encode()).hexdigest())
    if kind: wall, floor, feats = KINDS[kind]
    else:    # an unknown word still gets its own colours and a mix of features
        c = lambda lo, hi: tuple(r.randrange(lo, hi) for _ in range(3)); wall, floor, feats = c(70, 190), c(40, 110), " ".join(r.sample(INDOOR_RANDOM, 3))
    if variant: wall = tuple(max(0, min(255, v + r.randrange(-18, 18))) for v in (wall if wall != "sky" else (0, 0, 0)))  if wall != "sky" else wall
    im = Image.new("RGB", (W, H)); d = ImageDraw.Draw(im); hz = 470 if wall == "sky" else 500
    if wall == "sky":
        for y in range(hz): d.line([(0, y), (W, y)], fill=(24 + y // 8, 30 + y // 8, 62 + y // 6))
        d.ellipse([r.randrange(100, 1100), 60, r.randrange(1150, 1240), 150], fill=(222, 228, 240)) if variant % 2 == 0 else None
    else: d.rectangle([0, 0, W, hz], fill=wall); d.rectangle([0, 0, W, 50], fill=tuple(v // 2 for v in wall))
    d.rectangle([0, hz, W, H], fill=floor); d.rectangle([0, hz - 8, W, hz + 6], fill=tuple(max(0, v - 30) for v in (floor if wall == "sky" else wall)))
    dark = lambda c, n=30: tuple(max(0, v - n) for v in c)
    base = wall if wall != "sky" else floor
    def box(b, f, w=4): d.rounded_rectangle(b, 6, fill=f, outline=INK, width=w)
    for f in feats.split():
        o = r.randrange(-60, 60) if variant else 0
        if f == "lights":
            for x in range(160 + o, W, 300): d.rectangle([x, 22, x + 120, 40], fill=(250, 244, 210), outline=INK, width=3); d.polygon([(x + 10, 40), (x + 110, 40), (x + 190, 330), (x - 70, 330)], fill=dark(base, -14))
        elif f == "curtain": [d.rectangle([x, 120, x + 34, 480], fill=(120, 170, 160), outline=INK, width=3) for x in range(760 + o, 1120, 34)]
        elif f == "bed": box([140 + o, 380, 560 + o, 500], (226, 230, 236)); d.line([(140 + o, 350), (140 + o, 500)], fill=INK, width=8); box([160 + o, 340, 250 + o, 390], (250, 250, 250))
        elif f == "monitor": box([640 + o, 220, 740 + o, 300], (14, 24, 20)); d.line([(652 + o, 262), (680 + o, 262), (690 + o, 238), (702 + o, 280), (712 + o, 262), (728 + o, 262)], fill=(90, 240, 120), width=3)
        elif f == "lockers": [box([x, 140, x + 60, 500], (84, 110, 150), 3) for x in range(30 + o % 20, W, 64)]
        elif f == "board": box([360 + o, 120, 900 + o, 360], (26, 62, 46), 8); d.line([(400 + o, 200), (640 + o, 200)], fill=(230, 230, 230), width=4)
        elif f == "cubicles": [box([x, 250, x + 220, 500], dark(wall, 26)) for x in (100 + o, 500 + o, 900 + o)]
        elif f == "windows": [box([x, 110, x + 150, 360], (40, 60, 100), 6) for x in range(120 + o, W, 320)]
        elif f == "bricks": [d.line([(x + (y // 30 % 2) * 30, y), (x + (y // 30 % 2) * 30 + 56, y)], fill=dark(wall, 18), width=3) for y in range(60, 500, 30) for x in range(0, W, 60)]
        elif f == "pipes": [d.line([(0, y), (W, y)], fill=(110, 112, 120), width=14) for y in (80, 112)]; d.line([(400 + o, 80), (400 + o, 500)], fill=(110, 112, 120), width=14)
        elif f == "smallwindow": box([560 + o, 100, 720 + o, 190], (18, 24, 44), 6)
        elif f == "boxes": [box([x, 500 - h, x + 110, 520], (130, 98, 64)) for x, h in ((60 + o, 90), (190 + o, 140), (1040 + o, 110), (1140 + o, 160))]
        elif f == "pillars": [d.rectangle([x, 0, x + 90, hz + 10], fill=dark(wall, 16), outline=INK, width=4) for x in range(60 + o, W, 400)]
        elif f == "cars": [(box([x, 400, x + 260, 500], c, 5), box([x + 50, 350, x + 210, 410], c, 5)) for x, c in ((170 + o, (110, 60, 66)), (700 + o, (60, 80, 110)))]
        elif f == "lines": [d.polygon([(x, H), (x + 30, H), (x + 18, hz + 20), (x + 8, hz + 20)], fill=(220, 190, 60)) for x in range(100, W, 260)]
        elif f == "beams": [d.rectangle([0, y, W, y + 22], fill=dark(wall, 34)) for y in (60, 130)]
        elif f == "broken": d.polygon([(300 + o, 60), (420 + o, 160), (380 + o, 300), (470 + o, 420), (260 + o, 330), (330 + o, 180)], fill=(18, 14, 22), outline=INK)
        elif f == "debris": [d.polygon([(x, y), (x + 30, y - 14), (x + 50, y + 6)], fill=dark(floor, -14), outline=INK) for x, y in ((r.randrange(W), r.randrange(540, 700)) for _ in range(24))]
        elif f == "arches": [d.ellipse([x, 90, x + 160, 330], fill=dark(wall, 28), outline=INK, width=4) for x in range(100 + o, W, 300)]
        elif f == "candles": [(d.rectangle([x, 450, x + 12, 500], fill=(230, 224, 200)), d.ellipse([x - 3, 426, x + 15, 452], fill=(255, 190, 70))) for x in range(140 + o, W, 150)]
        elif f == "shelves": [(box([x, 110, x + 240, 500], (96, 66, 50), 4), [d.line([(x, y), (x + 240, y)], fill=INK, width=5) for y in range(190, 500, 80)]) for x in (80 + o, 520 + o, 960 + o)]
        elif f == "stalactites": [d.polygon([(x, 0), (x + 70, 0), (x + 35, r.randrange(80, 200))], fill=dark(wall, 20), outline=INK) for x in range(0, W, 90)]
        elif f == "panels": [box([x, 100, x + 180, 440], dark(wall, -8), 4) for x in range(40 + o, W, 220)]; [d.line([(x + 20, 140), (x + 160, 140)], fill=(90, 220, 255), width=5) for x in range(40 + o, W, 220)]
        elif f == "tiles": [d.line([(x, 0), (x, 500)], fill=dark(wall, 20), width=2) for x in range(0, W, 70)]; [d.line([(0, y), (W, y)], fill=dark(wall, 20), width=2) for y in range(0, 500, 70)]
        elif f == "torches": [(d.rectangle([x, 220, x + 10, 290], fill=(80, 54, 40)), d.polygon([(x - 8, 220), (x + 18, 220), (x + 5, 170)], fill=(255, 170, 60))) for x in (200 + o, 640 + o, 1060 + o)]
        elif f == "trees": [(d.rectangle([x, hz - 190, x + 28, hz + 20], fill=(54, 38, 30)), d.ellipse([x - 70, hz - 330, x + 100, hz - 90], fill=(20, 48, 34), outline=INK, width=3)) for x in range(40 + o, W, 190)]
        elif f == "sea": d.rectangle([0, hz - 90, W, hz], fill=(34, 70, 110)); [d.line([(x, y), (x + 60, y)], fill=(140, 180, 220), width=3) for x in range(0, W, 120) for y in (hz - 60, hz - 30)]
        elif f == "dunes": [d.ellipse([x, hz - 90, x + 520, hz + 130], fill=(196, 160, 104)) for x in (-80 + o, 520 + o, 1000 + o)]
        elif f == "peaks": [d.polygon([(x, hz), (x + 190, hz - r.randrange(180, 330)), (x + 380, hz)], fill=(86, 92, 108), outline=INK) for x in range(-100 + o, W, 300)]
        elif f == "houses": [(d.rectangle([x, hz - 130, x + 150, hz], fill=(120, 96, 76), outline=INK, width=4), d.polygon([(x - 12, hz - 130), (x + 75, hz - 200), (x + 162, hz - 130)], fill=(90, 54, 48), outline=INK)) for x in range(50 + o, W, 270)]
        elif f == "tombs": [d.rounded_rectangle([x, hz - 90, x + 70, hz + 10], 30, fill=(130, 134, 140), outline=INK, width=4) for x in range(100 + o, W, 190)]
    im = ImageChops.multiply(im, Image.new("L", (W, H), 255).convert("RGB")) if False else im
    edge = Image.new("L", (W, H), 105); ImageDraw.Draw(edge).ellipse([-120, -150, W + 120, H + 150], fill=255)
    return ImageChops.multiply(im, edge.filter(ImageFilter.GaussianBlur(120)).convert("RGB"))
