"""Things the narration mentions that must be visible: elevator, door, window, clock, handprint, stairs, phone."""
import math, re, textwrap
import scenery
from PIL import ImageDraw, ImageFont as F

INK, WARM = (8, 4, 8), (255, 176, 80)
PATTERNS = {"elevator": r"\belevators?\b|\blifts?\b", "stairs": r"\bstair(?:s|case|well)\b", "clock": r"\bclock\b",
            "handprint": r"hand ?prints?|bloody hand", "window": r"\bwindows?\b", "door": r"\bdoors?\b", "phone": r"\b(?:phone|cellphone)\b"}
NOUN = {"handprint": "hand ?print", "stairs": "stair", "phone": "(?:cell)?phone"}
ON = r"(?:on|against|across|over|onto) (?:the |a |his |her )?(window|glass|door|mirror|wall)"
BUILTIN = {"bedroom": [(60, 580)], "room": [(60, 580)]}
SPOT = {"elevator": (640, 310, 2.0), "stairs": (1080, 430, 1.5), "clock": (640, 150, 2.9), "handprint": (380, 245, 2.3), "generic": (640, 380, 1.6),
        "window": (280, 330, 1.8), "door": (95, 420, 2.2), "phone": (640, 360, 1.0)}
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
        if name == "door" and re.search(r"front door|entrance|\boutside\b", text): item["front"] = True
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
    if (seen["phone"] and re.search(r"\b(?:ring|rang|ringing|buzz\w*|vibrat\w*|picked up|lit up|message|text|screen|answer\w*|call)\b", text)) or re.search(r"\bmessage\b|\btexted\b", text): focus = "phone"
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
    if q: return q[1][:90]
    said = re.search(r"\b(?:said|says|read|reads|reading|saying|texted|wrote)(?: that)?,? (.+?)[.!?]*$", words.strip(), re.I)
    if said: return said[1][:90]
    t = read_time(words.lower())
    return f"{t[0]}:{t[1]:02d}" if t else ("UNKNOWN NUMBER" if re.search(r"ring|rang|call", words.lower()) else "1 NEW MESSAGE")

def wallpt(x, v, side):
    """A point on a hallway side wall: x along the wall (0 near .. 480 far), v from ceiling (0) to floor (1). Matches the hallway background."""
    yt, yb = 220 * x / 480, 720 - 260 * x / 480
    return (x if side == 0 else 1280 - x, yt + v * (yb - yt))

def floorpt(x, h, side):
    """A point h pixels (near-size) above the floor along the wall; things get smaller with distance like the wall does."""
    return (x if side == 0 else 1280 - x, 720 - 260 * x / 480 - h * (720 - x) / 720)

def recess(im, x0, y0, x1, y1, thin=False):
    """A wall section the fixture is built into: slightly darker, with a trim line and soft top shadow."""
    d = ImageDraw.Draw(im); base = im.getpixel((min(x1, 1279), 60))
    d.rectangle([x0, y0, x1, y1], fill=tuple(max(0, v - 10) for v in base), outline=tuple(max(0, v - 30) for v in base) if thin else INK, width=1 if thin else 4)
    d.rectangle([x0 + 4, y0 + 4, x1 - 4, y0 + 16], fill=tuple(max(0, v - 22) for v in base))

LANDING = (987, 200)        # x and lift for someone standing at the top of the stairs

