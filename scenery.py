"""A wide object catalog. Add your own words in objects_extra.json: {"wardrobe": ["cabinet", 190]}.
Unknown objects that a story clearly introduces are drawn as a labelled crate instead of being ignored."""
import json, re
from pathlib import Path
from PIL import ImageDraw, ImageFont as F

INK = (8, 4, 8)
CATALOG = {  # word: (archetype, width)
    "closet": ("cabinet", 260), "wardrobe": ("cabinet", 260), "cupboard": ("cabinet", 170), "cabinet": ("cabinet", 170), "locker": ("cabinet", 120),
    "dresser": ("chest", 210), "drawers": ("chest", 210), "chest": ("chest", 190), "shelf": ("shelf", 230), "shelves": ("shelf", 230), "bookshelf": ("shelf", 230), "bookcase": ("shelf", 230),
    "bed": ("bed", 300), "couch": ("seat", 270), "sofa": ("seat", 270), "chair": ("seat", 110), "bench": ("seat", 240), "stool": ("seat", 80), "desk": ("desk", 250), "toilet": ("seat", 90),
    "lamp": ("lamp", 70), "streetlight": ("lamp", 70), "lantern": ("lamp", 60), "lightbulb": ("lamp", 50),
    "mirror": ("frame", 130), "painting": ("frame", 160), "picture": ("frame", 130), "photograph": ("frame", 100), "photo": ("frame", 100), "poster": ("frame", 130), "portrait": ("frame", 120), "note": ("frame", 90), "letter": ("frame", 90), "map": ("frame", 140),
    "sign": ("sign", 150), "tv": ("tv", 200), "television": ("tv", 200), "fridge": ("fridge", 150), "refrigerator": ("fridge", 150),
    "car": ("vehicle", 340), "van": ("vehicle", 370), "truck": ("vehicle", 390), "tree": ("tree", 200), "fence": ("fence", 330), "dumpster": ("bin", 240), "bin": ("bin", 110), "crate": ("bin", 120), "box": ("bin", 120), "suitcase": ("bin", 120), "barrel": ("bin", 100),
    "sink": ("sink", 150), "bathtub": ("tub", 300), "garage": ("garage", 320), "gate": ("fence", 200),
    "knife": ("tool", 90), "axe": ("tool", 110), "bat": ("tool", 120), "crowbar": ("tool", 120), "shovel": ("tool", 120), "hammer": ("tool", 100)}
try: CATALOG.update({k: tuple(v) for k, v in json.loads(Path("objects_extra.json").read_text()).items()})
except (OSError, ValueError): pass
WALL = {"frame"}                                    # hangs on a wall; everything else stands on the floor
KNOWN = {"window", "door", "clock", "elevator", "stairs", "handprint", "phone", "candle", "flashlight", "backpack", "radio", "key", "bottle", "beans", "wrapper", "glass", "blood"}
SKIP = set("time night day morning moment way sound voice thing something someone anything nothing silence dark darkness light shadow air room hall hallway floor wall ceiling street world story rule rules name face hand hands arm eyes head body smell noise feeling sense idea reason answer plan truth fear one two three half end side corner edge inside".split())
TRIGGER = r"(?:saw|sees|found|finds|noticed|notices|spotted|picked up|picks up|held|holds|carried|carries|opens?|opened|there (?:was|were|is|are)(?: also)?)"

def find(text):
    """Objects in a sentence: [(word, archetype, width, is_fallback)]."""
    out, seen = [], set()
    for word, (arch, w) in CATALOG.items():
        if re.search(rf"\b{word}\b", text): out.append((word, arch, w, False)); seen.add(word)
    for m in re.finditer(rf"\b{TRIGGER} (?:the|a|an|his|her|my|your|their) (?:[a-z]+ )?([a-z]{{3,}})\b", text):
        n = m[1]
        if n in seen or n in KNOWN or n in SKIP or n in CATALOG or re.search(r"(?:ing|ness|tion|ment|ity|ly|ed)$", n): continue
        if n in ("she", "her", "his", "him", "they", "them", "its") or len(out) > 3: continue
        out.append((n, "crate", 130, True)); seen.add(n)
    return out

