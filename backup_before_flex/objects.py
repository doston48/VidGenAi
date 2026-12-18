"""Things the narration mentions that must be visible: elevator, door, window, clock, handprint, stairs, phone."""
import math, re
import scenery
from PIL import ImageDraw, ImageFont as F

INK, WARM = (8, 4, 8), (255, 176, 80)
PATTERNS = {"elevator": r"\belevators?\b|\blifts?\b", "stairs": r"\bstair(?:s|case|well)\b", "clock": r"\bclock\b",
            "handprint": r"hand ?prints?|bloody hand", "window": r"\bwindows?\b", "door": r"\bdoors?\b", "phone": r"\b(?:phone|cellphone)\b"}
NOUN = {"handprint": "hand ?print", "stairs": "stair", "phone": "(?:cell)?phone"}
ON = r"(?:on|against|across|over|onto) (?:the |a |his |her )?(window|glass|door|mirror|wall)"
BUILTIN = {"bedroom": [(60, 580)], "room": [(60, 580)]}
SPOT = {"elevator": (640, 310, 2.0), "stairs": (170, 440, 1.6), "clock": (640, 150, 2.9), "handprint": (380, 245, 2.3), "generic": (640, 380, 1.6),
        "window": (280, 330, 1.8), "door": (200, 410, 1.7), "phone": (640, 360, 1.0)}
NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
MINUTES = {"fifteen": 15, "seventeen": 17, "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45, "fifty": 50, "oh five": 5, "ten": 10, "twelve": 12}

def read_time(text):
    m = re.search(r"\b(\d{1,2}):(\d\d)\b", text)
    if m: return int(m[1]) % 12 or 12, int(m[2])
    if "midnight" in text: return 12, 0
    m = re.search(r"\b(%s) (%s)\b" % ("|".join(NUMS), "|".join(sorted(MINUTES, key=len, reverse=True))), text)
    if m: return NUMS[m[1]], MINUTES[m[2]]
    m = re.search(r"\b(%s)(?: o'clock| in the morning| at night)\b" % "|".join(NUMS), text)
    return (NUMS[m[1]], 0) if m else None

def opens(text, word):
    """True when the sentence opens THIS object, not just any object."""
    return bool(re.search(rf"\b(?:open(?:s|ed|ing)?|unlock\w*)\b[^.]{{0,28}}\b{word}s?\b|\b{word}s?\b[^.]{{0,18}}\b(?:open(?:s|ed|ing)?|swung open)\b", text))

def update(state, words, place):
    """state = what is already in this place. Returns it, changed by this line, plus the object in focus (or None)."""
    text = re.sub(r'"[^"]*"', " ", words.lower())
    seen = {n: re.search(p, text) for n, p in PATTERNS.items()}
    if seen["elevator"]: seen["door"] = None                       # 'elevator doors' is the elevator
    on = re.search(rf"hand ?prints?[^.]{{0,25}}\b{ON}|\b{ON}[^.]{{0,25}}hand ?print", text) if seen["handprint"] else None
    surface = (on[1] or on[2]) if on else None
    surface = "window" if surface == "glass" else surface
    if surface in ("window", "door") and not seen[surface]: seen[surface] = re.search(surface, surface)     # the surface must exist
    for name, m in seen.items():
        if not m or name in ("phone", "handprint"): continue
        if name == "window" and place in ("bedroom", "room"): continue   # those rooms already have one
        item = state.setdefault(name, {"open": False, "was": False})
        item["was"] = item["open"]
        if opens(text, name if name != "elevator" else "elevator"): item["open"] = True
        if re.search(r"\b(?:shut|closed|closes|closing)\b", text): item["open"] = False
        if name == "elevator" and (f := re.search(r"floor (\w+)", text)): item["floor"] = NUMS.get(f[1], f[1])
    if seen["handprint"]:
        hp = state.setdefault("handprint", {"open": False, "was": False}); hp["on"] = surface or hp.get("on", "wall")
    if "clock" in state or seen["clock"]:
        clock = state.setdefault("clock", {"open": False, "was": False}); t = read_time(text)
        if t: clock["time"] = t
    for word, arch, w, fallback in scenery.find(text):
        if word in state or (arch == "bed" and place in ("bedroom", "room")) or (arch in ("tv", "fridge") and place in ("bedroom", "room", "kitchen")): 
            if word in state: state[word]["was"] = state[word]["open"]; state[word]["open"] = opens(text, word) or state[word]["open"]
            continue
        x = slot(state, arch, w, place)
        state[word] = {"open": opens(text, word), "was": False, "arch": arch, "w": w, "x": x, "fallback": fallback,
                       "zone": None if arch in scenery.WALL else (x - w // 2 - 15, x + w // 2 + 15)}
        if "mirror" in text and word == "mirror" and surface == "mirror": state["handprint"]["on"] = "mirror"
    focus = None
    for name, m in seen.items():
        if m and re.search(rf"(?:^|[.!?]\s+)(?:the|a|my|your)\s+(?:\w+\s+)?{NOUN.get(name, name)}|(?:looked|stared|glanced|noticed|saw|checked) (?:at )?(?:the |a |my )?{NOUN.get(name, name)}", text):
            focus = name; break
    return state, focus

def slot(state, arch, w, place):
    """Pick a free spot on the right surface: wall things hang on the wall, floor things stand on the floor."""
    if arch in scenery.WALL:
        used = [v["x"] for v in state.values() if v.get("arch") in scenery.WALL]
        return next((x for x in (250, 1030, 140, 1140) if all(abs(x - u) > 170 for u in used) and not (480 < x < 800 and "elevator" in state)), 250)
    taken = zones(state) + BUILTIN.get(place, [])
    return next((x for x in (1030, 150, 330, 950, 470, 810, 640) if all(x + w // 2 + 20 < lo or x - w // 2 - 20 > hi for lo, hi in taken)), 1130)

def phone_text(words):
    q = re.search(r'"([^"]+)"', words)
    if q: return q[1][:60]
    t = read_time(words.lower())
    return f"{t[0]}:{t[1]:02d}" if t else ("UNKNOWN NUMBER" if re.search(r"ring|rang|call", words.lower()) else "1 NEW MESSAGE")

def recess(im, x0, y0, x1, y1):
    """A wall section the fixture is built into: slightly darker, with a trim line and soft top shadow."""
    d = ImageDraw.Draw(im); base = im.getpixel((min(x1, 1279), 60))
    d.rectangle([x0, y0, x1, y1], fill=tuple(max(0, v - 10) for v in base), outline=INK, width=4)
    d.rectangle([x0 + 4, y0 + 4, x1 - 4, y0 + 16], fill=tuple(max(0, v - 22) for v in base))

def zones(state):
    """Wall and floor areas taken by objects: characters and the supply table stay out of these."""
    z = [v for n, v in {"elevator": (500, 780), "door": (30, 370), "stairs": (40, 330)}.items() if n in state]
    return z + [v["zone"] for v in state.values() if v.get("zone")]

def avoid(x, state, margin=70, width=0):
    for lo, hi in zones(state):
        if lo - margin - width < x < hi + margin + width:
            x = (lo - margin - width) if x < (lo + hi) / 2 else (hi + margin + width)
    return max(80, min(1200, x))

def box(d, b, fill, r=6, w=5): d.rounded_rectangle(b, r, fill=fill, outline=INK, width=w)

def draw(im, state, q, t, words="", place=None):
    d = ImageDraw.Draw(im)
    for name, s in list(state.items()):
        if name == "handprint": continue
        o = (min(1, q / 0.45) if not s["was"] else 1) if s["open"] else 0       # opens during the scene it is mentioned
        if name == "elevator":
            cx = 640; recess(im, 440, 104, 840, 470)
            d.ellipse([500, 452, 780, 484], fill=(8, 5, 10))                         # floor shadow
            box(d, [506, 144, 774, 468], (70, 74, 88), 8, 7)                       # steel frame
            box(d, [572, 108, 708, 146], (12, 6, 10), 6, 5)                        # floor display
            d.text((cx, 128), f"{s.get('floor', 7)}", fill=(255, 70, 70), anchor="mm", font=F.load_default(size=30))
            d.polygon([(690, 136), (700, 136), (695, 124)], fill=(255, 70, 70))
            inner = [524, 178, 756, 468]
            if o: d.rectangle(inner, fill=(255, 205, 128)); d.rectangle([524, 178, 756, 202], fill=(236, 170, 96)); d.line([(534, 340), (746, 340)], fill=(150, 100, 60), width=5)
            gap = 112 * o
            for a_, b_ in ((inner[0], cx - gap), (cx + gap, inner[2])):
                if b_ - a_ < 6: continue
                d.rectangle([a_, 178, b_, 468], fill=(142, 148, 162), outline=INK, width=4)
                d.rectangle([a_ + 8, 188, a_ + 18, 462], fill=(176, 182, 196))
            if not o: d.line([(cx, 178), (cx, 468)], fill=INK, width=4)
            box(d, [786, 290, 810, 366], (46, 48, 58), 5, 4)                       # call panel
            d.ellipse([792, 300, 804, 312], fill=(255, 190, 80)); d.ellipse([792, 326, 804, 338], fill=(120, 120, 130))
            if o:
                from PIL import Image, ImageFilter
                lm = Image.new("L", im.size, 0); ImageDraw.Draw(lm).polygon([(524, 470), (756, 470), (900, 640), (380, 640)], fill=120)
                im.paste((255, 190, 110), (0, 0), lm.filter(ImageFilter.GaussianBlur(14)))      # soft light spilling on the floor
        elif name == "door":
            recess(im, 40, 150, 360, 612)
            d.ellipse([90, 588, 330, 624], fill=(8, 5, 10))
            box(d, [100, 235, 300, 604], (66, 40, 34), 4, 7)                        # frame
            if o:
                d.rectangle([114, 249, 286, 604], fill=(8, 5, 10))
                w_ = 172 * (1 - 0.55 * o)
                d.polygon([(114, 249), (114 + w_, 262), (114 + w_, 590), (114, 604)], fill=(110, 66, 50), outline=INK)
            else:
                for y in (262, 428): box(d, [124, y, 276, y + 150], (84, 50, 40), 4, 4)
                d.ellipse([256, 420, 274, 438], fill=WARM, outline=INK, width=3)
        elif name == "window":
            box(d, [190, 200, 380, 450], (14, 22, 52), 4, 8); d.line([(285, 200), (285, 450)], fill=INK, width=8); d.line([(190, 325), (380, 325)], fill=INK, width=8)
            d.ellipse([310, 225, 345, 260], fill=(225, 230, 240))
            for x in range(205, 375, 28): d.line([(x, 240 + (x * 7) % 90), (x - 6, 262 + (x * 7) % 90)], fill=(120, 140, 180), width=2)
        elif name == "stairs":
            for i in range(7): d.polygon([(60 + i * 36, 570 - i * 34), (96 + i * 36, 570 - i * 34), (96 + i * 36, 590), (60 + i * 36, 590)], fill=(70 + i * 5, 46, 44), outline=INK)
            d.line([(60, 480), (310, 330)], fill=INK, width=8)
        elif name == "clock":
            d.ellipse([570, 80, 710, 220], fill=(226, 220, 204), outline=INK, width=9)
            for k in range(12): d.line([(640 + 56 * math.sin(k * .5236), 150 - 56 * math.cos(k * .5236)), (640 + 64 * math.sin(k * .5236), 150 - 64 * math.cos(k * .5236))], fill=INK, width=4)
            hh, mm = s.get("time", (12, 0))
            for ang, ln, w in (((hh % 12 + mm / 60) * .5236, 38, 8), (mm * .10472, 56, 5)): d.line([(640, 150), (640 + ln * math.sin(ang), 150 - ln * math.cos(ang))], fill=INK, width=w)
            d.text((640, 245), f"{hh}:{mm:02d}", fill=(255, 70, 70), anchor="mm", font=__import__("PIL.ImageFont", fromlist=["x"]).load_default(size=34))
        elif s.get("arch") in scenery.WALL: scenery.frame(d, s["x"], 250, s["w"], name)
        elif s.get("arch"):
            if s["arch"] in ("cabinet", "chest", "fridge", "tv") and place in ("bedroom", "room"): recess(im, s["x"] - s["w"] // 2 - 40, 100, min(1270, s["x"] + s["w"] // 2 + 40), 620)
            scenery.draw(d, s["x"], 600, s["w"], s["arch"], o, t, name if s.get("fallback") or s["arch"] == "sign" else "")
    if "handprint" in state: mark(im, state, place)

SURFACE = {"window": {"bedroom": (585, 250, .8), "room": (585, 250, .8), None: (237, 310, .5)}, "door": (200, 430, .75), "wall": (380, 245, 1.0)}

def mark(im, state, place):
    """A bloody handprint is drawn ON the surface it belongs to: glass, door, mirror or wall."""
    from PIL import Image
    on = state["handprint"].get("on", "wall"); a = 215
    if on == "window": px, py, k = SURFACE["window"].get(place, SURFACE["window"][None]); a = 190      # glass: slightly see-through
    elif on == "door" and "door" in state: px, py, k = SURFACE["door"]
    elif on == "mirror":
        m = next((v for v in state.values() if v.get("arch") in scenery.WALL), None)
        px, py, k = (m["x"], 250, .7) if m else SURFACE["wall"]
    else: px, py, k = SURFACE["wall"]
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(layer); red = (130, 8, 20, a)
    d.ellipse([px - 42 * k, py - 10 * k, px + 42 * k, py + 70 * k], fill=red)
    for dx, h in ((-44, 62), (-19, 80), (6, 84), (30, 70)): d.rounded_rectangle([px + (dx - 11) * k, py - h * k, px + (dx + 11) * k, py + 10 * k], int(10 * k), fill=red)
    d.rounded_rectangle([px + 36 * k, py + 28 * k, px + 92 * k, py + 52 * k], int(12 * k), fill=red)
    for x in (-24, 4, 28): d.line([(px + x * k, py + 68 * k), (px + x * k, py + (100 + x % 24) * k)], fill=red, width=max(3, int(6 * k)))
    if on == "window": d.line([(px - 70 * k, py - 60 * k), (px - 30 * k, py - 90 * k)], fill=(235, 240, 250, 150), width=5)   # glint on the glass
    im.paste(layer, (0, 0), layer)

def big_phone(im, words, t):
    d = ImageDraw.Draw(im); F = __import__("PIL.ImageFont", fromlist=["x"])
    box(d, [470, 90, 810, 640], (20, 20, 26), 40, 10); d.rounded_rectangle([490, 130, 790, 600], 14, fill=(26, 46, 70))
    text = phone_text(words); size = 80 if len(text) < 8 else 34
    rows = [text[i:i + 14] for i in range(0, len(text), 14)] if size == 34 else [text]
    for i, row in enumerate(rows[:5]): d.text((640, 360 - (len(rows) - 1) * 24 + i * 50), row, fill=(255, 255, 255) if size == 34 else (255, 90, 90), anchor="mm", font=F.load_default(size=size))
    d.ellipse([618, 150, 662, 170], fill=(60, 60, 70))