def zones(state):
    """Wall and floor areas taken by objects: characters and the supply table stay out of these."""
    z = [v for n, v in {"elevator": (500, 780), "door": (20, 210), "stairs": (915, 1265)}.items() if n in state]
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
            from PIL import Image
            x1, x2 = 30, 150; P = lambda x, v: wallpt(x, v, 0)
            d.polygon([P(x1 - 8, .15), P(x2 + 8, .15), P(x2 + 8, 1), P(x1 - 8, 1)], fill=(150, 116, 86), outline=INK)                 # frame / trim
            op = [P(x1 + 6, .19), P(x2 - 6, .19), P(x2 - 6, 1), P(x1 + 6, 1)]
            if o:
                lay = Image.new("RGB", im.size, (22, 32, 66)); ld = ImageDraw.Draw(lay); mx, my = P(90, .45)
                ld.ellipse([mx - 16, my - 16, mx + 16, my + 16], fill=(230, 235, 245)); [ld.line([(x_, 260 + x_ * 3 % 160), (x_ - 5, 280 + x_ * 3 % 160)], fill=(130, 150, 190), width=2) for x_ in range(30, 160, 14)]
                mk = Image.new("L", im.size, 0); ImageDraw.Draw(mk).polygon(op, fill=255); im.paste(lay, (0, 0), mk)
                if not s.get("front"): d.polygon(op, fill=(8, 5, 10))
                (ax, at), (_, ab) = op[0], op[3]; sh = 60 * o
                d.polygon([op[0], (ax + sh, at + 12 * o), (ax + sh, ab - 4), op[3]], fill=(112, 76, 56), outline=INK)             # the door leaf swung open
            else:
                d.polygon(op, fill=(98, 62, 46), outline=INK)
                for v1, v2 in ((.3, .55), (.64, .92)): d.polygon([P(x1 + 22, v1), P(x2 - 22, v1), P(x2 - 22, v2), P(x1 + 22, v2)], fill=(116, 78, 58), outline=(70, 44, 34))
                kx, ky = P(x2 - 14, .66); d.ellipse([kx - 5, ky - 5, kx + 5, ky + 5], fill=(226, 180, 80), outline=INK)
        elif name == "window":
            box(d, [190, 200, 380, 450], (14, 22, 52), 4, 8); d.line([(285, 200), (285, 450)], fill=INK, width=8); d.line([(190, 325), (380, 325)], fill=INK, width=8)
            d.ellipse([310, 225, 345, 260], fill=(225, 230, 240))
            for x in range(205, 375, 28): d.line([(x, 240 + (x * 7) % 90), (x - 6, 262 + (x * 7) % 90)], fill=(120, 140, 180), width=2)
        elif name == "stairs":
            S = lambda x, h: floorpt(x, h, 1); WP = lambda x, v: wallpt(x, v, 1)
            base = im.getpixel((int(WP(205, .08)[0]), int(WP(205, .08)[1])))
            d.polygon([WP(12, 0), WP(366, 0), WP(366, 1), WP(12, 1)], fill=base)                                   # clear the painted doors behind
            n, h0 = 9, 26; xs = [30 + j * 24 for j in range(n + 1)]; top = n * h0
            d.polygon([S(246, top), S(345, top), WP(345, .2), WP(246, .2)], fill=(10, 8, 16), outline=INK)             # dark upstairs hall
            pts = [S(xs[0], 0)] + [p for j in range(n) for p in (S(xs[j], (j + 1) * h0), S(xs[j + 1], (j + 1) * h0))] + [S(xs[n], 0)]
            d.polygon(pts, fill=(88, 58, 46), outline=INK)                                                       # side of the staircase
            d.polygon([S(246, top), S(345, top), S(345, top - 14), S(246, top - 14)], fill=(130, 92, 70), outline=INK)  # landing
            for j in range(n):
                d.line([S(xs[j], j * h0), S(xs[j], (j + 1) * h0)], fill=(60, 40, 32), width=3)                          # riser
                d.line([S(xs[j], (j + 1) * h0), S(xs[j + 1], (j + 1) * h0)], fill=(176, 132, 100), width=5)             # tread
                d.line([S(xs[j] + 4, (j + 1) * h0), S(xs[j] + 4, (j + 1) * h0 + 72)], fill=(70, 46, 38), width=3)       # baluster
            d.line([S(xs[0] + 4, h0 + 72), S(xs[n] + 4, top + 72), S(345, top + 72)], fill=INK, width=6)               # handrail
            d.line([S(345, top), S(345, top + 72)], fill=(70, 46, 38), width=4)
        elif name == "clock":
            d.ellipse([570, 80, 710, 220], fill=(226, 220, 204), outline=INK, width=9)
            for k in range(12): d.line([(640 + 56 * math.sin(k * .5236), 150 - 56 * math.cos(k * .5236)), (640 + 64 * math.sin(k * .5236), 150 - 64 * math.cos(k * .5236))], fill=INK, width=4)
            hh, mm = s.get("time", (12, 0))
            for ang, ln, w in (((hh % 12 + mm / 60) * .5236, 38, 8), (mm * .10472, 56, 5)): d.line([(640, 150), (640 + ln * math.sin(ang), 150 - ln * math.cos(ang))], fill=INK, width=w)
            d.text((640, 245), f"{hh}:{mm:02d}", fill=(255, 70, 70), anchor="mm", font=__import__("PIL.ImageFont", fromlist=["x"]).load_default(size=34))
        elif s.get("arch") in scenery.WALL: scenery.frame(d, s["x"], 250, s["w"], name)
        elif s.get("arch"):
            if s["arch"] in ("cabinet", "chest", "fridge", "tv") and place in ("bedroom", "room"): recess(im, s["x"] - s["w"] // 2 - 30, 100, 1270, 620, thin=True)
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
    """Full-screen phone: an incoming call (pulsing answer button) or a message you can actually read."""
    d = ImageDraw.Draw(im); low = words.lower(); call = re.search(r"\bring|rang\b|incoming|calling", low) and not re.search(r"message|text|said|read", low)
    box(d, [470, 60, 810, 670], (20, 20, 26), 40, 10); d.rounded_rectangle([490, 104, 790, 626], 14, fill=(26, 46, 70))
    f = lambda n: F.load_default(size=n)
    if call:
        pulse = 14 * abs(math.sin(t * 6))
        d.text((640, 190), "INCOMING CALL", fill=(255, 255, 255), anchor="mm", font=f(32)); d.text((640, 250), "UNKNOWN NUMBER", fill=(255, 200, 90), anchor="mm", font=f(28))
        d.ellipse([590, 300, 690, 400], fill=(60, 80, 110)); d.ellipse([618, 318, 662, 362], fill=(150, 170, 200)); d.ellipse([604, 366, 676, 410], fill=(150, 170, 200))
        d.ellipse([530, 520, 610, 600], fill=(200, 40, 50)); d.ellipse([670 - pulse, 520 - pulse, 750 + pulse, 600 + pulse], fill=(40, 190, 90))
    else:
        d.rectangle([490, 104, 790, 160], fill=(40, 90, 150)); d.text((640, 132), "NEW MESSAGE", fill=(255, 255, 255), anchor="mm", font=f(28))
        for i, row in enumerate(textwrap.wrap(phone_text(words), 17)[:7]): d.text((510, 210 + i * 52), row, fill=(255, 255, 255), font=f(38))
    d.ellipse([618, 118 if not call else 120, 662, 130], fill=(60, 60, 70))