def draw(d, x, base, w, arch, o, t, label="", glow=0):
    """Draw one object. x = centre, base = floor line, w = width, o = how open (0-1)."""
    def box(b, fill, r=6, wd=5): d.rounded_rectangle(b, r, fill=fill, outline=INK, width=wd)
    h = {"cabinet": 385, "chest": 190, "shelf": 330, "bed": 130, "seat": 120, "desk": 150, "lamp": 330, "tv": 150, "fridge": 380,
         "vehicle": 150, "tree": 400, "fence": 180, "bin": 140, "sink": 170, "tub": 120, "garage": 330, "tool": 22, "crate": 110, "sign": 330}.get(arch, 130)
    x0, x1, top = x - w // 2, x + w // 2, base - h
    d.ellipse([x0 - 6, base - 12, x1 + 6, base + 14], fill=(8, 5, 10))
    if arch == "cabinet":
        d.rounded_rectangle([x0, top, x1, base], 8, fill=(92, 62, 48), outline=(60, 44, 40), width=2)     # thin, soft edge
        if o:
            d.rectangle([x0 + 12, top + 12, x1 - 12, base - 12], fill=(38, 30, 44)); d.line([(x0 + 16, top + 60), (x1 - 16, top + 60)], fill=(170, 170, 180), width=7)
            for i, c in enumerate(((150, 50, 56), (60, 90, 130), (190, 150, 70), (80, 120, 90), (120, 70, 130))): d.polygon([(x0 + 50 + i * 40, top + 60), (x0 + 28 + i * 40, top + 76), (x0 + 28 + i * 40, top + 210), (x0 + 72 + i * 40, top + 210), (x0 + 72 + i * 40, top + 76)], fill=c, outline=INK)
            d.line([(x0 + 12, base - 110), (x1 - 12, base - 110)], fill=INK, width=6); d.polygon([(x0 + 12, top + 12), (x0 + 12 + (w // 2 - 12) * (1 - .7 * o), top + 26), (x0 + 12 + (w // 2 - 12) * (1 - .7 * o), base - 26), (x0 + 12, base - 12)], fill=(120, 80, 60), outline=INK)
        else:
            for a, b in ((x0 + 12, x - 4), (x + 4, x1 - 12)): box([a, top + 14, b, base - 14], (108, 74, 56), 4, 2); [d.line([(a + 14, y_), (b - 14, y_)], fill=(80, 54, 40), width=4) for y_ in range(top + 60, base - 40, 24)]
            for hx in (x - 14, x + 14): d.ellipse([hx - 5, top + h // 2 - 5, hx + 5, top + h // 2 + 5], fill=(255, 190, 80))
    elif arch in ("chest", "desk"):
        box([x0, top, x1, base], (96, 66, 52), 6, 6); box([x0 - 6, top - 8, x1 + 6, top + 10], (130, 92, 70), 4, 5)
        for i in range(3 if arch == "chest" else 1): box([x0 + 12, top + 24 + i * 52, x1 - 12, top + 66 + i * 52], (110, 76, 58), 4, 4)
    elif arch == "shelf":
        box([x0, top, x1, base], (92, 64, 50), 4, 6)
        for i in range(1, 4): d.line([(x0, top + i * h // 4), (x1, top + i * h // 4)], fill=INK, width=6)
        for i, c in enumerate(((150, 50, 50), (60, 90, 120), (190, 150, 60), (70, 110, 80))):
            d.rectangle([x0 + 14 + i * 40, top + h // 4 - 52, x0 + 40 + i * 40, top + h // 4 - 4], fill=c, outline=INK, width=3)
    elif arch == "bed":
        box([x0, top + 30, x1, base - 30], (66, 80, 120), 14, 6); box([x0, top, x0 + 30, base], (74, 52, 46), 6, 5); box([x0 + 40, top + 14, x0 + 120, top + 58], (170, 176, 196), 18, 4)
    elif arch == "seat":
        box([x0, top + 40, x1, base - 30], (92, 54, 60), 16, 6); box([x0, top, x1, top + 60], (110, 66, 72), 16, 6)
        for fx in (x0 + 8, x1 - 26): d.rectangle([fx, base - 34, fx + 18, base], fill=(50, 34, 30), outline=INK, width=3)
    elif arch == "lamp":
        d.line([(x, top + 40), (x, base)], fill=INK, width=12); d.polygon([(x - 30, top + 50), (x + 30, top + 50), (x + 18, top), (x - 18, top)], fill=(255, 214, 140), outline=INK)
    elif arch == "tv":
        box([x0, top, x1, base - 40], (14, 14, 20), 6, 7); box([x - 40, base - 40, x + 40, base - 20], (30, 30, 38), 4, 4); d.rectangle([x0 + 12, top + 12, x1 - 12, base - 52], fill=(34 + glow, 44 + glow, 60 + glow))
    elif arch == "fridge":
        box([x0, top, x1, base], (190, 198, 206), 14, 6); d.line([(x0, top + 140), (x1, top + 140)], fill=INK, width=5); d.line([(x1 - 24, top + 30), (x1 - 24, top + 100)], fill=INK, width=6)
    elif arch == "vehicle":
        box([x0, top + 60, x1, base - 20], (110, 52, 58), 18, 6); box([x0 + w // 5, top, x1 - w // 5, top + 70], (130, 66, 72), 22, 6)
        d.rectangle([x0 + w // 5 + 14, top + 12, x1 - w // 5 - 14, top + 58], fill=(24, 34, 58), outline=INK, width=3)
        for cx_ in (x0 + 66, x1 - 66): d.ellipse([cx_ - 32, base - 62, cx_ + 32, base + 2], fill=(10, 8, 12), outline=INK, width=4)
    elif arch == "tree":
        d.rectangle([x - 18, top + 200, x + 18, base], fill=(70, 46, 36), outline=INK, width=5); d.ellipse([x - 100, top, x + 100, top + 260], fill=(26, 52, 40), outline=INK, width=6)
    elif arch == "fence":
        for fx in range(x0, x1, 38): d.polygon([(fx, base), (fx, top + 20), (fx + 15, top), (fx + 30, top + 20), (fx + 30, base)], fill=(86, 62, 48), outline=INK)
        d.line([(x0, top + 60), (x1, top + 60)], fill=INK, width=7)
    elif arch in ("bin", "crate"):
        box([x0, top, x1, base], (64, 92, 76) if arch == "bin" else (116, 84, 54), 6, 6)
        if arch == "bin": box([x0 - 6, top - 12, x1 + 6, top + 8], (50, 76, 62), 4, 5)
        else: d.line([(x0, top), (x1, base)], fill=INK, width=4); d.line([(x0, base), (x1, top)], fill=INK, width=4)
        if label: d.rounded_rectangle([x - 52, top + 36, x + 52, top + 74], 5, fill=(236, 230, 208), outline=INK, width=3); d.text((x, top + 55), label[:10].upper(), fill=INK, anchor="mm", font=F.load_default(size=22))
    elif arch == "sink": box([x0, top + 60, x1, base], (96, 70, 58), 6, 5); box([x0 - 6, top + 40, x1 + 6, top + 66], (200, 204, 210), 8, 5); d.line([(x, top + 40), (x, top)], fill=INK, width=8)
    elif arch == "tub": box([x0, top, x1, base - 10], (222, 226, 232), 40, 6)
    elif arch == "garage": box([x0, top, x1, base], (126, 128, 140), 4, 6); [d.line([(x0, top + i * 40), (x1, top + i * 40)], fill=INK, width=4) for i in range(1, 8)]
    elif arch == "sign":
        d.line([(x, top + 80), (x, base)], fill=INK, width=12); box([x0, top, x1, top + 100], (206, 170, 70), 8, 6)
        if label: d.text((x, top + 50), label[:9].upper(), fill=INK, anchor="mm", font=F.load_default(size=26))
    elif arch == "tool": d.line([(x0, base - 6), (x1, base - 16)], fill=(90, 70, 56), width=14); d.rectangle([x1 - 30, base - 30, x1, base - 6], fill=(150, 154, 164), outline=INK, width=3)
    else: box([x0, top, x1, base], (110, 100, 90), 8, 5)

def frame(d, x, y, w, kind, label=""):
    """Wall-hung things: mirrors, paintings, notes, photographs, posters."""
    h = int(w * 1.25) if kind == "mirror" else int(w * .8)
    d.rounded_rectangle([x - w // 2, y - h // 2, x + w // 2, y + h // 2], 6, fill=(104, 78, 54), outline=INK, width=6)
    inner = [x - w // 2 + 10, y - h // 2 + 10, x + w // 2 - 10, y + h // 2 - 10]
    if kind == "mirror": d.rectangle(inner, fill=(150, 176, 196)); d.line([(inner[0] + 14, inner[3] - 14), (inner[2] - 20, inner[1] + 20)], fill=(210, 230, 240), width=6)
    elif kind in ("note", "letter"):
        d.rectangle([x - w // 2, y - h // 2, x + w // 2, y + h // 2], fill=(232, 226, 200), outline=INK, width=4)
        for i in range(4): d.line([(x - w // 2 + 12, y - h // 2 + 18 + i * 14), (x + w // 2 - 12 - i * 8, y - h // 2 + 18 + i * 14)], fill=(90, 80, 70), width=3)
    else: d.rectangle(inner, fill=(76, 98, 110)); d.polygon([(inner[0], inner[3]), (x - 6, y), (inner[2], inner[3])], fill=(44, 64, 70))
